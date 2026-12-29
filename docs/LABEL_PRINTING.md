---
title: Label Printing
parent: Using Bullwheel
nav_order: 3
---

<!-- {% raw %} Stops Jekyll from running the Jinja examples below. -->

# Label Printing (Zebra / ZPL)

The **Label Printing** module prints to Zebra printers using **raw ZPL over a TCP socket** — no driver, spooler, or CUPS on the Bullwheel side. There is **no extra dependency**: the transport is Python's stdlib `socket`. Zebra printers listen on port **9100** and execute whatever ZPL bytes arrive.

The transport deliberately mirrors the SQL Server handler pattern (`MSSQLDatabase`), so the same conventions apply.

**Connection methods** — the `Label Printer.connection_method` field (`Network` / `USB` / `Browser`) selects how the rendered ZPL reaches the printer. For Network and USB, `ZebraPrinter` resolves it once in `__init__` into `target_host`/`target_port`:

- **Network** → the printer's own ZPL listener at `ip:port` (default `:9100`).
- **USB** → the **Bullwheel USB Print Service** at `connected_computer_address:9100`. The USB printer has no network port, so a small Windows-side relay service listens on TCP 9100 and forwards raw ZPL to the local printer via the Windows spooler (win32print RAW). From `ZebraPrinter`'s view both methods are identical — a fire-and-forget TCP send. The service port is fixed in `ZebraPrinter.USB_PRINT_SERVICE_PORT` (9100) and must match the service's `--port`.
- **Browser** → the server never contacts the printer. `print_labels` returns the rendered ZPL to the client, and `bullwheel.printing.send_print_request` POSTs it to the **Bullwheel Print Service on the user's own computer** (`BROWSER_PRINT_SERVICE_URL` in `printing.js`, `http://127.0.0.1:9110/print`). This works for remote users the server cannot reach. `ZebraPrinter` is never constructed and there is no Test Connection. See [Bullwheel Print Service HTTP contract](#bullwheel-print-service-http-contract).

## Files

| File | Role |
|---|---|
| `label_printing/ZebraPrinter.py` | `ZebraPrinter` — the transport primitive. Constructed from a `Label Printer` doc; resolves `target_host`/`target_port` from `connection_method`; context-manager `connect`/`close`; `send(zpl)`; `get_host_status()` / `test_connection()`. |
| `label_printing/exceptions.py` | `PrinterException` base + `PrinterConnectionError`, `PrinterSendError`, `PrinterStatusError`; `LabelResolutionError` (a data problem, not a transport problem). |
| `label_printing/__init__.py` | Whitelisted `test_connection` (msgprint green/orange/red) and `print_labels` — the app-wide print entry point; guards against `disabled` printers, resolves items, renders, sends once. |
| `label_printing/resolution.py` | Server-side resolution of print items to natively printable documents (the `LABEL_RESOLUTION_FIELD` hop logic). |
| `label_printing/validate_label_slots.py` | `before_migrate` check that every slot used in code is a Bullwheel Settings label field. |
| `label_printing/doctype/label_printer/` | `Label Printer` — device config (see below). `label_printer.js` adds the **Test Connection** form button. |
| `label_printing/doctype/zebra_printer_label/` | `Zebra Printer Label` — the template layer: `zpl` (Text) holds a **Jinja template** rendered per document; `render(doc, printer, quantity)` supplies `doc`, `printer`, `label`, `quantity` as context. |
| `label_printing/doctype/zebra_printer_label_target/` | Child rows of the `target_doctypes` multiselect (below). |
| `public/js/utils/printing.js` | Client framework: `bullwheel.printing.add_print_button` (forms) and `bullwheel.printing.add_list_print_button` (list views). Loaded globally via `utilities.bundle.js` / `app_include_js`. |
| `fixtures/zebra_printer_label.json` | Default label templates (Ascend Tag, Swap Tag, Warehouse Location). |

**`Label Printer` DocType** — device config: `printer_name` (autoname, unique), `connection_method` (Network/USB/Browser), `connected_computer_address` (USB only), `ip`/`port` (Network only, default 9100), `timeout` (Network/USB only, default 5s), `dpi`, `type` (Direct Thermal / Thermal Transfer), `location`, `disabled`. Per-method fields are toggled via `depends_on` / `mandatory_depends_on` on `connection_method`; the Test Connection button is hidden for Browser.

## Bullwheel Print Service HTTP contract

The Browser method relies on an HTTP endpoint in the Bullwheel Print Service, running on the same computer as the browser. The full service specification — both listeners, printer selection, security, and an acceptance checklist — is in [BULLWHEEL_PRINT_SERVICE.md](BULLWHEEL_PRINT_SERVICE.md). A summary of the Browser contract:

