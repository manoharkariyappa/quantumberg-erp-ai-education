function show_education_job_result(frm, message) {
	frappe.show_alert({message, indicator: "green"});
	frm.reload_doc();
}

frappe.ui.form.on("Course", {
	refresh(frm) {
		if (!frm.doc.custom_syllabus_file || frm.is_new() || frm.doc.custom_syllabus_status === "Processing") return;
		const queued = frm.doc.custom_syllabus_status === "Queued";
		frm.add_custom_button(queued ? __("Retry Syllabus Job") : __("Process Syllabus"), () => {
			frappe.call({
				method: "quantumberg_ai.services.ai_education.api.process_course_syllabus",
				args: {course: frm.doc.name, retry_queued: 1},
				callback(response) {
					if (response.message) show_education_job_result(frm, __("Syllabus processing queued"));
				},
			});
		}, __("AI Education"));
	},
});

frappe.ui.form.on("Assessment Plan", {
	refresh(frm) {
		if (!frm.doc.custom_question_paper || frm.is_new() || frm.doc.custom_question_paper_status === "Processing") return;
		const queued = frm.doc.custom_question_paper_status === "Queued";
		frm.add_custom_button(queued ? __("Retry Extraction Job") : __("Extract Questions"), () => {
			frappe.call({
				method: "quantumberg_ai.services.ai_education.api.extract_native_question_paper",
				args: {assessment_plan: frm.doc.name, retry_queued: 1},
				callback(response) {
					if (response.message) show_education_job_result(frm, __("Question extraction queued"));
				},
			});
		}, __("AI Education"));
	},
});

frappe.ui.form.on("Assessment Result", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (
			frm.doc.custom_answer_sheet
			&& frm.doc.student
			&& frm.doc.assessment_plan
			&& ["Not Started", "Failed", "Queued"].includes(frm.doc.custom_ai_evaluation_status || "Not Started")
		) {
			const queued = frm.doc.custom_ai_evaluation_status === "Queued";
			frm.add_custom_button(queued ? __("Retry Evaluation Job") : __("Evaluate Answer Sheet"), () => {
				frappe.call({
					method: "quantumberg_ai.services.ai_education.api.generate_native_evaluation",
					args: {
						assessment_plan: frm.doc.assessment_plan,
						mode: "Individual Student",
						student: frm.doc.student,
						retry_queued: queued ? 1 : 0,
					},
					callback(response) {
						if (response.message) show_education_job_result(frm, __("AI evaluation queued"));
					},
				});
			}, __("AI Education"));
		}
		if (["Pending Review", "Completed"].includes(frm.doc.custom_ai_evaluation_status)) {
			frm.add_custom_button(__("Review AI Evaluation"), () => {
				frappe.set_route("quantumberg-ai-education");
			}, __("AI Education"));
		}
	},
});
