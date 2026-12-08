// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// License: GNU General Public License v3. See license.txt

// render
frappe.listview_settings["Payroll Entry"] = {
	has_indicator_for_draft: 1,
	add_fields: ["salary_slips_created", "salary_slips_submitted"],
	get_indicator: function (doc) {
		// Drea (owner's UAT, 8 Dec 2026): after Create Salary Slips the entry is submitted but its slips
		// are drafts; the next step is the entry's Submit Salary Slip, not Submit here
		if (
			doc.status === "Submitted" &&
			cint(doc.salary_slips_created) &&
			!cint(doc.salary_slips_submitted)
		) {
			return [
				__("Slips to submit"),
				"orange",
				"status,=,Submitted|salary_slips_submitted,=,0",
			];
		}
		var status_color = {
			Draft: "red",
			Submitted: "blue",
			Queued: "orange",
			Failed: "red",
			Cancelled: "red",
		};
		return [__(doc.status), status_color[doc.status], "status,=," + doc.status];
	},
};
