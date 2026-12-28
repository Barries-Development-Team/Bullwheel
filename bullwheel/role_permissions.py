# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Checks that a site uses the role permissions shipped in git. See documentation/ROLES.md."""

import click
import frappe


def overridden_doctypes() -> list[str]:
	"""Bullwheel DocTypes that have Custom DocPerm rows on this site. Frappe ignores every
	permission in the JSON file of such a DocType."""
	modules = frappe.get_all("Module Def", filters={"app_name": "bullwheel"}, pluck="name")
	doctypes = frappe.get_all("DocType", filters={"module": ["in", modules]}, pluck="name")
	return sorted(
		set(frappe.get_all("Custom DocPerm", filters={"parent": ["in", doctypes]}, pluck="parent"))
	)


def warn_about_permission_overrides():
	"""Name the overridden DocTypes at the end of a migrate. Only a warning, because an
	administrator may have customized permissions on purpose."""
	if doctypes := overridden_doctypes():
		click.secho(
			f"Bullwheel role permissions are overridden on this site for: {', '.join(doctypes)}. "
			"Permission changes shipped with Bullwheel have no effect on them. "
			"See 'Overrides on a site' in documentation/ROLES.md.",
			fg="yellow",
		)
