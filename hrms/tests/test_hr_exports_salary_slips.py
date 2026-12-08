# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""HR Manager may export Salary Slips (the slip list and the Salary Register): patch
hrms.patches.v16_0.hr_manager_exports_salary_slips (owner, 7 Dec 2026)."""

import frappe
from frappe.permissions import setup_custom_perms
from frappe.tests import IntegrationTestCase

from hrms.patches.v16_0 import hr_manager_exports_salary_slips as patch


def export_right(role):
	return frappe.db.get_value(
		"Custom DocPerm",
		{"parent": "Salary Slip", "role": role, "permlevel": 0, "if_owner": 0},
		"export",
	)


class TestHRManagerExportsSalarySlips(IntegrationTestCase):
	def test_gives_hr_manager_the_export_right_once(self):
		setup_custom_perms("Salary Slip")
		frappe.db.set_value(
			"Custom DocPerm",
			{"parent": "Salary Slip", "role": "HR Manager", "permlevel": 0, "if_owner": 0},
			"export",
			0,
		)
		hr_user_before = export_right("HR User")

		patch.execute()
		self.assertEqual(export_right("HR Manager"), 1)
		self.assertEqual(export_right("HR User"), hr_user_before)  # only HR Manager was asked for

		patch.execute()  # again: nothing changes
		self.assertEqual(export_right("HR Manager"), 1)

	def test_hr_manager_can_export(self):
		patch.execute()
		frappe.clear_cache(doctype="Salary Slip")
		user = "hr-export-test@uat.test"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{"doctype": "User", "email": user, "first_name": "HR Export", "send_welcome_email": 0}
			).insert()
		frappe.get_doc("User", user).add_roles("HR Manager")
		self.assertTrue(frappe.has_permission("Salary Slip", "export", user=user))
