# Copyright (c) 2026, Dreambox and contributors
# See license.txt

"""Drea Design System v0.10 (3 Dec 2026): words, input/button edges and the focus ring must stay
readable, measured with the WCAG contrast formula, in light and dark mode, on the HR desk, its sign-in
page and Drea One. Reads the colours straight from the app's own files, so a future change that makes
them faint again fails here.

  text, text-2, text-3 on page, card (surface) and field: 4.5:1
  white words (on-primary) on primary and primary-hover: 4.5:1
  border-control and focus on card and field: 3:1

Needs no site: `python -m unittest hrms.tests.test_drea_colours` from apps/hrms, or bench run-tests."""

import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
DESK_CSS = APP / "hrms/public/css/drea_desk.css"
LOGIN_CSS = APP / "hrms/public/css/drea_login.css"
ONE_CSS = APP / "frontend/src/main.css"
ONE_TAILWIND = APP / "frontend/tailwind.config.js"

TEXT = ("text", "text-2", "text-3")
GROUNDS = ("page", "surface", "field")
LINES = ("border-control", "focus")
LINE_GROUNDS = ("surface", "field")


def luminance(hex_colour):
	h = hex_colour.lstrip("#")
	if len(h) == 3:
		h = "".join(c * 2 for c in h)
	channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
	r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
	return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
	la, lb = luminance(a), luminance(b)
	return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def css_block(css, selector_start):
	"""The declarations of the first rule whose selector starts with selector_start."""
	start = css.index(selector_start)
	body = css[css.index("{", start) + 1 : css.index("\n}", start)]
	return dict(re.findall(r"--drea-([\w-]+):\s*(#[0-9a-fA-F]{3,6})\b", body))


def check(case, name, tokens):
	failures = []
	for fg in TEXT:
		for bg in GROUNDS:
			ratio = contrast(tokens[fg], tokens[bg])
			if ratio < 4.5:
				failures.append(f"{fg} {tokens[fg]} on {bg} {tokens[bg]}: {ratio:.2f} < 4.5")
	for bg in ("primary", "primary-hover"):
		ratio = contrast(tokens["on-primary"], tokens[bg])
		if ratio < 4.5:
			failures.append(f"on-primary on {bg} {tokens[bg]}: {ratio:.2f} < 4.5")
	for fg in LINES:
		for bg in LINE_GROUNDS:
			ratio = contrast(tokens[fg], tokens[bg])
			if ratio < 3:
				failures.append(f"{fg} {tokens[fg]} on {bg} {tokens[bg]}: {ratio:.2f} < 3")
	case.assertEqual(failures, [], f"{name}: too faint")


class TestDreaColours(unittest.TestCase):
	def test_hr_desk_light(self):
		light = css_block(DESK_CSS.read_text(), ":root,")
		check(self, "HR desk, light", {**light, "on-primary": "#ffffff"})

	def test_hr_desk_dark(self):
		css = DESK_CSS.read_text()
		dark = {**css_block(css, ":root,"), **css_block(css, '[data-theme="dark"] {')}
		check(self, "HR desk, dark", {**dark, "on-primary": "#ffffff"})

	def test_desk_sign_in(self):
		login = css_block(LOGIN_CSS.read_text(), 'body[data-path="login"] {')
		check(
			self,
			"desk sign-in",
			{**login, "surface": "#ffffff", "field": "#ffffff", "on-primary": "#ffffff"},
		)

	def test_drea_one(self):
		config = ONE_TAILWIND.read_text()
		gray = dict(re.findall(r"(\d+):\s*\"(#[0-9A-Fa-f]{6})\"", config.split("gray: {")[1].split("}")[0]))
		brand = dict(re.findall(r"(\d+):\s*\"(#[0-9A-Fa-f]{6})\"", config.split("brand: {")[1].split("}")[0]))
		named = dict(re.findall(r"\b(ink|page|line|control|focus):\s*\"(#[0-9A-Fa-f]{6})\"", config))
		main_css = ONE_CSS.read_text()
		focus_css = re.search(r"--drea-focus:\s*(#[0-9a-fA-F]{6})", main_css).group(1)
		edge_css = re.search(r"\.form-input,[^{]*\{[^}]*border: 1px solid (#[0-9a-fA-F]{6})", main_css).group(
			1
		)
		tokens = {
			"page": named["page"],
			"surface": "#ffffff",
			"field": "#ffffff",
			"text": named["ink"],
			"text-2": gray["700"],
			"text-3": gray["500"],
			"primary": brand["600"],
			"primary-hover": brand["700"],
			"on-primary": "#ffffff",
			"border-control": named["control"],
			"focus": named["focus"],
		}
		check(self, "Drea One", tokens)
		# the same edge and focus everywhere Drea One types them
		self.assertEqual(gray["400"].lower(), named["control"].lower())
		self.assertEqual(edge_css.lower(), named["control"].lower())
		self.assertEqual(focus_css.lower(), named["focus"].lower())
		self.assertGreaterEqual(contrast(gray["600"], named["page"]), 4.5, "gray-600 is used for words")

	def test_focus_ring_is_solid(self):
		"""v0.10: no half see-through focus ring is left."""
		for path in (DESK_CSS, LOGIN_CSS, ONE_CSS):
			css = path.read_text()
			self.assertNotRegex(css, r"rgba\(0,\s*115,\s*234,\s*0?\.5\)", path.name)
			self.assertNotRegex(css, r"color-mix\([^)]*transparent", path.name)


if __name__ == "__main__":
	unittest.main()
