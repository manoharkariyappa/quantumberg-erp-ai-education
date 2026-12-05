from unittest.mock import patch

import frappe

from frappe.tests.utils import FrappeTestCase

from quantumberg_ai.services.ai_education import native_workflow
from quantumberg_ai.services.ai_education.evaluation import (
	enqueue_answer_processing,
	sanitize_student_text,
)
from quantumberg_ai.services.ai_education.llm import ProviderError


class TestAIEducationIntegration(FrappeTestCase):
	def test_sanitize_student_text_removes_identity(self):
		sheet = frappe._dict(
			student_name="Jane Doe",
			student_roll_number="ROLL-42",
		)
		text = sanitize_student_text(
			"Name: Jane Doe\nRoll Number: ROLL-42\nAnswer: 2 is even.",
			sheet,
		)
		self.assertNotIn("Jane Doe", text)
		self.assertNotIn("ROLL-42", text)
		self.assertIn("2 is even", text)

	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.enqueue")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.get_doc")
	def test_answer_evaluation_uses_default_queue(self, get_doc, set_value, enqueue):
		sheet = frappe._dict(name="ANS-1", processing_status="Draft")
		sheet.check_permission = lambda _permission: None
		get_doc.return_value = sheet

		result = enqueue_answer_processing("ANS-1")

		self.assertEqual(result["status"], "queued")
		self.assertEqual(enqueue.call_args.kwargs["queue"], "default")
		self.assertEqual(enqueue.call_args.kwargs["sheet_name"], "ANS-1")
		set_value.assert_called_once()

	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.enqueue")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.get_doc")
	def test_queued_answer_can_be_retried_with_a_new_job(self, get_doc, set_value, enqueue):
		sheet = frappe._dict(
			name="ANS-1",
			processing_status="Queued",
			processing_job_id="old-queued-job",
		)
		sheet.check_permission = lambda _permission: None
		get_doc.return_value = sheet

		result = enqueue_answer_processing("ANS-1", retry_queued=True)

		self.assertEqual(result["status"], "queued")
		self.assertNotEqual(result["job_id"], "old-queued-job")
		self.assertEqual(enqueue.call_args.kwargs["queue"], "default")
		set_value.assert_called_once()

	@patch("quantumberg_ai.services.ai_education.native_workflow.retrieve_course_chunks", return_value=[])
	def test_answer_without_syllabus_evidence_is_not_ai_graded(self, _retrieve):
		result = native_workflow._evaluate_question(
			"COURSE-1",
			{
				"question_number": "1",
				"question_type": "Short answer",
				"question_text": "Explain the concept.",
				"maximum_marks": 4,
			},
			{"student_answer": "An answer", "ocr_confidence": 0.9},
			[],
		)

		self.assertEqual(result["awarded_marks"], 0)
		self.assertFalse(result["reference_answer"])
		self.assertTrue(result["teacher_review_required"])
		self.assertIn("insufficient_syllabus_support", result["flags"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.embedding_model_key", return_value="Google AI Studio:gemini-embedding-001:768")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.db.commit")
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow._extract_file_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	def test_unchanged_syllabus_retry_clears_processing_job(
		self, get_doc, extract_file_text, set_status, _commit, _embedding_model_key
	):
		get_doc.return_value = frappe._dict(
			custom_syllabus_job_id="job-1",
			custom_syllabus_file="/private/files/syllabus.pdf",
			custom_syllabus_hash="same-hash",
			custom_syllabus_embedding_model="Google AI Studio:gemini-embedding-001:768",
			custom_syllabus_chunks=4,
		)
		extract_file_text.return_value = {"file_hash": "same-hash"}

		result = native_workflow.process_course_syllabus("COURSE-1", "job-1")

		self.assertEqual(result["status"], "skipped")
		self.assertEqual(set_status.call_args.args[3], "Completed")
		self.assertIsNone(set_status.call_args.kwargs["custom_syllabus_job_id"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.db.commit")
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow._extract_file_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	def test_unchanged_question_paper_retry_clears_processing_job(
		self, get_doc, extract_file_text, set_status, _commit
	):
		get_doc.return_value = frappe._dict(
			custom_question_paper_job_id="job-1",
			custom_question_paper="/private/files/paper.pdf",
			custom_question_paper_hash="same-hash",
			custom_question_count=3,
		)
		extract_file_text.return_value = {"file_hash": "same-hash"}

		result = native_workflow.process_assessment_plan_paper("PLAN-1", "job-1")

		self.assertEqual(result["status"], "skipped")
		self.assertEqual(set_status.call_args.args[3], "Extracted")
		self.assertIsNone(set_status.call_args.kwargs["custom_question_paper_job_id"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_list", return_value=[])
	def test_individual_result_lookup_is_limited_to_plan_group(self, get_list):
		plan = frappe._dict(name="PLAN-1", student_group="GROUP-1")

		native_workflow._assessment_results(plan, "Individual Student", "STUDENT-1")

		self.assertEqual(get_list.call_args.kwargs["filters"]["student_group"], "GROUP-1")

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.enqueue", side_effect=RuntimeError("queue unavailable"))
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow.check_doc", side_effect=lambda doc, _permission: doc)
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	@patch("quantumberg_ai.services.ai_education.native_workflow.require_teacher")
	def test_syllabus_enqueue_failure_sets_failed_status(
		self, _require_teacher, get_doc, _check_doc, set_status, _enqueue
	):
		get_doc.return_value = frappe._dict(
			name="COURSE-1",
			custom_syllabus_file="/private/files/syllabus.pdf",
			custom_syllabus_status="Not Processed",
		)

		with self.assertRaises(RuntimeError):
			native_workflow.enqueue_course_syllabus("COURSE-1")

		self.assertEqual(set_status.call_args.args[3], "Failed")
		self.assertIn("Could not queue processing", set_status.call_args.kwargs["custom_syllabus_error"])

	def test_unknown_extracted_question_type_fails_explicitly(self):
		with self.assertRaises(ProviderError):
			native_workflow._normalize_question_type("unrecognized")
