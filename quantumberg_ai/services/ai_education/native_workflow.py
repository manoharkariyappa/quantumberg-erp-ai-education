"""AI syllabus, paper and answer evaluation using native Education records."""

import hashlib
import io
import json
import math
import mimetypes
import re
import random
import uuid

import frappe
from frappe.utils import cint, flt, now
from pypdf import PdfReader

from . import evaluation as legacy_evaluation
from .documents import content_hash, normalize_text, read_upload, redact_header, split_document_into_chunks, validate_upload
from .llm import ProviderError, embedding_model_key, generate_content, generate_json
from .permissions import check_doc, get_roles, require_reviewer, require_teacher
from .settings import (
	get_chunk_overlap_tokens,
	get_chunk_token_target,
	get_similarity_threshold,
)
from .vector_store import context_for_course, parse_chapter_topic, replace_course_chunks, retrieve_course_chunks

QUESTION_EXTRACTION_SCHEMA = {
	"type": "OBJECT",
	"properties": {
		"questions": {
			"type": "ARRAY",
			"items": {
				"type": "OBJECT",
				"properties": {
					"question_number": {"type": "STRING"},
					"question_type": {
						"type": "STRING",
						"enum": ["MCQ", "Multiple choice", "Fill in the blanks", "Short answer", "Long answer", "Numerical"],
					},
					"question_text": {"type": "STRING"},
					"maximum_marks": {"type": "NUMBER"},
				},
				"required": ["question_number", "question_type", "question_text"],
			},
		}
	},
	"required": ["questions"],
}

ANSWER_EXTRACTION_SCHEMA = {
	"type": "OBJECT",
	"properties": {
		"answers": {
			"type": "ARRAY",
			"items": {
				"type": "OBJECT",
				"properties": {
					"question_number": {"type": "STRING"},
					"student_answer": {"type": "STRING"},
					"ocr_confidence": {"type": "NUMBER"},
					"unclear_handwriting": {"type": "BOOLEAN"},
				},
				"required": ["question_number", "student_answer"],
			},
		}
	},
	"required": ["answers"],
}

DIRECT_EVALUATION_INPUT_SCHEMA = {
	"type": "OBJECT",
	"properties": {
		"questions": {
			"type": "ARRAY",
			"items": {
				"type": "OBJECT",
				"properties": {
					"question_number": {"type": "STRING"},
					"question_type": {
						"type": "STRING",
						"enum": ["MCQ", "Multiple choice", "Fill in the blanks", "Short answer", "Long answer", "Numerical"],
					},
					"question_text": {"type": "STRING"},
					"maximum_marks": {"type": "NUMBER"},
					"student_answer": {"type": "STRING"},
				},
				"required": ["question_number", "question_text", "student_answer"],
			},
		}
	},
	"required": ["questions"],
}

QUESTION_EVALUATION_SCHEMA = {
	"type": "OBJECT",
	"properties": {
		"sufficient_syllabus_support": {"type": "BOOLEAN"},
		"reference_answer": {"type": "STRING"},
		"evaluation": {"type": "STRING", "enum": ["Correct", "Partially Correct", "Incorrect"]},
		"awarded_marks": {"type": "NUMBER"},
		"confidence": {"type": "NUMBER"},
		"explanation": {"type": "STRING"},
		"feedback": {"type": "STRING"},
	},
	"required": [
		"sufficient_syllabus_support",
		"reference_answer",
		"evaluation",
		"awarded_marks",
		"confidence",
		"explanation",
		"feedback",
	],
}


def _set_status(doctype, name, field, status, **values):
	values[field] = status
	frappe.db.set_value(doctype, name, values, update_modified=False)


def _extract_file_text(file_url, anonymize=False, student=None, allowed_extensions=None):
	data, file_name, mime_type = read_upload(file_url=file_url)
	extension, expected_mime = validate_upload(file_name, data, mime_type)
	if allowed_extensions and extension not in allowed_extensions:
		raise ProviderError(
			"Unsupported upload type. Allowed file extensions: "
			+ ", ".join(sorted(allowed_extensions))
		)
	pages = []

	if extension == ".pdf":
		reader = PdfReader(io.BytesIO(data))
		for page_number, page in enumerate(reader.pages, start=1):
			try:
				text = normalize_text(page.extract_text() or "")
			except Exception as exc:
				frappe.logger("quantumberg_ai_education").warning(
					{"event": "native_pdf_text_extraction_failed", "page": page_number, "error": str(exc)[:250]}
				)
				text = ""
			if len(text) < 30:
				ocr_text = []
				for image in page.images:
					image_mime = mimetypes.guess_type(image.name or "")[0] or "image/png"
					image_data = image.data
					if anonymize:
						image_data, image_mime = redact_header(image_data, image_mime)
					ocr_text.append(
						generate_content(
							"Transcribe this page faithfully. Preserve question numbers and answer order. "
							"Do not solve questions or infer missing text.",
							image_data,
							image_mime,
						)
					)
				if not ocr_text:
					raise ProviderError(
						f"PDF page {page_number} has no extractable text or embedded image. "
						"Export the scanned page as PNG/JPG or use a PDF with embedded scan images."
					)
				text = normalize_text("\n".join(ocr_text))
			pages.append({"page_number": page_number, "text": text})
	elif extension in (".png", ".jpg", ".jpeg", ".webp"):
		if anonymize:
			data, expected_mime = redact_header(data, expected_mime)
		pages.append(
			{
				"page_number": 1,
				"text": normalize_text(
					generate_content(
						"Transcribe this page faithfully in reading order. Preserve question numbers. "
						"Do not solve questions or infer missing text.",
						data,
						expected_mime,
					)
				),
			}
		)
	else:
		pages.append(
			{"page_number": 1, "text": normalize_text(data.decode("utf-8", errors="replace"))}
		)

	text = "\n\n".join(f"[Page {page['page_number']}]\n{page['text']}" for page in pages if page["text"])
	if anonymize and student:
		text = legacy_evaluation.sanitize_student_text(text, student)
	return {
		"file_name": file_name,
		"file_hash": content_hash(data),
		"pages": pages,
		"text": text,
	}


