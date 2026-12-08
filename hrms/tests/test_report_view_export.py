# Copyright (c) 2026, Dreambox and contributors
# See license.txt
"""Menu > Export on a Report Builder view works again (hrms.overrides.reportview, UAT R2, 8 Dec 2026)."""

import frappe
from frappe.tests import IntegrationTestCase

from hrms.overrides import reportview


class TestReportViewExport(IntegrationTestCase):
	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		frappe.local.response = frappe._dict()

	def test_hook_points_at_the_override(self):
		self.assertEqual(
			frappe.get_hooks("override_whitelisted_methods")["frappe.desk.reportview.export_query"][-1],
			"hrms.overrides.reportview.export_query",
		)

	def test_export_with_what_the_report_view_sends(self):
		frappe.local.form_dict = frappe._dict(
			doctype="Department",
			fields='["`tabDepartment`.`name`", "`tabDepartment`.`department_name`"]',
			filters="[]",
			order_by="`tabDepartment`.`name` asc",
			with_link_titles=1,  # report_view.js sends it with every request
			file_format_type="CSV",
			title="Departments",
		)
		frappe.local.response = frappe._dict()
		reportview.export_query()
		self.assertEqual(frappe.response.type, "binary")
		self.assertTrue(frappe.response.filename.endswith(".csv"))
		rows = frappe.safe_decode(frappe.response.filecontent).strip().splitlines()
		self.assertEqual(len(rows) - 1, frappe.db.count("Department"))
