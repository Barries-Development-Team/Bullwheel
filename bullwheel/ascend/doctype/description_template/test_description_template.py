# Copyright (c) 2026, Barrie's Ski and Sports and Contributors
# See license.txt

"""Unit tests for DescriptionTemplate.render — pure Jinja rendering, no DB dependency."""

import json

import frappe
from frappe.tests import UnitTestCase

from bullwheel.install import STARTER_TEMPLATES_PATH


class UnitTestDescriptionTemplate(UnitTestCase):
	def test_render_substitutes_fields(self):
		template = frappe.get_doc({
			"doctype": "Description Template",
			"template_name": "Test Template",
			"template": "{{ doc.brand }} {{ doc.style_name }}",
		})
		product = frappe._dict({"brand": "Rossignol", "style_name": "Experience 88"})

		self.assertEqual(template.render(product), "Rossignol Experience 88")

	def test_render_collapses_whitespace_left_by_conditionals(self):
		template = frappe.get_doc({
			"doctype": "Description Template",
			"template_name": "Test Template",
			"template": "{{ doc.brand }}\n{% if doc.color %}{{ doc.color }}{% endif %}\n{{ doc.size }}",
		})
		product = frappe._dict({"brand": "Rossignol", "color": None, "size": "170cm"})

		self.assertEqual(template.render(product), "Rossignol 170cm")

	def test_render_cannot_reach_frappe(self):
		template = frappe.get_doc({
			"doctype": "Description Template",
			"template_name": "Test Template",
			"template": "{{ frappe.db.sql('select 1') }}",
		})

		with self.assertRaises(frappe.ValidationError):
			template.render(frappe._dict())

	def test_render_blocks_unsafe_attributes(self):
		template = frappe.get_doc({
			"doctype": "Description Template",
			"template_name": "Test Template",
			"template": "{{ doc.__class__.__mro__ }}",
		})

		with self.assertRaises(frappe.ValidationError):
			template.render(frappe._dict())

	def test_every_starter_template_renders(self):
		with open(STARTER_TEMPLATES_PATH) as starter_file:
			starter_templates = json.load(starter_file)
		product = frappe._dict({"brand": "Rossignol", "style_name": "Experience 88"})

		for values in starter_templates:
			with self.subTest(template=values["template_name"]):
				self.assertIn("Rossignol", frappe.get_doc(values).render(product))
