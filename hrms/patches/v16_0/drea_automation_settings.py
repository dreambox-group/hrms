import frappe


def execute():
	# save the page's defaults once, so it opens as saved (the jobs read the defaults either way)
	if not frappe.db.get_singles_dict("Drea Automation Settings"):
		frappe.get_single("Drea Automation Settings").save(ignore_permissions=True)
