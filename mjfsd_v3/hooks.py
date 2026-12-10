from emadi_v3.hooks import doc_events
from . import __version__ as app_version

# Custom HTML Blocks shipped with the app (Sales Order Pipeline) are created / refreshed after every migrate
after_migrate = [
	"mjfsd_v3.loom_production.blocks.install_blocks.sync",
	"mjfsd_v3.loom_production.events.sales_order_ta.seed_defaults",
	"mjfsd_v3.loom_production.install_dashboards.sync",
	"mjfsd_v3.loom_production.install_print_formats.sync",
	"mjfsd_v3.loom_production.install_charge_items.sync",
	"mjfsd_v3.loom_production.events.create_yarn_dyeing_entry.ensure_entry_type",
]

app_name = "mjfsd_v3"
app_title = "MJFSD V3"
app_publisher = "Tech Ventures"
app_description = "This is site for MJFSD"
app_email = "safdar211@gmail.com"
app_license = "MIT"

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "/assets/mjfsd_v3/css/sizing_program.css"
# app_include_js = "/assets/mjfsd_v3/js/mjfsd_v3.js"

# include js, css files in header of web template
# web_include_css = "/assets/mjfsd_v3/css/mjfsd_v3.css"
# web_include_js = "/assets/mjfsd_v3/js/mjfsd_v3.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "mjfsd_v3/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# 'Create Purchase Invoice' on the job-work receipts and 'Get Items from' on Purchase Invoice
doctype_js = {
	"Purchase Invoice": "public/js/purchase_invoice_charges.js",
	"Sizing Receipt": "public/js/receipt_create_pinv.js",
	"Weaving Receipt": "public/js/receipt_create_pinv.js",
	"Dyeing Receipt": "public/js/receipt_create_pinv.js",
	"Long Hemming": "public/js/receipt_create_pinv.js",
	"Stitching and Finishing": "public/js/receipt_create_pinv.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
#	"methods": "mjfsd_v3.utils.jinja_methods",
#	"filters": "mjfsd_v3.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "mjfsd_v3.install.before_install"
# after_install = "mjfsd_v3.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "mjfsd_v3.uninstall.before_uninstall"
# after_uninstall = "mjfsd_v3.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "mjfsd_v3.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
#	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
#	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
#	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
#	"*": {
#		"on_update": "method",
#		"on_cancel": "method",
#		"on_trash": "method"
#	}
# }
doc_events = {
    "Stock Entry": {
        "validate": "mjfsd_v3.loom_production.events.issue_fabric.validate_gate_pass_rows",
        "on_submit": "mjfsd_v3.loom_production.events.stock_entry.custom_on_submit"
    }
}
# Scheduled Tasks
# ---------------

# scheduler_events = {
#	"all": [
#		"mjfsd_v3.tasks.all"
#	],
#	"daily": [
#		"mjfsd_v3.tasks.daily"
#	],
#	"hourly": [
#		"mjfsd_v3.tasks.hourly"
#	],
#	"weekly": [
#		"mjfsd_v3.tasks.weekly"
#	],
#	"monthly": [
#		"mjfsd_v3.tasks.monthly"
#	],
# }

# Testing
# -------

# before_tests = "mjfsd_v3.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
#	"frappe.desk.doctype.event.event.get_events": "mjfsd_v3.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
#	"Task": "mjfsd_v3.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["mjfsd_v3.utils.before_request"]
# after_request = ["mjfsd_v3.utils.after_request"]

# Job Events
# ----------
# before_job = ["mjfsd_v3.utils.before_job"]
# after_job = ["mjfsd_v3.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
#	{
#		"doctype": "{doctype_1}",
#		"filter_by": "{filter_by}",
#		"redact_fields": ["{field_1}", "{field_2}"],
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_2}",
#		"filter_by": "{filter_by}",
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_3}",
#		"strict": False,
#	},
#	{
#		"doctype": "{doctype_4}"
#	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
#	"mjfsd_v3.auth.validate"
# ]
required_apps = ["erpnext"]