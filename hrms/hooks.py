app_name = "hrms"
app_title = "Frappe HR"
app_publisher = "Frappe Technologies Pvt. Ltd."
app_description = "Modern HR and Payroll Software"
app_email = "contact@frappe.io"
app_license = "GNU General Public License (v3)"
required_apps = ["frappe/erpnext"]
source_link = "http://github.com/frappe/hrms"
# Dreambox branding (owner, 11 Nov 2026): the logo on the desk's rail, the apps screen, the
# sign-in page (patch dreambox_branding) and the loading screen, and the favicon
app_logo_url = "/assets/hrms/images/dreambox-logo.png"
# The Frappe HR app's own page is HR Dashboard (owner, 11 Nov 2026: hris.dreambox.id is HR's, and
# HR Dashboard is its home). Drea One stays at /hr, on one.dreambox.id.
app_home = "/desk/hr-dashboard"

add_to_apps_screen = [
	{
		"name": "hrms",
		"logo": "/assets/hrms/images/dreambox-logo.png",
		"title": "Drea HR",
		"route": app_home,
		"setup_wizard_text": "Let's build a workplace your team will love.",
		"has_permission": "hrms.hr.utils.check_app_permission",
		"sequence_id": 2,
	},
]

# Includes in <head>
# ------------------


# include js, css files in header of desk.html
# Files that are not bundled get ?v=<a short fingerprint of the file>: it changes by itself when
# the file changes, so browsers (which keep /assets files 12 hours) fetch the new one.
def _asset(path):
	import hashlib
	import os

	with open(os.path.join(os.path.dirname(__file__), "public", path), "rb") as f:
		return f"/assets/hrms/{path}?v={hashlib.md5(f.read()).hexdigest()[:8]}"


# app_include_css = "/assets/hrms/css/hrms.css"
app_include_js = [
	"hrms.bundle.js",
	# not bundled, so an image can change it without rebuilding the desk assets
	_asset("js/dreambox_brand.js"),
	# calm error message instead of Frappe's "Server Error" with the database error (design system)
	_asset("js/drea_errors.js"),
	# lists: the ID first, and no Actions Drea doesn't use (owner, 1 Dec 2026)
	_asset("js/drea_list.js"),
	# lists go page by page (Previous, page numbers, Next) instead of "Load More" (owner, 3 Dec 2026)
	_asset("js/drea_list_pages.js"),
	# HR corrects wrongly marked attendance: Attendance list Actions, or Correct on one (1 Dec 2026)
	_asset("js/drea_attendance_correction.js"),
	# tutorials (12 Nov 2026): driver.js 1.3.6, MIT, vendored as is, then the tours
	"/assets/hrms/js/vendor/driver.js.iife.js",
	# the HR desk tutorials (hr_tours.js = engine, tours/ = what each page says)
	_asset("js/hr_tours.js"),
	_asset("js/tours/payroll.js"),
	_asset("js/tours/hr_setup.js"),
	_asset("js/tours/leaves.js"),
	_asset("js/tours/attendance.js"),
]
# drea_desk.css: the Drea Design System on the desk (blue actions, Figtree/Poppins, round buttons).
app_include_css = [
	"hrms.bundle.css",
	"/assets/hrms/css/vendor/driver.css",
	_asset("css/drea_desk.css"),
]
code_only_modules = {"HR": ["HR Setup"]}
app_include_icons = ["/assets/hrms/icons/module-icons.svg"]

# website

# Dreambox favicon and loading-screen logo (owner, 11 Nov 2026); the last app's value wins, so
# these replace ERPNext's
website_context = {
	"favicon": "/assets/hrms/images/dreambox-favicon.png",
	"splash_image": "/assets/hrms/images/dreambox-logo.png",
}

