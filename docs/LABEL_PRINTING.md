---
title: Label Printing
parent: Developing
nav_order: 3
---

<!-- {% raw %} Stops Jekyll from running the Jinja examples below. -->

# Label Printing

How printing works, and how to add printers, templates and buttons. For everyday use, see the
[Printing Labels](guides/printing-labels.md) guide.

Bullwheel prints to Zebra printers by sending them **ZPL**, Zebra's label language, without a printer
driver on the server. A print job has three parts:

- a **Label Printer** record: which printer, and how to reach it
- a **Zebra Printer Label** record: the label's layout, as a ZPL template
- a **slot** in Bullwheel Settings, such as `swap_tag`: which layout to use for each type of label

## Where to print

| From | Prints |
|---|---|
| Ascend Product, Vendor Product and New Product forms | Swap Tag, Ascend Tag, Online Tag |
| Order Receipt form | The same tags, for the selected order items |
| Warehouse Location form | Location label |
| Swap Tag Batch form | Swap tags for every row marked *Print* |
| *Label Printing* workspace | A swap tag for each scan, and numbered Charger and BSS tags |

Every print dialog asks for a printer. It offers only enabled printers that suit the label, and
remembers each user's last printer for each label type.

**Swap Tag Batch prices.** Labels always print the product's saved swap price, and saving a batch resets its
*Swap Price* column to that. If a price was edited since, the form saves the new price before printing, and
restores the old one afterwards if the user chose *Use for This Print Only*.

## Setting up a printer

Create a **Label Printer** and choose its *Connection Method*:

| Method | Use it when | Address to enter |
|---|---|---|
| **Network** | The server can reach the printer over the network | The printer's *IP Address*, and *Port* (default 9100) |
| **USB** | The printer is attached to a computer the server can reach | *Connected Computer Address* |
| **Browser** | The server cannot reach the computer, for example for a remote user | None. The job goes to the user's own computer |

USB and Browser need the [print service](BULLWHEEL_PRINT_SERVICE.md) on the computer with the printer. Staff
install it with the [Remote USB Printing](guides/remote-usb-printing.md) guide. A Browser record is shared by
everyone with that printer model, so create one per model, not per device.

- **DPI** must match the printer, because label layouts are calculated from it.
- **Media Type** (Direct Thermal or Thermal Transfer) decides which labels offer this printer.
- **Test Connection** works for Network and USB. It reports paper out, paused, or an open printhead if
  the printer answers. A USB printer usually reports only that it is reachable.

## Label templates

A **Zebra Printer Label** holds a ZPL template written in Jinja, with these variables:

| Variable | Contents |
|---|---|
| `doc` | The record being printed |
| `printer` | The Label Printer. Use `printer.dpi` for sizes |
| `label` | This label record. Use `label.width` and `label.height`, in inches |
| `quantity` | How many copies to print |

- The template must contain `^XA`, `^XZ` and `^PQ{{ quantity }}` outside comments, or it cannot be saved.
- **Target DocTypes** lists the records the template can print. Anything else is refused before printing.
  Leave it empty to accept any record.
- **Recommended Print Media** limits the printers offered. *None*, or blank, offers all of them.

Bullwheel ships default templates for the Ascend Tag, Swap Tag, Warehouse Location, Charger Tag and BSS
Tag. There is none for the Online Tag. The defaults are fixtures, so **every migrate overwrites changes
made to them on a site**. To customize one, copy it under a new name and select the copy in Bullwheel
Settings.

### Tips for writing ZPL

- **Remove `^` and `~` from inserted text**, because they start ZPL commands:
  `{{ doc.description | replace('^', ' ') | replace('~', ' ') }}`.
- **Calculate positions from the DPI.** ZPL positions are in dots, so work them out in Jinja:
  `{%- set width = (label.width * printer.dpi) | int -%}`.
- **Center text** with `^FO0,y^FB<label width>,1,0,C`.
- **Center a barcode by hand.** `^FB` does not move barcodes. A Code 128 barcode is about
  `(11 * characters + 35) * module_width` dots wide, so start it at
  `(label width - barcode width) / 2`.
- **Give barcodes a fallback.** A New Product has no Store SKU until it is imported, so use
  `doc.upc or doc.store_sku or doc.vpn`.

## Adding a label type

Each label type has a *slot*: a field in **Bullwheel Settings ▸ Printing ▸ Labels** that links to a
Zebra Printer Label. The current slots are `swap_tag`, `ascend_tag`, `online_tag`,
`warehouse_location`, `charger_tag` and `bss_tag`.

1. Add a Link field to the Bullwheel Settings DocType, with options `Zebra Printer Label`. Its fieldname
   is the slot, for example `rental_tag`.
