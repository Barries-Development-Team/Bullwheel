# Copyright (c) 2026, Barrie's Ski and Sports and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from bullwheel.label_printing.doctype.label_printer.label_printer import normalize_ip_address


class UnitTestNormalizeIPAddress(UnitTestCase):
	"""Unit tests for normalize_ip_address."""

	def test_leading_zeros_are_removed_from_each_octet(self):
		"""Padded octets are read as decimal, and an all-zero octet keeps one zero."""
		self.assertEqual(normalize_ip_address("192.168.010.178"), "192.168.10.178")
		self.assertEqual(normalize_ip_address("010.000.000.089"), "10.0.0.89")
		self.assertEqual(normalize_ip_address(" 192.168.010.178 "), "192.168.10.178")

	def test_other_values_are_unchanged(self):
		"""Normal addresses, hostnames and empty values pass through."""
		for address in ("192.168.10.178", "10.0.0.100", "warehouse-pc-01", "printer.010.local", "", None):
			self.assertEqual(normalize_ip_address(address), address)


class IntegrationTestLabelPrinter(IntegrationTestCase):
	"""Integration tests for saving a Label Printer."""

	def test_addresses_are_normalized_on_save(self):
		"""Both address fields are stored without leading zeros, on insert and on update."""
		printer = frappe.get_doc(
			{
				"doctype": "Label Printer",
				"printer_name": "_Test Padded Address Printer",
				"connection_method": "Network",
				"ip": "192.168.010.178",
				"connected_computer_address": "192.168.010.020",
			}
		).insert()
		self.assertEqual(printer.db_get("ip"), "192.168.10.178")
		self.assertEqual(printer.db_get("connected_computer_address"), "192.168.10.20")

		printer.ip = "192.168.001.005"
		printer.save()
		self.assertEqual(printer.db_get("ip"), "192.168.1.5")