# include js, css files in header of web template
# The sign-in page in the Drea look (owner, 1 Dec 2026); both files act on /login only.
web_include_css = [_asset("css/drea_login.css")]
web_include_js = [_asset("js/drea_login.js")]

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "hrms/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Employee": "public/js/erpnext/employee.js",
	"Company": "public/js/erpnext/company.js",
	"Department": "public/js/erpnext/department.js",
	"Timesheet": "public/js/erpnext/timesheet.js",
	"Payment Entry": "public/js/erpnext/payment_entry.js",
	"Journal Entry": "public/js/erpnext/journal_entry.js",
	"Delivery Trip": "public/js/erpnext/delivery_trip.js",
	"Bank Transaction": "public/js/erpnext/bank_transaction.js",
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
# 	"Role": "home_page"
# }

calendars = ["Leave Application"]

# Generators
# ----------

# automatically create page for each record of this doctype
website_generators = ["Job Opening"]

website_route_rules = [
	{"from_route": "/hrms/<path:app_path>", "to_route": "hrms"},
	{"from_route": "/hr/roster", "to_route": "roster"},
	{"from_route": "/hr/roster/<path:app_path>", "to_route": "roster"},
	# the employee app again at /hr (the address employees use day to day), except the roster above
	{"from_route": "/hr", "to_route": "hrms"},
	{"from_route": "/hr/<path:app_path>", "to_route": "hrms"},
]
# Jinja
# ----------

# add methods and filters to jinja environment
jinja = {
	"methods": [
		"hrms.utils.get_country",
		"hrms.payroll.salary_slip_print.get_salary_slip_print_data",
	],
}

# Installation
# ------------

# before_install = "hrms.install.before_install"
after_install = "hrms.install.after_install"
after_migrate = ["hrms.setup.update_select_perm_after_install", "hrms.setup.setup_drea_finance"]

setup_wizard_requires = "assets/hrms/js/setup_wizard.js"
setup_wizard_stages = "hrms.setup_wizard.get_setup_stages"
setup_wizard_complete = [
	"hrms.subscription_utils.update_erpnext_access",
	"hrms.subscription_utils.set_hrms_as_default_app",
]

extend_bootinfo = "hrms.utils.extend_bootinfo"

# Uninstallation
# ------------

before_uninstall = "hrms.uninstall.before_uninstall"
# after_uninstall = "hrms.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "hrms.utils.before_app_install"
after_app_install = "hrms.setup.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

before_app_uninstall = "hrms.setup.before_app_uninstall"
# after_app_uninstall = "hrms.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "hrms.notifications.get_notification_config"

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

has_permission = {
	"Employee Checkin": "hrms.hr.doctype.employee_checkin.employee_checkin.has_permission",
	"Salary Slip": "hrms.payroll.doctype.salary_slip.salary_slip.has_permission",
}

# everyone outside payroll sees only their own salary slips
permission_query_conditions = {
	"Salary Slip": "hrms.payroll.doctype.salary_slip.salary_slip.get_permission_query_conditions",
}

