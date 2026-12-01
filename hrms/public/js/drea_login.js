// The HR desk's sign-in page in Drea Finance's words (owner, 1 Dec 2026): "Sign in to Drea HR",
// a "Sign in" button that says what it does, and the same footer under the card.
// Loaded on website pages (hooks.web_include_js); does nothing outside the sign-in page.
(function () {
	if (document.body.getAttribute("data-path") !== "login") return;
	const t = (s) => (window.__ ? window.__(s) : s);

	function apply() {
		const sign_in = document.querySelector("section.for-login");
		if (sign_in) {
			const h = sign_in.querySelector(".page-card-head h4");
			const p = sign_in.querySelector(".page-card-subtitle");
			const btn = sign_in.querySelector('.page-card-actions button[type="submit"]');
			if (h) h.textContent = t("Sign in to Drea HR");
			if (p) p.textContent = t("For the Dreambox HR team.");
			if (btn) btn.textContent = t("Sign in");
			const link = sign_in.querySelector(".btn-login-with-email-link");
			if (link) link.textContent = t("Email me a sign-in link");
		}
		const forgot = document.querySelector("section.for-forgot .page-card-head h4");
		if (forgot) forgot.textContent = t("Forgot your password?");

		if (!document.querySelector(".drea-login-foot")) {
			const foot = document.createElement("footer");
			foot.className = "drea-login-foot";
			foot.innerHTML =
				`<p>© ${new Date().getFullYear()} Dreambox. All rights reserved.</p>` +
				"<p>Summarecon Scientia Square Park, Gading Serpong, Tangerang, Banten 15810</p>" +
				'<p><a href="https://www.dreamboxgroup.com" target="_blank" rel="noreferrer">dreamboxgroup.com</a></p>';
			const content = document.querySelector(".page_content");
			if (content) content.appendChild(foot);
		}
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
	else apply();
})();
