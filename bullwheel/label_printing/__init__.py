# Copyright (c) 2026, Barrie's Ski and Sports and contributors
# For license information, please see license.txt

import json

import frappe

from bullwheel.bullwheel_core import get_label
from bullwheel.bullwheel_core.exceptions import	PrintLabelNotConfigured

from bullwheel.label_printing.ZebraPrinter import ZebraPrinter
from bullwheel.label_printing.exceptions import *
from bullwheel.label_printing.resolution import resolve_print_items

# Bullwheel Settings label slots for numbered tags, which have no DocType behind them.
CHARGER_TAG_SLOT = "charger_tag"
BSS_TAG_SLOT = "bss_tag"

# Most numbers one numbered-tag request may print, so a mistyped range cannot empty a label
# roll. Keep in step with MAXIMUM_TAG_NUMBERS in public/js/utils/printing.js.
MAXIMUM_TAG_NUMBERS = 500

# The Recommended Print Media option on Zebra Printer Label meaning "prints on either type".
ANY_PRINT_MEDIA_OPTION = "None"


def describe_status_problems(status: dict) -> list:
	"""Translate the ~HS status flags into human-readable problem descriptions,
	returning an empty list when the printer reports no known problems."""
	problems = []
	if status.get("paper_out"):
		problems.append("out of paper/media")
	if status.get("head_open"):
		problems.append("printhead is open")
	if status.get("paused"):
		problems.append("paused")
	return problems


@frappe.whitelist()
def test_connection(**kwargs):
	"""Verify that a configured Label Printer is reachable and report its host
	status, surfacing the outcome to the user via a colored message box."""
	document = json.loads(kwargs.get('doc'))
	printer_document = frappe.get_doc("Label Printer", document.get('name'))
	printer_document.check_permission("write")

	# A Browser printer is reached from the user's own machine, never from the server,
	# so there is nothing here to test.
	if printer_document.connection_method == "Browser":
		frappe.msgprint(
			msg="Browser printers are reached from the user's computer through the Bullwheel Print Service, so the server cannot test them.",
			title="Connection Test Unavailable",
			indicator="orange",
		)
		return

	result = ZebraPrinter(printer_document).test_connection()

	if isinstance(result, PrinterException):
		frappe.msgprint(
			msg=f"Could not reach the printer. Please check the IP address, port, and that the printer is powered on and connected to the network. The error is as follows:\n{result}",
			title="Connection Test Failed",
			indicator="red",
		)
		return

	problems = describe_status_problems(result)
	if problems:
		frappe.msgprint(
			msg="The printer is reachable but reports: " + ", ".join(problems) + ".",
			title="Printer Not Ready",
			indicator="orange",
		)
	else:
		frappe.msgprint(
			msg="Connection test succeeded! The printer is reachable and ready.",
			title="Success",
			indicator="green",
		)


@frappe.whitelist()
def get_recommended_print_media(slot: str):
	"""Return the Recommended Print Media configured on the Zebra Printer Label for
	`slot`, or None when any media will do: the label's value is blank or the "None"
	option, or the slot itself has no label configured yet. Lets the print dialog filter the printer picker to physically
	compatible hardware without requiring the calling user to have read access to
	Bullwheel Settings or Zebra Printer Label."""
	try:
		label = get_label(slot)
	except PrintLabelNotConfigured:
		return None
	if label.recommended_print_media == ANY_PRINT_MEDIA_OPTION:
		return None
	return label.recommended_print_media or None


def get_configured_label(slot: str):
	"""Return the Zebra Printer Label configured for `slot`, throwing a user-facing
	message when Bullwheel Settings has none."""
	try:
		return get_label(slot)
	except PrintLabelNotConfigured:
		frappe.throw(
			f"No label is configured for '{slot}'. Ask a System Manager to choose one in "
			"Bullwheel Settings ▸ Printing ▸ Labels."
		)


def get_enabled_printer(printer_name: str):
	"""Return the named Label Printer, throwing if the user may not use it or it is disabled."""
	printer_document = frappe.get_doc("Label Printer", printer_name)
	frappe.has_permission("Label Printer", "read", doc=printer_document, throw=True)
	if printer_document.disabled:
		frappe.throw(f"Label Printer '{printer_name}' is disabled and cannot be used for printing.")
	return printer_document


def deliver_zpl(printer_document, printer_name: str, zpl: str) -> dict:
	"""Send rendered ZPL to a Network or USB printer, or hand it back to the client for a
	Browser printer, which the server cannot reach. Returns the print outcome."""
	if printer_document.connection_method == "Browser":
		return {
			"status": "browser",
			"printer": printer_name,
			"media_type": printer_document.type,
			"dpi": printer_document.dpi,
			"zpl": zpl,
		}

	try:
		with ZebraPrinter(printer_document) as printer:
			printer.send(zpl)
	except PrinterConnectionError:
		return {"status": "connection error", "printer": printer_name}

	return {"status": "success", "printer": printer_name}


