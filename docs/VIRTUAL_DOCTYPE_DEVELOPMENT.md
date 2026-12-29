---
title: Virtual DocTypes
parent: Developing
nav_order: 1
---

# Adding a New Ascend Virtual DocType

This guide walks through creating a new read-only virtual DocType backed by an
Ascend RMS SQL Server table, using the Virtual DocType framework. Following it,
a new DocType needs only a `SCHEMA_CONFIG` dict and a tiny controller — no
hand-written SQL, filter logic, pagination, or sorting code.

> Reference implementation: `bullwheel/ascend/doctype/ascend_product/ascend_product.py`

---

## The Framework at a Glance

```
bullwheel/ascend/
├── doctype/
│   └── example_doc/
│       └── example_doc.py           Python controller file — inherits Abstract Doctype Controller
├── virtual_doctype_base.py          AbstractVirtualDocType — inherit this
├── schema_config.py                 the SCHEMA_CONFIG field config contract + normalization
├── validate_virtual_doctypes.py     SCHEMA_CONFIG validation (runs automatically on bench migrate)
└── schema_introspection.py          discover SQL Server columns + suggest a config
```

One `SCHEMA_CONFIG` dict on your controller is the single source of truth. Each entry
is a dict of per-field options, so everything the framework knows about a field lives
in one place. The base class derives the rest from it: the aliased `SELECT` clause,
`WHERE`/`ORDER BY` column resolution, which fields can also identify a record, which
fields are writable, and the linked-id pairing applied on save.

---

## Step 1 — Discover the table's columns

Run the introspection CLI against the Ascend database to see the real column
names and types. Use `--suggest` to also get a starter `SCHEMA_CONFIG`, and
`--primary-key` to include the required `"name"` entry in the output:

```bash
bench --site <your-site> introspect-schema --table Products --suggest --primary-key ID
```

`--server <SQL Server name>` targets a specific connection; omitted, it uses the
`default_database` from **Bullwheel Settings**. The output lists every column
with its SQL type, length, and nullability — write your config against these
verified names rather than guessing.

Without `--primary-key`, the suggested config will be missing the required `"name"`
entry and the command will print a reminder with an example to add it manually.

## Step 2 — Declare `SCHEMA_CONFIG`

Each entry maps a Frappe fieldname to a dict of field options. A `"name"` entry is
**required** — it declares the primary key SQL column and is what the framework uses
to populate Frappe's document identifier:

```python
SCHEMA_CONFIG = {
        'name':           {'column': 'Store UPC', 'cache': True},
        'id':             {'column': 'ID', 'cache': True},
        'category':       {'table': 'cat', 'column': 'Topic'},
        'description':    {'column': 'Description'},
        'price':          {'column': 'Price'},
        'estimated_cost': {'column': 'EstCost'},
        'quantity':       {'column': 'Quantity'},
        'upc':            {'column': 'UPC', 'alternate_name': True},
        'store_sku':      {'column': 'Store UPC'},
        'year':           {'column': 'Year'},
        # ... one entry per field you want to surface
}
```

### The field config options

| Key | Required | Default | Purpose |
|---|---|---|---|
| `column` | **yes** | — | The bare SQL column name. Unqualified and unquoted — the framework adds the table qualifier and the brackets. |
| `table` | no | `TABLE_NAME` | The table name or `JOIN_CONFIG` alias the column belongs to. Only joined fields need it. |
| `alternate_name` | no | `False` | This field can also identify a record, alongside `name`. See *Step 3c*. |
| `cache` | no | `False` | The value never changes for a given record (an identity column, a creation stamp), so it is safe to cache. Declarative only — no caching layer reads it yet. |
| `foreign_key` | no | — | Makes this a *related* (one-to-many) field: the column on `table` that points back at the record. Requires an explicit `table` and `references`. See *Step 3e*. |
| `references` | with `foreign_key` | — | The column on `TABLE_NAME` that `foreign_key` points at (usually `ID`). |

The full contract lives in `bullwheel/ascend/schema_config.py`, which also owns
normalization — the single place these options are expanded and checked.

**Two things the framework does for you:**

- **Bracket-quoting.** Write `'Store UPC'` and `'Year'`; the framework emits
  `Products.[Store UPC]` and `Products.[Year]`. Column names with spaces and reserved
  words stop being something to remember. If you bracket a name anyway, the brackets
  are stripped before re-quoting, so `'[Store UPC]'` and `'Store UPC'` are identical.
