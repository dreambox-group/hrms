# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Annual leave quota, given by itself each calendar year (owner, 30 Nov 2026).

The old HRIS rule, which the owner confirmed:

- Someone who has worked 12 months by 1 January gets 12 days for that year, 1 Jan - 31 Dec.
- In the year someone reaches 12 months, they get one day for each month from that month to
  December (12-month date in September: 4 days, October: 3, December: 1), from that date.
- Employee types without leave allocation in HR Settings (Intern, Freelance) get none.
- Unused days don't carry over; a leaving date ends the quota there.

Next year's quota is given from 1 October (owner, 30 Nov 2026), because staff request January and
February leave in the last months of the year. The current year is checked on every run too, so
someone reaching 12 months mid-year gets their part on time. A year in which the person already
has an allocation of the leave type (the old HRIS balances for 2026, or one HR made by hand) is
left as it is, so a second run gives nothing. All of it is set on Drea Automation Settings.

This file imports nothing of that page at load time, so it also runs on a site that doesn't have
it yet, with the settings passed in: give_annual_leave(settings={...}).
"""

import calendar
from datetime import date

import frappe
from frappe.utils import add_months, cint, flt, getdate

from hrms.hr.doctype.leave_application.leave_end_date import get_types_without_allocation

# the page's defaults (kept equal to Drea Automation Settings by a test)
DEFAULTS = {
	"give_annual_leave": 1,
	"annual_leave_type": "Casual Leave",
	"annual_leave_days": 12,
	"months_before_leave": 12,
	"next_year_quota_day": 1,
	"next_year_quota_month": "October",
}
# the Select options on the page; not calendar.month_name, which follows the server's locale
MONTHS = (
	"January",
	"February",
	"March",
	"April",
	"May",
	"June",
	"July",
	"August",
	"September",
	"October",
	"November",
	"December",
)


def day_in_year(year: int, month: str, day: int, strict: bool = False) -> date:
	"""The day of a "day and month" setting in a year; past the month's end, its last day."""
	number = MONTHS.index(month) + 1
	last = calendar.monthrange(year, number)[1]
	if strict and cint(day) > last:
		raise ValueError(f"{month} has no day {day}")
	return date(year, number, min(max(cint(day), 1), last))


def give_annual_leave(today=None, settings=None, employees=None) -> list[str]:
	"""Give the quotas due today. Returns the Leave Allocations made."""
	if settings is None:
		from hrms.hr.doctype.drea_automation_settings.drea_automation_settings import (
			get_automation_settings,
		)

		settings = get_automation_settings()
	settings = frappe._dict({**DEFAULTS, **settings})
	if not cint(settings.give_annual_leave):
		return []

	today = getdate(today)
	years = [today.year]
	if today >= day_in_year(today.year, settings.next_year_quota_month, settings.next_year_quota_day):
		years.append(today.year + 1)

	filters = {"status": "Active", "date_of_joining": ["is", "set"]}
	if employees:
		filters["name"] = ["in", employees]
	without_quota = get_types_without_allocation()
	made = []
	for employee in frappe.get_all(
		"Employee",
		filters=filters,
		fields=["name", "employee_name", "employment_type", "date_of_joining", "relieving_date"],
		order_by="name",
	):
		if employee.employment_type in without_quota:
			continue
		for year in years:
			quota = quota_for(employee, year, settings)
			if not quota or has_allocation(employee.name, settings.annual_leave_type, year):
				continue
			frappe.db.savepoint("annual_leave")
			try:
				made.append(allocate(employee, settings.annual_leave_type, *quota))
			except Exception:
				frappe.db.rollback(save_point="annual_leave")
				frappe.log_error(title=f"Annual leave {year} for {employee.name} not given")
	return made


def quota_for(employee, year: int, settings) -> tuple | None:
	"""(from, to, days) of the person's quota in a year, or None."""
	start, end = date(year, 1, 1), date(year, 12, 31)
	reached = getdate(add_months(employee.date_of_joining, cint(settings.months_before_leave)))
	days = flt(settings.annual_leave_days)
	if reached > start:
		if reached.year != year:
			return None
		start, days = reached, flt(days * (13 - reached.month) / 12, 2)
	if employee.relieving_date:
		if getdate(employee.relieving_date) < start:
			return None
		end = min(end, getdate(employee.relieving_date))
	return (start, end, days) if days > 0 else None


def has_allocation(employee: str, leave_type: str, year: int) -> bool:
	return bool(
		frappe.db.exists(
			"Leave Allocation",
			{
				"employee": employee,
				"leave_type": leave_type,
				"docstatus": 1,
				"from_date": ["<=", date(year, 12, 31)],
				"to_date": [">=", date(year, 1, 1)],
			},
		)
	)


def allocate(employee, leave_type: str, start: date, end: date, days: float) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Leave Allocation",
			"employee": employee.name,
			"leave_type": leave_type,
			"from_date": start,
			"to_date": end,
			"new_leaves_allocated": days,
			"carry_forward": 0,
			"description": f"Annual leave {start.year}, given by itself (Drea Automation Settings)",
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc.name
