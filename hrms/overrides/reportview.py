# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Export from a Report Builder view (Menu > Export), which Frappe 16.50 breaks.

The report view sends with_link_titles=1 with every request (report_view.js). Loading the rows takes it out
of the arguments, but export_query passes it on to DatabaseQuery.execute, which refuses it: every export
from a report view (the Employee Information report, the Salary Slip report view, ...) failed with a
server error (UAT R2, 8 Dec 2026). Exports have no link titles to show, so it is dropped here.
"""

import frappe
from frappe.desk import reportview


@frappe.whitelist()
@frappe.read_only()
def export_query():
	frappe.local.form_dict.pop("with_link_titles", None)
	return reportview.export_query()