def process_course_syllabus(course_name, processing_job_id=None, force=False):
	course = frappe.get_doc("Course", course_name)
	if processing_job_id and course.custom_syllabus_job_id != processing_job_id:
		return {"status": "superseded", "course": course_name}
	if not course.custom_syllabus_file:
		frappe.throw("Upload a syllabus to the Course before processing.")
	_set_status("Course", course_name, "custom_syllabus_status", "Processing", custom_syllabus_error=None)
	frappe.db.commit()
	try:
		model_key = embedding_model_key()
		extracted = _extract_file_text(
			course.custom_syllabus_file,
			allowed_extensions={".pdf"},
		)
		if (
			not force
			and course.custom_syllabus_hash == extracted["file_hash"]
			and course.custom_syllabus_embedding_model == model_key
			and cint(course.custom_syllabus_chunks) > 0
		):
			_set_status(
				"Course",
				course_name,
				"custom_syllabus_status",
				"Completed",
				custom_syllabus_error=None,
				custom_syllabus_job_id=None,
			)
			return {"status": "skipped", "reason": "unchanged_syllabus", "course": course_name}
		if not extracted["text"]:
			raise ProviderError("No readable syllabus text was extracted.")

		chunks = split_document_into_chunks(
			{
				"pages": extracted["pages"],
				"full_text": "\n".join(page["text"] for page in extracted["pages"]),
			},
			token_target=get_chunk_token_target(),
			overlap_tokens=get_chunk_overlap_tokens(),
		)
		if not chunks:
			raise ProviderError("The syllabus did not contain text that could be indexed.")

		course_topics = {
			str(row.topic).strip().casefold()
			for row in (course.get("topics") or [])
			if row.get("topic")
		}
		for chunk in chunks:
			chunk["content_hash"] = hashlib.sha256(chunk["content"].encode("utf-8")).hexdigest()
			chunk["chapter"], chunk["topic"] = parse_chapter_topic(chunk["content"], course_topics)

		count = replace_course_chunks(
			course_name,
			course.custom_syllabus_file,
			chunks,
			academic_context=context_for_course(course_name),
		)
		_set_status(
			"Course",
			course_name,
			"custom_syllabus_status",
			"Completed",
			custom_syllabus_chunks=count,
			custom_syllabus_last_processed=now(),
			custom_syllabus_hash=extracted["file_hash"],
			custom_syllabus_embedding_model=model_key,
			custom_syllabus_error=None,
			custom_syllabus_job_id=None,
		)
		return {"status": "completed", "course": course_name, "chunks": count}
	except Exception as exc:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		message = f"{type(exc).__name__}: {str(exc)[:1500]}"
		_set_status(
			"Course",
			course_name,
			"custom_syllabus_status",
			"Failed",
			custom_syllabus_error=message,
			custom_syllabus_job_id=None,
		)
		if not frappe.flags.in_test:
			frappe.db.commit()
		frappe.logger("quantumberg_ai_education").error(
			{"event": "native_syllabus_processing_failed", "course": course_name, "error": message}
		)
		raise


def enqueue_course_syllabus(course_name, retry_queued=False, force=False):
	require_teacher()
	course = check_doc(frappe.get_doc("Course", course_name), "write")
	if not course.custom_syllabus_file:
		frappe.throw("Upload a syllabus to the Course before processing.")
	if course.custom_syllabus_status == "Processing":
		frappe.throw("This Course syllabus is already being processed.")
	if course.custom_syllabus_status == "Queued" and not retry_queued:
		return {"status": "queued", "course": course_name, "job_id": course.custom_syllabus_job_id}
	job_id = f"qai_course_syllabus_{uuid.uuid4().hex}"
	_set_status(
		"Course",
		course_name,
		"custom_syllabus_status",
		"Queued",
		custom_syllabus_error=None,
		custom_syllabus_job_id=job_id,
	)
	try:
		frappe.enqueue(
			"quantumberg_ai.services.ai_education.native_workflow.process_course_syllabus",
			queue="default",
			timeout=1500,
			job_id=job_id,
			enqueue_after_commit=True,
			course_name=course_name,
			processing_job_id=job_id,
			force=force,
		)
	except Exception as exc:
		_set_status(
			"Course",
			course_name,
			"custom_syllabus_status",
			"Failed",
			custom_syllabus_error=f"Could not queue processing: {type(exc).__name__}: {str(exc)[:1000]}",
			custom_syllabus_job_id=None,
		)
		if not frappe.flags.in_test:
			frappe.db.commit()
		raise
	return {"status": "queued", "course": course_name, "job_id": job_id}


def _normalize_question_type(value):
	value = re.sub(r"\s+", " ", str(value or "").strip().casefold())
	if value in ("mcq", "multiple choice question", "multiple choice"):
		return "MCQ" if value == "mcq" else "Multiple choice"
	if value in ("fill in the blanks", "fill in blank", "fill-in-the-blanks"):
		return "Fill in the blanks"
	if value in ("short answer", "short-answer"):
		return "Short answer"
	if value in ("long answer", "essay", "long-answer"):
		return "Long answer"
	if value in ("numerical", "numerical problem", "calculation"):
		return "Numerical"
	raise ProviderError(f"Unsupported question type was extracted: {value or 'empty'}.")


