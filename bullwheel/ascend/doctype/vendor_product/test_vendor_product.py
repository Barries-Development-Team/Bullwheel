# Copyright (c) 2026, Barrie's Ski and Sports and Contributors
# See license.txt

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from bullwheel.ascend.doctype.vendor_product.vendor_product import (
	PART_NUMBER_LIMIT,
	_build_vpn,
	generate_vpn,
)

VENDOR_MODULE = 'bullwheel.ascend.doctype.vendor_product.vendor_product'
TEST_VENDOR_ID = '00000000-0000-0000-0000-000000000001'  # Vendors.ID is a uniqueidentifier in Ascend.


# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]



class IntegrationTestVendorProduct(IntegrationTestCase):
	"""
	Integration tests for VendorProduct.
	Use this class for testing interactions between multiple components.
	"""

	pass


# ─── generate_vpn — PART_NUMBER_LIMIT enforcement ──────────────────────────────


class UnitTestGenerateVpnCharacterLimit(UnitTestCase):
	"""Every test here runs against a mocked MSSQLDatabase. Unit tests must never reach the live
	Ascend SQL Server, so the patches are started in setUp for the whole class rather than per test."""

	def setUp(self):
		"""Replace the Ascend connection with a mock that reports no existing VendorProducts row."""
		self.fake_database = MagicMock()
		self.fake_database.__enter__.return_value = self.fake_database
		self.fake_database.sql.return_value = []

		for target, replacement in (
			('MSSQLDatabase', MagicMock(return_value=self.fake_database)),
			('get_default_ascend_database', MagicMock(return_value=None)),
		):
			patcher = patch(f'{VENDOR_MODULE}.{target}', replacement)
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_model_is_truncated_to_fit_the_limit(self):
		"""A VPN over PART_NUMBER_LIMIT gets "model" trimmed by exactly the overage, since prefix and
		brand are already at or below their minimums."""
		result = generate_vpn(vendor_id=TEST_VENDOR_ID, vpn_prefix='AB', brand='CD', model='M' * 50)

		expected = f"AB-CdM{'m' * 15}-1"
		self.assertEqual(len(expected), PART_NUMBER_LIMIT)
		self.assertEqual(result, expected)
		self.fake_database.sql.assert_called_once()

	def test_long_prefix_is_shortened_to_fit_the_limit(self):
		"""An oversized prefix is the only component above its minimum, so it alone is shortened."""
		result = generate_vpn(vendor_id=TEST_VENDOR_ID, vpn_prefix='A' * 50, brand='CD', model='M')

		expected = f"{'A' * 17}-CdM-1"
		self.assertEqual(len(expected), PART_NUMBER_LIMIT)
		self.assertEqual(result, expected)

	def test_build_raises_when_components_at_minimum_still_exceed_the_limit(self):
		"""Once every component is at its minimum the counter can still push the VPN over the limit
		(it is never truncated); that must raise instead of returning an oversized PartNumber."""
		parts = {name: 'X' * 10 for name in ('vpn_prefix', 'brand', 'model', 'color', 'size')}
		with self.assertRaises(ValueError):
			_build_vpn(parts, counter=10 ** 8)

	def test_generate_vpn_turns_an_unfittable_vpn_into_a_validation_error(self):
		"""generate_vpn surfaces _build_vpn's ValueError as a frappe.ValidationError for the form."""
		with (
			patch(f'{VENDOR_MODULE}._build_vpn', side_effect=ValueError('too long')),
			self.assertRaises(frappe.ValidationError),
		):
			generate_vpn(vendor_id=TEST_VENDOR_ID, vpn_prefix='AB', brand='CD', model='M')
