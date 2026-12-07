# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""A User Permission on Employee opens that one employee, not everyone below them in Reports To
(UAT, 7 Dec 2026): hrms.overrides.user_permission and patch user_permissions_hide_team."""

import frappe
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase

from erpnext.setup.doctype.employee.test_employee import make_employee

from hrms.patches.v16_0 import user_permissions_hide_team as patch

BOSS = "hide-team-boss@example.com"
STAFF = "hide-team-staff@example.com"


class TestUserPermissionsHideTeam(IntegrationTestCase):
	def setUp(self):
		self.boss = frappe.db.get_value("Employee", {"user_id": BOSS}) or make_employee(BOSS, "_Test Company")
		self.staff = frappe.db.get_value("Employee", {"user_id": STAFF}) or make_employee(
			STAFF, "_Test Company", reports_to=self.boss
		)
		frappe.db.delete("User Permission", {"user": BOSS})
		frappe.cache.delete_value("user_permissions")

	def boss_can_read(self, doctype, name):
		frappe.cache.delete_value("user_permissions")
		frappe.set_user(BOSS)
		try:
			return frappe.has_permission(doctype, "read", doc=name)
		finally:
			frappe.set_user("Administrator")

	def test_a_new_permission_opens_the_person_only(self):
		add_user_permission("Employee", self.boss, BOSS)  # what Create User does
		hidden = frappe.db.get_value("User Permission", {"user": BOSS, "allow": "Employee"}, "hide_descendants")
		self.assertEqual(hidden, 1)
		self.assertTrue(self.boss_can_read("Employee", self.boss))
		self.assertFalse(self.boss_can_read("Employee", self.staff))

	def test_patch_closes_the_team_and_shares_their_leave(self):
		add_user_permission("Employee", self.boss, BOSS)
		name = frappe.db.get_value("User Permission", {"user": BOSS, "allow": "Employee"})
		frappe.db.set_value("User Permission", name, "hide_descendants", 0)  # as on production before
		self.assertTrue(self.boss_can_read("Employee", self.staff))

		leave = frappe.get_doc(
			{
				"doctype": "Leave Application",
				"employee": self.staff,
				"leave_type": "_Test Leave Type",
				"from_date": "2026-12-28",
				"to_date": "2026-12-28",
				"company": "_Test Company",
				"posting_date": "2026-12-07",
				"status": "Open",
				"leave_approver": BOSS,
			}
		)
		leave.db_insert()  # made while the boss could read it through the tree, so never shared
		self.assertTrue(self.boss_can_read("Leave Application", leave.name))

		patch.execute()
		self.assertEqual(frappe.db.get_value("User Permission", name, "hide_descendants"), 1)
		self.assertFalse(self.boss_can_read("Employee", self.staff))
		frappe.set_user(BOSS)
		self.assertEqual(frappe.get_list("Employee", pluck="name"), [self.boss])
		frappe.set_user("Administrator")
		# the waiting request stays open to its approver, now through a share
		self.assertTrue(self.boss_can_read("Leave Application", leave.name))
		self.assertEqual(patch.share_leave_with_approvers(), 0)  # a second run shares nothing more