def process_assessment_plan_paper(plan_name, processing_job_id=None, force=False):
	plan = frappe.get_doc("Assessment Plan", plan_name)
	if processing_job_id and plan.custom_question_paper_job_id != processing_job_id:
		return {"status": "superseded", "assessment_plan": plan_name}
	if not plan.custom_question_paper:
		frappe.throw("Upload a question paper to the Assessment Plan first.")
	_set_status(
		"Assessment Plan",
		plan_name,
		"custom_question_paper_status",
		"Processing",
		custom_question_paper_error=None,
	)
	frappe.db.commit()
	try:
		extracted = _extract_file_text(
			plan.custom_question_paper,
			allowed_extensions={".pdf", ".png", ".jpg", ".jpeg", ".webp"},
		)
		if (
			not force
			and plan.custom_question_paper_hash == extracted["file_hash"]
			and plan.custom_question_count
		):
			_set_status(
				"Assessment Plan",
				plan_name,
				"custom_question_paper_status",
				"Extracted",
				custom_question_paper_error=None,
				custom_question_paper_job_id=None,
			)
			return {"status": "skipped", "reason": "unchanged_question_paper", "assessment_plan": plan_name}
		response = generate_json(
			"Extract every question from this question paper. Return the visible question number, "
			"question type, exact question text, and maximum marks only when printed. Do not solve "
			"questions and do not produce any answer key. Supported types: MCQ, Multiple choice, "
			"Fill in the blanks, Short answer, Long answer, Numerical.\n\n"
			f"Assessment maximum score: {plan.maximum_assessment_score}\n"
			f"Paper text:\n{extracted['text']}",
			(
				"You extract examination question structure exactly as printed. "
				"Never invent missing marks or answers."
			),
			QUESTION_EXTRACTION_SCHEMA,
		)
		rows = response.get("questions") if isinstance(response, dict) else response
		if not isinstance(rows, list) or not rows:
			raise ProviderError("The configured AI provider returned no questions.")
		questions = []
		seen = set()
		for row in rows:
			if not isinstance(row, dict):
				continue
			number = str(row.get("question_number") or "").strip()
			text = normalize_text(row.get("question_text") or "")
			if not number or not text:
				continue
			if number in seen:
				raise ProviderError(f"Question number {number} was extracted more than once.")
			seen.add(number)
			marks = row.get("maximum_marks")
			try:
				marks = None if marks in (None, "") else float(marks)
			except (TypeError, ValueError):
				marks = None
			if marks is not None and (not math.isfinite(marks) or marks < 0):
				raise ProviderError(f"Question {number} has invalid maximum marks.")
			questions.append(
				{
					"question_number": number,
					"question_type": _normalize_question_type(row.get("question_type")),
					"question_text": text,
					"maximum_marks": marks,
					"needs_teacher_review": marks is None,
				}
			)
		if not questions:
			raise ProviderError("No valid numbered questions were extracted.")
		warnings = []
		extracted_total = sum(question["maximum_marks"] or 0 for question in questions)
		if any(question["maximum_marks"] is None for question in questions):
			warnings.append("Some question marks were not visible and require teacher review.")
		elif abs(extracted_total - flt(plan.maximum_assessment_score)) > 0.001:
			warnings.append(
				f"Extracted question marks total {extracted_total:g}; Assessment Plan maximum is "
				f"{flt(plan.maximum_assessment_score):g}. Review before evaluating."
			)
		frappe.db.set_value(
			"Assessment Plan",
			plan_name,
			{
				"custom_question_data": json.dumps(
					{"questions": questions, "warnings": warnings},
					ensure_ascii=False,
				),
				"custom_question_count": len(questions),
				"custom_question_paper_hash": extracted["file_hash"],
				"custom_question_paper_status": "Extracted",
				"custom_question_paper_error": None,
				"custom_question_paper_job_id": None,
			},
			update_modified=False,
		)
		return {
			"status": "extracted",
			"assessment_plan": plan_name,
			"questions": len(questions),
			"warnings": warnings,
		}
	except Exception as exc:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		message = f"{type(exc).__name__}: {str(exc)[:1500]}"
		_set_status(
			"Assessment Plan",
			plan_name,
			"custom_question_paper_status",
			"Failed",
			custom_question_paper_error=message,
			custom_question_paper_job_id=None,
		)
		if not frappe.flags.in_test:
			frappe.db.commit()
		frappe.logger("quantumberg_ai_education").error(
			{"event": "native_question_extraction_failed", "assessment_plan": plan_name, "error": message}
		)
		raise


def enqueue_assessment_plan_paper(plan_name, retry_queued=False, force=False):
	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", plan_name), "write")
	if not plan.custom_question_paper:
		frappe.throw("Upload a question paper to the Assessment Plan first.")
	if plan.custom_question_paper_status == "Processing":
		frappe.throw("This question paper is already being processed.")
	if plan.custom_question_paper_status == "Queued" and not retry_queued:
		return {"status": "queued", "assessment_plan": plan_name, "job_id": plan.custom_question_paper_job_id}
	job_id = f"qai_plan_paper_{uuid.uuid4().hex}"
	_set_status(
		"Assessment Plan",
		plan_name,
		"custom_question_paper_status",
		"Queued",
		custom_question_paper_error=None,
		custom_question_paper_job_id=job_id,
	)
	try:
		frappe.enqueue(
			"quantumberg_ai.services.ai_education.native_workflow.process_assessment_plan_paper",
			queue="default",
			timeout=1500,
			job_id=job_id,
			enqueue_after_commit=True,
			plan_name=plan_name,
			processing_job_id=job_id,
			force=force,
		)
	except Exception as exc:
		_set_status(
			"Assessment Plan",
			plan_name,
			"custom_question_paper_status",
			"Failed",
			custom_question_paper_error=f"Could not queue extraction: {type(exc).__name__}: {str(exc)[:1000]}",
			custom_question_paper_job_id=None,
		)
		if not frappe.flags.in_test:
			frappe.db.commit()
		raise
	return {"status": "queued", "assessment_plan": plan_name, "job_id": job_id}


def _read_plan_questions(plan):
	try:
		value = json.loads(plan.custom_question_data or "{}")
	except (TypeError, ValueError) as exc:
		raise ProviderError("Extracted question data is invalid JSON; re-extract the question paper.") from exc
	questions = value.get("questions") if isinstance(value, dict) else None
	if not isinstance(questions, list) or not questions:
		raise ProviderError("Extract questions from the Assessment Plan question paper first.")
	if any(
		not isinstance(question, dict)
		or not str(question.get("question_number") or "").strip()
		or not str(question.get("question_text") or "").strip()
		for question in questions
	):
		raise ProviderError("Assessment Plan question data contains an invalid question.")
	return questions, value.get("warnings") or []


