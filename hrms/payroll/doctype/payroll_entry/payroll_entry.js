// Copyright (c) 2017, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

var in_progress = false;

frappe.provide("erpnext.accounts.dimensions");

// Drea (owner's UAT, 8 Dec 2026): the employee table's Slip column shows "Open" instead of the slip's long
// name; it still opens the slip
frappe.form.link_formatters["Salary Slip"] = function (value, doc) {
	return doc && doc.doctype === "Payroll Employee Detail" && value ? __("Open") : value;
};

// Drea (owner's UAT, 8 Dec 2026): Late, Absent and Unpaid Leave are links to the attendance or leave
// behind them (drea_open_days); 0 stays plain
const drea_day_formatter = (kind) => (value, df, options) => {
	const days = flt(value);
	const text = format_number(days, null, days % 1 ? 1 : 0);
	if (!days || (options && (options.for_print || options.only_value))) {
		return frappe.form.formatters._right(value == null ? "" : text, options);
	}
	return frappe.form.formatters._right(
		`<a class="drea-day-link" data-kind="${kind}" title="${__("Show the records behind it")}">${text}</a>`,
		options,
	);
};
frappe.ui.form.on("Payroll Entry", {
	setup() {
		[
			["late_days", "late"],
			["absent_days", "absent"],
			["unpaid_days", "unpaid"],
		].forEach(([fieldname, kind]) => {
			const df = frappe.meta.get_docfield("Payroll Employee Detail", fieldname);
			if (df) df.formatter = drea_day_formatter(kind);
		});
	},
});

