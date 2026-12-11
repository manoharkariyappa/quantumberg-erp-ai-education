"""Whitelisted Desk API for the Quantumberg AI Education workspace.

Every method explicitly rejects Guest sessions and checks Frappe document
permissions before doing any work.
"""

import io
import re
import zipfile

import frappe
from pypdf import PdfReader, PdfWriter
from frappe.utils import cint, flt, now
from frappe.utils.file_manager import save_file

from . import evaluation as evaluation_service
from . import ingestion as ingestion_service
from . import native_workflow
from . import preprocessing as preprocessing_service
from . import question_paper as paper_service
from . import retrieval
from .documents import get_file_document, validate_upload
from .permissions import check_doc, check_doctype, require_reviewer, require_teacher, require_user
from .settings import get_max_file_size_mb


@frappe.whitelist()
def enqueue_syllabus_processing(syllabus):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Syllabus", syllabus), "write")
	return ingestion_service.enqueue_syllabus_processing(syllabus)


@frappe.whitelist()
def retry_syllabus_processing(syllabus):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Syllabus", syllabus), "write")
	return ingestion_service.retry_syllabus_processing(syllabus)


@frappe.whitelist()
def syllabus_status(syllabus):
	require_user()
	doc = check_doc(frappe.get_doc("AI Education Syllabus", syllabus), "read")
	return {
		"name": doc.name,
		"status": doc.processing_status,
		"error": doc.processing_error,
		"total_chunks": doc.total_chunks,
		"processed_on": doc.processed_on,
		"embedding_model": doc.embedding_model,
	}


@frappe.whitelist()
def knowledge_base(query="", class_level=None, subject=None, chapter=None, limit=10):
	"""Return only chunk metadata and text - never embeddings."""

	require_teacher()
	check_doctype("AI Education Syllabus", "read")
	chunks = retrieval.retrieve_relevant_chunks(
		query or subject or "syllabus",
		class_level=class_level,
		subject=subject,
		chapters=chapter,
		limit=limit,
	)
	return [
		{
			"chunk": item["name"],
			"syllabus": item["syllabus"],
			"source": item.get("syllabus_title"),
			"page": item.get("page_number"),
			"chapter": item.get("chapter"),
			"content": item["content"],
			"similarity": item["similarity"],
		}
		for item in chunks
	]


@frappe.whitelist()
def generate_questions(paper):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Question Paper", paper), "write")
	return paper_service.enqueue_paper_generation(paper)


@frappe.whitelist()
def approve_paper(paper, comments=""):
	require_teacher()
	doc = check_doc(frappe.get_doc("AI Education Question Paper", paper), "write")
	if doc.status != "Under Review":
		frappe.throw("Move the paper to Under Review before approving it.")
	if not doc.generated_questions:
		frappe.throw("A paper without questions cannot be approved.")
	doc.status = "Approved"
	doc.approved_by = frappe.session.user
	doc.approved_on = now()
	doc.review_notes = str(comments or "")[:3000]
	doc.save(ignore_permissions=True)
	return {"status": "approved", "paper": paper}


@frappe.whitelist()
def publish_paper(paper):
	require_reviewer()
	doc = check_doc(frappe.get_doc("AI Education Question Paper", paper), "write")
	if doc.status != "Approved":
		frappe.throw("Only approved question papers can be published.")
	doc.status = "Published"
	doc.save(ignore_permissions=True)
	return {"status": "published", "paper": paper}


@frappe.whitelist()
def process_answer_sheet(answer_sheet, retry_queued=0):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Answer Sheet", answer_sheet), "write")
	return evaluation_service.enqueue_answer_processing(
		answer_sheet, retry_queued=bool(cint(retry_queued))
	)


@frappe.whitelist()
def get_evaluation(evaluation):
	require_user()
	doc = check_doc(frappe.get_doc("AI Education Evaluation", evaluation), "read")
	return {
		"name": doc.name,
		"status": doc.evaluation_status,
		"total_marks": doc.total_marks,
		"obtained_marks": doc.obtained_marks,
		"percentage": doc.percentage,
		"overall_feedback": doc.overall_feedback,
		"items": [
			{
				"name": item.name,
				"question_number": item.question_number,
				"awarded_marks": item.awarded_marks,
				"final_marks": item.final_marks,
				"maximum_marks": item.maximum_marks,
				"feedback": item.ai_feedback,
				"flags": item.flags,
				"teacher_override": item.teacher_override,
			}
			for item in doc.items
		],
	}


