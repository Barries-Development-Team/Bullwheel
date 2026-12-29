---
title: Client Utilities
parent: Developing
nav_order: 5
---

# Client Utilities

Shared JavaScript helpers, available on the global `bullwheel` object on every desk page. Form scripts,
list scripts and Custom HTML Blocks call them without importing anything.

| Namespace | File (in `bullwheel/public/js/utils/`) | Purpose |
|---|---|---|
| `bullwheel.printing` | `printing.js` | Print buttons and dialogs. See [Adding a print button](LABEL_PRINTING.md#adding-a-print-button) |
| `bullwheel.ascend` | `ascend.js` | Resolving a scan to a product |
| `bullwheel.warehouse` | `warehouse.js` | Checking stock in and out, and finding products |
| `bullwheel.forms` | `form_dialog.js` | Opening a full form in a dialog |

**To add one**, create `utils/<name>.js` starting with `frappe.provide('bullwheel.<name>')`, and import it
in `public/js/utilities.bundle.js`. `bench start` rebuilds these files when you change them. If it isn't
running, use `bench build --app bullwheel`.

## Resolving a scan: `bullwheel.ascend`

```js
bullwheel.ascend.resolve_scanned_product(scanned_value, (product) => {
	if (!product) return;   // nothing matched
	console.log(product.doctype, product.name, product.description, product.upc);
});
```

`resolve_scanned_product(identifier, on_resolved, on_cancel)` finds the product for a Store SKU, UPC,
vendor part number or New Product ID. It looks for an Ascend Product first, then a New Product. If several
match equally well, the user picks one. `on_cancel` runs if the user closes that dialog or the request
fails.

Store both `product.doctype` and `product.name`, since the result may be either kind of product.

`generate_vendor_acronym(vendor_name)` suggests a VPN prefix, for example `BSS` for "Barrie's Ski and
Sports".

## Warehouse stock: `bullwheel.warehouse`

| Function | What it opens |
|---|---|
| `check_in_item({on_success, product, product_type})` | Add a quantity of a product to a location |
| `check_out_item({on_success, product, product_type})` | Remove a quantity. Offers only locations that have the product |
| `product_location_dialog({product_sku, description, product_type})` | List the locations that hold a product |
| `product_lookup_field({get_dialog, on_change})` | A product field for your own dialog. Accepts any identifier |

- Leave out `product` to let the user scan or type one. Pass it to fix the dialog to that product.
- `product_type` is `Ascend Product` (the default) or `New Product`.
- `on_success(product, location, quantity)` runs after the server confirms the change.

These are used by the *Inventory* block on the Warehouse workspace and by the Ascend Product and New
Product forms.

### Server methods

In `bullwheel.warehouse.stock_handler`:

| Method | Behavior |
|---|---|
| `get_product_locations(product, product_type)` | Returns `[{parent, product, quantity}]`, where `parent` is the location |
| `check_in_item(product, location, quantity, product_type)` | Adds to the product's row, or creates it |
| `check_out_item(product, location, quantity, product_type)` | Subtracts, and removes the row at zero. Refuses more than is on hand |

- An imported New Product is treated as its Ascend Product.
- Changes are made by saving the Warehouse Location, so its rules and permissions always apply. Only
  *leaf* locations hold stock. *Group* locations hold other locations.

## Form in a dialog: `bullwheel.forms`

```js
frappe.model.with_doctype('New Product', () => {
	const seed_document = frappe.model.get_new_doc('New Product');
	seed_document.vendor = frm.doc.vendor;
	bullwheel.forms.open_form_dialog('New Product', {
		seed_document,
		after_insert: (new_product) => console.log(new_product.name),
	});
});
```

This opens the complete form without leaving the page. Unlike Frappe's Quick Entry, the form's own scripts
run. Both options can be left out.

While the dialog is open, Ctrl+S does not save it. Use its *Save* button.
