# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Data for the one-page "Drea Salary Slip" print format.

Earnings are shown at their full amount, and the pay lost to absent days and leave without
pay is shown as a deduction instead, so the slip reads as earnings - deductions = net pay.
Late days, absent days and unpaid leave are always listed, with the days and the amount, whether
the cut comes from earnings that depend on payment days or from the Late Penalty and Unpaid
Leave components (owner, 27 Nov 2026).

What the company pays on top (the slip's Employer Contributions: BPJS and PPh 21; owner, 27 Nov
2026) is in its own box under Net Pay, never in Earnings or Deductions: it is not taken from pay
(owner, 3 Dec 2026). Components at 0 are listed with the amount left blank.

No bank account on the slip (owner, 3 Dec 2026). The pay period's dates and the pay date are.
"""

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate


def get_salary_slip_print_data(doc) -> dict:
	earnings, lost = [], 0.0
	for row in counted(doc.earnings):
		amount = flt(row.amount)
		if row.depends_on_payment_days:
			full = flt(row.default_amount) + flt(row.additional_amount)
			if full > amount:
				lost += full - amount
				amount = full
		earnings.append(line(row.salary_component, amount))

	deductions = []
	attendance = attendance_deductions(doc, flt(lost, 0))
	unpaid = 0.0
	formulas = component_formulas(doc)
	for row in counted(doc.deductions):
		formula = row.get("formula") or formulas.get(row.salary_component) or ""
		if "late_entry_days" in formula:
			attendance[0]["amount"] += flt(row.amount)
		elif "absent_days" in formula or "leave_without_pay" in formula:
			unpaid += flt(row.amount)
		else:
			deductions.append(line(row.salary_component, row.amount))
	add_unpaid_cut(attendance, doc, unpaid)
	if flt(doc.get("total_loan_repayment")):
		deductions.append(line(_("Loan Repayment"), doc.total_loan_repayment))
	deductions += attendance

	company_paid = [
		line(row.salary_component, row.amount) for row in counted(doc.get("employer_contributions"))
	]

	rounded = not frappe.db.get_single_value("Payroll Settings", "disable_rounded_total")
	return {
		"company": get_company_info(doc.company),
		"employer": doc.company,
		"period": formatdate(doc.end_date or doc.posting_date, "MMMM yyyy"),
		"period_dates": period_dates(doc.start_date, doc.end_date),
		"pay_date": formatdate(doc.posting_date, "d MMM yyyy"),
		"department": strip_abbr(doc.department, doc.company),
		"earnings": earnings,
		"deductions": deductions,
		"total_earnings": sum(r["amount"] for r in earnings),
		"total_deductions": sum(r["amount"] for r in deductions),
		"net_pay": flt(doc.rounded_total if rounded and doc.rounded_total else doc.net_pay),
		"company_paid": company_paid,
		"total_company_paid": sum(r["amount"] for r in company_paid),
	}


def component_formulas(doc) -> dict:
	"""Each deduction's formula. A slip's lines don't keep it (only the structure's do), so the late and
	unpaid cuts were printed twice: as their own lines and as Rp 0 day rows (UAT P8, 7 Dec 2026)."""
	components = list({row.salary_component for row in doc.get("deductions") or [] if not row.get("formula")})
	if not components:
		return {}

	formulas = {}
	if doc.get("salary_structure"):
		for row in frappe.get_all(
			"Salary Detail",
			filters={
				"parenttype": "Salary Structure",
				"parent": doc.salary_structure,
				"salary_component": ("in", components),
			},
			fields=["salary_component", "formula"],
		):
			if row.formula:
				formulas[row.salary_component] = row.formula
	for row in frappe.get_all(
		"Salary Component", filters={"name": ("in", components)}, fields=["name", "formula"]
	):
		if row.formula:
			formulas.setdefault(row.name, row.formula)
	return formulas


def add_unpaid_cut(attendance, doc, amount):
	"""The Unpaid Leave component takes a day's pay for each absent day and day of leave without
	pay; split it over the Absent Days and Unpaid Leave rows by their days, in whole rupiah."""
	if not amount:
		return
	absent, lwp = flt(doc.absent_days), flt(doc.leave_without_pay)
	absent_amount = flt(amount * absent / (absent + lwp), 0) if absent + lwp else 0
	attendance[1]["amount"] += absent_amount
	attendance[2]["amount"] += amount - absent_amount


def period_dates(start, end) -> str:
	"""19 Oct - 18 Nov 2026; 19 Dec 2026 - 18 Jan 2027 across a year."""
	if not (start and end):
		return ""
	start, end = getdate(start), getdate(end)
	first = formatdate(start, "d MMM" if start.year == end.year else "d MMM yyyy")
	return f"{first} \u2013 {formatdate(end, 'd MMM yyyy')}"


def line(component, amount) -> dict:
	return {"label": _(component), "detail": "", "amount": flt(amount), "blank_if_zero": True}


def counted(rows):
	return [row for row in rows or [] if not row.statistical_component and not row.do_not_include_in_total]


def attendance_deductions(doc, lost) -> list[dict]:
	"""Late days, absent days and unpaid leave, in that order, always shown with an amount.

	In whole rupiah, rounded so the rows add up to the pay lost."""
	absent, lwp = flt(doc.absent_days), flt(doc.leave_without_pay)
	# days off the pay for any reason, e.g. joining mid-period, not only absence and unpaid leave
	days_off = max(flt(doc.total_working_days) - flt(doc.payment_days), absent + lwp)
	per_day = lost / days_off if days_off else 0
	absent_amount = flt(per_day * absent, 0)
	lwp_amount = flt(per_day * (absent + lwp), 0) - absent_amount
	rows = [
		{"label": _("Late Days"), "detail": days(doc.late_entry_days), "amount": 0.0},
		{"label": _("Absent Days"), "detail": days(absent), "amount": absent_amount},
		{"label": _("Unpaid Leave"), "detail": days(lwp), "amount": lwp_amount},
	]
	other = lost - absent_amount - lwp_amount
	if other > 0:
		rows.append(
			{
				"label": _("Days Not Paid"),
				"detail": _("before joining or after leaving"),
				"amount": other,
			}
		)
	return rows


def days(value) -> str:
	value = flt(value)
	shown = int(value) if value == int(value) else value
	return _("{0} day").format(shown) if value == 1 else _("{0} days").format(shown)


def strip_abbr(name, company):
	abbr = frappe.get_cached_value("Company", company, "abbr") if company else None
	if name and abbr and name.endswith(f" - {abbr}"):
		return name[: -len(abbr) - 3]
	return name


DEFAULT_LOGO = "/assets/hrms/images/drea-hris-logo.png"


def get_company_info(company) -> dict:
	"""Every CV's slip carries the group's name, logo, address and contacts (Dreambox)."""
	if not company or not frappe.db.exists("Company", company):
		return {"name": company, "logo": DEFAULT_LOGO}
	group = get_group_company(company)
	c = frappe.get_cached_doc("Company", group)
	address = get_company_address(group) or get_company_address(company)
	lines = []
	if address:
		state = address.state if address.state != address.city else None
		lines = [address.address_line1, address.address_line2, address.city]
		lines.append(" ".join(filter(None, [state, address.pincode])))
	return {
		"name": c.company_name,
		"logo": c.company_logo or DEFAULT_LOGO,
		"address": [line for line in lines if line],
		"phone": (address and address.phone) or c.phone_no,
		"email": (address and address.email_id) or c.email,
		"website": c.website,
	}


def get_group_company(company):
	"""The top of the company tree, e.g. Dreambox for CV Dreambox Denalo International."""
	seen = {company}
	while parent := frappe.get_cached_value("Company", company, "parent_company"):
		if parent in seen:
			break
		seen.add(parent)
		company = parent
	return company


def get_company_address(company):
	links = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Company", "link_name": company, "parenttype": "Address"},
		pluck="parent",
	)
	if not links:
		return None
	name = frappe.db.get_value(
		"Address",
		{"name": ["in", links], "disabled": 0},
		"name",
		order_by="is_your_company_address desc, is_primary_address desc",
	)
	return frappe.get_cached_doc("Address", name) if name else None
