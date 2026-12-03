# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Checking in outside the office.

An office shift's Shift Location has a check-in radius (at most 500 m). Further away the employee can
still check in, but picks a reason first (Meeting di Luar / Tugas di Luar / WFH) and may add a note.
Their supervisors (their leave approvers) then decide on it the same day: see
hrms.hr.doctype.attendance_request.outside_office.
"""

import frappe
from frappe.utils import cint, flt, getdate

# what the employee picks, and how an accepted day counts (Attendance Request reason); owner, 1 Dec 2026
OUTSIDE_OFFICE_REASONS = ("Meeting di Luar", "Tugas di Luar", "WFH")
REQUEST_REASONS = {"Meeting di Luar": "On Duty", "Tugas di Luar": "On Duty", "WFH": "Work From Home"}
NOTE_MAX_LENGTH = 280


def get_checkin_location(employee: str, shift: str | None, time) -> frappe._dict | None:
	"""The Shift Location of the employee's shift at the time, if it has a radius and coordinates."""
	if not shift:
		return None
	locations = frappe.get_all(
		"Shift Assignment",
		filters={
			"employee": employee,
			"shift_type": shift,
			"start_date": ["<=", getdate(time)],
			"shift_location": ["is", "set"],
			"docstatus": 1,
			"status": "Active",
		},
		or_filters=[["end_date", ">=", getdate(time)], ["end_date", "=", None]],
		pluck="shift_location",
		order_by="start_date desc",
		limit=1,
	)
	if not locations:
		return None

	location = frappe.db.get_value(
		"Shift Location", locations[0], ["name", "checkin_radius", "latitude", "longitude"], as_dict=True
	)
	# no radius = no check (working from home); no coordinates = the office isn't set up yet
	if (
		not location
		or cint(location.checkin_radius) <= 0
		or not (flt(location.latitude) or flt(location.longitude))
	):
		return None
	location.radius = cint(location.checkin_radius)
	return location
