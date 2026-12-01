import frappe


def execute():
	"""Employee Leave Balance opens straight away again (Drea, 1 Dec 2026).

	One run took over 15 s on production's database, so Frappe made it a background report ("Generate New
	Report"). The report is fast now (only the pairs with leave records), and Frappe may no longer switch it.
	"""
	if frappe.db.exists("Report", "Employee Leave Balance"):
		frappe.db.set_value(
			"Report",
			"Employee Leave Balance",
			{"prepared_report": 0, "disable_prepared_report_automation": 1},
			update_modified=False,
		)
