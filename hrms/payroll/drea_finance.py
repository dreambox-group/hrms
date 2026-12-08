# Copyright (c) 2026, Dreambox and contributors
# For license information, please see license.txt

"""Payroll to Drea Finance (Drea Finance's handbook HR-PAYROLL-LINK.md, reworked 27 Nov 2026).

When HR submits a Payroll Entry's salary slips, Drea Finance gets ONE message for the entry (one
company, one month):

- components: every pay code in the run, with the Drea Finance accounts it books to. The mapping
  lives only here, in Drea Finance Settings; Drea Finance keeps no salary settings of its own.
- rows: totals per company and division (headcount, amount per pay code, take-home pay). Drea
  Finance books these.
- people: one line per person (employee number, name, bank account, amounts, take-home), only
  for the bank transfer lists Directors and Admin download in Drea Finance. They add up to the
  rows. The owner approved sending them (27 Nov 2026); no Drea Finance screen shows a person.
  Nothing else about a person (NIK, NPWP, BPJS numbers, address) ever leaves this module, and
  Drea Finance refuses any field it does not list.

Where things live (owner, 25 Nov 2026: Drea Finance kept apart from HR): Drea Finance Settings
(hrms.drea_finance) holds the connection (address, API key, the send switch, Tests Only) and the
mappings Company -> legal entity code, Department -> Division, Salary Component -> pay code, and
pay code -> Drea Finance accounts. With the connection off, nothing here runs. The Payroll Entry
fields below are added by hrms.setup.

A send that cannot be built (a missing code, take-home that does not add up) is never guessed
at: it stops, and the reason is written on the Payroll Entry for HR to read.
"""

import hashlib
import json
import time

import requests

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate
from frappe.utils.password import get_decrypted_password

PATH = "/api/v2/integrations/payroll"
TIMEOUT = 30
RETRY_WAITS = (5, 20)  # after the first try: at most three tries, only on a network error or 5xx

# which codes a Salary Component of each type may carry
ALLOWED_KINDS = {
	"Earning": {"earning"},
	# a cut the company keeps (late penalty, unpaid leave) reduces the earning it is mapped to
	"Deduction": {"earning", "deduction"},
	"Employer Contribution": {"employer"},
}
TABLE_TYPE = {
	"earnings": "Earning",
	"deductions": "Deduction",
	"employer_contributions": "Employer Contribution",
}


class PayrollSendError(frappe.ValidationError):
	pass


# --- building the message -----------------------------------------------------------------------


def summarise(slips, lines_by_slip, company_code, division_code, components, codes, use_net_pay):
	"""The components, rows and people of the message, from plain data (kept apart from the database
	so it can be tested).

	slips: dicts with name, employee, employee_name, company, department, net_pay, rounded_total,
	    bank_name, bank_account_no, account_name.
	lines_by_slip: {slip name: [dicts with parentfield, salary_component, amount,
	    statistical_component, do_not_include_in_total]}.
	company_code / division_code: {company: LE code}, {department: DV code}.
	components: {component name: pay code or None}.
	codes: {pay code: {"name", "kind", "account", "owed_account"}}.
	Raises PayrollSendError listing every problem at once."""
	problems = []
	people = []
	for s in slips:
		company = company_code.get(s["company"])
		division = division_code.get(s["department"]) if s.get("department") else None
		if not company:
			problems.append(
				_("Company {0} has no legal entity code in Drea Finance Settings.").format(s["company"])
			)
		if not s.get("department"):
			problems.append(_("Salary Slip {0} has no department.").format(s["name"]))
		elif not division:
			problems.append(
				_("Department {0} has no division in Drea Finance Settings.").format(s["department"])
			)
		if not company or not division:
			continue
		amounts = person_amounts(s["name"], lines_by_slip.get(s["name"], []), components, codes, problems)
		take_home = round(flt(s["net_pay"] if use_net_pay else s["rounded_total"]))
		expected = sum(
			v * (1 if codes[k]["kind"] == "earning" else -1)
			for k, v in amounts.items()
			if codes[k]["kind"] != "employer"
		)
		if expected != take_home:
			problems.append(
				_(
					"Salary Slip {0} ({1}): take-home is {2} but the earnings less the deductions come to {3}. "
					"Check rounding (Round to the Nearest Integer on the components) and the mappings."
				).format(s["name"], s["employee"], take_home, expected)
			)
		if any(v < 0 for v in amounts.values()):
			problems.append(
				_("Salary Slip {0} ({1}): a pay code comes out below 0: {2}.").format(
					s["name"], s["employee"], ", ".join(f"{k} {v}" for k, v in amounts.items() if v < 0)
				)
			)
		people.append(person(s, company, division, amounts, take_home))

	if problems:
		raise PayrollSendError("\n".join(dict.fromkeys(problems)))
	if not people:
		raise PayrollSendError(_("No salary slips to send."))
	people.sort(key=lambda p: (p["company_code"], p["division_code"], p["employee_id"]))
	used = sorted({code for p in people for code in p["amounts"]})
	return {
		"components": [component(code, codes[code]) for code in used],
		"rows": rows_of(people),
		"people": people,
	}


