# Changelog

All notable changes to Bullwheel are recorded here. Grouped by version.

## [Unreleased]

### Changes

- Lists of Ascend records now support the Between and Timespan filters.
- Vendors, Vendor Products and Product Categories now show when they were last modified in Ascend, and by whom.

### Bug Fixes

- Export Received Batch now holds back rows whose New Product is Import Failed, instead of putting them on the PO without the matching product row.
- Test Connection on a SQL Server now shows why the connection failed, instead of raising a server error.
- An Order Receipt whose vendor is not in Ascend now says so, instead of raising a server error.

## [1.3.0] - December 28, 2026

### Changes

- Warehouse Staff and Warehouse Managers can now print labels, create warehouse locations, receive orders and create New Products without the System Manager role.
- Adding an item to an order you cannot edit now shows an error, instead of reporting success and losing the change.
- System Managers can now use the receiving actions without also holding a warehouse role.
- Migrating now warns when role permissions changed on the site override the ones shipped with Bullwheel.
- This update removes any such changes to Bullwheel DocTypes once, so the new permissions take effect.
- The Ascend sidebar now lists New Products, Bulk Product Imports, Product Prices and Product Pricing Rules.
- Messages about a missing label or a failed Ascend match now say to ask a System Manager, instead of pointing to a page warehouse users cannot open.
- Warehouse Managers can create, edit and delete Description Templates. Updates no longer overwrite templates changed on the site.
- Arguments that a Frappe update adds to an internal method Bullwheel overrides no longer stop Warehouse Locations or Order Receipts from saving.

### Bug Fixes

- New Product Swap and Online prices are now set to 0 when the MSRP is blank, instead of raising a type error.

### Security

- Description Templates can now read only the product they describe, not the rest of the database.
- Printing, price changes, order exports, connection tests and product lookups now check the user's permissions on the server.
- Ascend lists and counts, including Ascend User, can no longer be requested by users without access to them.
- Received orders can now be changed, renamed or deleted only by System Managers. Previously only the browser enforced this.
- Buttons, scan boxes and workspace blocks are now hidden from users who do not have permission to use them.

### Tests

- Vendor part number tests now match the VPN Generator version 2 format and 23-character limit.
- Added Ascend database mocking.
- Added tests that save Warehouse Locations with inventory rows.
- Added tests that fail when Frappe changes the signature of an internal method Bullwheel overrides or patches.
- The test suite now runs on GitHub on every push, against the Frappe version production uses.

## [1.2.10] - December 21, 2026

- Hotfix: fixed unhandled attribute in Warehouse doctypes' get_invalid_links().

## [1.2.9] - December 21, 2026

### Changes

- Updated Charger Tag default media type.
- Print dialogs now remember each user's last printer per label type instead of per media type, so printing BSS or Charger Tags no longer changes the default printer for Swap Tags. Users select a printer once more for each label type.
- Label Printer IP addressses with leaded zeros in the octets are now normalized on save.
- Migrating now stops with an error when code prints a label type that has no matching field in Bullwheel Settings.

## [1.2.8] - December 18, 2026

### Changes

- Added Charger and BSS Tag printing to the Label Printing Workspace.
- Zebra Printer Labels can now have a Recommended Print Media of None, for labels that print on either media type.

### Security

- Fixed a SQL injection in Ascend virtual DocType list views, where the list start and page length were placed in the SQL Server query unchecked.

### Bug Fixes

- Ascend Product Link fields now accept a UPC or vendor part number typed in directly, and switch it to the product's Store SKU. Previously the value was rejected as not found.

## [1.2.7] - December 2, 2026

### Bug Fixes

- Fixed item warehouse locations not populating in the Ascend Product DocType Check-Out dialog.

## [1.2.6] - November 25, 2026

### Bug Fix

- Received (exported) Order Receipt rows are now immutable.

## [1.2.5] - November 25, 2026

### Changes

