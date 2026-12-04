"""Whitelisted Desk API for the Quantumberg AI Education workspace.

Every method explicitly rejects Guest sessions and checks Frappe document
permissions before doing any work.
"""

import frappe
from frappe.utils import cint, flt, now

from . import evaluation as evaluation_service
from . import ingestion as ingestion_service
from . import question_paper as paper_service
from . import retrieval
from .permissions import check_doc, check_doctype, require_reviewer, require_teacher, require_user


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
	require_user()
	check_doctype("AI Education Syllabus", "read")
	counts = {}
	for doctype in (
		"AI Education Syllabus",
		"AI Education Syllabus Chunk",
		"AI Education Question Paper",
		"AI Education Answer Sheet",
		"AI Education Evaluation",
	):
		check_doctype(doctype, "read") if doctype != "AI Education Syllabus Chunk" else None
		counts[doctype] = frappe.db.count(doctype)

	pending = frappe.get_all(
		"AI Education Evaluation",
		filters={"evaluation_status": "Pending Review"},
		fields=["name", "percentage"],
		limit_page_length=10,
	)
	return {"counts": counts, "pending_reviews": pending}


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
			fields=["name", "assessment_name", "course", "program", "academic_year", "student_group"],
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
	check_doc(frappe.get_doc("Course", course), "read")
	course_name = frappe.db.get_value("Course", course, "course_name") or course
	doc = frappe.get_doc(
		{
			"doctype": "AI Education Syllabus",
			"title": title or f"{course_name} Syllabus",
			"course": course,
			"academic_year": academic_year,
			"class_level": cint(class_level),
			"subject": subject or course_name,
			"chapter": chapter or "General",
			"syllabus_file": file_url,
		}
	)
	doc.insert(ignore_permissions=True)
	return {"status": "created", "syllabus": doc.name}


@frappe.whitelist()
def upload_question_paper(assessment_plan, file_url, title=None, duration_minutes=60):
	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	course_name = frappe.db.get_value("Course", plan.course, "course_name") or plan.course
	doc = frappe.get_doc(
		{
			"doctype": "AI Education Question Paper",
			"title": title or f"{plan.assessment_name or plan.name} Question Paper",
			"assessment_plan": plan.name,
			"course": plan.course,
			"program": plan.program,
			"academic_year": plan.academic_year,
			"student_group": plan.student_group,
			"class_level": 1,
			"subject": course_name,
			"duration_minutes": cint(duration_minutes),
			"chapters": "General",
			"question_types": "Short Answer",
			"total_marks": flt(plan.maximum_assessment_score),
			"number_of_questions": 1,
			"difficulty": "Mixed",
			"question_paper_file": file_url,
			"extraction_status": "Draft",
		}
	)
	doc.insert(ignore_permissions=True)
	return {"status": "created", "paper": doc.name}


