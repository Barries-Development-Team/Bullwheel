---
title: Receiving an Order
parent: User Guides
nav_order: 2
---

# Receiving an Order

Use an **Order Receipt** to record what arrived in a shipment. Several people can work on the same order at
once.

**The short version:** create the order → mark it arrived → scan everything → print tags → export → import
into Ascend.

## 1. Create the order

1. Open **Ascend**, then **Orders**, and add a new Order Receipt.
2. Enter the **Purchase Order (PO)** number and choose the **Vendor**.
3. Press **Save**.
4. Bullwheel suggests a **VPN Prefix**, a short code for the vendor. Check it and press **Confirm**.

Check the PO number before saving, because it becomes the order's name.

## 2. Mark it arrived

When the shipment is in the building, choose **Actions ▸ Mark Arrived**.

## 3. Scan the items

Click in the **Scan Item** box and scan each item. Scan it once for every one you have: each scan adds 1.

| What you see | What to do |
|---|---|
| **Added** | Nothing. Scan the next item. |
| **Add Vendor Part Number** | We know the product, but not from this vendor. Check the part number, enter the **Cost**, and press **Add**. |
| **No product found… Create a new product record?** | Check that the barcode scanned correctly. If it did, choose **Yes** and fill in the form. See [New Products](new-products.md). |
| **No UPC** | Bullwheel can't add this one. Someone needs to add the vendor's part number to the product in Ascend. |

**Item with no barcode?** Choose **Order Item Actions ▸ Add Order Item** and search for it. If it isn't in the
list, press **Add Vendor Product** to pick the product. If the product doesn't exist at all, press
**Create New Product** from there.

**Large quantity?** Scan one, then change its quantity as described below.

**Item not showing up?** Give it a few seconds, then reload the page before scanning it again.

### Fix a mistake

Tick the item's checkbox, then use **Order Item Actions**:

- **Edit Order Item** changes its quantity or cost.
- **Remove Order Item** takes it off the order.

Once an item is marked *Rec'd*, its quantity and cost are locked.

## 4. Print tags

Tick the items you want, open **Print Labels**, and choose the tag. See
[Printing Labels](printing-labels.md).

## 5. Export the batch

*For the Receiving Team.* You don't need to wait for the whole order. Export whenever a batch is ready.

1. Check the counts and costs.
2. Choose **Receiving ▸ Export Received Batch**, then **Yes**. This marks every unreceived item as received.
3. A file downloads:
   - **One spreadsheet:** the PO. Go to [Import the PO](#import-the-po).
   - **A ZIP file:** right-click it and choose **Extract All**. Import **1 - Vendor Products** first, then
     **2 - PO**.
   - **NOT EXPORTED.txt** in the ZIP lists items that were left out, and why. Fix them, then export again.

**Lost the file?** Choose **Receiving ▸ Re-download Full Export**. It includes *every* item on the order,
not only the last batch, so don't import items into Ascend twice.

## 6. Import into Ascend

The same steps are in Bullwheel under **Receiving ▸ Import Instructions**.

### Import the vendor products

Skip this if you only got one spreadsheet.

1. In Ascend, choose **File ▸ Import ▸ Vendor Products**.
2. Choose **the vendor on this order**. The spreadsheet doesn't say which vendor it's for, so check this
   carefully.
3. Select the **Vendor Products** spreadsheet and import it.

### Import the PO

1. In Ascend, open **Orders** and add a new order.
2. Select the vendor.
3. In **PO Number**, enter the vendor name, PO number and batch number, for example
   `Jackson Base Camp June 2026 Demo Batch 1`.
4. Choose **File ▸ Import from Excel…** and select the **PO** spreadsheet.
5. Tick **(Select All)** and press **OK**.
6. Choose **Check ▸ All**.
7. Save, and enter the invoice number if Ascend asks for it.

**If Ascend rejects a product,** see
[Ascend rejected my product](new-products.md#ascend-rejected-my-product).

## 7. Finish

When everything is exported and imported, a **Warehouse Manager** chooses **Actions ▸ Complete Receiving**.

Bullwheel won't allow this while a new product on the order is still *Pending* or *Import Failed*. After
this step, the order is locked.
