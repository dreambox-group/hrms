# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Annual leave quota: the old HRIS's 12-month rule, given by itself (owner, 30 Nov 2026)."""

import frappe
from frappe.tests import IntegrationTestCase

from hrms.hr.doctype.drea_automation_settings.drea_automation_settings import (
	default_of,
	get_automation_settings,
)
from hrms.hr.drea_annual_leave import DEFAULTS, give_annual_leave

COMPANY = "_Test Company 7"
LEAVE_TYPE = "_Test Drea Annual Leave"
SETTINGS = "Drea Automation Settings"


class TestDreaAnnualLeave(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Leave Type", LEAVE_TYPE):
			frappe.get_doc({"doctype": "Leave Type", "leave_type_name": LEAVE_TYPE}).insert(
				ignore_permissions=True
			)
		frappe.db.set_single_value(
			SETTINGS,
			{"annual_leave_type": LEAVE_TYPE, "next_year_quota_day": 1, "next_year_quota_month": "October"},
		)
		hr = frappe.get_single("HR Settings")
		if "Intern" not in {r.employment_type for r in hr.employment_types_without_leave_allocation}:
			frappe.get_doc(
				{
					"doctype": "HR Settings Employment Type",
					"parent": "HR Settings",
					"parenttype": "HR Settings",
					"parentfield": "employment_types_without_leave_allocation",
					"employment_type": "Intern",
					"idx": 99,
				}
			).db_insert()
		self.veteran = self.employee("Veteran", "2024-03-10")
		self.september = self.employee("September", "2025-09-11")  # 12 months on 11 Sep 2026
		self.newcomer = self.employee("Newcomer", "2026-06-01")  # 12 months on 1 Jun 2027
		self.intern = self.employee("Intern", "2024-01-01", "Intern")

	def tearDown(self):
		frappe.db.rollback()

	def employee(self, name, joined, employment_type="Full-time", relieving=None):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": f"_Test Annual Leave {name}",
					"company": COMPANY,
					"gender": "Female",
					"date_of_birth": "1990-01-01",
					"date_of_joining": joined,
					"relieving_date": relieving,
					"status": "Active",
					"employment_type": employment_type,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def people(self):
		return [self.veteran, self.september, self.newcomer, self.intern]

	def run_on(self, day, **settings):
		return give_annual_leave(today=day, employees=self.people(), **settings)

	def quotas(self, employee):
		return [
			(str(a.from_date), str(a.to_date), a.new_leaves_allocated)
			for a in frappe.get_all(
				"Leave Allocation",
				filters={"employee": employee, "leave_type": LEAVE_TYPE, "docstatus": 1},
				fields=["from_date", "to_date", "new_leaves_allocated"],
				order_by="from_date",
			)
		]

	def test_the_current_year_by_the_rule(self):
		self.run_on("2026-09-30")
		self.assertEqual(self.quotas(self.veteran), [("2026-01-01", "2026-12-31", 12)])
		# one day a month from the month they reach 12 months: September to December
		self.assertEqual(self.quotas(self.september), [("2026-09-11", "2026-12-31", 4)])
		self.assertEqual(self.quotas(self.newcomer), [])  # hasn't worked 12 months this year
		self.assertEqual(self.quotas(self.intern), [])  # an employee type without leave allocation

	def test_next_year_from_1_october(self):
		self.run_on("2026-09-30")
		self.assertEqual(len(self.quotas(self.veteran)), 1)  # 2027 not yet

		self.run_on("2026-10-01")
		self.assertEqual(self.quotas(self.veteran)[-1], ("2027-01-01", "2027-12-31", 12))
		self.assertEqual(self.quotas(self.september)[-1], ("2027-01-01", "2027-12-31", 12))
		# reaches 12 months on 1 June 2027: June to December, given ahead so leave can be requested
		self.assertEqual(self.quotas(self.newcomer), [("2027-06-01", "2027-12-31", 7)])
		self.assertEqual(self.quotas(self.intern), [])

	def test_a_year_that_already_has_a_quota_is_left_alone(self):
		frappe.get_doc(
			{
				"doctype": "Leave Allocation",
				"employee": self.veteran,
				"leave_type": LEAVE_TYPE,
				"from_date": "2026-01-01",
				"to_date": "2026-12-31",
				"new_leaves_allocated": 6,
			}
		).insert(ignore_permissions=True).submit()

		self.run_on("2026-09-30")
		self.assertEqual(self.quotas(self.veteran), [("2026-01-01", "2026-12-31", 6)])

	def test_a_second_run_gives_nothing(self):
		self.assertTrue(self.run_on("2026-10-01"))
		self.assertEqual(self.run_on("2026-10-02"), [])

	def test_a_leaving_date_ends_the_quota(self):
		leaving = self.employee("Leaving", "2020-01-01", relieving="2027-03-31")
		left = self.employee("Left", "2020-01-01", relieving="2026-09-30")
		give_annual_leave(today="2026-10-01", employees=[leaving, left])
		self.assertEqual(self.quotas(leaving)[-1], ("2027-01-01", "2027-03-31", 12))
		self.assertEqual([q for q in self.quotas(left) if q[0].startswith("2027")], [])

	def test_switched_off_gives_nothing(self):
		frappe.db.set_single_value(SETTINGS, "give_annual_leave", 0)
		self.assertEqual(self.run_on("2026-10-01"), [])

	def test_the_settings_can_be_passed_in(self):
		# how it runs on a site that doesn't have Drea Automation Settings yet
		made = self.run_on(
			"2026-10-01",
			settings={"annual_leave_type": LEAVE_TYPE, "next_year_quota_month": "December"},
		)
		self.assertTrue(made)
		self.assertEqual([q[0][:4] for q in self.quotas(self.veteran)], ["2026"])  # 2027 from December

	def test_the_page_refuses_a_day_its_month_lacks(self):
		settings = frappe.get_single(SETTINGS)
		settings.next_year_quota_day, settings.next_year_quota_month = 31, "November"
		self.assertRaises(frappe.ValidationError, settings.save)
		settings = frappe.get_single(SETTINGS)
		settings.next_year_quota_day, settings.next_year_quota_month = 30, "November"
		settings.save()
		self.assertEqual(get_automation_settings().next_year_quota_day, 30)

	def test_the_defaults_match_the_page(self):
		saved = get_automation_settings()
		for field, value in DEFAULTS.items():
			default = default_of(frappe.get_meta(SETTINGS).get_field(field))
			self.assertEqual(str(value), default, field)
		self.assertEqual(saved.annual_leave_type, LEAVE_TYPE)  # what this test saved
		self.assertEqual(DEFAULTS["next_year_quota_month"], "October")  # owner, 30 Nov 2026

	def test_no_settings_page_defaults_a_link(self):
		"""A fresh install saves every settings page before HRMS makes its records (e.g. Casual Leave),
		so a Link default there stops the install (CI, 4 Dec 2026)."""
		singles = frappe.get_all(
			"DocType", filters={"issingle": 1, "module": ["in", ["HR", "Payroll"]]}, pluck="name"
		)
		for doctype in singles:
			for df in frappe.get_meta(doctype).fields:
				if df.fieldtype == "Link":
					self.assertFalse(df.default, f"{doctype}.{df.fieldname} has a default")
