# Copyright (c) 2026, Dreambox and contributors
# See license.txt

import frappe
from frappe.utils import add_days, get_year_ending, get_year_start, getdate, nowdate

from erpnext.setup.doctype.employee.test_employee import make_employee

from hrms.api import get_leave_applications
from hrms.api.employee_app import withdraw_leave_application
from hrms.hr.doctype.leave_application.leave_application import (
	LeaveApprovalError,
	get_leave_applications_waiting_for,
	get_leave_approvers,
	record_leave_decision,
)
from hrms.hr.doctype.leave_application.test_leave_application import make_allocation_record
from hrms.hr.utils import get_holiday_dates_for_employee
from hrms.tests.utils import HRMSTestSuite, make_user

COMPANY = "_Test Company"
VP = "la.vp@example.com"
HR = "la.hr@example.com"
HEAD = "la.finance.head@example.com"
SARI = "la.sari@example.com"
TONO = "la.tono@example.com"
RUDI = "la.rudi@example.com"


class TestLeaveApprovalLevels(HRMSTestSuite):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("HR Settings", "leave_approval_by_levels", 1)
		# test employees are Interns (erpnext's make_employee); a site may list Interns as getting no leave
		frappe.db.delete("HR Settings Employment Type", {"parenttype": "HR Settings"})
		delete_test_leave_applications()

		# Holding (VP, HR) ─┬─ Finance (Head; Sari, Tono)
		#                   └─ Design (Rudi only, no Required approver)
		self.holding = make_department(
			"_Test LA Holding", is_group=1, approvers=[(VP, "Required"), (HR, "Required")]
		)
		self.finance = make_department(
			"_Test LA Finance",
			parent=self.holding,
			approvers=[(HEAD, "Required"), (SARI, "Regular"), (TONO, "Regular")],
		)
		self.design = make_department("_Test LA Design", parent=self.holding, approvers=[(RUDI, "Regular")])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("HR Settings", "leave_approval_by_levels", 0)

	def test_who_decides(self):
		staff = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		self.assertEqual(
			approvers_of(staff),
			[
				(SARI, "Regular", self.finance),
				(TONO, "Regular", self.finance),
				(HEAD, "Required", self.finance),
			],
		)

		# a Regular approver's own leave goes to the department's Required approvers only
		self.assertEqual(
			approvers_of(make_employee(SARI, COMPANY, department=self.finance)),
			[(HEAD, "Required", self.finance)],
		)

		# a Required approver's own leave goes up to the parent department
		self.assertEqual(
			approvers_of(make_employee(HEAD, COMPANY, department=self.finance)),
			[(VP, "Required", self.holding), (HR, "Required", self.holding)],
		)

		# no Required approver in the department: the parent's Required approvers decide
		self.assertEqual(
			approvers_of(make_employee("la.designer@example.com", COMPANY, department=self.design)),
			[(RUDI, "Regular", self.design), (VP, "Required", self.holding), (HR, "Required", self.holding)],
		)

		# nobody above the top department: the people at the top approve nobody's leave of their own
		vp = make_employee(VP, COMPANY, department=self.holding)
		self.assertEqual(approvers_of(vp), [])

		# a department with no Required approver anywhere above is a setup mistake for its staff
		orphan = make_department("_Test LA Orphan")
		self.assertRaises(
			LeaveApprovalError,
			get_leave_approvers,
			make_employee("la.orphan@example.com", COMPANY, department=orphan),
		)

	def test_the_top_approvers_leave_is_approved_on_sending(self):
		# the owner's decision (7 Dec 2026): Aland and Osbert, the highest, have no approver; they and
		# their peers don't approve each other, also when they sit in a department of their own
		board = make_department("_Test LA Board", parent=self.holding)
		for user, peer, department in ((VP, HR, self.holding), (HR, VP, board)):
			employee = make_employee(user, COMPANY, department=department)
			self.assertEqual(approvers_of(employee), [])
			application = apply_for_leave(employee)
			application.reload()
			self.assertEqual((application.docstatus, application.status), (1, "Approved"))
			self.assertFalse(application.approvers)
			# nobody is asked to approve it
			self.assertFalse(
				frappe.db.exists(
					"PWA Notification", {"reference_document_name": application.name, "to_user": peer}
				)
			)

	def test_a_rejection_needs_a_reason_the_employee_sees(self):
		staff = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		frappe.db.set_value("Employee", staff, "user_id", make_user("la.staff@example.com", "Employee"))
		application = apply_for_leave(staff)

		frappe.set_user(HEAD)
		try:
			self.assertRaises(frappe.ValidationError, record_leave_decision, application.name, "Rejected")
			self.assertRaises(
				frappe.ValidationError, record_leave_decision, application.name, "Rejected", "  "
			)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(decide(application, HEAD, "Rejected", "The team is short that week"), "Rejected")

		application.reload()
		self.assertEqual(application.rejection_reason, "The team is short that week")
		message = frappe.db.get_value(
			"PWA Notification",
			{"reference_document_name": application.name, "to_user": "la.staff@example.com"},
			"message",
		)
		self.assertIn("The team is short that week", message)
		# the leave type and dates, not the HR-LAP number
		self.assertIn("_Test Leave Type", message)
		self.assertNotIn(application.name, message)

	def test_hr_decides_a_request_it_is_not_an_approver_of(self):
		application = apply_for_leave(make_employee("la.staff@example.com", COMPANY, department=self.finance))
		hr_user = make_user("la.hr.desk@example.com", "HR Manager")

		outsider = make_user("la.outsider@example.com", "Employee")
		self.assertRaises(frappe.PermissionError, decide, application, outsider, "Approved")
		self.assertEqual(decide(application, hr_user, "Approved"), "Approved")
		application.reload()
		self.assertEqual((application.docstatus, application.status), (1, "Approved"))
		# the approvers' rows stay as they were
		self.assertTrue(all(row.decision == "Pending" for row in application.approvers))

	def test_a_department_move_moves_open_requests_to_the_new_approvers(self):
		staff = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		application = apply_for_leave(staff)
		decide(application, SARI, "Approved")

		employee = frappe.get_doc("Employee", staff)
		employee.department = self.design
		employee.save()

		application.reload()
		self.assertEqual(application.department, self.design)
		self.assertIn(application.name, get_leave_applications_waiting_for(RUDI))
		self.assertIn(application.name, get_leave_applications_waiting_for(VP))
		self.assertNotIn(application.name, get_leave_applications_waiting_for(HEAD))
		# the new department's approvers decide afresh
		self.assertEqual(
			approver_rows(application),
			[(RUDI, "Regular", "Pending"), (VP, "Required", "Pending"), (HR, "Required", "Pending")],
		)

	def test_staff_withdraw_their_own_waiting_request(self):
		staff = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		staff_user = make_user("la.staff@example.com", "Employee")
		frappe.db.set_value("Employee", staff, "user_id", staff_user)
		application = apply_for_leave(staff)

		frappe.set_user(TONO)
		try:
			self.assertRaises(frappe.PermissionError, withdraw_leave_application, application.name)
		finally:
			frappe.set_user("Administrator")

		frappe.set_user(staff_user)
		try:
			withdraw_leave_application(application.name)
		finally:
			frappe.set_user("Administrator")
		application.reload()
		self.assertEqual((application.docstatus, application.status), (2, "Cancelled"))
		self.assertNotIn(application.name, get_leave_applications_waiting_for(HEAD))

		# once decided, it can't be withdrawn
		decided = apply_for_leave(staff, days_ahead=8)
		decide(decided, SARI, "Approved")
		decide(decided, HEAD, "Approved")
		frappe.set_user(staff_user)
		try:
			self.assertRaises(frappe.ValidationError, withdraw_leave_application, decided.name)
		finally:
			frappe.set_user("Administrator")

	def test_staff_ask_at_most_30_days_back(self):
		staff = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		staff_user = make_user("la.staff@example.com", "Employee")

		def check(days_back, user):
			application = frappe.new_doc("Leave Application")
			application.flags.check_backdate_limit = True
			application.update(
				{
					"employee": staff,
					"leave_type": "_Test Leave Type",
					"from_date": add_days(getdate(), -days_back),
					"to_date": add_days(getdate(), -days_back),
				}
			)
			frappe.set_user(user)
			try:
				application.validate_backdate_limit()
			finally:
				frappe.set_user("Administrator")

		check(30, staff_user)
		self.assertRaises(frappe.ValidationError, check, 31, staff_user)
		# HR enters older leave
		check(60, "Administrator")

	def test_required_and_regular_approval_needed(self):
		application = apply_for_leave(
			make_employee("la.designer@example.com", COMPANY, department=self.design)
		)

		# everyone is notified, Regular and Required
		for user in (RUDI, VP, HR):
			self.assertTrue(
				frappe.db.exists(
					"PWA Notification", {"to_user": user, "reference_document_name": application.name}
				)
			)

		self.assertEqual(decide(application, VP, "Approved"), "Open")
		# all Required approvers approved, but no Regular approver yet
		self.assertEqual(decide(application, HR, "Approved"), "Open")
		self.assertEqual(decide(application, RUDI, "Approved"), "Approved")

		application.reload()
		self.assertEqual(application.docstatus, 1)
		self.assertEqual(application.status, "Approved")
		self.assertEqual(
			[(row.approver, row.decision) for row in application.approvers],
			[(RUDI, "Approved"), (VP, "Approved"), (HR, "Approved")],
		)

	def test_required_rejection_rejects(self):
		application = apply_for_leave(make_employee("la.staff@example.com", COMPANY, department=self.finance))

		self.assertEqual(decide(application, SARI, "Approved"), "Open")
		self.assertEqual(decide(application, HEAD, "Rejected"), "Rejected")

		application.reload()
		self.assertEqual(application.docstatus, 1)
		self.assertEqual(application.status, "Rejected")

	def test_regular_rejection_rejects(self):
		application = apply_for_leave(
			make_employee("la.designer@example.com", COMPANY, department=self.design)
		)

		self.assertEqual(decide(application, VP, "Approved"), "Open")
		self.assertEqual(decide(application, RUDI, "Rejected"), "Rejected")
		self.assertEqual(frappe.db.get_value("Leave Application", application.name, "docstatus"), 1)

	def test_no_regular_approver_needed_when_there_is_none(self):
		# a Regular approver's own leave only has Required approvers
		application = apply_for_leave(make_employee(SARI, COMPANY, department=self.finance))

		self.assertEqual(decide(application, HEAD, "Approved"), "Approved")

	def test_regular_approvers_decide_as_a_group(self):
		application = apply_for_leave(make_employee("la.staff@example.com", COMPANY, department=self.finance))
		for user in (SARI, TONO, HEAD):
			self.assertIn(application.name, get_leave_applications_waiting_for(user))
		self.assertIn(application.name, approval_list_of(SARI))

		decide(application, SARI, "Approved")

		# the other Regular approver no longer has it to decide, but can still see it
		self.assertNotIn(application.name, get_leave_applications_waiting_for(TONO))
		self.assertNotIn(application.name, approval_list_of(TONO))
		self.assertRaises(LeaveApprovalError, decide, application, TONO, "Rejected")
		self.assertTrue(frappe.has_permission("Leave Application", "read", doc=application.name, user=TONO))

		# the Required approver still decides
		self.assertIn(application.name, get_leave_applications_waiting_for(HEAD))

	def test_decisions_are_final_and_only_approvers_decide(self):
		application = apply_for_leave(
			make_employee("la.designer@example.com", COMPANY, department=self.design)
		)

		decide(application, VP, "Approved")
		self.assertRaises(LeaveApprovalError, decide, application, VP, "Rejected")
		self.assertRaises(frappe.PermissionError, decide, application, SARI, "Approved")

	def test_status_cannot_skip_the_approvers(self):
		application = apply_for_leave(make_employee("la.staff@example.com", COMPANY, department=self.finance))

		application.status = "Approved"
		self.assertRaises(LeaveApprovalError, application.submit)

		# decisions come from the database, not from the submitted rows
		application.reload()
		for row in application.approvers:
			row.decision = "Approved"
		application.status = "Approved"
		self.assertRaises(LeaveApprovalError, application.submit)

	def test_replacing_an_approver_moves_open_requests(self):
		application = apply_for_leave(make_employee("la.staff@example.com", COMPANY, department=self.finance))
		new_head = make_user("la.finance.newhead@example.com", "Employee")

		finance = frappe.get_doc("Department", self.finance)
		for row in finance.leave_approvers:
			if row.approver == HEAD:
				row.approver = new_head
		finance.save()

		application.reload()
		self.assertIn((new_head, "Required", "Pending"), approver_rows(application))
		self.assertNotIn(HEAD, [row.approver for row in application.approvers])
		self.assertIn(application.name, get_leave_applications_waiting_for(new_head))

		decide(application, SARI, "Approved")
		self.assertEqual(decide(application, new_head, "Approved"), "Approved")

	def test_removing_the_last_pending_approver_completes_the_request(self):
		application = apply_for_leave(
			make_employee("la.designer@example.com", COMPANY, department=self.design)
		)
		decide(application, VP, "Approved")
		decide(application, RUDI, "Approved")

		holding = frappe.get_doc("Department", self.holding)
		holding.leave_approvers = [row for row in holding.leave_approvers if row.approver != HR]
		holding.save()

		application.reload()
		self.assertEqual(application.docstatus, 1)
		self.assertEqual(application.status, "Approved")

	def test_stock_approver_when_disabled(self):
		frappe.db.set_single_value("HR Settings", "leave_approval_by_levels", 0)
		employee = make_employee("la.staff@example.com", COMPANY, department=self.finance)
		application = apply_for_leave(employee, leave_approver=SARI)

		self.assertEqual(application.leave_approver, SARI)
		self.assertFalse(application.approvers)


