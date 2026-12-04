# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Work Pattern: a team's office (WFO) and home (WFH) days; Drea HR gives everyone their shifts by itself
(owner's review, 1 Dec 2026).

HR keeps one Work Pattern per team (Finance: office on Tuesday and Friday) with the departments it covers.
Drea HR then:

- makes the team's two weekly Shift Schedules, named after it: "WFO Finance" (the office days, at its
  office) and "WFH Finance" (the other weekdays). Changing the days makes new ones ("WFO Finance 2"), since
  a schedule in use can't change.
- gives every active employee the Shift Schedule Assignments of their pattern: the one named on their
  Employee record (Work Pattern, for people who differ from their team, such as always at home), otherwise
  the one covering their department or the nearest department above it. A new employee, a move to another
  department, a changed pattern or a leaver is handled when the Employee or the pattern is saved, and
  again every night.
- until Drea Automation Settings' "Shifts Start On" (the switch day from the old HRIS), the assignments
  stay switched off: no shift, so no attendance is marked from check-ins. From that day they make shifts.

HR no longer opens Shift Schedule or Shift Schedule Assignment.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, today

OFFICE_SHIFT = "WFO"
HOME_SHIFT = "WFH"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
SETTINGS = "Drea Automation Settings"


class WorkPattern(Document):
	def validate(self):
		self.validate_departments()

	def validate_departments(self):
		mine = [row.department for row in self.departments]
		if len(mine) != len(set(mine)):
			frappe.throw(_("A department is listed twice."))
		elsewhere = frappe.get_all(
			"Work Pattern Department",
			filters={
				"department": ("in", mine or [""]),
				"parenttype": "Work Pattern",
				"parent": ("!=", self.name),
			},
			fields=["department", "parent"],
		)
		if elsewhere:
			frappe.throw(
				_("{0} already follows the work pattern {1}.").format(
					frappe.bold(elsewhere[0].department), frappe.bold(elsewhere[0].parent)
				)
			)

	def office_days(self) -> list[str]:
		return [day for day in WEEKDAYS if self.get(f"office_{day.lower()}")]

	def home_days(self) -> list[str]:
		return [day for day in WEEKDAYS if not self.get(f"office_{day.lower()}")]

	def on_update(self):
		self.make_schedules()
		frappe.enqueue(
			sync_pattern,
			pattern=self.name,
			queue="short",
			enqueue_after_commit=True,
			now=frappe.flags.in_test,
		)

	def make_schedules(self):
		"""The team's WFO and WFH schedules, matching its days now."""
		for fieldname, shift_type, days in (
			("wfo_schedule", OFFICE_SHIFT, self.office_days()),
			("wfh_schedule", HOME_SHIFT, self.home_days()),
		):
			current = self.get(fieldname)
			if not days:
				if current:
					self.db_set(fieldname, None)
				continue
			if current and schedule_is(current, shift_type, days):
				continue
			self.db_set(fieldname, make_schedule(f"{shift_type} {self.name}", shift_type, days))

	def on_trash(self):
		users = frappe.get_all("Employee", filters={"work_pattern": self.name}, pluck="name", limit=3)
		if users:
			frappe.throw(
				_("{0} still name this work pattern on their Employee record.").format(", ".join(users))
			)
		for row in self.departments:
			row.department = None
		frappe.db.delete("Work Pattern Department", {"parent": self.name, "parenttype": "Work Pattern"})
		frappe.enqueue(sync_all, queue="long", enqueue_after_commit=True, now=frappe.flags.in_test)


def schedule_is(name: str, shift_type: str, days: list[str]) -> bool:
	schedule = frappe.db.get_value(
		"Shift Schedule", name, ["shift_type", "docstatus", "frequency"], as_dict=True
	)
	if not schedule or schedule.docstatus != 1 or schedule.shift_type != shift_type:
		return False
	if schedule.frequency != "Every Week":
		return False
	have = frappe.get_all(
		"Assignment Rule Day", filters={"parent": name, "parenttype": "Shift Schedule"}, pluck="day"
	)
	return sorted(have) == sorted(days)


def make_schedule(base: str, shift_type: str, days: list[str]) -> str:
	"""A new weekly schedule: "WFO Finance", or "WFO Finance 2" when that name is taken."""
	name, n = base, 1
	while frappe.db.exists("Shift Schedule", name):
		n += 1
		name = f"{base} {n}"
	doc = frappe.get_doc(
		{
			"doctype": "Shift Schedule",
			"shift_type": shift_type,
			"frequency": "Every Week",
			"repeat_on_days": [{"day": day} for day in days],
		}
	)
	doc.insert(set_name=name, ignore_permissions=True)
	doc.submit()
	return doc.name


