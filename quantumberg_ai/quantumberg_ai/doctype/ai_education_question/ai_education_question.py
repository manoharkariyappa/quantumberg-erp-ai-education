import frappe
from frappe.model.document import Document
from frappe.utils import cint


class AIEducationQuestion(Document):
    def validate(self):
        self.question_number = cint(self.question_number)
        self.marks = cint(self.marks)

        if self.question_number <= 0:
            frappe.throw("Question number must be greater than zero.")

        if self.marks <= 0:
            frappe.throw("Question marks must be greater than zero.")

        if not self.question_text or not self.question_text.strip():
            frappe.throw("Question text is required.")

        if not self.model_answer or not self.model_answer.strip():
            frappe.throw("Model answer is required.")

        if not self.marking_rubric or not self.marking_rubric.strip():
            frappe.throw("Marking rubric is required.")
