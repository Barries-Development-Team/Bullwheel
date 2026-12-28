# Agent Context File
# Project: Barrie's "Bullwheel" App
# Generated from development conversation with Carter
# Updated: July 17, 2026

---
## Explicit Agent Instructions

- When collecting context or testing/validating code, ALWAYS use app or framework provided Database query methods. NEVER write your own temporary handlers for executing SQL.
- **Unit tests must NEVER query the live Ascend SQL Server.** Every `UnitTestCase` that calls code which opens an Ascend connection (anything reaching `MSSQLDatabase` or `get_default_ascend_database`) must patch both where the code under test imports them, e.g. `patch('<module>.MSSQLDatabase', return_value=fake_database)` with `fake_database.__enter__.return_value = fake_database`. Prefer starting the patches in `setUp` for the whole test class so a newly added test cannot run unmocked. A test that fails because it reached SQL Server is a broken test, not a data problem: fix the mock, never point the test at a real server.

## Developer Profile

- **Name:** Carter
- **Employer:** Barrie's Ski and Sports — a retail ski and sport shop focusing on skiing, biking, and water sports
- **Role:** Primary technical person; handles software development, customization, IT infrastructure
- **Languages:** Proficient in Python, C#, and C++; more experienced in Python for backend work
- **Infrastructure:** Windows 11 workstation, personal TrueNAS home server, Docker Desktop, WSL2, Tailscale, Cloudflare Tunnels, Ascend RMS with local SQL Server.
- **Custom Frappe App:** `bullwheel` — a custom app built on Frappe Framework v16. Built to run in tandem with Ascend RMS.

---

## Project Overview: Bullwheel.

A warehouse and operations utility application for Barrie's Ski and Sports.

### Intended Features

1. Inventory Location tracking
2. Ski-binding pair tracking
3. Swap sales
4. Warehouse fetch / picklist handling — when an item is sold directly from the warehouse, adjust location and quantity appropriately
5. Inventory counting and scheduling — each day, assign warehouse staff an inventory bay count
6. Automated software updates — check GitHub for new releases and apply them
7. Easy feature additions — isolated branch workflow, heavy backend testing
8. Tagging
9. Automated online listings
10. Data backups
11. Receiving — count verification, tagging, import sheet generation for Ascend RMS
12. Automated changelog — accurate record of all code changes

### Key Constraints

- Must connect to and query **multiple Microsoft SQL Server instances** running natively on Windows machines on the local network
- **Multi-device access** is required (warehouse tablets, front desk PCs, manager laptops)
- **Ease of maintenance** is a top priority
- Self-hosted on Carter's own infrastructure — no cloud hosting
- Python is preferred for backend logic
- Internal business tool — no plans for public distribution

---

### Technology Stack: Frappe Framework + SQL Server (existing, native Windows)

**Frappe Framework** was selected for the following reasons:
- Backend is Python, with Javascript frontend.
- Easy deployment using **Frappe Docker**.
- Intended to run on WSL and Docker Engine on Windows 11.
- "Batteries Included": Many desired features, like user authentication and email are built-in.


**SQL Server** remains running natively on Windows. The Bullwheel app connects to it over the local network via `pymssql`. No SQL Server containerization is planned or needed.


### Software License

All Rights Reserved. The GitHub repository and the Docker Hub image are public, so never commit secrets. No open source license. A copyright header in source files:

```python
# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.
```

---

## Frappe Development Environment Details

- **Site name:** `barriesdev.localhost`
- **Developer mode:** Enabled
- **Docker Compose file location:** Managed by Frappe Docker.


### Python Library for SQL Server

`pymssql` was selected over `mssql-python` and `python-tds` for the following reasons:
- Bundles FreeTDS — **no OS-level ODBC driver installation required** inside the Docker container
- Installable purely via `pip` inside the bench environment
- Survives container rebuilds as long as it is listed in the app's `requirements.txt`
- Sufficient performance for routine business queries
- Larger community and more Stack Overflow resources than `python-tds`

Install inside bench:
```bash
cd /workspace/frappe-bench
./env/bin/pip install pymssql
```

---

## SQL Server DocType

A DocType named **`SQL Server`** lives in the **Bullwheel** app at `bullwheel/database/doctype/sql_server/`. It represents a configured SQL Server connection and is the source of credentials for the `MSSQLDatabase` handler.