@frappe.whitelist()
def set_teacher_override(item, marks, reason="", confirm=0):
	return evaluation_service.apply_teacher_override(item, marks, reason, bool(int(confirm or 0)))


@frappe.whitelist()
def confirm_ai_marks(item):
	return evaluation_service.confirm_ai_marks(item)


@frappe.whitelist()
def approve_evaluation(evaluation, comments=""):
	return evaluation_service.approve_evaluation(evaluation, comments)


@frappe.whitelist()
def publish_evaluation(evaluation):
	return evaluation_service.publish_evaluation(evaluation)


@frappe.whitelist()
def education_dashboard():
	return native_workflow.dashboard_data()


@frappe.whitelist()
def get_filter_options():
	"""Return native and AI records used by the dashboard controls."""
	require_user()
	for doctype in ("Academic Year", "Program", "Course", "Student Group", "Assessment Plan", "Student"):
		check_doctype(doctype, "read")
	return {
		"academic_years": frappe.get_list("Academic Year", fields=["name"], order_by="name desc", limit_page_length=500),
		"programs": frappe.get_list("Program", fields=["name", "program_name"], order_by="program_name", limit_page_length=500),
		"courses": frappe.get_list("Course", fields=["name", "course_name"], order_by="course_name", limit_page_length=500),
		"student_groups": frappe.get_list("Student Group", fields=["name", "student_group_name"], order_by="student_group_name", limit_page_length=500),
		"assessment_plans": frappe.get_list(
			"Assessment Plan",
			fields=[
				"name",
				"assessment_name",
				"course",
				"program",
				"academic_year",
				"student_group",
				"maximum_assessment_score",
				"custom_question_paper",
				"custom_question_paper_status",
				"custom_reference_answer_file",
			],
			order_by="schedule_date desc",
			limit_page_length=500,
		),
		"students": frappe.get_list("Student", fields=["name", "student_name"], order_by="student_name", limit_page_length=500),
	}


@frappe.whitelist()
def get_assessment_plan_context(assessment_plan):
	require_user()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	return {
		"name": plan.name,
		"assessment_name": plan.assessment_name,
		"course": plan.course,
		"program": plan.program,
		"academic_year": plan.academic_year,
		"academic_term": plan.academic_term,
		"student_group": plan.student_group,
		"maximum_assessment_score": plan.maximum_assessment_score,
		"reference_answer_file": plan.get("custom_reference_answer_file"),
		"assessment_group": plan.assessment_group,
		"criteria": [
			{"assessment_criteria": row.assessment_criteria, "maximum_score": row.maximum_score}
			for row in plan.assessment_criteria
		],
	}


@frappe.whitelist()
def get_students_for_assessment_plan(assessment_plan):
	require_user()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	if not plan.student_group:
		return frappe.get_all("Student", fields=["name", "student_name"], order_by="student_name")
	students = frappe.get_all(
		"Student Group Student",
		filters={"parent": plan.student_group},
		fields=["student", "student_name"],
		order_by="idx",
	)
	if not students:
		return frappe.get_all("Student", fields=["name", "student_name"], order_by="student_name")
	result = []
	for row in students:
		name = row.student
		title = row.student_name or frappe.db.get_value("Student", name, "student_name")
		result.append({"name": name, "student_name": title})
	return result


@frappe.whitelist()
def upload_syllabus(course, file_url, title=None, academic_year=None, class_level=1, subject=None, chapter="General"):
	require_teacher()
	doc = check_doc(frappe.get_doc("Course", course), "write")
	if not file_url:
		frappe.throw("Select a syllabus PDF.")
	get_file_document(file_url)
	doc.custom_syllabus_file = file_url
	doc.custom_syllabus_status = "Not Processed"
	doc.custom_syllabus_chunks = 0
	doc.custom_syllabus_last_processed = None
	doc.custom_syllabus_hash = None
	doc.custom_syllabus_embedding_model = None
	doc.custom_syllabus_error = None
	doc.custom_syllabus_job_id = None
	doc.save()
	return {"status": "uploaded", "course": doc.name}


