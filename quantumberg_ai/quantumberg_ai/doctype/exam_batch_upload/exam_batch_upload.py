import io

import frappe
from frappe.model.document import Document
from frappe.utils.file_manager import save_file
from pypdf import PdfReader, PdfWriter


class ExamBatchUpload(Document):
	def after_insert(self):
		frappe.enqueue(
			"quantumberg_ai.quantumberg_ai.doctype.exam_batch_upload.exam_batch_upload.split_bulk_pdf",
			queue="long",
			timeout=900,
			enqueue_after_commit=True,
			batch_name=self.name,
		)


def extract_barcode_roll_no(page) -> str | None:
	"""Extract ROLL:<id> from a PDF page when PyMuPDF and pyzbar are available."""
	try:
		import fitz
		from PIL import Image
		from pyzbar.pyzbar import decode
	except ImportError:
		return None

	rect = page.rect
	header_clip = fitz.Rect(rect.width * 0.5, 0, rect.width, rect.height * 0.2)
	pix = page.get_pixmap(dpi=200, clip=header_clip)
	image = Image.open(io.BytesIO(pix.tobytes("png")))
	for item in decode(image):
		value = item.data.decode("utf-8").strip()
		if value.startswith("ROLL:"):
			return value.replace("ROLL:", "", 1).strip()
	return None


def split_bulk_pdf(batch_name: str):
	batch = frappe.get_doc("Exam Batch Upload", batch_name)
	batch.db_set("status", "Splitting")

	try:
		file_doc = frappe.get_doc("File", {"file_url": batch.bulk_pdf})
		full_path = file_doc.get_full_path()
		reader = PdfReader(full_path)
		created_count = 0

		try:
			import fitz

			scanned = fitz.open(full_path)
		except ImportError:
			scanned = None

		booklets = []
		current_roll = None
		current_pages = []
		for page_index, page in enumerate(reader.pages):
			detected_roll = extract_barcode_roll_no(scanned[page_index]) if scanned else None
			if detected_roll:
				if current_pages:
					booklets.append((current_roll, current_pages))
				current_roll = detected_roll
				current_pages = [page_index]
			else:
				current_pages.append(page_index)
		if current_pages:
			booklets.append((current_roll, current_pages))

		for index, (roll_no, pages) in enumerate(booklets, start=1):
			writer = PdfWriter()
			for page_index in pages:
				writer.add_page(reader.pages[page_index])
			output = io.BytesIO()
			writer.write(output)

			student_name = frappe.db.get_value("Student", {"name": roll_no}, "name") if roll_no else None
			if not student_name and roll_no:
				student_name = frappe.db.get_value("Student", {"roll_number": roll_no}, "name")
			if not student_name:
				student_name = frappe.db.get_value(
					"Assessment Result",
					{"assessment_plan": batch.assessment_plan, "student": ["like", f"%{roll_no}%"]},
					"student",
				) if roll_no else None

			if not student_name:
				continue

			results = frappe.get_list(
				"Assessment Result",
				filters={"assessment_plan": batch.assessment_plan, "student": student_name, "docstatus": ["!=", 2]},
				fields=["name"],
				limit_page_length=1,
			)
			if not results:
				continue

			result = frappe.get_doc("Assessment Result", results[0].name)
			saved_file = save_file(
				fname=f"{result.name}-answer-sheet.pdf",
				content=output.getvalue(),
				dt="Assessment Result",
				dn=result.name,
				is_private=1,
			)
			frappe.db.set_value(
				"Assessment Result",
				result.name,
				{
					"custom_answer_sheet": saved_file.file_url,
					"custom_ai_evaluation_status": "Not Started",
					"custom_ai_evaluator": batch.default_evaluator,
					"custom_ai_error": None,
				},
				update_modified=False,
			)
			created_count += 1

		batch.db_set({"status": "Completed", "scripts_created": created_count})
		frappe.db.commit()
	except Exception:
		batch.db_set("status", "Failed")
		frappe.log_error(frappe.get_traceback(), f"Bulk Split Failed: {batch_name}")
