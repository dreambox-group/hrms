# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Data for the employee home page (/hr): today's notices, approvals waiting and the approver's team."""

from datetime import datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import cint, getdate, strip_html, today

from erpnext.setup.doctype.employee.employee import get_holiday_list_for_employee

from hrms.api import get_current_employee_info
from hrms.api.employee_app import get_upcoming_holidays_for
from hrms.api.hr_dashboard import get_approval_progress
from hrms.hr.doctype.attendance_request import outside_office
from hrms.hr.doctype.compensatory_leave_request.cuti_pengganti import get_requests_waiting_for
from hrms.hr.doctype.leave_application.leave_application import (
	get_leave_applications_waiting_for,
	is_leave_approval_by_levels,
)
from hrms.hr.doctype.leave_application.leave_calendar import set_leave_labels
from hrms.hr.doctype.leave_application.leave_documents import (
	get_leave_attachments,
	get_missing_documents_for,
)
from hrms.hr.doctype.leave_application.leave_end_date import end_date_details, get_types_without_allocation
from hrms.hr.doctype.shift_assignment.shift_assignment import get_employee_shift
from hrms.hr.penalties import get_penalties
from hrms.hr.supervisors import get_supervised_departments, get_team
from hrms.hr.workforce_today import (
	CHECKED_IN,
	HOLIDAY,
	LATE,
	ON_LEAVE,
	get_active_employees,
	get_celebrations,
	get_leave_on,
	get_workforce_today,
)


@frappe.whitelist()
def get_home_data() -> dict:
	user = frappe.session.user
	date = getdate(today())
	employee = get_current_employee_info() or {}
	company_employees = get_active_employees(employee.get("company")) if employee else []
	names = [e.name for e in company_employees]

	approvals = get_leave_approvals(user)
	team = get_team_today(user, date)
	return {
		"date": date,
		"on_leave_today": [
			{"employee_name": row.employee_name, "label": row.label, "to_date": row.to_date}
			for row in get_leave_on(names, date, date)
		],
		"birthdays_today": [
			c.employee_name for c in get_celebrations(company_employees, 1, date) if c.kind == "Birthday"
		],
		"leave_approvals": approvals,
		"other_approvals": get_other_approvals(user),
		"team": team,
		"approval_by_levels": is_leave_approval_by_levels(),
		"missing_documents": get_missing_documents_for(user),
		# check-ins outside the office by the people the user supervises, for their decision until the end of the pay period
		"outside_office_approvals": outside_office.get_requests_waiting_for(user),
		"cuti_pengganti_approvals": get_requests_waiting_for(user),
		"me": get_my_day(employee, date) if employee else None,
		"next_holiday": get_next_holiday(employee.get("name"), date) if employee else None,
		"end_date": end_date_details(employee.get("name")) if employee else None,
		# the user's own late days, unpaid leave and days without check-in this pay period
		"penalties": get_penalties(employee["name"], date) if employee else None,
	}


def get_my_day(employee: dict, date) -> dict:
	"""The user's own status today, with the check-in times of their shift."""
	row = get_workforce_today([frappe._dict(employee)], date)[0]
	shift = get_employee_shift(employee["name"], datetime.combine(date, time(12)), True) or {}
	shift_type = shift.get("shift_type")
	row.opens_at = shift.get("actual_start")
	row.late_after = None
	if shift_type:
		# the shift details carry only some Shift Type fields
		late_marking, grace = frappe.get_cached_value(
			"Shift Type", shift_type.name, ["enable_late_entry_marking", "late_entry_grace_period"]
		)
		if cint(late_marking):
			row.late_after = shift["start_datetime"] + timedelta(minutes=cint(grace))
	row.leave_to_date = None
	if row.status == ON_LEAVE:
		leave = get_leave_on([employee["name"]], date, date)
		row.leave_to_date = leave[0].to_date if leave else None
	row.holiday = None
	if row.status == HOLIDAY:
		row.holiday = get_holiday_description(employee["name"], date)
	row.outside_office = None
	if row.checked_in_at:
		row.outside_office = frappe.db.get_value(
			"Employee Checkin",
			{"employee": employee["name"], "time": row.checked_in_at, "outside_office_range": 1},
			["office_distance", "outside_office_reason"],
			as_dict=True,
		)
		if row.outside_office:
			# Open (the supervisor decides by the end of the pay period), Approved or Rejected (counts as late)
			row.outside_office.status = outside_office.get_day_status(employee["name"], date)
			# a wrong place or a bad GPS fix: the employee may take it back and check in again
			from hrms.hr.attendance_correction import get_undoable_checkins

			row.outside_office.can_check_in_again = bool(get_undoable_checkins(employee["name"]))
	return row


