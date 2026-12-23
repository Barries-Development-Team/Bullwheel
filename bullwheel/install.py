# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""Steps that run once, when Bullwheel is first installed on a site."""

import json
from pathlib import Path

import frappe

# Deliberately outside fixtures/: a fixture is re-imported on every migrate, which would undo
# the changes Warehouse Managers make to these templates.
STARTER_TEMPLATES_PATH = Path(__file__).parent / "ascend/starter_data/description_template.json"


def after_install():
	"""Give a new site its starting data."""
	add_starter_description_templates()


def add_starter_description_templates():
	"""Insert each starter Description Template the site does not already have."""
	for values in json.loads(STARTER_TEMPLATES_PATH.read_text(encoding="utf-8")):
		if not frappe.db.exists("Description Template", values["template_name"]):
			frappe.get_doc(values).insert(ignore_permissions=True)
