# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""Employee Leave Balance in a handful of queries (owner's review, 1 Dec 2026).

The report used to ask the database about 13 questions for each person and leave type (3,123 for
Drea's 31 people and 10 leave types). On production every question takes ~20 ms (the database is on
Neon), so the report took about a minute. Here the people's leave ledger, allocations and adjustments
are read once, and the same rules Frappe HR's queries apply (leave_application.py, leave_allocation.py,
this report's own) run on those rows in memory. Only a leave that runs over the report's first or last
day still asks for its working days, as Frappe HR does.

Each method below names the query it stands for; the conditions are that query's, in the same order.
"""

from collections import defaultdict

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from hrms.hr.doctype.leave_application.leave_application import (
	get_number_of_leave_days,
	get_remaining_leaves,
)


def between(value, start, end) -> bool:
	"""SQL's BETWEEN: false when any side is NULL."""
	if value is None or start is None or end is None:
		return False
	return getdate(start) <= getdate(value) <= getdate(end)


def before(a, b) -> bool:
	return a is not None and b is not None and getdate(a) < getdate(b)


def on_or_before(a, b) -> bool:
	return a is not None and b is not None and getdate(a) <= getdate(b)


class LeaveLedger:
	def __init__(self, employees: list[str]):
		names = employees or [""]
		self.rows = defaultdict(list)  # (employee, leave type) -> ledger rows, oldest first
		for row in frappe.get_all(
			"Leave Ledger Entry",
			filters={"employee": ("in", names), "docstatus": 1},
			fields=[
				"employee",
				"leave_type",
				"from_date",
				"to_date",
				"leaves",
				"transaction_name",
				"transaction_type",
				"holiday_list",
				"is_carry_forward",
				"is_expired",
				"is_lwp",
			],
			order_by="creation asc",
		):
			row.from_date, row.to_date = getdate(row.from_date), getdate(row.to_date)
			self.rows[(row.employee, row.leave_type)].append(row)

		# allocations (any state: the ledger query joins them as they are) and adjustments, by name
		self.allocations = {
			row.name: row
			for row in frappe.get_all(
				"Leave Allocation",
				filters={"employee": ("in", names)},
				fields=["name", "from_date", "to_date", "employee", "leave_type", "docstatus"],
			)
		}
		self.adjustments = {
			row.name: row
			for row in frappe.get_all(
				"Leave Adjustment",
				filters={"employee": ("in", names)},
				fields=["name", "from_date", "to_date"],
			)
		}

	def entries(self, employee, leave_type):
		return self.rows.get((employee, leave_type), [])

	def pairs(self) -> dict[str, set[str]]:
		"""{leave type: employees with any ledger row of it}"""
		pairs = defaultdict(set)
		for employee, leave_type in self.rows:
			pairs[leave_type].add(employee)
		return pairs

	# --- this report's own sums -----------------------------------------------------------------

	def allocated(self, from_date, to_date, employee, leave_type) -> float:
		"""get_allocated_leaves"""
		return flt(
			sum(
				row.leaves
				for row in self.entries(employee, leave_type)
				if row.transaction_type in ("Leave Allocation", "Leave Adjustment")
				and between(row.from_date, from_date, to_date)
				and not row.is_expired
				and not row.is_carry_forward
			)
		)

	def expired(self, from_date, to_date, employee, leave_type) -> float:
		"""get_expired_leaves"""
		return abs(
			flt(
				sum(
					row.leaves
					for row in self.entries(employee, leave_type)
					if row.transaction_type == "Leave Allocation"
					and (
						between(row.from_date, from_date, to_date) or between(row.to_date, from_date, to_date)
					)
					and row.is_expired
				)
			)
		)

	def carried_forward(self, from_date, to_date, employee, leave_type) -> float:
		"""get_cf_leaves"""
		return flt(
			sum(
				row.leaves
				for row in self.entries(employee, leave_type)
				if row.transaction_type == "Leave Allocation"
				and between(row.from_date, from_date, to_date)
				and not row.is_expired
				and row.is_carry_forward
			)
		)

	def previous_allocation(self, from_date, leave_type, employee):
		"""leave_allocation.get_previous_allocation"""
		earlier = [
			row
			for row in self.allocations.values()
			if row.employee == employee
			and row.leave_type == leave_type
			and row.docstatus == 1
			and before(row.to_date, from_date)
		]
		return max(earlier, key=lambda row: getdate(row.to_date)) if earlier else None

	# --- leave_application.py ---------------------------------------------------------------------

	def leave_entries(self, employee, leave_type, from_date, to_date):
		"""get_leave_entries"""
		out = []
		for row in self.entries(employee, leave_type):
			if not (flt(row.leaves) < 0 or row.is_expired):
				continue
			if (
				between(row.from_date, from_date, to_date)
				or between(row.to_date, from_date, to_date)
				or (before(row.from_date, from_date) and before(to_date, row.to_date))
			):
				out.append(frappe._dict(row))  # a copy: get_leaves_for_period moves its dates
		return out

	def leaves_for_period(self, employee, leave_type, from_date, to_date, skip_expired_leaves=True) -> float:
		"""get_leaves_for_period"""
		leave_days = 0
		for entry in self.leave_entries(employee, leave_type, from_date, to_date):
			inclusive_period = entry.from_date >= getdate(from_date) and entry.to_date <= getdate(to_date)

			if inclusive_period and entry.transaction_type == "Leave Encashment":
				leave_days += entry.leaves
			elif (
				inclusive_period
				and entry.transaction_type == "Leave Allocation"
				and entry.is_expired
				and not skip_expired_leaves
			):
				leave_days += entry.leaves
			elif entry.transaction_type == "Leave Application":
				if inclusive_period:
					leave_days += entry.leaves
					continue
				if entry.from_date < getdate(from_date):
					entry.from_date = getdate(from_date)
				if entry.to_date > getdate(to_date):
					entry.to_date = getdate(to_date)
				half_day, half_day_date = 0, None
				if entry.leaves % 1:
					half_day = 1
					half_day_date = frappe.db.get_value(
						"Leave Application", entry.transaction_name, "half_day_date"
					)
				leave_days += (
					get_number_of_leave_days(
						employee,
						leave_type,
						entry.from_date,
						entry.to_date,
						half_day,
						half_day_date,
						holiday_list=entry.holiday_list,
					)
					* -1
				)
		return leave_days

	def allocation_records(self, employee, date, leave_type):
		"""get_leave_allocation_records, for one leave type"""
		date = getdate(date)
		chosen = []
		for row in self.entries(employee, leave_type):
			if not (
				on_or_before(row.from_date, date)
				and row.transaction_type in ("Leave Allocation", "Leave Adjustment")
				and not row.is_expired
				and not row.is_lwp
			):
				continue
			if not row.is_carry_forward:
				if not on_or_before(date, row.to_date):
					continue
			else:
				# the carried-forward days of the allocation (or adjustment) running on the date
				ranges = [
					doc
					for doc in (
						self.allocations.get(row.transaction_name),
						self.adjustments.get(row.transaction_name),
					)
					if doc
				]
				if not (
					any(between(row.to_date, doc.from_date, doc.to_date) for doc in ranges)
					and any(on_or_before(doc.from_date, date) for doc in ranges)
					and any(on_or_before(date, doc.to_date) for doc in ranges)
				):
					continue
			chosen.append(row)

		if not chosen:
			return frappe._dict()
		cf = sum(flt(row.leaves) for row in chosen if row.is_carry_forward)
		new = sum(flt(row.leaves) for row in chosen if not row.is_carry_forward)
		return frappe._dict(
			from_date=min(row.from_date for row in chosen),
			to_date=max(row.to_date for row in chosen),
			total_leaves_allocated=flt(cf) + flt(new),
			unused_leaves=cf,
			new_leaves_allocated=new,
			leave_type=leave_type,
			employee=employee,
		)

	def cf_expiry(self, employee, leave_type, to_date, from_date):
		"""get_allocation_expiry_for_cf_leaves"""
		for row in self.entries(employee, leave_type):
			if (
				row.is_carry_forward
				and row.transaction_type == "Leave Allocation"
				and between(row.to_date, from_date, to_date)
			):
				return row.to_date
		return ""

	def manually_expired(self, employee, leave_type, from_date, end_date):
		"""get_manually_expired_leaves: the first such row, as the query returns"""
		for row in self.entries(employee, leave_type):
			if (
				on_or_before(from_date, row.from_date)
				and before(row.to_date, end_date)
				and row.transaction_type == "Leave Allocation"
				and row.is_expired
				and not row.is_carry_forward
			):
				return row.leaves
		return 0.0

	def new_and_cf_taken(self, allocation, cf_expiry):
		"""get_new_and_cf_leaves_taken"""
		cf_taken = self.leaves_for_period(
			allocation.employee, allocation.leave_type, allocation.from_date, cf_expiry
		)
		new_taken = self.leaves_for_period(
			allocation.employee, allocation.leave_type, add_days(cf_expiry, 1), allocation.to_date
		)
		if abs(cf_taken) > allocation.unused_leaves:
			new_taken += -(abs(cf_taken) - allocation.unused_leaves)
			cf_taken = -allocation.unused_leaves
		return new_taken, cf_taken

	def balance_on(self, employee, leave_type, date, to_date=None, consider_all=False) -> float:
		"""get_leave_balance_on(employee, leave_type, date, to_date, consider_all_leaves_in_the_allocation_period):
		the balance the reports show. They list only people the user may see, so Frappe's per-person
		access check isn't repeated."""
		to_date = to_date or nowdate()
		allocation = self.allocation_records(employee, date, leave_type)
		end_date = allocation.to_date if (allocation and consider_all) else date
		cf_expiry = self.cf_expiry(employee, leave_type, to_date, allocation.from_date)
		leaves_taken = self.leaves_for_period(employee, leave_type, allocation.from_date, end_date)
		manually_expired = self.manually_expired(employee, leave_type, allocation.from_date, end_date)

		if cf_expiry and allocation.unused_leaves:
			# get_remaining_leaves asks get_new_and_cf_leaves_taken itself: give it the answer
			new_taken, cf_taken = self.new_and_cf_taken(allocation, cf_expiry)
			return remaining_with(
				allocation, leaves_taken, date, cf_expiry, manually_expired, new_taken, cf_taken
			)
		return get_remaining_leaves(allocation, leaves_taken, date, cf_expiry, manually_expired).get(
			"leave_balance"
		)


def remaining_with(allocation, leaves_taken, date, cf_expiry, manually_expired, new_taken, cf_taken) -> float:
	"""get_remaining_leaves' leave_balance when the allocation has carried-forward days."""
	if getdate(date) > getdate(cf_expiry):
		cf_leaves = 0
	else:
		cf_leaves = flt(allocation.unused_leaves) + flt(cf_taken)
	return (flt(allocation.new_leaves_allocated) + flt(new_taken)) + flt(cf_leaves) + flt(manually_expired)
