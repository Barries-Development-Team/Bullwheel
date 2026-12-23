# Role overhaul plan

**Date:** 2026-12-22
**Issue:** [#57](https://github.com/Barries-Development-Team/Bullwheel/issues/57)
**Status:** All four phases implemented 2026-12-23. The Phase 1 step 1 check is done: the only
override, on Product Price, was cleared on the dev site and in production on 2026-12-23.
**Basis:** Bullwheel 1.2.10 and Frappe 16.68.0. All phases were tested on a throwaway site with
no Ascend database, Phase 3 in a browser. None of them has been tried against Ascend or a real printer.

## Why non-admins are blocked

The role fixture works, but it only creates the *names* "Warehouse Staff" and "Warehouse Manager".
What a role may do is stored in the `permissions` list of each DocType's JSON file, and those lists
were almost never filled in. Of Bullwheel's 19 non-child DocTypes:

| Role | DocTypes it can use |
|---|---|
| System Manager | 19 |
| Warehouse Staff | 2 (New Product, Bulk Product Import) |
| Warehouse Manager | 0 |

How that produces the reported problems:

- **Printing.** The print endpoints have no role check. The dialog fails first, because its Printer
  field links to Label Printer, which only System Manager can read. Users also cannot open the
  Warehouse Location, Ascend Product or Order Receipt forms that hold the print buttons.
- **Creating shelves.** Warehouse Location grants only System Manager.
- **Receiving.** The workflow lets Warehouse Staff press *Mark Arrived* and Warehouse Manager press
  *Complete Receiving*, but neither role can read an Order Receipt. System Manager is on neither
  transition, so an admin needs both warehouse roles as well.
- **New Product.** Staff may create one, but cannot read the Vendor, Product Category, Description
  Template or Product Pricing Rule records that its Link fields search.

There is also the opposite problem: some server code never checks permissions (Phase 2).

## Approach

**Keep permissions in the DocType JSON, not in fixtures.** They are reviewed in git with the DocType,
and `bench migrate` applies them whenever the file changes. The alternative is exporting `Custom DocPerm`
as a fixture. Once a DocType has any Custom DocPerm row, Frappe ignores all of its JSON permissions,
and rows deleted from a fixture stay on the site. `role.json` stays as it is, for role names only.

**Keep the two existing roles, and make each one complete.** Frappe roles do not inherit, so Warehouse
Manager gets its own row everywhere Staff has one. A manager then needs only one role assigned.

## Proposed permissions

R = read, W = write, C = create, D = delete. Print and report go with read. Export goes to Manager,
and Staff keeps the export it already has on two DocTypes. System Manager keeps its current access.

| DocType | Warehouse Staff | Warehouse Manager | Note |
|---|---|---|---|
| Warehouse Location | R W C | R W C D | Check-in and check-out save this document, so Staff needs W |
| Label Printer | R | R W C D | R makes the print dialog work |
| Swap Tag Batch | R W C | R W C D | |
| Order Receipt | R W C | R W C D | |
| New Product | R W C (as now) | R W C D | |
| Bulk Product Import | R W C (as now) | R W C D | |
| Ski with Bindings | R W C | R W C D | |
| Product Price | R W C | R W C D | Staff may change prices (decided 2026-12-22). Also needed by Swap Tag Batch printing and *Check Ascend* |
| Product Pricing Rule | R | R | Shipped as a fixture: every migrate overwrites site edits to the shipped rules |
| Description Template | R | R W C D | Managers maintain templates (decided 2026-12-22). Needs Phase 1 steps 4 and 5 first |
| Ascend Product, Vendor, Vendor Product, Product Category | R | R | Always read-only |
| Zebra Printer Label | – | – | Contains Jinja code. Printing loads it without a permission check |
| Ascend User | – | – | Employee addresses and phone numbers |
| Bullwheel Settings, SQL Server, API Integration Settings | – | – | Credentials and configuration |

## Phase 1: Grant access

This phase alone fixes the reported problems.

1. **Check production for overrides first.** List the `Custom DocPerm` records whose parent is a
   Bullwheel DocType. If any exist, the new JSON permissions will have no effect on those DocTypes.
   Copy anything worth keeping into the table above. The patch `reset_role_permission_overrides`
   then calls `frappe.permissions.reset_perms` for them, once per site. To list them:
   `bench --site <site> execute frappe.get_all --args "['Custom DocPerm']" --kwargs "{'pluck': 'parent', 'distinct': True}"`
2. **Add the permission rows** to the DocType JSON files, per the table.
3. **Update the `Order Receipt Receiving` workflow** on the dev site and re-export the fixture:
   - *Mark Arrived*: Staff, Manager, System Manager.
   - *Complete Receiving*: Manager, System Manager.
   - Editing while Submitted or Arrived: Staff, Manager, System Manager. Received stays System Manager.
   - A state or transition holds one role, so each extra role is an extra row.

4. **Stop shipping Description Templates as a fixture.** Every migrate re-imports the fixture, which would
   undo a manager's edits to the shipped templates and bring deleted ones back. Remove `"Description
   Template"` from `fixtures` in `hooks.py` *and* delete `fixtures/description_template.json`, because
   Frappe imports every file in that folder. Existing sites keep their templates. Move the JSON
   outside `fixtures/` and load it from an `after_install` hook, so new sites still get a starting set.
   From then on the site's database, not git, is the only copy of template changes, so it must be backed up.
5. **Limit what a template can run.** Templates render through `frappe.render_template`, which by default
   exposes much more than the product: `frappe.get_doc`, `frappe.get_all`, read-only SQL, `frappe.sendmail`
   and outbound web requests. Whoever can edit a template could read records outside their role and send
   them elsewhere. Frappe blocks some writes during rendering, but do not rely on that. In
   `DescriptionTemplate.render`, use a plain Jinja `SandboxedEnvironment` that receives only `doc`, passed
   as a dict of field values. All 30 shipped templates use only `doc`. Check templates added on the site,
   then ship this in the same release as the manager permission.

## Phase 2: Close the server-side gaps

The problems below describe the code before this phase. Bullwheel has 27 whitelisted endpoints. Three
checked permissions explicitly, and a few more were covered because they save a document. Any logged-in
user could call the rest, whatever their role.

| Where | Problem | Fix |
|---|---|---|
| Ascend DocType lists | Frappe's list endpoints (`frappe.desk.reportview.get`, `get_list`, `get_count`) skip the permission check for virtual DocTypes, and so does our `get_list`. Any logged-in user can request Ascend User records | Wrap the three through `override_whitelisted_methods`: check read (or select), then call the original. Do not put the check in the controller's `get_list`, because internal `frappe.get_all` calls use it too. `frappe.client.get_count` and `/api/v2/doctype/<doctype>/count` call Frappe's count directly, skipping the overrides, so the controller's `get_count` checks as well |
| `set_swap_prices` | Changes existing prices with `frappe.db.set_value`, which skips permissions | Require write on Product Price, or on New Product for a pending product, plus create for a new price. Check every row before writing any |
| `queue_update_table`, `queue_add_or_increment_item` | The save happens in a background job. A user without access sees "Queued" or "Added" and the change is silently lost | Check write on the Order Receipt before queueing |
| `export_received_batch` | The re-download path never saves, so it never checks | Check write at the top, for both paths |
| `print_labels`, `print_charger_tags`, `print_bss_tags` | No check | Read on the Label Printer, plus print on each resolved document |
| `test_connection` (SQL Server and Label Printer) | No check | Write on the record being tested |
| Read-only lookups: `scan_item`, `get_vendor_id`, `get_values`, `get_swap_prices`, `get_product_locations`, `resolve_scanned_product`, `get_pending_products`, `generate_vpn`, `vendor_product_match_count`, `generate_description`, `compute_swap_and_online_price` | No check | Read on the DocType being looked up |

`get_recommended_print_media` stays open on purpose, as its docstring explains. Order
Receipt now also enforces the workflow's edit roles on the server, when a change is queued, when the order
is saved and when it is deleted, so only System Manager can change or delete a Received order. Frappe enforces those roles only
in the browser. Exporting a Received order still works for both warehouse roles, because it only marks
rows received.

## Phase 3: Hide what a user cannot do

The server enforces the rules. This phase avoids buttons that end in an error.

The buttons follow the user's permissions, not role names, so a role added later works without changes.

| Shown only with | What |
|---|---|
| Write on Product Price | *Edit Swap Price*, *Edit Online Price* |
| Write on Warehouse Location | *Check In*, *Check Out*, the shelf scan box |
| Read on Warehouse Location | *Find Product*, *Find Products*, the Warehouse Locations block |
| Read on Label Printer | Every print button, and the Swap Tag and Charger/BSS blocks |
| Write on Order Receipt | The *Receiving* menu (exports and import instructions) |
| Write on Order Receipt, and an edit role for its workflow state | *Order Item Actions* and the scan box |
| Write on New Product | *Check Ascend* and the status actions |
| Write on the form's own DocType | *Test Connection* (SQL Server, Label Printer), the Bulk Product Import buttons, the Swap Tag Batch scan box |

Frappe already hides sidebar links and shortcuts to DocTypes a user cannot read. It does not hide our
custom workspace blocks, so those check permissions in their own scripts. A user with no warehouse role
can still open the four workspaces, but finds them empty.

## Phase 4: Keep it from regressing

- **Permission table test** (`test_role_permissions.py`). Holds the table in one Python dict and compares
  it with every DocType JSON file. It fails when a DocType has no entry, or when Manager has less than Staff.
- **Endpoint test** (`test_endpoint_permissions.py`). Finds every `@frappe.whitelist()` function and fails
  on one that is neither tested for a permission check nor on the short list of open endpoints.
- **Role tests** (`test_role_permissions.py`) with a Staff user, a Manager and a user with neither role:
  create a shelf, check an item in and out, print, receive and change an order, change a price, match an
  imported New Product, list Ascend Users, and edit and delete a Description Template.
- **Template tests** were added in Phase 1.
- **Migrate warning** (`role_permissions.py`) when a Bullwheel DocType has Custom DocPerm rows.
- **Documentation:** [`ROLES.md`](ROLES.md) is the guide to keep current. This plan is a record.

## Rollout

1. Apply to the dev site with `bench --site barriesdev.localhost migrate`, then run the tests.
2. Log in as a test user holding *only* Warehouse Staff, then *only* Warehouse Manager. Print from each
   screen, create a shelf, and receive an order end to end. Testing as an admin hides these bugs.
3. Release Phases 1 to 3 together if practical. Phase 1 can go first if staff are blocked now: the
   Phase 2 gaps already exist, and Phase 1 does not widen them.
4. In production, assign each user a role, then remove System Manager from anyone who was given it only
   as a workaround. Role assignments live on the site, not in git.

To roll back, reinstall the previous release and migrate. User role assignments are not affected.

## Decisions

**Decided**

- **Warehouse Staff may change prices** (Carter, 2026-12-22). Staff get read, write and create on Product
  Price. Deleting a price stays with Manager. The `set_swap_prices` check in Phase 2 is still needed, to
  stop users who hold neither warehouse role.

- **Warehouse Managers may write, create and delete Description Templates** (Carter, 2026-12-22). Staff
  stay read-only. Frappe still refuses to delete a template that a New Product uses.

- **Only System Managers may delete a Received order** (Carter, 2026-12-23). Managers keep delete on
  Order Receipt for orders not yet received. The check follows the workflow's edit roles for Received.

**Open**

1. **Does anyone outside the warehouse need access, such as the front desk?** Proposed: not in this
   change. A read-and-print role would be one more column in the table.
2. **May Staff see costs?** Proposed: yes, because receiving requires entering them. Hiding them would
   need field-level permissions and a different receiving form.
