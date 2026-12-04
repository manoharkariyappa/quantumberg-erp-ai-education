import frappe
from frappe.model.document import Document
from frappe.utils import flt

from quantumberg_ai.services.ai_education.evaluation import compute_totals
from quantumberg_ai.services.ai_education.permissions import require_reviewer


class AIEducationEvaluation(Document):
    def validate(self):
        self.validate_items()
        compute_totals(self)
        self.validate_status()

    def validate_items(self):
        if not self.items:
            if self.evaluation_status in ("Approved", "Published"):
                frappe.throw("An evaluation without question-wise results cannot be approved.")
            return

        for item in self.items:
            maximum = flt(item.maximum_marks)
            awarded = flt(item.awarded_marks)
            final = flt(item.final_marks)

            if maximum < 0:
                frappe.throw("Maximum marks cannot be negative.")

            if awarded < 0 or awarded > maximum:
                frappe.throw(
                    f"AI marks for question {item.question_number} "
                    "must be between zero and maximum marks."
                )

            if final < 0 or final > maximum:
                frappe.throw(
                    f"Final marks for question {item.question_number} "
                    "must be between zero and maximum marks."
                )

            if item.confidence is not None and not 0 <= flt(item.confidence) <= 1:
                frappe.throw("AI confidence must be between 0 and 1.")

            if item.ocr_confidence is not None and not 0 <= flt(item.ocr_confidence) <= 1:
                frappe.throw("OCR confidence must be between 0 and 1.")

        if flt(self.obtained_marks) > flt(self.total_marks):
            frappe.throw("Obtained marks cannot exceed total marks.")

    def validate_status(self):
        if self.evaluation_status not in ("Approved", "Published"):
            return

        require_reviewer()

        if not self.items:
            frappe.throw("An evaluation without items cannot be approved.")

        unconfirmed = [
            str(item.question_number)
            for item in self.items
            if not item.teacher_confirmed
        ]

        if unconfirmed:
            frappe.throw(
                "Teacher confirmation is required for questions: "
                + ", ".join(unconfirmed[:20])
            )

        if self.evaluation_status == "Published":
            if not self.reviewed_by or not self.reviewed_on:
                frappe.throw("The evaluation must be reviewed before publication.")

            previous = self.get_doc_before_save()
            if not previous or previous.evaluation_status != "Approved":
                frappe.throw("Only an approved evaluation can be published.")