def person_amounts(slip, lines, components, codes, problems) -> dict:
	"""{pay code: whole rupiah} for one slip; a cut mapped to an earning code is taken off it.

	A leader is paid prive, not salary: their late and absent cuts (mapped to SALARY) are taken off
	PRIVE when the slip pays PRIVE and no SALARY (owner, 7 Dec 2026)."""
	paid = {components.get(line["salary_component"]) for line in lines if line["parentfield"] == "earnings"}
	amounts = {}
	for line in lines:
		if (
			line.get("statistical_component")
			or line.get("do_not_include_in_total")
			or not flt(line["amount"])
		):
			continue
		code = components.get(line["salary_component"])
		if not code:
			if line["parentfield"] == "employer_contributions":
				continue  # not sent until HR maps it; take-home doesn't depend on it
			problems.append(
				_("Salary Component {0} has no pay code in Drea Finance Settings.").format(
					line["salary_component"]
				)
			)
			continue
		kind = (codes.get(code) or {}).get("kind")
		if not kind:
			problems.append(
				_("Pay code {0} (Salary Component {1}) has no accounts in Drea Finance Settings.").format(
					code, line["salary_component"]
				)
			)
			continue
		if kind not in ALLOWED_KINDS.get(TABLE_TYPE.get(line["parentfield"]), set()):
			problems.append(
				_("Salary Component {0} sits in {1} but its code {2} is a {3} code.").format(
					line["salary_component"], line["parentfield"], code, kind
				)
			)
			continue
		amount = round(flt(line["amount"]))
		if line["parentfield"] == "deductions" and kind == "earning":
			amount = -amount  # a cut the company keeps, e.g. the late penalty
			if code == "SALARY" and "SALARY" not in paid and "PRIVE" in paid:
				code = "PRIVE"
		amounts[code] = amounts.get(code, 0) + amount
	return {k: v for k, v in sorted(amounts.items()) if v}


def person(s, company, division, amounts, take_home) -> dict:
	"""One person's line. Bank details are left out when the person has no account (Drea Finance
	lists them to pay by hand). The account number stays text, so leading zeros are kept."""
	line = {
		"employee_id": s["employee"],
		"name": (s.get("employee_name") or s["employee"]).strip(),
		"company_code": company,
		"division_code": division,
	}
	account_number = str(s.get("bank_account_no") or "").strip()
	if account_number:
		line["account_number"] = account_number
		for field, value in (("bank", s.get("bank_name")), ("account_name", s.get("account_name"))):
			if value := (value or "").strip():
				line[field] = value
	line["amounts"] = amounts
	line["take_home"] = take_home
	return line


