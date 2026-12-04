import frappe
from frappe.model.document import Document
from frappe.utils import cint

from quantumberg_ai.services.ai_education import documents


class AIEducationAnswerSheet(Document):
	def validate(self):
		self.class_level = cint(self.class_level)
		if not 1 <= self.class_level <= 10:
			frappe.throw("Class level must be between 1 and 10.")

		if self.assessment_plan:
			plan = frappe.db.get_value(
				"Assessment Plan",
				self.assessment_plan,
				["course", "program", "academic_year", "student_group"],
				as_dict=True,
			)
			if not plan:
				frappe.throw("The selected Assessment Plan does not exist.")
			self.course = plan.course
			self.program = plan.program
			self.academic_year = plan.academic_year
			self.student_group = plan.student_group

		if self.assessment_plan and self.student:
			group = frappe.db.get_value("Student Group", self.student_group, "name") if self.student_group else None
			if group:
				in_group = frappe.db.exists(
					"Student Group Student",
					{"parent": group, "student": self.student},
				)
				if not in_group:
					frappe.throw("The selected student does not belong to this Assessment Plan's Student Group.")

		if self.student:
			student_name = frappe.db.get_value("Student", self.student, "student_name")
			if not student_name:
				frappe.throw("The selected Student does not exist.")
			self.student_name = student_name
			if not self.student_roll_number:
				self.student_roll_number = self.student

		if not self.assessment_plan and self.question_paper:
			self.assessment_plan = frappe.db.get_value(
				"AI Education Question Paper", self.question_paper, "assessment_plan"
			)

		if self.is_new() or self.has_value_changed("answer_sheet_file"):
			data, file_name, mime_type = documents.read_upload(file_url=self.answer_sheet_file)
			documents.validate_upload(file_name, data, mime_type)
			self.content_hash = documents.content_hash(data)
			self.source_file_name = file_name

		if self.processing_status == "Evaluated" and not self.evaluation:
			frappe.throw("An evaluated answer sheet must be linked to an evaluation.")

		if self.content_hash and self.assessment_plan and self.student:
			existing = frappe.db.get_value(
				"AI Education Answer Sheet",
				{
					"content_hash": self.content_hash,
					"assessment_plan": self.assessment_plan,
					"student": self.student,
					"name": ["!=", self.name or ""],
				},
				"name",
			)
			if existing:
				frappe.throw(
					f"This answer sheet has already been uploaded for this student and assessment as {existing}. "
					"Duplicate submissions are blocked."
				)
