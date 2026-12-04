import json

import frappe
from frappe.model.document import Document
from frappe.utils import cint

from quantumberg_ai.services.ai_education.settings import get_embedding_dimensions, get_embedding_model


class AIEducationSyllabusChunk(Document):
	def validate(self):
		if self.class_level and not 1 <= cint(self.class_level) <= 10:
			frappe.throw("Class level must be between 1 and 10.")

		if not self.content_hash and self.content:
			import hashlib

			self.content_hash = hashlib.sha256(self.content.encode("utf-8")).hexdigest()

		if not self.embedding_json:
			return

		if self.embedding_model != get_embedding_model():
			frappe.throw(
				f"Embedding model mismatch: expected {get_embedding_model()}, "
				f"received {self.embedding_model or 'unset'}."
			)
		try:
			vector = json.loads(self.embedding_json)
		except (TypeError, ValueError) as exc:
			frappe.throw("Embedding JSON is not valid JSON.", exc)

		dimensions = get_embedding_dimensions()
		if not isinstance(vector, list) or len(vector) != dimensions:
			frappe.throw(
				f"Embedding dimension mismatch: expected {dimensions}, received "
				f"{len(vector) if isinstance(vector, list) else 'invalid'}."
			)
