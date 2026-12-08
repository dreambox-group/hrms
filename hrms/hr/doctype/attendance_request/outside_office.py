# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Check-ins outside the office: the employee's supervisors decide, by the end of the pay period (owner,
1 Dec 2026; until the payroll cut-off instead of the same day since 8 Dec 2026).

On an office (WFO) day, an employee who checks in further from the office than its Shift Location's radius
picks a reason (Meeting di Luar / Tugas di Luar / WFH) and may add a note. Their first such check-in of the
day makes a draft Attendance Request addressed to their supervisors (their leave approvers, by levels, as
for Cuti Pengganti); staff never fill one in themselves. The supervisors get a Drea One notification and
accept or decline it on Drea One's Home until the last day of that pay period (the 18th: HR Settings' Pay
Period Start Day is the 19th), so it is settled before the payroll:

- Accepted: the request is submitted and Frappe marks the day: On Duty (Present) for Meeting di Luar and
  Tugas di Luar, Work From Home for WFH. A check-in after the late mark is still late (kept on 8 Dec 2026;
  the supervisor's card and notification say which case it is).
- Declined: the request is submitted as Rejected and the day counts as late (the same deduction as a late
  check-in), unless the employee is on leave that day. HR sees declined requests on the HR Dashboard.
- Nobody decides by the end of the pay period: the next morning it is accepted, so the day counts as
  present (late only if checked in after the late mark). Until then the automatic attendance run marks the
  day from the check-ins, and a later decision changes it.

Cancelling a decided request in the desk cancels the attendance it marked; the next automatic attendance
run marks the day again from the check-ins. Attendance Requests without a check-in (HR's, for days with no
check-in at all) work as in stock Frappe HR.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import bold, cint, escape_html, format_date, get_datetime, getdate, today

from erpnext.setup.doctype.employee.employee import is_holiday

from hrms.hr.doctype.compensatory_leave_request.cuti_pengganti import is_hr, record_decision, set_approvers
from hrms.hr.penalties import get_pay_period
from hrms.hr.office_range import NOTE_MAX_LENGTH, REQUEST_REASONS, get_checkin_location
from hrms.hr.supervisors import get_waiting_for

DOCTYPE = "Attendance Request"


class OutsideOfficeRequestError(frappe.ValidationError):
	pass


def is_outside_office_request(doc) -> bool:
	return bool(doc.get("employee_checkin"))


def decide_by(date):
	"""The last day the supervisors can decide on a check-in of that date: the end of its pay period."""
	return get_pay_period(date)[1]


def deciding(doc) -> bool:
	"""Saved by the supervisors' decision, or by the daily job for a day nobody decided on."""
	return bool(doc.flags.supervisor_decision or doc.flags.outside_office_closing)


# --- making the request ----------------------------------------------------------------------------


def create_for_checkin(checkin) -> str | None:
	"""Employee Checkin after_insert: the day's first check-in away from the office makes the request.
	It never stops the check-in itself; a request that can't be made goes to the Error Log."""
	if not checkin.outside_office_range or checkin.log_type == "OUT":
		return None
	try:
		frappe.db.savepoint("outside_office_request")
		return make_request(checkin)
	except Exception:
		frappe.db.rollback(save_point="outside_office_request")
		frappe.log_error(
			title=_("Outside-office request not made"),
			reference_doctype="Employee Checkin",
			reference_name=checkin.name,
		)
		return None


def make_request(checkin) -> str | None:
	date = getdate(checkin.time)
	reason = REQUEST_REASONS.get(checkin.outside_office_reason)
	if not reason:
		return None
	# one request a day: lock the employee so two check-ins at the same moment can't both make one
	frappe.db.get_value("Employee", checkin.employee, "name", for_update=True)
	if frappe.db.exists(
		DOCTYPE,
		{
			"employee": checkin.employee,
			"docstatus": ("<", 2),
			"from_date": ("<=", date),
			"to_date": (">=", date),
		},
	):
		return None
	# no attendance is due on a holiday or a day of leave
	if is_holiday(checkin.employee, date, raise_exception=False) or is_on_leave(checkin.employee, date):
		return None

	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"employee": checkin.employee,
			"company": frappe.db.get_value("Employee", checkin.employee, "company"),
			"from_date": date,
			"to_date": date,
			"shift": checkin.shift,
			"reason": reason,
			"explanation": describe(checkin),
			"employee_checkin": checkin.name,
			"status": "Open",
		}
	)
	doc.flags.from_checkin = True
	# the employee's own check-in; the request is theirs but only their supervisors decide on it
	doc.flags.ignore_permissions = True
	doc.insert()
	notify_supervisors(doc, checkin)
	return doc.name


