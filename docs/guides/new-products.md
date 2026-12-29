---
title: New Products
parent: User Guides
nav_order: 3
---

# New Products

When Ascend doesn't have a product, enter it in Bullwheel as a **New Product**. You can receive it, tag it
and put it on a shelf right away. Later, it goes into Ascend on a spreadsheet.

## Add a new product

Usually you'll do this while [receiving an order](receiving-an-order.md): scan the item and choose **Yes**
when Bullwheel offers to create it. To add one without an order, open **Ascend ▸ New Products** and
add a new one.

1. Choose the **Entry Type**:
   - **New Product**: Ascend doesn't have it at all.
   - **Existing Product**: Ascend has it, but not from this vendor. Pick the product, enter the vendor's
     part number and cost, and skip to step 5.
2. Fill in the details from the box or the packing slip. You need at least the **Category**, **Brand**,
   **Style (Model) Name**, **MSRP** and **Cost**.
3. Check the **UPC**. If you scanned the item, it's already filled in.
4. Fill in the rest with help from Bullwheel:
   - **Description Template** writes the description for you. Leave it empty to type your own.
   - **Swap/Online Pricing Rule** works out the swap and online prices from the MSRP. Leave it empty to
     type them yourself.
   - For skis, extra fields appear. **Binding Brand and Model** is required.
5. Press **Save** and confirm.

Leave the **Vendor Part Number** alone if it fills itself in. Bullwheel creates it when you save.

### Messages you might see

| Message is about | What to do |
|---|---|
| The UPC already existing | Someone may have already added it. Search for the UPC before trying again. |
| A price being too close to the cost | Check the cost and MSRP for typos. If they're right, ask a manager. |

## What the statuses mean

| Status | Meaning |
|---|---|
| **Pending** | Entered in Bullwheel, not sent to Ascend yet. You can still edit it. |
| **Exported** | On a spreadsheet for Ascend. Locked. |
| **Import Overdue** | Exported at least 3 days ago, but Ascend still doesn't have it. The spreadsheet was probably never imported. |
| **Imported** | In Ascend. Nothing more to do. |
| **Import Failed** | Ascend rejected it. It needs fixing. |
| **Cancelled** | Not going to Ascend. |

Bullwheel looks for newly imported products every 15 minutes. To check right now, press **Check Ascend** on
the New Products list.

## Common jobs

### Fix a product that was already exported

If its spreadsheet **hasn't** been imported into Ascend yet, open the product, choose
**Status ▸ Revert to Pending (to edit)**, correct it, and export it again. Throw away the old spreadsheet.

If it's already in Ascend, make the change in Ascend.

### Ascend rejected my product

1. Open the New Product and choose **Status ▸ Mark Import Failed**.
2. Correct what Ascend complained about, and save.
3. Choose **Status ▸ Re-queue for Export**.
4. Export it with a [Bulk Product Import](#export-products-without-an-order). The order won't export it a
   second time.

### Remove a product entered by mistake

Choose **Status ▸ Cancel Product**. If it's *Exported*, choose **Revert to Pending (to edit)** first.

### Export products without an order

*For the Receiving Team.*

1. Open **Ascend ▸ Bulk Product Imports** and add a new one.
2. Choose the **Vendor** and press **Save**.
3. Press **Get Pending Products**. It adds everything waiting for that vendor, including items on orders.
   Delete any rows you don't want.
4. Press **Save**, then **Generate Import Sheet**.
5. Import the spreadsheet into Ascend. See
   [Import the vendor products](receiving-an-order.md#import-the-vendor-products).