**Request** — `POST http://127.0.0.1:9110/print`, `Content-Type: application/json`:

| Field | Type | Meaning |
|---|---|---|
| `printer_name` | string | `name` of the Label Printer the user chose. |
| `media_type` | string or null | Label Printer `type` — `Direct Thermal` / `Thermal Transfer`. Null when unset. |
| `dpi` | integer | Label Printer `dpi`. |
| `zpl` | string | Rendered ZPL for every item, concatenated, ready to send to the printer as-is. |

**Response** — any 2xx means printed. Anything else is a failure: return a plain-text reason in the body and it is shown to the user.

**Port** — must be different from 9100, which the same service already uses for raw TCP (USB method). Changing it means updating `BROWSER_PRINT_SERVICE_URL` in `public/js/utils/printing.js`.

**CORS is required.** The Bullwheel page has a different origin from `127.0.0.1`, and a JSON POST triggers a preflight. The service must answer `OPTIONS /print` with:

- `Access-Control-Allow-Origin: <Bullwheel origin>` — echoed from an allow-list, never `*` (see the security section of the service spec)
- `Access-Control-Allow-Methods: POST`
- `Access-Control-Allow-Headers: Content-Type`
- `Access-Control-Allow-Private-Network: true` — Chrome/Edge *Private Network Access* may send `Access-Control-Request-Private-Network: true` when a public HTTPS page calls loopback, and block the request without this header.

Mixed content is not a problem: browsers treat `http://127.0.0.1` as a trustworthy origin, so a plain-HTTP service can be called from the HTTPS production site.

## Label templates and slots