- **Table qualification.** Omit `table` and the column resolves against `TABLE_NAME`.
  A DocType with no JOINs never mentions a table at all.

**An unknown key is an error.** `{'colum': 'Description'}` raises on `bench migrate`
naming the field, rather than silently leaving it unmapped and surfacing much later as
a confusing "no mapping exists" failure. A bare string value (the older flat
`'field': 'Table.Column'` format) is rejected the same way, as is a `column` that still
carries a `Table.` qualifier.

**A field config cannot hold a raw SQL expression** — quoting is unconditional, and
`[CONCAT(...)]` is not valid SQL. A computed primary key uses `NAME_EXPRESSION`
(*Step 2b*) instead. An entry may be `None` to declare a field as deliberately unmapped.

**System Fields** There are some field names that Frappe expects that are not generated by default for virtual Doctypes. Not all are needed.
|Field Name |Relevancy|Purpose
|-----------|---------|-------
|creation   |Useful   |The Datetime timestamp of when the document was initially created.
|modified   |Useful   |The Datetime timestamp of the most recent update.
|owner      |N/A      |The Data field containing the email address of the user who originally created the document.
|modified_by|N/A      |The Data field containing the email address of the user who last edited the document.
|idx        |Unsure   |The Int (Integer) used internally for sorting documents in lists and child tables.
|docstatus  |N/A      |The Int status of submittable documents (0 = Draft, 1 = Submitted, 2 = Cancelled).

**The `"name"` entry** maps Frappe's internal document identifier directly to the
primary key SQL column. Because it appears in `SCHEMA_CONFIG`, it is projected in
the `SELECT` clause as `<column> AS name` and flows through like every other field —
no special-casing required. You will typically also declare a separate human-visible
id field (e.g. `ascend_database_id`) pointing to the same column so it appears on the
form; two fields mapping to one column is expected and supported.

## Step 2b — Custom name expressions (`NAME_EXPRESSION`, optional)

Sometimes a table's natural identifier isn't a single column but a **computed
value** — a concatenation of a style number and size, a coalesced key, etc. Set
the `NAME_EXPRESSION` class attribute to a raw SQL expression to use it as the
primary key. When set, it overrides `SCHEMA_CONFIG['name']` everywhere the
primary key is used (the `SELECT` projection, the `load_from_db`/`get_values`
`WHERE`, name-based filters, and `ORDER BY`), and the `"name"` entry in
`SCHEMA_CONFIG` becomes optional:

```python
class AscendThing(AbstractVirtualDocType):
    TABLE_NAME = "Things"
    NAME_EXPRESSION = "CONCAT(Things.StyleNumber, '-', Things.Size)"
    SCHEMA_CONFIG = {
        'description': {'column': 'Description'},
        # no "name" entry needed — NAME_EXPRESSION supplies the primary key
    }
```

`NAME_EXPRESSION` stays a separate class attribute rather than a field config option
because it is raw SQL: it is spliced in verbatim, is never bracket-quoted, and must
carry its own table qualifiers (`Things.StyleNumber`, not `StyleNumber`) since it has
no structural `table` key to supply them.

The projection emits `CONCAT(...) AS name`, and `load_from_db` looks a record up
with `WHERE CONCAT(...) = %s`, so the *same* expression is used on both sides and
round-tripping by `name` stays consistent.

**Caveats — read before using:**

- **Uniqueness & non-null.** Frappe requires `name` to be unique and stable. If
  the expression yields duplicate or `NULL` values, `load_from_db` silently
  returns the first matching row and Link resolution becomes ambiguous. Verify
  uniqueness first:
  ```sql
  SELECT <expr> AS name, COUNT(*) FROM <Table> GROUP BY <expr> HAVING COUNT(*) > 1
  ```
- **Non-sargable lookups.** `WHERE <expr> = %s` cannot use an index, so every
  single-record load, link-title resolution, and name filter is a table scan.
  Fine for modest tables; weigh it for large ones.
- **JOIN dependency.** If the expression references a joined table/alias (e.g.
  `cat.Topic`), that table must be declared in `JOIN_CONFIG` — the framework
  emits the JOIN in every query, but an *undeclared* qualifier throws an opaque
  SQL bind error at runtime. `validate_schema_config` catches this statically —
  it runs automatically on `bench migrate` (see *Validating a config*) and raises
  `ValueError` naming any qualifier not found in `TABLE_NAME` + `JOIN_CONFIG`.
