app_name = "bullwheel"


# standard_queries = {}
app_title = "Bullwheel"
app_publisher = "Barrie\'s Ski and Sports"
app_description = "Management Software for Barrie\'s Ski and Sports"
app_email = "bullwheel@barriessports.com"
app_license = "unlicense"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
    {
        "name": "bullwheel",
        "logo": "/assets/bullwheel/images/bullwheel_frappe_icon.svg",
        "title": "Bullwheel",
        "route": "/desk/bullwheel",
        "sequence_id": 50,
    }
]

# Fixtures
# ------------------

fixtures = [
    "Zebra Printer Label",
    "Global Search Settings",
    "Custom HTML Block",
    {
        "doctype": "Workflow",
        "filters": [["name", "=", "Order Receipt Receiving"]]
    },
    "Workflow State",
    {
        "doctype": "Workflow Action Master",
        "filters": [["name", "in", ["Mark Arrived", "Complete Receiving"]]]
    },
    {
        "doctype": "Role",
        "filters": [["name", "in", ["Warehouse Staff", "Warehouse Manager", "Barries Sales"]]]
    },
    "Product Pricing Rule",
    {
        "doctype": "Custom Field",
        "filters": [["name", "in", ["User-ascend_integration_section", "User-ascend_user"]]]
    }
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = ["utilities.bundle.css"]
app_include_js = ["utilities.bundle.js"]

# include js, css files in header of web template
# web_include_css = "/assets/bullwheel/css/bullwheel.css"
# web_include_js = "/assets/bullwheel/js/bullwheel.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "bullwheel/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
doctype_list_js = {
    "Ascend Product" : "ascend/doctype/ascend_product/ascend_product_list.js",
    "New Product" : "ascend/doctype/new_product/new_product_list.js"
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "bullwheel/public/icons.svg"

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
# 	"methods": "bullwheel.utils.jinja_methods",
# 	"filters": "bullwheel.utils.jinja_filters"
# }
# Migration
# ------------

# Validate every virtual DocType's SCHEMA_CONFIG before migrating, so a misconfigured
# controller fails the migration with the exact problem named instead of failing at
# query time with invalid SQL.
before_migrate = [
    "bullwheel.ascend.validate_virtual_doctypes.validate_all_virtual_doctype_schemas",
    "bullwheel.label_printing.validate_label_slots.validate_label_slots",
]

after_migrate = ["bullwheel.role_permissions.warn_about_permission_overrides"]


# Installation
# ------------

# before_install = "bullwheel.install.before_install"
after_install = "bullwheel.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "bullwheel.uninstall.before_uninstall"
# after_uninstall = "bullwheel.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "bullwheel.utils.before_app_install"
# after_app_install = "bullwheel.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "bullwheel.utils.before_app_uninstall"
# after_app_uninstall = "bullwheel.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "bullwheel.build.after_build"

# Boot
# ------------------
# Expose settings the desk client needs before any form loads

extend_bootinfo = "bullwheel.bullwheel_core.ski_category_prefix"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "bullwheel.notifications.get_notification_config"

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

doc_events = {
    "User": {
        "before_insert": "bullwheel.overrides.default_user_timezone.set_default_timezone",
        "on_update": "bullwheel.overrides.default_user_timezone.sync_timezone_default",
    }
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	# Match New Products that staff have imported into Ascend (see ascend/new_product_reconciliation.py).
	"cron": {
		"*/15 * * * *": ["bullwheel.ascend.new_product_reconciliation.scheduled_reconciliation"],
	},
}

# scheduler_events = {
# 	"all": [
# 		"bullwheel.tasks.all"
# 	],
# 	"daily": [
# 		"bullwheel.tasks.daily"
# 	],
# 	"hourly": [
# 		"bullwheel.tasks.hourly"
# 	],
# 	"weekly": [
# 		"bullwheel.tasks.weekly"
# 	],
# 	"monthly": [
# 		"bullwheel.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "bullwheel.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "bullwheel.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# Frappe does not check permissions when these list a virtual DocType (see overrides/list_permissions.py).
override_whitelisted_methods = {
    "frappe.desk.reportview.get": "bullwheel.overrides.list_permissions.get",
    "frappe.desk.reportview.get_list": "bullwheel.overrides.list_permissions.get_list",
    "frappe.desk.reportview.get_count": "bullwheel.overrides.list_permissions.get_count",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "bullwheel.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["bullwheel.utils.before_request"]
# after_request = ["bullwheel.utils.after_request"]

# Job Events
# ----------
# before_job = ["bullwheel.utils.before_job"]
# after_job = ["bullwheel.utils.after_job"]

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
# 	"bullwheel.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