def _assessment_results(plan, mode, student=None):
	filters = {"assessment_plan": plan.name, "docstatus": ["!=", 2]}
	if mode == "Entire Student Group":
		if not plan.student_group:
			frappe.throw("The Assessment Plan has no Student Group.")
		filters["student_group"] = plan.student_group
	elif mode == "Individual Student":
		if not student:
			frappe.throw("Select a Student for individual evaluation.")
		filters["student"] = student
		if plan.student_group:
			filters["student_group"] = plan.student_group
	elif mode != "Assessment Roster":
		frappe.throw("Evaluation mode must be Individual Student or Entire Student Group.")
	return frappe.get_list(
		"Assessment Result",
		filters=filters,
		fields=["name", "student", "student_name", "student_group", "custom_answer_sheet", "custom_ai_evaluation_status", "custom_ai_job_id"],
		order_by="student_name asc",
		limit_page_length=1000,
	)


def generate_ai_evaluation(assessment_plan, mode, student=None, retry_queued=False, force=False):
	"""Queue independent jobs for eligible native Assessment Result records."""

	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	results = _assessment_results(plan, mode, student)
	if not results:
		frappe.throw("No native Assessment Result records match this assessment and selection.")

	queued = []
	skipped = []
	for row in results:
		result = check_doc(frappe.get_doc("Assessment Result", row.name), "write")
		if not result.custom_answer_sheet:
			skipped.append({"result": result.name, "student": result.student, "reason": "missing_answer_sheet"})
			continue
		if result.custom_ai_evaluation_status == "Processing":
			skipped.append({"result": result.name, "student": result.student, "reason": "already_processing"})
			continue
		if result.custom_ai_evaluation_status == "Queued" and not retry_queued:
			skipped.append({"result": result.name, "student": result.student, "reason": "already_queued"})
			continue
		if result.custom_ai_evaluation_status in ("Pending Review", "Approved") and not force:
			skipped.append({"result": result.name, "student": result.student, "reason": "already_evaluated"})
			continue

		job_id = f"qai_assessment_result_{uuid.uuid4().hex}"
		requires_moderation = random.random() < 0.15
		frappe.db.set_value(
			"Assessment Result",
			result.name,
			{
				"custom_ai_evaluation_status": "Queued",
				"custom_ai_review_question_count": 0,
				"custom_ai_error": None,
				"custom_ai_job_id": job_id,
				"custom_ai_review_mode": mode,
				"custom_ai_requires_moderation": 1 if requires_moderation else 0,
			},
			update_modified=False,
		)
		try:
			frappe.enqueue(
				"quantumberg_ai.services.ai_education.native_workflow.process_assessment_result",
				queue="default",
				timeout=1800,
				job_id=job_id,
				enqueue_after_commit=True,
				result_name=result.name,
				processing_job_id=job_id,
			)
		except Exception as exc:
			frappe.db.set_value(
				"Assessment Result",
				result.name,
				{
					"custom_ai_evaluation_status": "Failed",
					"custom_ai_error": f"Could not queue evaluation: {type(exc).__name__}: {str(exc)[:1000]}",
					"custom_ai_job_id": None,
				},
				update_modified=False,
			)
			if not frappe.flags.in_test:
				frappe.db.commit()
			raise
		queued.append({"result": result.name, "student": result.student, "job_id": job_id})

	return {
		"status": "queued" if queued else "no_jobs_queued",
		"mode": mode,
		"assessment_plan": plan.name,
		"queued": queued,
		"skipped": skipped,
		"missing_answer_sheets": [row for row in skipped if row["reason"] == "missing_answer_sheet"],
	}


def _extract_student_answers(result, plan, questions):
	student = frappe.get_doc("Student", result.student)
	student_identity = frappe._dict(
		student_name=student.student_name,
		student_roll_number=result.student,
	)
	extracted = _extract_file_text(
		result.custom_answer_sheet,
		anonymize=True,
		student=student_identity,
		allowed_extensions={".pdf", ".png", ".jpg", ".jpeg", ".webp"},
	)
	if not extracted["text"]:
		raise ProviderError("No readable answers were found in the uploaded answer sheet.")
	response = generate_json(
		"Match the de-identified answer text to the numbered questions. Do not grade or solve. "
		"Return only answers that are actually present; do not infer missing answers.\n\n"
		"Questions:\n"
		+ "\n".join(
			f"{question['question_number']}. {question['question_text']}" for question in questions
		)
		+ "\n\nDe-identified answer sheet:\n"
		+ extracted["text"],
		"Extract question-wise student responses. Never identify or infer student identity.",
		ANSWER_EXTRACTION_SCHEMA,
	)
	answers = response.get("answers") if isinstance(response, dict) else response
	if not isinstance(answers, list):
		raise ProviderError("The configured AI provider returned no answer array.")
	valid_numbers = {str(question["question_number"]) for question in questions}
	result_map = {}
	for answer in answers:
		if not isinstance(answer, dict):
			continue
		number = str(answer.get("question_number") or "").strip()
		if number not in valid_numbers:
			continue
		try:
			confidence = max(0.0, min(1.0, float(answer.get("ocr_confidence", 0.7))))
		except (TypeError, ValueError):
			confidence = 0.0
		if not math.isfinite(confidence):
			confidence = 0.0
		result_map[number] = {
			"student_answer": legacy_evaluation.sanitize_student_text(
				answer.get("student_answer", ""), student_identity
			),
			"ocr_confidence": confidence,
			"unclear_handwriting": bool(answer.get("unclear_handwriting")),
		}
	return result_map


def _generate_question_grade(prompt, system_instruction, maximum, number, stage):
	response = generate_json(prompt, system_instruction, QUESTION_EVALUATION_SCHEMA)
	try:
		_validated_awarded_marks(response, maximum, number, stage)
		_validated_confidence(response, number, stage)
	except ProviderError:
		response = generate_json(
			prompt
			+ "\nYour previous response was invalid. Return every required field. "
			"`awarded_marks` must be a finite JSON number within the allowed marks, never null. "
			"`confidence` must be a finite JSON number from 0 to 1.",
			system_instruction,
			QUESTION_EVALUATION_SCHEMA,
		)
		_validated_awarded_marks(response, maximum, number, f"{stage} retry")
		_validated_confidence(response, number, f"{stage} retry")
	return response


