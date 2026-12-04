import frappe
from frappe.core.doctype.custom_docperm.custom_docperm import update_custom_docperm
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
from frappe.permissions import setup_custom_perms

# The HR desk pages (one per tutorial list). On each, an HR role that may make a record may also delete a draft,
# and one that may submit may also cancel and then amend: the same fix as Additional Salary, found on the other
# pages the same day (Drea, 3 Dec 2026). Delete only ever removes drafts and cancelled records; Frappe still
# refuses to cancel a record that something submitted depends on (for example a slip already paid out).
PAGES = (
	# attendance and shifts
	"Employee Checkin",
	"Attendance",
	"Attendance Request",
	"Shift Assignment",
	"Shift Schedule Assignment",
	"Work Pattern",
	"Shift Request",
	"Shift Location",
	"Shift Type",
	"Shift Schedule",
	"Overtime Type",
	"Overtime Slip",
	# people and the company
	"Employee",
	"Branch",
	"Department",
	"Designation",
	"Employee Group",
	"Employee Grade",
	# leave
	"Leave Application",
	"Leave Allocation",
	"Leave Policy Assignment",
	"Holiday List",
	"Holiday List Assignment",
	"Leave Type",
	"Leave Policy",
	"Leave Period",
	"Leave Adjustment",
	"Leave Encashment",
	"Leave Block List",
	"Compensatory Leave Request",
	# payroll
	"Payroll Entry",
	"Salary Structure Assignment",
	"Salary Slip",
	"Additional Salary",
	"Salary Withholding",
	"Salary Component",
	"Salary Structure",
)
ROLES = ("HR User", "HR Manager")


def missing_rights(doctype):
	"""{(role, right), …} that the rule above asks for and the doctype's current rules lack."""
	meta = frappe.get_meta(doctype)
	can_amend = meta.is_submittable and meta.has_field("amended_from")
	table = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	out = set()
	for role in ROLES:
		row = frappe.db.get_value(
			table,
			{"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0},
			["create", "delete", "submit", "cancel", "amend"],
			as_dict=True,
		)
		if not row:
			continue
		if row.create and not row.delete:
			out.add((role, "delete"))
		if meta.is_submittable and row.submit and not row.cancel:
			out.add((role, "cancel"))
		if can_amend and (row.cancel or (role, "cancel") in out) and not row.amend:
			out.add((role, "amend"))
	return out


def execute():
	for doctype in PAGES:
		if not frappe.db.exists("DocType", doctype):
			continue
		missing = missing_rights(doctype)
		if not missing:
			continue
		setup_custom_perms(doctype)
		for role, right in sorted(missing):
			name = frappe.db.get_value(
				"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0}
			)
			if name:
				update_custom_docperm(name, {right: 1})
		validate_permissions_for_doctype(doctype)