def get_holiday_description(employee: str, date) -> str | None:
	holiday_list = get_holiday_list_for_employee(employee, raise_exception=False)
	if not holiday_list:
		return None
	description = frappe.db.get_value(
		"Holiday", {"parent": holiday_list, "holiday_date": date}, "description"
	)
	return strip_html(description or "").strip() or None


def get_next_holiday(employee: str, date) -> dict | None:
	"""The next public holiday (not a weekly day off) on the employee's holiday list."""
	holidays = get_upcoming_holidays_for(employee, 1)
	return holidays[0] if holidays else None


def get_leave_approvals(user: str) -> list[dict]:
	"""Open leave requests waiting for the user's decision, with where their approval stands."""
	if is_leave_approval_by_levels():
		names = get_leave_applications_waiting_for(user)
		filters = {"name": ("in", names or [""])}
	else:
		filters = {"leave_approver": user, "docstatus": 0, "status": "Open"}

	applications = frappe.get_all(
		"Leave Application",
		filters=filters,
		fields=[
			"name",
			"employee",
			"employee_name",
			"department",
			"leave_type",
			"from_date",
			"to_date",
			"total_leave_days",
			"leave_approver_name",
			"description",
			"document_required",
		],
		order_by="from_date",
	)
	approvers = {}
	if applications:
		for row in frappe.get_all(
			"Leave Application Approver",
			filters={"parenttype": "Leave Application", "parent": ("in", [a.name for a in applications])},
			fields=["parent", "approver", "approver_name", "approval_level", "decision"],
			order_by="idx",
		):
			approvers.setdefault(row.parent, []).append(row)

	attachments = get_leave_attachments([a.name for a in applications])
	set_leave_labels(applications)
	# only Employee Types without Leave Allocation have an end date to show: found for everyone in
	# two queries, so the other requests ask nothing more (3 Dec 2026)
	types_without_allocation = get_types_without_allocation() if applications else set()
	with_end_date = {
		name
		for name, employment_type in (
			frappe.get_all(
				"Employee",
				filters={"name": ("in", list({a.employee for a in applications}))},
				fields=["name", "employment_type"],
				as_list=True,
			)
			if types_without_allocation
			else []
		)
		if employment_type in types_without_allocation
	}
	for application in applications:
		application.approvers = approvers.get(application.name, [])
		application.progress = get_approval_progress(application)
		application.attachments = attachments.get(application.name, [])
		application.document_missing = bool(application.document_required and not application.attachments)
		# Employee Types without Leave Allocation: where approving puts their end date
		end_date = (
			end_date_details(application.employee, application.total_leave_days)
			if application.employee in with_end_date
			else None
		)
		application.end_date_after = end_date.get("end_date_after") if end_date else None
	return applications


def get_other_approvals(user: str) -> list[dict]:
	"""Counts of other requests where the user is the chosen approver."""
	return [
		{
			"doctype": "Expense Claim",
			"label": _("Expense claims"),
			"count": frappe.db.count(
				"Expense Claim", {"expense_approver": user, "docstatus": 0, "approval_status": "Draft"}
			),
		},
	]


def get_team_today(user: str, date) -> dict | None:
	"""For leave approvers: who in their departments has checked in today."""
	departments = get_supervised_departments(user)
	if not departments:
		return None

	employees = get_team(user)
	rows = get_workforce_today(employees, date)
	return {
		"departments": sorted(departments),
		"total": len(rows),
		"checked_in": len([r for r in rows if r.status in (CHECKED_IN, LATE)]),
		"late": len([r for r in rows if r.status == LATE]),
		"rows": rows,
	}
