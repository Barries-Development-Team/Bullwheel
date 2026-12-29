---
title: Receiving and New Products
parent: Developing
nav_order: 2
---

# Receiving and New Products

How Order Receipts, New Products and the Ascend import sheets work: the rules, and the code behind them.
For step-by-step instructions, see [Receiving an Order](guides/receiving-an-order.md) and
[New Products](guides/new-products.md).

**Bullwheel never writes to Ascend.** Ascend validates products when they are created, and Bullwheel
cannot repeat that validation. An item Ascend does not know yet is staged in Bullwheel as a
**New Product** and reaches Ascend through an import sheet that staff import.

## Order Receipt

An Order Receipt is named after its PO number. On the first save it asks for a **VPN Prefix**: a short
vendor acronym that starts every vendor part number (VPN) Bullwheel generates for the order.

### Order status

| Status | Who can edit the order | Next action |
|---|---|---|
| Submitted | Warehouse Staff, Warehouse Manager, System Manager | *Mark Arrived*: any of these roles |
| Arrived (Not Received) | Warehouse Staff, Warehouse Manager, System Manager | *Complete Receiving*: Warehouse Manager or System Manager |
| Received | System Manager | None |

- *Complete Receiving* is refused while a New Product on the order is Pending or Import Failed.
- Only a System Manager can change, rename, merge or delete a Received order.
- Exporting still works on a Received order for anyone with write access.

### What a scan does

```mermaid
flowchart TD
    A[Scan] --> B{New Product already staged<br>for this vendor?}
    B -- Yes --> Z[Add to order]
    B -- No --> C{Vendor Product in Ascend<br>for this vendor?}
    C -- Yes --> Z
    C -- No --> D{Product in Ascend?}
    D -- Yes --> E[Ask for part number and cost]
    D -- No --> F{New Product staged<br>for another vendor?}
    F -- Yes --> E
    F -- No --> G[Offer to create a New Product]
    E --> Z
    G --> Z
```

- Scanning an item again adds 1 to its row. If that row was already received, a new row starts.
- Ascend products match on **UPC, Store SKU or manufacturer part number**. Staged New Products match on
  UPC, VPN, manufacturer part number or case UPC.
- Once a row is received, its quantity, cost, VPN and item type are locked.

## New Products

A New Product (`NP-#####`) stands in for a product until Ascend has it. Until then it can be received,
printed on Swap, Ascend and Online tags, added to a Swap Tag Batch and checked into a warehouse
location, like any Ascend Product.

### Entry types

| Entry type | Use it when | What to enter |
|---|---|---|
| **New Product** | Ascend does not have the product. | The full form: category, brand, style name, MSRP, cost and so on. |
| **Existing Product** | The product is in Ascend, or staged for another vendor, but this vendor has no part number for it. | The VPN and cost. Everything else is copied from the product. |

Ascend attaches an Existing Product's part number to the product **by UPC**. A product with no UPC
cannot be handled this way, so add the Vendor Product in Ascend instead.

### Status

| Status | Meaning | Available actions |
|---|---|---|
| Pending | Not exported yet. Editable. | *Cancel Product* |
| Exported | On an import sheet. Locked, so it still matches what Ascend was given. | *Mark Import Failed*, *Revert to Pending (to edit)* |
| Imported | Matched to its Ascend Product. Final and locked. | None |
| Import Failed | Ascend rejected the row. Editable. | *Re-queue for Export*, *Cancel Product* |
| Cancelled | Not going to Ascend. | None |

- *Check Ascend* is also available while a product is Pending or Exported.
- On a locked record, only the Swap Price, Online Price and lifecycle fields can still change.
- The list shows **Import Overdue** when a product was exported at least 3 days ago and is not matched.
- An Exported or Imported New Product cannot be deleted, and neither can one used by an order, a
  warehouse location or a swap tag batch. Cancel it instead. An Exported one must first go back to
  Pending.

### Checks and generated values

- **VPN:** generated as `PREFIX-BRANDMODELCOLORSIZE-COUNTER`, for example `BAR-SWITCRENEGABLAMED-1`, and
  shortened to 23 characters so its barcode fits a swap tag. It is regenerated when the prefix, brand,
  model, size or color changes on a Pending New Product entry.
- **UPC:** at most 20 characters, with no spaces. On a New Product entry, it must not be in
  Ascend or on another New Product that isn't cancelled.
- **Swap and online price:** set from the MSRP by a **Product Pricing Rule**. The discounted price is
  rounded to the nearest dollar and then given the rule's charm ending (.95, .99 or .00). It is
  recalculated only when the MSRP or the rule changes. Without a rule, enter the prices by hand.
