# Copyright (c) 2026, Barrie's Ski and Sports and Contributors
# See license.txt

"""Tests that save Warehouse Locations through Frappe's real save path (doc.save), with only Ascend
stubbed. A Frappe update that changes how links are validated fails here."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from bullwheel.ascend import virtual_doctype_base
from bullwheel.ascend.doctype.ascend_product.ascend_product import AscendProduct

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]

ASCEND_SKUS = ("TEST-SKU-1", "TEST-SKU-2")


def _get_bulk_values(names, fieldnames):
	"""Stand in for AscendProduct.get_bulk_values, with ASCEND_SKUS as the only products."""
	return {name: frappe._dict(name=name) for name in names if name in ASCEND_SKUS}


class IntegrationTestWarehouseLocation(IntegrationTestCase):
	"""Saves locations with inventory rows, and rolls everything back after each test."""

	def setUp(self):
		super().setUp()
		for stub in (
			patch.object(AscendProduct, "get_bulk_values", side_effect=_get_bulk_values),
			patch.object(AscendProduct, "find_by_identifier", return_value=[]),
			patch.object(AscendProduct, "get_values", return_value=frappe._dict(description="Test ski", upc="1")),
			# Any Ascend lookup not stubbed above fails here instead of reaching SQL Server.
			patch.object(virtual_doctype_base, "get_default_ascend_database"),
			patch.object(virtual_doctype_base, "MSSQLDatabase", side_effect=AssertionError("Unmocked Ascend query")),
		):
			stub.start()
			self.addCleanup(stub.stop)

		frappe.db.savepoint("warehouse_location_test")
		self.addCleanup(frappe.db.rollback, save_point="warehouse_location_test")

	def make_location(self, name, rows=(), **values):
		"""Insert a location holding one inventory row per (product type, product) pair in `rows`."""
		return frappe.get_doc({
			"doctype": "Warehouse Location",
			"location_name": name,
			"location_inventory_quantities": [
				{"product_type": product_type, "product": product, "quantity": 1} for product_type, product in rows
			],
			**values,
		}).insert()

	def test_save_with_inventory_rows(self):
		"""Rows of both product types survive an insert, then a save that edits and adds rows."""
		# Stored directly, since inserting a New Product looks up Ascend.
		frappe.get_doc({
			"doctype": "New Product", "name": "NP-LOCATION-TEST", "vpn": "LOCATION-TEST-1", "vendor": "Test Vendor",
			"status": "Pending", "entry_type": "New Product", "description": "Location test",
		}).db_insert()
		self.make_location("Test Shelf", [("Ascend Product", "TEST-SKU-1"), ("New Product", "NP-LOCATION-TEST")])

		location = frappe.get_doc("Warehouse Location", "Test Shelf")
		location.location_inventory_quantities[0].quantity = 5
		location.append("location_inventory_quantities", {"product": "TEST-SKU-2", "quantity": 2})
		location.save()

		location.reload()
		self.assertEqual(
			[(row.product_type, row.product, row.quantity) for row in location.location_inventory_quantities],
			[
				("Ascend Product", "TEST-SKU-1", 5),
				("New Product", "NP-LOCATION-TEST", 1),
				("Ascend Product", "TEST-SKU-2", 2),
			],
		)

	def test_save_rejects_an_unknown_product(self):
		location = self.make_location("Test Shelf", [("Ascend Product", "TEST-SKU-1")])
		location.append("location_inventory_quantities", {"product": "NO-SUCH-SKU", "quantity": 1})
		with self.assertRaisesRegex(frappe.LinkValidationError, "Row #2: Product ID: NO-SUCH-SKU"):
			location.save()

	def test_save_rejects_an_unknown_parent(self):
		"""Frappe still checks the location's own links."""
		location = self.make_location("Test Shelf", [("Ascend Product", "TEST-SKU-1")])
		location.parent_warehouse_location = "No Such Location"
		with self.assertRaisesRegex(frappe.LinkValidationError, "No Such Location"):
			location.save()

	def test_move_to_another_group(self):
		"""The old and new parent are two links to one DocType, which is when Frappe reads link
		values in bulk and hands them to get_invalid_links."""
		self.make_location("Test Aisle A", is_group=1)
		self.make_location("Test Aisle B", is_group=1)
		location = self.make_location(
			"Test Shelf", [("Ascend Product", "TEST-SKU-1")], parent_warehouse_location="Test Aisle A"
		)
		location.parent_warehouse_location = "Test Aisle B"
		location.save()

		aisle = frappe.get_doc("Warehouse Location", "Test Aisle B")
		self.assertEqual([child.name for child in aisle.get_children()], ["Test Shelf"])
