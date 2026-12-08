// Payroll tutorials (owner, 12 Nov 2026; one per Payroll menu page 24 Nov 2026). Engine: hr_tours.js.
(function () {
	const { step, field, button, sidebar_link, list_rows, report_menu } = window.hrms_tours.h;
	const { list, form, report } = window.hrms_tours.builders;
	const tutorial_link = sidebar_link("#tutorial");

	// --- the list pages ------------------------------------------------------------------------
	function payroll_list_steps() {
		return [
			step(
				null,
				__("Welcome to Payroll"),
				__(
					"Each month HR runs one Payroll Entry per company. It makes everyone's salary slip. This short tour shows where things are.",
				),
			),
			step(
				list_rows,
				__("Payroll Entries"),
				__("Every month's run is listed here with its status. Open one to see its slips."),
			),
			step(
				button(__("Add Payroll Entry")),
				__("Start a month"),
				__(
					"Press this to start a month's payroll. Its own tutorial starts the first time you open one.",
				),
			),
			step(
				sidebar_link("salary-structure-assignment"),
				__("Before the first month"),
				__(
					"Each person needs a <b>Salary Structure Assignment</b> (their structure and base salary), or they are left out.",
				),
			),
			step(
				sidebar_link("additional-salary"),
				__("Incentives and one-offs"),
				__(
					"Incentives, THR and other one-month amounts go in as <b>Additional Salary</b> before the Payroll Entry. Late days and unpaid days are worked out on the slip by themselves.",
				),
			),
			step(
				tutorial_link,
				__("Need this again?"),
				__(
					"<b>Tutorial</b> in this menu replays this tour any time. Every payroll page and form has its own <b>Tutorial</b> button too.",
				),
			),
		];
	}

	const LIST_TOURS = {
		"Payroll Entry": payroll_list_steps,
		"Salary Structure Assignment": list(
			__("Salary Structure Assignments"),
			__(
				"This links each person to a salary structure and sets their <b>base</b> salary (their Gaji Pokok) from a date. Payroll leaves out anyone without a submitted assignment for the month.",
			),
			{
				rows: [
					__("One row per person per start date"),
					__(
						"A raise is a <b>new</b> assignment with a new From Date; the old one stays for the months before it. Open a row to see the structure and base.",
					),
				],
				filters: [
					__("Find a person"),
					__("Filter by Employee, Salary Structure or Company."),
				],
				add: [
					__("Assign someone"),
					__(
						"Pick the person, the structure and the From Date, type the Base, then Save and <b>Submit</b>. A draft assignment does not count.",
					),
				],
			},
		),
		"Salary Slip": list(
			__("Salary Slips"),
			__(
				"One slip per person per month. They are made by the <b>Payroll Entry</b>, not by hand.",
			),
			{
				rows: [
					__("Status"),
					__(
						"<b>Draft</b>: made, still being checked. <b>Submitted</b>: final; the person sees it in Drea One, Salary. <b>Withheld</b>: pay held by a Salary Withholding. <b>Cancelled</b>: replaced.",
					),
				],
				filters: [
					__("Find a month or a person"),
					__("Filter by Employee, Start Date or Payroll Entry to see one run."),
				],
				extra: [
					[
						report_menu,
						__("Export to CSV"),
						__(
							"<b>Export Salary Slips (CSV)</b> in this menu downloads the ticked slips, or every slip the filters show: one row per slip, one column per component, for Excel.",
						),
					],
					[
						null,
						__("Fixing a slip"),
						__(
							"Fix the cause (assignment, Additional Salary, leave or attendance), then make the slips again from the Payroll Entry. Avoid editing a slip by hand.",
						),
					],
				],
			},
		),
		"Additional Salary": list(
			__("Additional Salary"),
			__(
				"Amounts for one month on top of the structure: an incentive, THR, a bonus. Not late penalties: the slip works those out from late check-ins.",
			),
			{
				rows: [
					__("This month's extras"),
					__(
						"A <b>submitted</b> row is picked up by the Payroll Entry whose dates cover its Payroll Date. A draft is ignored.",
					),
				],
				filters: [
					__("Find a person or a component"),
					__("Filter by Employee or Salary Component."),
				],
				extra: [
					[
						null,
						__("Already paid?"),
						__(
							"A row that a submitted salary slip already pays can't be cancelled: cancel that slip first, or leave the row and correct it next month.",
						),
					],
				],
				add: [
					__("Add one"),
					__(
						"Enter it <b>before</b> making the month's slips. Already made? Make the slips again from the Payroll Entry.",
					),
				],
			},
		),
		"Salary Withholding": list(
			__("Salary Withholding"),
			__(
				"Holds a person's salary for a number of pay periods, for example while their exit is settled.",
			),
			{
				rows: [
					__("Withholdings"),
					__(
						"Each row is one person and the periods held. Their slips are still made, marked <b>Withheld</b>.",
					),
				],
				filters: false,
				add: [
					__("Hold someone's salary"),
					__(
						"Pick the person, the From Date and the number of periods, give the reason, then Submit.",
					),
				],
			},
		),
		"Salary Component": list(
			__("Salary Components"),
			__(
				"The pay items on a slip: Basic, Incentive, THR, Late Penalty, Unpaid Leave, and the BPJS and PPh21 lines the company pays.",
			),
			{
				rows: [
					__("Earnings, deductions, employer contributions"),
					__("Open one to see its type and its account per company."),
				],
				filters: false,
				add: [
					__("A new pay item"),
					__(
						"Give it a Type and an account for each company. The component's own <b>Tutorial</b> explains each field.",
					),
				],
			},
		),
		"Salary Structure": list(
			__("Salary Structures"),
			__(
				"A structure is a pay pattern: which components a person gets and how each is worked out (for example BPJS JHT = base × 5.7%). Many people share one structure.",
			),
			{
				rows: [
					__("Active structures"),
					__(
						"Only <b>submitted</b> structures with <b>Is Active = Yes</b> can be assigned.",
					),
				],
				filters: false,
				add: [
					__("A new structure"),
					__(
						"Pick the company, add the earnings and deductions, Save and Submit. Then assign it to people.",
					),
				],
			},
		),
	};

	// --- the reports ---------------------------------------------------------------------------
	const REPORT_TOURS = {
		"Salary Register": report(
			__("Salary Register"),
			__(
				"Every slip in a period, one row per person, one column per component. Use it to check a month before submitting the slips.",
			),
			__(
				"From and To = the month, then the Company. <b>Document Status</b>: Draft to check slips not yet final, Submitted for the final month.",
			),
			__("Gross, each deduction and Net Pay per person. Click a column title to sort."),
		),
		"Employee CTC Break-up": report(
			__("Employee CTC Break-up"),
			__(
				"The yearly cost of one person to the company: their earnings, deductions and the company's contributions (BPJS), from their salary structure assignment.",
			),
			__(
				"Pick a company and a person. Both are required; the report stays empty (and says a filter is missing) until they are filled.",
			),
			__("One row per component, monthly and yearly."),
		),
	};

	// --- the forms -------------------------------------------------------------------------------
	function payroll_entry_steps(frm) {
		const draft = frm.doc.docstatus === 0;
		const submitted = frm.doc.docstatus === 1;
		const sent = submitted && frm.doc.salary_slips_submitted;
		const fin = frappe.boot.drea_finance_enabled; // connected to Drea Finance (Drea Finance Settings)
		return [
			step(
				null,
				__("Payroll, one month at a time"),
				fin
					? __(
							"One Payroll Entry pays one company for one month. It makes a salary slip for each person; submitting the slips sends Drea Finance the totals per company and division, and each person's take-home for the bank transfer list.",
					  )
					: __(
							"One Payroll Entry pays one company for one month. It makes a salary slip for each person.",
					  ),
			),
			step(
				field(frm, "posting_date"),
				__("Posting Date = pay date"),
				fin
					? __(
							"The day salaries are paid. Drea Finance books the month's journal on this date.",
					  )
					: __("The day salaries are paid."),
			),
			step(
				field(frm, "company"),
				__("Company"),
				fin
					? __(
							"The legal entity paying. It needs its legal entity code (LE-…) in Drea Finance Settings, or the send is stopped.",
					  )
					: __("The legal entity paying."),
			),
			step(
				field(frm, "start_date"),
				__("The month"),
				__(
					"Start Date and End Date = the month being paid. A new entry takes the next unpaid month from the pay calendar; change it only to pay another month.",
				),
			),
			fin &&
				step(
					field(frm, "drea_finance_kind"),
					__("Kind for Drea Finance"),
					__(
						"Salary for the monthly pay; THR or Bonus for those runs. Finance keeps them apart.",
					),
				),
			step(
				field(frm, "employees"),
				__("Employees"),
				fin
					? __(
							"Filled in by itself once the company and the month are set: everyone in the company with a salary structure assignment for the month who has no slip yet, grouped by department. Every department paid must have a division in Drea Finance Settings. <b>Late</b>, <b>Absent</b>, <b>Unpaid</b> (leave without pay) and <b>Net Pay</b> (take-home) are an estimate within a minute, the final figures once the slips are made. Click a day count to see the attendance or leave the slip counted; <b>Open</b> opens the person's slip. Type in the boxes under the headings to filter. Check it before going on.",
					  )
					: __(
							"Filled in by itself once the company and the month are set: everyone in the company with a salary structure assignment for the month who has no slip yet, grouped by department. <b>Late</b>, <b>Absent</b>, <b>Unpaid</b> (leave without pay) and <b>Net Pay</b> (take-home) are an estimate within a minute, the final figures once the slips are made. Click a day count to see the attendance or leave the slip counted; <b>Open</b> opens the person's slip. Type in the boxes under the headings to filter. Check it before going on.",
					  ),
			),
			(frm.doc.employees || []).length &&
				step(
					field(frm, "department_totals"),
					__("Department totals"),
					__(
						"People, late days, absent days, unpaid leave days and take-home per department. Click a department to show only its people in the table, ready for a screenshot to its leader; <b>Show everyone</b> brings the rest back.",
					),
				),
			step(
				field(frm, "cost_center"),
				__("Accounting"),
				__("Cost Center and Payment Account: the bank account salaries are paid from."),
			),
			draft &&
				step(
					button(__("Get Employees")),
					__("Get Employees"),
					__(
						"Fills the list again, after a salary structure assignment was added. Incentives and one-off amounts must already be in as <b>Additional Salary</b> for the month.",
					),
				),
			draft &&
				step(
					button(__("Create Salary Slips")),
					__("Create Salary Slips"),
					__("Submits this entry and makes one <b>draft</b> salary slip per person."),
				),
			submitted &&
				step(
					null,
					__("Check the slips"),
					__(
						"Check each person in the employee table: <b>Open</b> shows their slip with gross, deductions and take-home. Fix a wrong one at its source (assignment, Additional Salary) before going on.",
					),
				),
			submitted &&
				!sent &&
				step(
					button(__("Submit Salary Slip")),
					__("Submit Salary Slip"),
					fin
						? __(
								"Submits every slip and makes the accrual journal here. With <b>Send Payroll Totals</b> on in Drea Finance Settings, the totals go to Drea Finance within a minute. Slips can't be submitted one by one on their own page: they would miss both.",
						  )
						: __("Submits every slip and makes the accrual journal here."),
				),
			submitted &&
				fin &&
				step(
					field(frm, "drea_finance_status", "drea_finance_section"),
					__("Drea Finance's Answer"),
					__(
						'Finance\'s reply lands here: "received" (draft journal made), "unchanged" (already had these figures) or the list of problems to fix.',
					),
				),
			sent &&
				fin &&
				step(
					button(__("Drea Finance")),
					__("Drea Finance buttons"),
					__(
						"<b>Test (nothing saved)</b> checks the totals without saving. <b>Send Payroll</b> sends them again, as a new version after a correction.",
					),
				),
			sent &&
				step(
					button(__("Make Bank Entry")),
					__("Pay"),
					__("Records the payment from the bank account once salaries are transferred."),
				),
			step(
				null,
				__("Done"),
				fin
					? __(
							"Finance checks the draft journal in Drea Finance, Salary, and posts it. The Payroll Manual Guide has the setup, the edge cases and the error messages.",
					  )
					: __(
							"The month's payroll is done. The Payroll Manual Guide has the setup, the edge cases and the error messages.",
					  ),
			),
		];
	}

	const FORM_TOURS = {
		"Payroll Entry": payroll_entry_steps,
		"Salary Component": form({
			fields: [
				[
					"type",
					__("Type"),
					__(
						"Earning, Deduction (taken from pay: Late Penalty, Unpaid Leave) or Employer Contribution (paid by the company on top: BPJS, PPh21).",
					),
				],
				[
					"round_to_the_nearest_integer",
					__("Round to the Nearest Integer"),
					__("Tick it for whole rupiah. 1% of 6,333,333 becomes 63,333."),
				],
				[
					"remove_if_zero_valued",
					__("Remove if Zero Valued"),
					__("Untick it to keep a 0 line on the slip (for example Late Penalty 0)."),
				],
				[
					"accounts",
					__("Accounts"),
					__(
						"One row per company. An Employer Contribution needs both the expense account and the liability account. Without a row for the company, the component cannot be picked in that company's salary structures.",
					),
				],
			],
		}),
		"Salary Structure": form({
			intro: [
				__("A salary structure"),
				__(
					"A pay pattern shared by many people: which components they get and how each amount is worked out. The person's own amount comes from the <b>Base</b> in their assignment.",
				),
			],
			fields: [
				[
					"company",
					__("Company"),
					__(
						"A structure belongs to one company. Only components with an account for this company can be added.",
					),
				],
				[
					"is_active",
					__("Is Active"),
					__("Yes = it can be assigned. Set No to retire it without deleting."),
				],
				["payroll_frequency", __("Payroll Frequency"), __("Monthly for Dreambox.")],
				[
					"earnings",
					__("Earnings"),
					__(
						"One row per earning. Amount: a fixed number or a <b>formula</b> worked out from <code>base</code> (Basic is the base). Open a row to see its formula.",
					),
				],
				[
					"deductions",
					__("Deductions"),
					__(
						"Taken from pay (leaders: from their prive): Late Penalty (Rp5.000 per late day) and Unpaid Leave (a day's pay per absent day or day of leave without pay). People with <b>Automatic Check-in</b> ticked on their Employee lose nothing for absent or late days; leave without pay is still cut. Nothing else: the company pays BPJS and PPh 21.",
					),
				],
				[
					"employer_contributions",
					__("Employer Contributions"),
					__(
						"What the company pays on top: each BPJS line (its share and the employee's) and PPh21. Not taken from pay; Finance books it as a company cost.",
					),
				],
			],
			end: [
				__("Submit, then assign"),
				__(
					"Save and <b>Submit</b>. A submitted structure cannot be edited: to change it, Cancel and Amend (then re-assign), or Duplicate it as a new structure. Assign it with the <b>Create</b> button or from Salary Structure Assignment.",
				),
			],
		}),
		"Salary Structure Assignment": form({
			fields: [
				["employee", __("Employee"), __("The person. Their company fills in by itself.")],
				[
					"salary_structure",
					__("Salary Structure"),
					__(
						"Only submitted, active structures of the same company are listed. Not there? Check the structure's Company and that it is submitted.",
					),
				],
				[
					"from_date",
					__("From Date"),
					__(
						"The first day this applies. A raise = a new assignment with a new From Date; payroll uses the latest one on or before the month.",
					),
				],
				[
					"base",
					__("Base"),
					__(
						"The person's monthly base salary (Gaji Pokok). Formulas in the structure use it, for example BPJS JHT = base × 5.7%. It does not fill in by itself: type it.",
					),
				],
				[
					() => button(__("Preview Salary Slip"))() || button(__("Actions"))(),
					__("Preview"),
					__(
						"After saving, <b>Preview Salary Slip</b> (under Actions) shows the slip this would give, before any payroll.",
					),
				],
			],
			end: [
				__("Submit"),
				__("Save, then <b>Submit</b>. Payroll ignores a draft assignment."),
			],
		}),
		"Additional Salary": form({
			fields: [
				["employee", __("Employee"), __("The person this amount is for.")],
				[
					"salary_component",
					__("Salary Component"),
					__(
						"What it is: <b>Incentive</b> for a bonus, <b>THR</b> for the holiday allowance. The Type fills in by itself. Late penalties are not entered here.",
					),
				],
				["amount", __("Amount"), __("In rupiah, whole numbers, for example 150000.")],
				[
					"payroll_date",
					__("Payroll Date"),
					__(
						"Any day inside the month it belongs to; the Payroll Entry covering that day picks it up.",
					),
				],
				[
					"is_recurring",
					__("Is Recurring"),
					__(
						"Tick for the same amount every month between two dates (then From Date and To Date replace Payroll Date).",
					),
				],
				[
					"overwrite_salary_structure_amount",
					__("Overwrite Salary Structure Amount"),
					__(
						"Ticked: replaces the structure's amount for that component this month. Unticked: adds to it. To change a month's <b>Late Penalty</b> or <b>Unpaid Leave</b> cut in an unusual case, pick that component, tick this and enter the cut to take: 0 takes none.",
					),
				],
			],
			end: [
				__("Submit before the payroll"),
				__(
					"Save, then <b>Submit</b>, before making the month's slips. A draft is ignored.",
				),
			],
		}),
		"Salary Slip": form({
			intro: [
				__("A salary slip"),
				__(
					"One person, one month. Made by the Payroll Entry; the person sees it in Drea One, Salary, once it is submitted.",
				),
			],
			fields: [
				[
					"payroll_entry",
					__("Payroll Entry"),
					__(
						"The run that made it. Changes are made there, not here, and the slip is submitted there with <b>Submit Salary Slip</b>, together with the others: that sends the payroll to Drea Finance.",
					),
				],
				[
					"payment_days",
					__("Payment Days"),
					__(
						"Days paid. Unpaid leave and days without a check-in show as their own <b>Unpaid Leave</b> line; Basic is cut only for days before joining or after leaving.",
					),
				],
				[
					"earnings",
					__("Earnings and deductions"),
					__(
						"Each component and its amount, from the structure, the base and any Additional Salary. Late Penalty counts the late days.",
					),
				],
				[
					"net_pay",
					__("Net Pay"),
					__(
						"Take-home: gross minus deductions. BPJS and PPh 21 are paid by the company and not taken from it.",
					),
				],
			],
		}),
		"Salary Withholding": form({
			fields: [
				["employee", __("Employee"), __("The person whose salary is held.")],
				["from_date", __("From Date"), __("The first pay period held.")],
				[
					"number_of_withholding_cycles",
					__("Number of Withholding Cycles"),
					__("How many pay periods (months) to hold. The To Date fills in by itself."),
				],
				[
					"reason_for_withholding_salary",
					__("Reason"),
					__("Why, for the record (for example: exit not yet settled)."),
				],
			],
			end: [
				__("Submit"),
				__(
					"After Submit, the person's slips for those months are marked <b>Withheld</b>.",
				),
			],
		}),
		"Payroll Settings": form({
			intro: [
				__("Payroll Settings"),
				__(
					"Rules for every payroll in every company. Change them only with Finance agreeing.",
				),
			],
			fields: [
				[
					"payroll_based_on",
					__("Working days based on"),
					__(
						"<b>Leave</b>: everyone is paid for the full month minus approved unpaid leave. <b>Attendance</b>: only marked days count.",
					),
				],
				[
					"calculate_pph21",
					__("Calculate PPh 21"),
					__(
						"Ticked: each slip works out PPh 21 (TER each month, the year's reckoning in December), paid by the company on its PPh21 line.",
					),
				],
				[
					"include_holidays_in_total_working_days",
					__("Holidays in working days"),
					__(
						"Ticked: holidays count as working days, so the daily rate is the monthly pay ÷ all days.",
					),
				],
				[
					"disable_rounded_total",
					__("Rounded total"),
					__("Shows or hides the rounded take-home on the slip."),
				],
				[
					"email_salary_slip_to_employee",
					__("Email slips"),
					__(
						"Ticked: each person gets their slip by email when it is submitted. Staff can always see it in Drea One.",
					),
				],
			],
		}),
	};

	window.hrms_tours.add({ list: LIST_TOURS, form: FORM_TOURS, report: REPORT_TOURS });
})();
