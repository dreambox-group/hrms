# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Imported attendance looks like Frappe's own (owner's review, 1 Dec 2026).

Frappe's automatic attendance gives each day its shift, the first check-in and last check-out (In Time,
Out Time), the working hours, and on each check-in the shift's times. The Old HRIS import used to fill
only the status and the late mark, so the Shift Attendance report found nothing for the imported days.
Every imported day now gets the WFH shift (the owner's choice: the old HRIS had no shifts) and the rest
from its check-ins.

The status and the late mark stay as the old HRIS judged them: they are what pay was worked out from.
`fill_imported_attendance` does the same for days imported before this (patch
old_hris_attendance_shift_details).
"""

from datetime import datetime, timedelta

import frappe
from frappe.utils import flt, get_datetime, getdate

IMPORT_SHIFT = "WFH"


def import_shift():
	"""The WFH Shift Type, looked up once per request (production's database answers in ~20 ms)."""
	if "drea_import_shift" not in frappe.local.cache:
		frappe.local.cache["drea_import_shift"] = (
			frappe.get_doc("Shift Type", IMPORT_SHIFT)
			if frappe.db.exists("Shift Type", IMPORT_SHIFT)
			else None
		)
	return frappe.local.cache["drea_import_shift"]


def shift_window(day) -> dict | None:
	"""The WFH shift's times on that day, as Frappe sets them on a check-in. None without the shift."""
	shift = import_shift()
	if not shift:
		return None
	midnight = datetime.combine(getdate(day), datetime.min.time())
	start = midnight + shift.start_time
	end = midnight + shift.end_time
	if end <= start:  # a night shift ends the next day
		end += timedelta(days=1)
	return {
		"shift": shift.name,
		"shift_start": start,
		"shift_end": end,
		"shift_actual_start": start - timedelta(minutes=shift.begin_check_in_before_shift_start_time or 0),
		"shift_actual_end": end + timedelta(minutes=shift.allow_check_out_after_shift_end_time or 0),
	}


def attendance_values(window: dict | None, check_in=None, check_out=None) -> dict:
	"""Shift, In Time, Out Time and Working Hours for an imported attendance."""
	values = {}
	if window:
		values["shift"] = window["shift"]
	if check_in:
		values["in_time"] = get_datetime(check_in)
	if check_out:
		values["out_time"] = get_datetime(check_out)
	if check_in and check_out and get_datetime(check_out) > get_datetime(check_in):
		values["working_hours"] = flt(
			(get_datetime(check_out) - get_datetime(check_in)).total_seconds() / 3600, 2
		)
	return values


def checkin_values(window: dict | None) -> dict:
	"""The shift's times on an imported check-in."""
	return {**window, "offshift": 0} if window else {}


def fill_imported_attendance() -> int:
	"""Days imported before the import filled these: give them the same. Status and late mark unchanged.
	Returns how many attendance days were filled. Safe to run again."""
	frappe.local.cache.pop("drea_import_shift", None)
	if not import_shift():
		return 0

	days = frappe.get_all(
		"Attendance",
		filters={"old_hris_id": ("is", "set"), "docstatus": 1, "shift": ("is", "not set")},
		fields=["name", "attendance_date"],
	)
	if not days:
		return 0

	logs = {}
	for log in frappe.get_all(
		"Employee Checkin",
		filters={"attendance": ("in", [day.name for day in days])},
		fields=["name", "attendance", "log_type", "time"],
		order_by="time",
	):
		logs.setdefault(log.attendance, []).append(log)

	attendance_updates, checkin_updates = {}, {}
	for day in days:
		window = shift_window(day.attendance_date)
		day_logs = logs.get(day.name, [])
		ins = [log.time for log in day_logs if log.log_type != "OUT"]
		outs = [log.time for log in day_logs if log.log_type == "OUT"]
		attendance_updates[day.name] = attendance_values(
			window, ins[0] if ins else None, outs[-1] if outs else None
		)
		for log in day_logs:
			checkin_updates[log.name] = checkin_values(window)

	frappe.db.bulk_update("Attendance", attendance_updates, update_modified=False)
	if checkin_updates:
		frappe.db.bulk_update("Employee Checkin", checkin_updates, update_modified=False)
	return len(attendance_updates)