- **Minimum margin:** both prices must be above the cost by the *Minimum Price Margin Over Cost* in
  Bullwheel Settings.
- **Description:** can be generated. See [Description Templates](DESCRIPTION_TEMPLATES.md).
- **Ski details:** shown when the category contains the *Ski Category Prefix* from Bullwheel Settings.
  *Binding Brand and Model* is then required.

## Exporting to Ascend

*Export Received Batch* exports the order's unreceived rows, marks them received, and marks their
Pending New Products as Exported. The download is one of:

- a single **PO** spreadsheet, when there are no New Products to import and nothing is held back
- a **zip** holding `1 - Vendor Products`, `2 - PO`, and `NOT EXPORTED.txt` if any rows were held back

Rows are held back, and stay unreceived, when their New Product is missing, cancelled or Import Failed, or
is an Existing Product entry based on another New Product that Ascend does not have yet. Re-queue an
Import Failed product to export its row.

**Vendor Products must be imported before the PO**, or Ascend cannot find the new part numbers. The
sheet does not name the vendor. Staff choose it during the import, so every sheet holds one vendor's
products. The steps are in [the guide](guides/receiving-an-order.md#6-import-into-ascend) and in
`order_receipt.js` (*Import Instructions*). Keep the two in step.

If the browser loses the download, use *Re-download Full Export*. It exports every row on the order
again and marks nothing.

### Bulk Product Import

A **Bulk Product Import** (`BPI-#####`) exports New Products without an order. Choose one vendor, press
*Get Pending Products*, save, then *Generate Import Sheet*. It includes all of that vendor's Pending New
Products, including any on orders. It refuses a batch holding a product that is not Pending or that
would be held back.

If Ascend rejects a product, mark it Import Failed, choose *Re-queue for Export*, correct it, and export
it here. Its order row is already received, so *Export Received Batch* will not pick it up again.

## Matching imported products

Every 15 minutes, and when someone presses *Check Ascend*, Bullwheel looks for a Vendor Product named
`<VPN> (<vendor>)` for each Pending or Exported New Product. When it finds one, it:

1. marks the New Product Imported, links the Ascend Product and records its Store SKU
2. creates the Product Price records, and a Ski with Bindings record for skis (New Product entries only)
3. moves warehouse location and swap tag batch rows to the Ascend Product

Order rows keep pointing to the New Product, and labels printed from them use the live Ascend Product.

## Code map

| Code (under `bullwheel/ascend/`) | Role |
|---|---|
| `doctype/order_receipt/order_receipt.py` | Scanning, queued edits, export |
| `doctype/order_receipt/order_receipt.js` | Scan box, dialogs, *Receiving* menu |
| `doctype/new_product/new_product.py` | Validation, status changes, pricing, import sheet columns |
| `doctype/vendor_product/vendor_product.py` | VPN generation |
| `new_product_reconciliation.py` | Matching |
| `product_lookup.py` | `resolve_scanned_product`, used by the scan screens outside receiving |
| `import_sheets.py`, `import_templates/` | Filling in Ascend's spreadsheet templates |

**Edits to order items go through a queue.** The items table is read-only in the form.
`queue_update_table` and `queue_add_or_increment_item` check permissions, then start a background job
that locks the order's row before reading it. This keeps simultaneous scans from overwriting each other.
Anything new that changes order items must do the same.

**`scan_item(id, vendor)`** returns a `(status, record)` pair:

| Status | Meaning | Client response |
|---|---|---|
| `new product found` | Staged for this vendor | Adds the New Product |
| `vpn found` | Vendor Product exists for this vendor | Adds the Vendor Product |
| `product found` | In Ascend, but not from this vendor | Asks for a VPN and cost, then calls `stage_existing_product` |
| `pending product found` | Staged for another vendor | Same, based on that New Product |
| `not found` | No match. `record` is `None` | Offers the New Product form |

Never cache `scan_item`. A stale "not found" would lead staff to create a duplicate product.

**Product references are stored as a type and a name**, because a product may be an Ascend record or a
New Product: `item_type` and `vpn` on Order Receipt Item, and `product_type` and `product` on Location
Inventory and Swap Tag Batch Item. Read a stored reference through `product_lookup.effective_product`,
which follows an imported New Product to its Ascend Product.

`bench --site <site> audit-bullwheel-products [--output file.csv]` lists products that versions of
Bullwheel before the import sheets wrote directly to Ascend, and which values they are missing.
