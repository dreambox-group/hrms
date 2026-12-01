from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hrms.setup import get_work_pattern_fields


def execute():
	# Employee > Attendance & Leaves: their own Work Pattern (hrms.hr.doctype.work_pattern)
	create_custom_fields({"Employee": get_work_pattern_fields()}, ignore_validate=True)
