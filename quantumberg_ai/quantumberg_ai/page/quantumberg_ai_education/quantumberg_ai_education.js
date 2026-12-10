frappe.pages["quantumberg-ai-education"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Quantumberg AI Education"),
		single_column: true,
	});

	page.main.html(`
		<div class="qai-dashboard">
			<section class="qai-hero">
				<div>
					<div class="qai-eyebrow">${__("QUANTUMBERG AI EDUCATION")}</div>
					<h1>${__("Education overview")}</h1>
					<p>${__("AI-assisted assessment, evaluation and performance insights — all in one place.")}</p>
				</div>
				<button class="btn qai-ai-badge"><span class="qai-spark">✦</span>${__("AI-powered evaluation")}</button>
			</section>

			<nav class="qai-tabs" aria-label="${__("Dashboard sections")}">
				<button class="qai-tab" data-tab="overview"><span>⌂</span>${__("Overview")}</button>
				<button class="qai-tab" data-tab="syllabus"><span>▤</span>${__("Syllabus")}</button>
				<button class="qai-tab" data-tab="papers"><span>▧</span>${__("Question Papers")}</button>
				<button class="qai-tab" data-tab="sheets"><span>▣</span>${__("Answer Sheets")}</button>
				<button class="qai-tab active" data-tab="evaluations"><span>✧</span>${__("AI Evaluation")}</button>
				<button class="qai-tab" data-tab="reports"><span>▥</span>${__("Reports")}</button>
			</nav>

			<div class="qai-filters"></div>
			<div class="qai-actions"></div>
			<main class="qai-content"><div class="qai-loading">${__("Loading education data...")}</div></main>
		</div>
	`);

	const state = {
		filters: {},
		tab: "evaluations",
		evaluationMode: "Entire Student Group",
		options: {},
		resultRoster: [],
		selectedStudents: new Set(),
		selectedResult: null,
		resultReview: null,
		activeQuestion: 0,
		data: {},
	};
	const root = page.main.find(".qai-dashboard");
	const escapeHtml = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
	const formatNumber = (value) => Number(value || 0).toLocaleString();
	const docLink = (doctype, name, label) => name
		? `<a href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${escapeHtml(label || name)}</a>`
		: `<span class="qai-muted">—</span>`;
	const fileLink = (url, label) => url
		? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label || __("Open file"))}</a>`
		: `<span class="qai-muted">—</span>`;

	function call(method, args, onSuccess, onError) {
		frappe.call({
			method: `quantumberg_ai.services.ai_education.api.${method}`,
			args,
			callback(response) {
				if (response.message && onSuccess) onSuccess(response.message);
			},
			error(response) {
				if (onError) onError(response);
			},
		});
	}

	function showSuccess(message) {
		frappe.show_alert({message, indicator: "green"});
	}

	function createUploadDialog(title, fields, method) {
		const dialog = new frappe.ui.Dialog({
			title,
			fields,
			primary_action_label: __("Upload"),
			primary_action(values) {
				dialog.get_primary_btn().prop("disabled", true);
				frappe.call({
					method: `quantumberg_ai.services.ai_education.api.${method}`,
					args: values,
					callback(response) {
						if (response.message) {
							dialog.hide();
							showSuccess(__("Upload added to the education workspace"));
							loadDashboard();
						}
					},
					error() {
						dialog.get_primary_btn().prop("disabled", false);
					},
				});
			},
		});
		dialog.show();
	}

	function uploadActions() {
		const actions = {
			overview: [
				["Upload Syllabus", "syllabus"],
				["Upload Question Paper", "paper"],
				["Upload Answer Sheet", "sheet"],
			],
			syllabus: [["Upload Syllabus", "syllabus"]],
			papers: [["Upload Question Paper", "paper"]],
			sheets: [["Upload Answer Sheet", "sheet"]],
			evaluations: [],
			reports: [],
		}[state.tab] || [];

		root.find(".qai-actions").html(actions.map(([label, kind], index) =>
			`<button class="btn ${index === 0 ? "btn-primary" : "btn-default"} qai-upload" data-kind="${kind}">${__("Add")} ${__(label)}</button>`
		).join(""));

		root.find(".qai-upload").on("click", function () {
			const kind = $(this).data("kind");
			if (kind === "syllabus") {
				createUploadDialog(__("Upload Syllabus"), [
					{fieldtype: "Link", options: "Course", fieldname: "course", label: __("Course"), reqd: 1},
					{fieldtype: "Attach", fieldname: "file_url", label: __("Syllabus File"), reqd: 1},
				], "upload_syllabus");
			} else if (kind === "paper") {
				createUploadDialog(__("Upload Question Paper"), [
					{fieldtype: "Link", options: "Assessment Plan", fieldname: "assessment_plan", label: __("Assessment Plan"), reqd: 1},
					{fieldtype: "Attach", fieldname: "file_url", label: __("Question Paper File"), reqd: 1},
				], "upload_question_paper");
			} else {
				createUploadDialog(__("Upload Student Answer Sheet"), [
					{fieldtype: "Link", options: "Assessment Plan", fieldname: "assessment_plan", label: __("Assessment Plan"), reqd: 1},
					{fieldtype: "Link", options: "Student", fieldname: "student", label: __("Student"), reqd: 1},
					{fieldtype: "Attach", fieldname: "file_url", label: __("Answer Sheet File"), reqd: 1},
				], "upload_answer_sheet");
			}
		});
	}

	function renderFilters(options) {
		state.options = options || {};
		const controls = [
			["academic_year", __("Academic Year"), options.academic_years || []],
			["program", __("Program"), options.programs || []],
			["course", __("Course"), options.courses || []],
			["assessment_plan", __("Assessment Plan"), options.assessment_plans || []],
			["student_group", __("Student Group"), options.student_groups || []],
			["student", __("Student"), options.students || []],
		];
		const statusOptions = ["", "Not Started", "Queued", "Processing", "Completed", "Pending Review", "Approved", "Failed"];
		root.find(".qai-filters").html(`
			<div class="qai-filter-label">${__("FILTERS")}</div>
			${controls.map(([field, label, rows]) => `
				<label class="qai-filter">
					<span>${escapeHtml(label)}</span>
					<select data-filter="${field}">
						<option value="">${__("All")}</option>
						${rows.map(row => `<option value="${escapeHtml(row.name)}">${escapeHtml(row[`${field === "assessment_plan" ? "assessment_name" : field === "program" ? "program_name" : field === "course" ? "course_name" : field === "student_group" ? "student_group_name" : field === "student" ? "student_name" : "name"}`] || row.name)}</option>`).join("")}
					</select>
				</label>
			`).join("")}
			<label class="qai-filter">
				<span>${__("Evaluation Status")}</span>
				<select data-filter="evaluation_status">
					${statusOptions.map(value => `<option value="${value}">${value ? __(value) : __("All")}</option>`).join("")}
				</select>
			</label>
			<button class="qai-clear-filters">${__("Clear")}</button>
		`);
		root.find(".qai-filter select").each(function () {
			$(this).val(state.filters[$(this).data("filter")] || "");
		});
		root.find(".qai-filter select").on("change", function () {
			const key = $(this).data("filter");
			const value = $(this).val();
			if (value) state.filters[key] = value;
			else delete state.filters[key];
			loadDashboard();
		});
		root.find(".qai-clear-filters").on("click", () => {
			state.filters = {};
			loadDashboard();
		});
	}

	function renderCards(counts) {
		const cards = [
			{label: __("Courses"), value: counts.courses_with_syllabuses, icon: "▤", note: __("with syllabuses")},
			{label: __("Assessment Plans"), value: counts.assessment_plans_with_papers, icon: "▧", note: __("with question papers")},
			{label: __("Answer Sheets"), value: counts.answer_sheets, icon: "♧", note: __("uploaded")},
			{label: __("Evaluated (AI)"), value: counts.evaluated_sheets, icon: "✧", note: __("AI evaluations")},
			{label: __("Approved Evaluations"), value: counts.approved_evaluations, icon: "▥", note: __("teacher approved")},
		];
		return `<div class="qai-metrics">${cards.map((card, index) => `
			<div class="qai-metric">
				<div class="qai-metric-icon qai-icon-${index}">${card.icon}</div>
				<div class="qai-metric-copy"><strong>${formatNumber(card.value)}</strong><span>${escapeHtml(card.label)}</span><small>${escapeHtml(card.note)}</small></div>
				${index === 3 ? `<span class="qai-metric-pill">${formatNumber(counts.evaluations_pending_review)} ${__("to review")}</span>` : ""}
			</div>
		`).join("")}</div>`;
	}

	function renderWorkflow() {
		const steps = [
			{label: __("Upload Syllabus"), sub: __("Course content"), icon: "▤", kind: "syllabus"},
			{label: __("Upload Question Paper"), sub: __("Assessment plan"), icon: "▧", kind: "paper"},
			{label: __("Upload Answer Sheets"), sub: __("Individual students"), icon: "▣", kind: "sheet"},
			{label: __("AI Evaluation"), sub: __("Marks & feedback"), icon: "✧", kind: "evaluations"},
			{label: __("Publish Results"), sub: __("After approval"), icon: "▥", kind: "evaluations"},
		];
		return `<div class="qai-workflow">${steps.map((step, index) => `
			<div class="qai-step-wrap">
				<button class="qai-step ${index === 3 ? "qai-step-highlight" : ""}" data-kind="${step.kind}">
					<span class="qai-step-icon">${step.icon}</span>
					<strong>${escapeHtml(step.label)}</strong>
					<small>${escapeHtml(step.sub)}</small>
				</button>
				${index < steps.length - 1 ? `<span class="qai-step-arrow">→</span>` : ""}
			</div>
		`).join("")}</div>`;
	}

	function table(columns, rows, emptyMessage) {
		if (!rows.length) return `<div class="qai-empty">${escapeHtml(emptyMessage || __("No records found"))}</div>`;
		return `<div class="qai-table-wrap"><table class="qai-table"><thead><tr>${columns.map(col => `<th>${escapeHtml(col.label)}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `
			<tr>${columns.map(col => `<td>${row[col.field] || `<span class="qai-muted">—</span>`}</td>`).join("")}</tr>
		`).join("")}</tbody></table></div>`;
	}

	function renderRecent(data) {
		const items = [
			...(data.syllabuses || []).map(row => ({date: row.modified, icon: "▤", title: __("Course syllabus"), detail: row.course_name || row.name, link: docLink("Course", row.name)})),
			...(data.papers || []).map(row => ({date: row.modified, icon: "▧", title: __("Assessment question paper"), detail: row.assessment_name || row.name, link: docLink("Assessment Plan", row.name)})),
			...(data.sheets || []).filter(row => row.custom_answer_sheet).map(row => ({date: row.modified, icon: "▣", title: __("Answer sheet uploaded"), detail: row.student_name || row.student || row.name, link: docLink("Assessment Result", row.name)})),
			...(data.evaluations || []).map(row => ({date: row.modified, icon: "✧", title: __("AI evaluation"), detail: `${row.custom_ai_evaluation_status} · ${row.custom_ai_marks || 0}/${row.custom_ai_total_marks || 0}`, link: docLink("Assessment Result", row.name)})),
		].filter(item => item.date).sort((a, b) => new Date(b.date) - new Date(a.date)).slice(0, 5);
		return items.length
			? `<div class="qai-activity">${items.map(item => `<div class="qai-activity-row"><span class="qai-activity-icon">${item.icon}</span><div><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.detail)}</small></div><time>${frappe.datetime.comment_when(item.date)}</time>${item.link}</div>`).join("")}</div>`
			: `<div class="qai-empty">${__("Your recent syllabus, paper, sheet and evaluation activity will appear here.")}</div>`;
	}

	function renderAnalytics(data) {
		const rows = data.analytics?.course_averages || [];
		if (!rows.length) return `<div class="qai-empty">${__("Teacher-approved evaluation data will appear here.")}</div>`;
		const max = Math.max(...rows.map(row => Number(row.average_percentage) || 0), 1);
		return `<div class="qai-bars">${rows.slice(0, 6).map(row => `
			<div class="qai-bar-row"><span>${escapeHtml(row.course || __("Unassigned"))}</span><div class="qai-bar-track"><i style="width:${Math.min(100, (Number(row.average_percentage) / max) * 100)}%"></i></div><strong>${escapeHtml(row.average_percentage)}%</strong></div>
		`).join("")}</div>`;
	}

	function renderOverview(data) {
		const counts = data.counts || {};
		const attention = (data.evaluations || []).reduce(
			(total, row) => total + Number(row.custom_ai_review_question_count || 0),
			0
		);
		return `${renderCards(counts)}
			<div class="qai-overview-grid">
				<section class="qai-panel qai-panel-workflow">
					<div class="qai-panel-heading"><div><h2>${__("Assessment Workflow")}</h2><p>${__("A clear path from course syllabus to published results.")}</p></div></div>
					${renderWorkflow()}
				</section>
				<section class="qai-panel">
					<div class="qai-panel-heading"><div><h2>${__("Recent Activity")}</h2><p>${__("Latest updates from your education workspace.")}</p></div></div>
					${renderRecent(data)}
				</section>
				<section class="qai-panel qai-panel-analytics">
					<div class="qai-panel-heading"><div><h2>${__("Evaluation Summary")}</h2><p>${__("Course averages from approved evaluations.")}</p></div><button class="qai-text-link" data-tab="reports">${__("View reports")} →</button></div>
					${renderAnalytics(data)}
				</section>
				<section class="qai-panel">
					<div class="qai-panel-heading"><div><h2>${__("Review Attention")}</h2><p>${__("Uncertain marks remain with teachers until confirmed.")}</p></div><span class="qai-attention-count">${formatNumber(attention)}</span></div>
					<div class="qai-review-summary">
						<div><strong>${formatNumber(counts.evaluations_pending_review)}</strong><span>${__("evaluations awaiting review")}</span></div>
						<div><strong>${formatNumber(attention)}</strong><span>${__("questions requiring confirmation")}</span></div>
					</div>
					<button class="btn btn-default qai-open-reviews" data-tab="evaluations">${__("Open review queue")}</button>
				</section>
			</div>`;
	}

	function renderSyllabus(data) {
		return `<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Syllabus Library")}</h2><p>${__("Course-linked source documents and processing status.")}</p></div></div>
			${table([
				{label: __("Course"), field: "course"},
				{label: __("Syllabus"), field: "title"},
				{label: __("File"), field: "file"},
				{label: __("Status"), field: "status"},
				{label: __("Chunks"), field: "chunks"},
				{label: __("Last Processed"), field: "processed"},
				{label: __("Action"), field: "action"},
			], (data.syllabuses || []).map(row => ({
				course: docLink("Course", row.name, row.course_name),
				title: escapeHtml(row.course_name || row.name),
				file: fileLink(row.custom_syllabus_file),
				status: `<span class="qai-status" title="${escapeHtml(row.custom_syllabus_error || "")}">${escapeHtml(row.custom_syllabus_status || "Not Processed")}</span>`,
				chunks: formatNumber(row.custom_syllabus_chunks),
				processed: row.custom_syllabus_last_processed ? frappe.datetime.str_to_user(row.custom_syllabus_last_processed) : "—",
				action: !row.custom_syllabus_file
					? `<span class="qai-muted">${__("No syllabus")}</span>`
					: row.custom_syllabus_status === "Processing"
						? `<span class="qai-muted">${__("Processing")}</span>`
						: `<button class="qai-inline-action" data-action="process-syllabus" data-name="${escapeHtml(row.name)}" data-retry="${row.custom_syllabus_status === "Queued" ? 1 : 0}">${row.custom_syllabus_status === "Queued" ? __("Retry queued job") : __("Process / Reprocess")}</button>`,
			})))}
		</section>`;
	}

	function renderPapers(data) {
		return `<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Assessment Papers")}</h2><p>${__("Question papers linked to native Education Assessment Plans.")}</p></div></div>
			${table([
				{label: __("Assessment Plan"), field: "plan"},
				{label: __("Course"), field: "course"},
				{label: __("Question Paper"), field: "paper"},
				{label: __("Questions"), field: "questions"},
				{label: __("Maximum Marks"), field: "marks"},
				{label: __("Extraction"), field: "status"},
				{label: __("Action"), field: "action"},
			], (data.papers || []).map(row => ({
				plan: docLink("Assessment Plan", row.name, row.assessment_name || row.name),
				course: docLink("Course", row.course),
				paper: fileLink(row.custom_question_paper),
				questions: formatNumber(row.custom_question_count),
				marks: formatNumber(row.maximum_assessment_score),
				status: `<span class="qai-status" title="${escapeHtml(row.custom_question_paper_error || "")}">${escapeHtml(row.custom_question_paper_status || "Not Processed")}</span>`,
				action: !row.custom_question_paper
					? `<span class="qai-muted">${__("No question paper")}</span>`
					: row.custom_question_paper_status === "Processing"
						? `<span class="qai-muted">${__("Processing")}</span>`
						: `<button class="qai-inline-action" data-action="extract-paper" data-name="${escapeHtml(row.name)}" data-retry="${row.custom_question_paper_status === "Queued" ? 1 : 0}">${row.custom_question_paper_status === "Queued" ? __("Retry queued job") : __("Extract / Reprocess")}</button>`,
			})))}
		</section>`;
	}

	function renderSheets(data) {
		return `<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Student Answer Sheets")}</h2><p>${__("Each submission remains linked to its student and assessment.")}</p></div></div>
			${table([
				{label: __("Student"), field: "student"},
				{label: __("Assessment"), field: "assessment"},
				{label: __("Course"), field: "course"},
				{label: __("Answer Sheet"), field: "file"},
				{label: __("Processing"), field: "processing"},
				{label: __("Evaluation"), field: "evaluation"},
				{label: __("Action"), field: "action"},
			], (data.sheets || []).map(row => ({
				student: docLink("Student", row.student, row.student_name),
				assessment: docLink("Assessment Plan", row.assessment_plan),
				course: docLink("Course", row.course),
				file: fileLink(row.custom_answer_sheet),
				processing: `<span class="qai-status" title="${escapeHtml(row.custom_ai_error || row.custom_ai_job_id || "")}">${escapeHtml(row.custom_ai_evaluation_status || "Not Started")}</span>`,
				evaluation: ["Pending Review", "Approved"].includes(row.custom_ai_evaluation_status)
					? `${formatNumber(row.custom_ai_marks)} / ${formatNumber(row.custom_ai_total_marks)} (${escapeHtml(row.custom_ai_percentage)}%)`
					: "—",
				action: row.custom_ai_evaluation_status === "Approved"
					? `<span class="qai-muted">${__("Approved")}</span>`
					: row.custom_ai_evaluation_status === "Queued"
						? `<button class="qai-inline-action" data-action="retry-queued" data-plan="${escapeHtml(row.assessment_plan)}" data-student="${escapeHtml(row.student)}">${__("Retry queued job")}</button>`
						: ["Processing", "Completed"].includes(row.custom_ai_evaluation_status)
							? row.custom_ai_evaluation_status === "Completed"
								? `<button class="qai-inline-action" data-action="open-review" data-name="${escapeHtml(row.name)}">${__("Review")}</button>`
								: `<span class="qai-muted">${__("Processing")}</span>`
							: row.custom_answer_sheet && ["Not Started", "Failed"].includes(row.custom_ai_evaluation_status)
					? `<button class="qai-inline-action" data-action="evaluate-one" data-name="${escapeHtml(row.name)}" data-plan="${escapeHtml(row.assessment_plan)}" data-student="${escapeHtml(row.student)}">${__("Evaluate")}</button>`
					: row.custom_answer_sheet && row.custom_ai_evaluation_status === "Pending Review"
						? `<button class="qai-inline-action" data-action="open-review" data-name="${escapeHtml(row.name)}">${__("Review")}</button>`
						: row.custom_answer_sheet ? "—" : `<span class="qai-muted">${__("No answer sheet")}</span>`,
			})))}
		</section>`;
	}

	function renderEvaluations(data) {
		const selectedPlan = state.filters.assessment_plan || "";
		const selectedPlanDoc = (state.options.assessment_plans || []).find(plan => plan.name === selectedPlan);
		const matchingPlans = (state.options.assessment_plans || []).filter(plan =>
			(!state.filters.academic_year || plan.academic_year === state.filters.academic_year)
			&& (!state.filters.course || plan.course === state.filters.course)
			&& (!state.filters.student_group || plan.student_group === state.filters.student_group)
		);
		const selectedGroup = state.filters.student_group || selectedPlanDoc?.student_group || "";
		const selectedCourse = state.filters.course || selectedPlanDoc?.course || "";
		const selectedYear = state.filters.academic_year || selectedPlanDoc?.academic_year || "";
		const plan = (data.papers || []).find(row => row.name === selectedPlan) || selectedPlanDoc || {};
		const roster = state.resultRoster;
		const uploaded = roster.filter(row => row.has_answer_sheet).length;
		const evaluated = roster.filter(row => ["Pending Review", "Approved"].includes(row.status)).length;
		const pending = roster.filter(row => row.status === "Pending Review").length;
		const course = (data.syllabuses || []).find(row => row.name === selectedPlanDoc?.course);
		const steps = [
			{label: __("Setup"), done: Boolean(plan.custom_question_paper_status === "Extracted" && course?.custom_syllabus_status === "Completed")},
			{label: __("Upload Answer Sheets"), active: true},
			{label: __("AI Evaluation"), done: evaluated > 0},
			{label: __("Verification & Re-evaluation"), done: evaluated > 0},
			{label: __("Teacher Review & Approve"), done: roster.some(row => row.status === "Approved")},
		];
		const years = [...new Set((state.options.academic_years || []).map(row => row.name))];
		const groups = state.options.student_groups || [];
		const courses = state.options.courses || [];
		const review = state.resultReview;
		const activeQuestion = review?.details?.questions?.[state.activeQuestion];
		const selectedStudent = roster.find(row => row.student === state.selectedResult?.student);
		const resultApproved = selectedStudent?.status === "Approved";

		return `<div class="qai-eval-workbench">
			<header class="qai-eval-header">
				<div class="qai-eval-title">
					<span class="qai-eval-title-icon">✧</span>
					<div><h1>${__("AI Exam Evaluation")}</h1><p>${__("Evaluate student answer sheets with AI, verify, re-evaluate and approve marks.")}</p></div>
				</div>
				<div class="qai-eval-context">
					<label>${__("Assessment Plan")}<select class="qai-context-plan"><option value="">${__("Select assessment")}</option>
						${matchingPlans.map(item => `<option value="${escapeHtml(item.name)}" ${selectedPlan === item.name ? "selected" : ""}>${escapeHtml(item.assessment_name || item.name)}</option>`).join("")}</select></label>
					<label>${__("Academic Year")}<select class="qai-context-year"><option value="">${__("All years")}</option>
						${years.map(year => `<option value="${escapeHtml(year)}" ${selectedYear === year ? "selected" : ""}>${escapeHtml(year)}</option>`).join("")}</select></label>
					<label>${__("Class / Section")}<select class="qai-context-group"><option value="">${__("All groups")}</option>
						${groups.map(group => `<option value="${escapeHtml(group.name)}" ${selectedGroup === group.name ? "selected" : ""}>${escapeHtml(group.student_group_name || group.name)}</option>`).join("")}</select></label>
					<label>${__("Subject")}<select class="qai-context-course"><option value="">${__("All subjects")}</option>
						${courses.map(course => `<option value="${escapeHtml(course.name)}" ${selectedCourse === course.name ? "selected" : ""}>${escapeHtml(course.course_name || course.name)}</option>`).join("")}</select></label>
					<div class="qai-context-paper"><span>${__("Question Paper")}</span>${plan.custom_question_paper
						? `${fileLink(plan.custom_question_paper, plan.custom_question_paper.split("/").pop())}<span class="qai-status">${escapeHtml(plan.custom_question_paper_status || __("Attached"))}</span>`
						: `<span class="qai-muted">${__("No paper attached")}</span>`}</div>
					<div class="qai-context-paper"><span>${__("Official Reference Answers")}</span>${plan.reference_answer_file
						? fileLink(plan.reference_answer_file, plan.reference_answer_file.split("/").pop())
						: `<span class="qai-muted">${__("Upload on the Assessment Plan before evaluation")}</span>`}</div>
				</div>
			</header>

			<nav class="qai-eval-steps">${steps.map((step, index) => `
				<div class="qai-eval-step ${step.active ? "active" : ""} ${step.done ? "done" : ""}">
					<span>${step.done ? "✓" : index + 1}</span><strong>${escapeHtml(step.label)}</strong>
				</div>${index < steps.length - 1 ? `<i></i>` : ""}
			`).join("")}</nav>

			<div class="qai-eval-upload-roster">
				<section class="qai-panel qai-upload-panel">
					<div class="qai-panel-heading"><div><h2>☁ ${__("Student Answer Sheets Upload")}</h2><p>${__("Upload individual files or a ZIP named with student IDs.")}</p></div></div>
					<div class="qai-drop-zone" id="qai-answer-upload-zone">
						<span class="qai-upload-cloud">⇧</span><strong>${__("Drag & drop answer sheets here")}</strong>
						<span>${__("or click to browse files")}</span><small>${__("Supported: PDF, JPG, JPEG, PNG · Max 20 MB per file")}</small>
					</div>
					<div class="qai-upload-buttons">
						<button class="btn btn-primary qai-upload-files">⇧ ${__("Upload Files")}</button>
						<button class="btn btn-default qai-upload-zip">▣ ${__("Bulk Upload (ZIP)")}</button>
					</div>
					<div class="qai-upload-hint">${__("Filenames should begin with the student's ID or full name. Use the row's Upload action for an individual student; unmatched files are reported.")}</div>
					<div class="qai-bulk-progress" aria-live="polite"></div>
				</section>

				<section class="qai-panel qai-roster-panel">
					<div class="qai-panel-heading"><div><h2>▤ ${__("Uploaded Answer Sheets")} ${selectedGroup ? `(${escapeHtml(groups.find(row => row.name === selectedGroup)?.student_group_name || selectedGroup)})` : ""}</h2></div>
						<div class="qai-roster-counts"><span>${__("Total")}: <b>${formatNumber(roster.length)}</b></span><span>${__("Uploaded")}: <b>${formatNumber(uploaded)}</b></span><span>${__("Evaluated")}: <b>${formatNumber(evaluated)}</b></span><span>${__("Pending")}: <b>${formatNumber(pending)}</b></span></div></div>
					<div class="qai-roster-actions">
						<label><input type="checkbox" class="qai-select-all-students"> ${__("Select all")}</label>
						<button class="btn btn-primary qai-run-selected" ${selectedPlan ? "" : "disabled"}>${__("Generate AI Evaluation")}</button>
					</div>
					${table([
						{label: "", field: "select"},
						{label: __("Roll No."), field: "roll"},
						{label: __("Student Name"), field: "student"},
						{label: __("Answer Sheet"), field: "answer"},
						{label: __("Uploaded On"), field: "uploaded"},
						{label: __("Status"), field: "status"},
						{label: __("Action"), field: "action"},
					], roster.map(row => ({
						select: `<input type="checkbox" class="qai-select-student" data-student="${escapeHtml(row.student)}" ${state.selectedStudents.has(row.student) ? "checked" : ""}>`,
						roll: escapeHtml(row.group_roll_number || row.student),
						student: `<button class="qai-student-open" data-student="${escapeHtml(row.student)}">${escapeHtml(row.student_name || row.student)}</button>`,
						answer: row.answer_sheet ? fileLink(row.answer_sheet, row.answer_sheet.split("/").pop()) : `<span class="qai-muted">${__("No file")}</span>`,
						uploaded: row.uploaded_on ? frappe.datetime.str_to_user(row.uploaded_on) : "—",
						status: `<span class="qai-status qai-status-${escapeHtml((row.status || "Not Started").toLowerCase().replace(/\\s+/g, "-"))}" title="${escapeHtml(row.error || "")}">${escapeHtml(row.status || "Not Started")}</span>`,
						action: row.status === "Pending Review" && row.assessment_result
							? `<button class="qai-inline-action" data-action="select-review" data-student="${escapeHtml(row.student)}">${__("Review")}</button>`
							: ["Not Started", "Failed"].includes(row.status) && row.has_answer_sheet
								? `<button class="qai-inline-action" data-action="evaluate-one" data-student="${escapeHtml(row.student)}" data-plan="${escapeHtml(selectedPlan)}">${__("Evaluate")}</button>`
								: row.status === "Queued"
									? `<button class="qai-inline-action" data-action="retry-one" data-student="${escapeHtml(row.student)}" data-plan="${escapeHtml(selectedPlan)}">${__("Retry")}</button>`
										: row.status === "Approved"
											? `<button class="qai-inline-action" data-action="select-review" data-student="${escapeHtml(row.student)}">${__("View")}</button>`
											: !row.has_answer_sheet
												? `<button class="qai-inline-action" data-action="upload-one" data-student="${escapeHtml(row.student)}">${__("Upload")}</button>`
												: "—",
					})))}
				</section>
			</div>

			${review && selectedStudent && activeQuestion ? `
				<section class="qai-panel qai-question-review">
					<div class="qai-review-topline">
						<div><h2>${escapeHtml(selectedStudent.student_name || selectedStudent.student)}</h2><span>${__("Roll No.")} ${escapeHtml(selectedStudent.group_roll_number || selectedStudent.student)} · ${escapeHtml(groups.find(row => row.name === selectedGroup)?.student_group_name || selectedGroup)} · ${escapeHtml(courses.find(row => row.name === selectedCourse)?.course_name || selectedCourse)}</span></div>
						<div class="qai-review-totals"><span>${__("Total Questions")}: <b>${review.details.questions.length}</b></span><span>${__("Maximum Marks")}: <b>${escapeHtml(review.total_marks)}</b></span><span>${__("AI Suggested")}: <b>${escapeHtml(review.marks)} / ${escapeHtml(review.total_marks)}</b></span></div>
						${fileLink(review.answer_sheet, __("View Full Answer Sheet"))}
					</div>
					<div class="qai-question-workarea">
						<aside class="qai-question-nav"><h3>${__("Questions")} (${review.details.questions.length})</h3>${review.details.questions.map((question, index) => `
							<button class="${index === state.activeQuestion ? "active" : ""}" data-question-index="${index}">
								<span>Q${escapeHtml(question.question_number)}</span>
								<b>${escapeHtml(question.awarded_marks)} / ${escapeHtml(question.maximum_marks)}</b>
							</button>`).join("")}</aside>
						<div class="qai-question-detail">
							<div class="qai-question-heading"><div><span>Q${escapeHtml(activeQuestion.question_number)}</span><b>${__("Maximum Marks")}: ${escapeHtml(activeQuestion.maximum_marks)}</b></div><p>${escapeHtml(activeQuestion.question_text)}</p></div>
							<div class="qai-evidence-grid">
								<article><h4>▤ ${__("Question Paper (Original)")}</h4>${fileLink(plan.custom_question_paper, __("Open question paper"))}<p>${escapeHtml(activeQuestion.question_text)}</p></article>
								<article><h4>▧ ${__("Student Answer (Uploaded)")}</h4>${fileLink(review.answer_sheet, __("Open answer sheet"))}<p>${escapeHtml(activeQuestion.student_answer || __("No answer found"))}</p></article>
								<article class="qai-reference"><h4>✦ ${__("Uploaded Reference Answer")}</h4><p>${escapeHtml(activeQuestion.reference_answer || __("No uploaded reference answer; teacher review required."))}</p><small>${escapeHtml(activeQuestion.reference_source || __("Official answer key from the Assessment Plan"))}</small></article>
							</div>
							<div class="qai-stage-grid">
								<article><h4>✧ ${__("AI Evaluation (Primary)")}</h4><strong>${escapeHtml(activeQuestion.primary_marks ?? activeQuestion.awarded_marks)} / ${escapeHtml(activeQuestion.maximum_marks)}</strong><p>${escapeHtml(activeQuestion.explanation || "")}</p></article>
								<article><h4>⬟ ${__("AI Verification (Independent)")}</h4><strong>${activeQuestion.verification_marks == null ? __("Not run") : `${escapeHtml(activeQuestion.verification_marks)} / ${escapeHtml(activeQuestion.maximum_marks)}`}</strong><p>${escapeHtml(activeQuestion.verification_explanation || __("Independent verification is available after primary evaluation."))}</p></article>
								<article><h4>⟳ ${__("AI Re-evaluation (Recommendation)")}</h4><strong>${escapeHtml(activeQuestion.awarded_marks)} / ${escapeHtml(activeQuestion.maximum_marks)}</strong><p>${escapeHtml(activeQuestion.feedback || "")}</p></article>
							</div>
							<div class="qai-teacher-review">
								<div class="qai-rubric"><h4>${__("Evaluation Criteria (AI Recommendation)")}</h4><div>${escapeHtml(activeQuestion.evaluation || __("Review required"))} · ${escapeHtml(activeQuestion.confidence || 0)} ${__("confidence")}</div>
									${(activeQuestion.flags || []).map(flag => `<span class="qai-review-flag">${escapeHtml(flag.replaceAll("_", " "))}</span>`).join("")}</div>
								<div class="qai-teacher-fields"><h4>${__("Teacher Review (Editable)")}</h4>
									<label>${__("Final Marks")}<input class="qai-teacher-marks" type="number" min="0" max="${escapeHtml(activeQuestion.maximum_marks)}" step="0.01" value="${escapeHtml(activeQuestion.awarded_marks)}" ${resultApproved ? "disabled" : ""}></label>
									<label>${__("Teacher Comments")}<textarea class="qai-teacher-feedback" rows="3" ${resultApproved ? "disabled" : ""}>${escapeHtml(activeQuestion.feedback || "")}</textarea></label>
								</div>
							</div>
							<div class="qai-review-footer">
								<button class="btn btn-default qai-prev-question" ${state.activeQuestion === 0 ? "disabled" : ""}>← ${__("Previous Question")}</button>
								<strong>${__("Question")} ${state.activeQuestion + 1} ${__("of")} ${review.details.questions.length}</strong>
								<button class="btn btn-default qai-next-question" ${state.activeQuestion >= review.details.questions.length - 1 ? "disabled" : ""}>${__("Next Question")} →</button>
								<button class="btn btn-default qai-save-question" ${resultApproved ? "disabled" : ""}>${__("Save Changes")}</button>
								<button class="btn btn-primary qai-approve-evaluation" ${resultApproved ? "disabled" : ""}>${resultApproved ? __("Approved") : __("Approve Evaluation")}</button>
							</div>
						</div>
					</div>
				</section>` : ""}
		</div>`;
	}

	function renderReports(data) {
		const analytics = data.analytics || {};
		return `<div class="qai-report-grid">
			<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Course Performance")}</h2><p>${__("Average percentage for teacher-approved evaluations.")}</p></div></div>${renderAnalytics(data)}</section>
			<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Assessment Performance")}</h2><p>${__("Assessment averages from reviewed results.")}</p></div></div>
				${table([{label: __("Assessment Plan"), field: "plan"}, {label: __("Average"), field: "average"}],
					(analytics.assessment_averages || []).map(row => ({
						plan: docLink("Assessment Plan", row.assessment_plan),
						average: `${escapeHtml(row.average_percentage)}%`,
					})))}
			</section>
		</div>`;
	}

	function renderCurrentTab(data) {
		root.toggleClass("qai-is-evaluation", state.tab === "evaluations");
		const renderer = {
			overview: renderOverview,
			syllabus: renderSyllabus,
			papers: renderPapers,
			sheets: renderSheets,
			evaluations: renderEvaluations,
			reports: renderReports,
		}[state.tab] || renderOverview;
		root.find(".qai-content").html(renderer(data));
		uploadActions();
		if (state.tab === "evaluations") attachAnswerDropzone();
		bindContentActions();
	}

	function selectedPlan() {
		return (state.options.assessment_plans || []).find(plan => plan.name === state.filters.assessment_plan);
	}

	function refreshRoster() {
		const plan = selectedPlan();
		if (!plan) {
			state.resultRoster = [];
			state.selectedStudents.clear();
			state.selectedResult = null;
			state.resultReview = null;
			renderCurrentTab(state.data);
			return;
		}
		call("get_native_result_roster", {
			assessment_plan: plan.name,
			mode: plan.student_group ? "Entire Student Group" : "Assessment Roster",
		}, roster => {
			if (state.tab !== "evaluations" || state.filters.assessment_plan !== plan.name) return;
			state.resultRoster = roster || [];
			const available = new Set(state.resultRoster.map(row => row.student));
			state.selectedStudents = new Set([...state.selectedStudents].filter(student => available.has(student)));
			if (state.selectedResult) {
				state.selectedResult = state.resultRoster.find(row => row.student === state.selectedResult.student) || null;
				if (!["Pending Review", "Approved", "Completed"].includes(state.selectedResult?.status)) {
					state.resultReview = null;
				}
			}
			renderCurrentTab(state.data);
			if (
				state.selectedResult
				&& ["Pending Review", "Approved", "Completed"].includes(state.selectedResult.status)
				&& state.resultReview?.name !== state.selectedResult.assessment_result
			) {
				loadReviewForStudent(state.selectedResult.student);
			}
		});
	}

	function resolveUploadedStudent(fileName) {
		const stem = fileName.split("/").pop().replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9]+/g, "");
		const matches = state.resultRoster.filter(row => [row.student, row.student_name].some(value => {
			const alias = String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
			return alias.length >= 3 && stem.startsWith(alias);
		}));
		return matches.length === 1 ? matches[0] : null;
	}

	function handleAnswerUpload(fileDoc, selectedStudentId = null) {
		const student = selectedStudentId
			? state.resultRoster.find(row => row.student === selectedStudentId)
			: resolveUploadedStudent(fileDoc.file_name || fileDoc.name || "");
		if (!student) {
			root.find(".qai-bulk-progress").text(
				__("Could not match {0} to one student. Rename the file to start with the student ID or full name, or select exactly one student first.", [fileDoc.file_name || fileDoc.name])
			);
			return;
		}
		call("upload_answer_sheet", {
			assessment_plan: state.filters.assessment_plan,
			student: student.student,
			file_url: fileDoc.file_url,
		}, response => {
			root.find(".qai-bulk-progress").text(
				__("Uploaded {0} for {1}.", [fileDoc.file_name || fileDoc.name, student.student_name || student.student])
			);
			showSuccess(__("Answer sheet uploaded"));
			refreshRoster();
		});
	}

	function openAnswerUploader(isZip, wrapper, allowMultiple = !isZip, selectedStudentId = null) {
		if (!state.filters.assessment_plan) {
			frappe.msgprint(__("Select an Assessment Plan first."));
			return;
		}
		new frappe.ui.FileUploader({
			wrapper,
			dialog_title: isZip ? __("Bulk Upload Answer Sheets (ZIP)") : __("Upload Answer Sheets"),
			allow_multiple: allowMultiple,
			restrictions: {
				allowed_file_types: isZip ? [".zip"] : [".pdf", ".png", ".jpg", ".jpeg"],
			},
			on_success(fileDoc) {
				if (!isZip) {
					handleAnswerUpload(fileDoc, selectedStudentId);
					return;
				}
				call("bulk_upload_answer_sheets", {
					assessment_plan: state.filters.assessment_plan,
					file_url: fileDoc.file_url,
				}, result => {
					const details = (result.skipped || []).map(item => `${item.file}: ${item.reason}`).join("\n");
					root.find(".qai-bulk-progress").text(
						__("{0} answer sheet(s) uploaded; {1} skipped.", [
							result.uploaded?.length || 0,
							result.skipped?.length || 0,
						]) + (details ? `\n${details}` : "")
					);
					loadDashboard();
				});
			},
		});
	}

	function attachAnswerDropzone() {
		const wrapper = root.find("#qai-answer-upload-zone");
		if (!wrapper.length || !frappe.ui.FileUploader) return;
		new frappe.ui.FileUploader({
			wrapper,
			allow_multiple: true,
			restrictions: {allowed_file_types: [".pdf", ".png", ".jpg", ".jpeg"]},
			on_success: handleAnswerUpload,
			upload_notes: __("Answer sheet filenames should begin with the student's ID or full name."),
		});
	}

	function loadReviewForStudent(studentId) {
		const rosterRow = state.resultRoster.find(row => row.student === studentId);
		state.selectedResult = rosterRow || null;
		state.resultReview = null;
		state.activeQuestion = 0;
		if (!rosterRow?.assessment_result || !["Pending Review", "Approved", "Completed"].includes(rosterRow.status)) {
			renderCurrentTab(state.data);
			return;
		}
		call("get_native_result_review", {assessment_result: rosterRow.assessment_result}, review => {
			if (state.selectedResult?.student !== studentId) return;
			state.resultReview = review;
			renderCurrentTab(state.data);
		});
	}

	function saveQuestionReview(approve) {
		if (!state.selectedResult?.assessment_result || !state.resultReview) return;
		const question = state.resultReview.details.questions[state.activeQuestion];
		const changes = [{
			question_number: question.question_number,
			awarded_marks: root.find(".qai-teacher-marks").val(),
			feedback: root.find(".qai-teacher-feedback").val(),
		}];
		frappe.call({
			method: "quantumberg_ai.services.ai_education.api.review_native_result",
			args: {
				assessment_result: state.selectedResult.assessment_result,
				question_changes: JSON.stringify(changes),
				approve: approve ? 1 : 0,
			},
			callback(response) {
				if (response.message) {
					showSuccess(approve ? __("Evaluation approved") : __("Question review saved"));
					state.resultReview = null;
					loadDashboard();
				}
			},
		});
	}

	function showNativeReview(resultName) {
		call("get_native_result_review", {assessment_result: resultName}, result => {
			const questions = result.details?.questions || [];
			const blindEvaluator = frappe.user_roles.includes("Evaluator")
				&& !frappe.user_roles.includes("Head Examiner")
				&& !frappe.user_roles.includes("Exam Controller");
			const reviewIdentity = blindEvaluator
				? `${__("Script")} ${escapeHtml(result.name)}`
				: escapeHtml(result.student_name || result.student || result.name);
			const reviewHtml = questions.map(question => `
				<div class="qai-review-question" data-question="${escapeHtml(question.question_number)}">
					<div class="qai-review-question-heading">
						<strong>${__("Question")} ${escapeHtml(question.question_number)} · ${escapeHtml(question.maximum_marks)} ${__("marks")}</strong>
						<span>${escapeHtml(question.evaluation || "")}</span>
					</div>
					<p><strong>${__("Question")}:</strong> ${escapeHtml(question.question_text)}</p>
					<p><strong>${__("Student answer")}:</strong> ${escapeHtml(question.student_answer || __("No answer found"))}</p>
					<p><strong>${__("Uploaded reference answer")}:</strong> ${escapeHtml(question.reference_answer || __("No uploaded reference answer; teacher review required."))}</p>
					<p><strong>${__("AI explanation")}:</strong> ${escapeHtml(question.explanation || "")}</p>
					<div class="qai-review-sources"><strong>${__("Syllabus sources")}:</strong> ${escapeHtml((question.syllabus_sources || []).map(source => [
						source.chapter, source.topic, source.page_number ? `${__("Page")} ${source.page_number}` : ""
					].filter(Boolean).join(" · ")).join("; ") || __("None"))}</div>
					<label>${__("Teacher feedback")}<textarea data-field="feedback" rows="2">${escapeHtml(question.feedback || "")}</textarea></label>
					<label>${__("Awarded marks")}<input data-field="marks" type="number" min="0" max="${escapeHtml(question.maximum_marks)}" step="0.01" value="${escapeHtml(question.awarded_marks)}"></label>
				</div>
			`).join("") || `<div class="qai-empty">${__("No question-level evaluation details are available.")}</div>`;
			const dialog = new frappe.ui.Dialog({
				title: `${__("Review AI Evaluation")} · ${reviewIdentity}`,
				size: "large",
				fields: [{fieldtype: "HTML", fieldname: "review_html"}],
				primary_action_label: __("Approve Evaluation"),
				primary_action() {
					saveNativeReview(dialog, resultName, true);
				},
			});
			dialog.fields_dict.review_html.$wrapper.html(`
				<div class="qai-review-summary">
					<div><strong>${escapeHtml(result.status || "")}</strong><span>${__("Status")}</span></div>
					<div><strong>${escapeHtml(result.marks)} / ${escapeHtml(result.total_marks)}</strong><span>${__("AI marks")}</span></div>
					<div><strong>${escapeHtml(result.percentage)}%</strong><span>${__("Percentage")}</span></div>
				</div>
				<p>${fileLink(result.answer_sheet, __("View answer sheet"))}</p>
				${reviewHtml}
			`);
			dialog.set_secondary_action(() => saveNativeReview(dialog, resultName, false));
			dialog.set_secondary_action_label(__("Save Review"));
			dialog.show();
		});
	}

	function saveNativeReview(dialog, resultName, approve) {
		const questionChanges = [];
		dialog.fields_dict.review_html.$wrapper.find(".qai-review-question").each(function () {
			const question = $(this);
			questionChanges.push({
				question_number: question.data("question"),
				awarded_marks: question.find('[data-field="marks"]').val(),
				feedback: question.find('[data-field="feedback"]').val(),
			});
		});
		dialog.get_primary_btn().prop("disabled", true);
		frappe.call({
			method: "quantumberg_ai.services.ai_education.api.review_native_result",
			args: {
				assessment_result: resultName,
				question_changes: JSON.stringify(questionChanges),
				approve: approve ? 1 : 0,
			},
			callback(response) {
				dialog.get_primary_btn().prop("disabled", false);
				if (response.message) {
					if (approve) dialog.hide();
					showSuccess(approve ? __("Evaluation approved") : __("Review changes saved"));
					loadDashboard();
				}
			},
			error() {
				dialog.get_primary_btn().prop("disabled", false);
			},
		});
	}

	function loadResultRoster(planName) {
		if (!planName) {
			state.resultRoster = [];
			root.find(".qai-eval-student-select").html(`<option value="">${__("Select Student")}</option>`);
			return;
		}
		const plan = (state.options.assessment_plans || []).find(item => item.name === planName);
		call("get_native_result_roster", {
			assessment_plan: planName,
			mode: plan?.student_group ? "Entire Student Group" : "Assessment Roster",
		}, roster => {
			if (state.tab !== "evaluations" || state.filters.assessment_plan !== planName) return;
			state.resultRoster = roster || [];
			const students = state.resultRoster.map(row =>
				`<option value="${escapeHtml(row.student)}" ${state.filters.student === row.student ? "selected" : ""}>${escapeHtml(row.student_name || row.student)} · ${escapeHtml(row.status)}</option>`
			).join("");
			root.find(".qai-eval-student-select").html(`<option value="">${__("Select Student")}</option>${students}`);
		});
	}

	function bindContentActions() {
		root.find("[data-tab]").off("click").on("click", function () {
			showTab($(this).data("tab"));
		});
		root.find(".qai-step").off("click").on("click", function () {
			const kind = $(this).data("kind");
			if (["syllabus", "paper", "sheet"].includes(kind)) {
				root.find(`.qai-upload[data-kind="${kind}"]`).trigger("click");
			} else {
				showTab("evaluations");
			}
		});
		root.find(".qai-inline-action").off("click").on("click", function () {
			const name = $(this).data("name");
			const action = $(this).data("action");
			const student = $(this).data("student");
			if (action === "open-review") {
				showNativeReview(name);
				return;
			}
			if (action === "select-review") {
				loadReviewForStudent(student);
				return;
			}
			if (action === "upload-one") {
				openAnswerUploader(false, undefined, false, student);
				return;
			}
			if (action === "process-syllabus") {
				call("process_course_syllabus", {course: name, retry_queued: $(this).data("retry")}, () => {
					showSuccess(__("Syllabus processing has been queued"));
					loadDashboard();
				});
				return;
			}
			if (action === "extract-paper") {
				call("extract_native_question_paper", {assessment_plan: name, retry_queued: $(this).data("retry")}, () => {
					showSuccess(__("Question extraction has been queued"));
					loadDashboard();
				});
				return;
			}
			if (action === "evaluate-one") {
				call("generate_native_evaluation", {
					assessment_plan: $(this).data("plan"),
					mode: "Individual Student",
					student,
				}, () => {
					showSuccess(__("AI evaluation has been queued"));
					loadDashboard();
				});
				return;
			}
			if (action === "retry-one") {
				frappe.confirm(__("Queue a new evaluation for this student?"), () =>
					call("generate_native_evaluation", {
						assessment_plan: $(this).data("plan"),
						mode: "Individual Student",
						student,
						retry_queued: 1,
					}, () => {
						showSuccess(__("A fresh AI evaluation has been queued"));
						loadDashboard();
					})
				);
				return;
			}
			if (action === "retry-queued") {
				frappe.confirm(__("Queue a fresh evaluation job? Any older job will be ignored if it starts later."), () =>
					call("generate_native_evaluation", {
						assessment_plan: $(this).data("plan"),
						mode: "Individual Student",
						student: $(this).data("student"),
						retry_queued: 1,
					}, () => {
						showSuccess(__("A fresh evaluation job has been queued"));
						loadDashboard();
					})
				);
			}
		});
		root.find(".qai-eval-mode").off("change").on("change", function () {
			state.evaluationMode = $(this).val();
			renderCurrentTab(state.data);
		});
		root.find(".qai-eval-plan").off("change").on("change", function () {
			const plan = $(this).val();
			state.filters.assessment_plan = plan;
			if (!plan) delete state.filters.assessment_plan;
			state.resultRoster = [];
			root.find('.qai-filter select[data-filter="assessment_plan"]').val(plan);
			loadDashboard();
		});
		root.find(".qai-eval-group-select").off("change").on("change", function () {
			const group = $(this).val();
			if (group) state.filters.student_group = group;
			else delete state.filters.student_group;
			root.find('.qai-filter select[data-filter="student_group"]').val(group);
			loadDashboard();
		});
		root.find(".qai-generate-evaluation").off("click").on("click", function () {
			const assessmentPlan = root.find(".qai-eval-plan").val();
			const mode = root.find(".qai-eval-mode").val();
			const student = root.find(".qai-eval-student-select").val();
			const plan = (state.options.assessment_plans || []).find(item => item.name === assessmentPlan);
			const selectedGroup = state.filters.student_group;
			if (!assessmentPlan) {
				frappe.msgprint(__("Select an Assessment Plan."));
				return;
			}
			if (mode === "Individual Student" && !student) {
				frappe.msgprint(__("Select a student from the Assessment Plan roster."));
				return;
			}
			if (mode === "Entire Student Group" && selectedGroup && plan?.student_group !== selectedGroup) {
				frappe.msgprint(__("The selected Student Group must match the Assessment Plan's Student Group."));
				return;
			}
			$(this).prop("disabled", true);
			call("generate_native_evaluation", {
				assessment_plan: assessmentPlan,
				mode,
				student: mode === "Individual Student" ? student : null,
			}, response => {
				$(this).prop("disabled", false);
				const queued = response.queued?.length || 0;
				const skipped = response.skipped?.length || 0;
				const reasons = {
					missing_answer_sheet: __("missing answer sheet"),
					already_processing: __("already processing"),
					already_queued: __("already queued"),
					already_evaluated: __("already evaluated"),
				};
				const skippedReasons = Object.entries(
					(response.skipped || []).reduce((counts, row) => {
						counts[row.reason] = (counts[row.reason] || 0) + 1;
						return counts;
					}, {})
				).map(([reason, count]) => `${count} ${reasons[reason] || reason}`).join(", ");
				frappe.msgprint(
					`<p>${__("{0} evaluation(s) queued; {1} skipped.", [queued, skipped])}</p>`
					+ (skippedReasons ? `<p>${escapeHtml(skippedReasons)}</p>` : "")
				);
				loadDashboard();
			}, () => $(this).prop("disabled", false));
		});
		root.find(".qai-context-plan").off("change").on("change", function () {
			const plan = (state.options.assessment_plans || []).find(item => item.name === $(this).val());
			if (plan) {
				state.filters.assessment_plan = plan.name;
				if (plan.academic_year) state.filters.academic_year = plan.academic_year;
				if (plan.course) state.filters.course = plan.course;
				if (plan.student_group) state.filters.student_group = plan.student_group;
				state.selectedStudents.clear();
				state.resultReview = null;
				state.selectedResult = null;
			} else {
				delete state.filters.assessment_plan;
			}
			loadDashboard();
		});
		root.find(".qai-context-year, .qai-context-group, .qai-context-course").off("change").on("change", function () {
			const filter = $(this).hasClass("qai-context-year")
				? "academic_year"
				: $(this).hasClass("qai-context-group") ? "student_group" : "course";
			const value = $(this).val();
			if (value) state.filters[filter] = value;
			else delete state.filters[filter];
			const matches = (state.options.assessment_plans || []).filter(plan =>
				(!state.filters.academic_year || plan.academic_year === state.filters.academic_year)
				&& (!state.filters.course || plan.course === state.filters.course)
				&& (!state.filters.student_group || plan.student_group === state.filters.student_group)
			);
			if (!matches.some(plan => plan.name === state.filters.assessment_plan)) {
				delete state.filters.assessment_plan;
				state.selectedStudents.clear();
				state.selectedResult = null;
				state.resultReview = null;
			}
			loadDashboard();
		});
		root.find(".qai-upload-files").off("click").on("click", () => openAnswerUploader(false));
		root.find(".qai-upload-zip").off("click").on("click", () => openAnswerUploader(true));
		root.find(".qai-select-all-students").off("change").on("change", function () {
			state.selectedStudents = $(this).is(":checked")
				? new Set(state.resultRoster.map(row => row.student))
				: new Set();
			renderCurrentTab(state.data);
		});
		root.find(".qai-select-student").off("change").on("change", function () {
			const student = $(this).data("student");
			if ($(this).is(":checked")) state.selectedStudents.add(student);
			else state.selectedStudents.delete(student);
			renderCurrentTab(state.data);
		});
		root.find(".qai-student-open").off("click").on("click", function () {
			loadReviewForStudent($(this).data("student"));
		});
		root.find(".qai-run-selected").off("click").on("click", function () {
			const plan = selectedPlan();
			if (!plan) return;
			const selected = state.resultRoster.filter(row =>
				state.selectedStudents.has(row.student) && row.has_answer_sheet
			);
			const allStudentsSelected = state.selectedStudents.size === state.resultRoster.length;
			if (state.selectedStudents.size && !selected.length) {
				frappe.msgprint(__("Select at least one student with an uploaded answer sheet."));
				return;
			}
			$(this).prop("disabled", true);
			if (!selected.length || allStudentsSelected) {
				call("generate_native_evaluation", {
					assessment_plan: plan.name,
					mode: plan.student_group ? "Entire Student Group" : "Assessment Roster",
				}, response => {
					$(this).prop("disabled", false);
					frappe.msgprint(__("{0} evaluation(s) queued; {1} skipped.", [
						response.queued?.length || 0,
						response.skipped?.length || 0,
					]));
					loadDashboard();
				}, () => $(this).prop("disabled", false));
				return;
			}
			Promise.all(selected.map(row => new Promise((resolve, reject) => {
				call("generate_native_evaluation", {
					assessment_plan: plan.name,
					mode: "Individual Student",
					student: row.student,
				}, resolve, reject);
			}))).then(results => {
				$(this).prop("disabled", false);
				const queued = results.reduce((total, result) => total + (result.queued?.length || 0), 0);
				showSuccess(__("{0} student evaluation(s) queued", [queued]));
				loadDashboard();
			}).catch(() => $(this).prop("disabled", false));
		});
		root.find(".qai-question-nav [data-question-index]").off("click").on("click", function () {
			state.activeQuestion = Number($(this).data("question-index"));
			renderCurrentTab(state.data);
		});
		root.find(".qai-prev-question").off("click").on("click", () => {
			state.activeQuestion = Math.max(0, state.activeQuestion - 1);
			renderCurrentTab(state.data);
		});
		root.find(".qai-next-question").off("click").on("click", () => {
			const questions = state.resultReview?.details?.questions || [];
			state.activeQuestion = Math.min(questions.length - 1, state.activeQuestion + 1);
			renderCurrentTab(state.data);
		});
		root.find(".qai-save-question").off("click").on("click", () => saveQuestionReview(false));
		root.find(".qai-approve-evaluation").off("click").on("click", () =>
			frappe.confirm(__("Approve this AI evaluation with the teacher edits shown?"), () => saveQuestionReview(true))
		);
	}

	function showTab(tab) {
		state.tab = tab;
		root.find(".qai-tab").removeClass("active").filter(`[data-tab="${tab}"]`).addClass("active");
		renderCurrentTab(state.data);
		if (tab === "evaluations" && state.filters.assessment_plan) {
			refreshRoster();
		}
	}

	function loadDashboard() {
		root.find(".qai-content").html(`<div class="qai-loading">${__("Loading education data...")}</div>`);
		call("dashboard_data", {filters: state.filters}, data => {
			state.data = data || {};
			if (state.tab === "evaluations" && !state.filters.assessment_plan) {
				state.resultRoster = [];
			}
			renderCurrentTab(state.data);
			if (state.tab === "evaluations" && state.filters.assessment_plan) {
				refreshRoster();
			}
		});
	}

	root.find(".qai-tab").on("click", function () {
		showTab($(this).data("tab"));
	});

	call("get_filter_options", {}, renderFilters);
	frappe.require("/assets/quantumberg_ai/css/quantumberg_ai_education.css", loadDashboard);
	const priorRefresh = $(wrapper).data("qai-refresh-interval");
	if (priorRefresh) clearInterval(priorRefresh);
	$(wrapper).data("qai-refresh-interval", setInterval(() => {
		if (frappe.get_route().includes("quantumberg-ai-education")) loadDashboard();
	}, 12000));
};
