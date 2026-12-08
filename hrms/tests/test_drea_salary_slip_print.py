# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""The Drea Salary Slip print (owner, 3 Dec 2026): what the company pays on top in its own box,
the unpaid days on their own rows, the pay period and pay date, no bank account."""

import os

import frappe
from frappe.tests import IntegrationTestCase

from hrms.payroll.salary_slip_print import get_salary_slip_print_data

TEMPLATE = os.path.join(
	os.path.dirname(frappe.get_module("hrms.payroll").__file__),
	"print_format",
	"drea_salary_slip",
	"drea_salary_slip.html",
)


def row(component, amount, formula="", **kwargs):
	return frappe._dict(salary_component=component, amount=amount, formula=formula, **kwargs)


def full_time_slip(**kwargs):
	"""A full-time slip as Drea's structure makes it (drea_payroll_setup, 27 Nov 2026)."""
	slip = frappe._dict(
		name="Sal Slip/TEST-0001/00001",
		company="_Test Drea Print Co",  # not a real company: the header falls back to the logo
		department=None,
		employee="TEST-0001",
		employee_name="Test Person",
		designation="Tester",
		branch=None,
		bank_name="BCA",
		bank_account_no="9876543210",
		currency="IDR",
		start_date="2026-10-19",
		end_date="2026-11-18",
		posting_date="2026-11-27",
		total_working_days=22,
		payment_days=19,
		absent_days=1,
		leave_without_pay=2,
		late_entry_days=3,
		earnings=[row("Basic", 6_600_000)],
		deductions=[
			row(
				"Unpaid Leave",
				900_000,
				"min(B, base * (leave_without_pay + absent_days) / total_working_days)",
			),
			row("Late Penalty", 15_000, "late_entry_days * 5000"),
		],
		employer_contributions=[
			row("BPJS Kesehatan", 330_000),
			row("BPJS JHT", 376_200),
			row("PPh21", 0),
		],
		net_pay=5_685_000,
		rounded_total=5_685_000,
		total_in_words="IDR Five Million Six Hundred Eighty-Five Thousand only.",
	)
	slip.update(kwargs)
	return slip


def amounts(rows):
	return {r["label"]: r["amount"] for r in rows}


class TestDreaSalarySlipPrint(IntegrationTestCase):
	def test_company_paid_lines_stay_out_of_earnings_and_deductions(self):
		data = get_salary_slip_print_data(full_time_slip())

		self.assertEqual(amounts(data["earnings"]), {"Basic": 6_600_000})
		self.assertEqual(
			amounts(data["company_paid"]), {"BPJS Kesehatan": 330_000, "BPJS JHT": 376_200, "PPh21": 0}
		)
		self.assertEqual(data["total_company_paid"], 706_200)
		self.assertEqual(data["total_earnings"] - data["total_deductions"], data["net_pay"])

	def test_unpaid_leave_component_shows_on_the_day_rows_once(self):
		data = get_salary_slip_print_data(full_time_slip())

		self.assertEqual(
			[(r["label"], r["detail"], r["amount"]) for r in data["deductions"]],
			[
				("Late Days", "3 days", 15_000),
				("Absent Days", "1 day", 300_000),
				("Unpaid Leave", "2 days", 600_000),
			],
		)

	def test_slip_lines_without_their_formula_still_print_once(self):
		# a real slip's lines carry no formula: the components' formulas tell the cuts apart
		for name, abbr, formula in (
			("_Test Drea Print Late", "_TDPL", "late_entry_days * 5000"),
			(
				"_Test Drea Print Unpaid",
				"_TDPU",
				"base * (leave_without_pay + absent_days) / total_working_days",
			),
		):
			if not frappe.db.exists("Salary Component", name):
				frappe.get_doc(
					{
						"doctype": "Salary Component",
						"salary_component": name,
						"salary_component_abbr": abbr,
						"type": "Deduction",
						"formula": formula,
					}
				).insert()
		slip = full_time_slip(
			deductions=[row("_Test Drea Print Unpaid", 900_000), row("_Test Drea Print Late", 15_000)]
		)

		self.assertEqual(
			[(r["label"], r["detail"], r["amount"]) for r in get_salary_slip_print_data(slip)["deductions"]],
			[
				("Late Days", "3 days", 15_000),
				("Absent Days", "1 day", 300_000),
				("Unpaid Leave", "2 days", 600_000),
			],
		)

	def test_unpaid_days_from_prorated_earnings_still_shown(self):
		"""Older structures cut pay through earnings that depend on payment days."""
		slip = full_time_slip(
			earnings=[
				row(
					"Basic",
					5_700_000,
					depends_on_payment_days=1,
					default_amount=6_600_000,
					additional_amount=0,
				)
			],
			deductions=[row("Late Penalty", 15_000, "late_entry_days * 5000")],
			employer_contributions=[],
		)
		data = get_salary_slip_print_data(slip)

		self.assertEqual(amounts(data["earnings"]), {"Basic": 6_600_000})
		self.assertEqual(
			amounts(data["deductions"]),
			{"Late Days": 15_000, "Absent Days": 300_000, "Unpaid Leave": 600_000},
		)
		self.assertEqual(data["company_paid"], [])

	def test_pay_period_and_pay_date(self):
		data = get_salary_slip_print_data(full_time_slip())
		self.assertEqual(data["period"], "November 2026")
		self.assertEqual(data["period_dates"], "19 Oct – 18 Nov 2026")
		self.assertEqual(data["pay_date"], "27 Nov 2026")

		across = get_salary_slip_print_data(
			full_time_slip(start_date="2026-12-19", end_date="2027-01-18", posting_date="2027-01-27")
		)
		self.assertEqual(across["period"], "January 2027")
		self.assertEqual(across["period_dates"], "19 Dec 2026 – 18 Jan 2027")

	def test_printed_slip(self):
		html = frappe.render_template(open(TEMPLATE).read(), {"doc": full_time_slip()})

		self.assertNotIn("9876543210", html)
		self.assertNotIn("Paid To", html)
		self.assertIn("Paid by the company", html)
		self.assertIn("19 Oct – 18 Nov 2026", html)
		self.assertIn("Paid on 27 Nov 2026", html)
		self.assertIn("_Test Drea Print Co", html)  # the employer (CV)

	def test_no_company_paid_box_for_a_drawing(self):
		slip = full_time_slip(
			earnings=[row("Prive", 10_000_000)],
			deductions=[],
			employer_contributions=[],
			absent_days=0,
			leave_without_pay=0,
			late_entry_days=0,
			net_pay=10_000_000,
			rounded_total=10_000_000,
		)
		html = frappe.render_template(open(TEMPLATE).read(), {"doc": slip})
		self.assertNotIn("Paid by the company", html)

	def test_default_print_format(self):
		# owner's UAT, 8 Dec 2026: the printer icon and Drea One's Download open this layout, not Standard
		from hrms.patches.v16_0.drea_salary_slip_default_print import execute

		execute()
		self.assertEqual(frappe.get_meta("Salary Slip").default_print_format, "Drea Salary Slip")
