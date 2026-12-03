# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Drea Automation Settings: one page for what Drea HR does by itself each year (owner, 30 Nov 2026).

- Next year's holiday list (hrms.hr.drea_holidays), made on 1 October by default.
- Next year's annual leave quota (hrms.hr.drea_annual_leave), given from 1 October by default, so
  staff can request January and February leave before the year starts.

The jobs read these with get_automation_settings(), which falls back to each field's default, so
they run as the owner decided even on a site where nobody has saved this page yet.
"""

import frappe
from frappe import _
from frappe.model import no_value_fields
from frappe.model.document import Document
from frappe.utils import cint, flt

from hrms.hr.drea_annual_leave import day_in_year

DOCTYPE = "Drea Automation Settings"
# Defaults of Link fields live here, not on the page: a fresh install saves every settings page before
# HRMS makes its "Casual Leave" leave type, and the link check would stop the install (4 Dec 2026).
LINK_DEFAULTS = {"annual_leave_type": "Casual Leave"}
DATES = (
	("holiday_list_day", "holiday_list_month", "Make It On"),
	("next_year_quota_day", "next_year_quota_month", "Give Next Year's Quota On"),
)


class DreaAutomationSettings(Document):
	def onload(self):
		self.fill_defaults()

	def before_validate(self):
		self.fill_defaults()

	def fill_defaults(self):
		"""A value never saved shows and saves as its default, as the jobs read it."""
		for df in self.meta.fields:
			default = default_of(df)
			if df.fieldtype in no_value_fields or default is None:
				continue
			if self.get(df.fieldname) in (None, ""):
				self.set(df.fieldname, default)

	def on_update(self):
		# the switch day set or moved: shifts follow from it (hrms.hr.doctype.work_pattern)
		if self.has_value_changed("shifts_start_on"):
			from hrms.hr.doctype.work_pattern.work_pattern import sync_all

			frappe.enqueue(sync_all, queue="long", enqueue_after_commit=True, now=frappe.flags.in_test)

	def validate(self):
		for day_field, month_field, label in DATES:
			day = cint(self.get(day_field))
			if not 1 <= day <= 31:
				frappe.throw(_("{0}: the day must be between 1 and 31.").format(_(label)))
			try:
				day_in_year(2027, self.get(month_field), day, strict=True)
			except ValueError:
				frappe.throw(_("{0}: {1} has no day {2}.").format(_(label), _(self.get(month_field)), day))
		if flt(self.annual_leave_days) < 0 or cint(self.months_before_leave) < 0:
			frappe.throw(_("Days per year and months of work can't be negative."))


def get_automation_settings() -> frappe._dict:
	"""The saved values, and each field's default for any never saved."""
	saved = frappe.db.get_singles_dict(DOCTYPE)
	values = frappe._dict()
	for df in frappe.get_meta(DOCTYPE).fields:
		if df.fieldtype in no_value_fields:
			continue
		value = saved.get(df.fieldname)
		if value is None or value == "":
			value = default_of(df)
		if df.fieldtype in ("Check", "Int"):
			value = cint(value)
		elif df.fieldtype == "Float":
			value = flt(value)
		values[df.fieldname] = value
	return values


def default_of(df):
	return df.default if df.default is not None else LINK_DEFAULTS.get(df.fieldname)
