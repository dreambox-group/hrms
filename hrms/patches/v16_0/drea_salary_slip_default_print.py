import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
	"""The printer icon on a salary slip and Drea One's Download open "Drea Salary Slip", not Frappe's
	plain Standard layout (owner's UAT, 8 Dec 2026). A standard DocType can't name its own default, so it
	is a Property Setter, the same as Customize Form > Default Print Format."""
	if not frappe.db.exists("Print Format", "Drea Salary Slip"):
		return
	make_property_setter(
		"Salary Slip",
		None,
		"default_print_format",
		"Drea Salary Slip",
		"Data",
		for_doctype=True,
		validate_fields_for_doctype=False,
	)
	frappe.clear_cache(doctype="Salary Slip")
