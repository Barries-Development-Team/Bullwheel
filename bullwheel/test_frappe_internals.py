# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Checks on the Frappe internals that Bullwheel overrides or patches, which any Frappe release may
change without notice. The overrides accept arguments they do not know, so a new one cannot break
saving; the signature tests then fail, so the change is still reviewed.

See "What Bullwheel depends on" in docs/FRAPPE_UPGRADE_STABILITY.md for the full list of internals."""

import inspect
from unittest.mock import patch

import frappe
from frappe.model.document import Document
from frappe.tests import UnitTestCase

from bullwheel.monkey_patches import virtual_link_title


def signature_without_annotations(function) -> str:
	"""Return a function's parameters and defaults as text. Type annotations are left out because
	changing one cannot break a caller."""
	signature = inspect.signature(function)
	parameters = [
		parameter.replace(annotation=inspect.Parameter.empty) for parameter in signature.parameters.values()
	]
	return str(signature.replace(parameters=parameters, return_annotation=inspect.Signature.empty))


class UnitTestReviewedSignatures(UnitTestCase):
	"""Each signature below was last reviewed against Frappe v16.67.1. When a test fails, read what
	changed in Frappe, adjust the Bullwheel code it names if needed, then update the signature."""

	def assert_reviewed(self, function, reviewed_signature, used_by):
		"""Fail with instructions when `function` no longer has the signature last reviewed."""
		self.assertEqual(
			signature_without_annotations(function),
			reviewed_signature,
			f"Frappe changed {function.__qualname__}. Review {used_by}, then update this signature.",
		)

	def test_get_invalid_links(self):
		self.assert_reviewed(
			Document.get_invalid_links,
			"(self, is_submittable=False, prefetched=None)",
			"WarehouseLocation.get_invalid_links and LocationInventory.get_invalid_links",
		)

	def test_validate_workflow(self):
		self.assert_reviewed(Document.validate_workflow, "(self)", "OrderReceipt.validate_workflow")

	def test_database_get_value(self):
		"""Bullwheel replaces Database.get_value, so the original is read from the patch module."""
		self.assert_reviewed(
			virtual_link_title._original_get_value,
			"(self, doctype, filters=None, fieldname='name', ignore=False, as_dict=False, debug=False, "
			"order_by='KEEP_DEFAULT_ORDERING', cache=False, for_update=False, *, run=True, pluck=False, "
			"distinct=False, skip_locked=False, wait=True)",
			"_patched_get_value in monkey_patches/virtual_link_title.py",
		)

	def test_database_get_values(self):
		"""Bullwheel replaces Database.get_values, so the original is read from the patch module."""
		self.assert_reviewed(
			virtual_link_title._original_get_values,
			"(self, doctype, filters=None, fieldname='name', ignore=False, as_dict=False, debug=False, "
			"order_by='KEEP_DEFAULT_ORDERING', update=None, cache=False, for_update=False, *, run=True, "
			"pluck=False, distinct=False, limit=None, skip_locked=False, wait=True)",
			"_patched_get_values in monkey_patches/virtual_link_title.py",
		)


class UnitTestOverridesAcceptNewArguments(UnitTestCase):
	"""An argument that a future Frappe release adds must reach Frappe's own method, not raise a
	TypeError in the override."""

	def test_warehouse_location_get_invalid_links(self):
		location = frappe.new_doc("Warehouse Location")
		with patch.object(Document, "get_invalid_links", return_value=([], [])) as original:
			self.assertEqual(location.get_invalid_links(True, added_by_frappe=1), ([], []))
		original.assert_called_once_with(True, added_by_frappe=1)

	def test_location_inventory_get_invalid_links(self):
		row = frappe.new_doc("Location Inventory")
		self.assertEqual(row.get_invalid_links(True, added_by_frappe=1), ([], []))

	def test_order_receipt_validate_workflow(self):
		order = frappe.new_doc("Order Receipt")
		with patch.object(Document, "validate_workflow") as original:
			order.validate_workflow(True, added_by_frappe=1)
		original.assert_called_once_with(True, added_by_frappe=1)