@frappe.whitelist()
def upload_question_paper(assessment_plan, file_url, title=None, duration_minutes=60):
	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "write")
	if not file_url:
		frappe.throw("Select a PDF or image question paper.")
	file_doc = get_file_document(file_url)
	extension, _mime_type = validate_upload(file_doc.file_name, file_doc.get_content())
	if extension not in (".pdf", ".png", ".jpg", ".jpeg"):
		frappe.throw("Question papers must be PDF, PNG or JPEG files.")
	plan.custom_question_paper = file_url
	plan.custom_question_paper_status = "Not Processed"
	plan.custom_question_count = 0
	plan.custom_question_data = None
	plan.custom_question_paper_hash = None
	plan.custom_question_paper_error = None
	plan.custom_question_paper_job_id = None
	plan.save()
	return {"status": "uploaded", "assessment_plan": plan.name}


@frappe.whitelist()
def upload_answer_sheet(
	assessment_result=None,
	file_url=None,
	assessment_plan=None,
	student=None,
	question_paper=None,
):
	# Older Desk clients send a separate paper ID; native evaluation uses the paper on the plan.
	require_teacher()
	if not file_url:
		frappe.throw("Select a PDF or image answer sheet.")
	file_doc = get_file_document(file_url)
	extension, _mime_type = validate_upload(file_doc.file_name, file_doc.get_content())
	if extension not in (".pdf", ".png", ".jpg", ".jpeg"):
		frappe.throw("Answer sheets must be PDF, PNG or JPEG files.")
	if assessment_result:
		doc = check_doc(frappe.get_doc("Assessment Result", assessment_result), "write")
		if assessment_plan and doc.assessment_plan != assessment_plan:
			frappe.throw("The Assessment Result does not belong to the selected Assessment Plan.")
		if student and doc.student != student:
			frappe.throw("The Assessment Result does not belong to the selected Student.")
	else:
		if not assessment_plan or not student:
			frappe.throw("Select a Student Assessment Result, or provide both Assessment Plan and Student.")
		doc = _get_or_create_native_result(assessment_plan, student)

	values = {
		"custom_answer_sheet": file_url,
		"custom_ai_evaluation_status": "Not Started",
		"custom_ai_review_question_count": 0,
		"custom_ai_marks": 0,
		"custom_ai_total_marks": 0,
		"custom_ai_percentage": 0,
		"custom_ai_feedback": None,
		"custom_ai_evaluation_details": None,
		"custom_ai_error": None,
		"custom_ai_job_id": None,
		"custom_ai_reviewed_by": None,
		"custom_ai_reviewed_on": None,
		"custom_ai_evaluated_on": None,
		"custom_ai_review_mode": None,
		"custom_ai_preprocessed_pages": None,
		"custom_ai_preprocessing_status": "Not Started",
		"custom_ai_preprocessing_error": None,
	}
	frappe.db.set_value("Assessment Result", doc.name, values)
	return {"status": "uploaded", "assessment_result": doc.name}


