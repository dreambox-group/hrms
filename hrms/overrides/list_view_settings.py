# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Column widths in a desk list, for people who may not change the list's shared settings.

Frappe 16.50 puts a resize handle (16 px, invisible) on the edge of each column header in a list. Letting
go of it, even after a plain click, saves the column's width into the List View Settings of that doctype,
which everyone shares. Only a System Manager may change those, so HR saw "Not permitted" when clicking a
column header on the Employee list (owner, 30 Nov 2026). For them the new width now stays on the page until
it reloads, and nothing is saved.
"""

from typing import Any

import frappe
from frappe.desk.doctype.list_view_settings import list_view_settings


@frappe.whitelist()
def save_listview_settings(
	doctype: str, listview_settings: str | dict[str, Any], removed_listview_fields: str | list[str]
):
	if may_change_list_settings(doctype):
		return list_view_settings.save_listview_settings(doctype, listview_settings, removed_listview_fields)

	frappe.has_permission(doctype, throw=True)  # reading the list is still needed for its meta
	settings = frappe.parse_json(listview_settings) or {}
	return {"meta": frappe.get_meta(doctype, False), "listview_settings": {**settings, "name": doctype}}


def may_change_list_settings(doctype: str) -> bool:
	if frappe.db.exists("List View Settings", doctype):
		return frappe.has_permission("List View Settings", "write", doc=doctype)
	return frappe.has_permission("List View Settings", "create")
