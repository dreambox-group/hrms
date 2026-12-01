// Drea: see work_pattern.py. The schedules are made when the pattern is saved.
frappe.ui.form.on("Work Pattern", {
	refresh(frm) {
		frm.set_query("office", () => ({ filters: { checkin_radius: [">", 0] } }));
	},
});