def render_label_zpl(printer_document, slot: str, items: list, doctype: str = None) -> str:
	"""Resolve each item to a natively printable document and render the Zebra Printer
	Label configured for `slot` once per item with its own quantity, returning the
	concatenated ZPL. Throws, rendering nothing, if the slot has no label, any item cannot be
	resolved, or the user may not print one of the resolved documents."""
	label = get_configured_label(slot)

	target_doctypes = [row.target_doctype for row in (label.get("target_doctypes") or [])]
	resolved_items, failure_messages = resolve_print_items(
		items, default_doctype=doctype, target_doctypes=target_doctypes
	)

	if failure_messages:
		frappe.throw(
			"Nothing was printed. The following items cannot be printed:<br>"
			+ "<br>".join(failure_messages),
			title="Cannot Print Labels",
		)
	if not resolved_items:
		frappe.throw("No items to print.")

	# Duplicate selections (e.g. two order items resolving to the same product) render
	# from one fetched document instead of hitting SQL Server once per row.
	document_cache = {}
	zpl = ''
	for native_doctype, native_name, quantity in resolved_items:
		cache_key = (native_doctype, native_name)
		if cache_key not in document_cache:
			try:
				document_cache[cache_key] = frappe.get_doc(native_doctype, native_name)
			except frappe.DoesNotExistError:
				frappe.throw(f"Nothing was printed. {native_doctype} '{native_name}' was not found.")
			frappe.has_permission(native_doctype, "print", doc=document_cache[cache_key], throw=True)
		zpl += label.render(document_cache[cache_key], printer_document, quantity)
	return zpl


# Multi-Label Print
@frappe.whitelist()
def print_labels(printer_name: str, slot: str, items, doctype: str = None):
	"""Resolve each requested item to a natively printable document, render the Zebra
	Printer Label configured for the given Bullwheel Settings slot once per item with
	its own quantity, and deliver the concatenated ZPL in one transmission.

	`items` is a list (or JSON string) of {doctype?, name, quantity?} dicts; `doctype`
	is the default for items that do not carry their own. Items on a Resolved doctype
	are followed to their Native document server-side (see label_printing/resolution.py),
	so callers pass whatever identifiers they have in scope. If any item cannot be
	resolved, nothing prints.

	Network and USB printers are sent the ZPL over a socket from here. Browser printers
	cannot be reached from the server, so the ZPL is returned to the client instead,
	which forwards it to the Bullwheel Print Service on the user's own machine."""

	if isinstance(items, str):
		items = frappe.parse_json(items)
	if not items:
		frappe.throw("No items were provided to print.")

	printer_document = get_enabled_printer(printer_name)
	zpl = render_label_zpl(printer_document, slot, items, doctype)
	return deliver_zpl(printer_document, printer_name, zpl)


def parse_numbered_tag_items(items: list, require_size: bool = False) -> list[dict]:
	"""Validate requested numbered tags and return them as {number, size, quantity} dicts.
	An absent quantity means one copy and a quantity below 1 skips the number, matching
	resolve_print_items. Throws if any item is invalid — or, with `require_size`, if any
	printed item has a blank size — so a bad request prints nothing."""
	if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
		frappe.throw("Tags must be given as a list of numbers and quantities.")
	if len(items) > MAXIMUM_TAG_NUMBERS:
		frappe.throw(f"At most {MAXIMUM_TAG_NUMBERS} numbers can be printed at once.")

	tags = []
	for item in items:
		number_text = str(item.get("name") or "").strip()
		if not number_text.isdecimal() or int(number_text) < 1:
			frappe.throw(
				f"Nothing was printed. '{frappe.utils.escape_html(number_text)}' is not a valid tag number."
			)
		quantity = 1 if item.get("quantity") is None else frappe.utils.cint(item.get("quantity"))
		if quantity < 1:
			continue
		size = frappe.utils.cstr(item.get("size")).strip()
		if require_size and not size:
			frappe.throw(f"Nothing was printed. Number {int(number_text)} has no size.")
		tags.append({"number": int(number_text), "size": size, "quantity": quantity})

	if not tags:
		frappe.throw("No tags to print.")
	return tags


def print_numbered_tags(printer_name: str, slot: str, items, build_document, require_size: bool = False) -> dict:
	"""Render the label configured for `slot` once per requested number and deliver the
	concatenated ZPL in one transmission. Numbered tags have no DocType, so there is no
	document to resolve: `build_document` turns each parsed tag into the stand-in fields
	the slot's template reads as `doc`."""
	if isinstance(items, str):
		items = frappe.parse_json(items)

	tags = parse_numbered_tag_items(items, require_size)
	printer_document = get_enabled_printer(printer_name)
	label = get_configured_label(slot)

	zpl = "".join(
		label.render(frappe._dict(build_document(tag)), printer_document, tag["quantity"]) for tag in tags
	)
	return deliver_zpl(printer_document, printer_name, zpl)


@frappe.whitelist()
def print_charger_tags(printer_name: str, items):
	"""Print one Charger Tag per charger number. `items` is a list (or JSON string) of
	{name, quantity?} dicts, where `name` is the charger number."""
	return print_numbered_tags(
		printer_name, CHARGER_TAG_SLOT, items, lambda tag: {"charger_number": tag["number"]}
	)


@frappe.whitelist()
def print_bss_tags(printer_name: str, items):
	"""Print one BSS Tag per rental item number. `items` is a list (or JSON string) of
	{name, size, quantity?} dicts, where `name` is the tag number and `size` is free text
	such as a ski length or shoe size."""
	return print_numbered_tags(
		printer_name,
		BSS_TAG_SLOT,
		items,
		lambda tag: {"tag_number": tag["number"], "size": tag["size"]},
		require_size=True,
	)
