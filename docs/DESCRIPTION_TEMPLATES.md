---
title: Description Templates
parent: User Guides
nav_order: 7
---

<!-- {% raw %} Stops Jekyll from running the Jinja examples below. -->

# Description Templates

A **Description Template** builds a New Product's description from its other fields. Choose one in the
New Product's *Description Template* field. Templates are records written in
[Jinja](https://jinja.palletsprojects.com/templates/), so changing one needs no deployment.

- Warehouse Managers and System Managers can create, edit and delete templates. Warehouse Staff can
  read and use them.
- While a template is selected, *Description* is read-only. Clear the template to write it by hand.
- The form previews the description as fields change, and the server renders it again on every save. The
  saved value therefore always uses the template's current text.
- **Existing Product** entries ignore templates and copy the product's description.

## Writing a template

1. Create a **Description Template** and name it. The name is what staff see in the dropdown.
2. Write the template. The New Product is available as `doc`, so its brand is `{{ doc.brand }}`.
3. Save. It can be used immediately.

Line breaks and repeated spaces are collapsed to single spaces, so lay the template out however is
easiest to read.

### Example

```jinja
{{ doc.brand }} {{ doc.style_name }}
{%- if doc.size %} {{ doc.size }}cm{% endif %}
{%- if doc.year %} ({{ doc.year }}){% endif %}
{%- if doc.case %} - Case of {{ doc.case_quantity }}{% endif %}
```

→ `Rossignol Experience 88 170cm (2026) - Case of 4`

### Guard optional fields

A blank field prints the word `None` unless the template handles it:

```jinja
{{ doc.color }}                                  {# Wrong: prints "None" when blank #}
{{ doc.color | default('', true) }}              {# Prints nothing when blank #}
{% if doc.color %}, {{ doc.color }}{% endif %}   {# Also drops the comma #}
```

`brand`, `style_name`, `category`, `price` and `estimated_cost` are required on a New Product entry, so
a saved record always has them. During the preview of a new record any field can still be blank,
including `vpn`, which is generated on save.

### Fields

| Field | Meaning |
|---|---|
| `brand`, `style_name`, `style_number` | Brand, model name, style number |
| `category` | Ascend product category |
| `color`, `size`, `gender`, `season`, `year` | Attributes |
| `vpn`, `manufacturers_part_number`, `upc` | Vendor part number, manufacturer part number, UPC |
| `price`, `estimated_cost` | MSRP, cost |
| `case`, `case_quantity`, `case_upc`, `case_msrp` | Whether it is a case (0 or 1), and the case's details |
| `binding_brand_and_model` | Binding, for skis |

Any other New Product field also works on save. The live preview reacts only to the fields above.

## For developers

| Code (under `bullwheel/ascend/`) | Role |
|---|---|
| `doctype/description_template/description_template.py` | `render(product)` |
| `doctype/new_product/new_product.py` | `generate_description` (preview) and `_render_description` (on save) |
| `doctype/new_product/new_product.js` | `DESCRIPTION_SOURCE_FIELDS`: the fields that refresh the preview |
| `starter_data/description_template.json` | Templates added when Bullwheel is installed on a new site |

- **Templates run in their own Jinja sandbox** that receives only `doc`. They cannot read other records,
  send email or make web requests. Do not switch to `frappe.render_template`, which allows all three.
- **Templates are not a fixture.** They are loaded once, at installation, so updates never overwrite the
  changes managers make. The site's database holds the only copy, so it must be backed up.
- To make the preview react to another field, add it to `DESCRIPTION_SOURCE_FIELDS`.

<!-- {% endraw %} -->
