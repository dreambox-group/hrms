import frappe

from hrms.payroll.drea_payroll_setup import LATE_PENALTY_PER_DAY

COMPONENT = "Late Penalty"


def execute():
	"""A late day costs Rp5.000, not Rp50.000 (owner, 1 Dec 2026).

	The component's formula and every salary structure's copy of it (Frappe keeps one per structure, and
	allows it to change on a submitted structure) change together; slips made from now on use it. Slips
	already made keep what they were made with. A structure HR gave another late formula is left alone.
	"""
	if not frappe.db.exists("Salary Component", COMPONENT):
		return
	old = "late_entry_days * 50000"
	new = f"late_entry_days * {LATE_PENALTY_PER_DAY}"

	if (frappe.db.get_value("Salary Component", COMPONENT, "formula") or "").strip() == old:
		frappe.db.set_value("Salary Component", COMPONENT, "formula", new, update_modified=False)

	for row in frappe.get_all(
		"Salary Detail",
		filters={"parenttype": "Salary Structure", "salary_component": COMPONENT},
		fields=["name", "formula"],
	):
		if (row.formula or "").strip() == old:
			frappe.db.set_value("Salary Detail", row.name, "formula", new, update_modified=False)