def notify_supervisors(doc, checkin) -> None:
	"""A Drea One notification for each supervisor, as for a leave request: they decide today."""
	employee_user = frappe.db.get_value("Employee", doc.employee, "user_id")
	# accepting doesn't clear a late check-in, so say which case this is (owner, 8 Dec 2026)
	outcome = (
		_("It is after the late mark, so it counts as late whether you accept or decline.")
		if is_late(checkin, first_checkin_time(doc, checkin))
		else _("On time if you accept, late if you decline.")
	)
	for user in {row.approver for row in doc.approvers} - {employee_user}:
		notify(
			user,
			employee_user,
			doc,
			_(
				"{0} checked in outside the office at {1} ({2}). {3} Decide by {4}; if nobody decides, it counts as accepted."
			).format(
				bold(doc.employee_name),
				get_datetime(checkin.time).strftime("%H:%M"),
				checkin.outside_office_reason,
				outcome,
				format_date(decide_by(doc.from_date)),
			),
		)


def notify(to_user: str | None, from_user: str | None, doc, message: str) -> None:
	if not to_user:
		return
	frappe.get_doc(
		{
			"doctype": "PWA Notification",
			"from_user": from_user,
			"to_user": to_user,
			"message": message,
			"reference_document_type": DOCTYPE,
			"reference_document_name": doc.name,
		}
	).insert(ignore_permissions=True)


def is_on_leave(employee: str, date) -> bool:
	"""Approved leave for the whole day."""
	for leave in frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"docstatus": 1,
			"status": "Approved",
			"from_date": ("<=", date),
			"to_date": (">=", date),
		},
		fields=["half_day", "half_day_date"],
	):
		if not (
			cint(leave.half_day) and leave.half_day_date and getdate(leave.half_day_date) == getdate(date)
		):
			return True
	return False


def describe(checkin) -> str:
	"""e.g. "Meeting di Luar: client visit in BSD. Checked in 08:57, 1.2 km from Tangerang." """
	location = get_checkin_location(checkin.employee, checkin.shift, checkin.time)
	text = checkin.outside_office_reason
	if note := clean_note(checkin.get("outside_office_note")):
		text = f"{text}: {note}"
	return _("{0}. Checked in {1}, {2} from {3}.").format(
		text,
		get_datetime(checkin.time).strftime("%H:%M"),
		distance_label(checkin.office_distance),
		location.name if location else _("the office"),
	)


def clean_note(note: str | None) -> str | None:
	note = " ".join((note or "").split())
	return note[:NOTE_MAX_LENGTH] or None


def distance_label(metres) -> str:
	metres = cint(metres)
	return _("{0} km").format(f"{metres / 1000:.1f}") if metres >= 1000 else _("{0} m").format(metres)


# --- Attendance Request controller -----------------------------------------------------------------


def validate_request(doc) -> None:
	"""Attendance Request validate, for outside-office requests (instead of stock's "no attendance to
	create" check: the day may already be marked from the check-in, and the decision still counts)."""
	if doc.docstatus != 0:
		return
	if doc.is_new() and not doc.flags.from_checkin:
		frappe.throw(
			_("Requests for check-ins outside the office are made by Drea HR when the employee checks in."),
			frappe.PermissionError,
		)
	if not doc.is_new() and not deciding(doc) and not is_hr():
		frappe.throw(
			_("Only the employee's supervisors decide on a check-in outside the office."),
			frappe.PermissionError,
		)
	if not deciding(doc):
		doc.status = "Open"
	set_approvers(doc)


def before_submit(doc) -> None:
	if doc.status not in ("Approved", "Rejected"):
		frappe.throw(
			_("The employee's supervisors haven't decided on this check-in yet."),
			exc=OutsideOfficeRequestError,
		)
	if not deciding(doc):
		frappe.throw(
			_("Only the employee's supervisors decide on a check-in outside the office."),
			frappe.PermissionError,
		)


def on_submit(doc) -> None:
	checkin = frappe.db.get_value(
		"Employee Checkin", doc.employee_checkin, ["name", "time", "shift", "shift_start"], as_dict=True
	)
	if doc.status == "Approved":
		accept(doc, checkin)
	else:
		mark_late(doc, checkin)
	# Frappe's own notes ("Attendance Updated", ...) are for HR in the desk, not for the supervisor's tap
	frappe.clear_messages()


def on_trash(doc) -> None:
	# hrms.hr.attendance_correction.check_in_again: the employee takes back their undecided request
	if doc.flags.check_in_again and doc.docstatus == 0:
		return
	if not is_hr():
		frappe.throw(
			_("Only HR can delete a request for a check-in outside the office."), frappe.PermissionError
		)


# --- what the decision does to the day ------------------------------------------------------------


