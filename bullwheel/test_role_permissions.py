# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""What each Bullwheel role may do. See docs/ROLES.md."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
from frappe import client
from frappe.api import v2 as api_v2
from frappe.desk import reportview
from frappe.model.document import Document
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase, UnitTestCase

from bullwheel import role_permissions
from bullwheel.ascend.doctype.ascend_product.ascend_product import AscendProduct
from bullwheel.ascend.doctype.order_receipt.order_receipt import queue_add_or_increment_item
from bullwheel.ascend.doctype.product_price.product_price import set_swap_prices
from bullwheel.ascend.doctype.vendor.vendor import Vendor
from bullwheel.ascend.doctype.vendor_product.vendor_product import VendorProduct
from bullwheel.ascend.new_product_reconciliation import check_ascend, vendor_product_name
from bullwheel.ascend.product_lookup import resolve_scanned_product
from bullwheel.label_printing import print_labels
from bullwheel.overrides import list_permissions
from bullwheel.patches import reset_role_permission_overrides
from bullwheel.warehouse.stock_handler import check_in_item, check_out_item, get_product_locations

STAFF = "Warehouse Staff"
MANAGER = "Warehouse Manager"
SALES = "Barries Sales"

# R = read, W = write, C = create, D = delete. (Warehouse Staff, Warehouse Manager, Barries Sales)
# Changing a permission means changing it here, in the DocType's JSON and in docs/ROLES.md.
ROLE_PERMISSIONS = {
	"Warehouse Location": ("RWC", "RWCD", "RW"),
	"Label Printer": ("R", "RWCD", "R"),
	"Swap Tag Batch": ("RWC", "RWCD", "RWC"),
	"Order Receipt": ("RWC", "RWCD", ""),
	"New Product": ("RWC", "RWCD", "R"),
	"Bulk Product Import": ("RWC", "RWCD", ""),
	"Ski with Bindings": ("RWC", "RWCD", ""),
	"Product Price": ("RWC", "RWCD", "R"),
	"Product Pricing Rule": ("R", "R", ""),
	"Description Template": ("R", "RWCD", ""),
	"Ascend Product": ("R", "R", "R"),
	"Vendor": ("R", "R", ""),
	"Vendor Product": ("R", "R", ""),
	"Product Category": ("R", "R", "R"),
	"Zebra Printer Label": ("", "", ""),
	"Ascend User": ("", "", ""),
	"Bullwheel Settings": ("", "", ""),
	"SQL Server": ("", "", ""),
	"API Integration Settings": ("", "", ""),
}

# Staff may export only what the receiving workflow needs.
STAFF_EXPORTS = {"New Product", "Bulk Product Import"}

RIGHTS = {"R": "read", "W": "write", "C": "create", "D": "delete"}
NOT_RIGHTS = {"role", "permlevel", "if_owner"}


def shipped_permissions():
	"""{DocType: its permission rows} from the JSON file of every non-child Bullwheel DocType."""
	permissions = {}
	for path in Path(frappe.get_app_path("bullwheel")).glob("**/doctype/*/*.json"):
		definition = json.loads(path.read_text(encoding="utf-8"))
		if isinstance(definition, dict) and definition.get("doctype") == "DocType" and not definition.get("istable"):
			permissions[definition["name"]] = definition["permissions"]
	return permissions


def granted_rights(rows, role):
	"""Every right a role holds in a DocType's permission rows."""
	return {right for row in rows if row["role"] == role for right, value in row.items() if value and right not in NOT_RIGHTS}


class UnitTestShippedPermissions(UnitTestCase):
	def test_every_doctype_is_in_the_table(self):
		self.assertEqual(set(shipped_permissions()), set(ROLE_PERMISSIONS))

	def test_json_files_match_the_table(self):
		for doctype, rows in shipped_permissions().items():
			staff, manager, sales = ROLE_PERMISSIONS.get(doctype, ("", "", ""))
			for role, letters, may_export in (
				(STAFF, staff, doctype in STAFF_EXPORTS),
				(MANAGER, manager, True),
				(SALES, sales, False),
			):
				with self.subTest(doctype=doctype, role=role):
					expected = {RIGHTS[letter] for letter in letters}
					if letters:
						expected |= {"print", "report"} | ({"export"} if may_export else set())
					self.assertEqual(granted_rights(rows, role), expected)

	def test_manager_has_everything_staff_has(self):
		"""Frappe roles do not inherit, so a right given only to Staff would be missing for Managers."""
		for doctype, rows in shipped_permissions().items():
			with self.subTest(doctype=doctype):
				self.assertLessEqual(granted_rights(rows, STAFF), granted_rights(rows, MANAGER))


