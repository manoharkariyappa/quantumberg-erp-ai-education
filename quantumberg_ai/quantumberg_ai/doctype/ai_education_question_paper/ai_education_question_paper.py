import frappe
from frappe.model.document import Document
from frappe.utils import cint

from quantumberg_ai.services.ai_education.permissions import require_reviewer, require_teacher


class AIEducationQuestionPaper(Document):
	def validate(self):
		if self.assessment_plan:
			plan = frappe.db.get_value(
				"Assessment Plan",
				self.assessment_plan,
				["course", "program", "academic_year", "student_group", "maximum_assessment_score"],
				as_dict=True,
			)
			if not plan:
				frappe.throw("The selected Assessment Plan does not exist.")
			self.course = plan.course
			self.program = plan.program
			self.academic_year = plan.academic_year
			self.student_group = plan.student_group
			if cint(self.total_marks) <= 0:
				self.total_marks = cint(plan.maximum_assessment_score)

		self.class_level = cint(self.class_level)
		if not 1 <= self.class_level <= 10:
			frappe.throw("Class level must be between 1 and 10.")
		if cint(self.total_marks) <= 0 or cint(self.number_of_questions) <= 0:
			frappe.throw("Total marks and number of questions must be positive.")
		if cint(self.duration_minutes) <= 0:
			frappe.throw("Duration must be positive.")

		if self.status in ("Approved", "Published"):
			if not self.generated_questions:
				frappe.throw("A paper without questions cannot be approved or published.")
			total = sum(float(item.marks or 0) for item in self.generated_questions)
			if abs(total - float(self.total_marks)) > 0.001:
				frappe.throw("Question marks do not add up to the requested total marks.")
			for item in self.generated_questions:
				if not item.model_answer or not item.marking_rubric:
					frappe.throw("Every question needs a model answer and a marking rubric.")
			if self.status == "Approved":
				require_teacher()
			else:
				require_reviewer()
				if not self.approved_by or not self.approved_on:
					frappe.throw("The paper must be approved before it can be published.")