### Fields (Bullwheel app — current)

| Fieldname | Fieldtype | Notes |
|---|---|---|
| `server_name` | Data | IP address or hostname (required) |
| `database_name` | Data | Target database name (required) |
| `authentication_method` | Select | "SQL Server Authentication" or "Windows Authentication (WIP)" (required) |
| `username` | Data | Shown only when SQL Server Authentication is selected |
| `password` | Password | Frappe encrypts automatically at rest; shown only when SQL Server Authentication is selected |
| `trust_server_certificate` | Check | Whether to trust the server certificate |

### Whitelisted Method

`test_connection` is a module-level `@frappe.whitelist()` function in `bullwheel/database/doctype/sql_server/sql_server.py` — **not** a method on the `SQLServer` Document class. It is called from the DocType form button via:

```
bullwheel.database.doctype.sql_server.sql_server.test_connection
```

### Bench Commands After Changes

| Change Type | Command |
|---|---|
| Python method added or modified only | `bench restart` |
| DocType fields or actions changed via editor | `bench --site barriesdev.localhost migrate` |

---

## Database Architecture

Bullwheel connects to external SQL Server instances through a single-layer architecture:

```
bullwheel/
└── bullwheel/
    ├── database/
        ├── SQLServer.py          ← MSSQLDatabase — connection / execution layer
        ├── exceptions.py         ← Custom exception hierarchy
        └── doctype/sql_server/   ← SQL Server DocType (stores credentials)
    
```

**`MSSQLDatabase` (`database/SQLServer.py`)**
The connection and execution primitive. Owns: connection lifecycle (`connect`, `close`, `__enter__`/`__exit__`), raw query execution (`sql`), transaction management (`commit`, `rollback`, `begin`), and health check (`test_connection`). The Virtual DocType Framework uses it directly for all Ascend queries — controllers write no SQL and do not interact with `MSSQLDatabase` directly.

**Virtual DocType controllers** (e.g. `ascend_product.py`) inherit from `AbstractVirtualDocType` and declare only a `SCHEMA_CONFIG` dict plus `TABLE_NAME` (and optionally `JOIN_CONFIG`, `NAME_EXPRESSION`, `SHOW_FIELD_WARNINGS`). The base class derives the `SELECT` clause and field→column resolution from `SCHEMA_CONFIG` and owns all query logic (`get_list`, `get_count`, `load_from_db`, `get_values`).

**`_build_where_clause`** (in `virtual_doctype_base.py`) handles both dict-format and list-format Frappe filters and the operators in `OPERATOR_MAP` (`=`, `!=`, `<`, `<=`, `>`, `>=`, `LIKE`, `NOT LIKE`, `IN`, `NOT IN`, plus `is set`/`not set` → `IS [NOT] NULL`). A condition on `name` is widened to an OR across `name` plus every field flagged `alternate_name`.

### Design Note

`MSSQLDatabase` originally contained high-level query methods (`get_value`, `get_all`, `exists`, `count`, `insert`, `set_value`, `delete`) modeled after `frappe.db`. These were removed because their equality-only filter logic could not serve real Ascend queries (no LIKE, no OR, no bracket-quoted columns, no OFFSET pagination). A second layer, `AscendDatabase`, was introduced but has since been eliminated — all query-building logic now lives in `AbstractVirtualDocType` in `virtual_doctype_base.py`.

### `SQLServer.py` — Constructor

The constructor accepts a `SQL Server` Frappe document and an optional `timeout`. Password decryption is handled internally via `get_decrypted_password` so callers never touch credentials directly.

The Virtual DocType Framework (`AbstractVirtualDocType`) uses `MSSQLDatabase` directly for all Ascend queries.

```python
with MSSQLDatabase(server_document) as database:
    results = database.sql("SELECT ...", values, as_dict=True)
```

---

## Coding Style Conventions

These conventions were explicitly requested by Carter and should be maintained going forward:

1. **No acronyms or shorthand in names** — use full descriptive names
   - `connection` not `conn`
   - `cursor` not `cur`
   - `username` not `user`
   - `exception_type` not `exc_type`
   - `error` not `e`
   - `column` not `k`
   - `value` not `v`