has_upload_permission = {"Employee": "erpnext.setup.doctype.employee.employee.has_upload_permission"}

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Employee": "hrms.overrides.employee_master.EmployeeMaster",
	"Timesheet": "hrms.overrides.employee_timesheet.EmployeeTimesheet",
	"Payment Entry": "hrms.overrides.employee_payment_entry.EmployeePaymentEntry",
	"Project": "hrms.overrides.employee_project.EmployeeProject",
}

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"User Permission": {"validate": "hrms.overrides.user_permission.open_one_employee_only"},
	"User": {
		"validate": [
			"erpnext.setup.doctype.employee.employee.validate_employee_role",
			"hrms.overrides.employee_master.update_approver_user_roles",
		],
	},
	"Company": {
		"validate": [
			"hrms.overrides.company.validate_default_accounts",
		],
		"on_update": [
			"hrms.overrides.company.make_company_fixtures",
			"hrms.overrides.company.set_default_hr_accounts",
			"hrms.overrides.company.set_expense_claim_type_accounts",
		],
		"on_trash": "hrms.overrides.company.handle_linked_docs",
	},
	"Holiday List": {
		"on_update": "hrms.utils.holiday_list.invalidate_cache",
		"on_trash": "hrms.utils.holiday_list.invalidate_cache",
	},
	"Timesheet": {"validate": "hrms.hr.utils.validate_active_employee"},
	"Payment Entry": {
		"on_submit": "hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
		"on_cancel": "hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
		"on_update_after_submit": "hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
	},
	"Unreconcile Payment": {
		"on_submit": "hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
	},
	"Journal Entry": {
		"validate": "hrms.hr.doctype.expense_claim.expense_claim.validate_expense_claim_in_jv",
		"on_submit": [
			"hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
			"hrms.hr.doctype.full_and_final_statement.full_and_final_statement.update_full_and_final_statement_status",
			"hrms.payroll.doctype.salary_withholding.salary_withholding.update_salary_withholding_payment_status",
		],
		"on_update_after_submit": "hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
		"on_cancel": [
			"hrms.hr.doctype.expense_claim.expense_claim.update_payment_for_expense_claim",
			"hrms.payroll.doctype.salary_slip.salary_slip.unlink_ref_doc_from_salary_slip",
			"hrms.hr.doctype.full_and_final_statement.full_and_final_statement.update_full_and_final_statement_status",
			"hrms.payroll.doctype.salary_withholding.salary_withholding.update_salary_withholding_payment_status",
		],
	},
	"Loan": {"validate": "hrms.hr.utils.validate_loan_repay_from_salary"},
	"Department": {
		"on_update": "hrms.hr.doctype.leave_application.leave_application.update_open_leave_approvers",
	},
	"Employee": {
		"validate": [
			"hrms.overrides.employee_master.validate_onboarding_process",
			"hrms.hr.doctype.leave_application.leave_end_date.validate_employee",
			"hrms.hr.auto_checkin.validate_employee",
		],
		"on_update": [
			"hrms.overrides.employee_master.update_approver_role",
			"hrms.overrides.employee_master.publish_update",
			# shifts from the team's Work Pattern
			"hrms.hr.doctype.work_pattern.work_pattern.on_employee_update",
			# open leave requests follow a department move to the new approvers
			"hrms.hr.doctype.leave_application.leave_application.move_open_leave_with_employee",
		],
		"after_insert": [
			"hrms.overrides.employee_master.update_job_applicant_and_offer",
			"hrms.telemetry.on_milestone_insert",
		],
		"on_trash": "hrms.overrides.employee_master.update_employee_transfer",
		"after_delete": "hrms.overrides.employee_master.publish_update",
	},
	"Project": {"validate": "hrms.controllers.employee_boarding_controller.update_employee_boarding_status"},
	"Task": {"on_update": "hrms.controllers.employee_boarding_controller.update_task"},
	# ---- Usage telemetry: recurring feature usage (see hrms/telemetry.py) ----
	"Leave Application": {
		# Cuti Pengganti: leave must fit days that haven't expired by then
		"validate": "hrms.hr.doctype.compensatory_leave_request.cuti_pengganti.validate_leave",
		"on_submit": [
			"hrms.telemetry.on_leave_application_submit",
			# Employee Types without Leave Allocation: leave pushes the Contract End Date
			"hrms.hr.doctype.leave_application.leave_end_date.on_leave_change",
			"hrms.hr.doctype.compensatory_leave_request.cuti_pengganti.on_leave_change",
		],
		"on_cancel": [
			"hrms.hr.doctype.leave_application.leave_end_date.on_leave_change",
			"hrms.hr.doctype.compensatory_leave_request.cuti_pengganti.on_leave_change",
		],
	},
	"Leave Allocation": {"validate": "hrms.hr.doctype.leave_application.leave_end_date.refuse_allocation"},
	"Leave Policy Assignment": {
		"validate": "hrms.hr.doctype.leave_application.leave_end_date.refuse_allocation"
	},
	"Expense Claim": {"on_submit": "hrms.telemetry.on_expense_claim_submit"},
	"Attendance Request": {"on_submit": "hrms.telemetry.on_attendance_request_submit"},
	"Shift Request": {"on_submit": "hrms.telemetry.on_shift_request_submit"},
	"Employee Checkin": {"after_insert": "hrms.telemetry.on_employee_checkin"},
	"Payroll Entry": {"on_submit": "hrms.telemetry.on_payroll_entry_submit"},
	"Job Offer": {"on_submit": "hrms.telemetry.on_job_offer_submit"},
	"Appraisal": {"on_submit": "hrms.telemetry.on_appraisal_submit"},
	"Interview": {"on_submit": "hrms.telemetry.on_interview_submit"},
	# ---- Activation telemetry: post-install setup funnel (first-time milestones) ----
	"Shift Type": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Leave Type": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Salary Structure": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Job Opening": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Appraisal Cycle": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Employee Onboarding": {"after_insert": "hrms.telemetry.on_milestone_insert"},
	"Salary Slip": {"on_submit": "hrms.telemetry.on_milestone_submit"},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"all": [
		"hrms.hr.doctype.interview.interview.send_interview_reminder",
	],
	"cron": {
		# Automatic Check-in: in at shift start, out at shift end (owner, 24 Nov 2026)
		"*/10 * * * *": ["hrms.hr.auto_checkin.run"],
	},
	"hourly": [
		"hrms.hr.doctype.daily_work_summary_group.daily_work_summary_group.trigger_emails",
	],
	"hourly_long": [
		# keep the HR desk quick to open: rebuild expired per-user desk caches (hrms.utils.warm_desk)
		"hrms.utils.warm_desk.warm_cold_hr_desks",
		"hrms.hr.doctype.shift_type.shift_type.update_last_sync_of_checkin",
		"hrms.hr.doctype.shift_type.shift_type.process_auto_attendance_for_all_shifts",
		"hrms.hr.doctype.shift_schedule_assignment.shift_schedule_assignment.process_auto_shift_creation",
	],
	"daily": [
		"hrms.controllers.employee_reminders.send_birthday_reminders",
		"hrms.controllers.employee_reminders.send_work_anniversary_reminders",
		"hrms.hr.doctype.daily_work_summary_group.daily_work_summary_group.send_summary",
		"hrms.hr.doctype.interview.interview.send_daily_feedback_reminder",
		"hrms.hr.doctype.shift_assignment.shift_assignment.mark_expired_shift_assignments_as_inactive",
		"hrms.hr.doctype.job_opening.job_opening.close_expired_job_openings",
		"hrms.telemetry.capture_daily_attendance_pulse",
		"hrms.hr.doctype.leave_application.leave_calendar.push_missing_leave_to_google_calendar",
		"hrms.hr.doctype.compensatory_leave_request.cuti_pengganti.process_expired",
		# a check-in outside the office nobody decided on by the end of its pay period counts as accepted
		"hrms.hr.doctype.attendance_request.outside_office.close_open_requests",
		# both set on Drea Automation Settings: next year's holiday list for every CV (from 1 October)
		# and the annual leave quota (next year's from 1 October)
		"hrms.hr.drea_holidays.prepare_next_holiday_lists",
		"hrms.hr.drea_annual_leave.give_annual_leave",
	],
	"daily_long": [
		"hrms.hr.doctype.leave_ledger_entry.leave_ledger_entry.process_expired_allocation",
		"hrms.hr.utils.generate_leave_encashment",
		"hrms.hr.utils.allocate_earned_leaves",
		"hrms.hr.doctype.employee_checkin.employee_checkin.delete_expired_selfies",
		# everyone's shifts follow their team's Work Pattern (joiners, moves, leavers, the switch day)
		"hrms.hr.doctype.work_pattern.work_pattern.sync_all",
	],
	"weekly": ["hrms.controllers.employee_reminders.send_reminders_in_advance_weekly"],
	"monthly": ["hrms.controllers.employee_reminders.send_reminders_in_advance_monthly"],
}

