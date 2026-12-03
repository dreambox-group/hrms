# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""HR corrects attendance that was marked wrong (owner's review, 1 Dec 2026).

A marked attendance is final in Frappe: to change it, it is cancelled and a corrected copy ("amended",
HR-ATT-2026-00012-1) takes its place. `correct_attendance` does that for one or many days at once, from the
Attendance list (Actions, Correct Attendance) or a single attendance's Correct button:

- the new status (Present, Work From Home, Half Day or Absent) and whether the day counts as late, which is
  what the pay deductions read (hrms.hr.penalties);
- the reason, kept as a comment on the corrected attendance;
- the day's check-ins stay linked to the corrected attendance.

On Leave days are left alone: they follow the leave application, which is where they are changed.

Wrong check-ins (a check-in at the wrong place, say) are deleted from Employee Checkin; the employee can
then check in again. A check-in that made a request for its supervisors takes the undecided request with
it (`delete_outside_office_request`).
"""

import json

import frappe
from frappe import _
from frappe.utils import bold, cint, format_date

STATUSES = ("Present", "Work From Home", "Half Day", "Absent")


@frappe.whitelist(methods=["POST"])
def correct_attendance(
	attendance: list[str] | str, status: str, late_entry: int = 0, reason: str = ""
) -> dict:
	"""Replace each submitted attendance by a corrected copy. Returns {"corrected": [...], "skipped": [...]}."""
	if isinstance(attendance, str):
		attendance = json.loads(attendance) if attendance.startswith("[") else [attendance]
	if status not in STATUSES:
		frappe.throw(_("Status must be one of: {0}").format(", ".join(_(s) for s in STATUSES)))
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Please give the reason for the correction."))
	late_entry = cint(late_entry) if status != "Absent" else 0

	corrected, skipped = [], []
	for name in dict.fromkeys(attendance):
		doc = frappe.get_doc("Attendance", name)
		doc.check_permission("cancel")
		doc.check_permission("create")

		if why := why_not_corrected(doc, status, late_entry):
			skipped.append({"attendance": name, "employee_name": doc.employee_name, "reason": why})
			continue

		frappe.db.savepoint("correct_attendance")
		try:
			corrected.append(replace(doc, status, late_entry, reason))
		except Exception as e:
			frappe.db.rollback(save_point="correct_attendance")
			skipped.append(
				{
					"attendance": name,
					"employee_name": doc.employee_name,
					"reason": str(e) or e.__class__.__name__,
				}
			)

	# Frappe's own "Unlinked logs" notes from each cancel would only clutter the summary
	frappe.clear_messages()
	return {"corrected": corrected, "skipped": skipped}


def why_not_corrected(doc, status: str, late_entry: int) -> str | None:
	if doc.docstatus != 1:
		return _("Not submitted")
	if doc.status == "On Leave":
		return _("On Leave: change the leave application instead")
	if doc.status == status and cint(doc.late_entry) == late_entry:
		return _("Already {0}").format(_(status) + (" " + _("(late)") if late_entry else ""))
	return None


def replace(doc, status: str, late_entry: int, reason: str) -> str:
	checkins = frappe.get_all("Employee Checkin", filters={"attendance": doc.name}, pluck="name")
	before = describe(doc.status, doc.late_entry)

	doc.cancel()

	new = frappe.copy_doc(doc)
	new.docstatus = 0
	new.amended_from = doc.name
	new.status = status
	new.late_entry = late_entry
	if status != "Half Day":
		new.half_day_status = None
		new.modify_half_day_status = 0
	new.insert()
	new.submit()

	for checkin in checkins:
		frappe.db.set_value("Employee Checkin", checkin, "attendance", new.name, update_modified=False)

	new.add_comment(
		"Comment",
		_("Corrected by HR from {0} to {1}. Reason: {2}").format(
			bold(before), bold(describe(status, late_entry)), frappe.utils.escape_html(reason)
		),
	)
	return new.name


def describe(status: str, late_entry) -> str:
	return _(status) + (" " + _("(late)") if cint(late_entry) else "")


# --- wrong check-ins ---------------------------------------------------------------------------------


def delete_outside_office_request(checkin, method=None) -> None:
	"""Employee Checkin on_trash: an undecided request for the supervisors goes with its check-in.

	A decided one has already marked the day; HR cancels that request first (which cancels what it marked).
	A cancelled one stays, without the link (Frappe refuses to delete a record any other one links to).
	"""
	for request in frappe.get_all(
		"Attendance Request",
		filters={"employee_checkin": checkin.name},
		fields=["name", "docstatus", "from_date"],
	):
		if request.docstatus == 2:
			frappe.db.set_value("Attendance Request", request.name, "employee_checkin", None)
			frappe.get_doc("Attendance Request", request.name).add_comment(
				"Info", _("Its check-in {0} was deleted by HR.").format(checkin.name)
			)
			continue
		if request.docstatus == 1:
			frappe.throw(
				_(
					"The supervisors already decided on this check-in ({0}, {1}). Cancel that Attendance Request first, then delete the check-in."
				).format(
					frappe.utils.get_link_to_form("Attendance Request", request.name),
					format_date(request.from_date),
				),
				title=_("Decided by the supervisors"),
			)
		doc = frappe.get_doc("Attendance Request", request.name)
		# the employee may take back their own undecided request (check_in_again); otherwise HR only
		doc.flags.check_in_again = checkin.flags.check_in_again
		doc.delete(ignore_permissions=True)
		# the supervisors' Drea One notification would open a request that no longer exists
		frappe.db.delete(
			"PWA Notification",
			{"reference_document_type": "Attendance Request", "reference_document_name": request.name},
		)


# --- staff check in again (Drea One) -----------------------------------------------------------------


def get_undoable_checkins(employee: str) -> list[frappe._dict]:
	"""Today's check-ins outside the office the employee may still take back: the supervisors haven't
	decided on the day and the day's attendance isn't marked yet. Empty otherwise."""
	today_start = frappe.utils.get_datetime(frappe.utils.today())
	checkins = frappe.get_all(
		"Employee Checkin",
		filters={"employee": employee, "time": (">=", today_start), "outside_office_range": 1},
		fields=["name", "time", "office_distance", "outside_office_reason", "attendance"],
		order_by="time",
	)
	if not checkins or any(row.attendance for row in checkins):
		return []
	if frappe.db.exists(
		"Attendance",
		{"employee": employee, "attendance_date": frappe.utils.today(), "docstatus": 1},
	):
		return []
	if frappe.db.exists(
		"Attendance Request",
		{"employee_checkin": ("in", [row.name for row in checkins]), "docstatus": 1},
	):
		return []
	return checkins


@frappe.whitelist(methods=["POST"])
def check_in_again() -> int:
	"""Drea One: the employee takes back today's check-in outside the office (a wrong place, a bad GPS
	fix) and checks in again (owner's review, 1 Dec 2026). Only before the supervisors decide and the
	day is marked; the check-in time can only get later. HR finds a note on the employee."""
	from hrms.api import get_current_employee

	employee = get_current_employee()
	if not employee:
		frappe.throw(_("Your login is not linked to an active employee."), frappe.PermissionError)
	# one at a time per employee
	frappe.db.get_value("Employee", employee, "name", for_update=True)

	checkins = get_undoable_checkins(employee)
	if not checkins:
		frappe.throw(
			_(
				"This check-in can't be taken back any more: your supervisor has decided, or the day is marked."
			),
			title=_("Check in again"),
		)

	for row in checkins:
		doc = frappe.get_doc("Employee Checkin", row.name)
		doc.flags.check_in_again = True
		doc.delete(ignore_permissions=True)

	frappe.get_doc("Employee", employee).add_comment(
		"Info",
		_("Took back check-in at {0} outside the office ({1} m, {2}) to check in again.").format(
			", ".join(frappe.utils.format_time(row.time, "HH:mm") for row in checkins),
			", ".join(str(row.office_distance or 0) for row in checkins),
			", ".join(row.outside_office_reason or "-" for row in checkins),
		),
	)
	return len(checkins)
