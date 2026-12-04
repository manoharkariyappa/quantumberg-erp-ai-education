import frappe
from frappe.model.document import Document
from frappe.utils import flt


class AIEducationEvaluationItem(Document):
    def validate(self):
        maximum = flt(self.maximum_marks)
        awarded = flt(self.awarded_marks)
        final = flt(self.final_marks)

        if maximum < 0:
            frappe.throw("Maximum marks cannot be negative.")

        if awarded < 0 or awarded > maximum:
            frappe.throw("AI awarded marks must be between zero and maximum marks.")

        if final < 0 or final > maximum:
            frappe.throw("Final marks must be between zero and maximum marks.")

        if self.confidence is not None and not 0 <= flt(self.confidence) <= 1:
            frappe.throw("AI confidence must be between 0 and 1.")

        if self.ocr_confidence is not None and not 0 <= flt(self.ocr_confidence) <= 1:
            frappe.throw("OCR confidence must be between 0 and 1.")

        if self.teacher_override and not self.override_by:
            frappe.throw("Teacher override must be recorded through the teacher override workflow.")