def _evaluate_question(course, question, answer, paper_warnings):
	number = str(question["question_number"])
	maximum = question.get("maximum_marks")
	maximum = flt(maximum) if maximum is not None else 0.0
	student_answer = (answer or {}).get("student_answer", "")
	flags = []
	if maximum <= 0:
		flags.append("missing_maximum_marks")
	if (answer or {}).get("unclear_handwriting"):
		flags.append("unclear_handwriting")
	if (answer or {}).get("ocr_confidence", 0) < 0.6:
		flags.append("low_ocr_confidence")
	if not student_answer:
		flags.append("missing_answer")
	if paper_warnings:
		flags.append("question_paper_requires_review")

	primary_prompt = (
		"Act as an examiner and use your subject knowledge to formulate a concise reference answer "
		"and evaluate the student semantically. Accept equivalent wording, numerical correctness, "
		"and relevant reasoning steps. Award partial marks only when justified. If the question or "
		"answer is ambiguous or cannot be validated reliably, set sufficient_syllabus_support=false "
		"and do not invent facts. `awarded_marks` must always be a JSON number between 0 and the "
		"maximum marks, never null. `confidence` must always be a JSON number between 0 and 1. "
		"Never exceed maximum marks.\n\n"
		f"Question {number} ({question['question_type']}): {question['question_text']}\n"
		f"Maximum marks: {maximum:g}\n"
		f"Student answer: {student_answer or '[No answer provided]'}"
	)
	response = _generate_question_grade(
		primary_prompt,
		"You are a careful examiner validating answers from AI subject knowledge. "
		"Do not require or reference uploaded course syllabus documents.",
		maximum,
		number,
		"primary evaluation",
	)
	primary_marks = _validated_awarded_marks(response, maximum, number, "primary evaluation")
	primary_confidence = _validated_confidence(response, number, "primary evaluation")
	verification_prompt = (
		"Independently grade the student's response using your subject knowledge. "
		"Do not infer beyond the question, or see/imitate another evaluator's marks. "
		"Use semantic correctness and justified partial credit. Return the evidence-supported "
		"reference answer, marks, confidence, explanation, and feedback. `awarded_marks` must "
		"always be a JSON number between 0 and maximum marks, never null. `confidence` must "
		"always be a JSON number between 0 and 1. Do not exceed maximum marks.\n\n"
		f"Question {number} ({question['question_type']}): {question['question_text']}\n"
		f"Maximum marks: {maximum:g}\n"
		f"Student answer: {student_answer or '[No answer provided]'}"
	)
	verification = _generate_question_grade(
		verification_prompt,
		"You are an independent second examiner. Grade from the question and AI subject knowledge, "
		"without assumptions or uploaded syllabus documents.",
		maximum,
		number,
		"independent verification",
	)
	verification_marks = _validated_awarded_marks(verification, maximum, number, "independent verification")
	verification_confidence = _validated_confidence(verification, number, "independent verification")
	difference = abs(primary_marks - verification_marks)
	disagreement_limit = max(0.5, maximum * 0.15)
	flags.extend(
		flag
		for flag, condition in (
			("insufficient_ai_support", not response.get("sufficient_syllabus_support")),
			("verification_insufficient_ai_support", not verification.get("sufficient_syllabus_support")),
			("low_ai_confidence", primary_confidence < 0.6 or verification_confidence < 0.6),
			("evaluation_disagreement", difference > disagreement_limit),
		)
		if condition
	)
	recommendation = None
	if difference > disagreement_limit:
		recommendation_prompt = (
			"Resolve this grading disagreement as a senior examiner. Use subject knowledge and "
			"the student answer; do not reward unsupported claims. Review both proposed "
			"scores, choose a defensible final score with partial credit where justified, and "
			"explain the decision. `awarded_marks` must always be a JSON number between 0 and "
			"maximum marks, never null. `confidence` must always be a JSON number between 0 and 1. "
			"Never exceed maximum marks.\n\n"
			f"Question {number}: {question['question_text']}\n"
			f"Maximum marks: {maximum:g}\n"
			f"Student answer: {student_answer or '[No answer provided]'}\n"
			f"Primary score: {primary_marks:g}/{maximum:g}; {response.get('explanation', '')}\n"
			f"Independent score: {verification_marks:g}/{maximum:g}; {verification.get('explanation', '')}"
		)
		recommendation = _generate_question_grade(
			recommendation_prompt,
			"You are the final examiner. Resolve conflicting evaluations transparently and conservatively.",
			maximum,
			number,
			"final re-evaluation",
		)
		final_marks = _validated_awarded_marks(recommendation, maximum, number, "final re-evaluation")
		final_confidence = _validated_confidence(recommendation, number, "final re-evaluation")
		if not recommendation.get("sufficient_syllabus_support"):
			final_marks = 0.0
			flags.append("final_recommendation_insufficient_support")
		if final_confidence < 0.6:
			flags.append("low_final_recommendation_confidence")
	else:
		final_marks = round((primary_marks + verification_marks) / 2, 2)
		final_confidence = min(primary_confidence, verification_confidence)

	if not response.get("sufficient_syllabus_support") or not verification.get("sufficient_syllabus_support"):
		final_marks = 0.0
	if flags:
		flags.append("requires_teacher_review")
	final_response = recommendation or response
	return {
		"question_number": number,
		"question_type": question["question_type"],
		"question_text": question["question_text"],
		"maximum_marks": maximum,
		"student_answer": student_answer,
		"reference_answer": (
			str(response.get("reference_answer") or "")
			if response.get("sufficient_syllabus_support")
			else ""
		),
		"syllabus_sources": [],
		"evaluation": final_response.get("evaluation") or "Requires Teacher Review",
		"awarded_marks": round(final_marks, 2),
		"primary_marks": round(primary_marks, 2),
		"verification_marks": round(verification_marks, 2),
		"verification_confidence": round(verification_confidence, 4),
		"verification_explanation": str(verification.get("explanation") or "")[:3000],
		"reevaluation_explanation": str(
			(recommendation or {}).get("explanation")
			or "Primary and independent verification scores were in agreement."
		)[:3000],
		"confidence": round(final_confidence, 4),
		"explanation": str(response.get("explanation") or "")[:3000],
		"feedback": str(final_response.get("feedback") or "")[:3000],
		"teacher_review_required": bool(flags),
		"flags": sorted(set(flags)),
		"ocr_confidence": (answer or {}).get("ocr_confidence", 0.0),
	}