def component(code, spec) -> dict:
	"""A pay code as Drea Finance takes it: pay has only an account, a deduction only the account it is
	owed on, a company contribution both."""
	out = {"code": code, "name": spec.get("name") or code, "kind": spec["kind"]}
	if spec["kind"] in ("earning", "employer"):
		out["account"] = spec.get("account")
	if spec["kind"] in ("deduction", "employer"):
		out["owed_account"] = spec.get("owed_account")
	return out


def rows_of(people) -> list[dict]:
	"""The totals per company and division, from the people, so they always add up."""
	rows = {}
	for p in people:
		row = rows.setdefault(
			(p["company_code"], p["division_code"]),
			{
				"company_code": p["company_code"],
				"division_code": p["division_code"],
				"headcount": 0,
				"amounts": {},
				"take_home": 0,
			},
		)
		row["headcount"] += 1
		row["take_home"] += p["take_home"]
		for code, amount in p["amounts"].items():
			row["amounts"][code] = row["amounts"].get(code, 0) + amount
	for row in rows.values():
		row["amounts"] = dict(sorted(row["amounts"].items()))
	return sorted(rows.values(), key=lambda r: (r["company_code"], r["division_code"]))


def build_payload(pe) -> dict:
	slips = frappe.get_all(
		"Salary Slip",
		filters={"payroll_entry": pe.name, "docstatus": 1},
		fields=[
			"name",
			"employee",
			"employee_name",
			"company",
			"department",
			"net_pay",
			"rounded_total",
			"bank_name",
			"bank_account_no",
		],
	)
	if not slips:
		raise PayrollSendError(_("No submitted salary slips to send."))
	# the account holder's name is on the Employee only (hrms.setup: Bank Account Name)
	if frappe.get_meta("Employee").has_field("bank_account_name"):
		holders = dict(
			frappe.get_all(
				"Employee",
				filters={"name": ["in", [s.employee for s in slips]]},
				fields=["name", "bank_account_name"],
				as_list=True,
			)
		)
		for s in slips:
			s.account_name = holders.get(s.employee)
	lines = frappe.get_all(
		"Salary Detail",
		filters={"parenttype": "Salary Slip", "parent": ["in", [s.name for s in slips]]},
		fields=[
			"parent",
			"parentfield",
			"salary_component",
			"amount",
			"statistical_component",
			"do_not_include_in_total",
		],
	)
	lines_by_slip = {}
	for line in lines:
		lines_by_slip.setdefault(line.parent, []).append(line)
	from hrms.drea_finance.doctype.drea_finance_settings.drea_finance_settings import mappings

	maps = mappings()
	parts = summarise(
		slips,
		lines_by_slip,
		maps["companies"],
		maps["departments"],
		maps["pay_codes"],
		maps["codes"],
		use_net_pay=cint(frappe.db.get_single_value("Payroll Settings", "disable_rounded_total")),
	)
	# a pay period belongs to the month it ends in (19 Oct - 18 Nov is November's pay;
	# hrms.payroll.drea_pay_calendar). For a calendar month, start and end are the same month.
	end = getdate(pe.end_date)
	return {
		"month": f"{end.year}-{end.month:02d}",
		"kind": (pe.get("drea_finance_kind") or "Salary").lower(),
		"pay_date": str(getdate(pe.posting_date)),
		**parts,
	}


def figures_hash(payload: dict) -> str:
	"""Anything Drea Finance keeps: an amount, an account or a bank account changed is a new version."""
	figures = [
		payload["month"],
		payload["kind"],
		payload["pay_date"],
		payload.get("components"),
		payload["rows"],
		payload.get("people"),
	]
	return hashlib.sha256(json.dumps(figures, sort_keys=True).encode()).hexdigest()


