# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""The role overhaul moved Bullwheel's permissions into each DocType's JSON file. Frappe ignores those
for any DocType with Custom DocPerm rows on the site (from Role Permissions Manager), so delete the
rows once, returning every Bullwheel DocType to the permissions shipped in git. Overrides made after
this patch are kept; migrate only warns about them. See documentation/ROLES.md."""

import click
import frappe
from frappe.permissions import reset_perms

from bullwheel.role_permissions import overridden_doctypes


def execute():
	"""Delete the Custom DocPerm rows of every Bullwheel DocType, naming each DocType reset."""
	for doctype in overridden_doctypes():
		reset_perms(doctype)
		frappe.clear_cache(doctype=doctype)
		click.echo(f"Reset role permissions of {doctype} to the ones shipped with Bullwheel.")
