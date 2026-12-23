# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Permission checks for the desk's list endpoints on virtual DocTypes.

For a virtual DocType, Frappe's list endpoints hand the request straight to the controller without
checking permissions, so any logged-in user could list Ascend records (Ascend User holds employee
addresses). hooks.py routes those endpoints here through override_whitelisted_methods. The check is
not in AbstractVirtualDocType.get_list because internal frappe.get_all calls, which must ignore
permissions, go through it too."""

import frappe
from frappe.desk import reportview
from frappe.model.utils import is_virtual_doctype


def require_virtual_doctype_access():
	"""Refuse a request to list a virtual DocType the user may not read or select. Regular DocTypes
	are left to Frappe, which already checks them."""
	doctype = frappe.form_dict.get("doctype")
	if doctype and is_virtual_doctype(doctype):
		permission = "select" if frappe.only_has_select_perm(doctype) else "read"
		frappe.has_permission(doctype, permission, throw=True)


@frappe.whitelist()
def get():
	"""frappe.desk.reportview.get with a permission check for virtual DocTypes."""
	require_virtual_doctype_access()
	return reportview.get()


@frappe.whitelist()
def get_list():
	"""frappe.desk.reportview.get_list with a permission check for virtual DocTypes."""
	require_virtual_doctype_access()
	return reportview.get_list()


@frappe.whitelist()
def get_count():
	"""frappe.desk.reportview.get_count with a permission check for virtual DocTypes."""
	require_virtual_doctype_access()
	return reportview.get_count()
