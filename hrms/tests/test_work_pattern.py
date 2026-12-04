# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""Each team's Work Pattern gives everyone their shifts by itself (owner's review, 1 Dec 2026)."""

import frappe
from frappe.utils import add_days, getdate, today

from erpnext.setup.doctype.employee.test_employee import make_employee

from hrms.hr.doctype.employee_checkin.test_employee_checkin import make_shift_location
from hrms.hr.doctype.shift_type.test_shift_type import setup_shift_type
from hrms.hr.doctype.work_pattern.work_pattern import employees_without_pattern, sync_all
from hrms.tests.utils import HRMSTestSuite

COMPANY = "_Test Company"
OFFICE = "_Test WP Office"


def department(name, parent=None):
	full = f"{name} - _TC"
	if not frappe.db.exists("Department", full):
		frappe.get_doc(
			{
				"doctype": "Department",
				"department_name": name,
				"company": COMPANY,
				"parent_department": parent,
				"is_group": 1 if not parent else 0,
			}
		).insert()
	return full


class TestWorkPattern(HRMSTestSuite):
	def setUp(self):
		frappe.set_user("Administrator")
		for doctype in ("Work Pattern Department", "Work Pattern"):
			frappe.db.delete(doctype)
		frappe.db.set_single_value("Drea Automation Settings", "shifts_start_on", None)
		setup_shift_type(shift_type="WFO", start_time="09:00:00", end_time="17:00:00")
		setup_shift_type(shift_type="WFH", start_time="09:00:00", end_time="17:00:00")
		if not frappe.db.exists("Shift Location", OFFICE):
			make_shift_location(OFFICE, 24, 72, checkin_radius=200)
		self.holding = department("_Test WP Holding")
		self.finance = department("_Test WP Finance", self.holding)
		self.digital = department("_Test WP Digital", self.holding)
		self.ana = make_employee("wp.ana@example.com", COMPANY, department=self.finance)
		self.budi = make_employee("wp.budi@example.com", COMPANY, department=self.digital)
		for employee in (self.ana, self.budi):
			frappe.db.set_value(
				"Employee",
				employee,
				{"department": frappe.db.get_value("Employee", employee, "department"), "work_pattern": None},
			)
			frappe.db.delete("Shift Assignment", {"employee": employee})
			frappe.db.delete("Shift Schedule Assignment", {"employee": employee})

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def pattern(self, name, office_days, departments):
		doc = frappe.get_doc(
			{
				"doctype": "Work Pattern",
				"pattern_name": name,
				"office": OFFICE,
				"departments": [{"department": d} for d in departments],
				**{f"office_{day.lower()}": 1 for day in office_days},
			}
		).insert()
		return doc.reload()

	def schedules_of(self, employee, enabled=None):
		filters = {"employee": employee}
		if enabled is not None:
			filters["enabled"] = enabled
		return sorted(frappe.get_all("Shift Schedule Assignment", filters=filters, pluck="shift_schedule"))

	def test_schedules_named_after_the_team(self):
		doc = self.pattern("_TFinance", ["Tuesday", "Friday"], [self.finance])
		self.assertEqual((doc.wfo_schedule, doc.wfh_schedule), ("WFO _TFinance", "WFH _TFinance"))

		def days(name):
			return sorted(
				frappe.get_all(
					"Assignment Rule Day",
					filters={"parent": name, "parenttype": "Shift Schedule"},
					pluck="day",
				)
			)

		self.assertEqual(days("WFO _TFinance"), ["Friday", "Tuesday"])
		self.assertEqual(days("WFH _TFinance"), ["Monday", "Thursday", "Wednesday"])
		self.assertEqual(frappe.db.get_value("Shift Schedule", "WFH _TFinance", "shift_type"), "WFH")

		# other days: new schedules, since one in use can't change
		doc.office_wednesday = 1
		doc.save()
		doc.reload()
		self.assertEqual((doc.wfo_schedule, doc.wfh_schedule), ("WFO _TFinance 2", "WFH _TFinance 2"))
		self.assertEqual(self.schedules_of(self.ana), ["WFH _TFinance 2", "WFO _TFinance 2"])

		# every day at the office: no home schedule
		for day in ("monday", "thursday"):
			doc.set(f"office_{day}", 1)
		doc.save()
		self.assertEqual(self.schedules_of(self.ana), ["WFO _TFinance 3"])

	def test_everyone_in_the_department_off_until_the_switch_day(self):
		self.pattern("_TFinance", ["Tuesday", "Friday"], [self.finance])
		self.assertEqual(self.schedules_of(self.ana, enabled=0), ["WFH _TFinance", "WFO _TFinance"])
		self.assertEqual(
			frappe.db.get_value(
				"Shift Schedule Assignment",
				{"employee": self.ana, "shift_schedule": "WFO _TFinance"},
				"shift_location",
			),
			OFFICE,
		)
		self.assertFalse(frappe.db.exists("Shift Assignment", {"employee": self.ana}))
		# nobody covers Digital yet
		self.assertIn(self.budi, employees_without_pattern())
		self.assertNotIn(self.ana, employees_without_pattern())

	def test_a_department_above_covers_the_ones_below(self):
		self.pattern("_THolding", ["Monday"], [self.holding])
		self.assertEqual(self.schedules_of(self.budi), ["WFH _THolding", "WFO _THolding"])
		# a closer one wins
		self.pattern("_TFinance", ["Tuesday", "Friday"], [self.finance])
		self.assertEqual(self.schedules_of(self.ana), ["WFH _TFinance", "WFO _TFinance"])
		self.assertRaises(frappe.ValidationError, self.pattern, "_TOther", ["Monday"], [self.finance])

	def test_own_pattern_and_moving(self):
		self.pattern("_TFinance", ["Tuesday", "Friday"], [self.finance])
		self.pattern("_TAlways WFH", [], [])
		employee = frappe.get_doc("Employee", self.ana)
		employee.work_pattern = "_TAlways WFH"
		employee.save()
		self.assertEqual(self.schedules_of(self.ana), ["WFH _TAlways WFH"])

		employee.reload()
		employee.work_pattern = None
		employee.department = self.digital
		employee.save()
		self.assertEqual(self.schedules_of(self.ana), [])  # no pattern for Digital
		employee.reload()
		employee.department = self.finance
		employee.save()
		self.assertEqual(self.schedules_of(self.ana), ["WFH _TFinance", "WFO _TFinance"])

		# a new person in the team gets them too
		new = make_employee("wp.new@example.com", COMPANY, department=self.finance)
		self.assertEqual(self.schedules_of(new), ["WFH _TFinance", "WFO _TFinance"])

	def test_switch_day_and_a_move_after_it(self):
		self.pattern("_TFinance", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], [self.finance])
		self.pattern("_TDigital", [], [self.digital])
		frappe.get_doc("Drea Automation Settings").update({"shifts_start_on": today()}).save()
		self.assertEqual(self.schedules_of(self.ana, enabled=1), ["WFO _TFinance"])
		shifts = frappe.get_all(
			"Shift Assignment",
			filters={"employee": self.ana, "docstatus": 1},
			fields=["shift_type", "start_date", "shift_location"],
			order_by="start_date",
		)
		self.assertTrue(shifts)
		self.assertGreaterEqual(getdate(shifts[0].start_date), getdate(today()))
		self.assertEqual({(s.shift_type, s.shift_location) for s in shifts}, {("WFO", OFFICE)})

		# moves to Digital (always home): Finance keeps today, Digital starts tomorrow
		had_today = frappe.db.exists(
			"Shift Assignment", {"employee": self.ana, "docstatus": 1, "start_date": ("<=", today())}
		)
		employee = frappe.get_doc("Employee", self.ana)
		employee.department = self.digital
		employee.save()
		self.assertEqual(self.schedules_of(self.ana, enabled=1), ["WFH _TDigital"])
		self.assertFalse(
			frappe.db.exists(
				"Shift Assignment",
				{"employee": self.ana, "docstatus": 1, "shift_type": "WFO", "end_date": (">", today())},
			)
		)
		first_home = frappe.db.get_value(
			"Shift Assignment",
			{"employee": self.ana, "docstatus": 1, "shift_type": "WFH"},
			"start_date",
			order_by="start_date",
		)
		if first_home:
			self.assertGreaterEqual(getdate(first_home), add_days(getdate(today()), 1 if had_today else 0))

		# leaves: no more shifts after today
		employee.reload()
		employee.status = "Left"
		employee.relieving_date = today()
		employee.save()
		sync_all()
		self.assertEqual(self.schedules_of(self.ana, enabled=1), [])
		self.assertFalse(
			frappe.db.exists(
				"Shift Assignment", {"employee": self.ana, "docstatus": 1, "start_date": (">", today())}
			)
		)

	def test_hr_changes_stay(self):
		"""Special treatment: a pattern of their own on the Employee record, or a single day changed on the
		Roster; the nightly sync keeps both."""
		self.pattern("_TFinance", ["Tuesday", "Friday"], [self.finance])
		self.pattern("_TSpecial", ["Monday", "Wednesday"], [])
		frappe.get_doc("Drea Automation Settings").update({"shifts_start_on": today()}).save()

		employee = frappe.get_doc("Employee", self.ana)
		employee.work_pattern = "_TSpecial"
		employee.save()
		sync_all()
		self.assertEqual(self.schedules_of(self.ana, enabled=1), ["WFH _TSpecial", "WFO _TSpecial"])

		# one day by hand (HR's Roster): an office shift on a day far ahead nothing else covers
		day = add_days(getdate(today()), 200)
		manual = frappe.get_doc(
			{
				"doctype": "Shift Assignment",
				"employee": self.ana,
				"company": COMPANY,
				"shift_type": "WFO",
				"start_date": day,
				"end_date": day,
				"shift_location": OFFICE,
			}
		).insert()
		manual.submit()
		sync_all()
		self.assertEqual(frappe.db.get_value("Shift Assignment", manual.name, "docstatus"), 1)
