# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Next year's holiday list: made and assigned on 1 October (Drea Automation Settings), once."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from hrms.hr.drea_holidays import prepare_next_holiday_lists
from hrms.utils.holiday_list import get_assigned_holiday_list

COMPANY = "_Test Company 7"
CURRENT = "_Test Drea Holidays"
NEXT = "_Test Drea Holidays 2027-2028"
HR = "_test_drea_holidays_hr@example.com"
SETTINGS = "Drea Automation Settings"


def holidays_of(name):
	return {
		str(h.holiday_date): h
		for h in frappe.get_all(
			"Holiday", filters={"parent": name}, fields=["holiday_date", "description", "weekly_off"]
		)
	}


class TestDreaHolidays(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", HR):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": HR,
					"first_name": "Holidays HR",
					"send_welcome_email": 0,
					"roles": [{"role": "HR Manager"}],
				}
			).insert(ignore_permissions=True)
		current = frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": CURRENT,
				"from_date": "2026-10-19",
				"to_date": "2027-10-18",
				"country": "ID",
				"holidays": [{"holiday_date": "2026-12-25", "description": "Hari Raya Natal"}],
			}
		)
		for day in ("Saturday", "Sunday"):
			current.weekly_off = day
			current.get_weekly_off_dates()
		current.insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Holiday List Assignment",
				"applicable_for": "Company",
				"assigned_to": COMPANY,
				"holiday_list": CURRENT,
				"from_date": "2026-10-19",
			}
		).insert(ignore_permissions=True).submit()

	def tearDown(self):
		frappe.db.rollback()

	def run_on(self, day):
		return prepare_next_holiday_lists(today=day, companies=[COMPANY])

	def test_nothing_happens_before_1_october(self):
		self.assertEqual(self.run_on("2027-09-30"), [])
		self.assertFalse(frappe.db.exists("Holiday List", NEXT))

	def test_next_years_list_is_made_and_assigned_on_1_october(self):
		self.assertEqual(len(self.run_on("2027-10-01")), 1)

		nxt = frappe.get_doc("Holiday List", NEXT)
		self.assertEqual((str(nxt.from_date), str(nxt.to_date)), ("2027-10-19", "2028-10-18"))
		days = holidays_of(NEXT)
		self.assertIn("Kemerdekaan", days["2028-08-17"].description)  # Indonesia's calendar, in Indonesian
		self.assertFalse(days["2028-08-17"].weekly_off)
		offs = {getdate(d).strftime("%A") for d, h in days.items() if h.weekly_off}
		self.assertEqual(offs, {"Saturday", "Sunday"})
		self.assertNotIn("2027-12-24", days)  # cuti bersama are working days unless the setting is on

		self.assertEqual(get_assigned_holiday_list(COMPANY, as_on="2027-10-18"), CURRENT)
		self.assertEqual(get_assigned_holiday_list(COMPANY, as_on="2027-10-19"), NEXT)
		todo = frappe.get_all(
			"ToDo",
			filters={"reference_type": "Holiday List", "reference_name": NEXT, "allocated_to": HR},
			pluck="description",
		)
		self.assertEqual(len(todo), 1)
		self.assertIn("SKB 3 Menteri", todo[0])

	def test_a_late_run_still_makes_it(self):
		# the scheduler was off on 1 October (a weekend, or the server down): the next run catches up
		self.assertEqual(len(self.run_on("2027-10-25")), 1)
		self.assertEqual(get_assigned_holiday_list(COMPANY, as_on="2027-10-25"), NEXT)

	def test_a_second_run_changes_nothing(self):
		self.run_on("2027-10-01")
		self.assertEqual(self.run_on("2027-10-02"), [])
		assignments = frappe.db.count("Holiday List Assignment", {"assigned_to": COMPANY, "docstatus": 1})
		self.assertEqual(assignments, 2)

	def test_the_day_comes_from_the_settings(self):
		frappe.db.set_single_value(SETTINGS, {"holiday_list_day": 15, "holiday_list_month": "September"})
		self.assertEqual(self.run_on("2027-09-14"), [])
		self.assertEqual(len(self.run_on("2027-09-15")), 1)

	def test_switched_off_does_nothing(self):
		frappe.db.set_single_value(SETTINGS, "make_next_holiday_list", 0)
		self.assertEqual(self.run_on("2027-10-01"), [])
		self.assertFalse(frappe.db.exists("Holiday List", NEXT))

	def test_cuti_bersama_only_when_the_setting_is_on(self):
		frappe.db.set_single_value(SETTINGS, "include_cuti_bersama", 1)
		self.run_on("2027-10-01")
		self.assertIn("Cuti Bersama", holidays_of(NEXT)["2027-12-24"].description)

	def test_a_next_list_hr_made_is_left_alone(self):
		frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": "_Test Drea Holidays by HR",
				"from_date": "2027-10-19",
				"to_date": "2028-10-18",
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Holiday List Assignment",
				"applicable_for": "Company",
				"assigned_to": COMPANY,
				"holiday_list": "_Test Drea Holidays by HR",
				"from_date": "2027-10-19",
			}
		).insert(ignore_permissions=True).submit()

		self.assertEqual(self.run_on("2027-10-01"), [])
		self.assertFalse(frappe.db.exists("Holiday List", NEXT))
