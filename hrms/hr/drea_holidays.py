# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Next year's holiday list, made and assigned by itself (owner, 30 Nov 2026).

Each CV follows one holiday list through a Holiday List Assignment, and a list covers one year
(Indonesian: 19 Oct 2026 – 18 Oct 2027, like the pay months). An assignment stays in force after
its list ends, but the list has no dates then, so weekends would count as working days. On the
day set on Drea Automation Settings (1 October, after the SKB 3 Menteri for the next year is out
in September), this daily job makes the next list and assigns it from the day the current one ends:

- the same weekly days off as the list it follows (Saturday and Sunday);
- Indonesia's public holidays from the built-in calendar (the holidays package, in Indonesian);
- cuti bersama only when "Include Cuti Bersama" is on: they are the company's choice, and
  Dreambox works on them (owner, 30 Nov 2026);
- a to-do for every HR Manager to check the new list against the SKB: the Islamic holidays in the
  package are estimates.

A company that already has an assignment starting later is left alone, so HR can still make or
change the next list by hand. Runs once per company and year; a second run changes nothing.
"""

import re

import frappe
from frappe import _
from frappe.desk.form.assign_to import add as assign
from frappe.utils import add_days, add_years, cint, formatdate, getdate

from hrms.hr.drea_annual_leave import day_in_year
from hrms.utils.holiday_list import get_assigned_holiday_list

LANGUAGE = "id"
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
YEARS_AT_THE_END = re.compile(r"\s*\d{4}(-\d{4})?$")


def prepare_next_holiday_lists(today=None, companies=None, settings=None) -> list[str]:
	"""Make and assign the next list for each company whose list is due for one.
	Returns the assignments made."""
	if settings is None:
		from hrms.hr.doctype.drea_automation_settings.drea_automation_settings import (
			get_automation_settings,
		)

		settings = get_automation_settings()
	settings = frappe._dict(settings)
	if not cint(settings.make_next_holiday_list):
		return []

	today = getdate(today)
	made = []
	for company in companies or frappe.get_all("Company", pluck="name", order_by="name"):
		current = get_assigned_holiday_list(company, as_on=today, as_dict=True)
		if not current:
			continue
		current_list = frappe.get_doc("Holiday List", current.holiday_list)
		if today < make_on(current_list, settings):
			continue
		if frappe.db.exists(
			"Holiday List Assignment", {"assigned_to": company, "docstatus": 1, "from_date": [">", today]}
		):
			continue  # the next one is already there
		next_list = get_or_make_next_list(current_list, cint(settings.include_cuti_bersama))
		assignment = frappe.get_doc(
			{
				"doctype": "Holiday List Assignment",
				"applicable_for": "Company",
				"assigned_to": company,
				"holiday_list": next_list,
				"from_date": add_days(current_list.to_date, 1),
			}
		)
		assignment.insert(ignore_permissions=True)
		assignment.submit()
		made.append(assignment.name)
	return made


def make_on(current_list, settings):
	"""The set day and month before the list ends: in its last year, or the year before."""
	end = getdate(current_list.to_date)
	day = day_in_year(end.year, settings.holiday_list_month, settings.holiday_list_day)
	if day > end:
		day = day_in_year(end.year - 1, settings.holiday_list_month, settings.holiday_list_day)
	return day


def get_or_make_next_list(current, with_cuti_bersama: bool) -> str:
	start = add_days(current.to_date, 1)
	end = add_days(add_years(start, 1), -1)
	name = f"{YEARS_AT_THE_END.sub('', current.holiday_list_name)} {start.year}-{end.year}"
	if frappe.db.exists("Holiday List", name):
		return name

	doc = frappe.new_doc("Holiday List")
	doc.update(
		{
			"holiday_list_name": name,
			"from_date": start,
			"to_date": end,
			"country": current.country or "ID",
			"subdivision": current.subdivision,
		}
	)
	for day, description in local_holidays(doc, with_cuti_bersama):
		doc.append("holidays", {"holiday_date": day, "description": description, "weekly_off": 0})

	# then the weekly days off, on the dates no holiday already has (as Frappe's buttons do)
	weekdays = sorted({getdate(h.holiday_date).weekday() for h in current.holidays if h.weekly_off}) or [5, 6]
	for weekday in weekdays:
		doc.weekly_off = WEEKDAY_NAMES[weekday]
		doc.get_weekly_off_dates()
	doc.insert(ignore_permissions=True)
	tell_hr(doc, with_cuti_bersama)
	return doc.name


def local_holidays(doc, with_cuti_bersama: bool) -> list[tuple]:
	from holidays import country_holidays

	start, end = getdate(doc.from_date), getdate(doc.to_date)
	found = country_holidays(
		doc.country,
		subdiv=doc.subdivision or None,
		years=list(range(start.year, end.year + 1)),
		language=LANGUAGE,
		categories=("public", "government") if with_cuti_bersama else ("public",),
	)
	return sorted((day, name) for day, name in found.items() if start <= day <= end)


def tell_hr(doc, with_cuti_bersama: bool):
	hr_managers = [
		user
		for user in frappe.get_all(
			"Has Role",
			filters={"role": "HR Manager", "parenttype": "User"},
			pluck="parent",
			distinct=True,
			order_by="parent",
		)
		if user not in ("Administrator", "Guest") and frappe.db.get_value("User", user, "enabled")
	]
	if not hr_managers:
		return
	years = f"{getdate(doc.from_date).year} and {getdate(doc.to_date).year}"
	message = _(
		"Next year's holiday list {0} ({1} to {2}) was made from Indonesia's calendar and is assigned to "
		"every CV. Please check it against the SKB 3 Menteri for {3}: the Islamic holidays are estimates. {4}"
	).format(
		doc.name,
		formatdate(doc.from_date),
		formatdate(doc.to_date),
		years,
		_("Cuti bersama are included; add any the calendar lacks.")
		if with_cuti_bersama
		else _("Cuti bersama are left out (working days), as set on Drea Automation Settings."),
	)
	assign({"assign_to": hr_managers, "doctype": "Holiday List", "name": doc.name, "description": message})
