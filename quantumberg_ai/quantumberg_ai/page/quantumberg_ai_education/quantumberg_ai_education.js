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

	const state = {filters: {}, tab: "overview", data: {}};
	const root = page.main.find(".qai-dashboard");
	const escapeHtml = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
	const formatNumber = (value) => Number(value || 0).toLocaleString();
	const docLink = (doctype, name, label) => name
		? `<a href="/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${escapeHtml(label || name)}</a>`
		: `<span class="qai-muted">—</span>`;
	const fileLink = (url, label) => url
		? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label || __("Open file"))}</a>`
		: `<span class="qai-muted">—</span>`;

	function call(method, args, onSuccess) {
		frappe.call({
			method: `quantumberg_ai.services.ai_education.api.${method}`,
			args,
			callback(response) {
				if (response.message && onSuccess) onSuccess(response.message);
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
					{fieldtype: "Data", fieldname: "title", label: __("Title")},
					{fieldtype: "Link", options: "Academic Year", fieldname: "academic_year", label: __("Academic Year")},
					{fieldtype: "Int", fieldname: "class_level", label: __("Class Level"), default: 1},
					{fieldtype: "Data", fieldname: "chapter", label: __("Chapter"), default: "General"},
				], "upload_syllabus");
			} else if (kind === "paper") {
				createUploadDialog(__("Upload Question Paper"), [
					{fieldtype: "Link", options: "Assessment Plan", fieldname: "assessment_plan", label: __("Assessment Plan"), reqd: 1},
					{fieldtype: "Attach", fieldname: "file_url", label: __("Question Paper File"), reqd: 1},
					{fieldtype: "Data", fieldname: "title", label: __("Title")},
					{fieldtype: "Int", fieldname: "duration_minutes", label: __("Duration (minutes)"), default: 60},
				], "upload_question_paper");
			} else {
				createUploadDialog(__("Upload Student Answer Sheet"), [
					{fieldtype: "Link", options: "Assessment Plan", fieldname: "assessment_plan", label: __("Assessment Plan"), reqd: 1},
					{fieldtype: "Link", options: "AI Education Question Paper", fieldname: "question_paper", label: __("Question Paper"), reqd: 1},
					{fieldtype: "Link", options: "Student", fieldname: "student", label: __("Student"), reqd: 1},
					{fieldtype: "Attach", fieldname: "file_url", label: __("Answer Sheet File"), reqd: 1},
				], "upload_answer_sheet");
			}
		});
	}

	function renderFilters(options) {
		const controls = [
			["academic_year", __("Academic Year"), options.academic_years || []],
			["program", __("Program"), options.programs || []],
			["course", __("Course"), options.courses || []],
			["assessment_plan", __("Assessment Plan"), options.assessment_plans || []],
			["student", __("Student"), options.students || []],
		];
		const statusOptions = ["", "Pending Review", "Under Review", "Approved", "Published"];
		root.find(".qai-filters").html(`
			<div class="qai-filter-label">${__("FILTERS")}</div>
			${controls.map(([field, label, rows]) => `
				<label class="qai-filter">
					<span>${escapeHtml(label)}</span>
					<select data-filter="${field}">
						<option value="">${__("All")}</option>
						${rows.map(row => `<option value="${escapeHtml(row.name)}">${escapeHtml(row[`${field === "assessment_plan" ? "assessment_name" : field === "academic_year" ? "name" : field === "program" ? "program_name" : field === "course" ? "course_name" : "student_name"}`] || row.name)}</option>`).join("")}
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
			{label: __("Results Published"), value: counts.published_evaluations, icon: "▥", note: __("approved and published")},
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
			...(data.syllabuses || []).map(row => ({date: row.creation, icon: "▤", title: __("Syllabus added"), detail: row.title || row.name, link: docLink("AI Education Syllabus", row.name)})),
			...(data.papers || []).map(row => ({date: row.creation, icon: "▧", title: __("Question paper uploaded"), detail: row.title || row.name, link: docLink("AI Education Question Paper", row.name)})),
			...(data.sheets || []).map(row => ({date: row.creation, icon: "▣", title: __("Answer sheet uploaded"), detail: row.student_name || row.student || row.name, link: docLink("AI Education Answer Sheet", row.name)})),
			...(data.evaluations || []).map(row => ({date: row.creation, icon: "✧", title: __("Evaluation"), detail: `${row.evaluation_status} · ${row.obtained_marks || 0}/${row.total_marks || 0}`, link: docLink("AI Education Evaluation", row.name)})),
		].filter(item => item.date).sort((a, b) => new Date(b.date) - new Date(a.date)).slice(0, 5);
		return items.length
			? `<div class="qai-activity">${items.map(item => `<div class="qai-activity-row"><span class="qai-activity-icon">${item.icon}</span><div><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.detail)}</small></div><time>${frappe.datetime.comment_when(item.date)}</time>${item.link}</div>`).join("")}</div>`
			: `<div class="qai-empty">${__("Your recent syllabus, paper, sheet and evaluation activity will appear here.")}</div>`;
	}

	function renderAnalytics(data) {
		const rows = data.analytics?.course_averages || [];
		if (!rows.length) return `<div class="qai-empty">${__("Approved evaluation data will appear here once results are published.")}</div>`;
		const max = Math.max(...rows.map(row => Number(row.average_percentage) || 0), 1);
		return `<div class="qai-bars">${rows.slice(0, 6).map(row => `
			<div class="qai-bar-row"><span>${escapeHtml(row.course || __("Unassigned"))}</span><div class="qai-bar-track"><i style="width:${Math.min(100, (Number(row.average_percentage) / max) * 100)}%"></i></div><strong>${escapeHtml(row.average_percentage)}%</strong></div>
		`).join("")}</div>`;
	}

	function renderOverview(data) {
		const counts = data.counts || {};
		const evaluations = data.evaluations || [];
		const attention = evaluations.reduce((total, row) => total + Number(row.low_confidence_questions || 0), 0);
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
				course: docLink("Course", row.course),
				title: docLink("AI Education Syllabus", row.name, row.title),
				file: fileLink(row.syllabus_file),
				status: `<span class="qai-status">${escapeHtml(row.processing_status)}</span>`,
				chunks: formatNumber(row.total_chunks),
				processed: row.processed_on ? frappe.datetime.str_to_user(row.processed_on) : "—",
				action: `<button class="qai-inline-action" data-action="process-syllabus" data-name="${escapeHtml(row.name)}">${__("Process / Retry")}</button>`,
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
				plan: docLink("Assessment Plan", row.assessment_plan),
				course: docLink("Course", row.course),
				paper: `<div>${docLink("AI Education Question Paper", row.name, row.title)}<small class="qai-cell-sub">${fileLink(row.question_paper_file)}</small></div>`,
				questions: formatNumber(row.number_of_questions),
				marks: formatNumber(row.total_marks),
				status: `<span class="qai-status">${escapeHtml(row.extraction_status || row.status)}</span>`,
				action: row.question_paper_file ? `<button class="qai-inline-action" data-action="extract-paper" data-name="${escapeHtml(row.name)}">${__("Extract / Review")}</button>` : "—",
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
				file: fileLink(row.answer_sheet_file),
				processing: `<span class="qai-status" title="${escapeHtml(row.processing_error || row.processing_job_id || "")}">${escapeHtml(row.processing_status)}</span>`,
				evaluation: row.evaluation ? docLink("AI Education Evaluation", row.evaluation) : "—",
				action: row.processing_status === "Queued"
					? `<button class="qai-inline-action" data-action="retry-evaluation" data-name="${escapeHtml(row.name)}">${__("Retry queued job")}</button>`
					: ["Processing", "Evaluated"].includes(row.processing_status) ? "—" : `<button class="qai-inline-action" data-action="evaluate-sheet" data-name="${escapeHtml(row.name)}">${__("Start evaluation")}</button>`,
			})))}
		</section>`;
	}

	function renderEvaluations(data) {
		return `<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Evaluation Review Queue")}</h2><p>${__("Review AI marks before approving or publishing results.")}</p></div></div>
			${table([
				{label: __("Student"), field: "student"},
				{label: __("Assessment"), field: "assessment"},
				{label: __("AI Marks"), field: "marks"},
				{label: __("Percentage"), field: "percentage"},
				{label: __("Questions to Confirm"), field: "attention"},
				{label: __("Status"), field: "status"},
				{label: __("Review"), field: "review"},
			], (data.evaluations || []).map(row => ({
				student: docLink("Student", row.student, row.student_name),
				assessment: docLink("Assessment Plan", row.assessment_plan),
				marks: `${formatNumber(row.obtained_marks)} / ${formatNumber(row.total_marks)}`,
				percentage: `${escapeHtml(row.percentage)}%`,
				attention: formatNumber(row.low_confidence_questions),
				status: `<span class="qai-status">${escapeHtml(row.evaluation_status)}</span>`,
				review: docLink("AI Education Evaluation", row.name, __("Open review")),
			})))}
		</section>`;
	}

	function renderReports(data) {
		const analytics = data.analytics || {};
		return `<div class="qai-report-grid">
			<section class="qai-panel"><div class="qai-panel-heading"><div><h2>${__("Course Performance")}</h2><p>${__("Average percentage for approved and published evaluations.")}</p></div></div>${renderAnalytics(data)}</section>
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
			if (action === "retry-evaluation") {
				frappe.confirm(
					__("This submission is still queued. Retry it on the active worker queue? A previously stuck job will safely skip if it starts later."),
					() => call("start_answer_evaluation", {answer_sheet: name, retry_queued: 1}, () => {
						showSuccess(__("A fresh evaluation job has been queued"));
						loadDashboard();
					}),
				);
				return;
			}
			const method = {
				"process-syllabus": "enqueue_syllabus_processing",
				"extract-paper": "extract_question_paper",
				"evaluate-sheet": "start_answer_evaluation",
			}[action];
			const argName = action === "process-syllabus" ? "syllabus" : action === "extract-paper" ? "paper" : "answer_sheet";
			if (method) call(method, {[argName]: name}, () => {
				showSuccess(__("The job has been queued"));
				loadDashboard();
			});
		});
	}

	function showTab(tab) {
		state.tab = tab;
		root.find(".qai-tab").removeClass("active").filter(`[data-tab="${tab}"]`).addClass("active");
		renderCurrentTab(state.data);
	}

	function loadDashboard() {
		root.find(".qai-content").html(`<div class="qai-loading">${__("Loading education data...")}</div>`);
		call("dashboard_data", {filters: state.filters}, data => {
			state.data = data || {};
			renderCurrentTab(state.data);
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
