// Drea: a team's office and home days (hrms.hr.doctype.work_pattern). The list warns about active people
// no pattern covers: they get no shifts.
frappe.listview_settings["Work Pattern"] = {
	add_fields: [
		"office_monday",
		"office_tuesday",
		"office_wednesday",
		"office_thursday",
		"office_friday",
	],
	formatters: {
		pattern_name(value, df, doc) {
			const days = ["monday", "tuesday", "wednesday", "thursday", "friday"]
				.filter((day) => doc[`office_${day}`])
				.map((day) => __(frappe.utils.to_title_case(day)).slice(0, 3));
			return `${frappe.utils.escape_html(value)} <span class="text-muted small">· ${
				days.length ? __("office {0}", [days.join(", ")]) : __("always at home")
			}</span>`;
		},
	},
	onload(listview) {
		frappe.call("hrms.hr.doctype.work_pattern.work_pattern.get_uncovered").then((r) => {
			const people = r.message || [];
			if (!people.length) return;
			const names = people
				.map(
					(p) =>
						`${frappe.utils.escape_html(p.employee_name)} (${frappe.utils.escape_html(
							p.department || __("no department"),
						)})`,
				)
				.join(", ");
			listview.page.add_inner_message(
				`<span class="text-warning">${__("No work pattern, so no shifts: {0}", [
					names,
				])}</span>`,
			);
		});
	},
};