- **autoname.** Keep the DocType's `autoname`/mirrored id field pointing at a real
  field; the framework populates `name` from the projection regardless.

## Step 3 — Write the controller

Inherit `AbstractVirtualDocType` and declare two class attributes:

```python
from bullwheel.ascend.virtual_doctype_base import AbstractVirtualDocType


class AscendThing(AbstractVirtualDocType):
    TABLE_NAME = "Things"             # Ascend SQL table name
    JOIN_CONFIG: list = None          # Optional config for joining multiple tables. See Step 3b
    SCHEMA_CONFIG = { ... }           # From Step 2 — must include a "name" entry
    SHOW_FIELD_WARNINGS: bool = True  # Display a warning to the console when a lookup on an unmapped field is skipped.

```

Those four, plus the optional `NAME_EXPRESSION`, are the whole subclass contract.
Everything per-field — alternate name resolution, cacheability —
is declared inside `SCHEMA_CONFIG` rather than as its own class attribute.

That's the whole controller. `load_from_db`, `get_list`, `get_count`, sorting,
and the read-only guards are all inherited.

### How unmapped fieldnames are handled

Every fieldname Frappe passes in is resolved through `SCHEMA_CONFIG`; what happens
when there is no mapping depends on where the field appears:

| Where | Unmapped-field behavior |
|---|---|
| `fields` (SELECT) | Skipped with a console warning (`SHOW_FIELD_WARNINGS`). If *no* requested field resolves, the query raises instead of emitting invalid SQL. |
| `filters` / `or_filters` (WHERE) | **Raises a clear error** naming the field — except Frappe's own standard fields (`_user_tags`, `_assign`, `owner`, `docstatus`, …), whose conditions are silently dropped so stock desk features (tags, assignments) keep working. See `IGNORED_STANDARD_FIELDS` in `virtual_doctype_base.py`. |
| `order_by` | Falls back to `(SELECT NULL)` — Frappe's default `modified desc` sorts harmlessly. |
| `get_values(name, fields)` | **Strict** — raises `ValueError` on any unmapped field, since these field lists are developer-authored (a silent skip would hide a typo as a permanent `None`). |

Filter operators are also whitelisted (`=`, `!=`, `<`, `<=`, `>`, `>=`, `like`,
`not like`, `in`, `not in`, plus the list view's `is set` / `not set`, which render
as `IS [NOT] NULL`); anything else raises rather than reaching the query.

## Step 3b — Working with JOINs (optional)

When a field's value lives in a related table (e.g. resolving a category name from a
`Categories` table via a foreign key on `Products`), add a `JOIN_CONFIG` class
attribute alongside `SCHEMA_CONFIG`. Each list entry describes one SQL JOIN:

```python
JOIN_CONFIG = [
    {
        "join":  "LEFT JOIN",                          # JOIN type
        "table": "Categories",                         # Table to join
        "alias": "cat",                                # Optional alias
        "on":    "Products.TopicID = cat.ID",          # Full ON condition
    }
]
```

Renders as: `LEFT JOIN Categories AS cat ON Products.TopicID = cat.ID`

Multiple entries are concatenated in order, so you can chain as many JOINs as needed.

### Column qualification

With a JOIN in place, a field sourced from a joined table names that table (or its
alias) with the `table` key. Fields on the primary table say nothing — they take the
`TABLE_NAME` default, and the framework qualifies them for you, so an ambiguous column
name shared by two joined tables can't arise:

```python
SCHEMA_CONFIG = {
    'name':               {'column': 'ID'},
    'ascend_database_id': {'column': 'ID'},
    'description':        {'column': 'Description'},
    'category':           {'table': 'cat', 'column': 'Topic'},
}
```

A `table` value that is neither `TABLE_NAME` nor a table/alias declared in
`JOIN_CONFIG` is a structural error, caught on `bench migrate`.

### Discovering joined-table columns

Use `--join-table` (repeatable) on the CLI to inspect the columns available from
each joined table before writing the config:

```bash
bench --site <site> introspect-schema --table Products --join-table Categories --suggest --primary-key ID
```

### Validating a JOIN config

`bench migrate` validates this automatically (see *Validating a config*). To run
the same check by hand, pass the joined-table columns as
`additional_discovered_columns`:

