app_name = "quantumberg_ai"
app_title = "Quantumberg AI"
app_publisher = "manohar"
app_description = "Central AI Platform for Quantumberg"
app_email = "manohar.kariyappa@gmail.com"
app_license = "mit"

fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			["name", "in", [
				"Course-custom_syllabus_file",
				"Course-custom_syllabus_status",
				"Course-custom_syllabus_chunks",
				"Course-custom_syllabus_last_processed",
				"Course-custom_syllabus_hash",
				"Course-custom_syllabus_embedding_model",
				"Course-custom_syllabus_error",
				"Course-custom_syllabus_job_id",
				"Assessment Plan-custom_question_paper",
				"Assessment Plan-custom_question_paper_status",
				"Assessment Plan-custom_reference_answer_file",
				"Assessment Plan-custom_question_count",
				"Assessment Plan-custom_question_data",
				"Assessment Plan-custom_ai_evaluation_instructions",
				"Assessment Plan-custom_question_paper_hash",
				"Assessment Plan-custom_question_paper_error",
				"Assessment Plan-custom_question_paper_job_id",
				"Assessment Result-custom_answer_sheet",
				"Assessment Result-custom_ai_evaluation_status",
				"Assessment Result-custom_ai_review_question_count",
				"Assessment Result-custom_ai_marks",
				"Assessment Result-custom_ai_total_marks",
				"Assessment Result-custom_ai_percentage",
				"Assessment Result-custom_ai_feedback",
				"Assessment Result-custom_ai_evaluation_details",
				"Assessment Result-custom_ai_evaluated_on",
				"Assessment Result-custom_ai_reviewed_by",
				"Assessment Result-custom_ai_reviewed_on",
				"Assessment Result-custom_ai_error",
				"Assessment Result-custom_ai_job_id",
				"Assessment Result-custom_ai_review_mode",
				"Assessment Result-custom_ai_evaluator",
				"Assessment Result-custom_ai_requires_moderation",
				"Assessment Result-custom_ai_moderated_by",
				"Assessment Result-custom_ai_moderated_on",
				"Assessment Result-custom_ai_preprocessed_pages",
				"Assessment Result-custom_ai_preprocessing_status",
				"Assessment Result-custom_ai_preprocessing_error",
			]],
		],
	},
	{
		"dt": "Role",
		"filters": [
			["name", "in", [
				"AI Education Teacher",
				"AI Education Reviewer",
				"Exam Controller",
				"Head Examiner",
				"Evaluator",
			]],
		],
	},
]

doctype_js = {
	"Course": "public/js/education_form.js",
	"Assessment Plan": "public/js/education_form.js",
	"Assessment Result": "public/js/education_form.js",
}

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "quantumberg_ai",
# 		"logo": "/assets/quantumberg_ai/logo.png",
# 		"title": "Quantumberg AI",
# 		"route": "/quantumberg_ai",
# 		"has_permission": "quantumberg_ai.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `quantumberg_ai/dock/quantumberg_ai/quantumberg_ai.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/quantumberg_ai/css/quantumberg_ai.css"
# app_include_js = "/assets/quantumberg_ai/js/quantumberg_ai.js"

# include js, css files in header of web template
# web_include_css = "/assets/quantumberg_ai/css/quantumberg_ai.css"
# web_include_js = "/assets/quantumberg_ai/js/quantumberg_ai.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "quantumberg_ai/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "quantumberg_ai/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "quantumberg_ai.utils.jinja_methods",
# 	"filters": "quantumberg_ai.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "quantumberg_ai.install.before_install"
# after_install = "quantumberg_ai.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "quantumberg_ai.uninstall.before_uninstall"
# after_uninstall = "quantumberg_ai.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "quantumberg_ai.utils.before_app_install"
# after_app_install = "quantumberg_ai.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "quantumberg_ai.utils.before_app_uninstall"
# after_app_uninstall = "quantumberg_ai.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "quantumberg_ai.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "quantumberg_ai.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "quantumberg_ai.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["quantumberg_ai.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"quantumberg_ai.tasks.all"
# 	],
# 	"daily": [
# 		"quantumberg_ai.tasks.daily"
# 	],
# 	"hourly": [
# 		"quantumberg_ai.tasks.hourly"
# 	],
# 	"weekly": [
# 		"quantumberg_ai.tasks.weekly"
# 	],
# 	"monthly": [
# 		"quantumberg_ai.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "quantumberg_ai.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "quantumberg_ai.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "quantumberg_ai.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "quantumberg_ai.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["quantumberg_ai.utils.before_request"]
# after_request = ["quantumberg_ai.utils.after_request"]

# Job Events
# ----------
# before_job = ["quantumberg_ai.utils.before_job"]
# after_job = ["quantumberg_ai.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"quantumberg_ai.auth.validate"
# ]

# on_social_login = "quantumberg_ai.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

