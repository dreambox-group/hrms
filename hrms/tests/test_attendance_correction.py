# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""HR corrects wrongly marked attendance: a corrected copy replaces each day (owner's review, 1 Dec 2026)."""

from datetime import datetime

import frappe
from frappe.utils import add_days, get_time, getdate

from erpnext.setup.doctype.employee.test_employee import make_employee

from hrms.hr.attendance_correction import correct_attendance
from hrms.hr.doctype.attendance.attendance import mark_attendance
from hrms.tests.utils import HRMSTestSuite, make_user

COMPANY = "_Test Company"
HR = "ac.hr@example.com"
STAFF = "ac.staff@example.com"


class TestAttendanceCorrection(HRMSTestSuite):
	def setUp(self):
		frappe.set_user("Administrator")
		self.employee = make_employee("ac.employee@example.com", COMPANY)
		self.other = make_employee("ac.other@example.com", COMPANY)
		frappe.db.delete("Attendance", {"employee": ("in", [self.employee, self.other])})
		frappe.db.delete("Employee Checkin", {"employee": ("in", [self.employee, self.other])})
		self.day = add_days(getdate(), -3)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def mark(self, employee, status="Present", late=False):
		name = mark_attendance(employee, self.day, status, late_entry=late)
		return frappe.get_doc("Attendance", name)

	def current(self, employee):
		return frappe.get_doc(
			"Attendance", {"employee": employee, "attendance_date": self.day, "docstatus": 1}
		)

	def test_everyone_late_becomes_present(self):
		# the check-in app was down in the morning: two people marked late
		first, second = self.mark(self.employee, late=True), self.mark(self.other, late=True)
		checkin = frappe.get_doc(
			{
				"doctype": "Employee Checkin",
				"employee": self.employee,
				"time": datetime.combine(self.day, get_time("10:05:00")),
				"log_type": "IN",
			}
		).insert()
		checkin.db_set("attendance", first.name)

		result = correct_attendance([first.name, second.name], "Present", 0, "App down 08:00-10:00")

		self.assertEqual(len(result["corrected"]), 2)
		self.assertEqual(result["skipped"], [])
		for old, employee in ((first, self.employee), (second, self.other)):
			self.assertEqual(frappe.db.get_value("Attendance", old.name, "docstatus"), 2)
			new = self.current(employee)
			self.assertEqual(new.amended_from, old.name)
			self.assertEqual(new.status, "Present")
			self.assertFalse(new.late_entry)
			self.assertTrue(
				frappe.db.exists(
					"Comment",
					{"reference_name": new.name, "content": ("like", "%App down 08:00-10:00%")},
				)
			)
		# the check-in moves to the corrected attendance
		self.assertEqual(
			frappe.db.get_value("Employee Checkin", checkin.name, "attendance"),
			self.current(self.employee).name,
		)

	def test_mark_late_or_absent(self):
		present = self.mark(self.employee)
		result = correct_attendance([present.name], "Work From Home", 1, "Declined by phone")
		self.assertEqual(result["skipped"], [])
		new = self.current(self.employee)
		self.assertEqual((new.status, new.late_entry), ("Work From Home", 1))

		# Absent is never late
		correct_attendance([new.name], "Absent", 1, "Did not work")
		self.assertEqual(
			(self.current(self.employee).status, self.current(self.employee).late_entry), ("Absent", 0)
		)

	def test_left_as_they_were(self):
		present = self.mark(self.employee)
		on_leave = self.mark(self.other, status="On Leave")

		result = correct_attendance([present.name, on_leave.name], "Present", 0, "Check")

		self.assertEqual(result["corrected"], [])
		self.assertEqual({row["attendance"] for row in result["skipped"]}, {present.name, on_leave.name})
		self.assertEqual(frappe.db.get_value("Attendance", on_leave.name, "docstatus"), 1)
		self.assertRaises(frappe.ValidationError, correct_attendance, [present.name], "Present", 1, "  ")
		self.assertRaises(frappe.ValidationError, correct_attendance, [present.name], "On Leave", 0, "x")

	def test_hr_only(self):
		late = self.mark(self.employee, late=True)
		make_user(STAFF, "Employee")
		frappe.set_user(STAFF)
		self.assertRaises(frappe.PermissionError, correct_attendance, [late.name], "Present", 0, "Mine")

		frappe.set_user("Administrator")
		make_user(HR, "HR User")
		frappe.set_user(HR)
		self.assertEqual(len(correct_attendance([late.name], "Present", 0, "App down")["corrected"]), 1)