class UnitTestNavigation(UnitTestCase):
	def test_warehouse_roles_can_find_what_they_may_use(self):
		"""A DocType no sidebar or workspace links to looks like one the user has no access to."""
		linked = set()
		for pattern, table in (("*/sidebar/*/*.json", "items"), ("*/workspace/*/*.json", "shortcuts")):
			for path in Path(frappe.get_app_path("bullwheel")).glob(pattern):
				linked |= {row.get("link_to") for row in json.loads(path.read_text(encoding="utf-8")).get(table, [])}

		usable = {doctype for doctype, permissions in ROLE_PERMISSIONS.items() if any(permissions)}
		self.assertEqual(usable - linked, set())


class UnitTestOverrideWarning(UnitTestCase):
	def _warn(self, doctypes):
		with (
			patch.object(role_permissions, "overridden_doctypes", return_value=doctypes),
			patch.object(role_permissions.click, "secho") as secho,
		):
			role_permissions.warn_about_permission_overrides()
		return secho

	def test_overridden_doctypes_are_named(self):
		self.assertIn("Label Printer, Vendor", self._warn(["Label Printer", "Vendor"]).call_args.args[0])

	def test_nothing_is_printed_without_overrides(self):
		self._warn([]).assert_not_called()


class IntegrationTestResetOverridesPatch(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.savepoint("override_test")
		self.addCleanup(frappe.clear_cache)
		self.addCleanup(frappe.db.rollback, save_point="override_test")

	def override(self, doctype):
		"""Store a Custom DocPerm row, as Role Permissions Manager would."""
		frappe.get_doc({
			"doctype": "Custom DocPerm", "parent": doctype, "parenttype": "DocType", "parentfield": "permissions",
			"role": "System Manager", "permlevel": 0, "read": 1,
		}).insert(ignore_permissions=True)

	def test_only_bullwheel_overrides_are_reset(self):
		self.override("Label Printer")
		self.override("ToDo")

		with patch.object(reset_role_permission_overrides.click, "echo"):
			reset_role_permission_overrides.execute()

		self.assertEqual(role_permissions.overridden_doctypes(), [])
		self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "ToDo"}))


