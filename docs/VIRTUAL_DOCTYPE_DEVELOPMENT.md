---
title: Virtual DocTypes
parent: Developing
nav_order: 1
---

# Virtual DocTypes

A virtual DocType shows an Ascend table as a normal Frappe DocType, with lists, forms and Link fields,
without copying any data. A controller describes the table in one dictionary, `SCHEMA_CONFIG`, and
inherits everything else from `AbstractVirtualDocType`.

Virtual DocTypes are **read-only**. Bullwheel never writes to Ascend: saving or deleting one raises an
error, and the SQL Server login needs only `SELECT`. New products go through
[New Product](RECEIVING_FLOW.md#new-products) instead.

| DocType | Ascend table | `name` | Can also be found by |
|---|---|---|---|
| Ascend Product | `Products` | Store SKU (`[Store UPC]`) | UPC, vendor part number |
| Vendor Product | `VendorProducts` | `<part number> (<vendor>)` | |
| Vendor | `Vendors` | Vendor name | |
| Product Category | `Categories` | Category name (`Topic`) | |
| Ascend User | `Users` | `EmployeeId`. Users without one are left out | |

| Code (under `bullwheel/ascend/`) | Role |
|---|---|
| `virtual_doctype_base.py` | `AbstractVirtualDocType`: builds and runs every query |
| `schema_config.py` | The `SCHEMA_CONFIG` options, and how they are checked |
| `validate_virtual_doctypes.py` | Checks every controller before each migrate |
| `schema_introspection.py` | Reads column names from SQL Server |
| `doctype/ascend_product/ascend_product.py` | The fullest example |

## Adding a virtual DocType

### 1. Look up the columns

```bash
bench --site <site> introspect-schema --table Products --suggest --primary-key "Store UPC"
```

This prints each column's name, type and length. `--suggest` adds a starter `SCHEMA_CONFIG`, and
`--primary-key` includes its `name` entry. Add `--join-table <Table>` for each table you plan to join.
The command uses the Default Ascend Database unless you pass `--server <SQL Server record>`.

### 2. Write the controller

```python
from bullwheel.ascend.virtual_doctype_base import AbstractVirtualDocType


class AscendThing(AbstractVirtualDocType):
	TABLE_NAME = "Things"
	SCHEMA_CONFIG = {
		'name':         {'column': 'Thing Code'},
		'thing_code':   {'column': 'Thing Code'},
		'id':           {'column': 'ID', 'cache': True},
		'description':  {'column': 'Description'},
		'date_created': {'column': 'DateCreated', 'cache': True},
	}
```

`name` is the record's identifier in Frappe. It must be unique and must not change.

### 3. Create the DocType

Create it in the DocType editor with these settings:

- **Is Virtual** checked.
- **Fieldnames** that match the `SCHEMA_CONFIG` keys. Do not add a `name` field.
- **Auto Name** either empty, or `field:<fieldname>` where that field uses the same column as `name`
  (`field:thing_code` above). With any other field, Frappe overwrites that field's value with the name.
- **Every field read-only**, and permissions limited to read, report, print and export.
- **Title Field** set to something readable, such as `description`.

Then add the DocType to the permission table. See
[Changing a permission, or adding a DocType](ROLES.md#changing-a-permission-or-adding-a-doctype).

### 4. Migrate and check

Run `bench --site <site> migrate`. Check that the list loads, sorts and filters, and that a Link field to
the DocType finds records.

## `SCHEMA_CONFIG` options

| Option | Meaning |
|---|---|
| `column` | **Required.** The column name on its own. The framework adds the table name and brackets, so `Store UPC` and `Year` need no special care. |
| `table` | The joined table or alias that holds the column. Defaults to `TABLE_NAME`. |
| `alternate_name` | The field also identifies a record. See [Alternate names](#alternate-names). |
| `cache` | The value never changes for a record, so `get_cached_value` may cache it. |
| `foreign_key`, `references` | Make this a [related field](#related-fields-one-to-many). |

An entry may be `None` to mark a field as deliberately unmapped. Raw SQL is not allowed. Unknown options
stop `bench migrate` with an error that names the field.

## Class attributes

| Attribute | Meaning |
|---|---|
| `TABLE_NAME` | **Required.** The Ascend table |
| `SCHEMA_CONFIG` | **Required.** The field map |
| `JOIN_CONFIG` | Tables to join. See [Joined tables](#joined-tables) |
| `NAME_EXPRESSION` | A SQL expression to use as `name`. See [Computed names](#computed-names) |
| `EXCLUDE_NULL_NAME` | Leave out rows whose name is empty. Set it when the name column allows `NULL` |
| `SHOW_FIELD_WARNINGS` | Print a console warning when an unmapped field is skipped. On by default |
| `SHORT_CACHE_TTL_SECONDS` | How long `get_bulk_short_cached_values` keeps values. 300 by default |

## Joined tables

Use `JOIN_CONFIG` when a value lives in another table that has **at most one** matching row:

```python
SCHEMA_CONFIG = {
	...
	'category': {'table': 'cat', 'column': 'Topic'},
}
JOIN_CONFIG = [{
	"join":  "LEFT JOIN",
	"table": "Categories",
	"alias": "cat",                          # optional
	"on":    "Products.TopicID = cat.ID",
}]
```

If more than one row can match, the join repeats records and inflates counts. Use a related field.

## Related fields (one-to-many)

A related field reads a table that has **many** rows per record. Ascend Product's vendor part numbers
come from `VendorProducts`, which has a row for each vendor:

```python
'vendor_part_numbers': {
	'table': 'VendorProducts',    # not in JOIN_CONFIG
	'column': 'PartNumber',
	'foreign_key': 'ProductID',   # column on VendorProducts...
	'references': 'ID',           # ...that points to this column on TABLE_NAME
	'alternate_name': True,       # optional
},
```

- It shows the distinct values as one comma-separated list. Use a read-only `Small Text` field.
- A filter matches if **any** related row matches. A negative filter (`!=`, `not like`, `not in`) matches
  only if **no** related row does.
- `name` cannot be a related field.
- Both related columns should be indexed in Ascend.
- Do not add `DISTINCT` or `GROUP BY` to the related SQL. Duplicates are removed in Python because doing it
  in SQL made each load over 100 times slower.

## Alternate names

Marking a field `alternate_name` lets people find a record by it. Ascend Product accepts a UPC or vendor
part number wherever a Store SKU is expected. Typing one into a Link field switches it to the Store SKU.

These values are **not always unique** in Ascend. In November 2026, 541 UPCs and 1,805 vendor part
numbers each belonged to more than one product. Lookups therefore rank their matches: `name` first, then
the alternate fields in the order they are declared. Declare the most reliable one first.

- `load_from_db` and `get_values` use the best match. On a tie they take the lowest name.
- `find_by_identifier` returns every record tied for best, for code that should not guess. Scan screens
  use it through `product_lookup.resolve_scanned_product` and let the user pick.

A filter such as `name in [...]` returns each record under the value that matched it, because Frappe's
Data Import compares the results with the values it sent.

## Computed names

Set `NAME_EXPRESSION` when no single column identifies a record:

```python
NAME_EXPRESSION = "CONCAT(VendorProducts.PartNumber, ' (', Vendor.Name, ')')"
```

`SCHEMA_CONFIG` then needs no `name` entry, and *Auto Name* must not be `field:…`. The expression is used
as written, so include table names and brackets, and declare any other table in `JOIN_CONFIG`. Check that
the result is unique and never `NULL`. SQL Server cannot use an index on it, so lookups are slower.

## Reading Ascend data from code

Each of these methods opens its own connection, so make one bulk call rather than many small ones.

| Method | Use it for | Freshness |
|---|---|---|
| `get_values(name, fields)` | A few fields of one record. Accepts alternate names. `None` if not found | Live |
| `get_bulk_values(names, fields)` | A few fields of many records, by `name` only. Returns `{name: values}`, without the ones not found | Live |
| `find_by_identifier(identifier, fields=None)` | Every record tied for best match | Live |
| `get_bulk_short_cached_values(names, fields)` | Values to display on many rows | Up to 5 minutes old |
| `get_cached_value(name, field)` | One `cache` field of a record, such as a vendor's ID. `None` if there is no such record | Cached 5 minutes |
| `frappe.get_doc(doctype, name)` | The whole record | Live |
| `frappe.db.get_value(doctype, name, …)` | Link titles and generic code. Works through a [patch](MONKEY_PATCH.md) | Up to 1 hour old |

Ascend does not tell Bullwheel when data changes, so cached values can be out of date. **Never cache:**

- checks that something exists or is unused, such as `_record_exists`, VPN checks and `scan_item`. A stale
  answer creates duplicates
- decrypted passwords

A missing record is never cached by `get_bulk_short_cached_values`, so a new one appears at once.

### Showing Ascend values on a child table

Child rows show Ascend values, such as a description, through **virtual fields**: fields that are computed
on load instead of stored. Check *Is Virtual* on the field and add a property to the controller. Look the
values up once per row and share them:

```python
class OrderReceiptItem(Document):
	def _ascend_fields(self):
		if not hasattr(self, "_ascend_field_cache"):
			self._ascend_field_cache = (
				VendorProduct.get_bulk_short_cached_values([self.vpn], ["description", "upc"]).get(self.vpn)
				if self.vpn else None
			)
		return self._ascend_field_cache

	@property
	def description(self):
		fields = self._ascend_fields()
		return fields.get("description") if fields else None
```

That alone runs one query per uncached row. `OrderReceipt.onload` avoids this by calling
`get_bulk_short_cached_values` for every row first, so the rows then read from the cache.

The real controller also handles rows that point to a New Product, which it reads with
`frappe.db.get_value`. Location Inventory and Swap Tag Batch Item use the same pattern.

### Saving a table with many links

On every save, Frappe checks each Link by loading the whole linked record, one connection per row. A
warehouse location with 20 products took about 18 seconds to save.

Location Inventory replaces that check. `LocationInventory.get_invalid_links` returns nothing, and
`WarehouseLocation.get_invalid_links` checks the new and changed rows with one query, in
`find_invalid_inventory_products`. Do the same for any table with many rows linked to a virtual DocType.

## How unmapped fields are handled

| Where the field is used | What happens |
|---|---|
| List columns | Skipped with a console warning. An error if none of the fields are mapped |
| Filters | An error naming the field. Frappe's own fields, such as `_assign` and `owner`, are ignored |
| Sorting | Ignored |
| `get_values`, `get_bulk_values`, `find_by_identifier` | `ValueError` |

Map Ascend's modified date to `modified`, as Ascend Product does, so Frappe's default sort works.

Filters support `=`, `!=`, `<`, `<=`, `>`, `>=`, `like`, `not like`, `in`, `not in`, `is` (set or not
set), `between` and `timespan`. Anything else is an error. An end date with no time includes that whole day.

## Checks before migrate

`bench migrate` checks every controller first:

1. **The config is valid**, and every table it uses is declared. A problem **stops the migration**.
2. **The DocType matches.** Unmapped fields and an unsafe *Auto Name* print a warning.
3. **The columns exist in Ascend.** A missing column **stops the migration**. If Ascend cannot be reached,
   this check is skipped with a warning.

## Troubleshooting

- **Repeated records or a wrong count:** a join matches more than one row. Use a related field.
- **"No SCHEMA_CONFIG mapping exists":** something filters by a field that is not in `SCHEMA_CONFIG`.
- **IDs look like GUIDs:** many Ascend `ID` columns are `uniqueidentifier`. The framework converts them to
  text, so they work as normal values.
- **A test tries to reach Ascend:** unit tests must never do this. Replace `MSSQLDatabase` and
  `get_default_ascend_database` with mocks where the tested module imports them.