@frappe.whitelist()
def upload_answer_sheets(assessment_result=None, file_urls=None, assessment_plan=None, student=None):
	"""Combine multiple PDF/image files into the answer sheet on one Assessment Result."""

	require_teacher()
	if isinstance(file_urls, str):
		file_urls = frappe.parse_json(file_urls)
	file_urls = list(file_urls or [])
	if not file_urls:
		frappe.throw("Select at least one PDF or image answer sheet.")
	if len(file_urls) > 30:
		frappe.throw("You can upload at most 30 answer sheet files at once.")

	if assessment_result:
		result = check_doc(frappe.get_doc("Assessment Result", assessment_result), "write")
		if assessment_plan and result.assessment_plan != assessment_plan:
			frappe.throw("The Assessment Result does not belong to the selected Assessment Plan.")
		if student and result.student != student:
			frappe.throw("The Assessment Result does not belong to the selected Student.")
	else:
		if not assessment_plan or not student:
			frappe.throw("Select a Student Assessment Result, or provide both Assessment Plan and Student.")
		result = _get_or_create_native_result(assessment_plan, student)

	writer = PdfWriter()
	total_bytes = 0
	source_file_docs = []
	for file_url in file_urls:
		file_doc = get_file_document(file_url)
		source_file_docs.append(file_doc)
		data = file_doc.get_content()
		if isinstance(data, str):
			data = data.encode("utf-8")
		extension, _mime_type = validate_upload(file_doc.file_name, data)
		if extension not in (".pdf", ".png", ".jpg", ".jpeg"):
			frappe.throw("Answer sheets must be PDF, PNG or JPEG files.")
		total_bytes += len(data)
		if total_bytes > 100 * 1024 * 1024:
			frappe.throw("The combined answer sheets exceed the 100 MB limit.")
		if extension == ".pdf":
			try:
				reader = PdfReader(io.BytesIO(data), strict=True)
				if reader.is_encrypted:
					frappe.throw(f"Remove the password from {file_doc.file_name} before uploading.")
				for page in reader.pages:
					writer.add_page(page)
			except Exception as exc:
				if isinstance(exc, frappe.ValidationError):
					raise
				frappe.throw(f"Could not read {file_doc.file_name} as a PDF.")
		else:
			try:
				from PIL import Image

				image = Image.open(io.BytesIO(data)).convert("RGB")
				image_pdf = io.BytesIO()
				image.save(image_pdf, format="PDF")
				reader = PdfReader(io.BytesIO(image_pdf.getvalue()))
				for page in reader.pages:
					writer.add_page(page)
			except Exception:
				frappe.throw(f"Could not read {file_doc.file_name} as an image.")

	if not writer.pages:
		frappe.throw("The selected files do not contain any answer sheet pages.")
	merged = io.BytesIO()
	writer.write(merged)
	attached_file = save_file(
		f"{result.student or result.name}-answer-sheets.pdf",
		merged.getvalue(),
		"Assessment Result",
		result.name,
		is_private=1,
	)
	for source_file in source_file_docs:
		frappe.db.set_value("File", source_file.name, {
			"attached_to_doctype": "Assessment Result",
			"attached_to_name": result.name,
		})
	frappe.db.set_value("Assessment Result", result.name, {
		"custom_answer_sheet": attached_file.file_url,
		"custom_ai_evaluation_status": "Not Started",
		"custom_ai_review_question_count": 0,
		"custom_ai_marks": 0,
		"custom_ai_total_marks": 0,
		"custom_ai_percentage": 0,
		"custom_ai_feedback": None,
		"custom_ai_evaluation_details": None,
		"custom_ai_error": None,
		"custom_ai_job_id": None,
		"custom_ai_reviewed_by": None,
		"custom_ai_reviewed_on": None,
		"custom_ai_evaluated_on": None,
		"custom_ai_review_mode": None,
		"custom_ai_preprocessed_pages": None,
		"custom_ai_preprocessing_status": "Not Started",
		"custom_ai_preprocessing_error": None,
	})
	return {"status": "uploaded", "assessment_result": result.name,
		"file_url": attached_file.file_url, "source_file_count": len(file_urls),
		"page_count": len(writer.pages)}


def _get_or_create_native_result(assessment_plan, student):
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	check_doc(frappe.get_doc("Student", student), "read")
	if plan.student_group and not frappe.db.exists(
		"Student Group Student",
		{"parent": plan.student_group, "student": student, "active": 1},
	):
		frappe.throw("The selected Student is not an active member of this Assessment Plan's Student Group.")
	results = frappe.get_list(
		"Assessment Result",
		filters={
			"assessment_plan": plan.name,
			"student": student,
			"docstatus": ["!=", 2],
		},
		fields=["name"],
		limit_page_length=1,
	)
	if results:
		return check_doc(frappe.get_doc("Assessment Result", results[0].name), "write")

	check_doctype("Assessment Result", "create")
	if not plan.assessment_criteria:
		frappe.throw("The Assessment Plan has no criteria to initialize a native Assessment Result.")
	doc = frappe.new_doc("Assessment Result")
	doc.update(
		{
			"assessment_plan": plan.name,
			"student": student,
			"student_group": plan.student_group,
			"course": plan.course,
			"program": plan.program,
			"academic_year": plan.academic_year,
			"academic_term": plan.academic_term,
			"assessment_group": plan.assessment_group,
			"grading_scale": plan.grading_scale,
			"maximum_score": plan.maximum_assessment_score,
			"details": [
				{
					"assessment_criteria": row.assessment_criteria,
					"maximum_score": row.maximum_score,
					"score": 0,
				}
				for row in plan.assessment_criteria
			],
		}
	)
	doc.insert()
	return check_doc(doc, "write")