class IntegrationTestWarehouseRoles(IntegrationTestCase):
	"""Runs real tasks as a user holding only one role. Ascend and the printer are stubbed, and
	everything is rolled back. These fail on a site whose permissions are overridden."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.users = {}
		for key, roles in {"staff": [STAFF], "manager": [MANAGER], "sales": [SALES], "outsider": []}.items():
			email = f"bullwheel-role-test-{key}@example.com"
			user = frappe.get_doc({
				"doctype": "User", "email": email, "first_name": key, "send_welcome_email": 0,
				"user_type": "System User", "roles": [{"role": role} for role in roles],
			})
			user.insert(ignore_permissions=True)
			cls.users[key] = email

	def setUp(self):
		super().setUp()
		for stub in (
			patch.object(Vendor, "get_cached_value", return_value="1"),
			patch.object(Document, "_validate_links", lambda document: None),
			# Nothing here may outlive the test, whatever the code under test does.
			patch.object(frappe.db, "commit"),
		):
			stub.start()
			self.addCleanup(stub.stop)

		frappe.db.savepoint("role_test")
		self.addCleanup(frappe.db.rollback, save_point="role_test")
		self.addCleanup(frappe.set_user, "Administrator")

	def make(self, doctype, **values):
		"""Insert a record as Administrator."""
		with self.set_user("Administrator"):
			return frappe.get_doc({"doctype": doctype, **values}).insert()

	def make_new_product(self):
		"""Store a Pending New Product directly, since inserting one looks up Ascend."""
		product = frappe.get_doc({
			"doctype": "New Product", "name": "NP-ROLE-TEST", "vpn": "ROLE-TEST-1", "vendor": "Role Test Vendor",
			"status": "Pending", "entry_type": "New Product", "description": "Role test",
		})
		product.db_insert()
		return product

	def make_order(self, status=None, po="ROLE-TEST-PO"):
		order = self.make("Order Receipt", po=po, vendor="Role Test Vendor", vpn_prefix="RT")
		if status:
			order.db_set("order_status", status)
		return order

	def assert_allowed_for(self, allowed, task):
		"""Run a task as each user, expecting a PermissionError for everyone not in `allowed`."""
		for key, email in self.users.items():
			with self.subTest(user=key):
				frappe.db.savepoint("one_user")
				try:
					with self.set_user(email):
						if key in allowed:
							task()
						else:
							with self.assertRaises(frappe.PermissionError):
								task()
				finally:
					frappe.db.rollback(save_point="one_user")

	def test_create_a_shelf(self):
		self.assert_allowed_for(
			{"staff", "manager"},
			lambda: frappe.get_doc({"doctype": "Warehouse Location", "location_name": "Role Test Shelf"}).insert(),
		)

	def test_check_an_item_in_and_out(self):
		shelf = self.make("Warehouse Location", location_name="Role Test Shelf").name
		product = self.make_new_product().name

		self.assert_allowed_for({"staff", "manager", "sales"}, lambda: check_in_item(product, shelf, 2, "New Product"))

		with self.set_user(self.users["staff"]):
			check_in_item(product, shelf, 2, "New Product")
		self.assert_allowed_for({"staff", "manager", "sales"}, lambda: check_out_item(product, shelf, 1, "New Product"))

	def test_print_a_label(self):
		shelf = self.make("Warehouse Location", location_name="Role Test Shelf").name
		printer = self.make(
			"Label Printer", printer_name="Role Test Printer", connection_method="Browser", dpi=203,
			type="Direct Thermal", timeout=5,
		).name
		label = MagicMock()
		label.get.return_value = []
		label.render.return_value = "^XA^XZ"

		with patch("bullwheel.label_printing.get_label", return_value=label):
			self.assert_allowed_for(
				{"staff", "manager", "sales"},
				lambda: print_labels(printer, "warehouse_location", [{"name": shelf}], "Warehouse Location"),
			)

	def test_look_up_a_product(self):
		product = self.make_new_product()
		with patch.object(AscendProduct, "find_by_identifier", return_value=[]):
			self.assert_allowed_for(
				{"staff", "manager", "sales"},
				lambda: self.assertEqual(resolve_scanned_product(product.vpn)["name"], product.name),
			)
		self.assert_allowed_for({"staff", "manager", "sales"}, lambda: get_product_locations(product.name, "New Product"))

	def test_make_a_swap_tag_batch(self):
		self.assert_allowed_for(
			{"staff", "manager", "sales"},
			lambda: frappe.get_doc({"doctype": "Swap Tag Batch", "name": "Role Test Batch"}).insert(),
		)

	def test_receive_an_order(self):
		"""Staff may mark an order arrived, but only a Manager completes it."""

		order = self.make_order("Submitted")

		def apply(user, action):
			with self.set_user(self.users[user]):
				document = frappe.get_doc("Order Receipt", order.name)
				return apply_workflow(json.dumps(document.as_dict(), default=str), action).order_status

		for user in ("staff", "manager"):
			with self.subTest(user=user):
				frappe.db.savepoint("one_user")
				self.assertEqual(apply(user, "Mark Arrived"), "Arrived (Not Received)")
				frappe.db.rollback(save_point="one_user")

		with self.assertRaises(frappe.PermissionError):
			apply("outsider", "Mark Arrived")

		apply("staff", "Mark Arrived")
		with self.assertRaises(frappe.ValidationError):
			apply("staff", "Complete Receiving")
		self.assertEqual(apply("manager", "Complete Receiving"), "Received")

	def test_save_a_received_order(self):
		"""The workflow lets only a System Manager edit a Received order, and Frappe enforces that only
		in the browser. Marking rows exported is still allowed."""
		order = self.make_order("Received").name

		def save(**flags):
			document = frappe.get_doc("Order Receipt", order)
			document.flags.update(flags)
			document.shipping_charges = 25
			document.save()

		self.assert_allowed_for(set(), save)
		self.assert_allowed_for({"staff", "manager"}, lambda: save(marking_exported=True))
		save()  # As Administrator, who holds System Manager.

	def test_delete_an_order(self):
		"""Managers may delete an order until it is Received. Then only a System Manager may."""
		submitted = self.make_order("Submitted").name
		self.assert_allowed_for({"manager"}, lambda: frappe.delete_doc("Order Receipt", submitted))

		received = self.make_order("Received", po="ROLE-TEST-PO-2").name
		self.assert_allowed_for(set(), lambda: frappe.delete_doc("Order Receipt", received))
		frappe.delete_doc("Order Receipt", received)  # As Administrator, who holds System Manager.
		self.assertFalse(frappe.db.exists("Order Receipt", received))

	def test_rename_an_order(self):
		"""Renaming changes the PO number without saving, so it needs its own check."""
		submitted = self.make_order("Submitted").name
		received = self.make_order("Received", po="ROLE-TEST-PO-2").name

		def rename(name):
			return frappe.rename_doc("Order Receipt", name, "ROLE-TEST-PO-3", show_alert=False)

		for user in ("staff", "manager"):
			with self.subTest(user=user), self.set_user(self.users[user]):
				frappe.db.savepoint("one_user")
				self.assertEqual(rename(submitted), "ROLE-TEST-PO-3")
				frappe.db.rollback(save_point="one_user")

				with self.assertRaisesRegex(frappe.PermissionError, "no longer rename"):
					rename(received)

		with self.set_user(self.users["manager"]), self.assertRaisesRegex(frappe.PermissionError, "no longer merge into"):
			frappe.rename_doc("Order Receipt", submitted, received, merge=True, show_alert=False)

		self.assertEqual(rename(received), "ROLE-TEST-PO-3")  # As Administrator, who holds System Manager.

	def test_change_an_order(self):
		order = self.make_order().name
		with patch("frappe.enqueue") as enqueue:
			self.assert_allowed_for({"staff", "manager"}, lambda: queue_add_or_increment_item(order, "RT-1"))
			self.assertEqual(enqueue.call_count, 2)

			frappe.db.set_value("Order Receipt", order, "order_status", "Received")
			self.assert_allowed_for(set(), lambda: queue_add_or_increment_item(order, "RT-1"))

	def test_change_a_price(self):
		self.make("Product Price", product="ROLE-TEST-SKU", pricing_type="Ski Swap Price", price=10)
		self.assert_allowed_for({"staff", "manager"}, lambda: set_swap_prices({"ROLE-TEST-SKU": 12}))
		self.assert_allowed_for({"staff", "manager"}, lambda: set_swap_prices({"ROLE-TEST-NEW": 12}))

	def test_match_an_imported_new_product(self):
		"""Matching writes to other DocTypes (prices, shelves), which Staff must also be able to do."""
		product = self.make_new_product()
		imported = {vendor_product_name(product): frappe._dict(product="ROLE-TEST-SKU")}

		def match():
			self.assertEqual(check_ascend([product.name])["matched"], [product.name])

		with patch.object(VendorProduct, "get_bulk_values", return_value=imported):
			self.assert_allowed_for({"staff", "manager"}, match)

	def test_list_ascend_users(self):
		"""Every route to a list or count, including those that call Frappe's count directly and so
		skip the overrides in hooks.py. A count with filters would reveal the values filtered on."""

		def request(endpoint):
			# The parameters the desk's list view sends. Without `distinct`, a count fails before it
			# reaches the controller, but anyone can add it to the request.
			frappe.local.form_dict = frappe._dict(doctype="Ascend User", fields='["name"]', filters="[]", distinct="0")
			endpoint()

		for endpoint in (
			list_permissions.get,
			list_permissions.get_list,
			list_permissions.get_count,
			reportview.get_count,
			lambda: client.get_count("Ascend User", filters={"name": ["like", "a%"]}),
			lambda: api_v2.count("Ascend User"),
		):
			self.assert_allowed_for(set(), lambda endpoint=endpoint: request(endpoint))

	def test_edit_a_description_template(self):
		template = self.make("Description Template", template_name="Role Test Template", template="{{ doc.brand }}").name

		def edit():
			document = frappe.get_doc("Description Template", template)
			document.template = "{{ doc.brand }} {{ doc.size }}"
			document.save()

		self.assert_allowed_for({"manager"}, edit)
		self.assert_allowed_for({"manager"}, lambda: frappe.delete_doc("Description Template", template))
