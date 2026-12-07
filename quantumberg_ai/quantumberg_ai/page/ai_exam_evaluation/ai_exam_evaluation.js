frappe.pages["ai-exam-evaluation"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("AI Exam Evaluation"),
		single_column: true,
	});

	page.main.html(`<div class="qae-page">
		<header class="qae-header">
			<div class="qae-title"><span class="qae-title-icon">✿</span><div>
				<h1>${__("AI Exam Evaluation")}</h1>
				<p>${__("Evaluate student answer sheets with AI, verify results, re-evaluate and approve marks.")}</p>
			</div></div>
			<div class="qae-teacher"><span class="qae-notification">♧</span><span class="qae-avatar">T</span><b>${__("Teacher")}</b></div>
		</header>
		<section class="qae-context"></section>
		<div class="qae-layout">
			<aside class="qae-roster-panel"></aside>
			<main class="qae-review-panel"><div class="qae-loading">${__("Loading assessments...")}</div></main>
		</div>
		<div class="qae-dialog-host"></div>
	</div>`);

	const root = page.main.find(".qae-page");
	const state = {
		options: {},
		data: {},
		filters: {},
		roster: [],
		selectedStudent: null,
		review: null,
		questionIndex: 0,
		reviewDirty: false,
		dirtyQuestions: new Set(),
		search: "",
	};
	const esc = value => frappe.utils.escape_html(value == null ? "" : String(value));
	const num = value => Number(value || 0).toLocaleString();
	const call = (method, args, success, failure) => frappe.call({
		method: `quantumberg_ai.services.ai_education.api.${method}`,
		args,
		callback(response) {
			if (response.message !== undefined && success) success(response.message);
		},
		error(response) {
			if (failure) failure(response);
		},
	});

	function notify(message, indicator = "green") {
		frappe.show_alert({message, indicator});
	}

	function plan() {
		return (state.options.assessment_plans || []).find(item => item.name === state.filters.assessment_plan);
	}

	function currentStudent() {
		return state.roster.find(item => item.student === state.selectedStudent);
	}

	function planOptions() {
		return (state.options.assessment_plans || []).filter(item =>
			(!state.filters.academic_year || item.academic_year === state.filters.academic_year)
			&& (!state.filters.course || item.course === state.filters.course)
			&& (!state.filters.student_group || item.student_group === state.filters.student_group)
		);
	}

	function selectedLabel(name, field) {
		const item = (state.options[field] || []).find(row => row.name === name);
		return item ? (item.course_name || item.student_group_name || item.name) : name;
	}

	function renderContext() {
		const selectedPlan = plan();
		const visiblePlans = planOptions();
		const paper = (state.data.papers || []).find(item => item.name === selectedPlan?.name) || selectedPlan;
		const years = state.options.academic_years || [];
		const groups = state.options.student_groups || [];
		const courses = state.options.courses || [];
		root.find(".qae-context").html(`<label>${__("Assessment Plan")}<select class="qae-filter-plan">
				<option value="">${__("Select assessment")}</option>${visiblePlans.map(item =>
					`<option value="${esc(item.name)}" ${item.name === selectedPlan?.name ? "selected" : ""}>${esc(item.assessment_name || item.name)}</option>`
				).join("")}</select></label>
			<label>${__("Academic Year")}<select class="qae-filter-year"><option value="">${__("All years")}</option>
				${years.map(item => `<option value="${esc(item.name)}" ${(state.filters.academic_year || selectedPlan?.academic_year) === item.name ? "selected" : ""}>${esc(item.name)}</option>`).join("")}</select></label>
			<label>${__("Class / Section")}<select class="qae-filter-group"><option value="">${__("All groups")}</option>
				${groups.map(item => `<option value="${esc(item.name)}" ${(state.filters.student_group || selectedPlan?.student_group) === item.name ? "selected" : ""}>${esc(item.student_group_name || item.name)}</option>`).join("")}</select></label>
			<label>${__("Subject")}<select class="qae-filter-course"><option value="">${__("All subjects")}</option>
				${courses.map(item => `<option value="${esc(item.name)}" ${(state.filters.course || selectedPlan?.course) === item.name ? "selected" : ""}>${esc(item.course_name || item.name)}</option>`).join("")}</select></label>
			<div class="qae-paper"><span>${__("Question Paper")}</span>${paper?.custom_question_paper
				? `<a href="${esc(paper.custom_question_paper)}" target="_blank" rel="noopener">${esc(paper.custom_question_paper.split("/").pop())}</a><span class="qae-attached">✓ ${esc(paper.custom_question_paper_status || __("Attached"))}</span>`
				: `<span class="qae-muted">${__("No paper attached")}</span>`}
				<button class="btn btn-default qae-upload-paper" ${selectedPlan ? "" : "disabled"}>${paper?.custom_question_paper ? __("Replace Paper") : __("Upload Question Paper")}</button>
				${paper?.custom_question_paper && paper.custom_question_paper_status !== "Extracted"
					? `<button class="btn btn-default qae-extract-paper">${__("Extract Questions")}</button>` : ""}
			</div>
		`);
		bindContext();
		root.find(".qae-upload-paper").on("click", openQuestionPaperUploader);
		root.find(".qae-extract-paper").on("click", extractQuestionPaper);
	}

	function renderRoster() {
		const filtered = state.roster.filter(row => {
			const query = state.search.trim().toLowerCase();
			return !query || `${row.student} ${row.student_name || ""} ${row.group_roll_number || ""}`.toLowerCase().includes(query);
		});
		const selectedGroup = state.filters.student_group || plan()?.student_group;
		root.find(".qae-roster-panel").html(`<div class="qae-roster-head">
				<div><h2>${__("Students")} ${selectedGroup ? `<small>(${esc(selectedLabel(selectedGroup, "student_groups"))})</small>` : ""}</h2><b>${num(state.roster.length)}</b></div>
				<input class="qae-roster-search" type="search" placeholder="${__("Search by Roll No. or Name")}" value="${esc(state.search)}">
			</div>
			<div class="qae-roster-table"><div class="qae-roster-columns"><span>${__("Roll No.")}</span><span>${__("Student Name")}</span><span>${__("Status")}</span></div>
			${filtered.map(row => `<button class="qae-roster-row ${row.student === state.selectedStudent ? "active" : ""}" data-student="${esc(row.student)}">
				<span>${esc(row.group_roll_number || row.student)}</span><strong>${esc(row.student_name || row.student)}</strong>
				<span class="qae-status qae-status-${esc(String(row.status || "Pending").toLowerCase().replace(/\s+/g, "-"))}">${esc(row.status || __("Pending"))}</span>
			</button>`).join("") || `<div class="qae-empty">${state.filters.assessment_plan ? __("No students found.") : __("Select an Assessment Plan.")}</div>`}
			</div>
			<div class="qae-roster-footer">
				<button class="btn btn-default qae-upload-roster">${__("Upload Answer Sheets")}</button>
				<button class="btn btn-default qae-upload-zip">${__("Bulk ZIP Upload")}</button>
				<button class="btn btn-primary qae-evaluate-group">${__("Generate AI Evaluations")}</button>
			</div>
			<div class="qae-upload-result" aria-live="polite"></div>`);
		root.find(".qae-roster-search").on("input", function () {
			state.search = $(this).val();
			const cursor = this.selectionStart;
			renderRoster();
			const input = root.find(".qae-roster-search").get(0);
			input.focus();
			input.setSelectionRange(cursor, cursor);
		});
		root.find(".qae-roster-row").on("click", function () {
			selectStudent($(this).data("student"));
		});
		root.find(".qae-upload-roster").on("click", () => openUploader(false));
		root.find(".qae-upload-zip").on("click", () => openUploader(true));
		root.find(".qae-evaluate-group").on("click", () => runEvaluation(null));
	}

	function sourceLabel(source) {
		return [source.chapter, source.topic, source.page_number ? `${__("Page")} ${source.page_number}` : ""]
			.filter(Boolean).join(" · ");
	}

	function renderReview() {
		const row = currentStudent();
		const review = state.review;
		const questions = review?.details?.questions || [];
		const question = questions[state.questionIndex];
		const selectedPlan = plan();
		const isApproved = row?.status === "Approved";
		const hasEvaluation = ["Pending Review", "Approved", "Completed"].includes(row?.status);
		if (!row) {
			root.find(".qae-review-panel").html(`<div class="qae-empty-state"><span>✧</span><h2>${__("Select an assessment and student")}</h2><p>${__("Choose a student from the roster to review answer sheets and evaluation results.")}</p></div>`);
			return;
		}
		if (!review || !question) {
			root.find(".qae-review-panel").html(`<div class="qae-student-summary">
				<div class="qae-student-id">♙</div><div><h2>${esc(row.student_name || row.student)}</h2><span>${__("Roll No.")} ${esc(row.group_roll_number || row.student)} · ${esc(selectedLabel(selectedPlan?.student_group, "student_groups"))} · ${esc(selectedLabel(selectedPlan?.course, "courses"))}</span></div>
				<div class="qae-summary-total"><b>${hasEvaluation ? `${esc(row.marks)} / ${esc(row.total_marks)}` : "—"}</b><span>${esc(row.status || __("Pending"))}</span></div>
				<div class="qae-summary-actions"><button class="btn btn-primary qae-evaluate-one" ${row.has_answer_sheet ? "" : "disabled"}>${__("Evaluate Student")}</button>
					${row.answer_sheet ? `<a class="btn btn-default" href="${esc(row.answer_sheet)}" target="_blank" rel="noopener">${__("View Answer Sheet")}</a>` : `<span class="qae-muted">${__("Upload an answer sheet to begin.")}</span>`}</div>
			</div><div class="qae-empty-state qae-status-empty"><span>✧</span><h2>${esc(row.status || __("Not Started"))}</h2>
				<p>${row.error ? esc(row.error) : row.has_answer_sheet ? __("Evaluation details will appear here after AI processing finishes.") : __("Upload an answer sheet for this student, then start the AI evaluation.")}</p></div>`);
			root.find(".qae-evaluate-one").on("click", () => runEvaluation(row.student));
			return;
		}
		const syllabusText = (question.syllabus_sources || []).map(sourceLabel).filter(Boolean).join(" / ");
		const questionsNav = questions.map((item, index) => {
			const flags = item.flags || [];
			const isIssue = item.teacher_review_required || flags.length > 0;
			return `<button class="qae-question-pill ${index === state.questionIndex ? "active" : ""} ${isIssue ? "needs-review" : "verified"}" data-index="${index}">
				<span>Q${esc(item.question_number)}</span><b>${esc(item.awarded_marks)} / ${esc(item.maximum_marks)}</b>${isIssue ? " !" : " ✓"}
			</button>`;
		}).join("");
		root.find(".qae-review-panel").html(`<div class="qae-student-summary">
				<div class="qae-student-id">♙</div><div><h2>${esc(review.student_name || review.student)}</h2><span>${__("Roll No.")} ${esc(row.group_roll_number || row.student)} · ${esc(selectedLabel(selectedPlan?.student_group, "student_groups"))} · ${esc(selectedLabel(selectedPlan?.course, "courses"))}</span></div>
				<div class="qae-summary-total"><span>${__("Total Questions")}: <b>${questions.length}</b></span><span>${__("Maximum Marks")}: <b>${esc(review.total_marks)}</b></span><span>${__("AI Suggested")}: <b>${esc(review.marks)} / ${esc(review.total_marks)}</b></span></div>
				<button class="btn btn-primary qae-approve" ${isApproved ? "disabled" : ""}>${isApproved ? __("Approved") : "✓ " + __("Approve Evaluation")}</button>
			</div>
			<nav class="qae-question-nav">${questionsNav}</nav>
			<div class="qae-question-title"><div><h2>${__("Question")} ${esc(question.question_number)}</h2><span>${__("Maximum Marks")}: ${esc(question.maximum_marks)}</span></div>
				<p>${esc(question.question_text)}</p><div class="qae-question-controls">
					<button class="btn btn-default qae-prev" ${state.questionIndex === 0 ? "disabled" : ""}>‹ ${__("Previous")}</button>
					<button class="btn btn-default qae-next" ${state.questionIndex >= questions.length - 1 ? "disabled" : ""}>${__("Next")} ›</button>
				</div></div>
			<div class="qae-evidence-grid">
				<article class="qae-evidence-card"><h3>▤ ${__("Question Paper (Original)")}</h3>
					${selectedPlan?.custom_question_paper ? `<a href="${esc(selectedPlan.custom_question_paper)}" target="_blank" rel="noopener">${__("Open question paper")} ↗</a>` : `<span class="qae-muted">${__("No question paper attached")}</span>`}
					<div class="qae-paper-preview">${esc(question.question_text)}</div></article>
				<article class="qae-evidence-card"><h3>▧ ${__("Student Answer Sheet (Handwritten)")}</h3>
					${review.answer_sheet ? `<a href="${esc(review.answer_sheet)}" target="_blank" rel="noopener">${__("Open answer sheet")} ↗</a>` : `<span class="qae-muted">${__("No answer sheet")}</span>`}
					<div class="qae-answer-preview">${esc(question.student_answer || __("No answer found"))}</div></article>
				<article class="qae-evidence-card qae-reference-card"><h3>✧ ${__("AI Reference Answer (From Syllabus)")}</h3>
					<p>${esc(question.reference_answer || __("No supported syllabus answer; teacher review required."))}</p>
					<small>${esc(syllabusText || __("No syllabus citations available"))}</small></article>
			</div>
			<div class="qae-stage-grid">
				<article><h3>▣ ${__("AI Evaluation 1 (Primary)")}</h3><b>${esc(question.primary_marks ?? question.awarded_marks)} / ${esc(question.maximum_marks)}</b><p>${esc(question.explanation || "")}</p></article>
				<article><h3>⬟ ${__("AI Verification 2 (Independent)")}</h3><b>${question.verification_marks == null ? __("Not run") : `${esc(question.verification_marks)} / ${esc(question.maximum_marks)}`}</b><p>${esc(question.verification_explanation || __("No independent verification details."))}</p></article>
				<article><h3>⟳ ${__("AI Re-evaluation (Final Recommendation)")}</h3><b>${esc(question.awarded_marks)} / ${esc(question.maximum_marks)}</b><p>${esc(question.reevaluation_explanation || question.feedback || "")}</p></article>
			</div>
			<div class="qae-teacher-grid">
				<section class="qae-criteria"><h3>${__("Evaluation Criteria (AI Recommendation)")}</h3>
					<div class="qae-criteria-score"><span>${esc(question.evaluation || __("Requires Teacher Review"))}</span><b>${esc(question.confidence || 0)} ${__("confidence")}</b></div>
					<p>${esc(question.explanation || "")}</p><div class="qae-flags">${(question.flags || []).map(flag => `<span>${esc(flag.replaceAll("_", " "))}</span>`).join("")}</div></section>
				<section class="qae-teacher-review"><h3>✎ ${__("Teacher Review (Editable)")}</h3>
					<label>${__("Final Marks")}<input class="qae-final-marks" type="number" min="0" max="${esc(question.maximum_marks)}" step="0.01" value="${esc(question.awarded_marks)}" ${isApproved ? "disabled" : ""}></label>
					<label>${__("Teacher Comments")}<textarea class="qae-teacher-comments" rows="3" ${isApproved ? "disabled" : ""}>${esc(question.feedback || "")}</textarea></label>
					<div class="qae-save-actions"><button class="btn btn-default qae-save" ${isApproved ? "disabled" : ""}>${__("Save Changes")}</button><button class="btn btn-primary qae-save-approve" ${isApproved ? "disabled" : ""}>${__("Save & Approve")}</button></div>
				</section>
			</div>
			<footer class="qae-review-footer"><button class="btn btn-default qae-prev-bottom" ${state.questionIndex === 0 ? "disabled" : ""}>‹ ${__("Previous Question")}</button>
				<strong>${__("Question")} ${state.questionIndex + 1} ${__("of")} ${questions.length}</strong>
				<button class="btn btn-default qae-next-bottom" ${state.questionIndex >= questions.length - 1 ? "disabled" : ""}>${__("Next Question")} ›</button></footer>`);
		root.find(".qae-question-pill").on("click", function () {
			captureCurrentQuestion();
			state.questionIndex = Number($(this).data("index"));
			renderReview();
		});
		root.find(".qae-prev, .qae-prev-bottom").on("click", () => changeQuestion(-1));
		root.find(".qae-next, .qae-next-bottom").on("click", () => changeQuestion(1));
		root.find(".qae-save").on("click", () => saveReview(false));
		root.find(".qae-save-approve, .qae-approve").on("click", () =>
			frappe.confirm(__("Approve this evaluation using the teacher marks shown?"), () => saveReview(true))
		);
		root.find(".qae-final-marks, .qae-teacher-comments").on("input", () => {
			state.reviewDirty = true;
			state.dirtyQuestions.add(state.questionIndex);
		});
	}

	function changeQuestion(delta) {
		captureCurrentQuestion();
		const count = state.review?.details?.questions?.length || 0;
		state.questionIndex = Math.max(0, Math.min(count - 1, state.questionIndex + delta));
		renderReview();
	}

	function captureCurrentQuestion() {
		const question = state.review?.details?.questions?.[state.questionIndex];
		if (!question || !state.dirtyQuestions.has(state.questionIndex)) return;
		question.awarded_marks = root.find(".qae-final-marks").val();
		question.feedback = root.find(".qae-teacher-comments").val();
	}

	function discardEditsThen(callback, onCancel) {
		if (!state.reviewDirty) {
			callback();
			return;
		}
		frappe.confirm(
			__("Discard unsaved teacher review edits?"),
			() => {
				state.reviewDirty = false;
				state.dirtyQuestions.clear();
				callback();
			},
			onCancel
		);
	}

	function render() {
		renderContext();
		renderRoster();
		renderReview();
	}

	function refreshData() {
		if (!state.filters.assessment_plan) return;
		call("dashboard_data", {filters: state.filters}, data => {
			state.data = data || {};
			renderContext();
		});
	}

	function refreshRoster(loadSelectedReview = true) {
		const selectedPlan = plan();
		if (!selectedPlan) {
			state.roster = [];
			state.selectedStudent = null;
			state.review = null;
			render();
			return;
		}
		call("get_native_result_roster", {
			assessment_plan: selectedPlan.name,
			mode: selectedPlan.student_group ? "Entire Student Group" : "Assessment Roster",
		}, roster => {
			state.roster = roster || [];
			if (!state.roster.some(row => row.student === state.selectedStudent)) {
				state.selectedStudent = state.roster[0]?.student || null;
				state.review = null;
				state.reviewDirty = false;
				state.dirtyQuestions.clear();
			}
			const row = currentStudent();
			render();
			if (loadSelectedReview && row?.assessment_result
				&& ["Pending Review", "Approved", "Completed"].includes(row.status)
				&& state.review?.name !== row.assessment_result) {
				loadReview(row);
			}
		});
	}

	function loadReview(row) {
		state.review = null;
		state.reviewDirty = false;
		state.dirtyQuestions.clear();
		renderReview();
		call("get_native_result_review", {assessment_result: row.assessment_result}, review => {
			if (state.selectedStudent !== row.student) return;
			state.review = review;
			state.questionIndex = 0;
			renderReview();
		});
	}

	function selectStudent(studentId) {
		if (state.selectedStudent === studentId) return;
		discardEditsThen(() => {
			state.selectedStudent = studentId;
			state.review = null;
			state.questionIndex = 0;
			renderRoster();
			const row = currentStudent();
			if (row?.assessment_result && ["Pending Review", "Approved", "Completed"].includes(row.status)) {
				loadReview(row);
			} else {
				renderReview();
			}
		});
	}

	function saveReview(approve) {
		const row = currentStudent();
		const question = state.review?.details?.questions?.[state.questionIndex];
		if (!row?.assessment_result || !question) return;
		captureCurrentQuestion();
		const changes = [...state.dirtyQuestions].map(index => {
			const item = state.review.details.questions[index];
			return {
				question_number: item.question_number,
				awarded_marks: item.awarded_marks,
				feedback: item.feedback,
			};
		});
		call("review_native_result", {
			assessment_result: row.assessment_result,
			question_changes: JSON.stringify(changes),
			approve: approve ? 1 : 0,
		}, () => {
			notify(approve ? __("Evaluation approved") : __("Question review saved"));
			state.review = null;
			state.reviewDirty = false;
			state.dirtyQuestions.clear();
			refreshRoster();
			refreshData();
		});
	}

	function runEvaluation(studentId) {
		const selectedPlan = plan();
		if (!selectedPlan) return;
		call("generate_native_evaluation", {
			assessment_plan: selectedPlan.name,
			mode: studentId
				? "Individual Student"
				: selectedPlan.student_group ? "Entire Student Group" : "Assessment Roster",
			student: studentId || null,
		}, result => {
			notify(__("{0} evaluation(s) queued.", [result.queued?.length || 0]));
			refreshRoster();
		});
	}

	function uploadFile(file, studentId) {
		if (!studentId) {
			root.find(".qae-upload-result").text(__("Choose a student first."));
			return;
		}
		call("upload_answer_sheet", {
			assessment_plan: state.filters.assessment_plan,
			student: studentId,
			file_url: file.file_url,
		}, () => {
			root.find(".qae-upload-result").text(__("Answer sheet uploaded."));
			notify(__("Answer sheet uploaded"));
			refreshRoster();
		});
	}

	function openUploader(isZip) {
		const selectedPlan = plan();
		if (!selectedPlan) {
			frappe.msgprint(__("Select an Assessment Plan first."));
			return;
		}
		if (!isZip && !state.selectedStudent) {
			frappe.msgprint(__("Select a student from the roster before uploading an answer sheet."));
			return;
		}
		if (!frappe.ui.FileUploader) {
			frappe.msgprint(__("The file uploader is unavailable. Refresh the page and try again."));
			return;
		}
		new frappe.ui.FileUploader({
			dialog_title: isZip ? __("Bulk Upload Answer Sheets (ZIP)") : __("Upload Answer Sheet"),
			allow_multiple: false,
			restrictions: {allowed_file_types: isZip ? [".zip"] : [".pdf", ".png", ".jpg", ".jpeg"]},
			on_success(file) {
				if (!isZip) {
					uploadFile(file, state.selectedStudent);
					return;
				}
				call("bulk_upload_answer_sheets", {
					assessment_plan: selectedPlan.name,
					file_url: file.file_url,
				}, result => {
					const skipped = result.skipped || [];
					const summary = __("{0} uploaded; {1} skipped.", [result.uploaded?.length || 0, skipped.length]);
					root.find(".qae-upload-result").text(
						summary + (skipped.length ? ` ${skipped.slice(0, 5).map(item => `${item.file}: ${item.reason}`).join(" · ")}` : "")
					);
					refreshRoster();
				});
			},
		});
	}

	function openQuestionPaperUploader() {
		const selectedPlan = plan();
		if (!selectedPlan) {
			frappe.msgprint(__("Select an Assessment Plan first."));
			return;
		}
		if (!frappe.ui.FileUploader) {
			frappe.msgprint(__("The file uploader is unavailable. Refresh the page and try again."));
			return;
		}
		new frappe.ui.FileUploader({
			dialog_title: __("Upload Question Paper"),
			allow_multiple: false,
			restrictions: {allowed_file_types: [".pdf", ".png", ".jpg", ".jpeg"]},
			on_success(file) {
				call("upload_question_paper", {
					assessment_plan: selectedPlan.name,
					file_url: file.file_url,
				}, () => {
					call("extract_native_question_paper", {assessment_plan: selectedPlan.name}, () => {
						notify(__("Question paper uploaded; extraction queued."));
						refreshData();
					});
				});
			},
		});
	}

	function extractQuestionPaper() {
		const selectedPlan = plan();
		if (!selectedPlan) return;
		call("extract_native_question_paper", {assessment_plan: selectedPlan.name}, () => {
			notify(__("Question extraction queued."));
			refreshData();
		});
	}

	function bindContext() {
		root.find(".qae-filter-plan").on("change", function () {
			const selected = (state.options.assessment_plans || []).find(item => item.name === $(this).val());
			discardEditsThen(() => {
				if (selected) {
					state.filters.assessment_plan = selected.name;
					state.filters.academic_year = selected.academic_year || "";
					state.filters.course = selected.course || "";
					state.filters.student_group = selected.student_group || "";
				} else {
					delete state.filters.assessment_plan;
				}
				state.selectedStudent = null;
				state.review = null;
				refreshData();
				refreshRoster();
			}, renderContext);
		});
		root.find(".qae-filter-year, .qae-filter-group, .qae-filter-course").on("change", function () {
			const filter = $(this).hasClass("qae-filter-year") ? "academic_year"
				: $(this).hasClass("qae-filter-group") ? "student_group" : "course";
			const value = $(this).val();
			discardEditsThen(() => {
				if (value) state.filters[filter] = value;
				else delete state.filters[filter];
				const matches = planOptions();
				if (!matches.some(item => item.name === state.filters.assessment_plan)) {
					if (matches[0]) state.filters.assessment_plan = matches[0].name;
					else delete state.filters.assessment_plan;
					state.selectedStudent = null;
					state.review = null;
				}
				refreshData();
				refreshRoster();
			}, renderContext);
		});
	}

	function start() {
		call("get_filter_options", {}, options => {
			state.options = options || {};
			state.filters.assessment_plan = state.options.assessment_plans?.[0]?.name;
			const selectedPlan = plan();
			if (selectedPlan) {
				state.filters.academic_year = selectedPlan.academic_year || "";
				state.filters.course = selectedPlan.course || "";
				state.filters.student_group = selectedPlan.student_group || "";
			}
			call("dashboard_data", {filters: state.filters}, data => {
				state.data = data || {};
				render();
				refreshRoster();
			});
		});
	}

	const priorRefresh = $(wrapper).data("qae-refresh-interval");
	if (priorRefresh) clearInterval(priorRefresh);
	$(wrapper).data("qae-refresh-interval", setInterval(() => {
		if (!frappe.get_route().includes("ai-exam-evaluation")) return;
		if (state.reviewDirty) return;
		const active = document.activeElement;
		const editing = active && root[0].contains(active) && ["INPUT", "TEXTAREA"].includes(active.tagName);
		if (editing) return;
		refreshRoster();
		refreshData();
	}, 12000));
	frappe.require("/assets/quantumberg_ai/css/ai_exam_evaluation.css", start);
};