def accept(doc, checkin) -> None:
	"""Frappe marks the day (On Duty: Present, Work From Home); if that's before the automatic attendance
	run, the attendance gets the check-in's time and late mark as that run would give it."""
	marked = get_attendance(doc)
	doc.create_attendance_records()
	attendance = get_attendance(doc)
	if attendance and not marked and checkin:
		in_time = first_checkin_time(doc, checkin)
		frappe.db.set_value(
			"Attendance", attendance, {"in_time": in_time, "late_entry": cint(is_late(checkin, in_time))}
		)
		link_checkins(doc, checkin, attendance)


def mark_late(doc, checkin) -> None:
	"""Declined: the day counts as late, the same deduction as a late check-in. Leave that day wins."""
	if doc.has_leave_record(doc.from_date):
		return
	attendance = get_attendance(doc)
	if attendance:
		if frappe.db.get_value("Attendance", attendance, "status") in ("Absent", "On Leave"):
			return
		frappe.db.set_value("Attendance", attendance, {"late_entry": 1, "attendance_request": doc.name})
	else:
		new = frappe.new_doc("Attendance")
		new.update(
			{
				"employee": doc.employee,
				"attendance_date": doc.from_date,
				"status": "Present",
				"shift": doc.shift,
				"company": doc.company,
				"attendance_request": doc.name,
				"in_time": first_checkin_time(doc, checkin) if checkin else None,
				"late_entry": 1,
			}
		)
		new.flags.ignore_permissions = True
		new.insert()
		new.submit()
		attendance = new.name
		if checkin:
			link_checkins(doc, checkin, attendance)

	declined_by = ", ".join(
		row.approver_name or row.approver for row in doc.approvers if row.decision == "Rejected"
	)
	frappe.get_doc("Attendance", attendance).add_comment(
		"Info",
		_("Counts as late: {0} declined the check-in outside the office ({1}).").format(
			declined_by or _("the supervisor"), doc.name
		),
	)
	notify(
		frappe.db.get_value("Employee", doc.employee, "user_id"),
		frappe.session.user,
		doc,
		_("{0} declined your check-in outside the office on {1}, so that day counts as late.").format(
			bold(declined_by or _("Your supervisor")), format_date(doc.from_date)
		)
		+ (f" {_('Reason')}: {escape_html(doc.rejection_reason)}" if doc.get("rejection_reason") else ""),
	)


def get_attendance(doc) -> str | None:
	return frappe.db.get_value(
		"Attendance", {"employee": doc.employee, "attendance_date": doc.from_date, "docstatus": 1}, "name"
	)


def first_checkin_time(doc, checkin):
	"""The first check-in of that shift, which is what the automatic attendance run takes as in time."""
	if not checkin.shift_start:
		return checkin.time
	times = frappe.get_all(
		"Employee Checkin",
		filters={"employee": doc.employee, "shift_start": checkin.shift_start, "log_type": ("!=", "OUT")},
		pluck="time",
		order_by="time",
		limit=1,
	)
	return times[0] if times else checkin.time


def is_late(checkin, in_time) -> bool:
	"""As the automatic attendance run marks it: in after the shift start plus the grace period."""
	if not checkin.shift or not checkin.shift_start:
		return False
	marking, grace = frappe.get_cached_value(
		"Shift Type", checkin.shift, ["enable_late_entry_marking", "late_entry_grace_period"]
	)
	return bool(cint(marking)) and get_datetime(in_time) > get_datetime(checkin.shift_start) + timedelta(
		minutes=cint(grace)
	)


def link_checkins(doc, checkin, attendance: str) -> None:
	"""So the automatic attendance run doesn't mark the day a second time."""
	if not checkin.shift_start:
		return
	frappe.db.set_value(
		"Employee Checkin",
		{"employee": doc.employee, "shift_start": checkin.shift_start, "attendance": ("is", "not set")},
		"attendance",
		attendance,
		update_modified=False,
	)


# --- deciding --------------------------------------------------------------------------------------


def decide(name: str, decision: str, reason: str | None = None) -> str:
	"""A supervisor accepts (Approved) or declines (Rejected), until the end of the day's pay period."""
	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be Approved or Rejected."))
	# lock the request so two supervisors deciding at the same time both count
	frappe.db.get_value(DOCTYPE, name, "name", for_update=True)
	doc = frappe.get_doc(DOCTYPE, name)
	if not is_outside_office_request(doc):
		frappe.throw(_("This isn't a check-in outside the office."), frappe.PermissionError)
	if doc.docstatus == 0 and decide_by(doc.from_date) < getdate(today()):
		frappe.throw(
			_("Decisions on {0} closed on {1}, the end of its pay period, so it counts as accepted.").format(
				format_date(doc.from_date), format_date(decide_by(doc.from_date))
			),
			exc=OutsideOfficeRequestError,
		)
	return record_decision(doc, decision, reason)


