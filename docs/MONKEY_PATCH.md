---
title: Frappe Patches and Overrides
parent: Developing
nav_order: 7
---

# Frappe Patches and Overrides

Bullwheel changes some of Frappe's behavior from inside the app, without editing Frappe. Review these on
every [Frappe upgrade](FRAPPE_UPGRADE_STABILITY.md).

| Change | Code | Why |
|---|---|---|
| [Name lookups on virtual DocTypes](#name-lookups-on-virtual-doctypes) | `monkey_patches/virtual_link_title.py` | Virtual DocTypes have no database table to look in |
| [Google Drive sign-in](#google-drive-sign-in) | `monkey_patches/google_oauth_patch.py` | Frappe has no callback for the `offsite_backups` app |
| [List permissions](#list-permissions) | `overrides/list_permissions.py` | Frappe does not check permissions when it lists a virtual DocType |
| [User time zone](#user-time-zone) | `overrides/default_user_timezone.py` | Keeps each user's time zone setting consistent |

The first two are **monkey patches**: they replace part of Frappe in memory. `bullwheel/__init__.py`
applies them when it is imported, which happens early in every Frappe process. Each is applied only once.
The other two are connected through `hooks.py`.

## Name lookups on virtual DocTypes

Frappe reads link titles with `frappe.db.get_value` and `get_values`. These query the DocType's table, and
a virtual DocType has none, so any form that needed a title from one failed with "Table doesn't exist".

The patch replaces both methods on Frappe's `Database` class. A call goes to the DocType's controller when:

- the DocType is virtual, **and**
- the filter is only on `name`: a single name, `=` or `in`

Every other call goes to Frappe's original method. So for a virtual DocType, `frappe.db.get_value` with any
other filter still fails. Use `frappe.get_all` or the
[framework's own methods](VIRTUAL_DOCTYPE_DEVELOPMENT.md#reading-ascend-data-from-code).

With this in place, *Show Title in Link Fields* works on virtual DocTypes. None of them uses it at present.

Details that matter when changing the patch:

- **Values can be up to an hour old.** They come from `frappe.get_cached_doc`, and Bullwheel is not told
  when Ascend changes.
- **The first lookup loads the whole record.** A controller can define a
  `get_link_field_values(name, fieldnames)` class method to load less. None does yet.
- **The check must not call itself.** Finding out whether a DocType is virtual calls `get_value` again, so
  a per-thread flag sends those inner calls to the original method.
- **A DocType that does not exist yet** counts as not virtual, which happens during a migrate.

Tests: `monkey_patches/test_virtual_link_title.py`.

## Google Drive sign-in

After a user signs in, Frappe looks up which method to call in `_DOMAIN_CALLBACK_METHODS`. The patch adds a
`drive` entry pointing to the `offsite_backups` app. If Frappe ever adds its own, that one is kept.

## List permissions

For a virtual DocType, Frappe's list methods call the controller without checking permissions, so any
logged-in user could have listed Ascend records. `override_whitelisted_methods` in `hooks.py` sends
`frappe.desk.reportview.get`, `get_list` and `get_count` to versions that check first.

Some of Frappe's count requests bypass those overrides, so `AbstractVirtualDocType.get_count` checks too.
`get_list` on the controller does not, because `frappe.get_all` uses it and must ignore permissions.

## User time zone

New users get the system time zone. On every save, the user's stored default is updated to match, so an old
value cannot take over.

## Overridden document methods

Some controllers also override methods that Frappe calls internally. They are listed under
[What Bullwheel depends on](FRAPPE_UPGRADE_STABILITY.md#what-bullwheel-depends-on).

## Adding a patch

Prefer a hook, such as `override_whitelisted_methods` or `doc_events`. If only a monkey patch will do:

1. Put it in `bullwheel/monkey_patches/` with an `apply()` function that does nothing the second time.
2. Call `apply()` from `bullwheel/__init__.py`.
3. Pass every case it does not handle to Frappe's original code.
4. Add it to this page, to [What Bullwheel depends on](FRAPPE_UPGRADE_STABILITY.md#what-bullwheel-depends-on),
   and to `bullwheel/test_frappe_internals.py`.
