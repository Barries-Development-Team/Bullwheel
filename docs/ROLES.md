---
title: Roles and Permissions
parent: Using Bullwheel
nav_order: 4
---

# Roles and permissions

Bullwheel has two roles, **Warehouse Staff** and **Warehouse Manager**. Give each warehouse user one of
them. System Manager can do everything and is not needed for warehouse work. The reasons behind this
design are in [`ROLE_OVERHAUL_PLAN.md`](https://github.com/Barries-Development-Team/Bullwheel/blob/main/docs/ROLE_OVERHAUL_PLAN.md).

## What each role may do

R = read, W = write, C = create, D = delete. Every role that can read can also print and report.
Managers can export whatever they can read. Staff can export only New Product and Bulk Product Import.

| DocType | Warehouse Staff | Warehouse Manager |
|---|---|---|
| Warehouse Location | R W C | R W C D |
| Swap Tag Batch | R W C | R W C D |
| Order Receipt | R W C | R W C D |
| New Product | R W C | R W C D |
| Bulk Product Import | R W C | R W C D |
| Ski with Bindings | R W C | R W C D |
| Product Price | R W C | R W C D |
| Label Printer | R | R W C D |
| Description Template | R | R W C D |
| Product Pricing Rule | R | R |
| Ascend Product, Vendor, Vendor Product, Product Category | R | R |
| Zebra Printer Label, Ascend User, Bullwheel Settings, SQL Server, API Integration Settings | – | – |

The `Order Receipt Receiving` workflow adds its own limits: Staff and Managers can mark an order
arrived, only Managers and System Managers can complete receiving, and only System Managers can change,
rename or delete a Received order. Both warehouse roles can still export a Received order.

## Where permissions live

| What | Where |
|---|---|
| Role names | `bullwheel/fixtures/role.json` |
| What a role may do | The `permissions` list in each DocType's JSON file. `bench migrate` applies it |
| Workflow limits | `bullwheel/fixtures/workflow.json` |
| The table the tests compare against | `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` |
| Which users have a role | The site, not git |

Roles do not inherit in Frappe, so a Manager needs a row everywhere Staff has one.

## Changing a permission, or adding a DocType

1. Edit the DocType's permissions in the DocType editor on the dev site, which writes the JSON file.
   Do not use Role Permissions Manager: it creates an override (see below) and changes nothing in git.
2. Update `ROLE_PERMISSIONS` in `bullwheel/test_role_permissions.py` and the table above. A new DocType
   needs an entry even when neither role can use it.
3. Run the tests.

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
The update that brought in these roles deleted every such row once
(`patches/reset_role_permission_overrides.py`). Overrides made since are kept, and `bench migrate`
prints a warning naming the affected DocTypes. To see the rows, open the DocType in Role
Permissions Manager. To drop them and return to the shipped permissions:

```bash
bench --site <site> execute frappe.permissions.reset_perms --args "['Label Printer']"
```

The role tests in `test_role_permissions.py` can fail on a site with overrides, because they test the
permissions actually in effect.
