// Drea: HR corrects wrongly marked attendance (owner's review, 1 Dec 2026).
// Attendance list: tick the days, Actions > Correct Attendance. A submitted attendance: Correct.
// Server side: hrms.hr.attendance_correction.correct_attendance.
frappe.provide("hrms");

hrms.correct_attendance = function (names, after) {
	const one = names.length === 1;
	const dialog = new frappe.ui.Dialog({
		title: one ? __("Correct Attendance") : __("Correct {0} Attendance Days", [names.length]),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p class="text-muted small">${__(
					"Each day is replaced by a corrected copy with the status below; its check-ins stay with it. On Leave days are left out: change their leave application instead.",
				)}</p>`,
			},
			{
				label: __("Status"),
				fieldname: "status",
				fieldtype: "Select",
				options: [
					{ value: "Present", label: __("Present") },
					{ value: "Work From Home", label: __("Work From Home") },
					{ value: "Half Day", label: __("Half Day") },
					{ value: "Absent", label: __("Absent") },
				],
				default: "Present",
				reqd: 1,
			},
			{
				label: __("Counts as late"),
				fieldname: "late_entry",
				fieldtype: "Check",
				default: 0,
				depends_on: "eval:doc.status !== 'Absent'",
				description: __(
					"Late days are deducted from pay. Leave it off to remove the late mark.",
				),
			},
			{
				label: __("Reason"),
				fieldname: "reason",
				fieldtype: "Small Text",
				reqd: 1,
				description: __(
					"Kept with the corrected attendance, for example: check-in app was down 08:00-10:00.",
				),
			},
		],
		primary_action_label: __("Correct"),
		primary_action(values) {
			frappe
				.call({
					method: "hrms.hr.attendance_correction.correct_attendance",
					args: {
						attendance: names,
						status: values.status,
						late_entry: values.late_entry ? 1 : 0,
						reason: values.reason,
					},
					freeze: true,
					freeze_message: __("Correcting attendance..."),
				})
				.then((r) => {
					dialog.hide();
					show_result(r.message || {});
					after && after(r.message || {});
				});
		},
	});
	dialog.show();

	function show_result({ corrected = [], skipped = [] }) {
		const lines = [];
		if (corrected.length) {
			lines.push(__("Corrected: {0}", [corrected.length]));
		}
		if (skipped.length) {
			lines.push(
				`${__("Left as they were: {0}", [skipped.length])}<ul>${skipped
					.map(
						(row) =>
							`<li>${frappe.utils.escape_html(row.employee_name || "")} (${
								row.attendance
							}): ${frappe.utils.escape_html(row.reason)}</li>`,
					)
					.join("")}</ul>`,
			);
		}
		frappe.msgprint({
			title: __("Correct Attendance"),
			message: lines.join("<br>") || __("Nothing to correct."),
			indicator: skipped.length ? "orange" : "green",
		});
	}
};

frappe.ui.form.on("Attendance", {
	refresh(frm) {
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.status !== "On Leave" &&
			frappe.model.can_cancel("Attendance") &&
			frappe.model.can_create("Attendance")
		) {
			frm.add_custom_button(__("Correct"), () =>
				hrms.correct_attendance([frm.doc.name], (result) => {
					if (result.corrected?.length)
						frappe.set_route("Form", "Attendance", result.corrected[0]);
				}),
			);
		}
	},
});
