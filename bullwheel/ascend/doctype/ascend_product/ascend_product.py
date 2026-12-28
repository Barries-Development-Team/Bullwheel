# Copyright (c) 2026, Barrie's Ski and Sports and contributors
# For license information, please see license.txt

"""Ascend Product virtual DocType — reference implementation of the framework.

This controller demonstrates the Virtual DocType framework: it declares only
TABLE_NAME, JOIN_CONFIG and SCHEMA_CONFIG, and inherits all query logic
(load_from_db, get_list, get_count, get_values, ordering, write guards) from
AbstractVirtualDocType. SCHEMA_CONFIG is the single source of truth — the SELECT
projection, WHERE/ORDER BY column resolution, the alternate-name widening, and the
linked-id pairing used on save are all derived from it.

See documentation/VIRTUAL_DOCTYPE_DEVELOPMENT.md for the full workflow, and
bullwheel/ascend/schema_config.py for every field config option.
"""

import json

import frappe

from bullwheel.ascend.virtual_doctype_base import AbstractVirtualDocType


class AscendProduct(AbstractVirtualDocType):
	"""Virtual DocType mapping the Ascend RMS `Products` table."""

	TABLE_NAME = "Products"

	# 'category' displays the joined column cat.Topic; its foreign key is Products.TopicID
	# (mapped to 'category_id'). Both are read-only: Bullwheel never writes to Ascend.
	#
	# 'upc' and 'vendor_part_numbers' are marked alternate_name, so a product can be loaded and
	# Link-resolved by UPC or by any vendor's part number in addition to its Store SKU primary
	# key. A Store SKU match beats a UPC match, which beats a part number match.
	#
	# 'vendor_part_numbers' is a related field: VendorProducts holds one row per vendor of a
	# product, so it is read through subqueries rather than JOINed (a JOIN would repeat the
	# product once per vendor). It displays as a comma-separated list.
	SCHEMA_CONFIG = {
		'name':                      {'column': 'Store UPC', 'cache': False},
		'id':                        {'column': 'ID', 'cache': True},
		'category':                  {'table': 'cat', 'column': 'Topic'},
		'category_id':               {'column': 'TopicID'},
		'description':               {'column': 'Description', 'cache': True},
		'price':                     {'column': 'Price', 'cache': True},
		'estimated_cost':            {'column': 'EstCost', 'cache': True},
		'quantity':                  {'column': 'Quantity'},
		'reorder_level':             {'column': 'ReorderLevel'},
		'maximum':                   {'column': 'Maximum'},
		'commission':                {'column': 'Commission'},
		'upc':                       {'column': 'UPC', 'alternate_name': True},
		'vendor_part_numbers':       {'table': 'VendorProducts', 'column': 'PartNumber',
		                              'foreign_key': 'ProductID', 'references': 'ID', 'alternate_name': True},
		'manufacturers_part_number': {'column': 'MfgrPartNo'},
		'reconciled':                {'column': 'Reconciled'},
		'store_sku':                 {'column': 'Store UPC'},
		'keyword':                   {'column': 'Keyword'},
		'location':                  {'column': 'Location'},
		'brand':                     {'column': 'Brand'},
		'color':                     {'column': 'Color'},
		'size':                      {'column': 'Size'},
		'other':                     {'column': 'Other'},
		'division':                  {'column': 'Division'},
		'e_commerce':                {'column': 'eCommerce'},
		'min2':                      {'column': 'Min2'},
		'max2':                      {'column': 'Max2'},
		'no_label':                  {'column': 'NoLabel'},
		'non_inventory':             {'column': 'NonInventory'},
		'appt_length':               {'column': 'ApptLength'},
		'creator_id':                {'column': 'CreatorID', 'cache': True},
		'modified_by':               {'column': 'ModifierID'},
		'date_created':              {'column': 'DateCreated', 'cache': True},
		'modified':                  {'column': 'DateModified'},
		'hide':                      {'column': 'Hide'},
		'loc_from_id':               {'column': 'LocFromID'},
		'dol_com':                   {'column': 'DolCom'},
		'average_cost':              {'column': 'AvgCost'},
		'comments':                  {'column': 'Comments'},
		'date_qty_chng':             {'column': 'DateQtyChng'},
		'print_labels_by_division':  {'column': 'PrintLabelsByDivision'},
		'row_version':               {'column': 'Row_Version'},
		'date_reconciled':           {'column': 'DateReconciled'},
		'modifier_location_id':      {'column': 'ModifierLocationID'},
		'last_cost':                 {'column': 'LastCost'},
		'concurrency_token':         {'column': 'ConcurrencyToken'},
		'has_pending_delta':         {'column': 'HasPendingDelta'},
		'style_name':                {'column': 'StyleName'},
		'style_number':              {'column': 'StyleNumber'},
		'season':                    {'column': 'Season'},
		'year':                      {'column': 'Year'},
		'gender':                    {'column': 'Gender'},
	}

	JOIN_CONFIG = [
		{
			"join":  "LEFT JOIN",                          # JOIN type
			"table": "Categories",                         # Table to join
			"alias": "cat",                                # Optional alias
			"on":    "Products.TopicID = cat.ID",          # Full ON condition
		},
		{
			"join":  "LEFT JOIN",
			"table": "Users",
			"alias": "modifier", # Can't use "user" since it's a reserved keyword.
			"on":    "Products.ModifierID = modifier.ID",
		}
	]

	# Swap and Online price display fields are virtual and not stored in the Ascend database,
	# so we need to fetch them from the Product Price DocType.

	@property
	def swap_price(self):
		return frappe.db.get_value('Product Price', f'PRICE-SWAP-{self.name}', 'price')

	@property
	def online_price(self):
		return frappe.db.get_value('Product Price', f'PRICE-ONLINE-{self.name}', 'price')


@frappe.whitelist()
def get_values(name: str, fields) -> frappe._dict | None:
	"""Helper function to call the get_values method of AscendProduct class."""
	frappe.has_permission("Ascend Product", "read", throw=True)
	if type(fields) is str:
		fields = json.loads(fields)
	return AscendProduct.get_values(name, fields)