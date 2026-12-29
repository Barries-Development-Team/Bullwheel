# Copyright (c) 2026 Barrie's Ski and Sports
# All Rights Reserved
# Unauthorized copying or distribution of this file is prohibited.

import re
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

import frappe
from frappe.model.document import Document
from frappe.utils import get_datetime, get_timespan_date_range

from bullwheel.database.SQLServer import MSSQLDatabase
from bullwheel.bullwheel_core import get_default_ascend_database, print_console_warning
from bullwheel.ascend.schema_config import collapse_related_value, normalize_schema_config
from bullwheel.overrides.list_permissions import require_list_permission

# ─── Static Helper Functions ───────────────────────────────────────

def has_duplicates(dict_list):
	seen = set()
	for d in dict_list:
		# Sort items to handle differing key orderings for identical data
		dict_tuple = tuple(sorted(d.items()))
		if dict_tuple in seen:
			return True
		seen.add(dict_tuple)
	return False

def to_document_dict(record):
	"""Returns a proper frappe dict with every `uuid.UUID` value converted to its string form"""
	return frappe._dict({
		fieldname: (str(value) if isinstance(value, uuid.UUID) else value)
		for fieldname, value in record.items()
	})

def clean_fieldname(field):
	"""Removes assumed table name and formating from field names.
	For example, the parameter '`tabVendor`.`name`' should be resolved to just 'name'."""
	return field.split('.')[-1].replace('`','')

def parse_parameter(parameter: str) -> list[str]:
	"""Split a string on whitespace, but text inside backtick pairs is treated as a single token."""
	return re.findall(r'(?:`[^`]*`|\S)+', parameter)


# Frappe meta-fields that desk features (tags, assignments, likes, sidebar counts) filter on
# even though virtual DocTypes rarely map them. A filter on one of these is silently skipped
# when unmapped; a filter on any other unmapped field raises. A SCHEMA_CONFIG mapping, when
# present, always takes precedence over this list.
IGNORED_STANDARD_FIELDS = frozenset({
	'_user_tags', '_comments', '_assign', '_liked_by', '_seen',
	'docstatus', 'idx', 'owner', 'modified_by', 'creation', 'modified',
	'parent', 'parentfield', 'parenttype',
})

# Whitelist of filter operators and their SQL renderings. The 'is' operator ("is set" /
# "not set" list-view filters) is handled separately since it renders as IS [NOT] NULL.
OPERATOR_MAP = {
	'=': '=',
	'!=': '!=',
	'<': '<',
	'<=': '<=',
	'>': '>',
	'>=': '>=',
	'like': 'LIKE',
	'not like': 'NOT LIKE',
	'in': 'IN',
	'not in': 'NOT IN',
}

# A related (one-to-many) field renders a negated operator as NOT EXISTS over its positive form:
# "!= X" means no related row equals X, not "some related row differs from X".
NEGATED_OPERATORS = {
	'!=': '=',
	'not like': 'like',
	'not in': 'in',
}

# Query hint for paged queries filtering through a related field's EXISTS; see get_list.
DISABLE_ROW_GOAL_HINT = "OPTION (USE HINT ('DISABLE_OPTIMIZER_ROWGOAL'))"


