# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

"""The SCHEMA_CONFIG field-config contract for the Virtual DocType framework.

A virtual DocType controller declares one `SCHEMA_CONFIG` dict describing every field
it surfaces. Each entry is a dict of per-field options, so everything the framework
knows about a field lives in one place:

	SCHEMA_CONFIG = {
		'name':        {'column': 'Store UPC', 'cache': True},
		'upc':         {'column': 'UPC', 'alternate_name': True},
		'description': {'column': 'Description'},
		'category':    {'table': 'cat', 'column': 'Topic'},
	}

Authored entries are expanded once per controller into a canonical internal form by
`normalize_schema_config`, which fills the implied `table`, pre-computes the qualified
SQL reference the query builders splice into their clauses, and rejects unknown or
wrongly-typed keys. Keeping that contract here (rather than in the runtime base class)
lets `virtual_doctype_base.py` stay query-focused while
`validate_virtual_doctypes.py` validates against the very same key definitions.

Field config keys:

	column          Required. The bare SQL column name — unqualified and unquoted.
	                The framework adds the table qualifier and bracket-quoting, so
	                'Store UPC' and 'Year' need no special handling by the author.
	table           Optional. The table name or JOIN_CONFIG alias the column belongs
	                to. Defaults to the controller's TABLE_NAME, so only fields
	                sourced from a joined table need to name one.
	alternate_name  Optional bool. Marks an additional field a record can be
	                identified by, alongside 'name' (e.g. UPC as well as Store SKU).
	                Every filter on 'name' widens to an OR across these fields, and
	                a value may be shared by several records: find_by_identifier ranks the
	                matches and returns every record tied at the best rank.
	cache           Optional bool. The value never changes for a given record (an
	                identity column, a creation timestamp), so it is safe to cache.
	                get_cached_value only accepts fields with this flag.
	foreign_key     Optional. Makes this a *related* field: `column` lives on a table
	                holding many rows per record (e.g. VendorProducts.PartNumber, one
	                row per vendor of a product), and `foreign_key` is the column on
	                that table pointing back at the record. Requires an explicit
	                `table` (the real table name, not a JOIN_CONFIG alias) and
	                `references`. A related field is never JOINed, which would repeat
	                the record once per related row; it is read through correlated
	                subqueries instead — projected as a sorted, comma-separated list
	                of its values, and filtered with EXISTS ("any related row
	                matches"; negated operators become NOT EXISTS, "no related row
	                matches").
	references      Required with `foreign_key`. The bare column on TABLE_NAME that
	                `foreign_key` points at (usually the primary table's ID).

	SCHEMA_CONFIG = {
		'vendor_part_numbers': {
			'table': 'VendorProducts', 'column': 'PartNumber',
			'foreign_key': 'ProductID', 'references': 'ID', 'alternate_name': True,
		},
	}

An entry may also be `None`, declaring a field as deliberately unmapped.

Note that a field config cannot hold a raw SQL expression: bracket-quoting is
unconditional, and `[CONCAT(...)]` is not valid SQL. A computed primary key is
declared with the controller's NAME_EXPRESSION attribute instead.
"""

FIELD_CONFIG_KEYS = frozenset({'column', 'table', 'alternate_name', 'cache', 'foreign_key', 'references'})

BOOLEAN_FIELD_CONFIG_KEYS = ('alternate_name', 'cache')

# Joins the values of a related field into one display string, e.g. 'ABC-1, XYZ-2'.
RELATED_VALUE_SEPARATOR = ', '

# The delimiter SQL joins a related field's raw values with, before the framework removes duplicates
# and rejoins them with RELATED_VALUE_SEPARATOR (see collapse_related_value). The ASCII unit
# separator never appears in a real value, so splitting on it cannot break a value apart.
RELATED_VALUE_DELIMITER = '\x1f'
RELATED_VALUE_DELIMITER_SQL = 'NCHAR(31)'


def collapse_related_value(value):
	"""Turn a related field's raw projection (values joined by RELATED_VALUE_DELIMITER, sorted by
	SQL) into its display string: duplicates removed — compared case-insensitively, as SQL Server's
	collation compares them — and the rest joined with RELATED_VALUE_SEPARATOR. Two vendors often
	list the same part number for one product. None (no related rows) stays None."""
	if not isinstance(value, str):
		return value
	seen = set()
	distinct_values = []
	for part in value.split(RELATED_VALUE_DELIMITER):
		if part.casefold() not in seen:
			seen.add(part.casefold())
			distinct_values.append(part)
	return RELATED_VALUE_SEPARATOR.join(distinct_values)


def quote_column(column: str) -> str:
	"""Bracket-quote a bare SQL Server column name so names containing spaces ('Store UPC')
	and reserved words ('Year') are always safe to splice into a query. Any quoting the
	author already supplied is stripped first, so '[Store UPC]' and 'Store UPC' produce
	the same result."""
	return f'[{strip_column_quoting(column)}]'


def strip_column_quoting(column: str) -> str:
	"""Remove bracket, backtick, or double-quote wrapping from a SQL column name."""
	return column.strip().strip('[]`"')


