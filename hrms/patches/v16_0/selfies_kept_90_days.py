import frappe


def execute():
	"""The owner's decision (7 Dec 2026): check-in photos are kept 90 days, then deleted with their links."""
	from hrms.hr.doctype.employee_checkin.employee_checkin import delete_expired_selfies

	if not frappe.db.get_single_value("HR Settings", "selfie_retention_days"):
		frappe.db.set_single_value("HR Settings", "selfie_retention_days", 90)
	delete_expired_selfies()
