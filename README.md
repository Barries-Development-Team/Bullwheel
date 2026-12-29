<img width="128" height="128" alt="bullwheel_frappe_icon" src="https://github.com/user-attachments/assets/f188754e-07a7-4ac7-98ad-86596eff0d75" />

# Bullwheel

Warehouse and operations management software for [Barrie's Ski and Sports](https://barriessports.com), built as a custom [Frappe Framework](https://frappeframework.com/) v16 app. Bullwheel runs in tandem with the store's [Ascend RMS](https://www.ascendrms.com/) point-of-sale system, connecting to Ascend's Microsoft SQL Server database to extend it with warehouse, receiving, and labeling workflows that Ascend doesn't cover.

## Features

- **Receiving**: scan a shipment into an order, stage products Ascend doesn't have, and export import sheets for Ascend
- **Warehouse locations**: track which shelf or bin each product is in
- **Label printing**: swap, Ascend, online, charger, BSS and location labels on Zebra printers
- **Pricing**: swap and online prices per product, worked out from pricing rules
- **Ski and binding pairs**: skis and bindings sold as a set
- **Description templates**: product descriptions generated from a product's fields

## Documentation

All documentation is in [`docs/`](docs), and GitHub Pages can publish that folder as a website.

| For | Start at |
|---|---|
| Store and warehouse staff | [User Guides](docs/user-guides.md) |
| Developers | [Developing](docs/developing.md), and [`CLAUDE.md`](CLAUDE.md) for coding conventions |
| Whoever runs production | [Operations](docs/operations.md) |

The website is public, so keep credentials and other sensitive details out of it. The Markdown files are the only source; see [`docs/_config.yml`](docs/_config.yml) for how to add a page.

## Architecture

Bullwheel stores its own records in MariaDB, like any Frappe app. It also reads live data from Ascend's SQL Server, and **never writes to it**.

| Module | DocTypes |
|---|---|
| `ascend` | Virtual, read live from Ascend: `Ascend Product`, `Ascend User`, `Product Category`, `Vendor`, `Vendor Product`<br>Stored in Bullwheel: `New Product`, `Order Receipt`, `Bulk Product Import`, `Product Price`, `Product Pricing Rule`, `Description Template`, `Ski with Bindings` |
| `warehouse` | `Warehouse Location`, `Location Inventory` |
| `label_printing` | `Label Printer`, `Zebra Printer Label`, `Swap Tag Batch` |
| `database` | `SQL Server`: a connection to an Ascend database |
| `api_integrations` | `API Integration Settings` |
| `bullwheel_core` | `Bullwheel Settings` |

- **[Virtual DocTypes](docs/VIRTUAL_DOCTYPE_DEVELOPMENT.md)** show Ascend's tables, such as its roughly 200,000 products, as ordinary Frappe records without copying them.
- **[Labels](docs/LABEL_PRINTING.md)** are templates stored as records. Bullwheel sends them to a Zebra printer over the network, or through the [USB print service](docs/BULLWHEEL_PRINT_SERVICE.md).

## Requirements

- Frappe Framework v16, which needs Python 3.14 or later, MariaDB and Redis. Our
  [frappe_docker fork](https://github.com/Barries-Development-Team/frappe_docker) provides all of them
- Network access to one or more Microsoft SQL Server instances running Ascend RMS

`pymssql`, the SQL Server driver, is installed with the app. It needs no separate ODBC driver.

## Installation

| To… | See |
|---|---|
| Set up a development computer | [Development Environment](docs/DEVELOPMENT_ENVIRONMENT.md) |
| Set up a new production host | [Production Setup](docs/PRODUCTION_SETUP.md) |
| Build, deploy or roll back a release | [`bullwheel-build/README.md`](https://github.com/Barries-Development-Team/frappe_docker/blob/main/bullwheel-build/README.md) in the fork |
| Change the Frappe release | [Frappe Upgrades](docs/FRAPPE_UPGRADE_STABILITY.md) |

### Connecting to Ascend's SQL Server

Bullwheel authenticates to Ascend's SQL Server with a dedicated login rather than `sa`. In SQL Server Management Studio, connected via Windows Authentication to the Ascend server:

1. Under **Security > Logins**, create a SQL Server Authentication login named `bullwheel`. Turn off **Enforce password expiration**. Otherwise Bullwheel loses access to Ascend when the password expires.
2. Under **Databases > Ascend > Security > Users**, create a user named `bullwheel` (User Type: "SQL user with login", login name `bullwheel`).
3. Grant `bullwheel` `SELECT` permission on the Ascend database (e.g. the `db_datareader` role). Bullwheel only **reads** Ascend: it never inserts or updates products or vendor products, because Ascend runs validation on those that Bullwheel cannot replicate. If an earlier install granted `INSERT`/`UPDATE` on `dbo.Products` or `dbo.VendorProducts`, revoke them (after upgrading Bullwheel — upgrading first matters, older versions need them).

Store the resulting credentials in a `SQL Server` document in Bullwheel (`bullwheel/database/doctype/sql_server/`) — see [`docs/MSSQLDatabase.md`](docs/MSSQLDatabase.md).

## Development

[Development Environment](docs/DEVELOPMENT_ENVIRONMENT.md) covers setup and everyday commands.

### Contributing

This app uses `pre-commit` for code formatting and linting. The dev container includes it. Enable it for this repository:

```bash
cd apps/bullwheel
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

Coding style follows the conventions in [`CLAUDE.md`](CLAUDE.md): descriptive names over acronyms/shorthand, inline documentation on non-trivial methods, parameterized queries only, and context-manager patterns for connection lifecycles.

## Backups

Backups are stored in Google Drive under the store's Bullwheel account. Backups older than 30 days are pruned automatically by a scheduled Apps Script project. Backup destination configuration is managed from the Google Drive settings within Bullwheel.

## License

All Rights Reserved. Copyright (c) 2026 Bonneville Ridge LLC. See [`license.txt`](license.txt). This is proprietary software for internal use by Barrie's Ski and Sports — unauthorized copying or distribution is prohibited.