```python
from bullwheel.bullwheel_core.doctype.bullwheel_settings.bullwheel_settings import get_default_ascend_database
from bullwheel.ascend.schema_introspection import introspect_table_schema, introspect_join_schemas
from bullwheel.ascend.validate_virtual_doctypes import validate_schema_config
from bullwheel.ascend.doctype.ascend_thing.ascend_thing import AscendThing

server = get_default_ascend_database()
primary_schema  = introspect_table_schema(server, AscendThing.TABLE_NAME)
joined_schema   = introspect_join_schemas(server, AscendThing.JOIN_CONFIG)

validate_schema_config(AscendThing, primary_schema.keys(), joined_schema.keys())
```

Columns qualified with the primary table (or unqualified) are validated against
the primary table; columns qualified with a JOIN table/alias are validated against
the joined tables. A qualifier that is neither `TABLE_NAME` nor declared in
`JOIN_CONFIG` is a structural error, caught even without introspected columns.
Omitting `additional_discovered_columns` skips validation for join-qualified
columns.

---

## Step 3c — Alternative name resolution fields (optional)

If you find it ideal to be able to load a record using a field value other than the
assigned `name` field, mark those fields `'alternate_name': True`. Every filter on
`name` (including `load_from_db` and Link resolution) is then widened to an OR across
`name` plus those fields.

For example, `Ascend Product` can be loaded by UPC in addition to the Store SKU:

```python
class AscendProduct(AbstractVirtualDocType):
    TABLE_NAME = "Products"
    SCHEMA_CONFIG = {
        'name': {'column': 'Store UPC'},
        'upc':  {'column': 'UPC', 'alternate_name': True},
    }
```

`name` itself cannot be flagged (a filter would widen into a meaningless self-OR);
`bench migrate` rejects that.

### Which name comes back

A record found through an alternate name is normally returned under its canonical `name`
(the Store SKU). So typing a UPC or part number into a Link field validates, and the field
switches to the Store SKU: Frappe's Link validation (`validate_link_and_fetch`) sends
`name = <typed value>` and compares the result with `get_doc(...).name`.

The one exception is a **batched** `name in [...]` lookup, which `get_list` answers with
each record's `name` rewritten to the identifier that matched (`_echo_matched_identifier`).
Data Import's Link check (`Column.validate_values`) sends exactly that and compares the
returned names against the raw cell values, so it needs the echo.

### Ranking and shared identifiers

Ascend's identifiers are not cleanly unique: in November 2026, 541 UPCs and 1,805 vendor
part numbers each belonged to more than one product, and 601 part numbers equalled a
*different* product's UPC or Store SKU. Single-record lookups (`load_from_db`, `get_values`,
and through them Link resolution and link titles) therefore go through
`find_by_identifier(identifier, fields=None)`, which:

1. Ranks each match by the field it matched on: `name` first, then the alternate-name fields
   **in declaration order**. For Ascend Product: Store SKU beats UPC, which beats vendor
   part number. Declare the strongest identifiers first.
2. Keeps only the records at the best rank, ordered by `name`.

`load_from_db`/`get_values` take the first record (lowest `name`) and never raise. Code
that should not guess calls `find_by_identifier` itself and handles several results;
`product_lookup.resolve_scanned_product` does this, and the scan screens show a picker
(`bullwheel.ascend.resolve_scanned_product` in `public/js/utils/ascend.js`).

## Step 3e — Related (one-to-many) fields (optional)

Some values live on a table holding **many rows per record**. A vendor part number, for
example, is `VendorProducts.PartNumber`, with one row per vendor of a product. A `JOIN_CONFIG`
entry for such a table is wrong: it repeats the record once per related row, which
duplicates list rows, inflates `get_count`, and makes `load_from_db` pick an arbitrary row.

Declare the field as *related* instead, with `foreign_key` and `references`:

```python
SCHEMA_CONFIG = {
    'name': {'column': 'Store UPC'},
    'vendor_part_numbers': {
        'table': 'VendorProducts',   # the real table name; NOT declared in JOIN_CONFIG
        'column': 'PartNumber',
        'foreign_key': 'ProductID',  # column on VendorProducts pointing back at the record
        'references': 'ID',          # column on TABLE_NAME it points at
        'alternate_name': True,      # optional: a part number also identifies the product
    },
}
```

The framework never JOINs a related field; it reads it through correlated subqueries:

