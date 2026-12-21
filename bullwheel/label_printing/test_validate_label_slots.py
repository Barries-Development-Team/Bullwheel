# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Unit tests for the label slot validation run before every migrate.

No database dependency: apart from the check of the real app, each test validates a small
app directory written to a temporary folder."""

import json
import tempfile
from pathlib import Path

import frappe
from frappe.tests import UnitTestCase

from bullwheel.label_printing.validate_label_slots import (
	HTML_BLOCK_FIXTURE_PATH,
	SETTINGS_PATH,
	configured_label_slots,
	referenced_label_slots,
	validate_label_slots,
)


class TestRealApp(UnitTestCase):
	def test_every_slot_used_in_bullwheel_is_configured(self):
		"""The shipped code passes, so a mistyped slot fails the test run before a deploy."""
		validate_label_slots()

	def test_current_slots_are_discovered(self):
		"""Both scans see the existing label types, so validation is not passing vacuously."""
		current_slots = {
			"ascend_tag", "bss_tag", "charger_tag", "online_tag", "swap_tag", "warehouse_location",
		}
		self.assertLessEqual(current_slots, configured_label_slots())
		self.assertLessEqual(current_slots, set(referenced_label_slots()))

	def test_swap_tag_block_is_scanned(self):
		"""Custom HTML Block scripts live in a fixture and are scanned too."""
		self.assertIn("Custom HTML Block 'Swap Tag Block'", referenced_label_slots()["swap_tag"])


class TestValidateLabelSlots(UnitTestCase):
	def setUp(self):
		"""Create an empty app whose Bullwheel Settings has one label field, swap_tag."""
		temporary_directory = tempfile.TemporaryDirectory()
		self.addCleanup(temporary_directory.cleanup)
		self.app_path = Path(temporary_directory.name)
		self.write(
			SETTINGS_PATH,
			json.dumps(
				{
					"fields": [
						{"fieldname": "labels_section", "fieldtype": "Section Break"},
						{"fieldname": "default_database", "fieldtype": "Link", "options": "SQL Server"},
						{"fieldname": "swap_tag", "fieldtype": "Link", "options": "Zebra Printer Label"},
					]
				}
			),
		)

	def write(self, relative_path, content):
		"""Write a file into the temporary app, creating its directories."""
		path = self.app_path / relative_path
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(content, encoding="utf-8")

	def test_only_label_links_are_slots(self):
		"""Links to other DocTypes and layout fields are not label slots."""
		self.assertEqual(configured_label_slots(self.app_path), {"swap_tag"})

	def test_unknown_slots_are_all_reported_with_their_location(self):
		"""Every unknown slot is named in one error, along with the file using it."""
		self.write("public/js/first.js", "print({ slot: 'bogus_tag' });")
		self.write("public/js/second.js", "print({ slot: 'other_tag' });")
		with self.assertRaises(frappe.ValidationError) as context:
			validate_label_slots(self.app_path)
		for expected_text in ("bogus_tag", "public/js/first.js", "other_tag", "public/js/second.js"):
			self.assertIn(expected_text, str(context.exception))

	def test_added_settings_field_makes_a_slot_valid(self):
		"""A slot passes as soon as the settings JSON has its field, before any migrate."""
		self.write("public/js/print.js", "print({ slot: 'swap_tag' });")
		validate_label_slots(self.app_path)

	def test_every_literal_form_is_found(self):
		"""Quote styles, property and variable forms, HTML blocks and Python constants count."""
		self.write("one.js", "print({ slot: 'single' }); print({ slot: \"double\" }); const slot = 'variable';")
		self.write("printing.py", 'RENTAL_SLOT = "constant"\n')
		self.write(HTML_BLOCK_FIXTURE_PATH, json.dumps([{"name": "Block", "script": "const slot = 'block';"}]))
		self.assertEqual(
			set(referenced_label_slots(self.app_path)), {"single", "double", "variable", "constant", "block"}
		)

	def test_variables_build_output_and_tests_are_ignored(self):
		"""A slot passed through a variable, bundled output, and test files are not usages."""
		self.write("one.js", "print({ slot: slot }); print({ slot });")
		self.write("public/dist/js/bundle.js", "print({ slot: 'stale_tag' });")
		self.write("test_printing.py", 'FAKE_SLOT = "fake_tag"\n')
		self.assertEqual(referenced_label_slots(self.app_path), {})
