from unittest.mock import Mock, patch

import frappe

from frappe.tests.utils import FrappeTestCase

from quantumberg_ai.services.ai_education import native_workflow
from quantumberg_ai.services.ai_education import api as education_api
from quantumberg_ai.services.ai_education.evaluation import (
	enqueue_answer_processing,
	sanitize_student_text,
)
from quantumberg_ai.services.ai_education.llm import (
	ProviderError,
	_model,
	_post,
	generate_content,
	generate_json,
)
from quantumberg_ai.services import provider as provider_service


class TestAIEducationIntegration(FrappeTestCase):
	def test_retired_google_generation_model_uses_supported_replacement(self):
		config = frappe._dict(
			provider_name="Google AI Studio",
			model_name="gemini-2.5-flash",
		)

		self.assertEqual(_model(config), "gemini-3.5-flash-lite")

	@patch("quantumberg_ai.services.ai_education.llm.get_request_timeout", return_value=30)
	@patch("quantumberg_ai.services.ai_education.llm.get_max_retries", return_value=1)
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_provider_retries_temporary_service_unavailable(self, post, _retries, _timeout):
		unavailable = Mock(ok=False, status_code=503, text="Temporarily unavailable", headers={})
		success = Mock(ok=True)
		success.json.return_value = {"ok": True}
		post.side_effect = [unavailable, success]

		result = _post("https://example.test/generate", "secret", {}, "Google AI Studio")

		self.assertEqual(result, {"ok": True})
		self.assertEqual(post.call_count, 2)

	@patch("quantumberg_ai.services.ai_education.llm._provider")
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_groq_uses_openai_compatible_chat_api(self, post, provider):
		config = frappe._dict(
			provider_name="Groq",
			model_name="llama-3.3-70b-versatile",
			api_base_url=None,
		)
		provider.return_value = (config, "secret")
		response = Mock(ok=True)
		response.json.return_value = {"choices": [{"message": {"content": '{"result":"ok"}'}}]}
		post.return_value = response

		result = generate_json("prompt", "system")

		self.assertEqual(result, {"result": "ok"})
		self.assertEqual(post.call_args.args[0], "https://api.groq.com/openai/v1/chat/completions")
		self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer secret")
		self.assertIn("JSON", post.call_args.kwargs["json"]["messages"][0]["content"].upper())

	@patch("quantumberg_ai.services.ai_education.llm._provider")
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_groq_uses_openai_compatible_vision_payload(self, post, provider):
		config = frappe._dict(provider_name="Groq", model_name="vision-model", api_base_url=None)
		provider.return_value = (config, "secret")
		response = Mock(ok=True)
		response.json.return_value = {"choices": [{"message": {"content": "Q1: 2 + 2 = 4"}}]}
		post.return_value = response

		result = generate_content("Transcribe", b"image", "image/png")

		self.assertEqual(result, "Q1: 2 + 2 = 4")
		content = post.call_args.kwargs["json"]["messages"][1]["content"]
		self.assertEqual(content[1]["image_url"]["url"], "data:image/png;base64,aW1hZ2U=")

	@patch("quantumberg_ai.services.ai_education.llm.get_request_timeout", return_value=30)
	@patch("quantumberg_ai.services.ai_education.llm.get_max_retries", return_value=0)
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_groq_text_only_model_returns_clear_vision_error(self, post, _retries, _timeout):
		post.return_value = Mock(
			ok=False,
			status_code=400,
			text='{"error":{"message":"messages[1].content must be a string"}}',
			headers={},
		)

		with self.assertRaisesRegex(ProviderError, "vision-capable model"):
			_post(
				"https://api.groq.com/openai/v1/chat/completions",
				"secret",
				{},
				"Groq",
			)

	@patch("quantumberg_ai.services.provider.requests.get")
	@patch("quantumberg_ai.services.provider.frappe")
	def test_groq_provider_connection_check_uses_default_api_url(self, frappe_mock, get):
		doc = Mock(
			enabled=1,
			provider_name="Groq",
			api_base_url=None,
		)
		doc.has_permission.return_value = True
		doc.get_password.return_value = "secret"
		frappe_mock.session.user = "Administrator"
		frappe_mock.get_doc.return_value = doc
		get.return_value = Mock(ok=True)

		result = provider_service.test_provider("GROQ-1")

		self.assertTrue(result["success"])
		self.assertEqual(get.call_args.args[0], "https://api.groq.com/openai/v1/models")
		self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer secret")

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

	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.enqueue")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.get_doc")
	def test_answer_evaluation_uses_default_queue(self, get_doc, set_value, enqueue):
		sheet = frappe._dict(name="ANS-1", processing_status="Draft")
		sheet.check_permission = lambda _permission: None
		get_doc.return_value = sheet

		result = enqueue_answer_processing("ANS-1")

		self.assertEqual(result["status"], "queued")
		self.assertEqual(enqueue.call_args.kwargs["queue"], "default")
		self.assertEqual(enqueue.call_args.kwargs["sheet_name"], "ANS-1")
		set_value.assert_called_once()

	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.enqueue")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.evaluation.frappe.get_doc")
	def test_queued_answer_can_be_retried_with_a_new_job(self, get_doc, set_value, enqueue):
		sheet = frappe._dict(
			name="ANS-1",
			processing_status="Queued",
			processing_job_id="old-queued-job",
		)
		sheet.check_permission = lambda _permission: None
		get_doc.return_value = sheet

		result = enqueue_answer_processing("ANS-1", retry_queued=True)

		self.assertEqual(result["status"], "queued")
		self.assertNotEqual(result["job_id"], "old-queued-job")
		self.assertEqual(enqueue.call_args.kwargs["queue"], "default")
		set_value.assert_called_once()

	def test_answer_is_ai_graded_without_syllabus(self):
		def grading_response(marks):
			return {
				"sufficient_syllabus_support": True,
				"reference_answer": "AI reference answer",
				"evaluation": "Partially Correct",
				"awarded_marks": marks,
				"confidence": 0.9,
				"explanation": "Valid subject knowledge.",
				"feedback": "Review the answer.",
			}

		with patch(
			"quantumberg_ai.services.ai_education.native_workflow.generate_json",
			side_effect=[grading_response(3), grading_response(3)],
		) as generate_json:
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "1",
					"question_type": "Short answer",
					"question_text": "Explain the concept.",
					"maximum_marks": 4,
				},
				{"student_answer": "An answer", "ocr_confidence": 0.9},
				[],
			)

		self.assertEqual(generate_json.call_count, 2)
		self.assertEqual(result["awarded_marks"], 3)
		self.assertEqual(result["reference_answer"], "AI reference answer")
		self.assertNotIn("insufficient_syllabus_support", result["flags"])

	def test_invalid_null_marks_are_retried_before_failing_evaluation(self):
		def grading_response(marks):
			return {
				"sufficient_syllabus_support": True,
				"reference_answer": "AI reference answer",
				"evaluation": "Correct",
				"awarded_marks": marks,
				"confidence": 0.9,
				"explanation": "Validated.",
				"feedback": "Correct.",
			}

		with patch(
			"quantumberg_ai.services.ai_education.native_workflow.generate_json",
			side_effect=[grading_response(None), grading_response(2), grading_response(2)],
		) as generate_json:
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "12",
					"question_type": "Short answer",
					"question_text": "What is 1 + 1?",
					"maximum_marks": 2,
				},
				{"student_answer": "2", "ocr_confidence": 0.9},
				[],
			)

		self.assertEqual(generate_json.call_count, 3)
		self.assertEqual(result["awarded_marks"], 2)

	def test_question_scores_are_verified_and_disagreements_are_re_evaluated(self):
		def grading_response(marks):
			return {
				"sufficient_syllabus_support": True,
				"reference_answer": "Supported answer",
				"evaluation": "Partially Correct",
				"awarded_marks": marks,
				"confidence": 0.9,
				"explanation": f"Evidence supports {marks} marks.",
				"feedback": "Review the evidence.",
			}

		question = {
			"question_number": "1",
			"question_type": "Short answer",
			"question_text": "Explain the concept.",
			"maximum_marks": 4,
		}
		answer = {"student_answer": "An answer", "ocr_confidence": 0.9}
		source = [{"similarity": 0.9, "content": "Relevant syllabus text."}]

		with (
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.retrieve_course_chunks",
				return_value=source,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.get_similarity_threshold",
				return_value=0.5,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.generate_json",
				side_effect=[grading_response(3), grading_response(3.5)],
			) as generate_json,
		):
			agreed = native_workflow._evaluate_question("COURSE-1", question, answer, [])

		self.assertEqual(generate_json.call_count, 2)
		self.assertEqual(agreed["primary_marks"], 3)
		self.assertEqual(agreed["verification_marks"], 3.5)
		self.assertEqual(agreed["awarded_marks"], 3.25)
		self.assertNotIn("evaluation_disagreement", agreed["flags"])

		with (
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.retrieve_course_chunks",
				return_value=source,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.get_similarity_threshold",
				return_value=0.5,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.generate_json",
				side_effect=[
					grading_response(4),
					grading_response(0),
					grading_response(2.5),
				],
			) as generate_json,
		):
			disagreed = native_workflow._evaluate_question("COURSE-1", question, answer, [])

		self.assertEqual(generate_json.call_count, 3)
		self.assertEqual(disagreed["awarded_marks"], 2.5)
		self.assertIn("evaluation_disagreement", disagreed["flags"])
		self.assertIn("requires_teacher_review", disagreed["flags"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.embedding_model_key", return_value="Google AI Studio:gemini-embedding-001:768")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.db.commit")
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow._extract_file_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	def test_unchanged_syllabus_retry_clears_processing_job(
		self, get_doc, extract_file_text, set_status, _commit, _embedding_model_key
	):
		get_doc.return_value = frappe._dict(
			custom_syllabus_job_id="job-1",
			custom_syllabus_file="/private/files/syllabus.pdf",
			custom_syllabus_hash="same-hash",
			custom_syllabus_embedding_model="Google AI Studio:gemini-embedding-001:768",
			custom_syllabus_chunks=4,
		)
		extract_file_text.return_value = {"file_hash": "same-hash"}

		result = native_workflow.process_course_syllabus("COURSE-1", "job-1")

		self.assertEqual(result["status"], "skipped")
		self.assertEqual(set_status.call_args.args[3], "Completed")
		self.assertIsNone(set_status.call_args.kwargs["custom_syllabus_job_id"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.db.commit")
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow._extract_file_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	def test_unchanged_question_paper_retry_clears_processing_job(
		self, get_doc, extract_file_text, set_status, _commit
	):
		get_doc.return_value = frappe._dict(
			custom_question_paper_job_id="job-1",
			custom_question_paper="/private/files/paper.pdf",
			custom_question_paper_hash="same-hash",
			custom_question_count=3,
		)
		extract_file_text.return_value = {"file_hash": "same-hash"}

		result = native_workflow.process_assessment_plan_paper("PLAN-1", "job-1")

		self.assertEqual(result["status"], "skipped")
		self.assertEqual(set_status.call_args.args[3], "Extracted")
		self.assertIsNone(set_status.call_args.kwargs["custom_question_paper_job_id"])

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_list", return_value=[])
	def test_individual_result_lookup_is_limited_to_plan_group(self, get_list):
		plan = frappe._dict(name="PLAN-1", student_group="GROUP-1")

		native_workflow._assessment_results(plan, "Individual Student", "STUDENT-1")

		self.assertEqual(get_list.call_args.kwargs["filters"]["student_group"], "GROUP-1")

	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.enqueue", side_effect=RuntimeError("queue unavailable"))
	@patch("quantumberg_ai.services.ai_education.native_workflow._set_status")
	@patch("quantumberg_ai.services.ai_education.native_workflow.check_doc", side_effect=lambda doc, _permission: doc)
	@patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc")
	@patch("quantumberg_ai.services.ai_education.native_workflow.require_teacher")
	def test_syllabus_enqueue_failure_sets_failed_status(
		self, _require_teacher, get_doc, _check_doc, set_status, _enqueue
	):
		get_doc.return_value = frappe._dict(
			name="COURSE-1",
			custom_syllabus_file="/private/files/syllabus.pdf",
			custom_syllabus_status="Not Processed",
		)

		with self.assertRaises(RuntimeError):
			native_workflow.enqueue_course_syllabus("COURSE-1")

		self.assertEqual(set_status.call_args.args[3], "Failed")
		self.assertIn("Could not queue processing", set_status.call_args.kwargs["custom_syllabus_error"])

	def test_unknown_extracted_question_type_fails_explicitly(self):
		with self.assertRaises(ProviderError):
			native_workflow._normalize_question_type("unrecognized")

	@patch("quantumberg_ai.services.ai_education.api.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.api.validate_upload")
	@patch("quantumberg_ai.services.ai_education.api.get_file_document")
	@patch(
		"quantumberg_ai.services.ai_education.api.frappe.get_list",
		return_value=[frappe._dict(name="RES-1")],
	)
	@patch(
		"quantumberg_ai.services.ai_education.api.check_doc",
		side_effect=lambda doc, _permission: doc,
	)
	@patch("quantumberg_ai.services.ai_education.api.frappe.get_doc")
	@patch("quantumberg_ai.services.ai_education.api.require_teacher")
	def test_legacy_answer_upload_payload_maps_to_native_result(
		self,
		_require_teacher,
		get_doc,
		_check_doc,
		_get_list,
		_get_file_document,
		_validate_upload,
		set_value,
	):
		_validate_upload.return_value = (".png", "image/png")
		result = frappe._dict(
			name="RES-1",
			assessment_plan="PLAN-1",
			student="STUDENT-1",
		)
		get_doc.side_effect = lambda doctype, name: (
			frappe._dict(name=name)
			if doctype in ("Assessment Plan", "Student")
			else result
		)

		response = education_api.upload_answer_sheet(
			assessment_plan="PLAN-1",
			question_paper="legacy-paper-id",
			student="STUDENT-1",
			file_url="/files/answers.png",
		)

		self.assertEqual(response, {"status": "uploaded", "assessment_result": "RES-1"})
		self.assertEqual(set_value.call_args.args[0:2], ("Assessment Result", "RES-1"))
		values = set_value.call_args.args[2]
		self.assertEqual(values["custom_answer_sheet"], "/files/answers.png")
		self.assertEqual(values["custom_ai_marks"], 0)
		self.assertEqual(values["custom_ai_total_marks"], 0)
		self.assertEqual(values["custom_ai_percentage"], 0)

	@patch("quantumberg_ai.services.ai_education.api.frappe.db.set_value")
	@patch("quantumberg_ai.services.ai_education.api.validate_upload")
	@patch("quantumberg_ai.services.ai_education.api.get_file_document")
	@patch("quantumberg_ai.services.ai_education.api.frappe.db.exists", return_value=True)
	@patch("quantumberg_ai.services.ai_education.api.frappe.get_list", return_value=[])
	@patch("quantumberg_ai.services.ai_education.api.check_doctype")
	@patch(
		"quantumberg_ai.services.ai_education.api.check_doc",
		side_effect=lambda doc, _permission: doc,
	)
	@patch("quantumberg_ai.services.ai_education.api.frappe.new_doc")
	@patch("quantumberg_ai.services.ai_education.api.frappe.get_doc")
	@patch("quantumberg_ai.services.ai_education.api.require_teacher")
	def test_legacy_answer_upload_creates_missing_native_result(
		self,
		_require_teacher,
		get_doc,
		new_doc,
		_check_doc,
		check_doctype,
		_get_list,
		_exists,
		_get_file_document,
		_validate_upload,
		set_value,
	):
		_validate_upload.return_value = (".png", "image/png")
		plan = frappe._dict(
			name="PLAN-1",
			student_group="GROUP-1",
			course="COURSE-1",
			program="PROGRAM-1",
			academic_year="YEAR-1",
			academic_term="TERM-1",
			assessment_group="GROUP-ASSESSMENT",
			grading_scale="SCALE-1",
			maximum_assessment_score=10,
			assessment_criteria=[
				frappe._dict(assessment_criteria="CRITERION-1", maximum_score=10),
			],
		)
		doc = frappe._dict(name="NEW-RES-1")
		doc.insert = Mock()
		get_doc.side_effect = lambda doctype, name: (
			plan if doctype == "Assessment Plan" else frappe._dict(name=name)
		)
		new_doc.return_value = doc

		response = education_api.upload_answer_sheet(
			assessment_plan="PLAN-1",
			student="STUDENT-1",
			file_url="/files/answers.png",
		)

		self.assertEqual(response["assessment_result"], "NEW-RES-1")
		check_doctype.assert_called_once_with("Assessment Result", "create")
		doc.insert.assert_called_once()
		self.assertEqual(
			doc.details,
			[{"assessment_criteria": "CRITERION-1", "maximum_score": 10, "score": 0}],
		)
		values = set_value.call_args.args[2]
		self.assertEqual(values["custom_answer_sheet"], "/files/answers.png")
		self.assertEqual(values["custom_ai_marks"], 0)
		self.assertEqual(values["custom_ai_total_marks"], 0)
		self.assertEqual(values["custom_ai_percentage"], 0)
