# Agent Context File
# Project: Barrie's "Bullwheel" App
# Generated from development conversation with Carter
# Updated: December 29, 2026

This file holds the rules for working on Bullwheel. How each feature works is in `docs/`, the single source of
truth. Read the page for the area you are changing, and update it in the same change:

| Area | Page |
|---|---|
| Dev container setup, everyday commands | `docs/DEVELOPMENT_ENVIRONMENT.md` |
| Virtual DocTypes over Ascend tables | `docs/VIRTUAL_DOCTYPE_DEVELOPMENT.md` |
| Receiving, New Products, import sheets | `docs/RECEIVING_FLOW.md` |
| Label printing | `docs/LABEL_PRINTING.md`, `docs/BULLWHEEL_PRINT_SERVICE.md` |
| Description templates | `docs/DESCRIPTION_TEMPLATES.md` |
| SQL Server connection and queries | `docs/MSSQLDatabase.md` |
| Shared client scripts | `docs/CLIENT_UTILITIES.md` |
| API integrations | `docs/API_INTEGRATION_DEVELOPMENT.md` |
| Roles and permissions | `docs/ROLES.md` |
| Frappe patches, overrides and upgrades | `docs/MONKEY_PATCH.md`, `docs/FRAPPE_UPGRADE_STABILITY.md` |
| New production host | `docs/PRODUCTION_SETUP.md` |
| Step-by-step guides for staff | `docs/guides/`: update when a button, label or step they mention changes |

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
- Survives container rebuilds, because it is listed in the app's `pyproject.toml` dependencies
- Sufficient performance for routine business queries
- Larger community and more Stack Overflow resources than `python-tds`

---

## Bench Commands After Changes

| Change Type | Command |
|---|---|
| Python method added or modified only | None: `bench start` reloads the web server. Restart `bench start` for background jobs. `bench restart` does nothing in the dev container |
| DocType fields or actions changed via editor | `bench --site barriesdev.localhost migrate` |

---

## Ascend Access

Bullwheel **only reads** Ascend. Details: `docs/MSSQLDatabase.md` and `docs/VIRTUAL_DOCTYPE_DEVELOPMENT.md`.

- **`MSSQLDatabase`** (`bullwheel/database/SQLServer.py`) opens the connection and runs queries. It takes its credentials from a **`SQL Server`** record.
- **`AbstractVirtualDocType`** (`bullwheel/ascend/virtual_doctype_base.py`) builds every query for the virtual DocTypes. A controller declares `TABLE_NAME` and `SCHEMA_CONFIG`, and writes no SQL.
- Don't add general query helpers (`get_value`, `get_all` and so on) to `MSSQLDatabase`. They were removed because their simple filters could not serve real Ascend queries. Query building belongs in `AbstractVirtualDocType`.
- `db_insert`, `db_update` and `delete` raise on virtual DocTypes, and a test fails if any module writes to `Products` or `VendorProducts`.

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

Three roles: Warehouse Staff, Warehouse Manager and Barries Sales (look up, check in/out and print only). Guide: `docs/ROLES.md`. When changing code:

- Permissions live in each DocType's JSON, never in fixtures or `Custom DocPerm`. A new DocType or a changed permission also needs `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` and the table in `ROLES.md` updated. Roles do not inherit, so Manager needs a row everywhere Staff has one.
- Every `@frappe.whitelist()` method checks permissions before doing any work (and before `frappe.enqueue`), and is listed in `bullwheel/test_endpoint_permissions.py`.
- Client scripts hide buttons with `frm.has_perm` / `frappe.model.can_write`, not role names.

---

## Warehouse Location DocType

The **Warehouse Location** DocType lives in the `warehouse` module and represents physical locations in the warehouse. It uses a parent-child hierarchy with an `is_group` checkbox.

- **Group locations** (e.g., "Basement, Aisle B") are containers for child locations. They cannot directly hold inventory.
- **Leaf locations** (e.g., "Bin 234, Shelf 123") can hold inventory via a child table `location_inventory_quantities` (**Location Inventory** rows: product + quantity).

### Inventory Terminology

When discussing what's stored in a location, preferred terms are:
- **Inventory composition** / **inventory mix** — specific products/SKUs and quantities
- **Bin contents** / **location contents** — what's physically stored at a specific bin
- **On-hand inventory** — actual physical stock present (vs. system records)

### Hierarchy Validation

`depends_on` controls field *visibility* only — it does not delete data. The group/leaf rules are enforced on the server, in `validate()` in `bullwheel/warehouse/doctype/warehouse_location/warehouse_location.py`.

---

## Product References

Products (about 200,000 SKUs) stay in Ascend and are never copied into MariaDB. The virtual DocType **`Ascend Product`** makes them available to Link fields.

- An Ascend Product's `name` is its **Store SKU** (the Ascend column is called `Store UPC`), not Ascend's GUID, which is in `ascend_database_id`.
- A product may also be a **New Product** (`NP-#####`) that Ascend does not have yet. Anything that stores a product therefore stores **a type and a name**, in a Dynamic Link: `item_type` and `vpn` on Order Receipt Item; `product_type` and `product` on Location Inventory and Swap Tag Batch Item.
- Scan-driven screens resolve codes with `resolve_scanned_product` in `ascend/product_lookup.py`. Swap prices go through `get_swap_prices` and `set_swap_prices` in `product_price.py`.

Bullwheel cannot repeat Ascend's validation, so it never creates products there. Staff import New Products from an exported sheet, and `ascend/new_product_reconciliation.py` matches them afterwards. Details: `docs/RECEIVING_FLOW.md`.
