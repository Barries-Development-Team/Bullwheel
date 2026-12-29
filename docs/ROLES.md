---
title: Roles and Permissions
parent: Operations
nav_order: 1
---

# Roles and Permissions

Give each user one of these roles:

- **Warehouse Staff**: receiving, tagging and stock
- **Warehouse Manager**: the same, plus deleting records and managing printers and description templates
- **Barries Sales**: look up and find products, check them in and out, and print tags. No receiving or settings

System Manager can do everything and is not needed for everyday work.

## What each role may do

R = read, W = write, C = create, D = delete.

| DocType | Warehouse Staff | Warehouse Manager | Barries Sales |
|---|---|---|---|
| Warehouse Location | R W C | R W C D | R W |
| Swap Tag Batch | R W C | R W C D | R W C |
| Order Receipt | R W C | R W C D | – |
| New Product | R W C | R W C D | R |
| Bulk Product Import | R W C | R W C D | – |
| Ski with Bindings | R W C | R W C D | – |
| Product Price | R W C | R W C D | R |
| Label Printer | R | R W C D | R |
| Description Template | R | R W C D | – |
| Product Pricing Rule | R | R | – |
| Ascend Product, Product Category | R | R | R |
| Vendor, Vendor Product | R | R | – |
| Zebra Printer Label, Ascend User, Bullwheel Settings, SQL Server, API Integration Settings | – | – | – |

- Anyone who can read a DocType can also print it and run reports on it.
- Managers can export whatever they can read. Staff can export only New Product and Bulk Product Import.
  Sales cannot export.
- Barries Sales needs two permissions that look unrelated to its job. Every scan searches New Products as well as
  Ascend, so it needs to read them. Checking stock in or out saves the Warehouse Location, so it needs to
  write them, which also allows editing a location directly.
- The Order Receipt workflow adds its own limits. See [Order status](RECEIVING_FLOW.md#order-status).

## Where permissions live

| What | Where |
|---|---|
| Role names | `bullwheel/fixtures/role.json` |
| What a role may do | The `permissions` list in each DocType's JSON file, applied by `bench migrate` |
| Workflow limits | `bullwheel/fixtures/workflow.json` |
| The table the tests check against | `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` |
| Which users have a role | The site, not git |

Permissions are kept in the DocType JSON rather than in a `Custom DocPerm` fixture so that they are
reviewed with the DocType, and because one `Custom DocPerm` row makes Frappe ignore the whole JSON list.

## Changing a permission, or adding a DocType

1. Edit the DocType's permissions in the DocType editor on the dev site, which writes the JSON file.
   Do not use Role Permissions Manager: it creates an [override](#overrides-on-a-site) and changes
   nothing in git.
2. Update `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` and the table above. A new DocType
   needs an entry even when no role can use it.
3. Run the tests.

Frappe roles do not inherit, so Warehouse Manager needs a row everywhere Warehouse Staff has one. A
DocType that any role can use must also be linked from a sidebar or workspace.

## Adding a whitelisted method

`@frappe.whitelist()` only requires the caller to be logged in. A method that reads or changes anything
must check permissions itself, before doing any work:

```python
@frappe.whitelist()
def get_product_locations(product):
	frappe.has_permission("Warehouse Location", "read", throw=True)
```

- `document.save()`, `insert()` and `frappe.get_list` check permissions. `frappe.get_doc`,
  `frappe.get_all` and `frappe.db.*` do not.
- Check before `frappe.enqueue`. The user never sees an error raised in a background job.
- Add the method to a list in `bullwheel/test_endpoint_permissions.py`. The tests fail until you do.

In client scripts, show a button only to users who can use it, with `frm.has_perm('write')` or
`frappe.model.can_write('Warehouse Location')`. This is a convenience. The server check is the rule.

## Overrides on a site

Changing a DocType in Role Permissions Manager stores `Custom DocPerm` rows on that site. Frappe then
ignores **all** permissions in that DocType's JSON file, so later Bullwheel updates have no effect on it.
`bench migrate` prints a warning naming the affected DocTypes.

To drop the overrides on a DocType and return to the shipped permissions:

```bash
bench --site <site> execute frappe.permissions.reset_perms --args "['Label Printer']"
```

Version 1.3.0 deleted every existing override once, through `patches/reset_role_permission_overrides.py`.
The tests in `test_role_permissions.py` check the permissions actually in effect, so they can fail on a
site with overrides.