def _validated_awarded_marks(response, maximum, number, stage):
	if not isinstance(response, dict) or not response.get("sufficient_syllabus_support"):
		return 0.0
	try:
		marks = float(response.get("awarded_marks"))
	except (TypeError, ValueError) as exc:
		raise ProviderError(f"AI returned invalid marks for question {number} during {stage}.") from exc
	if not math.isfinite(marks):
		raise ProviderError(f"AI returned non-finite marks for question {number} during {stage}.")
	return round(max(0.0, min(maximum, marks)), 2)


def _validated_confidence(response, number, stage):
	if not isinstance(response, dict):
		raise ProviderError(f"AI returned an invalid response for question {number} during {stage}.")
	try:
		confidence = float(response.get("confidence"))
	except (TypeError, ValueError) as exc:
		raise ProviderError(f"AI returned invalid confidence for question {number} during {stage}.") from exc
	if not math.isfinite(confidence):
		raise ProviderError(f"AI returned non-finite confidence for question {number} during {stage}.")
	return max(0.0, min(1.0, confidence))


def _extract_evaluation_input(result):
	answer_text = _extract_file_text(
		result.custom_answer_sheet,
		anonymize=True,
		student=frappe._dict(
			student_name=frappe.db.get_value("Student", result.student, "student_name"),
			student_roll_number=result.student,
		),
		allowed_extensions={".pdf", ".png", ".jpg", ".jpeg", ".webp"},
	)["text"]
	if not answer_text:
		raise ProviderError("No readable answers were found in the uploaded answer sheet.")

	response = generate_json(
		"Read the student's answer sheet directly. Extract every visible numbered question "
		"and its corresponding student answer. Use maximum marks only when clearly printed on "
		"the answer sheet or accompanying question text. If marks are not visible, set "
		"maximum_marks to null and do not invent marks. Do not grade in this step.\n\n"
		f"Student answer sheet:\n{answer_text}",
		"You are an examiner extracting question and student-answer structure directly from "
		"the uploaded answer sheet. Never infer a student's identity or invent missing questions.",
		DIRECT_EVALUATION_INPUT_SCHEMA,
	)
	rows = response.get("questions") if isinstance(response, dict) else response
	if not isinstance(rows, list) or not rows:
		raise ProviderError("The AI could not identify any numbered questions in the submitted documents.")

	questions = []
	seen = set()
	for row in rows:
		if not isinstance(row, dict):
			continue
		number = str(row.get("question_number") or "").strip()
		text = normalize_text(row.get("question_text") or "")
		answer = normalize_text(row.get("student_answer") or "")
		if not number or not text or number in seen:
			continue
		seen.add(number)
		try:
			maximum = None if row.get("maximum_marks") in (None, "") else float(row.get("maximum_marks"))
		except (TypeError, ValueError):
			maximum = None
		if maximum is not None and (not math.isfinite(maximum) or maximum < 0):
			maximum = None
		questions.append({
			"question_number": number,
			"question_type": _normalize_question_type(row.get("question_type") or "Short answer"),
			"question_text": text,
			"maximum_marks": maximum if maximum is not None else 0,
			"student_answer": answer,
		})
	if not questions:
		raise ProviderError("The AI returned no valid question and answer pairs.")
	return questions


def process_assessment_result(result_name, processing_job_id=None):
	result = frappe.get_doc("Assessment Result", result_name)
	if processing_job_id and result.custom_ai_job_id != processing_job_id:
		return {"status": "superseded", "result": result_name}
	if result.custom_ai_evaluation_status == "Approved":
		return {"status": "skipped", "reason": "already_approved", "result": result_name}
	if not result.custom_answer_sheet:
		frappe.throw("Attach this student's answer sheet to the native Assessment Result.")
	plan = frappe.get_doc("Assessment Plan", result.assessment_plan)
	course = frappe.get_doc("Course", plan.course)
	_set_status(
		"Assessment Result",
		result_name,
		"custom_ai_evaluation_status",
		"Processing",
		custom_ai_error=None,
	)
	frappe.db.commit()
	try:
		questions = _extract_evaluation_input(result)
		answers = {
			str(question["question_number"]): {
				"student_answer": question["student_answer"],
				"ocr_confidence": 0.9,
				"unclear_handwriting": False,
			}
			for question in questions
		}
		evaluated = [
			_evaluate_question(course.name, question, answers.get(str(question["question_number"])), [])
			for question in questions
		]
		maximum = round(sum(flt(item.get("maximum_marks")) for item in evaluated), 2)
		awarded = round(sum(flt(item.get("awarded_marks")) for item in evaluated), 2)
		percentage = round(awarded / maximum * 100, 2) if maximum else 0
		details = {
			"assessment_plan": plan.name,
			"course": course.name,
			"student": result.student,
			"evaluation_mode": result.custom_ai_review_mode or "Individual Student",
			"questions": evaluated,
			"paper_warnings": [],
			"evaluated_on": now(),
		}
		feedback = "\n".join(
			f"Q{item['question_number']}: {item['feedback']}"
			for item in evaluated
			if item.get("feedback")
		)
		frappe.db.set_value(
			"Assessment Result",
			result_name,
			{
				"custom_ai_evaluation_status": "Pending Review",
				"custom_ai_review_question_count": sum(
					bool(item.get("teacher_review_required")) for item in evaluated
				),
				"custom_ai_marks": awarded,
				"custom_ai_total_marks": maximum,
				"custom_ai_percentage": percentage,
				"custom_ai_feedback": feedback[:10000],
				"custom_ai_evaluation_details": json.dumps(details, ensure_ascii=False),
				"custom_ai_evaluated_on": now(),
				"custom_ai_error": None,
				"custom_ai_job_id": None,
			},
			update_modified=False,
		)
		return {
			"status": "pending_review",
			"result": result_name,
			"marks": awarded,
			"total_marks": maximum,
			"percentage": percentage,
		}
	except Exception as exc:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		message = f"{type(exc).__name__}: {str(exc)[:1500]}"
		_set_status(
			"Assessment Result",
			result_name,
			"custom_ai_evaluation_status",
			"Failed",
			custom_ai_error=message,
			custom_ai_job_id=None,
		)
		if not frappe.flags.in_test:
			frappe.db.commit()
		frappe.logger("quantumberg_ai_education").error(
			{"event": "native_answer_evaluation_failed", "result": result_name, "error": message}
		)
		raise