def _match_student_from_filename(filename, students):
	stem = re.sub(r"[^a-z0-9]+", "", filename.rsplit("/", 1)[-1].rsplit(".", 1)[0].casefold())
	candidates = {}
	for student in students:
		for alias in (student.student, student.student_name or ""):
			normalized = re.sub(r"[^a-z0-9]+", "", alias.casefold())
			if len(normalized) >= 3 and stem.startswith(normalized):
				candidates[student.student] = max(candidates.get(student.student, 0), len(normalized))
	if not candidates:
		return None
	sorted_candidates = sorted(
		((length, student) for student, length in candidates.items()),
		reverse=True,
	)
	if len(sorted_candidates) > 1 and sorted_candidates[0][0] == sorted_candidates[1][0]:
		return None
	return sorted_candidates[0][1]


@frappe.whitelist()
def bulk_upload_answer_sheets(assessment_plan, file_url):
	"""Import ZIP entries named with the Student ID or Student Name into native results."""

	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	if not plan.student_group:
		frappe.throw("Bulk upload requires an Assessment Plan with a Student Group.")
	file_doc = get_file_document(file_url)
	if not file_doc.file_name.lower().endswith(".zip"):
		frappe.throw("Select a ZIP archive of student answer sheets.")
	archive_content = file_doc.get_content()
	if isinstance(archive_content, str):
		archive_content = archive_content.encode("utf-8")
	if len(archive_content) > get_max_file_size_mb() * 1024 * 1024:
		frappe.throw(f"The ZIP archive exceeds the {get_max_file_size_mb()} MB upload limit.")
	try:
		archive = zipfile.ZipFile(io.BytesIO(archive_content))
	except zipfile.BadZipFile:
		frappe.throw("The uploaded file is not a valid ZIP archive.")

	students = frappe.get_all(
		"Student Group Student",
		filters={"parent": plan.student_group, "active": 1},
		fields=["student", "student_name"],
		order_by="group_roll_number asc",
		limit_page_length=1000,
	)
	if not students:
		frappe.throw("No active students are enrolled in this Student Group.")
	members = [item for item in archive.infolist() if not item.is_dir()]
	if len(members) > 200:
		frappe.throw("A ZIP archive can contain at most 200 answer sheets.")
	total_size = sum(item.file_size for item in members)
	if total_size > 250 * 1024 * 1024:
		frappe.throw("The uncompressed answer sheets exceed the 250 MB import limit.")

	uploaded = []
	skipped = []
	seen_students = set()
	for item in members:
		filename = item.filename
		if filename.startswith("/") or ".." in filename.replace("\\", "/").split("/"):
			skipped.append({"file": filename, "reason": "unsafe_path"})
			continue
		student_name = _match_student_from_filename(filename, students)
		if not student_name:
			skipped.append({"file": filename, "reason": "student_not_matched"})
			continue
		if student_name in seen_students:
			skipped.append({"file": filename, "reason": "duplicate_student"})
			continue
		base_name = filename.rsplit("/", 1)[-1]
		try:
			data = archive.read(item)
			validate_upload(base_name, data)
		except (frappe.ValidationError, RuntimeError, zipfile.BadZipFile) as exc:
			skipped.append({"file": filename, "reason": str(exc)[:250]})
			continue

		result = _get_or_create_native_result(plan.name, student_name)
		attached_file = save_file(
			base_name,
			data,
			"Assessment Result",
			result.name,
			is_private=1,
		)
		frappe.db.set_value(
			"Assessment Result",
			result.name,
			{
				"custom_answer_sheet": attached_file.file_url,
				"custom_ai_evaluation_status": "Not Started",
				"custom_ai_review_question_count": 0,
				"custom_ai_marks": 0,
				"custom_ai_total_marks": 0,
				"custom_ai_percentage": 0,
				"custom_ai_feedback": None,
				"custom_ai_evaluation_details": None,
				"custom_ai_error": None,
				"custom_ai_job_id": None,
				"custom_ai_reviewed_by": None,
				"custom_ai_reviewed_on": None,
				"custom_ai_evaluated_on": None,
				"custom_ai_review_mode": None,
				"custom_ai_preprocessed_pages": None,
				"custom_ai_preprocessing_status": "Not Started",
				"custom_ai_preprocessing_error": None,
			},
		)
		uploaded.append({"student": student_name, "assessment_result": result.name})
		seen_students.add(student_name)

	return {
		"status": "uploaded",
		"assessment_plan": plan.name,
		"uploaded": uploaded,
		"skipped": skipped,
	}


