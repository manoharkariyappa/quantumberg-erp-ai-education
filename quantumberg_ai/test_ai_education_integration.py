import frappe

from frappe.tests.utils import FrappeTestCase

from quantumberg_ai.services.ai_education.evaluation import sanitize_student_text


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
