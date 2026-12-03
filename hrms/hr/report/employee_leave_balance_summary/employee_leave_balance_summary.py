# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt


import frappe
from frappe import _
from frappe.utils import cint, flt

from hrms.hr.report.employee_leave_balance.ledger import LeaveLedger


def execute(filters=None):
	LeaveType = frappe.qb.DocType("Leave Type")
	leave_types = (
		frappe.qb.from_(LeaveType).select(LeaveType.name).orderby(LeaveType.name, order=frappe.qb.asc)
	).run(pluck="name")

	columns = get_columns(leave_types)
	data = get_data(filters, leave_types)

	return columns, data


def get_columns(leave_types):
	columns = [
		_("Employee") + ":Link/Employee:150",
		_("Employee Name") + "::200",
		_("Department") + ":Link/Department:150",
	]

	for leave_type in leave_types:
		columns.append(_(leave_type) + ":Float:160")

	return columns


def get_conditions(filters):
	conditions = {
		"company": filters.company,
	}
	if filters.get("employee_status"):
		conditions.update({"status": filters.get("employee_status")})
	if filters.get("department"):
		conditions.update({"department": filters.get("department")})
	if filters.get("employee"):
		conditions.update({"employee": filters.get("employee")})

	return conditions


def get_data(filters, leave_types):
	conditions = get_conditions(filters)

	active_employees = frappe.get_list(
		"Employee",
		filters=conditions,
		fields=["name", "employee_name", "department", "user_id"],
	)

	# Drea (3 Dec 2026): everyone's leave ledger is read once and worked out in memory, as the Employee
	# Leave Balance report does (ledger.py). get_leave_details asked ~13 queries per person, ~20 ms each
	# on production. Each figure is get_leave_details' remaining_leaves: the balance on the date, counting
	# all leave taken up to the allocation's end.
	ledger = LeaveLedger([employee.name for employee in active_employees])
	precision = cint(frappe.db.get_single_value("System Settings", "float_precision")) or 2

	data = []
	for employee in active_employees:
		row = [employee.name, employee.employee_name, employee.department]
		for leave_type in leave_types:
			remaining = 0
			allocation = ledger.allocation_records(employee.name, filters.date, leave_type)
			if allocation:
				# opening balance
				remaining = flt(
					ledger.balance_on(
						employee.name, leave_type, filters.date, to_date=allocation.to_date, consider_all=True
					),
					precision,
				)

			row += [remaining]

		data.append(row)

	return data