advance_payment_payable_doctypes = ["Leave Encashment", "Gratuity", "Employee Advance"]

invoice_doctypes = ["Expense Claim"]

period_closing_doctypes = ["Payroll Entry"]

accounting_dimension_doctypes = [
	"Expense Claim",
	"Expense Claim Detail",
	"Expense Taxes and Charges",
	"Payroll Entry",
	"Leave Encashment",
]

bank_reconciliation_doctypes = ["Expense Claim"]

audit_trail_doctypes = ["Expense Claim", "Payroll Entry", "Salary Slip", "Leave Encashment", "Gratuity"]

# Testing
# -------

before_tests = "hrms.tests.test_utils.before_tests"

# Overriding Methods
# -----------------------------

# get matching queries for Bank Reconciliation
get_matching_queries = "hrms.hr.utils.get_matching_queries"

# a column's new width in a desk list is saved only by those who may change the list's shared settings;
# for anyone else it stays on the page, without a "Not permitted" pop-up (hrms.overrides.list_view_settings)
override_whitelisted_methods = {
	"frappe.desk.doctype.list_view_settings.list_view_settings.save_listview_settings": "hrms.overrides.list_view_settings.save_listview_settings",
	"frappe.desk.reportview.export_query": "hrms.overrides.reportview.export_query",
}

