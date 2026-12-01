// Drea: list pages as HR uses them (owner's review, 1 Dec 2026).
//
// 1. The ID comes first. Frappe opens a list with the title (an employee's Full Name, say) and puts the ID
//    last, at the right edge. Here the ID becomes the first column, the one with the tick box that opens
//    the record, and the title moves right after it. Lists without a title field already start with the
//    ID; a list whose settings hide the ID column stays as it is.
// 2. The Actions menu (shown once rows are ticked) leaves out what Drea doesn't use: assigning records
//    to people, assignment rules and tags everywhere, and on Attendance also bulk Edit, Print and Submit
//    (attendance is marked submitted; a wrong day is fixed with Correct Attendance).
(() => {
	const ListView = frappe.views && frappe.views.ListView;
	if (!ListView || ListView.prototype.__drea_list) return;
	ListView.prototype.__drea_list = true;

	const setup_columns = ListView.prototype.setup_columns;
	ListView.prototype.setup_columns = async function (...args) {
		await setup_columns.apply(this, args);
		put_id_first(this.columns);
	};

	const get_actions_menu_items = ListView.prototype.get_actions_menu_items;
	ListView.prototype.get_actions_menu_items = function (...args) {
		const items = get_actions_menu_items.apply(this, args);
		const unused = unused_actions(this.doctype);
		return items.filter((item) => !unused.has(item.label));
	};

	function put_id_first(columns) {
		if (!columns?.length || columns[0].type !== "Subject") return;
		const title = columns[0];
		if (title.df?.fieldname === "name") return;

		const at = columns.findIndex(
			(col) => col.type === "Field" && col.df?.fieldname === "name",
		);
		if (at === -1) return;

		const [id] = columns.splice(at, 1);
		columns[0] = { type: "Subject", df: id.df };
		// right after the ID; Frappe keeps its Tag column second
		const tag = columns.findIndex((col) => col.type === "Tag");
		columns.splice(tag === -1 ? 1 : tag + 1, 0, { type: "Field", df: title.df });
	}

	// the labels exactly as Frappe makes them (list_view.js, get_actions_menu_items)
	function unused_actions(doctype) {
		const label = (text) => __(text, null, "Button in list view actions menu");
		const unused = ["Assign To", "Clear Assignment", "Apply Assignment Rule", "Add Tags"];
		if (doctype === "Attendance") unused.push("Edit", "Print", "Submit");
		return new Set(unused.map(label));
	}
})();