def close_open_requests() -> None:
	"""Daily: a request nobody decided on by the end of its pay period is accepted (present), so the
	payroll that follows has the day settled."""
	now = getdate(today())
	for row in frappe.get_all(
		DOCTYPE,
		filters={
			"employee_checkin": ("is", "set"),
			"docstatus": 0,
			"status": "Open",
			"from_date": ("<", now),
		},
		fields=["name", "from_date"],
		order_by="from_date",
	):
		if decide_by(row.from_date) >= now:
			continue
		name = row.name
		try:
			frappe.db.savepoint("close_outside_office")
			doc = frappe.get_doc(DOCTYPE, name)
			doc.status = "Approved"
			doc.flags.outside_office_closing = True
			doc.flags.ignore_permissions = True
			doc.submit()
			doc.add_comment(
				"Info",
				_("Nobody decided on {0} by {1}, so it counts as accepted.").format(
					format_date(doc.from_date), format_date(decide_by(doc.from_date))
				),
			)
		except Exception:
			frappe.db.rollback(save_point="close_outside_office")
			frappe.log_error(
				title=_("Outside-office request not closed"), reference_doctype=DOCTYPE, reference_name=name
			)


# --- what people see -------------------------------------------------------------------------------


def get_requests_waiting_for(user: str) -> list[dict]:
	"""Check-ins outside the office waiting for the user's decision (Drea One's Home), until the end of
	their pay period, oldest first."""
	waiting = get_waiting_for(user, DOCTYPE)
	if not waiting:
		return []
	rows = frappe.get_all(
		DOCTYPE,
		filters={
			"name": ("in", list(waiting)),
			"docstatus": 0,
			"status": "Open",
			"from_date": ("<=", getdate(today())),
		},
		fields=["name", "employee", "employee_name", "department", "from_date", "employee_checkin"],
		order_by="from_date, creation",
	)
	now = getdate(today())
	rows = [row for row in rows if decide_by(row.from_date) >= now]
	for row in rows:
		row.decide_by = decide_by(row.from_date)
	return add_checkin_details(rows)


def get_declined(since, company: str | None = None) -> list[dict]:
	"""Declined since the date, newest first (the HR Dashboard: HR sees only what supervisors declined)."""
	filters = {
		"employee_checkin": ("is", "set"),
		"docstatus": 1,
		"status": "Rejected",
		"from_date": (">=", getdate(since)),
	}
	if company:
		filters["company"] = company
	rows = frappe.get_all(
		DOCTYPE,
		filters=filters,
		fields=["name", "employee", "employee_name", "department", "from_date", "employee_checkin"],
		order_by="from_date desc, creation desc",
	)
	declined_by = {}
	for row in frappe.get_all(
		"Leave Application Approver",
		filters={
			"parenttype": DOCTYPE,
			"parent": ("in", [r.name for r in rows] or [""]),
			"decision": "Rejected",
		},
		fields=["parent", "approver", "approver_name"],
		order_by="idx",
	):
		declined_by.setdefault(row.parent, []).append(row.approver_name or row.approver)
	for row in rows:
		row.declined_by = ", ".join(declined_by.get(row.name, []))
	return add_checkin_details(rows)


def get_day_status(employee: str, date) -> str | None:
	"""Open / Approved / Rejected for the employee's check-in outside the office that day."""
	return frappe.db.get_value(
		DOCTYPE,
		{
			"employee": employee,
			"employee_checkin": ("is", "set"),
			"from_date": getdate(date),
			"docstatus": ("<", 2),
		},
		"status",
	)


def add_checkin_details(rows: list[dict]) -> list[dict]:
	checkins = {
		row.name: row
		for row in frappe.get_all(
			"Employee Checkin",
			filters={"name": ("in", [r.employee_checkin for r in rows] or [""])},
			fields=[
				"name",
				"time",
				"shift",
				"shift_start",
				"office_distance",
				"outside_office_reason",
				"outside_office_note",
			],
		)
	}
	for row in rows:
		checkin = checkins.get(row.employee_checkin) or frappe._dict()
		row.time = checkin.time
		row.office_distance = checkin.office_distance
		row.outside_office_reason = checkin.outside_office_reason
		row.note = checkin.outside_office_note
		# late by the clock: accepting doesn't change that, declining makes any check-in late (owner, 8 Dec)
		row.late = bool(checkin) and is_late(checkin, first_checkin_time(row, checkin))
		location = get_checkin_location(row.employee, checkin.shift, checkin.time) if checkin else None
		row.location = location.name if location else None
	return rows