2. **Non-trivial methods must have at least one sentence of inline documentation** explaining the method's purpose and basic functionality. Comments should be enclosed in triple quotes ("""example""") below function declaration.

3. **Parameterized queries always** — never string formatting for SQL values

4. **Context manager pattern preferred** over manual connection lifecycle management

---

## Performance Considerations: frappe.call vs frm.call

For performance-sensitive operations (e.g., rapid scanning of items into a table):

- **Prefer `frappe.call`** with whitelisted static methods over `frm.call` with document methods
- **Why:** `frm.call` requires instantiating a document on the server (costly); `frappe.call` to a static method avoids this overhead
- **Implementation:** Create required server-side functions as static, whitelisted methods. Pass needed values as client-side arguments instead of retrieving them from the document instance on the server

This pattern significantly reduces latency for high-frequency operations.



---

## Roles and Permissions

Two roles, Warehouse Staff and Warehouse Manager. Guide: `documentation/ROLES.md`. When changing code:

- Permissions live in each DocType's JSON, never in fixtures or `Custom DocPerm`. A new DocType or a changed permission also needs `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` and the table in `ROLES.md` updated. Roles do not inherit, so Manager needs a row everywhere Staff has one.
- Every `@frappe.whitelist()` method checks permissions before doing any work (and before `frappe.enqueue`), and is listed in `bullwheel/test_endpoint_permissions.py`.
- Client scripts hide buttons with `frm.has_perm` / `frappe.model.can_write`, not role names.

---

## Warehouse Location DocType

The **Warehouse Location** DocType lives in the `warehouse` module and represents physical locations in the warehouse. It uses a parent-child hierarchy with an `is_group` checkbox.

- **Group locations** (e.g., "Basement, Aisle B") are containers for child locations. They cannot directly hold inventory.
- **Leaf locations** (e.g., "Bin 234, Shelf 123") can hold inventory via a child table `inventory_items` (SKU + quantity pairs).

### Inventory Terminology

When discussing what's stored in a location, preferred terms are:
- **Inventory composition** / **inventory mix** — specific products/SKUs and quantities
- **Bin contents** / **location contents** — what's physically stored at a specific bin
- **On-hand inventory** — actual physical stock present (vs. system records)

### Hierarchy Validation

`depends_on` controls field *visibility* only — it does not delete data. Enforcing the group/leaf constraint requires code-based validation.

**Recommended approach: combine server-side validation with a client-side `onchange` handler.**

**File locations:**

```
barries/
└── doctype/
    └── warehouse_location/
        ├── warehouse_location.py      ← validate() method here
        ├── warehouse_location.json    ← DocType definition
        └── warehouse_location.js     ← client-side onchange handler
```

---

## Product Reference Architecture

The `product` field on the Location Inventory child DocType is a standard Frappe **Link** field pointing to the `Ascend Product` virtual DocType. Products (~200,000 SKUs) live in the Ascend RMS SQL Server and are never replicated into MariaDB. The virtual DocType handler bridges them into native Frappe Link UX, enabling autocomplete and `fetch_from` auto-population. See the Ascend Product section below for the full field mapping and handler details.

---

## Ascend Product Virtual DocType — Field Mapping

The **`Ascend Product`** DocType (module: `Ascend`, `is_virtual = 1`) maps a subset of the Ascend RMS `Products` table to Frappe fields. Not every SQL column has a corresponding field — only the columns relevant to Bullwheel operations are surfaced. The controller's `load_from_db` / `get_list` methods translate between the SQL column names and the Frappe fieldnames using the mapping below.

**Key DocType properties:**
- `autoname = field:ascend_database_id` → the Frappe `name` (primary key) is the Ascend `ID` column
- `title_field = description`
- `ascend_database_id` is marked `unique`

## New Product lifecycle (Bullwheel never writes to Ascend)

Ascend validates products and vendor products on creation in ways Bullwheel cannot replicate, so Bullwheel only **reads** Ascend. A product (or a vendor part number) Ascend does not have yet is a **New Product** document in Bullwheel's own database (`ascend/doctype/new_product/`), exported on an Ascend *Vendor Products* import sheet and imported by staff:

