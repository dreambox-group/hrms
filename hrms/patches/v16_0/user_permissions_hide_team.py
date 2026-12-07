import frappe
from frappe.share import add_docshare


def execute():
	"""Every User Permission on Employee opens that one employee only (UAT, 7 Dec 2026).

	Until now they also opened everyone below the person in Reports To (base salaries, attendance, leave,
	check-ins). Supervisors also read their team's leave requests that way, so the requests are now
	shared with their approvers, as new ones are when they are saved
	(LeaveApplication.share_with_approvers).
	"""
	names = frappe.get_all("User Permission", filters={"allow": "Employee", "hide_descendants": 0}, pluck="name")
	for name in names:
		# set directly: a permission whose employee is gone would fail a save's link check
		frappe.db.set_value("User Permission", name, "hide_descendants", 1, update_modified=False)
	frappe.cache.delete_value("user_permissions")
	share_leave_with_approvers()


def share_leave_with_approvers() -> int:
	"""Share each leave request that is not cancelled with its approvers who can't read it. Returns the
	shares made."""
	approvers = {}
	for row in frappe.get_all(
		"Leave Application Approver",
		filters={"parenttype": "Leave Application"},
		fields=["parent", "approver"],
	):
		approvers.setdefault(row.parent, set()).add(row.approver)
	made = 0
	for application in frappe.get_all(
		"Leave Application", filters={"docstatus": ("<", 2)}, fields=["name", "leave_approver"]
	):
		users = approvers.get(application.name, set()) | {application.leave_approver}
		users.discard(None)
		if not users:
			continue
		doc = frappe.get_doc("Leave Application", application.name)
		for user in users:
			if not frappe.db.exists("User", user) or frappe.has_permission(doc=doc, ptype="read", user=user):
				continue
			add_docshare(doc.doctype, doc.name, user, flags={"ignore_share_permission": True})
			made += 1
	return made