regional_overrides = {
	"India": {
		"hrms.hr.utils.calculate_annual_eligible_hra_exemption": "hrms.regional.india.utils.calculate_annual_eligible_hra_exemption",
		"hrms.hr.utils.calculate_hra_exemption_for_period": "hrms.regional.india.utils.calculate_hra_exemption_for_period",
		"hrms.hr.utils.calculate_tax_with_marginal_relief": "hrms.regional.india.utils.calculate_tax_with_marginal_relief",
	},
}

# ERPNext doctypes for Global Search
global_search_doctypes = {
	"Default": [
		{"doctype": "Salary Slip", "index": 19},
		{"doctype": "Leave Application", "index": 20},
		{"doctype": "Expense Claim", "index": 21},
		{"doctype": "Employee Grade", "index": 37},
		{"doctype": "Job Opening", "index": 39},
		{"doctype": "Job Applicant", "index": 40},
		{"doctype": "Job Offer", "index": 41},
		{"doctype": "Salary Structure Assignment", "index": 42},
		{"doctype": "Appraisal", "index": 43},
	],
}

# on the HR address (hris.dreambox.id) only HR signs in, and a non-HR session there ends
# (hrms.utils.drea_doors)
on_login = ["hrms.utils.drea_doors.refuse_non_hr_sign_in"]
before_request = ["hrms.utils.drea_doors.end_non_hr_session"]
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
override_doctype_dashboards = {
	"Employee": "hrms.overrides.dashboard_overrides.get_dashboard_for_employee",
	"Holiday List": "hrms.overrides.dashboard_overrides.get_dashboard_for_holiday_list",
	"Company": "hrms.overrides.dashboard_overrides.get_dashboard_for_company",
	"Task": "hrms.overrides.dashboard_overrides.get_dashboard_for_project",
	"Project": "hrms.overrides.dashboard_overrides.get_dashboard_for_project",
	"Timesheet": "hrms.overrides.dashboard_overrides.get_dashboard_for_timesheet",
	"Bank Account": "hrms.overrides.dashboard_overrides.get_dashboard_for_bank_account",
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

ignore_links_on_delete = ["PWA Notification"]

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
# 	"hrms.auth.validate"
# ]

# Translation
# --------------------------------

# Make link fields search translated document names for these DocTypes
# Recommended only for DocTypes which have limited documents with untranslated names
# For example: Role, Gender, etc.
# translated_search_doctypes = []

company_data_to_be_ignored = [
	"Salary Component Account",
	"Salary Structure",
	"Salary Structure Assignment",
	"Payroll Period",
	"Income Tax Slab",
	"Leave Period",
	"Leave Policy Assignment",
	"Employee Onboarding Template",
	"Employee Separation Template",
]

# List of apps whose translatable strings should be excluded from this app's translations.
ignore_translatable_strings_from = ["frappe", "erpnext"]
employee_holiday_list = ["hrms.utils.holiday_list.get_holiday_list_for_employee"]
export_python_type_annotations = True
require_type_annotated_api_methods = True
repost_allowed_doctypes = ["Expense Claim"]
