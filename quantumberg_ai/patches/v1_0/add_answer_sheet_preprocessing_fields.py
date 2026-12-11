"""Ensure the existing Assessment Result DocType has page preprocessing fields."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Assessment Result": [
				{
					"fieldname": "custom_ai_preprocessed_pages",
					"label": "Preprocessed Answer Sheet Pages",
					"fieldtype": "Long Text",
					"insert_after": "custom_answer_sheet",
					"hidden": 1,
					"read_only": 1,
					"allow_on_submit": 1,
				},
				{
					"fieldname": "custom_ai_preprocessing_status",
					"label": "Preprocessing Status",
					"fieldtype": "Select",
					"options": "Not Started\nQueued\nProcessing\nCompleted\nFailed",
					"default": "Not Started",
					"insert_after": "custom_ai_preprocessed_pages",
					"read_only": 1,
					"allow_on_submit": 1,
				},
				{
					"fieldname": "custom_ai_preprocessing_error",
					"label": "Preprocessing Error",
					"fieldtype": "Small Text",
					"insert_after": "custom_ai_preprocessing_status",
					"read_only": 1,
					"allow_on_submit": 1,
				},
			]
		},
		update=True,
	)
