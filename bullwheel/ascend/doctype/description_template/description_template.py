# Copyright (c) 2026, Barrie's Ski and Sports and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from jinja2 import DebugUndefined, TemplateError
from jinja2.sandbox import ImmutableSandboxedEnvironment

# Templates are edited by users, so they get their own sandbox with no `frappe` object: a template
# can only read the product it is describing. Do not switch to frappe.render_template, which exposes
# database reads, email and web requests.
TEMPLATE_ENVIRONMENT = ImmutableSandboxedEnvironment(undefined=DebugUndefined)


class DescriptionTemplate(Document):
	def render(self, product):
		"""Render this template's stored Jinja template into a description string, injecting
		`product` (a New Product document, or an equivalent field dict for an in-progress form)
		as `doc` so the template can read its field values. Collapses the rendered output's
		whitespace onto a single line, since templates are usually written across multiple
		lines for readability."""
		values = product.as_dict() if isinstance(product, Document) else product
		try:
			rendered = TEMPLATE_ENVIRONMENT.from_string(self.template).render(doc=frappe._dict(values))
		except TemplateError as error:
			frappe.throw(
				f"Description Template '{self.name}' could not be rendered: {frappe.utils.escape_html(str(error))}"
			)
		return " ".join(rendered.split())