frappe.ui.form.on("Payroll Entry", {
	onload: function (frm) {
		frm.ignore_doctypes_on_cancel_all = ["Salary Slip", "Journal Entry"];

		if (!frm.doc.posting_date) {
			frm.doc.posting_date = frappe.datetime.nowdate();
		}
		frm.toggle_reqd(["payroll_frequency"], !frm.doc.salary_slip_based_on_timesheet);

		erpnext.accounts.dimensions.setup_dimension_filters(frm, frm.doctype);
		// Drea: a new entry starts as a monthly run for the pay calendar's month; with the company set,
		// the people are filled in by themselves (drea_fill_employees)
		if (frm.is_new()) {
			if (!frm.doc.payroll_frequency) frm.set_value("payroll_frequency", "Monthly");
			// the whole company: no remembered department, branch, designation or grade narrows it
			["department", "branch", "designation", "grade"].forEach((fieldname) => {
				if (frm.doc[fieldname]) frm.doc[fieldname] = null;
			});
			if (frm.doc.company && !frm.doc.payroll_payable_account) {
				frm.trigger("set_payable_account_and_currency");
			}
		}
		frm.events.department_filters(frm);
		frm.events.payroll_payable_account_filters(frm);

		frappe.realtime.off("completed_overtime_slip_creation");
		frappe.realtime.on("completed_overtime_slip_creation", function () {
			frm.reload_doc();
		});

		frappe.realtime.off("completed_overtime_slip_submission");
		frappe.realtime.on("completed_overtime_slip_submission", function () {
			frm.reload_doc();
		});

		// Drea: the background estimate of each person's Net Pay is ready
		frappe.realtime.off("drea_net_pay_estimated");
		frappe.realtime.on("drea_net_pay_estimated", (data) => {
			if (data?.payroll_entry === frm.doc.name && !frm.is_dirty()) frm.reload_doc();
		});

		frappe.realtime.off("completed_salary_slip_creation");
		frappe.realtime.on("completed_salary_slip_creation", function () {
			frm.reload_doc();
		});

		frappe.realtime.off("completed_salary_slip_submission");
		frappe.realtime.on("completed_salary_slip_submission", function () {
			frm.reload_doc();
		});
	},

	department_filters: function (frm) {
		frm.set_query("department", function () {
			return {
				filters: {
					company: frm.doc.company,
				},
			};
		});
	},

	payroll_payable_account_filters: function (frm) {
		frm.set_query("payroll_payable_account", function () {
			return {
				filters: {
					company: frm.doc.company,
					root_type: "Liability",
					is_group: 0,
				},
			};
		});
	},

	refresh: (frm) => {
		if (frm.doc.status === "Queued") frm.page.btn_secondary.hide();
		frm.events.drea_layout(frm);

		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			frm.page.clear_primary_action();
			// Drea: the list fills itself; this refreshes it after an assignment was added
			frm.add_custom_button(__("Get Employees"), function () {
				frm.events.get_employee_details(frm);
			}).toggleClass("btn-primary", !(frm.doc.employees || []).length);
		}

		if (
			(frm.doc.employees || []).length &&
			!frappe.model.has_workflow(frm.doctype) &&
			!cint(frm.doc.salary_slips_created) &&
			frm.doc.docstatus != 2
		) {
			if (frm.doc.docstatus == 0 && !frm.is_new()) {
				frm.page.clear_primary_action();
				if (frm.doc.overtime_step === "Create") {
					frm.add_custom_button(__("Create Overtime Slips"), () => {
						frm.call({
							doc: frm.doc,
							method: "create_overtime_slips",
						});
					});
				} else if (frm.doc.overtime_step === "Submit") {
					frm.add_custom_button(__("Submit Overtime Slips"), () => {
						frm.call({
							doc: frm.doc,
							method: "submit_overtime_slips",
						});
					});
				} else {
					frm.page.set_primary_action(__("Create Salary Slips"), () => {
						frm.save("Submit").then(() => {
							frm.page.clear_primary_action();
							frm.refresh();
						});
					});
				}
			}
		}

		if (frm.doc.docstatus == 1) {
			if (frm.custom_buttons) frm.clear_custom_buttons();
			frm.events.add_context_buttons(frm);
		}
		// the payroll tutorial (public/js/hr_tours.js), after the buttons above are rebuilt
		if (window.hrms_payroll_tour) window.hrms_payroll_tour.add_button(frm);

		// Drea: after Create Salary Slips the entry says Submitted, but the slips are still drafts (owner's
		// UAT, 8 Dec 2026: the list's Submit then answered only "Cannot submit")
		if (
			frm.doc.docstatus === 1 &&
			cint(frm.doc.salary_slips_created) &&
			!cint(frm.doc.salary_slips_submitted) &&
			!frm.doc.__onload?.submitted_ss &&
			!["Queued", "Failed"].includes(frm.doc.status)
		) {
			frm.dashboard.set_headline(
				frappe.boot.drea_finance_enabled
					? __(
							"The salary slips are made, as drafts. Check them in the table below, then press <b>Submit Salary Slip</b>: it submits every slip at once and sends the payroll to Drea Finance. A slip submitted on its own page is not sent.",
					  )
					: __(
							"The salary slips are made, as drafts. Check them in the table below, then press <b>Submit Salary Slip</b>: it submits every slip at once.",
					  ),
				"orange",
			);
		}

		if (frm.doc.status == "Failed" && frm.doc.error_message) {
			const issue = `<a id="jump_to_error" style="text-decoration: underline;">issue</a>`;
			let process = cint(frm.doc.salary_slips_created) ? "submission" : "creation";

			frm.dashboard.set_headline(
				__("Salary Slip {0} failed. You can resolve the {1} and retry {0}.", [
					process,
					issue,
				]),
			);

			$("#jump_to_error").on("click", (e) => {
				e.preventDefault();
				frm.scroll_to_field("error_message");
			});
		}
	},

	// Drea (owner's review, 1 Dec 2026): one run per company per month, so HR only picks the company and
	// checks the month. Filters and options Drea doesn't use are hidden, and the list of people can't be
	// typed in: it is everyone with a salary structure assignment for the month.
	drea_layout: function (frm) {
		[
			"branch",
			"department",
			"designation",
			"grade",
			"salary_slip_based_on_timesheet",
			"deduct_tax_for_unsubmitted_tax_exemption_proof",
			"validate_attendance",
			"project",
		].forEach((fieldname) => {
			if (!frm.doc[fieldname]) frm.set_df_property(fieldname, "hidden", 1);
		});

		const grid = frm.fields_dict.employees.grid;
		// the read-only table opens the row editor on any click; Open (Slip column) opens the slip instead
		const table = grid.wrapper && grid.wrapper[0];
		if (table && !table.dataset.dreaSlipLinks) {
			table.dataset.dreaSlipLinks = 1;
			table.addEventListener(
				"click",
				(e) => {
					const a =
						e.target.closest &&
						e.target.closest('a[data-doctype="Salary Slip"], a.drea-day-link');
					if (!a || !a.closest(".grid-body")) return;
					e.stopPropagation();
					e.preventDefault();
					if (a.classList.contains("drea-day-link")) {
						const name = a.closest(".grid-row")?.dataset.name;
						const row = (frm.doc.employees || []).find((r) => r.name === name);
						if (row) frm.events.drea_open_days(frm, row, a.dataset.kind);
					} else if (e.metaKey || e.ctrlKey) window.open(a.href, "_blank");
					else frappe.set_route("Form", "Salary Slip", a.dataset.name);
				},
				true,
			);
		}
		frm.set_df_property("employees", "cannot_add_rows", 1);
		grid.update_docfield_property("is_salary_withheld", "hidden", 1);
		grid.update_docfield_property("employee", "read_only", 1);
		// before the slips are made, Net Pay is an estimate worked out in the background (estimate_net_pay)
		const rows = frm.doc.employees || [];
		let description = "";
		if (!cint(frm.doc.salary_slips_created) && rows.length) {
			const waiting = rows.filter((row) => !row.net_pay).length;
			const total = rows.reduce((sum, row) => sum + flt(row.net_pay), 0);
			description = __("Everyone with a salary structure assignment for the month.") + " ";
			description += waiting
				? __(
						"Working out each person's Net Pay ({0} to go, about a second each); the list updates by itself.",
						[waiting],
				  )
				: __(
						"Net Pay as of now, worked out like the salary slips: total {0}. It changes only if something changes before the slips are made (Additional Salary, attendance, leave).",
						[format_currency(total, frm.doc.currency)],
				  );
		}
		frm.set_df_property("employees", "description", description);
		grid.refresh();
		frm.events.drea_department_totals(frm);
	},

	// Drea (owner's UAT, 8 Dec 2026): a Late, Absent or Unpaid number opens the records the slip counted,
	// for this person and this pay period (get_counted_records)
	drea_open_days: async function (frm, row, kind) {
		const found = await frappe.xcall(
			"hrms.payroll.doctype.payroll_entry.payroll_entry.get_counted_records",
			{ payroll_entry: frm.doc.name, employee: row.employee, kind },
		);
		if (!found.names.length) {
			// the slip's figure is from when it was made; the records changed since
			return frappe.msgprint(
				__(
					"No records found now. They changed after this figure was worked out: open the slip and save it to count again.",
				),
			);
		}
		frappe.route_options = { name: ["in", found.names] };
		frappe.set_route("List", found.doctype);
	},

	// Drea (owner's UAT, 8 Dec 2026): HR sends each department leader their department's pay. The box
	// under the table adds up each department; a click shows only that department in the table, ready
	// for a screenshot.
	drea_department_totals: function (frm) {
		const field = frm.fields_dict.department_totals;
		if (!field) return;
		const rows = frm.doc.employees || [];
		frm.toggle_display("department_totals", !frm.is_new() && rows.length > 0);
		if (frm.is_new() || !rows.length) return field.$wrapper.empty();

		if (frm._drea_abbr === undefined && frm.doc.company) {
			frm._drea_abbr = null;
			frappe.db.get_value("Company", frm.doc.company, "abbr").then((r) => {
				frm._drea_abbr = r.message?.abbr || "";
				frm.events.drea_department_totals(frm);
			});
		}
		const suffix = frm._drea_abbr ? ` - ${frm._drea_abbr}` : null;
		const label = (department) => {
			if (!department) return __("No department");
			return suffix && department.endsWith(suffix)
				? department.slice(0, -suffix.length)
				: department;
		};

		// before the slips: people whose estimate isn't ready yet; after: people without a slip
		const made = cint(frm.doc.salary_slips_created);
		const missing = (row) => (made ? !row.salary_slip : !row.net_pay);
		const missing_label = made ? __("{0} without a slip") : __("{0} to go");
		const groups = new Map();
		const add = (key, row) => {
			const g = groups.get(key) || {
				people: 0,
				late: 0,
				absent: 0,
				unpaid: 0,
				pay: 0,
				waiting: 0,
			};
			g.people += 1;
			g.late += cint(row.late_days);
			g.absent += flt(row.absent_days);
			g.unpaid += flt(row.unpaid_days);
			g.pay += flt(row.net_pay);
			if (missing(row)) g.waiting += 1;
			groups.set(key, g);
		};
		rows.forEach((row) => add(row.department || "", row));
		const total = { people: 0, late: 0, absent: 0, unpaid: 0, pay: 0, waiting: 0 };
		groups.forEach((g) => Object.keys(total).forEach((k) => (total[k] += g[k])));

		const grid = frm.fields_dict.employees.grid;
		const shown = grid.filter?.department?.value ?? null;
		const money = (value) => format_currency(value, frm.doc.currency, 0);
		const days = (value) => (value ? format_number(value, null, value % 1 ? 1 : 0) : "–");
		const keys = [...groups.keys()].sort((a, b) => label(a).localeCompare(label(b)));
		const line = (key, g, is_total) => `
			<tr class="${is_total ? "drea-dept-total" : "drea-dept-row"}${!is_total && key === shown ? " drea-dept-shown" : ""}"
				${!is_total && key ? `data-department="${frappe.utils.escape_html(key)}"` : ""}>
				<td>${is_total ? __("All departments") : frappe.utils.escape_html(label(key))}</td>
				<td class="text-right">${g.people}</td>
				<td class="text-right">${days(g.late)}</td>
				<td class="text-right">${days(g.absent)}</td>
				<td class="text-right">${days(g.unpaid)}</td>
				<td class="text-right">${money(g.pay)}${g.waiting ? ` <span class="text-muted">(${missing_label.replace("{0}", g.waiting)})</span>` : ""}</td>
			</tr>`;

		field.$wrapper.html(`
			<div class="drea-dept-totals">
				<div class="drea-dept-head">
					<span class="drea-dept-title">${__("Department totals")}</span>
					<span class="text-muted small">${
						shown !== null
							? __("The table shows {0} only.", [frappe.utils.escape_html(label(shown))]) +
							  ` <a class="drea-dept-all">${__("Show everyone")}</a>`
							: __("Click a department to show only its people in the table.")
					}</span>
				</div>
				<table class="table table-sm table-hover">
					<thead><tr>
						<th>${__("Department")}</th>
						<th class="text-right">${__("People")}</th>
						<th class="text-right">${__("Late")}</th>
						<th class="text-right">${__("Absent")}</th>
						<th class="text-right">${__("Unpaid")}</th>
						<th class="text-right">${__("Take-home")}</th>
					</tr></thead>
					<tbody>${keys.map((key) => line(key, groups.get(key))).join("")}</tbody>
					<tfoot>${line(null, total, true)}</tfoot>
				</table>
			</div>`);

		const show = (department) => {
			const df = grid.docfields.find((d) => d.fieldname === "department");
			if (department === null || department === shown) {
				delete grid.filter.department;
				grid.header_search?.search_columns?.department?.find("input").val("");
			} else {
				grid.filter.department = { df, value: department };
			}
			grid.grid_pagination?.go_to_page(1);
			grid.refresh();
			frm.events.drea_department_totals(frm);
			frm.scroll_to_field("employees");
		};
		field.$wrapper.find(".drea-dept-row[data-department]").on("click", function () {
			show($(this).attr("data-department"));
		});
		field.$wrapper.find(".drea-dept-all").on("click", () => show(null));
	},

	drea_fill_employees: function (frm) {
		const ready = [
			"company",
			"payroll_frequency",
			"start_date",
			"end_date",
			"payroll_payable_account",
			"currency",
		].every((fieldname) => frm.doc[fieldname]);
		if (frm.doc.docstatus !== 0 || !ready) return;
		// the month and pay date arrive one after the other: fill once, when they have settled
		clearTimeout(frm.__drea_fill);
		frm.__drea_fill = setTimeout(() => {
			if (!(frm.doc.employees || []).length) frm.events.get_employee_details(frm);
		}, 700);
	},

	end_date: function (frm) {
		frm.events.drea_fill_employees(frm);
	},

	payroll_payable_account: function (frm) {
		frm.events.drea_fill_employees(frm);
	},

	get_employee_details: function (frm) {
		return frappe
			.call({
				doc: frm.doc,
				method: "fill_employee_details",
				freeze: true,
				freeze_message: __("Fetching Employees"),
			})
			.then((r) => {
				if (r.docs?.[0]?.employees) {
					frm.dirty();
					frm.save();
				}

				frm.refresh();

				if (r.docs?.[0]?.validate_attendance) {
					render_employee_attendance(frm, r.message);
				}
				frm.scroll_to_field("employees");
			});
	},

	create_salary_slip: function (frm) {
		frappe.call({
			method: "run_doc_method",
			args: {
				method: "create_salary_slips",
				dt: "Payroll Entry",
				dn: frm.doc.name,
			},
		});
	},

	add_context_buttons: function (frm) {
		if (
			frm.doc.salary_slips_submitted ||
			(frm.doc.__onload && frm.doc.__onload.submitted_ss)
		) {
			frm.events.add_bank_entry_button(frm);
			frm.events.add_drea_finance_buttons(frm);
		} else if (frm.doc.salary_slips_created && frm.doc.status !== "Queued") {
			frm.add_custom_button(__("Submit Salary Slip"), function () {
				submit_salary_slip(frm);
			}).addClass("btn-primary");
		} else if (!frm.doc.salary_slips_created && frm.doc.status === "Failed") {
			frm.add_custom_button(__("Create Salary Slips"), function () {
				frm.trigger("create_salary_slip");
			}).addClass("btn-primary");
		}
	},

	// Drea: send this entry to Drea Finance (totals, and each person for the bank transfer lists), or test it
	add_drea_finance_buttons: function (frm) {
		// only when Drea HR is connected to Drea Finance (Drea Finance Settings)
		if (frm.doc.docstatus !== 1 || !frappe.boot.drea_finance_enabled) return;
		const send = (test) =>
			frappe.call({
				method: "hrms.payroll.drea_finance.send_to_drea_finance",
				args: { payroll_entry: frm.doc.name, test: test ? 1 : 0 },
				freeze: true,
				freeze_message: __("Sending payroll to Drea Finance..."),
				callback: (r) => {
					frm.reload_doc();
					if (r.message) {
						frappe.msgprint({
							title: r.message.ok
								? __("Drea Finance")
								: __("Drea Finance refused it"),
							indicator: r.message.ok ? "green" : "red",
							message: frappe.utils
								.escape_html(r.message.message || "")
								.replace(/\n/g, "<br>"),
						});
					}
				},
			});
		frm.add_custom_button(__("Send Payroll"), () => send(false), __("Drea Finance"));
		frm.add_custom_button(__("Test (nothing saved)"), () => send(true), __("Drea Finance"));
	},

	add_bank_entry_button: function (frm) {
		frm.call("has_bank_entries").then((r) => {
			if (!r.message.has_bank_entries) {
				frm.add_custom_button(__("Make Bank Entry"), function () {
					make_bank_entry(frm);
				}).addClass("btn-primary");
			} else if (!r.message.has_bank_entries_for_withheld_salaries) {
				frm.add_custom_button(__("Release Withheld Salaries"), function () {
					make_bank_entry(frm, (for_withheld_salaries = 1));
				}).addClass("btn-primary");
			}
		});
	},

	setup: function (frm) {
		frm.add_fetch("company", "cost_center", "cost_center");

		frm.set_query("payment_account", function () {
			var account_types = ["Bank", "Cash"];
			return {
				filters: {
					account_type: ["in", account_types],
					is_group: 0,
					company: frm.doc.company,
				},
			};
		});

		frm.set_query("employee", "employees", () => {
			let error_fields = [];
			let mandatory_fields = ["company", "payroll_frequency", "start_date", "end_date"];

			let message = __("Mandatory fields required in {0}", [__(frm.doc.doctype)]);

			mandatory_fields.forEach((field) => {
				if (!frm.doc[field]) {
					error_fields.push(frappe.unscrub(field));
				}
			});

			if (error_fields && error_fields.length) {
				message = message + "<br><br><ul><li>" + error_fields.join("</li><li>") + "</ul>";
				frappe.throw({
					message: message,
					indicator: "red",
					title: __("Missing Fields"),
				});
			}

			return {
				query: "hrms.payroll.doctype.payroll_entry.payroll_entry.employee_query",
				filters: frm.events.get_employee_filters(frm),
			};
		});
	},

	get_employee_filters: function (frm) {
		let filters = {};

		let fields = [
			"company",
			"start_date",
			"end_date",
			"payroll_frequency",
			"payroll_payable_account",
			"currency",
			"department",
			"branch",
			"designation",
			"salary_slip_based_on_timesheet",
			"grade",
		];

		fields.forEach((field) => {
			if (frm.doc[field] || frm.doc[field] === 0) {
				filters[field] = frm.doc[field];
			}
		});

		if (frm.doc.employees) {
			let employees = frm.doc.employees.filter((d) => d.employee).map((d) => d.employee);
			if (employees && employees.length) {
				filters["employees"] = employees;
			}
		}
		return filters;
	},

	payroll_frequency: function (frm) {
		frm.trigger("set_start_end_dates").then(() => {
			frm.events.clear_employee_table(frm);
		});
	},

	company: function (frm) {
		frm.events.clear_employee_table(frm);
		erpnext.accounts.dimensions.update_dimension(frm, frm.doctype);
		frm.trigger("set_payable_account_and_currency");
		frm.events.drea_fill_employees(frm);
	},

	set_payable_account_and_currency: function (frm) {
		frappe.db.get_value("Company", { name: frm.doc.company }, "default_currency", (r) => {
			frm.set_value("currency", r.default_currency);
		});
		frappe.db.get_value(
			"Company",
			{ name: frm.doc.company },
			"default_payroll_payable_account",
			(r) => {
				frm.set_value("payroll_payable_account", r.default_payroll_payable_account);
			},
		);
	},

	currency: function (frm) {
		var company_currency;
		if (!frm.doc.company) {
			company_currency = erpnext.get_currency(frappe.defaults.get_default("Company"));
		} else {
			company_currency = erpnext.get_currency(frm.doc.company);
		}
		if (frm.doc.currency) {
			if (company_currency != frm.doc.currency) {
				frappe.call({
					method: "erpnext.setup.utils.get_exchange_rate",
					args: {
						from_currency: frm.doc.currency,
						to_currency: company_currency,
					},
					callback: function (r) {
						frm.set_value("exchange_rate", flt(r.message));
						frm.set_df_property("exchange_rate", "hidden", 0);
						frm.set_df_property(
							"exchange_rate",
							"description",
							"1 " + frm.doc.currency + " = [?] " + company_currency,
						);
					},
				});
			} else {
				frm.set_value("exchange_rate", 1.0);
				frm.set_df_property("exchange_rate", "hidden", 1);
				frm.set_df_property("exchange_rate", "description", "");
			}
		}
	},

	department: function (frm) {
		frm.events.clear_employee_table(frm);
	},
	grade: function (frm) {
		frm.events.clear_employee_table(frm);
	},
	designation: function (frm) {
		frm.events.clear_employee_table(frm);
	},

	branch: function (frm) {
		frm.events.clear_employee_table(frm);
	},

	start_date: function (frm) {
		if (!in_progress && frm.doc.start_date) {
			frm.trigger("set_end_date");
		} else {
			// reset flag
			in_progress = false;
		}
		frm.events.clear_employee_table(frm);
		frm.events.drea_fill_employees(frm);
	},

	project: function (frm) {
		frm.events.clear_employee_table(frm);
	},

	salary_slip_based_on_timesheet: function (frm) {
		frm.toggle_reqd(["payroll_frequency"], !frm.doc.salary_slip_based_on_timesheet);
	},

	set_start_end_dates: function (frm) {
		if (frm.doc.payroll_frequency) {
			frappe.call({
				method: "hrms.payroll.doctype.payroll_entry.payroll_entry.get_start_end_dates",
				args: {
					payroll_frequency: frm.doc.payroll_frequency,
					start_date: frm.doc.posting_date,
					// the period to be paid next (pay calendar, hrms.payroll.drea_pay_calendar)
					to_pay: 1,
				},
				callback: function (r) {
					if (r.message) {
						in_progress = true;
						frm.set_value("start_date", r.message.start_date);
						frm.set_value("end_date", r.message.end_date);
						// a new run is posted on its pay day, once; HR can still change it
						if (r.message.pay_date && frm.is_new() && !frm.__pay_date_set) {
							frm.__pay_date_set = true;
							frm.set_value("posting_date", r.message.pay_date);
						}
					}
				},
			});
		}
	},

	set_end_date: function (frm) {
		frappe.call({
			method: "hrms.payroll.doctype.payroll_entry.payroll_entry.get_end_date",
			args: {
				frequency: frm.doc.payroll_frequency,
				start_date: frm.doc.start_date,
			},
			callback: function (r) {
				if (r.message) {
					frm.set_value("end_date", r.message.end_date);
				}
			},
		});
	},

	validate_attendance: function (frm) {
		if (frm.doc.validate_attendance && frm.doc.employees?.length > 0) {
			frappe.call({
				method: "get_employees_with_unmarked_attendance",
				args: {},
				callback: function (r) {
					render_employee_attendance(frm, r.message);
				},
				doc: frm.doc,
				freeze: true,
				freeze_message: __("Validating Employee Attendance..."),
			});
		} else {
			frm.fields_dict.attendance_detail_html.html("");
		}
	},

	clear_employee_table: function (frm) {
		frm.clear_table("employees");
		frm.refresh();
	},
});

