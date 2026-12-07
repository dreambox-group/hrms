# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt
"""A User Permission on Employee opens that one employee only (UAT, 7 Dec 2026).

Employee is a tree on Reports To, and Frappe lets a User Permission on a tree also open every record
below it unless "Hide Descendants" is ticked. Unticked, anyone with people reporting to them could read
those people's Salary Structure Assignments (base salary), attendance, leave requests and check-ins
through the API. Supervisors reach their team through Drea One's own team screens and through the
requests shared with them as approvers, so the permission never needs to open more than the person.
"""


def open_one_employee_only(doc, method=None):
	if doc.allow == "Employee":
		doc.hide_descendants = 1
