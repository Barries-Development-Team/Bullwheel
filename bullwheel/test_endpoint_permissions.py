# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Whitelisted endpoints must refuse a user who lacks the permission, before doing any work."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from bullwheel.ascend import product_lookup
from bullwheel.ascend.doctype.ascend_product import ascend_product
from bullwheel.ascend.doctype.bulk_product_import import bulk_product_import
from bullwheel.ascend.doctype.new_product import new_product
from bullwheel.ascend.doctype.order_receipt import order_receipt
from bullwheel.ascend.doctype.product_price import product_price
from bullwheel.ascend.doctype.vendor_product import vendor_product
from bullwheel.overrides import list_permissions
from bullwheel.warehouse import stock_handler

ORDER_RECEIPT = "bullwheel.ascend.doctype.order_receipt.order_receipt"

# (endpoint, arguments, the first permission it must ask for)
GUARDED_ENDPOINTS = [
	(order_receipt.scan_item, ("0123", "Acme"), ("Vendor Product", "read")),
	(order_receipt.get_vendor_id, ("Acme",), ("Vendor", "read")),
	(order_receipt.queue_update_table, ("PO-1", "order_items", "add"), ("Order Receipt", "write")),
	(order_receipt.queue_add_or_increment_item, ("PO-1", "VPN"), ("Order Receipt", "write")),
	(order_receipt.stage_existing_product, ("PO-1", "VPN", 5, "SKU"), ("Order Receipt", "write")),
	(order_receipt.export_received_batch, ("PO-1", 0), ("Order Receipt", "write")),
	(order_receipt.export_received_batch, ("PO-1", 1), ("Order Receipt", "write")),
	(ascend_product.get_values, ("SKU", ["description"]), ("Ascend Product", "read")),
	(bulk_product_import.get_pending_products, ("Acme",), ("New Product", "read")),
	(new_product.generate_description, ("Template", {}), ("Description Template", "read")),
	(new_product.compute_swap_and_online_price, (100.0, "Rule"), ("Product Pricing Rule", "read")),
	(product_price.get_swap_prices, (["SKU"],), ("Product Price", "read")),
	(product_price.set_swap_prices, ({"SKU": 5},), ("Product Price", "write")),
	(vendor_product.generate_vpn, (1, "AB", "Brand", "Model"), ("Vendor Product", "read")),
	(vendor_product.vendor_product_match_count, (1, "VPN"), ("Vendor Product", "read")),
	(product_lookup.resolve_scanned_product, ("0123",), ("Ascend Product", "read")),
	(stock_handler.get_product_locations, ("SKU",), ("Warehouse Location", "read")),
]


class UnitTestGuardedEndpoints(UnitTestCase):
	def test_endpoint_refuses_without_permission(self):
		for endpoint, arguments, expected in GUARDED_ENDPOINTS:
			with self.subTest(endpoint=endpoint.__name__):
				with (
					patch("frappe.has_permission", side_effect=frappe.PermissionError) as has_permission,
					patch("frappe.enqueue") as enqueue,
				):
					with self.assertRaises(frappe.PermissionError):
						endpoint(*arguments)
				self.assertEqual(has_permission.call_args.args[:2], expected)
				enqueue.assert_not_called()


class UnitTestVirtualDocTypeLists(UnitTestCase):
	def _list(self, doctype, endpoint):
		with (
			patch.object(frappe.local, "form_dict", frappe._dict(doctype=doctype)),
			patch("frappe.only_has_select_perm", return_value=False),
			patch("frappe.has_permission", side_effect=frappe.PermissionError),
			patch(f"bullwheel.overrides.list_permissions.reportview.{endpoint.__name__}") as original,
		):
			original.return_value = "rows"
			try:
				return endpoint()
			finally:
				self.original_called = original.called

	def test_virtual_doctype_needs_permission(self):
		for endpoint in (list_permissions.get, list_permissions.get_list, list_permissions.get_count):
			with self.subTest(endpoint=endpoint.__name__):
				with self.assertRaises(frappe.PermissionError):
					self._list("Ascend User", endpoint)
				self.assertFalse(self.original_called)

	def test_regular_doctype_is_left_to_frappe(self):
		self.assertEqual(self._list("Label Printer", list_permissions.get), "rows")

	def test_hooks_route_every_list_endpoint(self):
		for name in ("get", "get_list", "get_count"):
			self.assertEqual(
				frappe.override_whitelisted_method(f"frappe.desk.reportview.{name}"),
				f"bullwheel.overrides.list_permissions.{name}",
			)


class UnitTestRequireEditableStatus(UnitTestCase):
	def _check(self, status, roles):
		states = [
			SimpleNamespace(state="Submitted", allow_edit="Warehouse Staff"),
			SimpleNamespace(state="Submitted", allow_edit="Warehouse Manager"),
			SimpleNamespace(state="Received", allow_edit="System Manager"),
		]
		with (
			patch(f"{ORDER_RECEIPT}.get_workflow_name", return_value="Workflow"),
			patch(f"{ORDER_RECEIPT}.get_workflow", return_value=SimpleNamespace(states=states)),
			patch("frappe.get_roles", return_value=roles),
		):
			order_receipt._require_editable_status(status)

	def test_received_order_is_locked_for_warehouse_roles(self):
		for role in ("Warehouse Staff", "Warehouse Manager"):
			with self.subTest(role=role), self.assertRaises(frappe.PermissionError):
				self._check("Received", [role])

	def test_edit_roles_may_change_the_order(self):
		self._check("Submitted", ["Warehouse Staff"])
		self._check("Submitted", ["Warehouse Manager"])
		self._check("Received", ["System Manager"])
