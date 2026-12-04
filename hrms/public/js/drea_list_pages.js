// Drea: desk lists go page by page (owner, 3 Dec 2026).
//
// Frappe's list shows the first 20 (or 100) records and a "Load More" button that keeps adding rows under
// them, so a long list only grows. Here a list shows one page at a time: "21–40 of 134", Previous / Next and
// the page numbers, and a choice of rows per page. Filters, a new sort or a new page size go back to page 1.
// Ticked rows belong to the page you see: moving to another page unticks them (Frappe drops ticks for rows
// that left the list), so Actions such as Delete or Cancel only touch what is on screen.
//
// Only the plain List view: Report, Kanban, Calendar and the other views keep Frappe's own paging.
(() => {
	const ListView = frappe.views && frappe.views.ListView;
	if (!ListView || ListView.prototype.__drea_pages) return;
	ListView.prototype.__drea_pages = true;

	const SIZES = [20, 50, 100, 500];
	const paged = (list) => list.view_name === "List";

	// replace a ListView method for the List view only; other views (subclasses) get the original
	function wrap(name, fn) {
		const original = ListView.prototype[name];
		ListView.prototype[name] = function (...args) {
			return paged(this) ? fn.call(this, original, ...args) : original.apply(this, args);
		};
	}

	wrap("setup_paging_area", function () {
		// count exactly, so the last page is known (Frappe stops counting at "1,000+")
		this.count_upper_bound = 0;
		if (!SIZES.includes(this.page_length)) this.page_length = SIZES[0];
		this.selected_page_count = this.page_length;
		this.start = 0;

		this.$paging_area = $(
			`<div class="list-paging-area level drea-pager">
				<div class="level-left">
					<span class="drea-pager-label">${__("Rows per page")}</span>
				</div>
				<div class="level-right">
					<span class="drea-pager-range"></span>
					<nav class="drea-pager-pages" aria-label="${__("Pages")}"></nav>
				</div>
			</div>`,
		).hide();
		this.$frappe_list.append(this.$paging_area);

		this.paging_button_group = new frappe.ui.TabButtons({
			label: __("Rows per page"),
			options: SIZES.map((value) => ({ label: String(value), value })),
			value: this.page_length,
			on_change: (value) => {
				this.page_length = this.selected_page_count = cint(value);
				this.start = 0;
				this.refresh();
			},
		});
		this.$paging_area.find(".level-left").append(this.paging_button_group.$el);

		this.$paging_area.on("click", "[data-page]", (e) => {
			e.preventDefault();
			go_to(this, cint(e.currentTarget.dataset.page));
		});
	});

	// one page at a time: the rows replace the page before instead of being added under it
	wrap("prepare_data", function (original, ...args) {
		const start = this.start;
		this.start = 0;
		try {
			return original.apply(this, args);
		} finally {
			this.start = start;
		}
	});

	// Frappe folds the loaded pages into one long page after each load; keep the page as it is
	wrap("reset_defaults", function () {});

	wrap("on_sort_change", function (original, ...args) {
		this.start = 0;
		return original.apply(this, args);
	});

	wrap("refresh", function (original, ...args) {
		return original.apply(this, args).then(async (out) => {
			// this page emptied (its rows deleted elsewhere or in bulk): show the last page there is
			if (!this.data.length && this.start > 0 && !this.__drea_back) {
				this.__drea_back = true;
				try {
					const total = await frappe.db.count(this.doctype, {
						filters: this.get_filters_for_args(),
					});
					this.start = Math.max(
						0,
						(Math.ceil(total / this.page_length) - 1) * this.page_length,
					);
					// Frappe skips a load whose arguments repeat within 3 seconds, and throttles
					// this.refresh() to once a second (it would hand back the running promise)
					this.last_args = null;
					await ListView.prototype.refresh.call(this);
				} finally {
					this.__drea_back = false;
				}
				return out;
			}
			render_pager(this);
			return out;
		});
	});

	// "21–40 of 134" in the list header, and the page buttons once the total is known
	wrap("get_count_str", function (original, ...args) {
		return original.apply(this, args).then(() => {
			render_pager(this);
			return range_text(this);
		});
	});

	function go_to(list, page) {
		const last = last_page(list);
		page = Math.max(1, last ? Math.min(page, last) : page);
		const start = (page - 1) * list.page_length;
		if (start === list.start) return;
		list.start = start;
		list.refresh().then(() => {
			// back to the first row of the new page
			list.$result?.parent(".result-container").scrollTop(0);
			window.scrollTo({ top: 0 });
		});
	}

	function current_page(list) {
		return Math.floor(list.start / list.page_length) + 1;
	}

	function last_page(list) {
		if (list.total_count == null) return null;
		return Math.max(1, Math.ceil(list.total_count / list.page_length));
	}

	function range_text(list) {
		const shown = list.data?.length || 0;
		const from = shown ? list.start + 1 : 0;
		const to = list.start + shown;
		const range = from === to ? fmt(from) : `${fmt(from)}–${fmt(to)}`;
		if (list.total_count == null) return range;
		return __("{0} of {1}", [range, fmt(list.total_count)]);
	}

	function fmt(n) {
		return format_number(n, null, 0);
	}

	// 1 … 4 5 6 … 12: the first, the last, and the pages next to this one
	function page_numbers(page, last) {
		const keep = new Set([1, last, page - 1, page, page + 1]);
		if (page <= 3) [2, 3, 4].forEach((n) => keep.add(n));
		if (page >= last - 2) [last - 1, last - 2, last - 3].forEach((n) => keep.add(n));
		const pages = [...keep].filter((n) => n >= 1 && n <= last).sort((a, b) => a - b);
		const out = [];
		pages.forEach((n, i) => {
			const gap = i ? n - pages[i - 1] : 1;
			// a gap of one page shows that page; "…" only stands for two or more
			if (gap === 2) out.push(n - 1);
			else if (gap > 2) out.push(null);
			out.push(n);
		});
		return out;
	}

	function render_pager(list) {
		const $area = list.$paging_area;
		if (!$area?.hasClass("drea-pager")) return;

		const page = current_page(list);
		const last = last_page(list);
		// without a total (count turned off for this list), a full page means there may be more
		const has_next = last ? page < last : (list.data?.length || 0) >= list.page_length;

		$area.find(".drea-pager-range").text(range_text(list));

		const button = (label, target, { current = false, disabled = false, aria = "" } = {}) =>
			`<button type="button" class="btn btn-sm drea-pager-btn${current ? " is-current" : ""}"
				${disabled || current ? "disabled" : `data-page="${target}"`}
				${current ? 'aria-current="page"' : ""}
				${aria ? `aria-label="${aria}"` : ""}>${label}</button>`;

		let html = button(frappe.utils.icon("chevron-left", "xs"), page - 1, {
			disabled: page <= 1,
			aria: __("Previous page"),
		});
		if (last) {
			page_numbers(page, last).forEach((n) => {
				html +=
					n === null
						? `<span class="drea-pager-gap">…</span>`
						: button(fmt(n), n, { current: n === page, aria: __("Page {0}", [n]) });
			});
		} else {
			html += button(fmt(page), page, { current: true });
		}
		html += button(frappe.utils.icon("chevron-right", "xs"), page + 1, {
			disabled: !has_next,
			aria: __("Next page"),
		});
		$area.find(".drea-pager-pages").html(html);
	}
})();