- Added a Charm Price option (.95, .99, or .00) to Product Pricing Rules that sets the ending of computed Swap and Online prices, defaulting to .95 for new and existing rules.
- Added a Minimum Price Margin Over Cost setting to Bullwheel Settings, and New Products now refuse to save when a Swap or Online price is not above the Estimated Cost by at least that margin.
- New Products now refuse to save when the UPC or Case UPC contains spaces, tabs, or other whitespace. (#48)
- Zebra Printer Label templates now refuse to save unless they contain the `^XA`, `^XZ`, and `^PQ{{ quantity }}` commands outside of Jinja comments.
- The Description Template field description now links to the Description Templates documentation on GitHub instead of naming the file path.
- Saving Bullwheel Settings now immediately clears the cached Default Ascend Database, which is now cached for one hour instead of 30 seconds.
- The new New Product price and UPC checks only run on new or changed values, so older records can still be re-saved during import reconciliation.

### Bug Fixes

- Fixed a server error when a Product Pricing Rule was selected on a New Product before its MSRP was filled in.
- Fixed a server error when saving a Product Pricing Rule with an empty Swap or Online percentage.
- Fixed a server error when migrating to a Frappe Framework version in new DocTypes not in the database.

## [1.2.4] - November 6, 2026

### Changes

- Warehouse Location List View now displays ID, Parent Location, and Group status.

### Bug Fixes

- Fixed issue where some return characters from scanners would clear the Product ID field in the item Check-In/Out.

### Performance

- Significantly improved Ascend Product loading and Check-In time.

## [1.2.3] - November 4, 2026

- Item Check-In/Out now always searches both Ascend Products and New Products.

### Bug Fixes

- Adjusted Ascend Tag barcode text size to prevent printing overlap.
- Fixed Products not being searchable by VPN.

## [1.2.2] - October 20, 2026

### Bug Fixes

- Fixed New Product VPN generation not checking other pending New Products for duplicates.
- Added a new patch to fix existing duplicate VPNs.

## [1.2.1] - October 19, 2026

### Changes

- Swap Tags can print barcodes for strings up to 23 characters.
- New Vendor Part Number generation algorithm.
    - Words are now adjacent instead of seperated by dashes, and have proper capitalization.
    - For example, REN-TECHNICA-JT3-5-25-1 would now look like REN-TechnicaJt3525-1.

## [1.2.0] - October 14, 2026

### Major Changes

- **Bullwheel no longer writes to Ascend.** Ascend validates products and vendor products on creation, which Bullwheel could not replicate. Removed the Virtual DocType write path, `create_vendor_product`, `bench backfill-insert-defaults`, and the *Default User* / *Default Location* settings. Ascend Product, Vendor Product, Vendor and Product Category are now read-only; after upgrading, revoke `INSERT`/`UPDATE` on `Products` and `VendorProducts` from the Bullwheel SQL login (see README).
- **New Workspace UI.** The Desktop icons for the Ascend, Warehouse, Bullwheel, and Label Printing workspaces has been replaced with the Apps screen. Workspaces are now all found in the left "Dock" when in the Bullwheel app.
- **New Product is now a staged record.** It no longer creates anything in Ascend and is instead exported on a Vendor Products import sheet. Added a status field, an *Existing Product* entry type, and `NP-#####` naming; existing New Products are migrated to Imported.

### Features

- Order Receipt items can be a Vendor Product or a New Product, with *Export Received Batch* producing the PO and Vendor Products sheets. Completing receiving is refused while New Products are unexported.
- New Products are matched to their Ascend Product every 15 minutes or via *Check Ascend*, and related records move onto the Ascend Product.
- Pending New Products can print Ascend, Swap and Online tags, join Swap Tag Batches, and be checked in/out of Warehouse Locations.
- Rebuilt Bulk Product Import as a per-vendor export batch for New Products not on an order.
- Added `bench audit-bullwheel-products`, a read-only report of previously Bullwheel-created Ascend products and what is missing on them.
- New Product VPNs must now be unique against pending New Products, and duplicate UPCs are refused.
- Added a provider-agnostic third-party REST API client (`bullwheel.api_integrations`) and an *API Integration Settings* doctype.
- Fixed New Product unique description bug.

## [1.1.12] - September 30, 2026

### Bug Fixes

- Fixed lost focus on Order Receipt scan field on form update.


## [1.1.11] - September 18, 2026

### Features

- Added the *Browser* connection method for Label Printers.
    - The server renders the label and returns it to the browser, which posts it to the Bullwheel Print Service on the user's own computer — so remote users can print to a locally attached USB printer.

### Bug Fixes

- Print jobs that fail to reach a Network or USB printer now show a red failure alert instead of a green "sent" alert.

## [1.1.10] - September 16, 2026

- Overhauled Swap Tag Batch UI.
- Added support for printing of temporary Swap Prices, without permanantly updating pricing data.
- Reworked printing JS bundle.

## [1.1.9] - September 9, 2026

- Added a Bulk Swap Printing document tot he Label Printing workspace for tracking of large Swap Tag jobs.

### Performance 

- Added configurable TTL to Ascend Database caching for better data responsiveness. 

## [1.1.8] - August 24, 2026

### Features

- Added the new *Label Printing* workspace.
- Added a user friendly interface for scanning and printing Swap Tags.

### Changes

- Swap Tags will now refuse and fail to print if Swap Price is not set.

### Bug Fixes

- Corrected argument type validation for `print_labels` method.

## [1.1.7] - August 5, 2026

### Changes

- Added Location to Bullwheel Settings.

### Bug Fixes

- Fixed Products not being assigned Location IDs and ConcurrencyTokens.

## [1.1.6] - August 5, 2026

### Bug Fixes

- Fixed products created by Bullwheel being written to Ascend with a NULL `ModifierLocationID` and `ConcurrencyToken`, which made them invisible in the item grid of any purchase order that referenced them — an imported order would show a handful of lines and a small total while its header still counted every one. Virtual DocTypes can now declare `INSERT_DEFAULTS` for Ascend columns they surface no field for; a new "Default Location" setting in Bullwheel Settings supplies the location, and `bench backfill-insert-defaults` repairs products already created. (`NonInventory` was also NULL on affected products and is now defaulted too, but was not the cause of the missing lines.)

- Fixed exported import sheets carrying the blank sample rows their template ships with, which Ascend imported as phantom order lines and which inflated the item count shown for an order. A generated sheet now ends at its last real row.
- Vendor Products created by Bullwheel during receiving are now attributed to the acting user's Ascend User, like every other Ascend record. Previously they were written with no Creator, which could later block the order that referenced them from saving.
- Exported item costs are now rounded to the cost shown on the receipt. Costs were written to the sheet at full floating-point precision (up to 16 decimal places), leaving Ascend to round them into its own 4-decimal column and carry the rounding error into every total derived from them.
- A multi-line Comment or Description is now collapsed onto one line for export, instead of putting a literal line break inside a spreadsheet cell.

## [1.1.5] - August 4, 2026

### Features

- Added the Ascend User DocType.
- Users can now be linked to a corresponding Ascend User via a new "Ascend User" field, with a configurable default fallback in Bullwheel Settings for users without one.
- Edits to Ascend records are now attributed to the acting user's linked Ascend User (falling back to the configured default) instead of leaving Creator/Modifier fields unset.

### Bug Fixes

- Fixed a crash searching the Ascend User Link field, caused by records with a blank Employee ID.

## [1.1.4] - August 3, 2026

### Performance Improvements

- Implemented Redis caching of static and long-lived Ascend SQL Server data.
- Cached SQL Server configuration information for faster sequential database connections.

### Bug Fixes

- Fixed Order Receipt Item Description and Barcode fields not refreshing by, you guessed it, better caching.
- Fixed incorrect whitelisted function reference preventing item location bays from being fetched during check-out.

## [1.1.3] - July 31, 2026

### Features

- Added a "Open Product" button to the Order Receipt form view.
- Implemented an improved Add Order Item flow.

### Changes

- Vendor Product now displays UPC.
- Made Vendor Product searchable by UPC and Store SKU.
- Order Receipt Item actions are now grouped.

### Bugfixes

- Fixed "cm" being included on improper Description Templates.
- Fixed Ascend Tag descriptions printing over barcodes.
- Fixed Ascent Tag element alignment.

### Known Issues

- Description and UPC columns in Order Receipt Item table don't update when the corresponding value is changed.

## [1.1.2] - July 27, 2026

### Changes

- Removed Cost autofill on linked Vendor Prodcut.
- Made the Vendor Product link on the Edit Order Item dialog read-only.
- Scanning an item into an order no longer increments received rows.

## [1.1.1] - July 24, 2026

### Bug Fixes

- Removed multi-product location dialog, restoring full Find Product functionality.
- Fixed default Ascend Tag description truncation.

## [1.1.0] - July 24, 2026

### Features

- Overhauled the process of finding products in Warehouse Locations.
    - Replaced the Find Product page with a dialog prompt.
    - Added Find Product buttons to Ascend Products.
    - Added multi-product location finding support.
- Added a New Product creation dialog, replacing the previous workflow, with Quick Entry support for key fields including Gender.
- Added a Vendor Part Number (VPN) generator for New Product, including a configurable VPN prefix, uniqueness checks, and a varchar-limit safety check.
- New Product now automatically generates Swap and Online Product Pricing on save, with pricing rule validation.
- Added the Product Pricing Rule DocType.
- Added a confirmation prompt before saving a New Product.
- Order Receipt now caches the resolved Vendor ID and supports scanning items with a VPN Prefix.
- Virtual DocType JOIN-sourced fields (such as Ascend Product category) can now be edited and saved.

### Bug Fixes

- Fixed UI element updates (such as Workspaces and Desktop Icons) and Roles not being applied on app update.
- Fixed `NewProduct.validate` crash when the UPC field was blank.
- Fixed an off-by-one error in UPC length validation that rejected valid 20-character UPCs.
- Fixed virtual-doctype id resolution wiping the linked foreign key on unrelated saves.
- Fixed silent, arbitrary category assignment on ambiguous (non-unique) category names; the save is now aborted with a clear error instead.
- Fixed `OrderReceipt.subtotal`/`total_order_items` crash when a scanned item's cost or quantity was `None`.
- Guarded `NewProduct.after_insert` VPN lookup so a missing just-created Ascend Product throws a clear error instead of a `TypeError`.
- Fixed a bug allowing New Product to be saved twice.
- Fixed Vendor field visibility and display bugs, and a related reload bug, on New Product.
- Fixed a breadcrumbs display bug.
- Made Category, Brand, and Style Name mandatory on New Product, and made Ski binding data optional (no longer required) for Ski with Bindings.
- Temporarily disabled the Add Order Item button.

### Chores

- Regenerated fixtures, including removal of Workspace and Workspace-related DocType fixtures.

## [1.0.2] - July 20, 2026

### Bug Fixes

- Fixed Data Import failing to verify Ascend Products when the UPC contains uppercase letters.
- Applied temporary hotfix to correct get_list only retrieving 20 items for Virtual DocTypes.

## [1.0.1] - July 20, 2026

### Bug Fix

- Fixed `_check_autoname_safety` not reloading DocType config from JSON during `bench migrate`, causing a migrate failure.

## [1.0.0] - July 20, 2026

### Features

- Bullwheel can now edit Ascend data.
- New Order Receipt builder for easy, single-pass, receiving of large retail and demo gear orders!
- Items can now be checked in and out of Warehouse Location bays.
- Added batch printing for labels. Additionally, labels can also now be printed for vendor products.
- Added Product Description Templates.
- The last selected label printer will now be remembered, per user.``
- Improved Ascend Virtual DocType filter support.
- Added database traffic encryption for improved security.
- Added new job-based editing system for simultaneous document editing.
- Reorganized numerous UI layouts.
- Made default ZPL designs read-only to prevent accident edits.

### Framework Updated

- Updated to Frappe Framework 16.27.1 from 16.26.3 ([Release Notes](https://github.com/frappe/frappe/releases#release-v16.27.1))

### Performance

- Improved caching of Order Item details to significantly reduce redundant Ascend SQL Server queries.

### Bug Fixes

- Fixed issue where scanned barcodes could be saved to a Warehouse Location document scan field.
- Data Import tool now correctly resolves UPCs when importing from a `xlsx` file.
- Fixed Virtual DocType search fields not being displayed in Link field search.
- Fixed UPC display for Order Receipt Items.

## [0.0.8] - July 10, 2026

### Features

- Added an "Open Warehouse Bay" shortcut to the Warehouse Workspace for easy scanning and access of individual warehouse locations.
- Added some fancy new icons!

### Bug Fixes

- Fix numerous major backend bugs related to Ascend Virtual Doctypes.

## [0.0.7] - July 9, 2026

### Features

- Added dynamic font resizing and wrap-around for long Model names on Swap Tags.
- Products can now be searched by both Ascend SKU and UPC in the ID field in List View.
- Ascend Virtual DocTypes can now be retrieved by any number of set fields, in addition to the "name" field.
- Product Swap and Online Pricing can now be updated in bulk via the Data Import tool.
- Swap and Online pricing history for a Product can now be viewed from the respective Product Price form.

### Bug Fixes

- Fixed Swap Tags printing MSRP for the price instead of the swap price.


## [0.0.6] - July 8, 2026

### Features

- Implemented Ascend, Bullwheel, and Warehouse Workspaces.
- Added Desktop icons for easy Workspace access.

### Bug Fixes

- Fixed Server Error resulting from missing parameter when retrieving Ascend record count.

## [0.0.5] - July 6, 2026

- Reordered Ascend Product layout, added fields for swap and online pricing, changed new product naming, and created the Product Price DocType.
- Updated Bullwheel settings to include a default online tag.
- Added the "Print Label" button group to Ascend Product.
- Test Connection buttons are now hidden on new, unsaved forms for SQL Server and Label Printer connections.
- Permitted Warehouse Location Group status changes.
- Added Swap/Online price edit functionality.
- Added Ascend Product Tag fixture.
- Added product detail display fields to the Ski with Bindings DocType.
- Implemented order receipt item scanning.
