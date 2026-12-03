# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""A column's new width in a desk list: saved by a System Manager, kept on the page for HR (no pop-up)."""

import json

import frappe
from frappe.tests import IntegrationTestCase

from hrms.overrides.list_view_settings import save_listview_settings

HR_ONLY = "_test_list_width_hr@example.com"
METHOD = "frappe.desk.doctype.list_view_settings.list_view_settings.save_listview_settings"


def widths(width):
	return {"fields": json.dumps([{"fieldname": "employee_name", "label": "Full Name", "width": width}])}


class TestListViewSettings(IntegrationTestCase):
	def setUp(self):
		if not frappe.db.exists("User", HR_ONLY):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": HR_ONLY,
					"first_name": "List Width",
					"send_welcome_email": 0,
					"roles": [{"role": "HR Manager"}, {"role": "HR User"}],
				}
			).insert(ignore_permissions=True)
		frappe.delete_doc_if_exists("List View Settings", "Employee")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_the_desk_calls_the_override(self):
		self.assertEqual(
			frappe.override_whitelisted_method(METHOD),
			"hrms.overrides.list_view_settings.save_listview_settings",
		)

	def test_hr_keeps_the_width_on_the_page_and_nothing_is_saved(self):
		frappe.set_user(HR_ONLY)
		result = save_listview_settings("Employee", widths(180), [])
		self.assertEqual(json.loads(result["listview_settings"]["fields"])[0]["width"], 180)
		self.assertEqual(result["meta"].name, "Employee")
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("List View Settings", "Employee"))

	def test_hr_changes_nothing_when_settings_exist(self):
		save_listview_settings("Employee", widths(120), [])  # Administrator: saved as before
		frappe.set_user(HR_ONLY)
		save_listview_settings("Employee", widths(300), [])
		frappe.set_user("Administrator")
		saved = json.loads(frappe.db.get_value("List View Settings", "Employee", "fields"))
		self.assertEqual(saved[0]["width"], 120)

	def test_a_system_manager_still_saves_the_shared_settings(self):
		save_listview_settings("Employee", widths(220), [])
		saved = json.loads(frappe.db.get_value("List View Settings", "Employee", "fields"))
		self.assertEqual(saved[0]["width"], 220)

	def test_someone_who_cannot_read_the_list_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			save_listview_settings("Employee", widths(180), [])
