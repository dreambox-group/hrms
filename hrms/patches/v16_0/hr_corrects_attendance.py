import frappe
from frappe.permissions import update_permission_property


def execute():
	"""HR may amend a cancelled attendance (Drea, 1 Dec 2026): the corrected copy of a wrongly marked day.

	The sites already keep their own (Custom DocPerm) rules for Attendance, which the doctype's file no
	longer changes, so the right is added there too.
	"""
	for role in ("HR User", "HR Manager"):
		if frappe.db.exists("Role", role):
			update_permission_property("Attendance", role, 0, "amend", 1)
