---
title: Warehouse Locations
parent: User Guides
nav_order: 5
---

# Warehouse Locations

Bullwheel keeps track of which shelf or bin each product is in, and how many are there. This only works if
we **check items in and out every time we move them**.

These counts are Bullwheel's own. Checking an item in or out doesn't change the quantity in Ascend.

## Find a product

1. Open **Warehouse** and press **Find Product**.
2. Scan the barcode, or type a Store SKU, UPC or vendor part number.
3. Press **Submit**. Bullwheel lists each location and how many are there.

If several products match, choose the right one from the list.

## Check in: putting stock on a shelf

1. Open **Warehouse** and press **Check-In Item**.
2. Scan the product. Its name appears under the box, so check that it's right.
3. Choose the **Warehouse Location**.
4. Enter the **Quantity** and press **Check In**.

## Check out: taking stock off a shelf

1. Open **Warehouse** and press **Check-Out Item**.
2. Scan the product.
3. Choose the **Warehouse Location** you're taking it from. Only places that have it are listed.
4. Enter the **Quantity** and press **Check Out**.

**Moving stock?** Check it out of the old location, then into the new one.

**Bullwheel says there are fewer than you can see?** The count is wrong. Correct it on the location's page, as
described below.

## See or correct what's in a location

1. Open **Warehouse** and press **Open Warehouse Location**.
2. Type its name, or part of it, and press **Open**.
3. The **Inventory Quantities** table shows what's there. Change a quantity, delete a row, or scan
   items into **Add Item**. Each scan adds 1.
4. Press **Save**. Nothing changes until you do.

## Add a new location

Locations sit inside each other, for example *Basement ▸ Aisle B ▸ Shelf 3*. There are two kinds:

- **Groups**, such as an aisle, hold other locations. They can't hold stock.
- **Leaf locations**, such as a shelf or bin, hold stock.

1. Open **Warehouse ▸ Warehouse Locations** and add a new one.
2. Enter a **Location Name**. Each name can be used only once.
3. Choose the **Parent Warehouse Location**: the group it's inside.
4. Tick **Is Group** only if it will hold other locations.
5. Press **Save**, then **Print Label** to make a label for the shelf.

To see how everything fits together, open **Warehouse** and press **Warehouse Location Tree**.

Only managers can delete locations.