| Where | What it renders |
|---|---|
| SELECT | The distinct values, sorted and comma-separated (`'211887, 211887-178'`). SQL joins the raw values with `STRING_AGG` (SQL Server 2017+) on an internal `NCHAR(31)` delimiter; the framework drops duplicates (case-insensitively) and rejoins them with `', '` on every read path (`_collapse_related_values`). Use a `Small Text` read-only field in the JSON. |
| Filter `=`, `like`, `in`, `<`, … | `EXISTS (…)`: any related row matches. |
| Filter `!=`, `not like`, `not in` | `NOT EXISTS (…)` of the positive form: **no** related row matches. |
| `is set` / `not set` | `EXISTS` / `NOT EXISTS` of a non-null related value. |
| `alternate_name` | `name` filters widen with the `EXISTS`; a batched `name in [...]` lookup's echo-back finds the matched value with one extra query (see *Step 3c — Which name comes back*). |
| `order_by` | Sorts by the aggregated list. |

Notes:
- The related table gets its own alias (`related_<fieldname>`), so it never collides with
  `TABLE_NAME` or a JOIN alias, even when relating a table to itself.
- `name` cannot be a related field; `bench migrate` rejects that. Live validation checks
  `column` and `foreign_key` against the related table and `references` against the primary
  table.
- Index `foreign_key` and `column` on the related table (Ascend has
  `IX_VendorProducts_ProductID` and `IX_VendorProducts_PartNumber`).
- Paged queries with an *exact* (`=`/`in`) related condition add
  `OPTION (USE HINT ('DISABLE_OPTIMIZER_ROWGOAL'))`. Without it SQL Server scans every
  product looking for a page of matches that holds one row (≈1.3s → ≈0.2s). Other queries
  keep the row goal, which is faster for sorted pages and broad `LIKE` searches.

## Step 3d — Virtual DocTypes are read-only