def normalize_field_config(class_name: str, fieldname: str, field_config, table_name: str) -> dict:
	"""Expand one authored SCHEMA_CONFIG entry into its canonical internal form.

	Fills 'table' from the controller's TABLE_NAME when the entry does not name one, and
	pre-computes the qualified, bracket-quoted 'sql' reference the query builders use — so
	resolving a field at query time stays a single dict lookup. A `None` entry declares a
	deliberately unmapped field and normalizes to an all-empty config.

	Raises ValueError naming the class and field for an unknown key, a wrongly-typed
	value, or a column that still carries a table qualifier (the hallmark of an entry
	half-converted from the older flat 'Table.Column' format)."""
	if field_config is None:
		return {
			'column': None, 'table': None, 'sql': None,
			'alternate_name': False, 'cache': False, 'related': None,
		}

	if not isinstance(field_config, dict):
		raise ValueError(
			f"{class_name}: Field '{fieldname}' has an invalid config {field_config!r}. "
			f"Expected a dict of field options (e.g. {{'column': 'Description'}}) or None."
		)

	unknown_keys = set(field_config) - FIELD_CONFIG_KEYS
	if unknown_keys:
		raise ValueError(
			f"{class_name}: Field '{fieldname}' has unknown config key(s) {sorted(unknown_keys)}. "
			f"Valid keys are {sorted(FIELD_CONFIG_KEYS)}."
		)

	column = field_config.get('column')
	if not isinstance(column, str) or not strip_column_quoting(column):
		raise ValueError(
			f"{class_name}: Field '{fieldname}' is missing a 'column'. Expected a bare SQL "
			f"column name, got {column!r}."
		)
	if '.' in column:
		raise ValueError(
			f"{class_name}: Field '{fieldname}' has a table-qualified column {column!r}. "
			f"Give the bare column name and name its table with the 'table' key instead."
		)

	table = field_config.get('table', table_name)
	if not isinstance(table, str) or not table.strip():
		raise ValueError(
			f"{class_name}: Field '{fieldname}' has an invalid 'table' {table!r}. Expected a "
			f"table name or JOIN_CONFIG alias, or omit the key to use TABLE_NAME."
		)

	normalized = {
		'column': strip_column_quoting(column),
		'table': table,
		'sql': f'{table}.{quote_column(column)}',
		'related': None,
	}

	if 'foreign_key' in field_config or 'references' in field_config:
		normalized['related'] = normalize_related_config(class_name, fieldname, field_config, table_name)
		normalized['sql'] = normalized['related']['projection_sql']

	for key in BOOLEAN_FIELD_CONFIG_KEYS:
		value = field_config.get(key, False)
		if not isinstance(value, bool):
			raise ValueError(
				f"{class_name}: Field '{fieldname}' has a non-boolean '{key}' value {value!r}."
			)
		normalized[key] = value

	return normalized


def normalize_related_config(class_name: str, fieldname: str, field_config: dict, table_name: str) -> dict:
	"""Expand the 'foreign_key'/'references' options of a related field into the SQL fragments
	the query builders splice in: the subquery's FROM, its correlation back to the outer record,
	the qualified related column, and the aggregated projection. The related table gets its own
	alias (related_<fieldname>), so it never collides with TABLE_NAME or a JOIN_CONFIG alias —
	even when a controller relates a table to itself.

	Raises ValueError naming the class and field when one of the pair is missing, a column is
	not a bare name, or `table` is left to default (a related field always lives on another
	table, so defaulting to TABLE_NAME is always a mistake)."""
	for key in ('foreign_key', 'references'):
		column = field_config.get(key)
		if not isinstance(column, str) or not strip_column_quoting(column):
			raise ValueError(
				f"{class_name}: Field '{fieldname}' is a related field and needs both 'foreign_key' "
				f"and 'references' as bare column names, got {key}={column!r}."
			)
		if '.' in column:
			raise ValueError(
				f"{class_name}: Field '{fieldname}' has a table-qualified '{key}' {column!r}. Give "
				f"the bare column name; 'foreign_key' is on 'table' and 'references' on TABLE_NAME."
			)
	if 'table' not in field_config:
		raise ValueError(
			f"{class_name}: Field '{fieldname}' is a related field and must name the table its "
			f"'column' and 'foreign_key' live on with the 'table' key."
		)

	table = field_config['table']
	alias = f'related_{fieldname}'
	column_sql = f'{alias}.{quote_column(field_config["column"])}'
	from_sql = f'{table} AS {alias}'
	correlation_sql = f'{alias}.{quote_column(field_config["foreign_key"])} = {table_name}.{quote_column(field_config["references"])}'
	return {
		'table': table,
		'alias': alias,
		'foreign_key': strip_column_quoting(field_config['foreign_key']),
		'references': strip_column_quoting(field_config['references']),
		'column_sql': column_sql,
		'from_sql': from_sql,
		'correlation_sql': correlation_sql,
		# Duplicates are removed in Python (collapse_related_value), not here: a DISTINCT or GROUP BY
		# derived table, combined with an alternate-name WHERE, makes SQL Server aggregate the whole
		# related table (~0.7s per Ascend Product load, against ~0.004s for this plain form). CAST to
		# NVARCHAR(MAX): STRING_AGG over a plain (N)VARCHAR errors once the result passes 8000 bytes.
		'projection_sql': (
			f"(SELECT STRING_AGG(CAST({column_sql} AS NVARCHAR(MAX)), {RELATED_VALUE_DELIMITER_SQL}) "
			f"WITHIN GROUP (ORDER BY {column_sql}) FROM {from_sql} WHERE {correlation_sql})"
		),
	}


def normalize_schema_config(doctype_class) -> dict:
	"""Expand a controller's whole SCHEMA_CONFIG into its canonical internal form, keyed by
	fieldname and preserving declaration order (the default SELECT projection and the
	alternate-name OR widening both depend on it). An empty or unset SCHEMA_CONFIG
	normalizes to an empty dict; reporting that as a problem is validation's job."""
	return {
		fieldname: normalize_field_config(
			doctype_class.__name__, fieldname, field_config, doctype_class.TABLE_NAME
		)
		for fieldname, field_config in (doctype_class.SCHEMA_CONFIG or {}).items()
	}
