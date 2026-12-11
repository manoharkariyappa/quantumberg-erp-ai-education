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
		<section class="qae-cohort-dashboard"></section>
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
		cohort: null,
		previewProcessingFor: null,
		pagesExpandedFor: null,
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
		const years = state.options.academic_years || [];
		const groups = state.options.student_groups || [];
		const courses = state.options.courses || [];
		root.find(".qae-context").html(`<label>${__("Academic Year")}<select class="qae-filter-year"><option value="">${__("All years")}</option>
				${years.map(item => `<option value="${esc(item.name)}" ${(state.filters.academic_year || selectedPlan?.academic_year) === item.name ? "selected" : ""}>${esc(item.name)}</option>`).join("")}</select></label>
			<label>${__("Class / Section")}<select class="qae-filter-group"><option value="">${__("All groups")}</option>
				${groups.map(item => `<option value="${esc(item.name)}" ${(state.filters.student_group || selectedPlan?.student_group) === item.name ? "selected" : ""}>${esc(item.student_group_name || item.name)}</option>`).join("")}</select></label>
			<label>${__("Subject")}<select class="qae-filter-course"><option value="">${__("All subjects")}</option>
				${courses.map(item => `<option value="${esc(item.name)}" ${(state.filters.course || selectedPlan?.course) === item.name ? "selected" : ""}>${esc(item.course_name || item.name)}</option>`).join("")}</select></label>
			<label>${__("Assessment Plan")}<select class="qae-filter-plan">
				<option value="">${__("Select assessment")}</option>${visiblePlans.map(item =>
					`<option value="${esc(item.name)}" ${item.name === selectedPlan?.name ? "selected" : ""}>${esc(item.assessment_name || item.name)}</option>`
				).join("")}</select></label>
			<div class="qae-reference-plan">${__("Official Answers")}: ${selectedPlan?.custom_reference_answer_file
				? `<a href="${esc(selectedPlan.custom_reference_answer_file)}" target="_blank" rel="noopener">${__("View uploaded answers")} ↗</a>`
				: `<span>${__("Upload answers on the Assessment Plan before evaluation")}</span>`}</div>
		`);
		bindContext();
	}

	function renderCohort() {
		const cohort = state.cohort;
		if (!cohort) {
			root.find(".qae-cohort-dashboard").empty();
			return;
		}
		root.find(".qae-cohort-dashboard").html(`<details class="qae-cohort"><summary>${__('Cohort Analysis')} · ${esc(cohort.completed_evaluations)} ${__('approved evaluations')}</summary>
			<div class="qae-cohort-metrics"><span>${__('Students')}: <b>${esc(cohort.total_students)}</b></span><span>${__('Class / Section')}: <b>${esc(cohort.class || '—')}</b></span><span>${__('Subject')}: <b>${esc(cohort.subject || '—')}</b></span><span>${__('Average marks')}: <b>${cohort.average_class_marks == null ? '—' : esc(cohort.average_class_marks)}</b></span><span>${__('Average percentage')}: <b>${cohort.average_class_percentage == null ? '—' : `${esc(cohort.average_class_percentage)}%`}</b></span></div>
			${cohort.weak_topics?.length ? `<h4>${__('Topics needing support')}</h4><ul>${cohort.weak_topics.map(topic => `<li><b>${esc(topic.topic)}</b> · ${esc(topic.students_struggling)} ${__('students')} · ${esc(topic.recommendation)}</li>`).join('')}</ul>` : `<p>${__('No weak topics identified from approved results.')}</p>`}
			${cohort.commonly_incorrect_questions?.length ? `<h4>${__('Commonly incorrect questions')}</h4><p>${cohort.commonly_incorrect_questions.map(item => `Q${esc(item.question_number)} (${esc(item.students)})`).join(' · ')}</p>` : ''}
			${cohort.students_needing_support?.length ? `<h4>${__('Students who may need support')}</h4><p>${cohort.students_needing_support.map(item => `${esc(item.student_name || item.student)} (${esc(item.percentage)}%)`).join(' · ')}</p>` : ''}</details>`);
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
		const referenceSource = question.reference_source || __("Official answers uploaded on the Assessment Plan");
		const questionsNav = questions.map((item, index) => {
			const flags = item.flags || [];
			const isIssue = item.teacher_review_required || flags.length > 0;
			return `<button class="qae-question-pill ${index === state.questionIndex ? "active" : ""} ${isIssue ? "needs-review" : "verified"}" data-index="${index}">
				<span>Q${esc(item.question_number)}</span><b>${esc(item.awarded_marks)} / ${esc(item.maximum_marks)}</b>${isIssue ? " !" : " ✓"}
			</button>`;
		}).join("");
		const matchingPages = new Set((question.page_references || []).map(Number));
		const pagePreviews = (review.preprocessed_pages || []).map(page => `
			<button class="qae-page-thumb ${matchingPages.has(Number(page.page_number)) ? "matches-answer" : ""}" data-page="${esc(page.page_number)}" data-src="${esc(page.file_url)}" aria-label="${__('Open page')} ${esc(page.page_number)}">
				<img src="${esc(page.file_url)}" alt="${__('Answer sheet page')} ${esc(page.page_number)}" loading="lazy">
				<span>${__('Page')} ${esc(page.page_number)} · ${esc(page.width)}×${esc(page.height)}</span>
			</button>`).join("");
		root.find(".qae-review-panel").html(`<div class="qae-student-summary">
				<div class="qae-student-id">♙</div><div><h2>${esc(review.student_name || review.student)}</h2><span>${__("Roll No.")} ${esc(row.group_roll_number || row.student)} · ${esc(selectedLabel(selectedPlan?.student_group, "student_groups"))} · ${esc(selectedLabel(selectedPlan?.course, "courses"))}</span></div>
				<div class="qae-summary-total"><span>${__("Total Questions")}: <b>${questions.length}</b></span><span>${__("Maximum Marks")}: <b>${esc(review.total_marks)}</b></span><span>${__("AI Suggested")}: <b>${esc(review.marks)} / ${esc(review.total_marks)}</b></span></div>
				<button class="btn btn-primary qae-approve" ${isApproved ? "disabled" : ""}>${isApproved ? __("Approved") : "✓ " + __("Approve Evaluation")}</button>
			</div>
			<details class="qae-page-section" ${state.pagesExpandedFor === review.name ? "open" : ""}>
				<summary>${__('View Original Answer Sheet Pages')} <small>${__('Highlighted pages correspond to this question')}</small></summary>
				${pagePreviews ? `<div class="qae-page-previews">${pagePreviews}</div>` : `<p class="qae-muted">${esc(review.preprocessing_status === "Queued" || review.preprocessing_status === "Processing" ? __('Preparing private page previews…') : review.preprocessing_error || __('Open this section to prepare PDF page previews.'))}</p>${review.preprocessing_status === "Queued" || review.preprocessing_status === "Processing" ? "" : `<button class="btn btn-default qae-retry-page-previews">${review.preprocessing_error ? __('Retry page preparation') : __('Prepare PDF pages')}</button>`}`}
			</details>
			<nav class="qae-question-nav">${questionsNav}</nav>
			<div class="qae-question-title"><div><h2>${__("Question")} ${esc(question.question_number)}</h2><span>${__("Maximum Marks")}: ${esc(question.maximum_marks)}</span></div>
				<p>${esc(question.question_text)}</p><div class="qae-question-controls">
					<button class="btn btn-default qae-prev" ${state.questionIndex === 0 ? "disabled" : ""}>‹ ${__("Previous")}</button>
					<button class="btn btn-default qae-next" ${state.questionIndex >= questions.length - 1 ? "disabled" : ""}>${__("Next")} ›</button>
				</div></div>
			<div class="qae-evidence-grid">
				<article class="qae-evidence-card"><h3>▤ ${__("Question (AI Extracted)")}</h3>
					<span class="qae-muted">${__("Read directly from the answer sheet")}</span>
					<div class="qae-paper-preview">${esc(question.question_text)}</div></article>
				<article class="qae-evidence-card"><h3>▧ ${__("AI Extracted Student Answer")}</h3>
					${review.answer_sheet ? `<a href="${esc(review.answer_sheet)}" target="_blank" rel="noopener">${__("Open answer sheet")} ↗</a>` : `<span class="qae-muted">${__("No answer sheet")}</span>`}
					<small class="qae-page-reference">${__('Original PDF page')}: ${(question.page_references || []).map(esc).join(', ') || '—'} · ${__('Type')}: ${esc(question.answer_type || 'text')}</small>
					<div class="qae-answer-preview">${esc(question.student_answer || __("No answer found"))}</div></article>
				<article class="qae-evidence-card qae-reference-card"><h3>✧ ${__("Official Uploaded Answer")}</h3>
					<p>${esc(question.reference_answer || __("No uploaded answer found for this question; evaluation requires teacher review."))}</p>
					<small>${esc(referenceSource)}</small></article>
				<article class="qae-evidence-card"><h3>▤ ${__("Supplemental Syllabus Evidence")}</h3>
					${(question.syllabus_sources || []).length ? question.syllabus_sources.map(source => `<div class="qae-syllabus-source"><small>${esc(source.chunk_id ? `Chunk ${source.chunk_id} · ` : '')}${esc(source.chapter || __('Syllabus'))}${source.topic ? ` · ${esc(source.topic)}` : ''}${source.page_number ? ` · ${__('Page')} ${esc(source.page_number)}` : ''}</small><p>${esc(source.content || '')}</p></div>`).join('') : `<p>${__('No supplemental syllabus evidence retrieved.')}</p>`}</article>
			</div>
			<div class="qae-stage-grid">
				<article><h3>▣ ${__("AI Mark Rationale")}</h3><b>${esc(question.primary_marks ?? question.awarded_marks)} / ${esc(question.maximum_marks)}</b><p>${esc(question.explanation || "")}</p>${(question.missing_points || []).length ? `<strong>${__('Points not credited')}</strong><ul>${question.missing_points.map(point => `<li>${esc(point)}</li>`).join('')}</ul>` : ''}<p><b>${__('AI feedback')}:</b> ${esc(question.ai_feedback || question.feedback || '')}</p></article>
				<article><h3>⬟ ${__("AI Verification 2 (Independent)")}</h3><b>${question.verification_marks == null ? __("Not run") : `${esc(question.verification_marks)} / ${esc(question.maximum_marks)}`}</b><p>${esc(question.verification_explanation || __("No independent verification details."))}</p></article>
				<article><h3>⟳ ${__("AI Re-evaluation (Final Recommendation)")}</h3><b>${esc(question.awarded_marks)} / ${esc(question.maximum_marks)}</b><p>${esc(question.reevaluation_explanation || question.feedback || "")}</p></article>
			</div>
			<div class="qae-teacher-grid">
				<section class="qae-criteria"><h3>${__("Evaluation Criteria (AI Recommendation)")}</h3>
					<div class="qae-criteria-score"><span>${esc(question.evaluation || __("Requires Teacher Review"))}</span><b>${question.confidence == null ? __('Not estimated') : `${Math.round(Number(question.confidence) * 100)}% ${__('grading confidence')}`}</b></div>
					<p>${__('Answer type')}: ${esc(question.answer_type || 'text')} · ${__('Handwriting confidence')}: ${question.handwriting_confidence == null ? __('Not estimated') : `${Math.round(Number(question.handwriting_confidence) * 100)}%`} · ${__('Page')}: ${(question.page_references || []).map(esc).join(', ') || '—'}</p>
					<p>${esc(question.explanation || "")}</p><div class="qae-flags">${(question.flags || []).map(flag => `<span>${esc(flag.replaceAll("_", " "))}</span>`).join("")}</div></section>
				<section class="qae-teacher-review"><h3>✎ ${__("Teacher Review (Editable)")}</h3>
					<label>${__("Final Marks")}<input class="qae-final-marks" type="number" min="0" max="${esc(question.maximum_marks)}" step="0.01" value="${esc(question.awarded_marks)}" ${isApproved ? "disabled" : ""}></label>
					<label>${__("Teacher Comments")}<textarea class="qae-teacher-comments" rows="3" ${isApproved ? "disabled" : ""}>${esc(question.teacher_feedback || "")}</textarea></label>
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
		root.find(".qae-page-thumb").on("click", function () {
			const src = $(this).data("src");
			const page = $(this).data("page");
			const viewer = new frappe.ui.Dialog({
				title: `${__('Answer Sheet Page')} ${page}`,
				size: "large",
				fields: [{fieldtype: "HTML", fieldname: "image"}],
			});
			viewer.$wrapper.addClass("qae-page-viewer");
			viewer.fields_dict.image.$wrapper.html(`<div class="qae-page-viewer-stage"><img src="${esc(src)}" alt="${__('Answer sheet page')} ${esc(page)}" class="qae-page-viewer-image"></div>`);
			viewer.fields_dict.image.$wrapper.on("click", ".qae-page-viewer-image", function () {
				$(this).toggleClass("zoomed");
				$(this).closest(".qae-page-viewer-stage").toggleClass("zoomed");
			});
			viewer.show();
		});
		root.find(".qae-retry-page-previews").on("click", () => startPagePreprocessing(review.name));
		root.find(".qae-page-section").on("toggle", function () {
			if (!this.open) {
				if (state.pagesExpandedFor === review.name) state.pagesExpandedFor = null;
				return;
			}
			state.pagesExpandedFor = review.name;
			if (review.preprocessed_pages?.length) return;
			if (["Queued", "Processing"].includes(review.preprocessing_status)) {
				state.previewProcessingFor = review.name;
				pollPagePreprocessing(review.name);
			} else {
				startPagePreprocessing(review.name);
			}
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
		question.teacher_feedback = root.find(".qae-teacher-comments").val();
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
			state.cohort = null;
			renderCohort();
			state.roster = [];
			state.selectedStudent = null;
			state.review = null;
			render();
			return;
		}
		call("get_cohort_analysis", {assessment_plan: selectedPlan.name}, cohort => {
			state.cohort = cohort;
			renderCohort();
		});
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

	function startPagePreprocessing(resultName) {
		if (state.previewProcessingFor === resultName) return;
		state.previewProcessingFor = resultName;
		if (state.review?.name === resultName) {
			state.review.preprocessing_status = "Queued";
			renderReview();
		}
		call("prepare_native_answer_sheet_pages", {assessment_result: resultName}, () => {
			pollPagePreprocessing(resultName);
		}, () => {
			state.previewProcessingFor = null;
			if (state.review?.name === resultName) {
				state.review.preprocessing_status = "Failed";
				state.review.preprocessing_error = __("Could not start PDF preview processing.");
				renderReview();
			}
		});
	}

	function pollPagePreprocessing(resultName) {
		setTimeout(() => {
			if (state.review?.name !== resultName) {
				state.previewProcessingFor = null;
				return;
			}
			call("get_native_result_review", {assessment_result: resultName}, review => {
				state.review = review;
				renderReview();
				if (["Queued", "Processing"].includes(review.preprocessing_status)) {
					pollPagePreprocessing(resultName);
				} else {
					state.previewProcessingFor = null;
				}
			});
		}, 2500);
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
				teacher_feedback: item.teacher_feedback,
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
		if (!selectedPlan.custom_reference_answer_file) {
			frappe.msgprint(__("Upload the official answers on the selected Assessment Plan before starting evaluation."));
			return;
		}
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

	function uploadFiles(files, studentId) {
		if (!studentId) {
			root.find(".qae-upload-result").text(__("Choose a student first."));
			return;
		}
		call("upload_answer_sheets", {
			assessment_plan: state.filters.assessment_plan,
			student: studentId,
			file_urls: files.map(file => file.file_url),
		}, result => {
			const message = __("{0} files saved as a {1}-page answer sheet on Assessment Result {2}.", [
				result.source_file_count, result.page_count, result.assessment_result,
			]);
			root.find(".qae-upload-result").text(message);
			notify(__("Answer sheets uploaded"));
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
		let uploader;
		const uploadedFiles = [];
		const studentId = state.selectedStudent;
		uploader = new frappe.ui.FileUploader({
			dialog_title: isZip ? __("Bulk Upload Answer Sheets (ZIP)") : __("Upload Multiple Answer Sheets"),
			allow_multiple: !isZip,
			allow_toggle_private: false,
			make_attachments_public: false,
			upload_notes: isZip ? "" : __("Select all files for this student's answer sheet. They will be combined in selection order and replace the current answer sheet."),
			restrictions: {allowed_file_types: isZip ? [".zip"] : [".pdf", ".png", ".jpg", ".jpeg"]},
			on_success(file) {
				if (!isZip) {
					uploadedFiles.push(file);
					if (uploadedFiles.length === uploader.uploader.files.length) {
						uploader.dialog && uploader.dialog.hide();
						uploadFiles(uploadedFiles, studentId);
					}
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