Bullwheel never writes to Ascend. Ascend runs backend validation when a record is created or
saved that Bullwheel cannot replicate, and writing around it produced records Ascend itself
mishandled (a NULL `ModifierLocationID` hid purchase-order lines, for example). `db_insert` and
`db_update` therefore refuse with `frappe.PermissionError`, and `delete` refuses too. The previous
write framework (`ALLOW_WRITE`, `INSERT_DEFAULTS`, `linked_id`, the CreatorID/ModifierID
attribution) was removed; it is recoverable from git history (the commit before "Remove
Bullwheel's write path to Ascend").

Practical consequences when you build a controller:

- Mark every data field `read_only` in the DocType JSON and give the permission row only
  `read`, `report`, `print` and `export`, so the desk shows no Save button and API edits are
  rejected before they reach the controller.
- New Ascend records are created by staging a **New Product** in Bullwheel and importing its
  Vendor Products sheet into Ascend (see `RECEIVING_FLOW.md`), never by saving a virtual DocType.
- The SQL Server login Bullwheel uses needs `SELECT` only. `get_bulk_values` creates a `#temp`
  table in tempdb, which the public role may do without any grant on Ascend's tables.
- Any code that must look at "does Ascend already have this identifier?" uses the read helper
  `_record_exists(name)` (it widens to `alternate_name` fields, so a UPC counts).

## Step 4 — Create the DocType JSON

Create the DocType in the editor (`is_virtual = 1`).

Set on the DocType:
- `is_virtual = 1`
- `autoname = field:ascend_database_id` (or whichever fieldname mirrors the primary key — not `field:name`, as that is a reserved meta-field and causes a naming loop)
- `title_field = <your "primary" display field>`
- The primary-key field marked `unique`; keep it out of `in_list_view` (it's a UUID).

The fieldnames in the JSON **must** match the keys in `SCHEMA_CONFIG` — `bench
migrate` warns about any JSON field with no mapping, since filtering on such a
field raises an error at runtime. The `"name"` key in `SCHEMA_CONFIG` is handled
by the framework and does not correspond to a declared DocType field — omit it
from the JSON.


## Step 5 — Migrate and verify

```bash
bench --site <your-site> migrate
```

Then check: the list view loads, **clicking a column header sorts** (the framework
wires `order_by` through automatically), filters work, and a Link field pointing
at the DocType autocompletes.

---

## Validating a config

**Validation runs automatically on `bench migrate`.** The `before_migrate` hook
(`bullwheel/ascend/validate_virtual_doctypes.py`) checks every virtual DocType
whose controller inherits `AbstractVirtualDocType`:

1. **Structural checks** (always): every entry normalizes cleanly (a dict or `None`,
   no unknown option keys, a bare `column` present, boolean flags), SCHEMA_CONFIG non-empty, a primary key defined (a `"name"` entry or a
   `NAME_EXPRESSION`), `name` not flagged `alternate_name`, and every field's `table`
   — plus every qualifier inside `NAME_EXPRESSION` — declared in `TABLE_NAME` +
   `JOIN_CONFIG`. A failure raises `ValueError` and **blocks the migration** with the
   exact problem named.
2. **DocType JSON alignment**: a console warning for any declared JSON field with
   no SCHEMA_CONFIG mapping.
3. **Live column checks** (when the Ascend database is reachable): every `column` is
   confirmed to exist in the introspected primary/joined table schema, routed by the
   field's `table`. If the server is unreachable, this pass is skipped with a warning so
   migration is not blocked.

To run the same check by hand (e.g. while authoring a config):

```python
from bullwheel.bullwheel_core.doctype.bullwheel_settings.bullwheel_settings import get_default_ascend_database
from bullwheel.ascend.schema_introspection import introspect_table_schema
from bullwheel.ascend.validate_virtual_doctypes import validate_schema_config
from bullwheel.ascend.doctype.ascend_thing.ascend_thing import AscendThing

schema = introspect_table_schema(get_default_ascend_database(), AscendThing.TABLE_NAME)
validate_schema_config(AscendThing, discovered_columns=schema.keys())
```

---

## Reading a subset of fields — `get_values`

`load_from_db` fetches the **whole** record (`SELECT *`, plus any JOINs). When you
only need a couple of columns from a linked record — for example a child table
whose virtual fields mirror the linked product's `description` and `upc` — loading
the full document is wasteful, and reading each field separately would issue one
query per field.

`AbstractVirtualDocType.get_values(name, fields)` is the lean alternative: it
runs a **single** query selecting only the requested fields, resolving their SQL
columns from `SCHEMA_CONFIG` so column names stay single-sourced. It returns a
`frappe._dict` of the requested fields, or `None` when no record matches.

`get_values` is **strict**: because its field lists are developer-authored, an
empty/non-list `fields` argument or a field with no `SCHEMA_CONFIG` mapping raises
a `ValueError` naming the field, instead of silently returning `None` for it.

```python
from bullwheel.ascend.doctype.ascend_product.ascend_product import AscendProduct

values = AscendProduct.get_values("012345678905", ["description", "upc"])
# -> {'description': 'Rossignol Experience 80', 'upc': '0012345678905'} or None
```

**Pattern — virtual fields on a child table that mirror a linked record.** Memoize
one `get_values` call on the document instance so multiple virtual-field properties
share a single query per row. This is exactly how `Location Inventory` populates its
`description` and `upc` fields from the linked `Ascend Product`:

```python
class LocationInventory(Document):

    def _ascend_fields(self):
        """Fetch and memoize the linked Ascend Product's mirrored fields so both
        virtual fields share a single SQL query per document instance."""
        if not hasattr(self, "_ascend_field_cache"):
            self._ascend_field_cache = (
                AscendProduct.get_values(self.product, ["description", "upc"])
                if self.product else None
            )
        return self._ascend_field_cache

    @property
    def description(self):
        fields = self._ascend_fields()
        return fields.get("description") if fields else None

    @property
    def upc(self):
        fields = self._ascend_fields()
        return fields.get("upc") if fields else None
```

Notes:
- The lookup is by the primary key — `get_values` filters on `SCHEMA_CONFIG["name"]`,
  so `name` here is the linked record's Frappe identifier (for `Ascend Product`, the
  `[Store UPC]`).
- Guard against an empty link (`if self.product else None`) and a missing record
  (`get_values` returns `None`) so the properties degrade to `None` rather than raising.
- `JOIN_CONFIG` is still applied, so fields sourced from a joined table resolve
  correctly. If your requested fields don't need the JOIN, it is emitted but harmless.
- This is a per-row query. For a large grid where every row references a different
  record, that is N queries; a grid-wide `WHERE <pk> IN (...)` prefetch on the parent
  would collapse it to one, at the cost of more wiring.

---

## Gotchas & Known Limitations

**Link validation loads the whole virtual record, per row, on every save.** For a Link or
Dynamic Link to a virtual DocType, Frappe's `get_invalid_links` calls
`frappe.get_doc(doctype, name).as_dict()`, one full Ascend load and connection for every row
of every child table each time the parent saves, whether or not the row changed. A Warehouse
Location holding 20 products took ~18s to save for a one-unit check-in. A child table with many
rows linking to a virtual DocType should skip that check and validate in bulk from the parent,
as Location Inventory does: `LocationInventory.get_invalid_links` returns nothing, and
`WarehouseLocation.get_invalid_links` adds `find_invalid_inventory_products(rows)`. That function
checks only new or changed rows (via each row's `_doc_before_save`), uses one `get_bulk_values`
query, and resolves the rare UPC or part number entry to its Store SKU as Frappe's own check did.

**Never dedupe a related field in SQL.** A `DISTINCT`/`GROUP BY` derived table (or
`NOT EXISTS` against duplicates) inside a related field's projection, combined with the
alternate-name `WHERE`, makes SQL Server aggregate the whole related table: ~0.7s per load
instead of ~0.004s. Keep the projection a plain correlated `STRING_AGG` and dedupe in Python
(see *Step 3e*).

**GUID / `uniqueidentifier` primary keys — handled automatically.** Many Ascend
tables key on a SQL Server `uniqueidentifier` (e.g. `Categories.ID`). pymssql
returns those columns as Python `uuid.UUID` objects, which Frappe cannot use as
identifiers (a UUID `name` or Link value raises `Unsupported filters type: UUID`
in the query builder). The base class normalizes every record through
`to_document_dict`, converting UUID values to strings, so `name`, Link fields,
and filters all work. **No action needed** — just be aware the `name` will be the
lowercase, hyphenated GUID string.

**"Show Title in Link Fields" works on virtual DocTypes** — enable it normally
(set `show_title_field_in_link` and `title_field`). Frappe resolves link titles via
`frappe.db.get_value(doctype, name, title_field)` (and `get_values` for the version
diff), and core's query engine has **no virtual-doctype routing** — left alone it
runs the query against a `tab<DocType>` table that doesn't exist, raising
`Table '...' doesn't exist`. Bullwheel closes this gap in
`bullwheel/monkey_patches/virtual_link_title.py`: it patches `Database.get_value` and
`Database.get_values` (installed once from `bullwheel/__init__.py`) so that, when the
DocType is virtual **and** the filters select rows purely by `name`, the value is
read through the controller's `load_from_db` instead of the database. All other calls
delegate to the original implementation untouched. This single choke point covers
every link-title path — form load, the `get_link_title` endpoint, version diffing,
print view — so a saved Link field shows the `title_field` (e.g. the product
description) rather than the raw GUID `name`. For a full walkthrough of how the patch
works and how it is applied, see `MONKEY_PATCH.md`.

## Troubleshooting and Common Issues

- **Incorrect Number of Records Displayed in List View** — This usually occurs when the JOIN config for the doctype is incorrect.

## Why this shape

- **Single source of truth** — one `SCHEMA_CONFIG` drives the field map and SELECT
  clause so they cannot drift apart. Per-field concerns live *on the field* rather than
  in parallel collections keyed by fieldname, so adding one doesn't add a class attribute
  and a field is never described in two places at once.
- **Structure over string parsing** — `table` and `column` are separate properties, so
  the framework composes the qualified reference instead of re-parsing a string the author
  assembled. Qualifier validation becomes an equality check, and quoting stops being the
  author's problem.
- **`name` is just another field** — declaring `"name"` in `SCHEMA_CONFIG` is
  explicit rather than inferred: the framework no longer needs to search for which
  field maps to the primary key, and the `WHERE` clause for `load_from_db` comes
  directly from that entry. No separate `PRIMARY_KEY_COLUMN` attribute is required.
- **Sorting fixed once** — `get_list` translates the list view's `order_by`
  (including DocType names with spaces) into a real SQL `ORDER BY`. No per-DocType
  sorting code, and no repeat of the original Ascend Product sorting bug.
- **UUIDs de-emphasized** — the `"hidden"` primary key stays out of list columns
  and is shown only as an id in autocomplete network responses, while remaining
  fully accessible on the form.
- **Explicit controllers** — the framework removes boilerplate but does not
  auto-generate controllers; you still see and own the class and its config.