ZPL layouts live in **`Zebra Printer Label`** records as Jinja templates (`zpl` Text field). The template receives `doc` (the resolved source document), `printer` (for `dpi`), `label` (for `width`/`height`), and `quantity` (emit it as `^PQ{{ quantity }}`). Saving a template that lacks `^XA`, `^XZ` or `^PQ{{ quantity }}` (outside Jinja comments) is refused — see `REQUIRED_ZPL_COMMANDS` in `zebra_printer_label.py`. Which template a print request uses is data-driven: **Bullwheel Settings ▸ Printing ▸ Labels** has one Link field per *slot* — `ascend_tag`, `online_tag`, `swap_tag`, `warehouse_location`, `charger_tag`, `bss_tag` — each pointing at a `Zebra Printer Label`. To add another, see [Adding a label type](#adding-a-label-type).

**`target_doctypes`** (Table MultiSelect on `Zebra Printer Label`) declares which DocTypes the template is designed to render — one template may serve several DocTypes as long as the field names its Jinja reads exist on all of them. When set, print requests whose items do not resolve to one of these DocTypes are rejected *before anything prints*; when empty, any document is accepted. The list also stops resolution early: a doctype the label explicitly targets is printable as-is, even if it declares a resolution field of its own.

**`recommended_print_media`** (Select on `Zebra Printer Label`) controls which printers the print dialogs offer. `Direct Thermal` or `Thermal Transfer` limits the list to enabled printers of that type. `None` (or blank) means the label prints on either, so every enabled printer is offered. `get_recommended_print_media` returns null for both.

**Remembered printers.** Print dialogs pre-fill the last printer the user printed that *slot* with, so Swap Tags and BSS Tags keep separate defaults even though both are Thermal Transfer. Choices are stored per user as `{slot: printer}` in `frappe.model.user_settings`, under `Label Printer by Slot`. A remembered printer that has since been disabled, deleted, or no longer matches the recommended media is not pre-filled. A dialog that does not go through `show_print_dialog` gets the same behaviour from `await bullwheel.printing.prepare_printer_picker(slot)`: use the returned `field` in the dialog and call `remember(printer_name)` when printing.

### Adding a label type

1. **Add its Link field** (options `Zebra Printer Label`) to the **Bullwheel Settings** DocType, under Printing ▸ Labels. The fieldname is the label type's *slot*, e.g. `rental_tag`.
2. **Use that fieldname as `slot`** in the print button or dialog, e.g. `bullwheel.printing.add_print_button({ frm, label: 'Print Rental Tag', slot: 'rental_tag' })`.
3. **Run `bench migrate`**, then select the label template for the new field in Bullwheel Settings.

Each user's last printer is then remembered for the new label type automatically; there is nothing else to register.

**Migration check.** `label_printing/validate_label_slots.py` runs before every migrate and **stops it** if code uses a slot that has no matching field, naming the slot and the file.

**Limitation:** the check only finds slot names written out literally in code: `slot: '...'` or `slot = '...'` in JavaScript and Custom HTML Block fixtures, and `*_SLOT = "..."` constants in Python. A slot name built at runtime is not checked; if it is wrong, its dialog fails to open with "Field … does not exist". Prefer literal slot names.

## Label Printing Framework

### Native vs Resolved DocTypes

- **Native** doctypes are the ones label templates render directly (e.g. **Ascend Product**, **Warehouse Location**, and a **New Product** that has not been imported yet).
- **Resolved** doctypes carry a Link or Dynamic Link field that eventually reaches a Native doctype. Their controller class declares which field to follow:

```python
class VendorProduct(AbstractVirtualDocType):
	LABEL_RESOLUTION_FIELD = 'product'  # Link → Ascend Product

class OrderReceiptItem(Document):
	LABEL_RESOLUTION_FIELD = 'vpn'      # Dynamic Link via item_type
```

Native doctypes declare nothing. The server hops these fields until it reaches a doctype with no declaration (or one in the label's `target_doctypes`):

```
Order Receipt Item ── vpn (Dynamic Link via item_type) ──▶ Vendor Product ── product ──▶ Ascend Product
```

**Optional hops.** A New Product is waiting to be imported into Ascend, so it has nothing to hop to yet. Its controller marks the hop optional:

```python
class NewProduct(Document):
	LABEL_RESOLUTION_FIELD = 'ascend_product'
	LABEL_RESOLUTION_OPTIONAL = True
```

While `ascend_product` is empty the New Product prints itself (the Ascend Tag, Swap Tag and Online Tag labels list **New Product** among their `target_doctypes`, and read the same field names as an Ascend Product). Once the field is set the hop is followed *before* `target_doctypes` is consulted, so an imported product prints from the live Ascend Product. A label template's barcode falls back from `doc.upc` to `doc.store_sku` to `doc.vpn`, since a pending product has no Store SKU yet.

The client therefore never round-trips to translate a selection: it sends whatever identifiers are in scope and the server (`label_printing/resolution.py`) does the rest. A visited-set plus depth cap (10) turns cyclic or runaway chains into a clear error.

**All-or-nothing:** if *any* requested item fails to resolve (broken link, dead end, target mismatch), `print_labels` throws naming every failing item and **nothing prints** — a mixed selection never partially prints on a shared printer.

### Server entry point: `print_labels`

`bullwheel.label_printing.print_labels` — the print entry point for anything backed by a document (numbered tags have their own methods, below); never touch `ZebraPrinter` from client code.

| Argument | Meaning |
|---|---|
| `printer_name` | `name` of the chosen `Label Printer`. Disabled printers are rejected. |
| `slot` | Bullwheel Settings ▸ Printing ▸ Labels slot: `ascend_tag`, `online_tag`, `swap_tag`, `warehouse_location`. |
| `items` | List (or JSON string) of `{doctype?, name, quantity?}` dicts. `quantity` defaults to 1; `quantity: 0` skips the item. |
| `doctype` | Optional default for items that carry no `doctype` of their own. |

Duplicate items resolving to the same native document are fetched once and rendered per requested quantity; all rendered ZPL is concatenated and sent in a single transmission. Rendering lives in `render_label_zpl(printer_document, slot, items, doctype)`; `print_labels` adds the guards and the transport.

Return value — `{"status": "success" | "connection error", "printer"}` for Network/USB, or `{"status": "browser", "printer", "media_type", "dpi", "zpl"}` for Browser. `send_print_request` handles all three: it forwards Browser jobs to the local service, shows red on a connection error or a service failure, and green otherwise. Its promise resolves only after that, so post-print work can be chained with `.then()`.

### Numbered tags: `print_charger_tags` and `print_bss_tags`

Chargers and BSS rental items have no DocType, so their numbered tags skip item resolution. Each method takes `(printer_name, items)` with at most 500 items, renders its slot's label once per number with a stand-in `doc`, and returns the same result as `print_labels`. Any invalid item means nothing prints.

| Method | Slot | Items | Template reads |
|---|---|---|---|
| `bullwheel.label_printing.print_charger_tags` | `charger_tag` | `{name: <number>, quantity?}` | `doc.charger_number` |
| `bullwheel.label_printing.print_bss_tags` | `bss_tag` | `{name: <number>, size, quantity?}` | `doc.tag_number`, `doc.size` |

`size` is free text (ski length, shoe size, etc.) and is required for every BSS tag printed. Both methods are thin wrappers around `print_numbered_tags`.

The client side is `bullwheel.printing.show_charger_tag_dialog()` and `show_bss_tag_dialog()`, opened by the **Charger and BSS Tagging** Custom HTML Block. The user enters a first and last number, and the table gets one row per number. **Quantity for All** overwrites every row's quantity; individual rows can then be edited, or skipped with quantity 0 or by deleting them. The BSS table also has a **Size** column.

### Client utilities (`bullwheel.printing`)

Both utilities share the same flow: normalize the items → show the **print dialog** (a required `Label Printer` link plus an editable grid of the items with per-item **Quantity**; deleting a row or setting its quantity to 0 skips that item) → one `frappe.call` to `method`.

**Items contract** — `items` may be given as any of:

```
• omitted                                → the form's own document (form buttons only)
• 'DOCNAME'                              → one item
• ['DOCNAME-A', 'DOCNAME-B']             → many items
• [{doctype?, name, quantity?, label?}]  → full form
• a (possibly async) callback returning any of the above; receives `frm`
```

Per item: `doctype` defaults to the top-level `doctype` argument (which defaults to the form's / list view's own doctype); `label` is display-only dialog text (defaults to `name`). A callback that resolves no items is a normal outcome: the user sees `empty_message` and nothing is printed.

**`add_print_button`** — form views:

| Option | Meaning |
|---|---|
| `frm` | The form the button is added to (required). |
| `label` | Button text, also the dialog title (required). |
| `slot` | Label slot (required). |
| `doctype` | Default doctype for the items; a value or a callback. Defaults to the form's own DocType. |
| `items` | Items per the contract above. Defaults to the form's own document. |
| `group` | Custom button group. Defaults to `'Print Labels'`. |
| `empty_message` | Shown when a callback resolves no items (e.g. nothing selected). |
| `method` | Whitelisted server action. Defaults to `'bullwheel.label_printing.print_labels'`. |

**`add_list_print_button`** — list views. Registers in the **Actions** menu, which Frappe shows only while rows are checked; the checked rows become the items. Options are the same minus `frm`/`group`/`items`, plus `listview` (required); `doctype` defaults to `listview.doctype`.

> No list view ships with print actions yet. To add one, create `<doctype>_list.js` beside the doctype (Frappe auto-loads it):

```js
// e.g. bullwheel/ascend/doctype/ascend_product/ascend_product_list.js
frappe.listview_settings['Ascend Product'] = {
	onload(listview) {
		bullwheel.printing.add_list_print_button({ listview, label: 'Print Swap Tag', slot: 'swap_tag' });
		bullwheel.printing.add_list_print_button({ listview, label: 'Print Ascend Tag', slot: 'ascend_tag' });
	},
};
```

### Worked examples (the four print types)

| Print type | Example | Call |
|---|---|---|
| Native Self | Warehouse Location form | `bullwheel.printing.add_print_button({ frm, label: 'Print Label', slot: 'warehouse_location' })` — `warehouse_location.js` |
| Native Selection | Ascend Product list view | The `add_list_print_button` snippet above (not yet shipped). |
| Resolved Self | Vendor Product form | Same one-liner as Native Self — the server follows `product` to the Ascend Product. `vendor_product.js` |
| Resolved Selection | Order Receipt order-items grid | `items` callback maps selected rows to `{doctype: row.item_type, name: row.vpn, label: row.description}` — `order_receipt.js` |

## Conventions

- **`ZebraPrinter` is transport, not templating.** Layouts live in `Zebra Printer Label` Jinja; `print_labels` renders and sends.
- **Add print buttons only via `bullwheel.printing.add_print_button` / `add_list_print_button`** — never hand-roll a `frappe.call` to the print method, and never touch `ZebraPrinter` from client code.
- **Health check uses `~HS` (Host Status).** `get_host_status` parses paper-out / paused / head-open flags. A silent target — a printer that doesn't reply, or the **send-only USB service** (which never returns status) — is treated as **reachable-but-unknown**, not a failure. So USB printers always report "reachable, status unknown"; network printers get full status. Browser printers have no health check at all — the server cannot reach them.
- **Sanitize interpolated values** — strip `^` and `~` (ZPL command prefixes) from any user/data string placed into ZPL. Do this inside the Jinja template (`| replace('^',' ') | replace('~',' ')`).
- **Geometry comes from the printer's `dpi`, computed in the template.** ZPL positions are in dots and ZPL cannot do arithmetic, so templates derive dot dimensions in Jinja from `printer.dpi` and `label.width`/`label.height` (e.g. `{%- set W = (label.width * printer.dpi) | int -%}`).
- **Centering:** `^FB<label_width>,1,0,C` at `^FO0,y` centers **text** fields — but **not** barcodes. `^FB` never moves a barcode's bars; they always start at the `^FO` origin. Center a barcode manually: estimate its width (Code 128 ≈ `(11 * chars + 35) * module_width` dots) and set `^FO<(label_width - barcode_width) / 2>,y`.
- The print dialog always asks for a printer, pre-filled with the user's last one for that slot. There is no site-wide default printer.

<!-- {% endraw %} -->