def run_history(pe) -> tuple[str, int, str | None]:
	"""(run id, last version sent, its hash) for this entry and the entries it amends.

	The run id is the first entry's name, so an amended entry continues the same run. The Drea
	Finance fields are no_copy, so a duplicated (not amended) entry starts a run of its own."""
	chain = [pe.name]
	previous = pe.get("amended_from")
	while previous and previous not in chain:
		chain.append(previous)
		previous = frappe.db.get_value("Payroll Entry", previous, "amended_from")
	sent = frappe.get_all(
		"Payroll Entry",
		filters={"name": ["in", chain], "drea_finance_version": [">", 0]},
		fields=["drea_finance_version", "drea_finance_hash"],
		order_by="drea_finance_version desc",
		limit=1,
	)
	if sent:
		return chain[-1], cint(sent[0].drea_finance_version), sent[0].drea_finance_hash
	return chain[-1], 0, None


def next_version(last_version: int, last_hash: str | None, new_hash: str) -> int:
	"""The same figures keep their version (Finance answers 'unchanged'); new figures get the next."""
	if not last_version:
		return 1
	return last_version if last_hash == new_hash else last_version + 1


# --- sending ------------------------------------------------------------------------------------


def settings() -> dict:
	from hrms.drea_finance.doctype.drea_finance_settings.drea_finance_settings import is_enabled

	connected = is_enabled()
	conf = frappe.get_cached_doc("Drea Finance Settings") if connected else frappe._dict()
	return {
		"connected": connected,
		"url": (conf.get("url") or "").strip().rstrip("/"),
		"key": get_decrypted_password(
			"Drea Finance Settings", "Drea Finance Settings", "api_key", raise_exception=False
		)
		if connected
		else None,
		"enabled": connected and cint(conf.get("send_payroll")),
		"test_only": cint(conf.get("test_only")),
	}


def no_answer() -> str:
	"""What HR reads when Drea Finance is down or answers with a server error (owner, 7 Dec 2026)."""
	return _("Drea Finance didn't answer. Nothing was sent; try again later.")


def post(url: str, key: str, payload: dict):
	"""POST with at most three tries; retries only a network error or a 5xx (a 4xx needs a person)."""
	waits = list(RETRY_WAITS)
	while True:
		try:
			response = requests.post(
				url + PATH,
				json=payload,
				headers={"X-API-Key": key, "Accept": "application/json"},
				timeout=TIMEOUT,
			)
			if response.status_code < 500 or not waits:
				return response
		except requests.RequestException:
			if not waits:
				raise
		time.sleep(waits.pop(0))


def describe(response) -> tuple[dict, str]:
	try:
		body = response.json()
	except ValueError:
		body = {}
	message = body.get("message") or body.get("error") or (response.text or "")[:300]
	if body.get("problems"):
		message += "\n" + "\n".join(f"- {p}" for p in body["problems"])
	return body, message


