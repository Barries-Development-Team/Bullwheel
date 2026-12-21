# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Checks that every label slot used in code is a label field on Bullwheel Settings.

A slot (e.g. 'swap_tag') names a label type. Printing looks its template up by that name, and
each user's last printer is remembered under it, so a slot without a matching field can
neither print nor be remembered. Wired to the before_migrate hook."""

import json
import re
from pathlib import Path

import frappe

LABEL_DOCTYPE = "Zebra Printer Label"
SETTINGS_PATH = Path("bullwheel_core/doctype/bullwheel_settings/bullwheel_settings.json")
HTML_BLOCK_FIXTURE_PATH = Path("fixtures/custom_html_block.json")

# Directories holding build output or dependencies rather than Bullwheel's own source.
EXCLUDED_DIRECTORIES = {"dist", "node_modules", "__pycache__"}

# A literal slot in JavaScript: `slot: 'swap_tag'` or `const slot = "swap_tag"`.
JAVASCRIPT_SLOT = re.compile(r"""\bslot\s*[:=]\s*(['"`])([^'"`]*)\1""")
# A slot constant in Python: `BSS_TAG_SLOT = "bss_tag"`.
PYTHON_SLOT = re.compile(r"""^\w*_SLOT\s*=\s*(['"])([^'"]*)\1""", re.MULTILINE)


def _app_path() -> Path:
	"""Return the directory of the bullwheel Python package."""
	return Path(frappe.get_app_path("bullwheel"))


def configured_label_slots(app_path: Path | None = None) -> set[str]:
	"""Return the fieldname of every Bullwheel Settings field linking to a Zebra Printer Label.
	Read from the DocType's JSON file because before_migrate runs before a newly added field
	reaches the database."""
	settings = json.loads(((app_path or _app_path()) / SETTINGS_PATH).read_text(encoding="utf-8"))
	return {
		field["fieldname"]
		for field in settings["fields"]
		if field["fieldtype"] == "Link" and field.get("options") == LABEL_DOCTYPE
	}


def _source_files(app_path: Path, suffix: str) -> list[Path]:
	"""Return the app's own source files with the given suffix, skipping build output."""
	return [
		path
		for path in sorted(app_path.rglob(f"*{suffix}"))
		if not EXCLUDED_DIRECTORIES.intersection(path.relative_to(app_path).parts)
	]


def referenced_label_slots(app_path: Path | None = None) -> dict[str, list[str]]:
	"""Return {slot: [where it is used]} for every slot written literally in the app's
	JavaScript, Custom HTML Block fixtures, and Python slot constants. A slot held in a
	variable is not visible here; its own literal is found where it is defined."""
	app_path = app_path or _app_path()
	references = {}

	def collect(pattern: re.Pattern, source: str, location: str):
		"""Record each slot that `pattern` finds in `source` as used at `location`."""
		for match in pattern.finditer(source):
			locations = references.setdefault(match.group(2), [])
			if location not in locations:
				locations.append(location)

	for path in _source_files(app_path, ".js"):
		collect(JAVASCRIPT_SLOT, path.read_text(encoding="utf-8"), path.relative_to(app_path).as_posix())

	for path in _source_files(app_path, ".py"):
		if not path.name.startswith("test_"):
			collect(PYTHON_SLOT, path.read_text(encoding="utf-8"), path.relative_to(app_path).as_posix())

	html_block_fixture = app_path / HTML_BLOCK_FIXTURE_PATH
	if html_block_fixture.exists():
		for block in json.loads(html_block_fixture.read_text(encoding="utf-8")):
			collect(JAVASCRIPT_SLOT, block.get("script") or "", f"Custom HTML Block '{block['name']}'")

	return references


def validate_label_slots(app_path: Path | None = None) -> None:
	"""Throw, blocking the migration, if code uses a label slot that Bullwheel Settings has no
	label field for. Every unknown slot is reported at once with the places that use it."""
	configured_slots = configured_label_slots(app_path)
	references = referenced_label_slots(app_path)

	problems = [
		f"'{slot}' (used in {', '.join(locations)})"
		for slot, locations in sorted(references.items())
		if slot not in configured_slots
	]
	if problems:
		frappe.throw(
			"Label Slot Validation: these label slots have no matching field in Bullwheel Settings: "
			+ "; ".join(problems)
			+ f". Correct the slot name, or add a Link field to {LABEL_DOCTYPE} with that fieldname "
			"under Bullwheel Settings ▸ Printing ▸ Labels.",
			title="Unknown Label Slot",
		)

	print(f"Label Slot Validation: {len(references)} slot(s) validated.")
