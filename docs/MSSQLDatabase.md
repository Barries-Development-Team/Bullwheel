---
title: Ascend Database Handler
parent: Developing
nav_order: 4
---

# Ascend Database Handler (`MSSQLDatabase`)

`MSSQLDatabase` connects to Ascend's SQL Server and runs queries, using
[pymssql](https://pymssql.readthedocs.io/). It lives in `bullwheel/database/SQLServer.py`.

Most code should not use it directly. To read Ascend records, use a
[virtual DocType](VIRTUAL_DOCTYPE_DEVELOPMENT.md#reading-ascend-data-from-code). Use `MSSQLDatabase` when
you need a query the framework cannot express, or several queries on one connection.

**Only read.** Bullwheel must never insert, update or delete Ascend records.

## Configuring a connection

1. Create a **SQL Server** record with the server's address, database, username and password. Frappe
   encrypts the password.
2. Choose it as the *Default Ascend Database* in **Bullwheel Settings**.
3. Press *Test Connection* on the SQL Server record.

The login needs only `SELECT` on the Ascend database. Connections are always encrypted.
*Authentication Method* and *Trust Server Certificate* currently have no effect: Bullwheel always signs in
with the username and password.

## Running a query

```python
from bullwheel.bullwheel_core import get_default_ascend_database
from bullwheel.database.SQLServer import MSSQLDatabase

with MSSQLDatabase(get_default_ascend_database()) as ascend:
	products = ascend.sql(
		"SELECT Description, Price FROM Products WHERE UPC = %s",
		[upc],
		as_dict=True,
	)
```

The `with` block opens the connection and always closes it. **Always pass values separately**, as above.
Never put them into the query text.

### `sql(query, values=(), *, as_dict, debug=False, auto_commit=False, pluck=False)`

| Argument | Meaning |
|---|---|
| `as_dict` | **Required.** `True` returns dictionaries, `False` returns lists |
| `values` | Values for the `%s` placeholders. For `IN %s`, pass a tuple as one of the values |
| `pluck` | Return only the first column. Needs `as_dict=False` |
| `debug` | Write the query and its values to the `mssql` log |
| `auto_commit` | Commit straight after the query |

A query that returns no rows gives an empty list. GUID columns come back as `uuid.UUID` objects, so
convert them with `str()` before giving them to Frappe.

### Other members

| Member | Meaning |
|---|---|
| `MSSQLDatabase(server_document, timeout=10)` | `timeout` limits each query, in seconds. It does not limit connecting |
| `connect()`, `close()` | For use without a `with` block |
| `begin()`, `commit()`, `rollback()` | Transactions. A `with` block commits, or rolls back on an error |
| `test_connection()` | Returns `'success'`, or the error itself. Both are truthy, so compare with `'success'` |

## Errors

All are in `bullwheel.database.exceptions` and inherit from `SQLServerException`.

| Exception | Raised when |
|---|---|
| `ConnectionError` | The connection fails. This hides Python's built-in `ConnectionError` where imported |
| `QueryError` | A query fails. The message includes the query |
| `TransactionError` | A commit or rollback fails |

`get_default_ascend_database()` raises `AscendDatabaseNotConfigured`, from
`bullwheel.bullwheel_core.exceptions`, when no default database is set. It caches the setting for an hour,
and saving Bullwheel Settings clears that cache.

## Testing

Unit tests must **never** reach the real SQL Server. Patch both names in the module under test:

```python
fake_database = MagicMock()
fake_database.__enter__.return_value = fake_database
fake_database.sql.return_value = [{"Description": "Skis"}]

with (
	patch("bullwheel.ascend.virtual_doctype_base.MSSQLDatabase", return_value=fake_database),
	patch("bullwheel.ascend.virtual_doctype_base.get_default_ascend_database"),
):
	...
```

Prefer starting the patches in `setUp`, so that a test added later cannot run without them.