def get_result_roster(assessment_plan, mode, student=None):
	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	if mode not in ("Assessment Roster", "Entire Student Group"):
		frappe.throw("Roster mode must be Assessment Roster or Entire Student Group.")
	if mode == "Entire Student Group" and not plan.student_group:
		frappe.throw("The Assessment Plan has no Student Group.")
	rows = _assessment_results(plan, mode, student)
	if mode == "Entire Student Group":
		group_students = frappe.get_all(
			"Student Group Student",
			filters={"parent": plan.student_group, "active": 1},
			fields=["student", "student_name", "group_roll_number"],
			order_by="group_roll_number asc",
			limit_page_length=1000,
		)
		results_by_student = {row.student: row for row in rows}
		return [
			{
				"name": results_by_student.get(item.student, {}).get("name"),
				"assessment_result": results_by_student.get(item.student, {}).get("name"),
				"student": item.student,
				"student_name": item.student_name,
				"student_group": plan.student_group,
				"group_roll_number": item.group_roll_number,
				"has_answer_sheet": bool(
					results_by_student.get(item.student, {}).get("custom_answer_sheet")
				),
				"answer_sheet": results_by_student.get(item.student, {}).get("custom_answer_sheet"),
				"status": results_by_student.get(item.student, {}).get("custom_ai_evaluation_status")
				or "Not Started",
				"marks": results_by_student.get(item.student, {}).get("custom_ai_marks"),
				"total_marks": results_by_student.get(item.student, {}).get("custom_ai_total_marks"),
				"percentage": results_by_student.get(item.student, {}).get("custom_ai_percentage"),
				"error": results_by_student.get(item.student, {}).get("custom_ai_error"),
			}
			for item in group_students
		]
	return [
		{
			"name": row.name,
			"assessment_result": row.name,
			"student": row.student,
			"student_name": row.student_name,
			"student_group": row.student_group,
			"has_answer_sheet": bool(row.custom_answer_sheet),
			"answer_sheet": row.get("custom_answer_sheet"),
			"status": row.custom_ai_evaluation_status or "Not Started",
			"marks": row.get("custom_ai_marks"),
			"total_marks": row.get("custom_ai_total_marks"),
			"percentage": row.get("custom_ai_percentage"),
			"error": row.get("custom_ai_error"),
		}
		for row in rows
	]


def get_result_review(result_name):
	require_teacher()
	result = check_doc(frappe.get_doc("Assessment Result", result_name), "read")
	try:
		details = json.loads(result.custom_ai_evaluation_details or "{}")
	except (TypeError, ValueError) as exc:
		raise ProviderError("This Assessment Result does not contain valid evaluation details.") from exc
	return {
		"name": result.name,
		"student": result.student,
		"student_name": result.student_name,
		"course": result.course,
		"assessment_plan": result.assessment_plan,
		"status": result.custom_ai_evaluation_status,
		"marks": result.custom_ai_marks,
		"total_marks": result.custom_ai_total_marks,
		"percentage": result.custom_ai_percentage,
		"answer_sheet": result.custom_answer_sheet,
		"feedback": result.custom_ai_feedback,
		"details": details,
	}


def review_result(result_name, question_changes=None, approve=False):
	require_teacher()
	result = check_doc(frappe.get_doc("Assessment Result", result_name), "write")
	if result.custom_ai_evaluation_status not in ("Pending Review", "Completed"):
		frappe.throw("Only completed evaluations awaiting review can be approved.")
	if approve and cint(result.custom_ai_requires_moderation):
		if not {"Head Examiner", "Exam Controller", "System Manager"} & get_roles():
			frappe.throw("This evaluation requires approval by a Head Examiner or Exam Controller.")
	try:
		details = json.loads(result.custom_ai_evaluation_details or "{}")
	except (TypeError, ValueError) as exc:
		raise ProviderError("This Assessment Result does not contain valid evaluation details.") from exc
	questions = details.get("questions")
	if not isinstance(questions, list):
		frappe.throw("This evaluation has no question-wise details.")
	if isinstance(question_changes, str):
		try:
			question_changes = json.loads(question_changes or "[]")
		except ValueError as exc:
			frappe.throw("Question review changes must be valid JSON.")
	if not isinstance(question_changes or [], list):
		frappe.throw("Question review changes must be a list.")
	question_numbers = {str(question["question_number"]) for question in questions}
	if any(
		not isinstance(item, dict) or str(item.get("question_number")) not in question_numbers
		for item in (question_changes or [])
	):
		frappe.throw("Question review changes contain an unknown or invalid question.")
	changes = {
		str(item.get("question_number")): item
		for item in (question_changes or [])
		if isinstance(item, dict)
	}
	for question in questions:
		change = changes.get(str(question["question_number"]))
		if not change:
			continue
		try:
			marks = float(change.get("awarded_marks", question["awarded_marks"]))
		except (TypeError, ValueError):
			frappe.throw(f"Invalid marks for question {question['question_number']}.")
		if not math.isfinite(marks):
			frappe.throw(f"Marks for question {question['question_number']} must be a finite number.")
		maximum = flt(question.get("maximum_marks"))
		if marks < 0 or marks > maximum:
			frappe.throw(
				f"Marks for question {question['question_number']} must be between 0 and {maximum:g}."
			)
		if "teacher_override" not in question:
			question["teacher_override"] = {
				"previous_marks": question.get("awarded_marks"),
				"previous_feedback": question.get("feedback"),
				"changed_by": frappe.session.user,
				"changed_on": now(),
			}
		question["awarded_marks"] = round(marks, 2)
		if "feedback" in change:
			question["feedback"] = str(change["feedback"] or "")[:3000]
		question["teacher_review_required"] = False

	maximum = round(sum(flt(item.get("maximum_marks")) for item in questions), 2)
	awarded = round(sum(flt(item.get("awarded_marks")) for item in questions), 2)
	review_question_count = sum(bool(item.get("teacher_review_required")) for item in questions)
	details["teacher_reviewed_by"] = frappe.session.user
	details["teacher_reviewed_on"] = now()
	frappe.db.set_value(
		"Assessment Result",
		result_name,
		{
			"custom_ai_evaluation_status": "Approved" if approve else "Pending Review",
			"custom_ai_review_question_count": review_question_count,
			"custom_ai_marks": awarded,
			"custom_ai_total_marks": maximum,
			"custom_ai_percentage": round(awarded / maximum * 100, 2) if maximum else 0,
			"custom_ai_feedback": "\n".join(
				f"Q{item['question_number']}: {item.get('feedback', '')}" for item in questions
			)[:10000],
			"custom_ai_evaluation_details": json.dumps(details, ensure_ascii=False),
			"custom_ai_reviewed_by": frappe.session.user if approve else None,
			"custom_ai_reviewed_on": now() if approve else None,
			"custom_ai_moderated_by": frappe.session.user if approve and cint(result.custom_ai_requires_moderation) else None,
			"custom_ai_moderated_on": now() if approve and cint(result.custom_ai_requires_moderation) else None,
		},
		update_modified=False,
	)
	return {
		"status": "approved" if approve else "saved",
		"result": result_name,
		"marks": awarded,
		"total_marks": maximum,
		"percentage": round(awarded / maximum * 100, 2) if maximum else 0,
	}


