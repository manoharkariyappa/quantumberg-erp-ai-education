import frappe
from frappe.model.document import Document
from frappe.utils import cint

from quantumberg_ai.services.ai_education import documents


class AIEducationSyllabus(Document):
	def validate(self):
		self.class_level = cint(self.class_level)
		if not 1 <= self.class_level <= 10:
			frappe.throw("Class level must be between 1 and 10.")

		if self.course:
			course_name = frappe.db.get_value("Course", self.course, "name")
			if not course_name:
				frappe.throw("The selected Course does not exist.")

		if self.is_new() or self.has_value_changed("syllabus_file"):
			data, file_name, mime_type = documents.read_upload(file_url=self.syllabus_file)
			documents.validate_upload(file_name, data, mime_type)
			self.content_hash = documents.content_hash(data)
			self.source_file_name = file_name
			self.file_size = len(data)

		self._validate_duplicate()

	def _validate_duplicate(self):
		if not self.content_hash:
			return
		existing = frappe.db.get_value(
			"AI Education Syllabus",
			{"content_hash": self.content_hash, "name": ["!=", self.name or ""]},
			"name",
		)
		if existing:
			frappe.throw(
				f"This file has already been uploaded as {existing}. Duplicate ingestion is blocked."
			)
