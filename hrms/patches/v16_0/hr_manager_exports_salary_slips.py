import frappe
from frappe.core.doctype.custom_docperm.custom_docperm import update_custom_docperm
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
from frappe.permissions import setup_custom_perms

# HR Manager downloads the pay sheet: the Salary Slip list's Export and the Salary Register report's
# Export both need "Export" on Salary Slip, which HR Manager lacked (UAT P9, 7 Dec 2026: "You are not
# allowed to export Salary Slip doctype"). The owner: open it, for HR Manager (7 Dec 2026).
DOCTYPE = "Salary Slip"
ROLE = "HR Manager"


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	setup_custom_perms(DOCTYPE)
	name = frappe.db.get_value("Custom DocPerm", {"parent": DOCTYPE, "role": ROLE, "permlevel": 0, "if_owner": 0})
	if not name or frappe.db.get_value("Custom DocPerm", name, "export"):
		return
	update_custom_docperm(name, {"export": 1})
	validate_permissions_for_doctype(DOCTYPE)