# --- who follows which pattern ---------------------------------------------------------------------------


def pattern_of(employee: frappe._dict, tree: tuple[dict, dict] | None = None) -> str | None:
	"""The employee's own Work Pattern, otherwise the one covering their department or the nearest one above.
	For many people, pass department_tree() once: the walk then asks the database nothing."""
	if employee.get("work_pattern"):
		return employee.work_pattern
	patterns, parents = tree or department_tree()
	department, seen = employee.department, set()
	while department and department not in seen:
		seen.add(department)
		if pattern := patterns.get(department):
			return pattern
		department = parents.get(department)
	return None


def department_tree() -> tuple[dict, dict]:
	"""({department: the Work Pattern covering it}, {department: its parent}) in two queries.
	A department in two patterns gets the newest one's, as a lookup of the department would."""
	patterns = dict(
		frappe.get_all(
			"Work Pattern Department",
			filters={"parenttype": "Work Pattern"},
			fields=["department", "parent"],
			order_by="creation asc",
			as_list=True,
		)
	)
	parents = dict(frappe.get_all("Department", fields=["name", "parent_department"], as_list=True))
	return patterns, parents


def any_pattern() -> bool:
	"""Set up at all? Until HR makes the first pattern, assignments made by hand stay as they are."""
	return bool(frappe.get_all("Work Pattern", limit=1, pluck="name"))


def shifts_start_on():
	"""Drea Automation Settings' Shifts Start On: the switch day from the old HRIS. None: not yet."""
	day = frappe.db.get_single_value(SETTINGS, "shifts_start_on")
	# an empty date comes back as 0001-01-01
	return getdate(day) if day and getdate(day).year > 1900 else None


def started() -> bool:
	day = shifts_start_on()
	return bool(day and day <= getdate(today()))


def wanted_for(employee: frappe._dict) -> dict[str, str | None]:
	"""{schedule: location} the employee should be on."""
	if employee.status != "Active":
		return {}
	pattern = pattern_of(employee)
	if not pattern:
		return {}
	doc = frappe.get_doc("Work Pattern", pattern)
	wanted = {}
	if doc.wfo_schedule:
		wanted[doc.wfo_schedule] = doc.office
	if doc.wfh_schedule:
		wanted[doc.wfh_schedule] = None
	return wanted


# --- keeping assignments in step -------------------------------------------------------------------------


def sync_employee(employee: str) -> None:
	"""The employee's Shift Schedule Assignments follow their pattern: what doesn't is stopped, what's
	missing is made (switched on once shifts have started)."""
	emp = frappe.db.get_value(
		"Employee",
		employee,
		["name", "status", "department", "company", "date_of_joining", "work_pattern"],
		as_dict=True,
	)
	if not emp or not any_pattern():
		# not set up yet: assignments made by hand stay as they are
		return
	wanted = wanted_for(emp)
	on = started()
	today_ = getdate(today())

	stopped_today = False
	have = frappe.get_all(
		"Shift Schedule Assignment",
		filters={"employee": employee},
		fields=["name", "shift_schedule", "shift_location", "enabled"],
	)
	kept = set()
	for ssa in have:
		if ssa.shift_schedule in wanted and (ssa.shift_location or None) == wanted[ssa.shift_schedule]:
			if ssa.shift_schedule in kept:
				stopped_today |= stop(ssa.name, today_)  # a second copy
			else:
				kept.add(ssa.shift_schedule)
				if on and not ssa.enabled:
					switch_on(ssa.name, first_day(emp, today_))
		else:
			stopped_today |= stop(ssa.name, today_)

	# moved today: the old pattern keeps today, the new one starts tomorrow
	start = add_days(today_, 1) if stopped_today else today_
	for schedule, location in wanted.items():
		if schedule in kept:
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Shift Schedule Assignment",
				"employee": employee,
				"company": emp.company,
				"shift_schedule": schedule,
				"shift_location": location,
				"shift_status": "Active",
				"enabled": 0,
			}
		).insert(ignore_permissions=True)
		if on:
			switch_on(doc.name, first_day(emp, start))


