import frappe

from hrms.payroll.drea_payroll_setup import LATE_PENALTY_FORMULA, UNPAID_LEAVE_FORMULA

# The formulas these replace: the standard ones since 1 Dec 2026 (hrms.patches.v16_0.late_penalty_5000)
# (in the order the structures list them)
OLD = {
	"Unpaid Leave": "min(B, base * (leave_without_pay + absent_days) / total_working_days) if total_working_days else 0",
	"Late Penalty": "late_entry_days * 5000",
}
NEW = {"Unpaid Leave": UNPAID_LEAVE_FORMULA, "Late Penalty": LATE_PENALTY_FORMULA}


def execute():
	"""Absent and late cuts follow the Employee's automatic attend tick, not the structure (owner, 7 Dec 2026).

	A ticked person, leader or not, loses nothing for absent days and pays no late penalty; leave without
	pay they applied for is still cut. Leaders without the tick are cut like staff, from their prive, so
	every structure paying Prive gets the Unpaid Leave and Late Penalty lines.

	Frappe keeps a copy of a component's formula on each structure and allows it to change on a submitted
	one; slips made from now on use it, slips already made keep what they were made with. A formula HR has
	changed is left alone and reported.
	"""
	if not all(frappe.db.exists("Salary Component", component) for component in NEW):
		return
	for component, new in NEW.items():
		if (frappe.db.get_value("Salary Component", component, "formula") or "").strip() == OLD[component]:
			frappe.db.set_value("Salary Component", component, "formula", new, update_modified=False)

		for row in frappe.get_all(
			"Salary Detail",
			filters={"parenttype": "Salary Structure", "salary_component": component},
			fields=["name", "parent", "formula"],
		):
			formula = (row.formula or "").strip()
			if formula == OLD[component]:
				frappe.db.set_value("Salary Detail", row.name, "formula", new, update_modified=False)
			elif formula != new:
				print(f"   {row.parent}: {component} has HR's own formula, left as it is")

	leader_structures = frappe.get_all(
		"Salary Detail",
		filters={"parenttype": "Salary Structure", "parentfield": "earnings", "salary_component": "Prive"},
		pluck="parent",
		distinct=True,
	)
	for name in leader_structures:
		doc = frappe.get_doc("Salary Structure", name)
		if doc.docstatus == 2:
			continue
		for component in NEW:
			if any(row.salary_component == component for row in doc.deductions):
				continue
			master = frappe.get_cached_doc("Salary Component", component)
			row = doc.append(
				"deductions",
				{
					"salary_component": component,
					"abbr": master.salary_component_abbr,
					"amount_based_on_formula": 1,
					"formula": NEW[component],
					"depends_on_payment_days": 0,
					"is_tax_applicable": master.is_tax_applicable,
				},
			)
			row.db_insert()