class AbstractVirtualDocType(Document):

	# ─── Subclass Contract — override these ───────────────────────────────────
	TABLE_NAME: str = None       		# Ascend SQL table name, e.g. "Products"
	JOIN_CONFIG: list = None     		# List of JOIN descriptors — see _build_join_clause for the dict shape
	SCHEMA_CONFIG: dict = None    		# Fieldname -> dict of per-field options. Must include a "name" entry naming the
								 		# primary key column (or set NAME_EXPRESSION instead). Every option is documented
								 		# in schema_config.py, which also owns normalization and the valid key set.
	NAME_EXPRESSION: str = None    		# Optional raw SQL expression for the primary key. When set, overrides
								 		# SCHEMA_CONFIG['name'] as the SQL for `name` in SELECT, WHERE, filters, and
								 		# ORDER BY (and makes the SCHEMA_CONFIG 'name' entry optional). A field config
								 		# cannot hold an expression itself, since column names are always bracket-quoted.
	SHOW_FIELD_WARNINGS: bool = True	# Display a warning in the console if an expected field has no mapping in SCHEMA_CONFIG
	EXCLUDE_NULL_NAME: bool = False	# Frappe's document 'name' must be unique and non-null for every record. Set True
										# when the column 'name'/NAME_EXPRESSION resolves to can itself be NULL (e.g. a
										# business field like EmployeeId that isn't populated for every row) — every query
										# then carries an unconditional '<name column> IS NOT NULL', so a null-named row
										# is excluded everywhere rather than crashing Link search's relevance sort (which
										# assumes 'name' is always a string) or silently colliding as a phantom duplicate.
	MAX_BATCH_INSERT_SIZE: int = 1000	# T-SQL's per-statement row cap for a multi-row INSERT...VALUES — get_bulk_values
										# chunks its temp-table INSERT at this size.
	SHORT_CACHE_TTL_SECONDS: int = 300	# Default TTL for get_bulk_short_cached_values — genuinely mutable Ascend values
										# that are safe to serve slightly stale. Override per-controller if a field needs
										# a different balance of freshness vs. Ascend round trips.

	# Normalized SCHEMA_CONFIGs, keyed by controller class. Deliberately a dict on the base
	# class rather than a plain class attribute: a subclass would otherwise read (and
	# overwrite) the base's value, leaking one controller's config into every other.
	_normalized_schema_configs = {}

	# Memoized cache_fields() results, keyed by controller class, for the same reason.
	_cache_fields_by_class = {}


	# ─── Field Config Accessors  ──────────────────────────────────────────────

	@classmethod
	def _normalized_schema(cls) -> dict:
		"""Return this controller's SCHEMA_CONFIG in its canonical internal form, normalizing
		it once per class. See schema_config.py for the field config contract."""
		normalized = AbstractVirtualDocType._normalized_schema_configs.get(cls)
		if normalized is None:
			normalized = normalize_schema_config(cls)
			AbstractVirtualDocType._normalized_schema_configs[cls] = normalized
		return normalized

	@classmethod
	def _clear_normalized_schema_cache(cls) -> None:
		"""Discard the memoized normalized config and derived cache_fields() list for this
		controller, so a SCHEMA_CONFIG reassigned after the first query (only tests do this) is
		picked up."""
		AbstractVirtualDocType._normalized_schema_configs.pop(cls, None)
		AbstractVirtualDocType._cache_fields_by_class.pop(cls, None)

	@classmethod
	def _field_config(cls, field: str) -> dict | None:
		"""Return the normalized field config for a fieldname, or None when the field has no
		SCHEMA_CONFIG entry."""
		return cls._normalized_schema().get(field)

	@classmethod
	def _collapse_related_values(cls, records: list) -> list:
		"""Turn every related field's raw projection in `records` (as returned by SQL) into its
		display string, removing duplicate values (see schema_config.collapse_related_value).
		Every read path that selects mapped fields runs its rows through this. Records are
		updated in place and returned."""
		related_fields = [field for field, field_config in cls._normalized_schema().items() if field_config['related']]
		if related_fields:
			for record in records:
				for field in related_fields:
					if field in record:
						record[field] = collapse_related_value(record[field])
		return records

	@classmethod
	def alternate_name_fields(cls) -> list:
		"""Fieldnames a record can be identified by in addition to 'name', declared with the
		field config's 'alternate_name' flag (e.g. UPC as well as Store SKU for Ascend
		Product). Declaration order is preserved, since _echo_matched_identifier reports the
		first of these fields that matches a searched value."""
		return [
			fieldname for fieldname, field_config in cls._normalized_schema().items()
			if field_config['alternate_name']
		]

	@classmethod
	def cache_fields(cls) -> list:
		"""Fieldnames whose value never changes for a given record (identity columns, creation
		timestamps), declared with the field config's 'cache' flag. get_cached_value checks
		membership in this list on every lookup, so — like _normalized_schema — it is computed
		once per class and memoized rather than rebuilt on every call."""
		fields = AbstractVirtualDocType._cache_fields_by_class.get(cls)
		if fields is None:
			fields = [
				fieldname for fieldname, field_config in cls._normalized_schema().items()
				if field_config['cache']
			]
			AbstractVirtualDocType._cache_fields_by_class[cls] = fields
		return fields


	# ─── Helper Methods  ──────────────────────────────────────────────────────

	@classmethod
	def _column_for(cls, field: str) -> str | None:
		"""Resolve a fieldname to the SQL it maps to — the table-qualified, bracket-quoted
		column reference pre-computed during normalization. The primary key ('name') resolves
		to NAME_EXPRESSION when that attribute is set; every other field (and 'name' when
		NAME_EXPRESSION is unset) resolves straight from SCHEMA_CONFIG."""
		if field == 'name' and cls.NAME_EXPRESSION:
			return cls.NAME_EXPRESSION
		field_config = cls._field_config(field)
		return field_config['sql'] if field_config else None

	@classmethod
	def _required_column_for(cls, field: str) -> str | None:
		"""Resolve a filter fieldname to its SQL column, enforcing the unmapped-field policy:
		Frappe's own meta-fields (tags, assignments, timestamps, ...) are skipped with a console
		warning so stock desk features keep working, while any other unmapped field raises a
		clear error instead of producing invalid SQL."""
		sql_column = cls._column_for(field)
		if sql_column is not None:
			return sql_column
		if field in IGNORED_STANDARD_FIELDS:
			if cls.SHOW_FIELD_WARNINGS:
				print_console_warning(
					f"Ascend Virtual Doc Warning: Ignoring filter on standard field '{field}' — "
					f"no mapping in {cls.__name__}.SCHEMA_CONFIG."
				)
			return None
		frappe.throw(f"Cannot filter {cls.__name__} by '{field}': no SCHEMA_CONFIG mapping exists.")

	@classmethod
	def _normalize_filter_conditions(cls, filters) -> list[tuple]:
		"""Normalize every filter shape Frappe dispatches into uniform (field, operator, value)
		triples. Accepts a dict ({field: value} or {field: (operator, value)}) or a list of
		3-/4-element conditions ([field, operator, value] or [doctype, field, operator, value]).
		Fieldnames are cleaned of backtick/table qualification so SCHEMA_CONFIG lookups always
		see bare fieldnames."""
		if not filters:
			return []

		conditions = []

		if isinstance(filters, dict):
			for field, value in filters.items():
				if isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], str):
					operator, operand = value
				else:
					operator, operand = '=', value
				conditions.append((clean_fieldname(field), operator, operand))
			return conditions

		for condition in filters:
			if not isinstance(condition, (list, tuple)):
				frappe.throw(f"Unsupported filter condition {condition!r}.")
			if len(condition) == 3:
				field, operator, value = condition
			elif len(condition) == 4:
				_doctype, field, operator, value = condition
			else:
				frappe.throw(f"Unsupported filter condition {condition!r}. Expected 3 or 4 elements.")
			conditions.append((clean_fieldname(field), operator, value))

		return conditions

	@classmethod
	def _build_select_clause(cls, fields: list = [], strict: bool = False) -> str:
		"""Generate an SQL Select clause to fetch the provided fields. If no fields are provided, all are selected.
		The primary key ('name') is always projected — even when NAME_EXPRESSION is set and 'name' is
		omitted from SCHEMA_CONFIG — so load_from_db and list views always receive an identifier.
		Unmapped fields are skipped with a console warning, or raise a ValueError when strict is set;
		either way, resolving zero fields raises rather than emitting invalid SQL."""
		if len(fields) <= 0:
			fields = list(cls._normalized_schema().keys())
			if 'name' not in fields:
				fields.insert(0, 'name')

		select_statements = []
		unmapped_fields = []
		for field in fields:
			sql_column = cls._column_for(field)
			if sql_column is not None:
				select_statements.append(f'{sql_column} AS {field}')
			else:
				unmapped_fields.append(field)

		if unmapped_fields:
			if strict:
				raise ValueError(
					f"{cls.__name__}: no SCHEMA_CONFIG mapping exists for requested field(s) {unmapped_fields}."
				)
			if cls.SHOW_FIELD_WARNINGS:
				for field in unmapped_fields:
					print_console_warning(f"Ascend Virtual Doc Warning: No field mapping exists for {field} in {cls.__name__}.")
				print_console_warning(f"If this is expected, you can disable this warning with SHOW_FIELD_WARNINGS = False.")

		if not select_statements:
			frappe.throw(
				f"None of the requested fields for {cls.__name__} resolve to a SQL column: {fields}."
			)

		return 'SELECT ' + ', '.join(select_statements)

	@classmethod
	def _build_pagination_clause(cls, start: int, page_length: int) -> str:
		"""Build an OFFSET/FETCH pagination clause for SQL Server. Must follow an ORDER BY clause in the query.
		For example, start=20 and page_length=80 skips the first 20 rows and returns the next 80.

		Both values are placed in the SQL text, and some Frappe entry points (e.g. frappe.client.get_list's
		limit_start) hand them over uncast from the request, so each is converted to an int here and
		anything that is not an integer is refused."""
		try:
			start = int(start)
			page_length = int(page_length)
		except (TypeError, ValueError):
			frappe.throw(f"Invalid pagination for {cls.__name__}: start and page_length must be integers.")
		return f'OFFSET {max(start, 0)} ROWS FETCH NEXT {page_length} ROWS ONLY'
	
	@classmethod
	def _build_join_clause(cls) -> str:
		"""Build a JOIN clause from JOIN_CONFIG. The alias key is optional; when absent, no AS clause is emitted."""
		join_statements = []
		for config in cls.JOIN_CONFIG:
			alias = config.get('alias')
			alias_clause = f' AS {alias}' if alias else ''
			join_statements.append(f'{config.get("join")} {config.get("table")}{alias_clause} ON {config.get("on")}')
		return ' '.join(join_statements)
	
	@classmethod
	def _format_condition(cls, sql_column: str, operator: str, value, values: list) -> str:
		"""Render one 'column operator value' SQL fragment, appending its bound value to `values`.
		The operator must appear in OPERATOR_MAP, apart from three rendered specially: 'is'
		("set"/"not set" list-view filters) becomes an IS [NOT] NULL check with no bound value,
		and 'between' and 'timespan' become a range check."""
		operator_key = str(operator).lower()
		if operator_key == 'is':
			return f'{sql_column} IS NOT NULL' if str(value).lower() == 'set' else f'{sql_column} IS NULL'

		if operator_key == 'timespan':
			date_range = get_timespan_date_range(str(value).lower())
			if date_range is None:
				frappe.throw(f"Unsupported timespan '{value}' for {cls.__name__}.")
			return cls._range_condition_sql(sql_column, date_range, values)
		if operator_key == 'between':
			return cls._range_condition_sql(sql_column, value, values)

		sql_operator = OPERATOR_MAP.get(operator_key)
		if sql_operator is None:
			frappe.throw(f"Unsupported filter operator '{operator}' for {cls.__name__}.")

		if operator_key in ('in', 'not in'):
			if isinstance(value, str):
				value = [part.strip() for part in value.split(',')]
			# As in Frappe, an empty list matches only blank values; `IN ()` is not valid SQL.
			value = value or ['']

		values.append(value)
		return f'{sql_column} {sql_operator} %s'

	@classmethod
	def _range_condition_sql(cls, sql_column: str, bounds, values: list) -> str:
		"""Render an inclusive range check, appending its two bound values to `values`. Numbers are
		compared as they are; anything else is read as a date. An end date with no time covers that
		whole day, so it is compared as 'before the next day' — Ascend's dates carry a time, and a
		plain BETWEEN would drop everything after midnight on the last day."""
		if not isinstance(bounds, (list, tuple)) or len(bounds) != 2 or any(bound in (None, '') for bound in bounds):
			frappe.throw(f"A 'between' filter on {cls.__name__} needs a start and an end, got {bounds!r}.")

		start, end = bounds
		if all(isinstance(bound, (int, float, Decimal)) for bound in bounds):
			values.extend([start, end])
			return f'({sql_column} >= %s AND {sql_column} <= %s)'

		end_has_time = ':' in end if isinstance(end, str) else isinstance(end, datetime)
		start, end = get_datetime(start), get_datetime(end)
		if end_has_time:
			end_operator = '<='
		else:
			end_operator = '<'
			end += timedelta(days=1)
		values.extend([start, end])
		return f'({sql_column} >= %s AND {sql_column} {end_operator} %s)'

	@classmethod
	def _related_condition_sql(cls, related: dict, operator: str, value, values: list) -> str:
		"""Render one condition on a related (one-to-many) field as a correlated EXISTS, so a
		record matches when any of its related rows does, without a JOIN repeating the record once
		per related row. Negated operators and 'not set' become NOT EXISTS over the positive
		condition, i.e. no related row matches."""
		operator_key = str(operator).lower()
		if operator_key == 'is':
			exists = str(value).lower() == 'set'
			match_sql = f"{related['column_sql']} IS NOT NULL"
		else:
			exists = operator_key not in NEGATED_OPERATORS
			match_sql = cls._format_condition(
				related['column_sql'], NEGATED_OPERATORS.get(operator_key, operator), value, values
			)
		exists_keyword = 'EXISTS' if exists else 'NOT EXISTS'
		return f"{exists_keyword} (SELECT 1 FROM {related['from_sql']} WHERE {related['correlation_sql']} AND {match_sql})"

	@classmethod
	def _field_condition_sql(cls, field: str, operator: str, value, values: list) -> str:
		"""Render one condition on a mapped field, appending its bound value(s) to `values`: an
		EXISTS subquery for a related field, a plain column comparison for everything else."""
		field_config = cls._field_config(field)
		if field_config and field_config['related']:
			return cls._related_condition_sql(field_config['related'], operator, value, values)
		return cls._format_condition(cls._column_for(field), operator, value, values)

	@classmethod
	def _condition_sql(cls, field: str, operator: str, value, values: list) -> str | None:
		"""Build a single SQL condition fragment for one filter condition, appending its bound
		value(s) to `values`. A condition on 'name' is widened to an OR across 'name' plus every
		alternate-name field, so a record can be identified by those fields too. Returns None
		(condition dropped) for unmapped standard Frappe fields; raises for any other unmapped
		field."""
		sql_column = cls._required_column_for(field)
		if sql_column is None:
			return None

		alternate_name_fields = cls.alternate_name_fields()
		if field == 'name' and alternate_name_fields:
			sub_conditions = []
			for alternate_field in ('name', *alternate_name_fields):
				sub_conditions.append(cls._field_condition_sql(alternate_field, operator, value, values))
			return '(' + ' OR '.join(sub_conditions) + ')'

		return cls._field_condition_sql(field, operator, value, values)

	@classmethod
	def _identifier_rank_sql(cls, identifier, values: list) -> str:
		"""Build a CASE expression ranking how strongly `identifier` identifies a row: 0 when it
		equals 'name', then 1, 2, ... for the alternate-name fields in declaration order (for
		Ascend Product: Store SKU, then UPC, then vendor part number). Appends the bound values to
		`values`, so it must be built in the position its placeholders appear in the query.

		Only valid alongside the widened 'name = identifier' WHERE clause: every row it ranks
		matched one of the fields, so the last field is the ELSE branch. That keeps a trailing
		related field's EXISTS out of the CASE, where it cost a few hundred milliseconds per lookup."""
		identifier_fields = ('name', *cls.alternate_name_fields())
		if len(identifier_fields) == 1:
			return '0'  # Only 'name' can match; a CASE needs at least one WHEN.
		when_clauses = [
			f"WHEN {cls._field_condition_sql(field, '=', identifier, values)} THEN {rank}"
			for rank, field in enumerate(identifier_fields[:-1])
		]
		return 'CASE ' + ' '.join([*when_clauses, f'ELSE {len(identifier_fields) - 1}']) + ' END'

	@classmethod
	def _has_exact_related_condition(cls, filters, or_filters) -> bool:
		"""True when the filters render a related field's EXISTS subquery for an exact match ('='
		or 'in') — a condition on a related field, or on 'name' when a related field is an
		alternate name. Exact matches find few rows, which is when a row goal backfires."""
		related_fields = {field for field, field_config in cls._normalized_schema().items() if field_config['related']}
		if not related_fields:
			return False
		widens_into_related = bool(cls._related_alternate_name_fields())
		return any(
			str(operator).lower() in ('=', 'in') and (field in related_fields or (field == 'name' and widens_into_related))
			for field, operator, _value in [*cls._normalize_filter_conditions(filters), *cls._normalize_filter_conditions(or_filters)]
		)

	@classmethod
	def _build_where_clause(cls, values: list, filters=None, or_filters=None) -> str:
		"""Build the WHERE clause from Frappe filters (list or dict format). Filter values are
		appended to the passed values list. Conditions on 'name' are automatically widened across
		the alternate-name fields; conditions on unmapped standard Frappe fields are dropped.
		When EXCLUDE_NULL_NAME is set, a '<name column> IS NOT NULL' condition is unconditionally
		ANDed in, so a row whose primary key column is NULL never appears in any result."""
		where_statements = []

		if cls.EXCLUDE_NULL_NAME:
			name_column = cls._column_for('name')
			if name_column is not None:
				where_statements.append(f'{name_column} IS NOT NULL')

		and_statements = [
			statement for field, operator, value in cls._normalize_filter_conditions(filters)
			if (statement := cls._condition_sql(field, operator, value, values)) is not None
		]
		if and_statements:
			where_statements.append('(' + ' AND '.join(and_statements) + ')')

		or_statements = [
			statement for field, operator, value in cls._normalize_filter_conditions(or_filters)
			if (statement := cls._condition_sql(field, operator, value, values)) is not None
		]
		if or_statements:
			where_statements.append('(' + ' OR '.join(or_statements) + ')')

		if not where_statements:
			return 'WHERE 1=1'

		return 'WHERE ' + ' AND '.join(where_statements)
	
	@classmethod
	def _build_order_by_clause(cls, order_by: str) -> str:
		"""Build an ORDER BY clause from a Frappe order_by string. Handles both plain field names
		('description asc') and Frappe's fully-qualified backtick form ('`tabX`.`description` asc').
		Fields with no SCHEMA_CONFIG mapping fall back to (SELECT NULL)."""
		parameters = order_by.split(', ')
		order_by_statements = []

		for parameter in parameters:
			tokens = parse_parameter(parameter)
			if not tokens:
				continue
			field = clean_fieldname(tokens[0])
			# The direction token comes from the client, so anything but ASC/DESC is discarded
			# rather than interpolated into the query.
			order = tokens[1].upper() if len(tokens) > 1 else 'ASC'
			if order not in ('ASC', 'DESC'):
				order = 'ASC'
			sql_column = cls._column_for(field)
			if sql_column is not None:
				order_by_statements.append(f'{field} {order}')
			else:
				order_by_statements.append('(SELECT NULL)')

		if len(order_by_statements) <= 0:
			return None

		return 'ORDER BY ' + ', '.join(order_by_statements)
	
	@classmethod
	def _validate_and_clean_fields(cls, fields) -> None:
		"""Reformat incorrectly assumed table names from fields list. E.g. '`tabAscend Product`.`name`' to 'name'.
		Removes improper field argument types (e.i. not a string). Field argument is edited directly.
		Unmapped-field reporting is owned by _build_select_clause and the WHERE-clause policy."""
		valid_fields = []
		for field in fields:
			if not isinstance(field, str):
				print_console_warning(f"Ascend Virtual Doc Warning: Invalid field parameter {field}.")
				continue
			valid_fields.append(clean_fieldname(field))
		fields[:] = valid_fields  # In-place replacement so the caller's list is updated.

	
	# ─── Read Operations ──────────────────────────────────────────────────────


	@classmethod
	def find_by_identifier(cls, identifier, fields: list = None) -> list:
		"""Every record `identifier` identifies at its strongest match, as frappe dicts. The
		identifier is matched against 'name' and every alternate-name field, and only the records
		at the best rank (see _identifier_rank_sql) are kept, so a Store SKU always beats another
		product's UPC, which beats a vendor part number. Several records come back when the
		identifier is shared at that rank (one part number used for several products, a duplicate
		UPC), ordered by name so the first is always the same record.

		Selects every mapped field when `fields` is empty, otherwise exactly `fields` (strict, as
		in get_values). Returns an empty list when nothing matches."""
		values = []
		select_fields = list(dict.fromkeys(['name', *fields])) if fields else []

		query_clauses = []
		# SELECT, with the rank first so its placeholders bind ahead of the WHERE clause's.
		query_clauses.append(
			cls._build_select_clause(select_fields, strict=bool(fields))
			+ f', {cls._identifier_rank_sql(identifier, values)} AS _identifier_rank'
		)
		# FROM
		query_clauses.append(f'FROM {cls.TABLE_NAME}')
		# JOIN
		if cls.JOIN_CONFIG is not None:
			query_clauses.append(cls._build_join_clause())
		# WHERE
		query_clauses.append(cls._build_where_clause(values=values, filters=[(None, 'name', '=', identifier)]))
		# ORDER BY
		query_clauses.append('ORDER BY _identifier_rank, name')

		with MSSQLDatabase(get_default_ascend_database()) as db:
			records = cls._collapse_related_values(db.sql(query=' '.join(query_clauses), values=values, as_dict=True))

		candidates = []
		seen_names = set()
		for record in map(to_document_dict, records):
			if record._identifier_rank != records[0]['_identifier_rank']:
				break
			if record.name in seen_names:
				continue
			seen_names.add(record.name)
			del record['_identifier_rank']
			candidates.append(frappe._dict({field: record.get(field) for field in fields}) if fields else record)
		return candidates

	def load_from_db(self) -> None:
		"""Load this document by primary key. When alternate-name fields are declared, self.name
		is also matched against those additional fields (e.g. UPC and vendor part number as well
		as Store SKU for Ascend Product), so a Link field can be populated with any identifier. An
		identifier shared by several records loads the first from find_by_identifier."""
		candidates = self.find_by_identifier(self.name)
		if not candidates:
			raise frappe.DoesNotExistError(f"{self.doctype} '{self.name}' not found.")

		super(Document, self).__init__(candidates[0])

	@classmethod
	def get_values(cls, name, fields: list) -> frappe._dict | None:
		"""Fetch a subset of mapped fields for a single record by primary key, in one query.
		Column names are resolved from SCHEMA_CONFIG so they stay single-sourced. Returns a
		frappe dict of the requested fields, or None when no matching record exists. Like
		load_from_db, `name` may be any identifier, and a shared one returns the first record from
		find_by_identifier.

		Intended for cheap cross-references (e.g. a child table's virtual fields mirroring a
		few columns of the linked record) where loading the full document is unnecessary.
		The field list is developer-authored, so it is strict: an unmapped or empty request
		raises a ValueError instead of being silently narrowed."""
		if not isinstance(fields, (list, tuple)) or len(fields) == 0:
			raise ValueError(f"{cls.__name__}.get_values requires a non-empty list of fieldnames, got {fields!r}.")

		candidates = cls.find_by_identifier(name, list(fields))
		return candidates[0] if candidates else None

	@classmethod
	def get_bulk_values(cls, names: list, fields: list) -> dict:
		"""Fetch a subset of mapped fields for many records by primary key, in one query — the
		batch counterpart to get_values. Filters via a local SQL Server temp table joined against
		TABLE_NAME rather than a WHERE name IN (...) clause: an IN clause needs one bound
		parameter per name, competing against SQL Server's ~2100-parameters-per-query limit
		alongside the SELECT/JOIN's own parameters, while a temp table's constraint (T-SQL's
		1000-rows-per-multi-row-INSERT limit, chunked via MAX_BATCH_INSERT_SIZE) is independent of
		the lookup query's own parameter count. Local (#-prefixed) temp tables live in tempdb,
		which grants CREATE TABLE to the public role by default, so this needs no permission
		beyond what the login already has for ordinary SELECT/INSERT work.

		Filters/joins on _column_for('name') rather than assuming a raw column, so this also works
		for a NAME_EXPRESSION-backed primary key (e.g. VendorProduct's computed CONCAT(...)).
		Returns a dict keyed by name; a name with no matching Ascend record is simply absent, not a
		None entry — mirrors get_values' single-record contract. The field list is
		developer-authored, so it is strict: an unmapped or empty request raises a ValueError."""
		if not isinstance(fields, (list, tuple)) or len(fields) == 0:
			raise ValueError(f"{cls.__name__}.get_bulk_values requires a non-empty list of fieldnames, got {fields!r}.")

		name_column = cls._column_for('name')
		if name_column is None:
			raise ValueError(f"{cls.__name__}: 'name' has no SQL mapping; get_bulk_values cannot filter by name.")

		unique_names = list(dict.fromkeys(str(name) for name in names if name))
		if not unique_names:
			return {}

		select_clause = cls._build_select_clause(list(dict.fromkeys(['name', *fields])), strict=True)
		results = {}

		with MSSQLDatabase(get_default_ascend_database()) as db:
			db.sql(query="CREATE TABLE #lookup_names (lookup_name NVARCHAR(MAX) NOT NULL)", as_dict=False)

			for start in range(0, len(unique_names), cls.MAX_BATCH_INSERT_SIZE):
				chunk = unique_names[start:start + cls.MAX_BATCH_INSERT_SIZE]
				placeholders = ', '.join(['(%s)'] * len(chunk))
				db.sql(
					query=f"INSERT INTO #lookup_names (lookup_name) VALUES {placeholders}",
					values=chunk,
					as_dict=False
				)

			query_clauses = [select_clause, f'FROM {cls.TABLE_NAME}']
			if cls.JOIN_CONFIG is not None:
				query_clauses.append(cls._build_join_clause())
			query_clauses.append(f'INNER JOIN #lookup_names ON {name_column} = #lookup_names.lookup_name')

			records = cls._collapse_related_values(db.sql(query=' '.join(query_clauses), as_dict=True))

		for raw_record in records:
			record = to_document_dict(raw_record)
			results[record['name']] = frappe._dict({field: record.get(field) for field in fields})

		return results

	@classmethod
	def get_cached_value(cls, name: str, field: str, ttl = SHORT_CACHE_TTL_SECONDS):
		"""Read one field of one record through Redis. The field must be flagged 'cache' in
		SCHEMA_CONFIG. Returns None when Ascend has no such record. A ttl of None never expires."""

		if field not in cls.cache_fields():
			raise ValueError(f'Field "{field}" is not configured as cachable in DocType SCHEMA_CONFIG.')

		key = f'{cls.TABLE_NAME}-{name}-{field}'

		if cached_value := frappe.cache.get_value(key): # Check if cached value exists
			return cached_value

		record = cls.get_values(name=name, fields=[field])
		if record is None:
			return None  # Not cached, so a record added to Ascend is found straight away.

		value = record.get(field)
		if ttl is not None:
			frappe.cache.set_value(key, value, expires_in_sec = ttl)
		else:
			frappe.cache.set_value(key, value)
		return value

	@classmethod
	def _short_cache_key(cls, name: str, field: str) -> str:
		"""Redis key for one short-TTL-cached (name, field) pair. Distinct suffix from
		get_cached_value's key scheme (f'{TABLE_NAME}-{name}-{field}') so an indefinite cache
		entry and a short-TTL entry for the same field can never collide."""
		return f'{cls.TABLE_NAME}-{name}-{field}-ttl'

	@classmethod
	def get_bulk_short_cached_values(cls, names: list, fields: list, ttl: int = None) -> dict:
		"""Batch, short-TTL-cached read of several fields across many records — for fields that
		genuinely can change in Ascend (no cache_fields() gate; any SCHEMA_CONFIG-mapped field is
		eligible). Checks Redis for every (name, field) pair across all `names` in one pass,
		fetches every requested field for the whole miss set with one get_bulk_values call, and
		repopulates Redis for each resolved value with expires_in_sec=ttl (cls.SHORT_CACHE_TTL_SECONDS
		by default). Returns a dict keyed by name; a name with no cache hit and no Ascend match is
		absent from the result — a negative lookup is never cached, so a record created moments ago
		is never masked by a stale "not found"."""
		ttl = cls.SHORT_CACHE_TTL_SECONDS if ttl is None else ttl
		unique_names = list(dict.fromkeys(str(name) for name in names if name))
		if not unique_names:
			return {}

		values_by_name, names_needing_fetch = {}, []
		for name in unique_names:
			row_values = {}
			for field in fields:
				cached = frappe.cache.get_value(cls._short_cache_key(name, field), expires=True)
				if cached is not None:
					row_values[field] = cached
			values_by_name[name] = row_values
			if len(row_values) < len(fields):
				names_needing_fetch.append(name)

		if names_needing_fetch:
			fresh_records = cls.get_bulk_values(names_needing_fetch, fields)
			for name, fresh in fresh_records.items():
				for field in fields:
					resolved = fresh.get(field)
					frappe.cache.set_value(cls._short_cache_key(name, field), resolved, expires_in_sec=ttl)
					values_by_name[name][field] = resolved

		return {name: frappe._dict(row) for name, row in values_by_name.items() if row}

	@classmethod
	def _batched_name_lookup_values(cls, filters, or_filters) -> set | None:
		"""Collect every value of a batched 'name in [...]' condition across `filters`/`or_filters`,
		the shape whose caller needs _echo_matched_identifier. Any other condition on 'name' ('=',
		'like', ...) is a single lookup whose caller wants the canonical name, so it is not
		collected. Returns None when there is no batched lookup, so callers skip the echo entirely."""
		values = set()
		conditions = [*cls._normalize_filter_conditions(filters), *cls._normalize_filter_conditions(or_filters)]
		for field, operator, value in conditions:
			if field == 'name' and str(operator).lower() == 'in':
				values.update(str(item) for item in value)
		return values or None

	@classmethod
	def _echo_matched_identifier(cls, records: list, search_values: set) -> list:
		"""Rewrite each record's 'name' to whichever of (name, *alternate name fields) actually
		equals one of the searched values, instead of always the canonical primary key. Only for
		batched 'name in [...]' lookups: Data Import's Link-existence check (Column.validate_values)
		compares returned names against the raw input strings via set membership, so a record found
		only via an alternate field (e.g. UPC) must echo that value back as 'name' or it is reported
		as missing. A single 'name = X' lookup must not echo: Link validation
		(frappe.client.validate_link_and_fetch) compares the search result with get_doc(...).name,
		which is the canonical name, and the Link control then switches the field to it.
		In-row fields are checked from the record itself; a related field's values are not in the
		row, so records still unmatched are looked up with one query per related field."""
		in_row_fields = ['name', *cls._in_row_alternate_name_fields()]
		echoed = []
		unmatched = []
		for record in records:
			record = dict(record)
			matched_value = next(
				(
					record[field]
					for field in in_row_fields
					if (value := str(record.get(field))) in search_values or value.lower() in search_values # Search values may sometimes be normalized to all lower-case.
				),
				None,
			)
			if matched_value is not None:
				record['name'] = matched_value
			else:
				unmatched.append(record)
			echoed.append(record)

		for field in cls._related_alternate_name_fields():
			if not unmatched:
				break
			matched_values = cls._related_matches(field, [record['name'] for record in unmatched], search_values)
			still_unmatched = []
			for record in unmatched:
				if (matched_value := matched_values.get(str(record['name']))) is not None:
					record['name'] = matched_value
				else:
					still_unmatched.append(record)
			unmatched = still_unmatched

		return echoed

	@classmethod
	def _in_row_alternate_name_fields(cls) -> list:
		"""Alternate-name fields whose value is a column of the record's own row."""
		return [field for field in cls.alternate_name_fields() if not cls._field_config(field)['related']]

	@classmethod
	def _related_alternate_name_fields(cls) -> list:
		"""Alternate-name fields read from a one-to-many related table (see schema_config.py)."""
		return [field for field in cls.alternate_name_fields() if cls._field_config(field)['related']]

	@classmethod
	def _related_matches(cls, field: str, names: list, search_values: set) -> dict:
		"""Map each of `names` to the value of related field `field` that equals one of
		`search_values`, for the records found through that field. Names with no matching related
		value are absent. One query for the whole batch, joining the related table only here
		where one row per match is exactly what is wanted."""
		related = cls._field_config(field)['related']
		name_column = cls._column_for('name')
		query_clauses = [
			f"SELECT {name_column} AS name, {related['column_sql']} AS matched_value",
			f'FROM {cls.TABLE_NAME}',
		]
		if cls.JOIN_CONFIG is not None:
			query_clauses.append(cls._build_join_clause())
		query_clauses.append(f"INNER JOIN {related['from_sql']} ON {related['correlation_sql']}")
		query_clauses.append(f"WHERE {name_column} IN %s AND {related['column_sql']} IN %s")

		with MSSQLDatabase(get_default_ascend_database()) as db:
			records = db.sql(
				query=' '.join(query_clauses),
				values=[tuple(names), tuple(search_values)],
				as_dict=True
			)

		matched_values = {}
		for record in map(to_document_dict, records):
			matched_values.setdefault(str(record.name), record.matched_value)
		return matched_values

	@classmethod
	def get_list(cls, doctype: str, fields: list, filters: list, start: int, page_length: int, with_comment_count: str, save_user_settings: bool, or_filters: list = [], as_list: bool = False, group_by: str = None, order_by: str = None, strict = None, **args):

		# Frappe's link search (search_widget) appends a computed `_relevance` column to the
		# fields list and then strips the trailing column positionally from each returned row.
		# We drop that non-string field below (we can't map it), so track how many were removed
		# to re-pad the as_list rows and keep the caller's column alignment — otherwise the
		# strip would eat a real column (e.g. the description subtitle shown under each option).
		original_field_count = len(fields)
		cls._validate_and_clean_fields(fields)
		removed_field_count = original_field_count - len(fields)

		alternate_name_fields = cls.alternate_name_fields()
		search_values = cls._batched_name_lookup_values(filters, or_filters) if alternate_name_fields else None
		select_fields = fields
		if search_values:
			# Related alternate fields stay out: _echo_matched_identifier looks them up separately.
			select_fields = list(dict.fromkeys([*fields, 'name', *cls._in_row_alternate_name_fields()]))

		query_clauses = []
		values = []

		# SELECT
		query_clauses.append(cls._build_select_clause(select_fields))
		# FROM
		query_clauses.append(f'FROM {cls.TABLE_NAME}')
		# JOIN
		if cls.JOIN_CONFIG is not None:
			query_clauses.append(cls._build_join_clause())
		# WHERE
		if filters or or_filters or cls.EXCLUDE_NULL_NAME:
			query_clauses.append(cls._build_where_clause(values=values, filters=filters, or_filters=or_filters))
		# ORDER BY (required before OFFSET/FETCH)
		query_clauses.append(cls._build_order_by_clause(order_by) if order_by else 'ORDER BY (SELECT NULL)')
		# OFFSET/FETCH
		query_clauses.append(cls._build_pagination_clause(start, page_length))
		# With a row goal, SQL Server walks TABLE_NAME in arbitrary order running the EXISTS per
		# row until the page fills — a full scan (~1.3s on Products) when only one row matches.
		# Not applied otherwise: it makes an ORDER BY page roughly 10x slower, and a broad LIKE
		# search (Link autocomplete) fills its page sooner with the row goal than without.
		if cls._has_exact_related_condition(filters, or_filters):
			query_clauses.append(DISABLE_ROW_GOAL_HINT)

		with MSSQLDatabase(get_default_ascend_database()) as db:
			records = db.sql(
				query=' '.join(query_clauses),
				values=values,
				as_dict=True
			)
		cls._collapse_related_values(records)

		# Check for duplicate records resulting from bad JOIN configs.
		if has_duplicates(records):
			print_console_warning(f"Ascend Virtual Doc Warning: Duplicate results found in {doctype} query. JOIN_CONFIG for {doctype} may be incorrect.")

		if search_values:
			records = cls._echo_matched_identifier(records, search_values)
			if select_fields != fields:
				records = [{field: record.get(field) for field in fields} for record in records]

		if as_list:
			rows = [[record.get(field) for field in fields] for record in records]
			# Re-pad the columns dropped above (e.g. search's `_relevance`) so callers that
			# strip trailing columns positionally still line up with the real fields.
			if removed_field_count:
				for row in rows:
					row.extend([None] * removed_field_count)
			return rows

		return [to_document_dict(record) for record in records]
	
	@classmethod
	def get_count(cls, doctype: str, filters: list, fields: list, distinct, save_user_settings, strict, or_filters: list = [], limit: int = None, **args):
		"""How many records match the filters, for the desk's list views. Frappe calls this only on a
		user's behalf, and reaches it by routes that skip overrides/list_permissions.py, so the
		permission check is here. Bullwheel's own code counts with _count, which skips it."""
		require_list_permission(doctype)
		return cls._count(filters=filters, or_filters=or_filters)

	@classmethod
	def _count(cls, filters: list, or_filters: list = None) -> int:
		"""How many records match the filters, without a permission check."""
		query_clauses = []
		values = []

		# SELECT COUNT FROM
		query_clauses.append (f'SELECT COUNT(*) AS count FROM {cls.TABLE_NAME}')
		# JOIN
		if cls.JOIN_CONFIG is not None:
			query_clauses.append(cls._build_join_clause())
		# WHERE
		if filters or or_filters or cls.EXCLUDE_NULL_NAME:
			query_clauses.append(cls._build_where_clause(values=values, filters=filters, or_filters=or_filters))

		with MSSQLDatabase(get_default_ascend_database()) as db:
			records = db.sql(
				query=' '.join(query_clauses),
				values=values,
				as_dict=True
			)

		return records[0].get('count')
		  	
	# ─── Existence Check ───────────────────────────────────────────────────

	@classmethod
	def _record_exists(cls, name) -> bool:
		"""True when a record already matches `name` (or any alternate-name field, via the
		same widening _build_where_clause already applies to name filters). Read-only; used by
		callers that need to know whether Ascend already carries an identifier (e.g. a UPC)."""
		return cls._count(filters=[(None, 'name', '=', name)]) > 0

	# ─── Read-Only Guards ──────────────────────────────────────────────────
	# Bullwheel never writes to Ascend: Ascend runs backend validation on record creation
	# that Bullwheel cannot replicate. New records are staged as New Product documents and
	# imported into Ascend through an import sheet.

	def db_insert(self, *args, **kwargs):
		"""Refuse to insert: Ascend records are read-only in Bullwheel."""
		frappe.throw(
			f"{self.doctype} records are read-only in Bullwheel. Create a New Product and import it into Ascend.",
			frappe.PermissionError,
		)

	def db_update(self, *args, **kwargs):
		"""Refuse to update: Ascend records are read-only in Bullwheel."""
		frappe.throw(
			f"{self.doctype} records are read-only in Bullwheel. Make changes in Ascend.",
			frappe.PermissionError,
		)

	def delete(self, *args, **kwargs):
		frappe.throw(f"No! Bad user! Never delete {self.doctype} records!")