// Submit salary slips

const submit_salary_slip = function (frm) {
	frappe.confirm(
		__(
			"This will submit Salary Slips and create accrual Journal Entry. Do you want to proceed?",
		),
		function () {
			frappe.call({
				method: "submit_salary_slips",
				args: {},
				doc: frm.doc,
				freeze: true,
				freeze_message: __("Submitting Salary Slips and creating Journal Entry..."),
			});
		},
		function () {
			if (frappe.dom.freeze_count) {
				frappe.dom.unfreeze();
			}
		},
	);
};

let make_bank_entry = function (frm, for_withheld_salaries = 0) {
	const doc = frm.doc;
	if (doc.payment_account) {
		return frappe.call({
			method: "run_doc_method",
			args: {
				method: "make_bank_entry",
				dt: "Payroll Entry",
				dn: frm.doc.name,
				args: { for_withheld_salaries: for_withheld_salaries },
			},
			callback: function () {
				frappe.set_route("List", "Journal Entry", {
					"Journal Entry Account.reference_name": frm.doc.name,
				});
			},
			freeze: true,
			freeze_message: __("Creating Payment Entries......"),
		});
	} else {
		frappe.msgprint(__("Payment Account is mandatory"));
		frm.scroll_to_field("payment_account");
	}
};

let render_employee_attendance = function (frm, data) {
	frm.fields_dict.attendance_detail_html.html(
		frappe.render_template("employees_with_unmarked_attendance", {
			data: data,
		}),
	);
};
