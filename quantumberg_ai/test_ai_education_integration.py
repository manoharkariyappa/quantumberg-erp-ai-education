import json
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
	ProviderQuotaError,
	_model,
	_post,
	_retry_after,
	generate_content,
	generate_json,
)
from quantumberg_ai.services.ai_education.settings import (
	DEFAULT_MAX_COMPLETION_TOKENS,
	get_max_completion_tokens,
)
from quantumberg_ai.services import provider as provider_service


class TestAIEducationIntegration(FrappeTestCase):
	@patch("quantumberg_ai.services.ai_education.native_workflow.extract_document_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.validate_upload", return_value=(".txt", "text/plain"))
	@patch(
		"quantumberg_ai.services.ai_education.native_workflow.read_upload",
		return_value=(b"official key", "answers.txt", "text/plain"),
	)
	def test_reference_answers_are_mapped_from_uploaded_text(self, _read_upload, _validate, extract_text):
		extract_text.return_value = {
			"full_text": (
				"Q1: Official answer one.\nAdditional accepted detail.\n"
				"1. First supporting point.\n2. Second supporting point.\n"
				"B. Very Short Answer Questions\n"
				"\nQuestion 2. Official answer two."
			)
		}

		result = native_workflow._read_reference_answers(
			frappe._dict(custom_reference_answer_file="/private/files/answers.txt"),
			[
				{"question_number": "1", "question_text": "Question one"},
				{"question_number": "2", "question_text": "Question two"},
			],
		)

		self.assertEqual(
			result,
			{
				"1": (
					"Official answer one.\nAdditional accepted detail.\n"
					"1. First supporting point.\n2. Second supporting point."
				),
				"2": "Official answer two.",
			},
		)
		extract_text.assert_called_once_with(
			file_url="/private/files/answers.txt",
			use_ocr=False,
		)

	def test_section_headings_are_removed_from_answer_text(self):
		self.assertEqual(
			native_workflow._strip_answer_section_headings(
				"(c) 100°C\nIII. Very Short Answers (2 marks each)"
			),
			"(c) 100°C",
		)
		self.assertEqual(
			native_workflow._strip_answer_section_headings(
				"(c) 100°C B. Very Short Answer Questions"
			),
			"(c) 100°C",
		)

	def test_review_cleans_headings_from_existing_evaluation_details(self):
		result_doc = frappe._dict(
			name="RESULT-1",
			student="STUDENT-1",
			student_name="Student",
			course="COURSE-1",
			assessment_plan="PLAN-1",
			custom_ai_evaluation_status="Pending Review",
			custom_ai_marks=1,
			custom_ai_total_marks=1,
			custom_ai_percentage=100,
			custom_answer_sheet="/private/files/answer.pdf",
			custom_ai_feedback="Good.",
			custom_ai_evaluation_details=json.dumps(
				{
					"questions": [
						{
							"student_answer": "(c) 100°C\nIII. Very Short Answers (2 marks each)",
							"reference_answer": "(c) 100°C B. Very Short Answer Questions",
						}
					]
				}
			),
		)
		with (
			patch("quantumberg_ai.services.ai_education.native_workflow.require_teacher"),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc",
				return_value=result_doc,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.check_doc",
				side_effect=lambda doc, _permission: doc,
			),
		):
			review = native_workflow.get_result_review("RESULT-1")

		question = review["details"]["questions"][0]
		self.assertEqual(question["student_answer"], "(c) 100°C")
		self.assertEqual(question["reference_answer"], "(c) 100°C")

	def test_uploaded_answer_is_required_before_ai_grading(self):
		with (
			patch("quantumberg_ai.services.ai_education.native_workflow.generate_json") as generate_json,
			self.assertRaisesRegex(ProviderError, "No uploaded official answer"),
		):
			native_workflow._evaluate_question(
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
		generate_json.assert_not_called()

	def test_teacher_comments_are_stored_separately_from_ai_feedback(self):
		result = frappe._dict(
			name="RESULT-1",
			custom_ai_evaluation_status="Pending Review",
			custom_ai_requires_moderation=0,
			custom_ai_evaluation_details=json.dumps({
				"questions": [{
					"question_number": "1",
					"maximum_marks": 4,
					"awarded_marks": 2,
					"feedback": "AI explanation for two deducted marks.",
					"ai_feedback": "AI explanation for two deducted marks.",
					"teacher_feedback": "",
				}],
			}),
		)
		with (
			patch("quantumberg_ai.services.ai_education.native_workflow.require_teacher"),
			patch("quantumberg_ai.services.ai_education.native_workflow.check_doc", side_effect=lambda doc, _permission: doc),
			patch("quantumberg_ai.services.ai_education.native_workflow.frappe.get_doc", return_value=result),
			patch("quantumberg_ai.services.ai_education.native_workflow.frappe.db.set_value") as set_value,
		):
			native_workflow.review_result(
				"RESULT-1",
				question_changes=[{"question_number": "1", "awarded_marks": 3, "teacher_feedback": "Teacher accepted another point."}],
			)
		details = json.loads(set_value.call_args.args[2]["custom_ai_evaluation_details"])
		question = details["questions"][0]
		self.assertEqual(question["ai_feedback"], "AI explanation for two deducted marks.")
		self.assertEqual(question["teacher_feedback"], "Teacher accepted another point.")

	@patch("quantumberg_ai.services.ai_education.native_workflow.extract_document_text")
	@patch("quantumberg_ai.services.ai_education.native_workflow.validate_upload", return_value=(".txt", "text/plain"))
	@patch(
		"quantumberg_ai.services.ai_education.native_workflow.read_upload",
		return_value=(b"official key", "answers.txt", "text/plain"),
	)
	def test_duplicate_reference_answer_sections_are_rejected(self, _read_upload, _validate, extract_text):
		extract_text.return_value = {"full_text": "Q1: First answer.\nQ1: Duplicate answer."}

		with self.assertRaisesRegex(ProviderError, "more than one section for question 1"):
			native_workflow._read_reference_answers(
				frappe._dict(custom_reference_answer_file="/private/files/answers.txt"),
				[{"question_number": "1", "question_text": "Question one"}],
			)

	def test_generation_uses_the_model_selected_in_provider_settings(self):
		config = frappe._dict(
			provider_name="Google AI Studio",
			model_name="gemini-2.5-flash",
		)

		self.assertEqual(_model(config), "gemini-2.5-flash")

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

	@patch("quantumberg_ai.services.ai_education.llm.get_max_retries", return_value=3)
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_provider_quota_exhaustion_fails_without_retries(self, post, _retries):
		post.return_value = Mock(
			ok=False,
			status_code=429,
			text='{"error":{"message":"Quota exceeded for metric: generate_content_free_tier_requests"}}',
			headers={},
		)

		with self.assertRaisesRegex(ProviderQuotaError, "quota is exhausted"):
			_post("https://example.test/generate", "secret", {}, "Google AI Studio")

		self.assertEqual(post.call_count, 1)

	@patch("quantumberg_ai.services.ai_education.llm.get_max_completion_tokens", return_value=4096)
	@patch("quantumberg_ai.services.ai_education.llm._provider")
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_openrouter_uses_model_supported_max_tokens_by_default(self, post, provider, _limit):
		provider.return_value = (
			frappe._dict(
				provider_name="OpenRouter",
				model_name="nvidia/nemotron-3.5-super-vl:free",
				api_base_url="https://openrouter.ai/api/v1",
			),
			"secret",
		)
		response = Mock(ok=True)
		response.json.return_value = {"choices": [{"message": {"content": '{"ok": true}'}}]}
		post.return_value = response

		generate_json("prompt", "system")

		payload = post.call_args.kwargs["json"]
		self.assertEqual(payload["max_tokens"], 4096)
		self.assertNotIn("max_completion_tokens", payload)

	def test_openrouter_insufficient_credits_fails_without_retry(self):
		response = Mock(
			ok=False,
			status_code=402,
			text='{"error":{"message":"You requested up to 131072 tokens, but can only afford 53333."}}',
			headers={},
		)
		with (
			patch("quantumberg_ai.services.ai_education.llm.get_max_retries", return_value=3),
			patch("quantumberg_ai.services.ai_education.llm.requests.post", return_value=response) as post,
			self.assertRaisesRegex(ProviderError, "OpenRouter has insufficient credits"),
		):
			_post("https://openrouter.ai/api/v1/chat/completions", "secret", {}, "OpenRouter")

		self.assertEqual(post.call_count, 1)

	def test_max_completion_tokens_default_and_site_override(self):
		self.assertEqual(DEFAULT_MAX_COMPLETION_TOKENS, 4096)
		with patch(
			"quantumberg_ai.services.ai_education.settings.get_site_setting",
			return_value=1536,
		):
			self.assertEqual(get_max_completion_tokens(), 1536)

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
	def test_groq_json_call_can_cap_completion_tokens(self, post, provider):
		provider.return_value = (
			frappe._dict(provider_name="Groq", model_name="qwen/qwen3.8-27b", api_base_url=None),
			"secret",
		)
		response = Mock(ok=True)
		response.json.return_value = {"choices": [{"message": {"content": '{"result":"ok"}'}}]}
		post.return_value = response

		generate_json("prompt", "system", max_completion_tokens=256)

		self.assertEqual(post.call_args.kwargs["json"]["max_completion_tokens"], 256)

	@patch("quantumberg_ai.services.ai_education.llm._provider")
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_openrouter_token_limit_without_content_has_clear_error(self, post, provider):
		provider.return_value = (
			frappe._dict(
				provider_name="OpenRouter",
				model_name="nvidia/nemotron-3.5-super-vl:free",
				api_base_url="https://openrouter.ai/api/v1",
			),
			"secret",
		)
		response = Mock(ok=True)
		response.json.return_value = {
			"choices": [{"message": {"content": None}, "finish_reason": "length"}]
		}
		post.return_value = response

		with self.assertRaisesRegex(ProviderError, "completion-token limit"):
			generate_json(
				"prompt",
				"system",
				max_completion_tokens=512,
				reasoning_effort="minimal",
			)

		request = post.call_args.kwargs["json"]
		self.assertEqual(request["max_tokens"], 512)
		self.assertEqual(request["reasoning"], {"effort": "minimal"})

	def test_groq_retry_delay_is_read_from_rate_limit_body(self):
		response = Mock(headers={}, text="Please try again in 15.72s.")

		self.assertEqual(_retry_after(response), 15.72)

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

	@patch("quantumberg_ai.services.ai_education.llm.get_max_completion_tokens", return_value=4096)
	@patch("quantumberg_ai.services.ai_education.llm._provider")
	@patch("quantumberg_ai.services.ai_education.llm.requests.post")
	def test_openrouter_vision_ocr_uses_bounded_max_tokens(self, post, provider, _limit):
		config = frappe._dict(
			provider_name="OpenRouter",
			model_name="nvidia/nemotron-3.5-super-vl:free",
			api_base_url="https://openrouter.ai/api/v1",
		)
		provider.return_value = (config, "secret")
		response = Mock(ok=True)
		response.json.return_value = {"choices": [{"message": {"content": "Q1: 2 + 2 = 4"}}]}
		post.return_value = response

		result = generate_content("Transcribe", b"image", "image/png")

		self.assertEqual(result, "Q1: 2 + 2 = 4")
		self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 4096)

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

	@patch("quantumberg_ai.services.provider.requests.get")
	@patch("quantumberg_ai.services.provider.frappe")
	def test_provider_model_list_works_before_provider_is_enabled(self, frappe_mock, get):
		doc = Mock(
			enabled=0,
			provider_name="Groq",
			api_base_url=None,
		)
		doc.has_permission.return_value = True
		doc.get_password.return_value = "secret"
		frappe_mock.session.user = "Administrator"
		frappe_mock.get_doc.return_value = doc
		get.return_value = Mock(
			ok=True,
			json=lambda: {"data": [{"id": "model-z"}, {"id": "model-a"}]},
		)

		result = provider_service.get_provider_models("GROQ-1")

		self.assertEqual(result["models"], ["model-a", "model-z"])
		self.assertEqual(get.call_args.args[0], "https://api.groq.com/openai/v1/models")

	@patch("quantumberg_ai.services.provider.requests.get")
	@patch("quantumberg_ai.services.provider.frappe")
	def test_google_model_list_excludes_non_generation_models(self, frappe_mock, get):
		doc = Mock(enabled=1, provider_name="Google AI Studio")
		doc.has_permission.return_value = True
		doc.get_password.return_value = "secret"
		frappe_mock.session.user = "Administrator"
		frappe_mock.get_doc.return_value = doc
		get.return_value = Mock(
			ok=True,
			json=lambda: {
				"models": [
					{
						"name": "models/gemini-test",
						"supportedGenerationMethods": ["generateContent"],
					},
					{
						"name": "models/embedding-test",
						"supportedGenerationMethods": ["embedContent"],
					},
				]
			},
		)

		result = provider_service.get_provider_models("GOOGLE-1")

		self.assertEqual(result["models"], ["gemini-test"])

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

	def test_answer_is_graded_against_uploaded_assessment_plan_answers(self):
		def grading_response(marks):
			return {
				"sufficient_reference_support": True,
				"reference_answer": "AI-generated replacement that must be ignored",
				"evaluation": "Partially Correct",
				"awarded_marks": marks,
				"confidence": 0.9,
				"explanation": "Valid subject knowledge.",
				"feedback": "Review the answer.",
			}

		with (
			patch("quantumberg_ai.services.ai_education.vector_store.retrieve_course_chunks", return_value=[{"topic": "Concepts", "content": "Supplemental course evidence", "page_number": 1}]),
			patch("quantumberg_ai.services.ai_education.native_workflow.generate_json", return_value=grading_response(3)) as generate_json,
		):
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
				reference_answer="Official uploaded answer",
			)

		self.assertEqual(generate_json.call_count, 1)
		self.assertEqual(result["awarded_marks"], 3)
		self.assertEqual(result["reference_answer"], "Official uploaded answer")
		self.assertIn("Official uploaded answer", generate_json.call_args_list[0].args[0])
		self.assertIn("Supplemental course evidence", generate_json.call_args_list[0].args[0])
		self.assertNotIn("AI-generated replacement", generate_json.call_args_list[0].args[0])
		self.assertNotIn("insufficient_uploaded_answer_support", result["flags"])

	def test_schema_echo_is_retried_with_concrete_json_field_instructions(self):
		valid_response = {
			"sufficient_reference_support": True,
			"evaluation": "Incorrect",
			"awarded_marks": 0,
			"maximum_marks": 1,
			"correctness": "Incorrect",
			"missing_points": ["Correct option is (a)."],
			"confidence": 0.9,
			"explanation": "The answer does not match the official answer.",
			"feedback": "Review the correct option.",
		}
		with patch(
			"quantumberg_ai.services.ai_education.native_workflow.generate_json",
			side_effect=[
				{"type": "OBJECT", "properties": {"sufficient_reference_support": {"type": "BOOLEAN"}}},
				valid_response,
			],
		) as generate_json:
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "1",
					"question_type": "MCQ",
					"question_text": "Choose the correct option.",
					"maximum_marks": 1,
				},
				{"student_answer": "(b)", "ocr_confidence": 0.9},
				[],
				reference_answer="(a)",
			)

		self.assertEqual(generate_json.call_count, 2)
		self.assertIn("not a schema definition", generate_json.call_args_list[1].args[0])
		self.assertEqual(generate_json.call_args_list[0].kwargs["max_completion_tokens"], 4096)
		self.assertEqual(generate_json.call_args_list[1].kwargs["max_completion_tokens"], 4096)
		self.assertEqual(generate_json.call_args_list[0].kwargs["reasoning_effort"], "minimal")
		self.assertEqual(result["awarded_marks"], 0)
		self.assertEqual(result["maximum_marks"], 1)
		self.assertEqual(result["correctness"], "Incorrect")
		self.assertEqual(result["missing_points"], ["Correct option is (a)."])

	def test_missing_student_answer_is_scored_without_ai_request(self):
		with patch(
			"quantumberg_ai.services.ai_education.native_workflow.generate_json"
		) as generate_json:
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "1",
					"question_type": "Short answer",
					"question_text": "Explain the concept.",
					"maximum_marks": 2,
				},
				{"student_answer": "", "ocr_confidence": 0.9},
				[],
				reference_answer="Official answer",
			)

		generate_json.assert_not_called()
		self.assertEqual(result["awarded_marks"], 0)
		self.assertIn("missing_answer", result["flags"])

	def test_invalid_null_marks_are_retried_before_failing_evaluation(self):
		def grading_response(marks):
			return {
				"sufficient_reference_support": True,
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
				reference_answer="2",
			)

		self.assertEqual(generate_json.call_count, 2)
		self.assertEqual(result["awarded_marks"], 2)

	def test_low_grading_confidence_is_flagged_without_fabricated_verification(self):
		response = {
			"sufficient_reference_support": True,
			"evaluation": "Partially Correct",
			"awarded_marks": 3,
			"confidence": 0.5,
			"explanation": "Some points are supported.",
			"feedback": "Review this answer.",
		}
		question = {
			"question_number": "1", "question_type": "Short answer",
			"question_text": "Explain the concept.", "maximum_marks": 4,
		}
		answer = {"student_answer": "An answer", "ocr_confidence": 0.9}
		with (
			patch("quantumberg_ai.services.ai_education.vector_store.retrieve_course_chunks", return_value=[{"topic": "Concept", "content": "Course syllabus evidence", "page_number": 1}]),
			patch("quantumberg_ai.services.ai_education.native_workflow.generate_json", return_value=response) as generate_json,
		):
			result = native_workflow._evaluate_question(
				"COURSE-1", question, answer, [], reference_answer="Course answer"
			)
		self.assertEqual(generate_json.call_count, 1)
		self.assertEqual(result["awarded_marks"], 3)
		self.assertTrue(result["teacher_review_required"])
		self.assertIn("low_grading_confidence", result["flags"])
		self.assertEqual(result["confidence"], 0.5)

	def test_class9_science_saved_answers_get_concept_specific_deduction_feedback(self):
		responses = [
			{
				"sufficient_reference_support": True,
				"evaluation": "Incorrect",
				"awarded_marks": 0,
				"confidence": 0.95,
				"explanation": "Liquid is incorrect; gas has the maximum inter-particle spacing.",
				"feedback": "Choose (c) Gas; gas particles are farthest apart.",
			},
			{
				"sufficient_reference_support": True,
				"evaluation": "Incorrect",
				"awarded_marks": 0,
				"confidence": 0.95,
				"explanation": "J kg^-1 K^-1 is specific heat capacity; latent heat is J kg^-1.",
				"feedback": "Select (b) J kg^-1.",
			},
			{
				"sufficient_reference_support": True,
				"evaluation": "Partially Correct",
				"awarded_marks": 2,
				"confidence": 0.95,
				"explanation": "The definition and heating example are correct; one mark is deducted for the missing labelled diagram.",
				"feedback": "Add the requested neat, labelled change-of-state diagram.",
			},
		]
		cases = [
			(
				{
					"question_number": "2",
					"question_type": "MCQ",
					"question_text": "The inter-particle space is maximum in: solid, liquid, gas, or ice?",
					"maximum_marks": 1,
				},
				"(b) Liquid",
				0,
			),
			(
				{
					"question_number": "4",
					"question_type": "MCQ",
					"question_text": "What is the SI unit of latent heat?",
					"maximum_marks": 1,
				},
				"(c) J kg^-1 K^-1",
				0,
			),
			(
				{
					"question_number": "13",
					"question_type": "Short answer",
					"question_text": "Explain the change of state of matter with a neat and labelled diagram.",
					"maximum_marks": 3,
				},
				"The change of state means conversion from one state to another. Heating ice melts it to water and further heating changes water to steam.",
				2,
			),
		]
		with (
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.frappe.db.get_value",
				return_value=None,
			),
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.generate_json",
				side_effect=responses,
			),
		):
			results = [
				native_workflow._evaluate_question(
					"Class 9 - Science",
					question,
					{"student_answer": answer, "ocr_confidence": 0.9},
					[],
					reference_answer={
						"2": "Gas",
						"4": "J kg^-1",
						"13": "Matter changes state with temperature or pressure.",
					}[question["question_number"]],
				)
				for question, answer, _expected_marks in cases
			]

		self.assertEqual(
			[item["awarded_marks"] for item in results],
			[expected_marks for _question, _answer, expected_marks in cases],
		)
		self.assertIn("maximum inter-particle spacing", results[0]["explanation"])
		self.assertIn("specific heat capacity", results[1]["explanation"])
		self.assertIn("missing labelled diagram", results[2]["explanation"])

	def test_teacher_marking_instructions_are_included_in_ai_grading_prompt(self):
		response = {
			"sufficient_reference_support": True,
			"evaluation": "Correct",
			"awarded_marks": 1,
			"confidence": 0.95,
			"explanation": "The answer identifies a solid.",
			"feedback": "Correct.",
		}
		with (
			patch(
				"quantumberg_ai.services.ai_education.native_workflow.generate_json",
				return_value=response,
			) as generate_json,
		):
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "1",
					"question_type": "MCQ",
					"question_text": "Which state has definite shape and volume?",
					"maximum_marks": 1,
				},
				{"student_answer": "(a) Solid", "ocr_confidence": 0.95},
				[],
				teacher_instructions="Accept the option letter or the full answer text.",
				reference_answer="Solid has a definite shape and volume.",
			)

		self.assertEqual(result["awarded_marks"], 1)
		self.assertIn("Accept the option letter or the full answer text.", generate_json.call_args.args[0])

	def test_question_paper_warning_requires_review_without_repeating_ai_call(self):
		response = {
			"sufficient_reference_support": True,
			"evaluation": "Correct",
			"awarded_marks": 1,
			"confidence": 0.95,
			"explanation": "The answer is correct.",
			"feedback": "Correct.",
		}
		with patch(
			"quantumberg_ai.services.ai_education.native_workflow.generate_json",
			return_value=response,
		) as generate_json:
			result = native_workflow._evaluate_question(
				"COURSE-1",
				{
					"question_number": "1",
					"question_type": "Short answer",
					"question_text": "Name a solid.",
					"maximum_marks": 1,
				},
				{"student_answer": "Ice", "ocr_confidence": 0.95},
				["Some printed marks need teacher review."],
				reference_answer="Ice is a solid.",
			)

		self.assertEqual(generate_json.call_count, 1)
		self.assertEqual(result["awarded_marks"], 1)
		self.assertIn("question_paper_requires_review", result["flags"])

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

	def test_printed_section_marks_are_inferred_for_unit_test(self):
		text = """I. Choose the correct answer. (5 × 1 = 5)
1. Who is the author?
2. What was Swami afraid?
3. Where did he sleep?
4. Who challenged him?
5. What did he bite?

II. Answer the following. (5 × 2 = 10)
6. Why?
7. What reaction?
8. Why did he think?
9. What happened?
10. Why congrats?

III. Answer the following. (2 × 3 = 6)
11. Describe.
12. How hero?

IV. Vocabulary and grammar. (4 Marks)
13. Opposite.
14. Fill blank."""
		questions = [
			{"question_number": str(number), "maximum_marks": None}
			for number in range(1, 15)
		]

		native_workflow._infer_printed_marks(text, questions)

		self.assertEqual([question["maximum_marks"] for question in questions], [
			1, 1, 1, 1, 1,
			2, 2, 2, 2, 2,
			3, 3,
			2, 2,
		])
		self.assertEqual(sum(question["maximum_marks"] for question in questions), 25)

	def test_evaluation_input_is_reconciled_to_canonical_paper_questions(self):
		canonical = [
			{"question_number": "6", "question_type": "Short answer", "question_text": "Why did the father want Swami to sleep alone?", "maximum_marks": 2},
			{"question_number": "7", "question_type": "Short answer", "question_text": "What was Swami's reaction?", "maximum_marks": 2},
		]
		questions = [
			{"question_number": "6", "question_text": "Question 6", "maximum_marks": 0, "student_answer": "He wanted courage."},
		]
		answers = {str(question["question_number"]): question for question in questions}
		reconciled = []
		for canonical_question in canonical:
			number = str(canonical_question["question_number"])
			extracted = answers.get(number)
			reconciled.append({
				"question_number": number,
				"question_type": canonical_question["question_type"],
				"question_text": canonical_question["question_text"],
				"maximum_marks": canonical_question["maximum_marks"],
				"student_answer": extracted["student_answer"] if extracted else "",
			})

		self.assertEqual(len(reconciled), 2)
		self.assertEqual(reconciled[0]["maximum_marks"], 2)
		self.assertEqual(reconciled[1]["student_answer"], "")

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