def first_day(emp: frappe._dict, day):
	"""Shifts begin on the day given, the switch day or the joining day, whichever is latest."""
	days = [getdate(day), shifts_start_on() or getdate(day)]
	if emp.date_of_joining:
		days.append(getdate(emp.date_of_joining))
	return max(days)


def switch_on(name: str, start) -> None:
	doc = frappe.get_doc("Shift Schedule Assignment", name)
	# set directly: Frappe's check on saving refuses a date before any of the person's shifts, also those
	# of their other schedule (WFO and WFH days interleave)
	doc.db_set({"enabled": 1, "create_shifts_after": add_days(start, -1)})
	doc.create_shifts(start)  # 90 days ahead; the hourly job adds more as they run out


def stop(name: str, today_) -> bool:
	"""No more shifts from this assignment after today; deleted when it never made any. Returns whether it
	had a shift today."""
	had_today = False
	for shift in frappe.get_all(
		"Shift Assignment",
		filters={"shift_schedule_assignment": name, "docstatus": 1, "status": "Active"},
		fields=["name", "start_date", "end_date"],
	):
		start, end = getdate(shift.start_date), getdate(shift.end_date) if shift.end_date else None
		if start > today_:
			frappe.get_doc("Shift Assignment", shift.name).cancel()
		elif end is None or end > today_:
			had_today = True
			frappe.db.set_value("Shift Assignment", shift.name, "end_date", today_)
		elif end == today_:
			had_today = True

	if frappe.db.exists("Shift Assignment", {"shift_schedule_assignment": name, "docstatus": 1}):
		frappe.db.set_value("Shift Schedule Assignment", name, "enabled", 0)
	else:
		frappe.delete_doc("Shift Schedule Assignment", name, ignore_permissions=True, force=True)
	return had_today


def sync_pattern(pattern: str) -> None:
	"""After a pattern changed: everyone it covers now (its departments and the ones below), or covered before."""
	from frappe.utils.nestedset import get_descendants_of

	departments = []
	for department in frappe.get_all(
		"Work Pattern Department",
		filters={"parent": pattern, "parenttype": "Work Pattern"},
		pluck="department",
	):
		departments += [department, *get_descendants_of("Department", department)]
	covered = set(
		frappe.get_all(
			"Employee",
			filters={"status": "Active"},
			or_filters={"work_pattern": pattern, "department": ("in", departments or [""])},
			pluck="name",
		)
	)
	schedules = frappe.get_all("Shift Schedule", filters={"name": ("like", f"% {pattern}%")}, pluck="name")
	before = set(
		frappe.get_all(
			"Shift Schedule Assignment",
			filters={"shift_schedule": ("in", schedules or [""])},
			pluck="employee",
		)
	)
	for employee in sorted(covered | before):
		sync_employee(employee)


def sync_all() -> None:
	"""Every night (and on the switch day): everyone, active or with assignments."""
	if not any_pattern():
		return
	employees = set(frappe.get_all("Employee", filters={"status": "Active"}, pluck="name"))
	employees |= set(frappe.get_all("Shift Schedule Assignment", filters={"enabled": 1}, pluck="employee"))
	for employee in sorted(employees):
		frappe.db.savepoint("work_pattern")
		try:
			sync_employee(employee)
		except Exception:
			frappe.db.rollback(save_point="work_pattern")
			frappe.log_error(title=_("Work Pattern: shifts for {0}").format(employee))


def on_employee_update(doc, method=None) -> None:
	"""Employee on_update: a new person, another department or pattern, or leaving."""
	if doc.get_doc_before_save() is None or any(
		doc.has_value_changed(field) for field in ("department", "work_pattern", "status", "company")
	):
		frappe.enqueue(
			sync_employee,
			employee=doc.name,
			queue="short",
			enqueue_after_commit=True,
			now=frappe.flags.in_test,
		)


@frappe.whitelist()
def get_uncovered() -> list[dict]:
	"""Work Pattern list: active people no pattern covers, who get no shifts."""
	frappe.has_permission("Work Pattern", "read", throw=True)
	names = employees_without_pattern()
	return frappe.get_all(
		"Employee", filters={"name": ("in", names or [""])}, fields=["name", "employee_name", "department"]
	)


def employees_without_pattern() -> list[str]:
	"""Active employees no pattern covers: they get no shifts (shown on the Work Pattern list)."""
	tree = department_tree()
	return [
		emp.name
		for emp in frappe.get_all(
			"Employee", filters={"status": "Active"}, fields=["name", "department", "work_pattern"]
		)
		if not pattern_of(emp, tree)
	]