- `entry_type`: *New Product* (Case A, the full form) or *Existing Product* (Case B: add this vendor's part number to a product already in Ascend, `ascend_product`, or pending from another vendor, `base_new_product`; Ascend attaches it by UPC).
- `status`: Pending → Exported → Imported (+ Import Failed, Cancelled). Exported/Imported records lock their identity fields.
- Named `NP-#####`. The Store SKU is assigned by Ascend and filled in on matching; until then labels barcode `upc or store_sku or vpn`.
- `ascend/new_product_reconciliation.py` matches imported products (Ascend Vendor Product named `<VPN> (<vendor>)`) every 15 minutes and from *Check Ascend* buttons: it links `ascend_product`, creates Product Price / Ski with Bindings, and repoints Location Inventory and Swap Tag Batch Item rows.
- Anything that stores a product reference stores `(product_type, product)`: **Order Receipt Item** (`item_type`/`vpn`), **Location Inventory** and **Swap Tag Batch Item** (`product_type`/`product`). Scan-driven screens use `ascend/product_lookup.py:resolve_scanned_product`; swap prices go through `product_price.get_swap_prices/set_swap_prices` (a pending New Product keeps its own `swap_price`; an Ascend Product uses Product Price).
- Label resolution: `NewProduct.LABEL_RESOLUTION_OPTIONAL` — prints itself until `ascend_product` is set, then prints the live Ascend Product (`label_printing/resolution.py`).
- Export: Order Receipt's *Export Received Batch* (PO + Vendor Products sheets, zipped) and per-vendor *Bulk Product Import*. The Vendor Products template has no Vendor column, so a sheet is one vendor's products. Details: `documentation/RECEIVING_FLOW.md`.

## Virtual DocType Framework

A reusable framework for building read-only virtual DocTypes over Ascend SQL Server tables. **Bullwheel never writes to Ascend** (see *New Product lifecycle* below): `db_insert`/`db_update`/`delete` raise, the SQL login needs `SELECT` only, and the former write machinery (`ALLOW_WRITE`, `INSERT_DEFAULTS`, `linked_id`, Ascend edit attribution) was deleted — recover it from git history if ever needed. It eliminates the per-controller boilerplate (`get_list`/`get_count`/`load_from_db`, hand-written `FIELD_TO_COLUMN`/`SELECT_CLAUSE`/`SEARCH_COLUMNS`, separate search hooks, and the recurring sorting bug). A new DocType needs only a `SCHEMA_CONFIG` dict and a three-attribute controller.

**Step-by-step guide:** `documentation/VIRTUAL_DOCTYPE_DEVELOPMENT.md`

**Files:**

| File | Role |
|---|---|
| `ascend/virtual_doctype_base.py` | `AbstractVirtualDocType` — inherit this. Derives everything from `SCHEMA_CONFIG`, inherits `load_from_db`/`get_list`/`get_count`/`get_values`, wires `order_by` through to SQL, enforces the fieldname/operator policy (below), and refuses writes. |
| `ascend/schema_config.py` | The `SCHEMA_CONFIG` field config contract: the valid option keys and `normalize_schema_config`, which expands each authored entry into its canonical internal form and rejects unknown/wrongly-typed keys. Imported by both the runtime base class and validation, so there is one definition of a valid config. |
| `ascend/validate_virtual_doctypes.py` | `validate_schema_config(doctype_class, ...)` (structural + optional live column checks) and `validate_all_virtual_doctype_schemas` — wired to the `before_migrate` hook so a misconfigured controller blocks `bench migrate` with the exact problem named. |
| `ascend/schema_introspection.py` | `introspect_table_schema` / `introspect_join_schemas` (query `INFORMATION_SCHEMA.COLUMNS` via `MSSQLDatabase`), `suggest_schema_config`, `format_schema_table`. |
| `commands.py` | Bench CLI: `bench --site <site> introspect-schema --table <Table> [--join-table <T>] [--suggest] [--primary-key <Col>]`. |

**`SCHEMA_CONFIG`** — single source of truth. One entry per field, each a dict of per-field options (consolidated 2026-07 from the former flat `fieldname -> "Table.Column"` string plus the separate `ALT_NAME_RESOLUTION_FIELDS` / `LINKED_ID_FIELDS` class attributes):

```python
SCHEMA_CONFIG = {
    'name':        {'column': 'Store UPC', 'cache': True},   # required (or set NAME_EXPRESSION)
    'description': {'column': 'Description'},
    'upc':         {'column': 'UPC', 'alternate_name': True}, # also identifies a record
    'category':    {'table': 'cat', 'column': 'Topic'},       # from a JOIN_CONFIG table
}
```

Options: `column` (required, **bare** — the framework adds the table qualifier and bracket-quotes it), `table` (defaults to `TABLE_NAME`), `alternate_name`, `cache` (declarative only — nothing caches yet), and `foreign_key` + `references` for a **related (one-to-many) field** (e.g. Ascend Product's `vendor_part_numbers` over `VendorProducts`), which is never JOINed but read via correlated subqueries: projected as a distinct comma-separated list, filtered with `EXISTS`/`NOT EXISTS`. Single-record lookups go through `find_by_identifier`, which ranks matches `name` → alternate names in declaration order (Store SKU > UPC > vendor part number) and returns every record tied at the best rank; `load_from_db`/`get_values` take the first (lowest name) and never raise, while `resolve_scanned_product` returns `{"candidates": [...]}` for the scan-screen picker. See `VIRTUAL_DOCTYPE_DEVELOPMENT.md` § Step 3c/3e. An entry may be `None` to declare a field deliberately unmapped. **An unknown option key raises** on `bench migrate` naming the field, as does a bare-string entry or a `column` that still carries a `Table.` qualifier. A field config **cannot** hold raw SQL (quoting is unconditional); a computed primary key uses `NAME_EXPRESSION`, which remains a separate class attribute for that reason.

Per-field data is read through accessors — `_column_for(field)` (the one resolution primitive), `_field_config(field)`, `alternate_name_fields()`, `cache_fields()` — over a per-class memoized normalized config (`_normalized_schema()`). The memo is a dict keyed by class on the base class, deliberately not a plain class attribute, which would leak one controller's config into every other.

**Unmapped-fieldname policy** (the recurring invalid-SQL bug class, fixed 2026-07): SELECT fields with no mapping are skipped with a console warning (zero resolvable fields raises); WHERE filters on unmapped fields `frappe.throw` a clear error, except Frappe standard fields (`_user_tags`, `_assign`, `owner`, `docstatus`, … — `IGNORED_STANDARD_FIELDS`), which are silently dropped so desk features keep working; `order_by` falls back to `(SELECT NULL)`; `get_values` is strict and raises `ValueError` on any unmapped requested field. Filter operators are whitelisted via `OPERATOR_MAP` (plus `is set`/`not set` → `IS [NOT] NULL`).

**GUID primary keys:** SQL Server `uniqueidentifier` columns come back from pymssql as `uuid.UUID` objects. The base class runs every record through `to_document_dict`, stringifying UUIDs so `name`, Link values, and filters work. Without this, a UUID-keyed virtual DocType raises `Unsupported filters type: UUID`.

**"Show Title in Link Fields" is supported on virtual DocTypes.** It used to crash: Frappe resolves link titles via `frappe.db.get_value`/`get_values`, which query a non-existent `tab<DocType>` table. Bullwheel now patches `Database.get_value`/`get_values` (`bullwheel/monkey_patches/virtual_link_title.py`, applied once from `bullwheel/__init__.py`) so that name-based lookups on a virtual DocType resolve through the controller's `load_from_db` instead of the database. One choke point covers every path (form load, the `get_link_title` endpoint, version diff, print). Enable `show_title_field_in_link` + `title_field` normally. See `VIRTUAL_DOCTYPE_DEVELOPMENT.md` § Gotchas, and `documentation/MONKEY_PATCH.md` for a full walkthrough of the patch.

**Sorting fix:** `AbstractVirtualDocType.get_list` parses Frappe's `order_by` (backtick-aware, so DocType names with spaces like `` `tabAscend Product` `` work), resolves the fieldname via `_column_for()`, and orders by the field's `SELECT` alias. An unmapped field (e.g. the default `creation`) falls back to `(SELECT NULL)`, which sorts harmlessly.

**Tests:** `ascend/test_virtual_doctype_base.py` covers config normalization, the query builders, validation, and the read-only guards (including a source scan that fails if any module writes `Products`/`VendorProducts`). All fast `UnitTestCase`s with no DB dependency (`MSSQLDatabase` is mocked where a query is needed). Run: `bench --site <site> run-tests --app bullwheel`.