def send(payroll_entry: str, test: bool = False, automatic: bool = False) -> dict:
	"""Build and send one Payroll Entry. Writes the outcome on the entry and returns it."""
	pe = frappe.get_doc("Payroll Entry", payroll_entry)
	conf = settings()
	if automatic and not conf["enabled"]:
		return {"status": "off"}
	stamp = frappe.utils.now_datetime().strftime("%d-%m-%Y %H:%M")

	def note(text):
		pe.db_set("drea_finance_status", f"{stamp}: {text}", update_modified=False)

	if not conf["url"] or not conf["key"]:
		note(_("Not sent: Drea Finance's URL or key is missing in Drea Finance Settings."))
		raise PayrollSendError(_("Drea Finance's URL or key is missing in Drea Finance Settings."))
	try:
		payload = build_payload(pe)
	except PayrollSendError as e:
		note(_("Not sent: {0}").format(e))
		raise

	new_hash = figures_hash(payload)
	run_id, last_version, last_hash = run_history(pe)
	version = next_version(last_version, last_hash, new_hash)
	dry_run = bool(test or conf["test_only"])
	payload = {"hr_run_id": run_id, "version": version, "dry_run": dry_run, **payload}

	try:
		response = post(conf["url"], conf["key"], payload)
		if response.status_code == 409 and not dry_run:
			# Drea Finance already has this version with other figures: a send it saved before HR
			# heard back (a timeout). Its handbook says to send the figures as the next version; once.
			version += 1
			payload = {**payload, "version": version}
			response = post(conf["url"], conf["key"], payload)
	except requests.RequestException:
		note(no_answer() + " " + _("(tried three times)"))
		frappe.log_error(
			"Drea Finance payroll: unreachable", reference_doctype="Payroll Entry", reference_name=pe.name
		)
		raise PayrollSendError(no_answer())

	body, message = describe(response)
	if response.status_code >= 500:
		# Drea Finance's own error page means nothing to HR; the details go to the Error Log below
		server_message, message = message, no_answer()
	label = _("Test") if dry_run else _("Version {0}").format(version)
	if response.ok and not dry_run:
		pe.db_set(
			{"drea_finance_run_id": run_id, "drea_finance_version": version, "drea_finance_hash": new_hash},
			update_modified=False,
		)
	if response.ok:
		totals = (body.get("summary") or {}).get("totals") or {}
		extra = ""
		if totals:
			extra = _(" ({0} people, take-home {1}").format(totals.get("people"), totals.get("take_home"))
			if totals.get("prive"):
				extra += _(", of which prive {0}").format(totals["prive"])
			extra += ")"
		note(f"{label}: {body.get('status') or response.status_code}. {message}{extra}")
	elif response.status_code >= 500:
		note(f"{label}: {message}")
		frappe.log_error(
			"Drea Finance payroll: server error",
			f"{response.status_code}: {server_message}",
			reference_doctype="Payroll Entry",
			reference_name=pe.name,
		)
	else:
		note(_("{0} refused ({1}): {2}").format(label, response.status_code, message))
	return {
		"ok": response.ok,
		"status_code": response.status_code,
		"status": body.get("status"),
		"message": message,
		"dry_run": dry_run,
		"version": version,
	}


def send_in_background(payroll_entry: str):
	"""Queued after a Payroll Entry's slips are submitted; a failure is written on the entry, never raised
	into the submission."""
	try:
		send(payroll_entry, automatic=True)
		frappe.db.commit()  # nosemgrep: the outcome is the job's whole result
	except PayrollSendError:
		frappe.db.commit()  # nosemgrep: keep the note written on the entry
	except Exception:
		frappe.db.rollback()
		frappe.log_error(
			"Drea Finance payroll: send failed",
			reference_doctype="Payroll Entry",
			reference_name=payroll_entry,
		)


def queue_after_submission(payroll_entry: str):
	"""Called from submit_salary_slips_for_employees once the slips are submitted."""
	if not settings()["enabled"]:
		return
	frappe.enqueue(
		"hrms.payroll.drea_finance.send_in_background",
		payroll_entry=payroll_entry,
		queue="default",
		enqueue_after_commit=True,
		job_id=f"drea_finance_payroll::{payroll_entry}",
		deduplicate=True,
	)


@frappe.whitelist()
def send_to_drea_finance(payroll_entry: str, test: int = 0):
	"""The 'Drea Finance' buttons on a submitted Payroll Entry."""
	frappe.only_for(("HR Manager", "HR User", "System Manager"))
	pe = frappe.get_doc("Payroll Entry", payroll_entry)
	pe.check_permission("read")
	if pe.docstatus != 1 or not pe.salary_slips_submitted:
		frappe.throw(_("Submit the salary slips first."))
	conf = settings()
	if not conf["connected"]:
		frappe.throw(_("Drea HR is not connected to Drea Finance (Drea Finance Settings)."))
	if not cint(test) and not conf["enabled"]:
		frappe.throw(
			_("Sending payroll to Drea Finance is off. Turn it on in Drea Finance Settings, or use Test.")
		)
	try:
		return send(payroll_entry, test=bool(cint(test)))
	except PayrollSendError as e:
		frappe.db.commit()  # nosemgrep: keep the note on the entry for HR to read
		frappe.throw(str(e), title=_("Not sent to Drea Finance"))