2. Use that slot in a print button (below).
3. Run `bench migrate`, then choose a template for the new field in Bullwheel Settings.

Before each migrate, `validate_label_slots.py` stops the migration if code uses a slot with no matching
field. It only finds slots written out literally: `slot: '…'` or `slot = '…'` in JavaScript and Custom
HTML Blocks, and `*_SLOT = "…"` in Python. Don't build slot names at runtime.

## Adding a print button

In a form script:

```js
bullwheel.printing.add_print_button({ frm, label: 'Print Rental Tag', slot: 'rental_tag' });
```

In a list view, as an action on the checked rows (no list uses this yet):

```js
frappe.listview_settings['Warehouse Location'] = {
	onload(listview) {
		bullwheel.printing.add_list_print_button({ listview, label: 'Print Labels', slot: 'warehouse_location' });
	},
};
```

| Option | Meaning |
|---|---|
| `frm` or `listview` | Required |
| `label`, `slot` | Required. The label is also the dialog's title |
| `items` | What to print. Forms only. Defaults to the form's own document |
| `doctype` | DocType of items that don't name their own. Defaults to the form's or list's DocType |
| `group` | Button group. Forms only. Defaults to `Print Labels` |
| `empty_message` | Shown when there is nothing to print |
| `method` | Server method. Defaults to `bullwheel.label_printing.print_labels` |

`items` can be a name, a list of names, a list of `{doctype?, name, quantity?, label?}`, or a function
of `frm` that returns any of these, directly or as a promise. The dialog lets the user change each
item's quantity. Setting it to 0 or deleting the row skips the item.

The buttons appear only for users who can read Label Printer. For a custom dialog, these are also
available on `bullwheel.printing`:

| Function | Use |
|---|---|
| `show_print_dialog({title, items, slot, on_submit})` | The standard dialog, with your own submit step |
| `prepare_printer_picker(slot)` | Resolves to `{field, remember}`: the printer field, and a function to call when printing |
| `send_print_request({method, printer_name, slot, doctype, items, label})` | Sends a job. Resolves once it has been handled |

Never send ZPL or call a print method in any other way. `send_print_request` also handles Browser
printers and reports errors.

## Which record gets printed

Templates can only print certain records, such as an Ascend Product. Other records lead to one: an order
item points to a Vendor Product, which points to an Ascend Product. The server follows these links, so
client code passes whatever record it has. A controller names the field to follow:

```python
class VendorProduct(AbstractVirtualDocType):
	LABEL_RESOLUTION_FIELD = 'product'
```

It stops at a DocType that names no field, or at one of the label's *Target DocTypes*.

`LABEL_RESOLUTION_OPTIONAL = True` means "print this record itself while the field is empty". New Product
uses it: it prints itself until it is imported, then prints from its Ascend Product. An optional link is
followed whenever it is set, even if the label targets the record's own DocType.

If any item cannot be resolved, **nothing is printed** and the message lists every problem.

## Server methods

All are in `bullwheel.label_printing`. They require read access to the Label Printer and refuse a
disabled one.

| Method | Slot | Items |
|---|---|---|
| `print_labels(printer_name, slot, items, doctype=None)` | Any | `[{doctype?, name, quantity?}]` |
| `print_charger_tags(printer_name, items)` | `charger_tag` | `[{name, quantity?}]`. The template reads `doc.charger_number` |
| `print_bss_tags(printer_name, items)` | `bss_tag` | `[{name, size, quantity?}]`. The template reads `doc.tag_number` and `doc.size` |

- A missing quantity means 1, and 0 skips the item.
- `print_labels` also requires print permission on each record it prints.
- In the numbered tag methods, `name` is the number. Chargers and rental items have no DocType, so nothing
  is looked up. At most 500 numbers can be printed at once.
- The result is `{"status": "success"}`, `{"status": "connection error"}`, or `{"status": "browser"}`
  with the ZPL for the browser to send on. All include `printer`.

## Code map

| Code | Role |
|---|---|
| `label_printing/__init__.py` | Print methods and *Test Connection* |
| `label_printing/ZebraPrinter.py` | Sends ZPL over TCP and reads the printer's status |
| `label_printing/resolution.py` | Follows `LABEL_RESOLUTION_FIELD` |
| `label_printing/validate_label_slots.py` | The slot check before migrate |
| `label_printing/doctype/` | Label Printer, Zebra Printer Label, Swap Tag Batch |
| `public/js/utils/printing.js` | `bullwheel.printing` |
| `fixtures/zebra_printer_label.json` | Default templates |

A successful send means the printer accepted the data, not that a label came out.

<!-- {% endraw %} -->