def dashboard_data(filters=None):
	require_teacher()
	filters = filters or {}
	plan_filters = {}
	result_filters = {}
	if filters.get("academic_year"):
		plan_filters["academic_year"] = filters["academic_year"]
		result_filters["academic_year"] = filters["academic_year"]
	if filters.get("program"):
		plan_filters["program"] = filters["program"]
		result_filters["program"] = filters["program"]
	if filters.get("course"):
		plan_filters["course"] = filters["course"]
		result_filters["course"] = filters["course"]
	if filters.get("assessment_plan"):
		plan_filters["name"] = filters["assessment_plan"]
		result_filters["assessment_plan"] = filters["assessment_plan"]
	if filters.get("student_group"):
		plan_filters["student_group"] = filters["student_group"]
		result_filters["student_group"] = filters["student_group"]
	if filters.get("student"):
		result_filters["student"] = filters["student"]
	if filters.get("evaluation_status"):
		result_filters["custom_ai_evaluation_status"] = filters["evaluation_status"]
	plans = frappe.get_list(
		"Assessment Plan",
		filters=plan_filters,
		fields=[
			"name", "assessment_name", "course", "program", "academic_year", "student_group",
			"maximum_assessment_score", "custom_question_paper", "custom_question_paper_status",
			"custom_question_count", "custom_question_paper_error",
		],
		order_by="modified desc",
		limit_page_length=500,
	)
	course_names = {plan.course for plan in plans if plan.course}
	course_filters = {"name": ["in", list(course_names)]} if course_names else {}
	courses = frappe.get_list(
		"Course",
		filters=course_filters,
		fields=[
			"name", "course_name", "custom_syllabus_file", "custom_syllabus_status",
			"custom_syllabus_chunks", "custom_syllabus_last_processed", "custom_syllabus_error",
			"custom_syllabus_embedding_model",
		],
		order_by="modified desc",
		limit_page_length=500,
	)
	results = frappe.get_list(
		"Assessment Result",
		filters=result_filters,
		fields=[
			"name", "student", "student_name", "course", "program", "academic_year", "student_group",
			"assessment_plan", "custom_answer_sheet", "custom_ai_evaluation_status", "custom_ai_marks",
			"custom_ai_review_question_count", "custom_ai_total_marks", "custom_ai_percentage",
			"custom_ai_error", "custom_ai_job_id", "modified",
		],
		order_by="modified desc",
		limit_page_length=1000,
	)
	evaluations = [
		row for row in results
		if row.custom_ai_evaluation_status not in (None, "", "Not Started")
	]
	status_counts = {}
	for row in results:
		status = row.custom_ai_evaluation_status or "Not Started"
		status_counts[status] = status_counts.get(status, 0) + 1
	averages = {}
	assessment_averages = {}
	for row in evaluations:
		if row.custom_ai_evaluation_status != "Approved":
			continue
		if not row.course:
			continue
		averages.setdefault(row.course, []).append(flt(row.custom_ai_percentage))
		if row.assessment_plan:
			assessment_averages.setdefault(row.assessment_plan, []).append(flt(row.custom_ai_percentage))
	course_titles = {course.name: course.course_name or course.name for course in courses}
	return {
		"counts": {
			"courses_with_syllabuses": sum(bool(course.custom_syllabus_file) for course in courses),
			"syllabuses_completed": sum(course.custom_syllabus_status == "Completed" for course in courses),
			"syllabuses_pending": sum(course.custom_syllabus_status in ("Queued", "Processing") for course in courses),
			"assessment_plans_with_papers": sum(bool(plan.custom_question_paper) for plan in plans),
			"answer_sheets": sum(bool(row.custom_answer_sheet) for row in results),
			"evaluations_pending_review": status_counts.get("Pending Review", 0),
			"approved_evaluations": status_counts.get("Approved", 0),
			"published_evaluations": status_counts.get("Approved", 0),
			"evaluated_sheets": len(evaluations),
		},
		"syllabuses": courses,
		"papers": plans,
		"sheets": results,
		"evaluations": evaluations,
		"analytics": {
			"course_averages": [
				{
					"course": course_titles.get(course, course),
					"average_percentage": round(sum(values) / len(values), 2),
				}
				for course, values in averages.items()
			],
			"assessment_averages": [
				{
					"assessment_plan": plan,
					"average_percentage": round(sum(values) / len(values), 2),
				}
				for plan, values in assessment_averages.items()
			],
		},
	}