@frappe.whitelist()
def extract_question_paper(paper):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Question Paper", paper), "write")
	return paper_service.enqueue_paper_extraction(paper)


@frappe.whitelist()
def start_answer_evaluation(answer_sheet, retry_queued=0):
	require_teacher()
	check_doc(frappe.get_doc("AI Education Answer Sheet", answer_sheet), "write")
	return evaluation_service.enqueue_answer_processing(
		answer_sheet, retry_queued=bool(cint(retry_queued))
	)


@frappe.whitelist()
def dashboard_data(filters=None):
	if isinstance(filters, str):
		import json
		filters = json.loads(filters or "{}")
	return native_workflow.dashboard_data(filters or {})


@frappe.whitelist()
def process_course_syllabus(course, retry_queued=0, force=0):
	return native_workflow.enqueue_course_syllabus(
		course,
		retry_queued=bool(cint(retry_queued)),
		force=bool(cint(force)),
	)


@frappe.whitelist()
def extract_native_question_paper(assessment_plan, retry_queued=0, force=0):
	return native_workflow.enqueue_assessment_plan_paper(
		assessment_plan,
		retry_queued=bool(cint(retry_queued)),
		force=bool(cint(force)),
	)


@frappe.whitelist()
def generate_native_evaluation(assessment_plan, mode, student=None, retry_queued=0, force=0):
	return native_workflow.generate_ai_evaluation(
		assessment_plan,
		mode,
		student=student,
		retry_queued=bool(cint(retry_queued)),
		force=bool(cint(force)),
	)


@frappe.whitelist()
def get_native_result_roster(assessment_plan, mode, student=None):
	return native_workflow.get_result_roster(assessment_plan, mode, student)


@frappe.whitelist()
def get_cohort_analysis(assessment_plan):
	require_teacher()
	return native_workflow.get_cohort_analysis(assessment_plan)


@frappe.whitelist()
def get_native_result_review(assessment_result):
	return native_workflow.get_result_review(assessment_result)


@frappe.whitelist()
def prepare_native_answer_sheet_pages(assessment_result):
	require_teacher()
	check_doc(frappe.get_doc("Assessment Result", assessment_result), "write")
	return preprocessing_service.enqueue_assessment_result_preprocessing(assessment_result)


@frappe.whitelist()
def review_native_result(assessment_result, question_changes=None, approve=0):
	return native_workflow.review_result(
		assessment_result,
		question_changes=question_changes,
		approve=bool(cint(approve)),
	)


__all__ = [
	"approve_evaluation",
	"approve_paper",
	"confirm_ai_marks",
	"dashboard_data",
	"education_dashboard",
	"enqueue_syllabus_processing",
	"extract_question_paper",
	"generate_questions",
	"get_assessment_plan_context",
	"get_evaluation",
	"get_cohort_analysis",
	"get_filter_options",
	"get_students_for_assessment_plan",
	"get_native_result_review",
	"get_native_result_roster",
	"prepare_native_answer_sheet_pages",
	"knowledge_base",
	"process_answer_sheet",
	"process_course_syllabus",
	"publish_evaluation",
	"publish_paper",
	"review_native_result",
	"retry_syllabus_processing",
	"set_teacher_override",
	"start_answer_evaluation",
	"generate_native_evaluation",
	"extract_native_question_paper",
	"bulk_upload_answer_sheets",
	"syllabus_status",
	"upload_answer_sheet",
	"upload_answer_sheets",
	"upload_question_paper",
	"upload_syllabus",
]
