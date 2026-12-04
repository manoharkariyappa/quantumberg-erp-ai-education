from unittest.mock import patch

import frappe

from frappe.tests.utils import FrappeTestCase

from quantumberg_ai.services.ai_education.evaluation import (
	enqueue_answer_processing,
	sanitize_student_text,
)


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
