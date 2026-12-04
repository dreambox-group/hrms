// Dreambox branding on the desk.
//
// 1. (owner, 11 Nov 2026) The mark at the top of each module's sidebar ("HR Setup ▾", "Payroll ▾",
//    ...) is the Dreambox mark instead of the module's icon.
// 2. (owner, 1 Dec 2026) The Drea top bar, so the HR desk opens on the same frame as Drea Finance:
//    56 px, white, the Dreambox mark and "Drea HR" on the left; search, notifications and the
//    signed-in person on the right (Drea Design System, "The app frame", a Must). It reuses the
//    desk's own search dialog, notification panel and user menu, so nothing behaves differently;
//    only where you click moved. The look is in public/css/drea_desk.css (.drea-topbar).
//
// Loaded as a plain file (hooks.app_include_js), after the desk bundle defines the header.
(function () {
	const MARK = "/assets/hrms/images/dreambox-logo.png";
	const TOOL_NAME = "Drea HR";
	const HOME = "/desk/hr-dashboard";

	// ---- 1. the mark in each module's sidebar header ----
	const Header = frappe.ui && frappe.ui.SidebarHeader;
	if (Header && !Header.prototype.__dreambox) {
		Header.prototype.get_header_logo = function () {
			return `<img src="${MARK}" alt="Dreambox" style="width: 20px; height: 20px; object-fit: contain;">`;
		};
		Header.prototype.__dreambox = true;
	}

	// ---- 2. the top bar ----
	const icon = (name) => frappe.utils.icon(name, "md");
	const esc = (s) => frappe.utils.escape_html(s || "");

	function initials(name) {
		const parts = (name || "").trim().split(/\s+/).filter(Boolean);
		return (
			(parts[0] || "?")[0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")
		).toUpperCase();
	}

	function avatar_html() {
		const info = (frappe.user_info && frappe.user_info(frappe.session.user)) || {};
		const name = frappe.session.user_fullname || info.fullname || frappe.session.user;
		if (info.image) {
			return `<span class="drea-topbar__avatar"><img src="${esc(
				info.image,
			)}" alt=""></span>`;
		}
		return `<span class="drea-topbar__avatar" aria-hidden="true">${esc(
			initials(name),
		)}</span>`;
	}

	function build() {
		if (document.querySelector(".drea-topbar") || !document.querySelector(".main-section"))
			return;
		const name = frappe.session.user_fullname || frappe.session.user;
		const is_mac = frappe.utils.is_mac && frappe.utils.is_mac();
		const unread = (frappe.boot && frappe.boot.notification_unread_count) || 0;

		const $bar = $(`
			<header class="drea-topbar" role="banner">
				<div class="drea-topbar__left" style="display:flex;align-items:center;gap:4px;min-width:0">
					<a class="drea-topbar__brand" href="${HOME}">
						<img src="${MARK}" alt="" aria-hidden="true" width="28" height="28">
						<span>${TOOL_NAME}</span>
					</a>
				</div>
				<div class="drea-topbar__right">
					<button type="button" class="drea-topbar__search" aria-label="${__("Search")}">
						${icon("search")}<span>${__("Search")}</span><kbd>${is_mac ? "⌘K" : "Ctrl K"}</kbd>
					</button>
					<button type="button" class="drea-topbar__icon drea-topbar__bell${unread ? " has-unread" : ""}"
						aria-label="${__("Notifications")}">
						${icon("bell")}<span class="drea-dot" aria-hidden="true"></span>
					</button>
					<div class="drea-topbar__user-wrap">
						<button type="button" class="drea-topbar__user" aria-label="${__("User Menu")}">
							${avatar_html()}
							<span class="drea-topbar__who"><b>${esc(name)}</b></span>
						</button>
					</div>
				</div>
			</header>
		`);
		$("body").prepend($bar).addClass("drea-has-topbar");

		$bar.find(".drea-topbar__search").on("click", () => {
			const bar = frappe.app && frappe.app.awesome_bar;
			if (bar && bar.search_modal) bar.search_modal.modal("show");
		});
		$bar.find(".drea-topbar__bell").on("click", () => {
			if (frappe.ui.sidebar_panels) frappe.ui.sidebar_panels.toggle("notifications");
		});

		// the desk's own user menu (My Space, Settings, Toggle theme, Log out, ...), opened from here
		const sidebar = frappe.app && frappe.app.sidebar;
		if (sidebar && sidebar.create_user_menu) {
			sidebar.create_user_menu({
				parent: $bar.find(".drea-topbar__user-wrap"),
				button: $bar.find(".drea-topbar__user"),
				side: "bottom",
				align: "end",
			});
		}

		// the red dot on the bell follows the desk's own unread count
		const watch = document.querySelector(".body-sidebar .notification-count");
		if (watch) {
			new MutationObserver(() => {
				$bar.find(".drea-topbar__bell").toggleClass(
					"has-unread",
					!watch.classList.contains("hidden"),
				);
			}).observe(watch, { attributes: true, attributeFilter: ["class"] });
		}
	}

	// the desk builds its frame after boot; try until the frame exists
	function when_ready(tries) {
		if (
			window.frappe &&
			frappe.session &&
			document.querySelector(".main-section") &&
			frappe.app
		) {
			build();
		} else if (tries > 0) {
			setTimeout(() => when_ready(tries - 1), 150);
		}
	}
	$(document).ready(() => when_ready(80));
})();
