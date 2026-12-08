# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""A check-in outside the office makes one Attendance Request a day; the supervisors decide by the end of
its pay period: accepted counts as present, declined counts as late, not decided counts as accepted (owner,
1 Dec 2026; the pay-period deadline since 8 Dec 2026)."""

from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_datetime, get_time, get_year_ending, get_year_start, getdate

from erpnext.setup.doctype.employee.test_employee import make_employee

from hrms.api.hr_dashboard import get_dashboard_data
from hrms.hr.doctype.attendance_request.outside_office import (
	OutsideOfficeRequestError,
	close_open_requests,
	decide,
	get_requests_waiting_for,
)
from hrms.hr.doctype.employee_checkin.test_employee_checkin import make_shift_location
from hrms.hr.doctype.leave_application.test_leave_approval_levels import make_department
from hrms.hr.doctype.shift_type.test_shift_type import make_shift_assignment, setup_shift_type
from hrms.hr.penalties import get_pay_period, get_penalties
from hrms.tests.utils import HRMSTestSuite, make_user

MODULE = "hrms.hr.doctype.attendance_request.outside_office"
COMPANY = "_Test Company"
STAFF = "oo.staff@example.com"
HEAD = "oo.head@example.com"  # Required supervisor
LEAD = "oo.lead@example.com"  # Regular supervisor
OTHER = "oo.other@example.com"
NO_HOLIDAYS = "_Test OO No Holidays"
OUTSIDE = (24.01, 72.01)  # about 1.5 km from the office
INSIDE = (24.0001, 72.0001)


class TestOutsideOfficeRequest(HRMSTestSuite):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("HR Settings", "allow_geolocation_tracking", 1)
		frappe.db.set_single_value("HR Settings", "leave_approval_by_levels", 1)
		self.department = make_department(
			"_Test OO Office", approvers=[(HEAD, "Required"), (LEAD, "Regular")]
		)
		make_user(OTHER, "Employee")
		self.employee = make_employee(STAFF, COMPANY, department=self.department)
		for doctype in ("Attendance Request", "Attendance", "Employee Checkin", "Shift Assignment"):
			frappe.db.delete(doctype, {"employee": self.employee})
		self.give_no_holidays()
		# late after 08:15
		self.shift = setup_shift_type(
			shift_type="_Test OO Office Shift",
			start_time="08:00:00",
			end_time="17:00:00",
			enable_late_entry_marking=1,
			late_entry_grace_period=15,
		)
		self.office = (
			frappe.db.get_value("Shift Location", "_Test OO Office")
			or make_shift_location("_Test OO Office", 24, 72, checkin_radius=200).name
		)
		make_shift_assignment(
			self.shift.name, self.employee, add_days(getdate(), -1), shift_location=self.office
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def give_no_holidays(self):
		"""Today and yesterday are working days whatever day the tests run."""
		yesterday = add_days(getdate(), -1)
		if not frappe.db.exists("Holiday List", NO_HOLIDAYS):
			frappe.get_doc(
				{
					"doctype": "Holiday List",
					"holiday_list_name": NO_HOLIDAYS,
					"from_date": get_year_start(yesterday),
					"to_date": get_year_ending(getdate()),
				}
			).insert()
		frappe.get_doc(
			{
				"doctype": "Holiday List Assignment",
				"applicable_for": "Employee",
				"assigned_to": self.employee,
				"holiday_list": NO_HOLIDAYS,
				"from_date": yesterday,
			}
		).insert().submit()

	def checkin(self, at="08:05:00", where=OUTSIDE, reason="Meeting di Luar", note=None, day=None):
		return frappe.get_doc(
			{
				"doctype": "Employee Checkin",
				"employee": self.employee,
				"time": datetime.combine(getdate(day), get_time(at)),
				"log_type": "IN",
				"latitude": where[0],
				"longitude": where[1],
				"outside_office_reason": reason if where == OUTSIDE else None,
				"outside_office_note": note,
			}
		).insert()

	def request_for(self, day=None) -> str | None:
		return frappe.db.get_value(
			"Attendance Request", {"employee": self.employee, "from_date": getdate(day)}, "name"
		)

	def decide_as(self, user, name, decision):
		frappe.set_user(user)
		try:
			# a decline needs a reason (owner, 7 Dec 2026)
			return decide(name, decision, "Not a client visit" if decision == "Rejected" else None)
		finally:
			frappe.set_user("Administrator")

	def attendance(self, day=None):
		name = frappe.db.get_value(
			"Attendance", {"employee": self.employee, "attendance_date": getdate(day), "docstatus": 1}
		)
		return frappe.get_doc("Attendance", name) if name else None

	def notification(self, name) -> str:
		return frappe.db.get_value(
			"PWA Notification",
			{
				"reference_document_type": "Attendance Request",
				"reference_document_name": name,
				"to_user": HEAD,
			},
			"message",
		)

	def mark_auto_attendance(self):
		frappe.get_doc("Shift Type", self.shift.name).process_auto_attendance()

	# --- the request -------------------------------------------------------------------------------

	def test_one_request_a_day_to_the_supervisors(self):
		self.checkin(at="07:50:00", where=INSIDE)
		self.assertIsNone(self.request_for())

		log = self.checkin(note="  Client   visit in BSD ")
		self.assertEqual(log.outside_office_note, "Client visit in BSD")
		self.checkin(at="08:30:00", reason="WFH")
		self.assertEqual(frappe.db.count("Attendance Request", {"employee": self.employee}), 1)

		request = frappe.get_doc("Attendance Request", self.request_for())
		self.assertEqual(request.docstatus, 0)
		self.assertEqual(request.status, "Open")
		self.assertEqual(request.employee_checkin, log.name)
		self.assertEqual(request.reason, "On Duty")
		self.assertEqual(request.shift, self.shift.name)
		self.assertIn("Client visit in BSD", request.explanation)
		self.assertEqual(
			{(row.approver, row.approval_level) for row in request.approvers},
			{(HEAD, "Required"), (LEAD, "Regular")},
		)

		# each supervisor gets a Drea One notification, as for a leave request
		self.assertEqual(
			set(
				frappe.get_all(
					"PWA Notification",
					filters={
						"reference_document_type": "Attendance Request",
						"reference_document_name": request.name,
					},
					pluck="to_user",
				)
			),
			{HEAD, LEAD},
		)
		for supervisor in (HEAD, LEAD):
			rows = get_requests_waiting_for(supervisor)
			self.assertEqual([row.name for row in rows], [request.name])
			self.assertEqual(rows[0].note, "Client visit in BSD")
			self.assertEqual(rows[0].location, self.office)
			# 08:05 is before the late mark: the supervisor sees it stays on time only if accepted
			self.assertFalse(rows[0].late)
		self.assertIn("On time if you accept, late if you decline", self.notification(request.name))
		self.assertEqual(get_requests_waiting_for(OTHER), [])
		self.assertRaises(frappe.PermissionError, self.decide_as, OTHER, request.name, "Approved")
		# HR doesn't see it until a supervisor declines it
		self.assertNotIn(request.name, [r.name for r in get_dashboard_data()["outside_office_declined"]])

	def test_staff_cannot_change_or_make_one(self):
		self.checkin()
		request = frappe.get_doc("Attendance Request", self.request_for())
		frappe.set_user(STAFF)
		try:
			request.reason = "Work From Home"
			request.flags.ignore_permissions = True
			self.assertRaises(frappe.PermissionError, request.save)
			self.assertRaises(frappe.PermissionError, request.run_method, "on_trash")
			own = frappe.get_doc(
				{
					"doctype": "Attendance Request",
					"employee": self.employee,
					"company": COMPANY,
					"from_date": add_days(getdate(), 1),
					"to_date": add_days(getdate(), 1),
					"reason": "On Duty",
					"employee_checkin": request.employee_checkin,
				}
			)
			own.flags.ignore_permissions = True
			self.assertRaises(frappe.PermissionError, own.insert)
		finally:
			frappe.set_user("Administrator")

	def test_no_request_on_a_holiday(self):
		holiday_list = frappe.get_doc("Holiday List", NO_HOLIDAYS)
		holiday_list.append("holidays", {"holiday_date": getdate(), "description": "Test holiday"})
		holiday_list.save()
		self.checkin()
		self.assertIsNone(self.request_for())

	# --- accepted: present -------------------------------------------------------------------------

	def test_accept_counts_as_present(self):
		log = self.checkin(reason="Tugas di Luar")
		name = self.request_for()
		# the Regular supervisor alone isn't enough: the Required one decides too
		self.assertEqual(self.decide_as(LEAD, name, "Approved"), "Open")
		self.assertEqual(self.decide_as(HEAD, name, "Approved"), "Approved")
		self.assertEqual(frappe.db.get_value("Attendance Request", name, "docstatus"), 1)

		attendance = self.attendance()
		self.assertEqual(attendance.status, "Present")
		self.assertEqual(attendance.attendance_request, name)
		self.assertFalse(attendance.late_entry)
		self.assertEqual(get_datetime(attendance.in_time), get_datetime(log.time))
		self.assertEqual(frappe.db.get_value("Employee Checkin", log.name, "attendance"), attendance.name)

		# the automatic attendance run later doesn't mark the day again
		self.mark_auto_attendance()
		self.assertEqual(
			frappe.db.count(
				"Attendance", {"employee": self.employee, "attendance_date": getdate(), "docstatus": 1}
			),
			1,
		)
		# already decided
		self.assertRaises(frappe.ValidationError, self.decide_as, LEAD, name, "Rejected")

	def test_accept_wfh_and_a_late_checkin_stays_late(self):
		self.checkin(at="09:00:00", reason="WFH")
		name = self.request_for()
		# the supervisor is told accepting won't change the late mark (owner, 8 Dec 2026)
		self.assertTrue(get_requests_waiting_for(HEAD)[0].late)
		self.assertIn("at 09:00", self.notification(name))
		self.assertIn("late whether you accept or decline", self.notification(name))
		self.decide_as(HEAD, name, "Approved")
		self.decide_as(LEAD, name, "Approved")
		attendance = self.attendance()
		self.assertEqual(attendance.status, "Work From Home")
		self.assertTrue(attendance.late_entry)

	def test_accept_after_the_day_was_marked(self):
		self.checkin(reason="WFH")
		self.mark_auto_attendance()
		self.assertEqual(self.attendance().status, "Present")
		name = self.request_for()
		self.decide_as(HEAD, name, "Approved")
		self.decide_as(LEAD, name, "Approved")
		self.assertEqual(self.attendance().status, "Work From Home")

	# --- declined: late ----------------------------------------------------------------------------

	def test_decline_counts_as_late(self):
		self.checkin(note="Client visit")
		name = self.request_for()
		# one rejection is enough
		self.assertEqual(self.decide_as(HEAD, name, "Rejected"), "Rejected")
		self.assertEqual(frappe.db.get_value("Attendance Request", name, "docstatus"), 1)

		attendance = self.attendance()
		self.assertEqual(attendance.status, "Present")
		self.assertTrue(attendance.late_entry)
		self.assertEqual(attendance.attendance_request, name)
		self.assertIn(getdate(), get_penalties(self.employee)["late"])
		# the employee hears it from Drea One
		self.assertTrue(
			frappe.db.exists(
				"PWA Notification",
				{
					"to_user": STAFF,
					"reference_document_type": "Attendance Request",
					"reference_document_name": name,
				},
			)
		)

		self.mark_auto_attendance()
		self.assertTrue(self.attendance().late_entry)

		# HR sees it, with who declined it
		rows = [r for r in get_dashboard_data()["outside_office_declined"] if r.name == name]
		self.assertEqual(len(rows), 1)
		self.assertIn(frappe.db.get_value("User", HEAD, "full_name"), rows[0].declined_by)
		self.assertEqual(rows[0].note, "Client visit")

	def test_decline_after_the_day_was_marked(self):
		self.checkin()
		self.mark_auto_attendance()
		marked = self.attendance()
		self.assertFalse(marked.late_entry)
		name = self.request_for()
		self.decide_as(LEAD, name, "Rejected")
		attendance = self.attendance()
		self.assertEqual(attendance.name, marked.name)
		self.assertTrue(attendance.late_entry)
		# the reason is kept and told to the employee
		self.assertEqual(
			frappe.db.get_value("Attendance Request", name, "rejection_reason"), "Not a client visit"
		)
		self.assertTrue(
			frappe.db.exists(
				"PWA Notification",
				{"reference_document_name": name, "message": ("like", "%Not a client visit%")},
			)
		)

	# --- until the payroll cut-off (owner, 8 Dec 2026) -------------------------------------------------

	def test_decide_until_the_end_of_the_pay_period(self):
		yesterday = add_days(getdate(), -1)
		self.checkin(day=yesterday)
		old = self.request_for(yesterday)
		self.checkin()
		new = self.request_for()
		deadline = get_pay_period(yesterday)[1]

		# on the last day of the pay period the supervisors still see it, oldest first, and decide
		with patch(f"{MODULE}.today", return_value=str(deadline)):
			rows = get_requests_waiting_for(HEAD)
			self.assertEqual(rows[0].name, old)
			self.assertEqual(getdate(rows[0].decide_by), deadline)
			close_open_requests()
			self.assertEqual(frappe.db.get_value("Attendance Request", old, "docstatus"), 0)
			self.decide_as(LEAD, old, "Rejected")
		self.assertTrue(self.attendance(yesterday).late_entry)
		self.assertEqual(frappe.db.get_value("Attendance Request", new, "status"), "Open")

	def test_not_decided_by_the_end_of_the_pay_period_counts_as_accepted(self):
		yesterday = add_days(getdate(), -1)
		self.checkin(day=yesterday)
		old = self.request_for(yesterday)
		after = add_days(get_pay_period(yesterday)[1], 1)

		with patch(f"{MODULE}.today", return_value=str(after)):
			self.assertNotIn(old, [row.name for row in get_requests_waiting_for(HEAD)])
			self.assertRaises(OutsideOfficeRequestError, self.decide_as, HEAD, old, "Rejected")
			close_open_requests()
		request = frappe.get_doc("Attendance Request", old)
		self.assertEqual((request.docstatus, request.status), (1, "Approved"))
		attendance = self.attendance(yesterday)
		self.assertEqual(attendance.status, "Present")
		self.assertFalse(attendance.late_entry)

	# --- HR deletes a wrong check-in (owner's review, 1 Dec 2026) ------------------------------------

	def test_deleting_the_checkin_takes_its_undecided_request(self):
		log = self.checkin()
		name = self.request_for()
		frappe.delete_doc("Employee Checkin", log.name)
		self.assertFalse(frappe.db.exists("Attendance Request", name))

		# the employee checks in again, at the office this time: no request
		self.checkin(at="08:10:00", where=INSIDE)
		self.assertIsNone(self.request_for())

	def test_a_decided_request_is_cancelled_first(self):
		log = self.checkin()
		name = self.request_for()
		self.decide_as(HEAD, name, "Rejected")
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "Employee Checkin", log.name)

		frappe.get_doc("Attendance Request", name).cancel()
		frappe.delete_doc("Employee Checkin", log.name)
		self.assertFalse(frappe.db.exists("Employee Checkin", log.name))

	# --- the employee checks in again from Drea One (owner's review, 1 Dec 2026) ----------------------

	def check_in_again_as_staff(self):
		from hrms.hr.attendance_correction import check_in_again

		frappe.set_user(STAFF)
		try:
			return check_in_again()
		finally:
			frappe.set_user("Administrator")

	def test_staff_check_in_again(self):
		from hrms.api.home import get_my_day

		log = self.checkin(reason="WFH")
		name = self.request_for()
		frappe.set_user(STAFF)
		try:
			me = get_my_day({"name": self.employee, "user_id": STAFF}, getdate())
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(me.outside_office.can_check_in_again)

		self.assertEqual(self.check_in_again_as_staff(), 1)
		self.assertFalse(frappe.db.exists("Employee Checkin", log.name))
		self.assertFalse(frappe.db.exists("Attendance Request", name))
		self.assertFalse(frappe.db.exists("PWA Notification", {"reference_document_name": name}))
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{
					"reference_doctype": "Employee",
					"reference_name": self.employee,
					"content": ("like", "%Took back%"),
				},
			)
		)
		# from the office this time
		self.checkin(at="08:10:00", where=INSIDE)
		self.assertIsNone(self.request_for())
		self.assertRaises(frappe.ValidationError, self.check_in_again_as_staff)

	def test_no_check_in_again_once_decided(self):
		self.checkin()
		self.decide_as(HEAD, self.request_for(), "Rejected")
		self.assertRaises(frappe.ValidationError, self.check_in_again_as_staff)
		self.assertEqual(frappe.db.count("Employee Checkin", {"employee": self.employee}), 1)

	def test_staff_cannot_delete_a_request_themselves(self):
		self.checkin()
		name = self.request_for()
		frappe.set_user(STAFF)
		try:
			self.assertRaises(
				frappe.PermissionError, frappe.delete_doc, "Attendance Request", name, ignore_permissions=True
			)
		finally:
			frappe.set_user("Administrator")
