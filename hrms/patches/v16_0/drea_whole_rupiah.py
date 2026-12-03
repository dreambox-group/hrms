# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Money in whole rupiah (owner, 25 Nov 2026; Drea Design System: "Rp 1.234.567", no decimals).

Frappe has no display-only switch for decimals: the currency precision also decides how money
fields are rounded when saved. So from now on money amounts are kept in whole rupiah, which is
how Indonesian payslips, BPJS and PPh 21 are paid. Amounts saved before stay as they are.

- System Settings: Currency Precision 0 (rounding and printing on the server)
- Currency IDR: number format "#.###", and System Settings uses the currency's format, so the
  desk shows "Rp 1.234.567" while other numbers keep a decimal comma ("11,5")
"""

import frappe


def execute():
	if frappe.db.exists("Currency", "IDR"):
		frappe.db.set_value("Currency", "IDR", "number_format", "#.###")

	# Written field by field, with the defaults the desk reads at login (what saving System Settings
	# does), not by saving the page: that checks every field, and an old site may hold a value v16
	# no longer allows (e.g. a "Weekly" frequency; Patch Test, 4 Dec 2026).
	for field, value in (("currency_precision", "0"), ("use_number_format_from_currency", 1)):
		frappe.db.set_single_value("System Settings", field, value)
		frappe.db.set_default(field, value)
	frappe.clear_cache()