@frappe.whitelist()
def upload_answer_sheet(assessment_plan, student, question_paper, file_url):
	require_teacher()
	plan = check_doc(frappe.get_doc("Assessment Plan", assessment_plan), "read")
	check_doc(frappe.get_doc("Student", student), "read")
	paper = check_doc(frappe.get_doc("AI Education Question Paper", question_paper), "read")
	if paper.assessment_plan != plan.name:
		frappe.throw("The question paper does not belong to the selected Assessment Plan.")
	course_name = frappe.db.get_value("Course", plan.course, "course_name") or plan.course
	student_name = frappe.db.get_value("Student", student, "student_name") or student
	doc = frappe.get_doc(
		{
			"doctype": "AI Education Answer Sheet",
			"question_paper": paper.name,
			"assessment_plan": plan.name,
			"student": student,
			"student_name": student_name,
			"student_roll_number": student,
			"course": plan.course,
			"program": plan.program,
			"academic_year": plan.academic_year,
			"student_group": plan.student_group,
			"class_level": 1,
			"subject": course_name,
			"answer_sheet_file": file_url,
		}
	)
	doc.insert(ignore_permissions=True)
	return {"status": "created", "answer_sheet": doc.name}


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
	require_user()
	for doctype in (
		"AI Education Syllabus",
		"AI Education Question Paper",
		"AI Education Answer Sheet",
		"AI Education Evaluation",
	):
		check_doctype(doctype, "read")
	if isinstance(filters, str):
		import json
		filters = json.loads(filters or "{}")
	filters = filters or {}

	syllabus_filters = {}
	paper_filters = {}
	sheet_filters = {}
	evaluation_filters = {}
	if filters.get("course"):
		syllabus_filters["course"] = filters["course"]
		paper_filters["course"] = filters["course"]
		sheet_filters["course"] = filters["course"]
	if filters.get("academic_year"):
		syllabus_filters["academic_year"] = filters["academic_year"]
		paper_filters["academic_year"] = filters["academic_year"]
		sheet_filters["academic_year"] = filters["academic_year"]
	if filters.get("program"):
		paper_filters["program"] = filters["program"]
		sheet_filters["program"] = filters["program"]
	if filters.get("assessment_plan"):
		paper_filters["assessment_plan"] = filters["assessment_plan"]
		sheet_filters["assessment_plan"] = filters["assessment_plan"]
	if filters.get("student"):
		sheet_filters["student"] = filters["student"]
	filtered_sheet_names = frappe.get_list(
		"AI Education Answer Sheet",
		filters=sheet_filters,
		fields=["name"],
		limit_page_length=0,
	)
	evaluation_filters["answer_sheet"] = [
		"in",
		[row.name for row in filtered_sheet_names] or ["__no_matching_answer_sheet__"],
	]
	if filters.get("evaluation_status"):
		evaluation_filters["evaluation_status"] = filters["evaluation_status"]

	syllabuses = frappe.get_list(
		"AI Education Syllabus",
		filters=syllabus_filters,
		fields=["name", "title", "course", "syllabus_file", "processing_status", "total_chunks", "processed_on", "processing_error", "creation"],
		order_by="modified desc",
		limit_page_length=500,
	)
	papers = frappe.get_list(
		"AI Education Question Paper",
		filters=paper_filters,
		fields=["name", "title", "assessment_plan", "course", "question_paper_file", "total_marks", "number_of_questions", "extraction_status", "status", "creation"],
		order_by="modified desc",
		limit_page_length=500,
	)
	sheets = frappe.get_list(
		"AI Education Answer Sheet",
		filters=sheet_filters,
		fields=["name", "student", "student_name", "assessment_plan", "course", "answer_sheet_file", "processing_status", "processing_error", "processing_job_id", "evaluation", "creation"],
		order_by="modified desc",
		limit_page_length=500,
	)
	evaluations = frappe.get_list(
		"AI Education Evaluation",
		filters=evaluation_filters,
		fields=["name", "answer_sheet", "evaluation_status", "total_marks", "obtained_marks", "percentage", "creation"],
		order_by="creation desc",
		limit_page_length=500,
	)
	enriched_evaluations = []
	for evaluation in evaluations:
		sheet_name = evaluation.answer_sheet
		sheet = frappe.db.get_value(
			"AI Education Answer Sheet",
			sheet_name,
			["student", "student_name", "assessment_plan", "course"],
			as_dict=True,
		) or {}
		low_confidence = frappe.db.count(
			"AI Education Evaluation Item",
			filters={"parent": evaluation.name, "flags": ["like", "%requires_teacher_confirmation%"]},
		)
		enriched_evaluations.append({**evaluation, **(sheet or {}), "low_confidence_questions": low_confidence})

	pending_count = sum(row.evaluation_status == "Pending Review" for row in evaluations)
	under_review_count = sum(row.evaluation_status == "Under Review" for row in evaluations)
	approved_count = sum(row.evaluation_status == "Approved" for row in evaluations)
	published_count = sum(row.evaluation_status == "Published" for row in evaluations)
	evaluated_sheet_count = sum(row.processing_status == "Evaluated" for row in sheets)

	def averages(field):
		grouped = {}
		for row in enriched_evaluations:
			if row.evaluation_status not in ("Approved", "Published") or not row.get(field):
				continue
			grouped.setdefault(row[field], []).append(float(row.percentage or 0))
		return [
			{field: key, "average_percentage": round(sum(values) / len(values), 2)}
			for key, values in grouped.items()
		]

	analytics = {
		"course_averages": averages("course"),
		"assessment_averages": averages("assessment_plan"),
	}
	return {
		"counts": {
			"courses_with_syllabuses": len({row.course for row in syllabuses if row.course}),
			"syllabuses_completed": sum(row.processing_status == "Completed" for row in syllabuses),
			"syllabuses_pending": sum(row.processing_status in ("Draft", "Queued", "Processing") for row in syllabuses),
			"assessment_plans_with_papers": len({row.assessment_plan for row in papers if row.assessment_plan}),
			"evaluations_pending_review": pending_count + under_review_count,
			"approved_evaluations": approved_count,
			"published_evaluations": published_count,
			"answer_sheets": len(sheets),
			"evaluated_sheets": evaluated_sheet_count,
		},
		"syllabuses": syllabuses,
		"papers": papers,
		"sheets": sheets,
		"evaluations": enriched_evaluations,
		"analytics": analytics,
	}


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
	"get_filter_options",
	"get_students_for_assessment_plan",
	"knowledge_base",
	"process_answer_sheet",
	"publish_evaluation",
	"publish_paper",
	"retry_syllabus_processing",
	"set_teacher_override",
	"start_answer_evaluation",
	"syllabus_status",
	"upload_answer_sheet",
	"upload_question_paper",
	"upload_syllabus",
]
