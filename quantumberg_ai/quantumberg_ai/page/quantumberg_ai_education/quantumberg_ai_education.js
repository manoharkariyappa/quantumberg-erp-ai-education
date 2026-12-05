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
				<button class="qai-tab active" data-tab="overview"><span>⌂</span>${__("Overview")}</button>
				<button class="qai-tab" data-tab="syllabus"><span>▤</span>${__("Syllabus")}</button>
				<button class="qai-tab" data-tab="papers"><span>▧</span>${__("Question Papers")}</button>
				<button class="qai-tab" data-tab="sheets"><span>▣</span>${__("Answer Sheets")}</button>
				<button class="qai-tab" data-tab="evaluations"><span>✧</span>${__("Evaluations")}</button>
				<button class="qai-tab" data-tab="reports"><span>▥</span>${__("Reports")}</button>
			</nav>

			<div class="qai-filters"></div>
			<div class="qai-actions"></div>
			<main class="qai-content"><div class="qai-loading">${__("Loading education data...")}</div></main>
		</div>
	`);

	const state = {filters: {}, tab: "overview", evaluationMode: "Individual Student", options: {}, resultRoster: [], data: {}};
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
					{fieldtype: "Link", options: "Assessment Result", fieldname: "assessment_result", label: __("Student Assessment Result"), reqd: 1},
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
		const mode = state.evaluationMode;
		const selectedPlan = state.filters.assessment_plan || "";
		const selectedStudent = state.filters.student || "";
		const selectedPlanDoc = (state.options.assessment_plans || []).find(plan => plan.name === selectedPlan);
		const selectedGroup = state.filters.student_group || selectedPlanDoc?.student_group || "";
		const planOptions = (state.options.assessment_plans || []).map(plan =>
			`<option value="${escapeHtml(plan.name)}" ${selectedPlan === plan.name ? "selected" : ""}>${escapeHtml(plan.assessment_name || plan.name)}</option>`
		).join("");
		const studentOptions = state.resultRoster.map(student =>
			`<option value="${escapeHtml(student.student)}" ${selectedStudent === student.student ? "selected" : ""}>${escapeHtml(student.student_name || student.student)} · ${escapeHtml(student.status)}</option>`
		).join("");
		const groupOptions = (state.options.student_groups || []).map(group =>
			`<option value="${escapeHtml(group.name)}" ${selectedGroup === group.name ? "selected" : ""}>${escapeHtml(group.student_group_name || group.name)}</option>`
		).join("");
		return `<section class="qai-panel">
			<div class="qai-panel-heading"><div><h2>${__("Generate AI Evaluation")}</h2><p>${__("Evaluate native Assessment Result records with uploaded answer sheets only.")}</p></div></div>
			<div class="qai-evaluation-controls">
				<label>${__("Assessment Plan")}<select class="qai-eval-plan"><option value="">${__("Select an Assessment Plan")}</option>${planOptions}</select></label>
				<label>${__("Evaluation Mode")}<select class="qai-eval-mode"><option value="Individual Student">${__("Individual Student")}</option><option value="Entire Student Group" ${mode === "Entire Student Group" ? "selected" : ""}>${__("Entire Student Group")}</option></select></label>
				<label class="qai-eval-student" ${mode === "Entire Student Group" ? "hidden" : ""}>${__("Student")}<select class="qai-eval-student-select"><option value="">${__("Select Student")}</option>${studentOptions}</select></label>
				<label class="qai-eval-group" ${mode !== "Entire Student Group" ? "hidden" : ""}>${__("Student Group")}<select class="qai-eval-group-select"><option value="">${__("Select Student Group")}</option>${groupOptions}</select></label>
				<button class="btn btn-primary qai-generate-evaluation">${__("Generate AI Evaluation")}</button>
			</div>
			<div class="qai-evaluation-hint">${__("Syllabus and question paper must be processed first. Students without answer sheets are skipped.")}</div>
		</section>
		<section class="qai-panel qai-evaluation-list"><div class="qai-panel-heading"><div><h2>${__("Student Evaluation Queue")}</h2><p>${__("Review AI marks and question-level evidence before teacher approval.")}</p></div></div>
			${table([
				{label: __("Student"), field: "student"},
				{label: __("Assessment"), field: "assessment"},
				{label: __("AI Marks"), field: "marks"},
				{label: __("Percentage"), field: "percentage"},
				{label: __("Answer Sheet"), field: "answer"},
				{label: __("Status"), field: "status"},
				{label: __("Review"), field: "review"},
			], (data.sheets || []).map(row => ({
				student: docLink("Student", row.student, row.student_name),
				assessment: docLink("Assessment Plan", row.assessment_plan),
				marks: row.custom_ai_marks == null ? "—" : `${formatNumber(row.custom_ai_marks)} / ${formatNumber(row.custom_ai_total_marks)}`,
				percentage: row.custom_ai_percentage == null ? "—" : `${escapeHtml(row.custom_ai_percentage)}%`,
				answer: fileLink(row.custom_answer_sheet),
				status: `<span class="qai-status" title="${escapeHtml(row.custom_ai_error || "")}">${escapeHtml(row.custom_ai_evaluation_status || "Not Started")}</span>`,
				review: row.custom_ai_evaluation_status === "Pending Review"
					? `<button class="qai-inline-action" data-action="open-review" data-name="${escapeHtml(row.name)}">${__("Review answers")}</button>`
					: row.custom_ai_evaluation_status === "Queued"
						? `<button class="qai-inline-action" data-action="retry-queued" data-plan="${escapeHtml(row.assessment_plan)}" data-student="${escapeHtml(row.student)}">${__("Retry queued job")}</button>`
						: ["Not Started", "Failed"].includes(row.custom_ai_evaluation_status) && row.custom_answer_sheet
							? `<button class="qai-inline-action" data-action="evaluate-one" data-name="${escapeHtml(row.name)}" data-plan="${escapeHtml(row.assessment_plan)}" data-student="${escapeHtml(row.student)}">${__("Evaluate")}</button>`
							: row.custom_ai_evaluation_status === "Approved" ? `<span class="qai-muted">${__("Approved")}</span>` : "—",
			})))}
		</section>`;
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
		bindContentActions();
	}

	function showNativeReview(resultName) {
		call("get_native_result_review", {assessment_result: resultName}, result => {
			const questions = result.details?.questions || [];
			const reviewHtml = questions.map(question => `
				<div class="qai-review-question" data-question="${escapeHtml(question.question_number)}">
					<div class="qai-review-question-heading">
						<strong>${__("Question")} ${escapeHtml(question.question_number)} · ${escapeHtml(question.maximum_marks)} ${__("marks")}</strong>
						<span>${escapeHtml(question.evaluation || "")}</span>
					</div>
					<p><strong>${__("Question")}:</strong> ${escapeHtml(question.question_text)}</p>
					<p><strong>${__("Student answer")}:</strong> ${escapeHtml(question.student_answer || __("No answer found"))}</p>
					<p><strong>${__("Syllabus-grounded reference")}:</strong> ${escapeHtml(question.reference_answer || __("No supported reference answer; teacher review required."))}</p>
					<p><strong>${__("AI explanation")}:</strong> ${escapeHtml(question.explanation || "")}</p>
					<div class="qai-review-sources"><strong>${__("Syllabus sources")}:</strong> ${escapeHtml((question.syllabus_sources || []).map(source => [
						source.chapter, source.topic, source.page_number ? `${__("Page")} ${source.page_number}` : ""
					].filter(Boolean).join(" · ")).join("; ") || __("None"))}</div>
					<label>${__("Teacher feedback")}<textarea data-field="feedback" rows="2">${escapeHtml(question.feedback || "")}</textarea></label>
					<label>${__("Awarded marks")}<input data-field="marks" type="number" min="0" max="${escapeHtml(question.maximum_marks)}" step="0.01" value="${escapeHtml(question.awarded_marks)}"></label>
				</div>
			`).join("") || `<div class="qai-empty">${__("No question-level evaluation details are available.")}</div>`;
			const dialog = new frappe.ui.Dialog({
				title: `${__("Review AI Evaluation")} · ${escapeHtml(result.student_name || result.student || result.name)}`,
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
			if (action === "open-review") {
				showNativeReview(name);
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
					student: $(this).data("student"),
				}, () => {
					showSuccess(__("AI evaluation has been queued"));
					loadDashboard();
				});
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
	}

	function showTab(tab) {
		state.tab = tab;
		root.find(".qai-tab").removeClass("active").filter(`[data-tab="${tab}"]`).addClass("active");
		renderCurrentTab(state.data);
		if (tab === "evaluations" && state.filters.assessment_plan) {
			loadResultRoster(state.filters.assessment_plan);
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
				loadResultRoster(state.filters.assessment_plan);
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