def delete_test_leave_applications():
	employees = frappe.get_all("Employee", filters={"user_id": ("like", "la.%@example.com")}, pluck="name")
	if not employees:
		return

	applications = frappe.get_all("Leave Application", filters={"employee": ("in", employees)}, pluck="name")
	if applications:
		frappe.db.delete("Leave Application Approver", {"parent": ("in", applications)})
		frappe.db.delete("Leave Application", {"name": ("in", applications)})
	frappe.db.delete(
		"Leave Ledger Entry", {"employee": ("in", employees), "transaction_type": "Leave Application"}
	)


def make_department(name, parent="All Departments", is_group=0, approvers=()):
	department = frappe.db.get_value("Department", {"department_name": name, "company": COMPANY})
	department = (
		frappe.get_doc("Department", department)
		if department
		else frappe.get_doc({"doctype": "Department", "department_name": name, "company": COMPANY})
	)
	department.parent_department = parent
	department.is_group = is_group
	department.leave_approvers = []
	for user, level in approvers:
		make_user(user, "Employee")
		department.append("leave_approvers", {"approver": user, "approval_level": level})
	department.save()
	return department.name


def apply_for_leave(employee, leave_approver=None, days_ahead=7):
	date = get_working_day(employee, days_ahead)
	if not frappe.db.exists(
		"Leave Allocation",
		{"employee": employee, "leave_type": "_Test Leave Type", "docstatus": 1, "to_date": (">=", date)},
	):
		make_allocation_record(employee, from_date=get_year_start(date), to_date=get_year_ending(date))

	return frappe.get_doc(
		{
			"doctype": "Leave Application",
			"employee": employee,
			"leave_type": "_Test Leave Type",
			"from_date": date,
			"to_date": date,
			"company": COMPANY,
			"posting_date": nowdate(),
			"leave_approver": leave_approver,
		}
	).insert()


def get_working_day(employee, days_ahead=7):
	date = add_days(getdate(), days_ahead)
	holidays = {str(d) for d in get_holiday_dates_for_employee(employee, date, get_year_ending(date))}
	while str(date) in holidays or date.weekday() >= 5:
		date = add_days(date, 1)
	return date


def decide(application, user, decision, reason=None):
	frappe.set_user(user)
	try:
		# a rejection needs a reason (owner, 7 Dec 2026)
		if decision == "Rejected" and reason is None:
			reason = "Not this week"
		return record_leave_decision(application.name, decision, reason)
	finally:
		frappe.set_user("Administrator")


def approval_list_of(user):
	frappe.set_user(user)
	try:
		return [d.name for d in get_leave_applications(employee="", approver_id=user, for_approval=True)]
	finally:
		frappe.set_user("Administrator")


def approvers_of(employee):
	return [(a.approver, a.approval_level, a.department) for a in get_leave_approvers(employee)]


def approver_rows(application):
	return [(row.approver, row.approval_level, row.decision) for row in application.approvers]
