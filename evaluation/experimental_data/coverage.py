# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Static checks for the sample dataset.

The dataset in :mod:`evaluation.experimental_data.dataset` is *declarative*, which is
what makes it possible to prove that it is complete **without a bench**: every
rule below reads the declaration and the DocType JSON only.

What the checker answers
------------------------
* does every DocType of the app get records?
* is every required field filled, and every field name real?
* is every option of every Select field exercised at least once?
* does every child table get rows, in more than one shape?
* are the trees actually trees (roots with children, at least two levels)?
* does every Link value resolve - either to another sample record or to a name
  that the bootstrap data seeds?
* can every record be found again (idempotency), so the loader can be re-run?
* are the workflow actions legal from the state the record is in?
* do the submittable DocTypes cover draft, submitted and cancelled?

Usage::

	python3 scripts/experimental_data_report.py            # human table, exit 1 on errors
	python3 scripts/experimental_data_report.py --json     # machine readable
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field

from evaluation.experimental_data import meta as meta_module
from evaluation.experimental_data.meta import Meta, derive_match

ERROR = "error"
WARNING = "warning"

#: (doctype, field) pairs whose controller rejects a future value.  The checker
#: mirrors the controllers instead of guessing: a passport expiry or a planned
#: operation start *should* lie in the future.
FUTURE_FORBIDDEN = {
	("Daily Activities", "start_of_event"),
	("Daily Activities", "date"),
	("Intel Report", "report_datetime"),
	("Casualty Report", "report_datetime"),
	("Situation Report", "report_datetime"),
	("Threat Assessment", "assessment_date"),
	("Force Arrangement", "date"),
	("Enemy Order of Battle", "last_observed"),
	("Personality", "date_of_birth"),
	("Army Chief", "date_of_birth"),
	("Geolocation", "date"),
	("Data Review Queue", "created_on"),
	("Data Change Log", "timestamp"),
	("Operation Task", "start_datetime"),
}

#: ``naming_series`` is a Select of series prefixes - the dataset only uses the
#: first one, and exercising every prefix would create documents nobody asked for
NO_OPTION_REQUIREMENT = {"naming_series"}

#: fields a controller or hook fills in, so the dataset may leave them out
AUTO_FILLED = {
	"Data Review Queue": {"final_value", "decided_by", "decided_on", "created_on"},
	"Combat Power Weight": set(),
	"Evaluation Score Card": {"total_score", "rank"},
	"Evaluation Criteria Group": {"group_name"},
	"Personality": {
		"personality_name",
		"personality",
		"normalized_name",
		"personality_number",
		"employee_name",
	},
	"Army Chief": {"employee_name", "employee"},
	"Target": {"priority_score", "priority_range", "workflow_state", "amended_from"},
	"Daily Activities": {"today"},
	"Force Arrangement": {"combat_power_index", "is_group", "evaluation_unit"},
	"Insufficiently Named": set(),
}

#: fieldtypes whose value is never a document reference or a free choice
PLAIN_TYPES = {
	"Data",
	"Small Text",
	"Text",
	"Text Editor",
	"Long Text",
	"Code",
	"JSON",
	"HTML",
	"Markdown Editor",
	"Int",
	"Float",
	"Currency",
	"Percent",
	"Check",
	"Date",
	"Datetime",
	"Time",
	"Duration",
	"Rating",
	"Color",
	"Attach",
	"Attach Image",
	"Geolocation",
	"Signature",
	"Barcode",
	"Password",
	"Icon",
	"Phone",
	"Read Only",
}


@dataclass(frozen=True)
class Finding:
	"""One problem the checker found."""

	severity: str
	doctype: str
	record: str
	message: str

	def __str__(self) -> str:
		where = self.doctype if not self.record else f"{self.doctype} [{self.record}]"
		return f"{self.severity}: {where}: {self.message}"


@dataclass
class Report:
	"""Everything the checker knows about the dataset."""

	records: dict[str, list[dict]]
	findings: list[Finding] = field(default_factory=list)
	counts: dict[str, int] = field(default_factory=dict)
	child_counts: dict[str, int] = field(default_factory=dict)

	@property
	def errors(self) -> list[Finding]:
		return [finding for finding in self.findings if finding.severity == ERROR]

	@property
	def warnings(self) -> list[Finding]:
		return [finding for finding in self.findings if finding.severity == WARNING]

	@property
	def ok(self) -> bool:
		return not self.errors

	@property
	def total(self) -> int:
		return sum(self.counts.values())

	@property
	def child_total(self) -> int:
		return sum(self.child_counts.values())

	def as_dict(self) -> dict:
		return {
			"ok": self.ok,
			"documents": self.total,
			"child_rows": self.child_total,
			"doctypes_covered": len(self.counts),
			"counts": dict(sorted(self.counts.items())),
			"child_counts": dict(sorted(self.child_counts.items())),
			"errors": [str(finding) for finding in self.errors],
			"warnings": [str(finding) for finding in self.warnings],
		}

	def table(self) -> str:
		width = max((len(name) for name in self.counts), default=10)
		lines = [f"{'DocType'.ljust(width)}  records"]
		for name, count in sorted(self.counts.items()):
			lines.append(f"{name.ljust(width)}  {count}")
		lines.append("")
		lines.append(
			f"{len(self.counts)} parent DocTypes, {self.total} documents, {self.child_total} child rows"
		)
		if self.child_counts:
			lines.append("")
			lines.append("child tables:")
			cwidth = max(len(name) for name in self.child_counts)
			for name, count in sorted(self.child_counts.items()):
				lines.append(f"  {name.ljust(cwidth)}  {count}")
		return "\n".join(lines)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def check(records: dict[str, list[dict]]) -> Report:
	"""Run every static check and return the report."""
	report = Report(records=records)
	all_meta = meta_module.all_meta()

	for doctype, rows in records.items():
		meta = all_meta.get(doctype)
		if meta is None:
			report.findings.append(Finding(ERROR, doctype, "", "unknown DocType"))
			continue
		if meta.istable:
			report.findings.append(
				Finding(
					ERROR, doctype, "", "child table declared at the top level - nest it under its parent"
				)
			)
			continue
		if meta.issingle:
			report.findings.append(Finding(WARNING, doctype, "", "singles are not part of the dataset"))
			continue
		report.counts[doctype] = len(rows)

	keys = _key_index(records, report)
	known = _known_docnames(records)
	_check_coverage(records, report)
	for doctype, rows in records.items():
		meta = all_meta.get(doctype)
		if meta is None or meta.istable:
			continue
		_check_records(meta, rows, report, keys, known)
	_check_matches(records, report)
	_check_sequences(records, report)
	_check_option_usage(records, report)
	_check_criteria_subjects(records, report)
	_check_child_coverage(records, report)
	_check_states(records, report)
	_check_trees(records, report, keys)
	return report


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------
def _key_index(records: dict[str, list[dict]], report: Report) -> dict[str, str]:
	"""``symbolic key -> doctype`` for every ``@reference`` in the dataset."""
	index: dict[str, str] = {}
	for doctype, rows in records.items():
		for position, record in enumerate(rows):
			key = record.get("_key")
			label = key or f"{doctype}#{position}"
			if not key:
				report.findings.append(Finding(ERROR, doctype, label, "record has no _key"))
				continue
			if key in index:
				report.findings.append(
					Finding(ERROR, doctype, label, f"_key {key!r} is used by {index[key]} as well")
				)
				continue
			index[key] = doctype
	return index


def _seeded_doctypes() -> set[str]:
	"""DocTypes `seed_reference_data` fills - the dataset may lean on them."""
	from evaluation.setup_data import BOOTSTRAP_DOCS

	return {name for name, rows in BOOTSTRAP_DOCS.items() if rows}


def covered_doctypes(records: dict[str, list[dict]] | None = None) -> set[str]:
	"""DocTypes that end up with data: sample records or seeded reference rows."""
	records = {} if records is None else records
	return {name for name, rows in records.items() if rows} | _seeded_doctypes()


def _check_coverage(records: dict[str, list[dict]], report: Report) -> None:
	"""Every parent DocType needs documents - from the dataset or from the seed."""
	seeded = _seeded_doctypes()
	for name in meta_module.parent_doctypes():
		if records.get(name) or name in seeded:
			continue
		report.findings.append(Finding(ERROR, name, "", "no sample records and nothing seeds it"))


def _check_records(
	meta: Meta, rows: list[dict], report: Report, keys: dict[str, str], known: dict[str, set[str]]
) -> None:
	for position, record in enumerate(rows):
		label = record.get("_key") or f"#{position}"
		_check_fields(meta, record, report, label)
		_check_values(meta, record, report, label, keys, known)
		_check_selects(meta, record, report, label)
		_check_value_shapes(meta, record, report, label)
		_check_children(meta, record, report, label, keys, known)


def _check_fields(meta: Meta, record: dict, report: Report, label: str) -> None:
	allowed = set(meta.fieldnames)
	auto = AUTO_FILLED.get(meta.name, set())
	for name, value in record.items():
		if name.startswith("_"):
			continue
		if name not in allowed:
			report.findings.append(
				Finding(ERROR, meta.name, label, f"field {name!r} does not exist on this DocType")
			)
			continue
		if value in (None, "", [], {}) and meta.get(name) and meta.get(name).required:
			report.findings.append(Finding(ERROR, meta.name, label, f"required field {name!r} is empty"))
	for fieldname in meta.required_fields():
		if fieldname in record or fieldname in auto:
			continue
		field = meta.get(fieldname)
		if field is not None and field.default not in (None, ""):
			continue
		if field is not None and field.read_only:
			continue
		report.findings.append(Finding(ERROR, meta.name, label, f"required field {fieldname!r} is missing"))


def _check_values(
	meta: Meta,
	record: dict,
	report: Report,
	label: str,
	keys: dict[str, str],
	known: dict[str, set[str]],
) -> None:
	for name, value in record.items():
		if name.startswith("_"):
			continue
		spec = meta.get(name)
		if spec is None:
			continue
		if (meta.name, name) in FUTURE_FORBIDDEN and isinstance(value, datetime.date | datetime.datetime):
			moment = (
				value if isinstance(value, datetime.datetime) else datetime.datetime(*value.timetuple()[:3])
			)
			if moment > datetime.datetime.now() + datetime.timedelta(minutes=5):
				report.findings.append(
					Finding(
						ERROR,
						meta.name,
						label,
						f"{name} is in the future ({value}) - the controller rejects that",
					)
				)
		if not spec.is_link or not isinstance(value, str):
			continue
		if value.startswith("@"):
			target_doctype = keys.get(value[1:])
			if target_doctype is None:
				report.findings.append(
					Finding(ERROR, meta.name, label, f"{name} points at unknown sample key {value!r}")
				)
			elif spec.fieldtype == "Link" and spec.options and spec.options != target_doctype:
				report.findings.append(
					Finding(
						ERROR,
						meta.name,
						label,
						f"{name} expects a {spec.options} but {value!r} is a {target_doctype}",
					)
				)
			continue
		expected = known.get(spec.options or "", set())
		if expected and value not in expected:
			report.findings.append(
				Finding(
					ERROR,
					meta.name,
					label,
					f"{name} = {value!r} names no {spec.options} that will exist "
					f'({", ".join(sorted(expected)[:4])}, ...) - use "@key" for a sample record',
				)
			)


def _known_docnames(records: dict[str, list[dict]]) -> dict[str, set[str]]:
	"""Per DocType, the docnames a literal link may name.

	Two sources: the bootstrap rows (``Military Rank`` = ``Colonel``) and the sample
	records whose docname is fixed by a ``field:`` autoname (``Gender`` = ``Male``).
	A DocType named by ``naming_series`` is deliberately absent: its names come from
	a database counter, so a literal that claims one cannot be checked - and would
	almost certainly be a typo. Such references belong in ``"@key"`` form.
	"""
	known: dict[str, set[str]] = {}
	all_meta = meta_module.all_meta()
	for doctype in records:
		meta = all_meta.get(doctype)
		if meta is None or not meta.autoname.startswith("field:"):
			continue
		fieldname = meta.autoname.split(":", 1)[1]
		names = {
			record[fieldname]
			for record in records[doctype]
			if isinstance(record.get(fieldname), str) and record[fieldname]
		}
		if names:
			known[doctype] = names

	seeded_types = _seeded_doctypes()
	for doctype in seeded_types:
		names = _seeded_names(doctype, "Link")
		if names:
			known.setdefault(doctype, set()).update(names)
	return known


def _seeded_names(doctype: str, fieldtype: str) -> set[str]:
	"""Names the bootstrap data creates for ``doctype`` (empty when unknown)."""
	if fieldtype != "Link" or not doctype:
		return set()
	from evaluation.setup_data import BOOTSTRAP_DOCS

	rows = BOOTSTRAP_DOCS.get(doctype)
	if not rows:
		return set()
	names: set[str] = set()
	for row in rows:
		autoname = row.get("name")
		if autoname:
			names.add(autoname)
		meta = meta_module.all_meta().get(doctype)
		if meta and meta.autoname.startswith("field:"):
			fieldname = meta.autoname.split(":", 1)[1]
			if row.get(fieldname):
				names.add(row[fieldname])
	return names


def _check_selects(meta: Meta, record: dict, report: Report, label: str) -> None:
	for name, value in record.items():
		if name.startswith("_"):
			continue
		spec = meta.get(name)
		if spec is None or spec.fieldtype != "Select":
			continue
		options = spec.select_options()
		if not options:
			continue
		values = value if isinstance(value, list) else [value]
		for option in values:
			if option and str(option) not in options:
				report.findings.append(
					Finding(
						ERROR, meta.name, label, f"{name} = {option!r} is not one of {', '.join(options)}"
					)
				)


#: ``(doctype, field)`` pairs that hold a *docname* in a plain ``Data`` field on
#: purpose: the second half of a hand-rolled dynamic reference
DYNAMIC_REFERENCE_FIELDS = {
	("Data Change Log", "source_name"),  # paired with source_doctype
}

#: field types whose column holds serialised JSON, so a dict is accepted by Frappe
#: (``Document.get_valid_dict`` runs ``json.dumps`` for ``JSON`` and nothing else)
JSON_FIELDS = {"JSON"}


def _check_value_shapes(meta: Meta, record: dict, report: Report, label: str) -> None:
	"""A dict may only go into a ``JSON`` field; a list only into a table.

	Frappe serialises dicts for ``JSON`` alone, and throws ``Value for X cannot be a
	list`` for anything that is not a table. A ``Geolocation`` field - a data-like
	column holding GeoJSON - therefore needs a JSON *string*: pass it a dict and the
	value reaches the driver, which answers ``TypeError: dict can not be used as
	parameter``. That happened once in the first bench run of this dataset.
	"""
	for name, value in record.items():
		if name.startswith("_"):
			continue
		spec = meta.get(name)
		if spec is None:
			continue
		if (
			isinstance(value, str)
			and value.startswith("@")
			and not spec.is_link
			and (meta.name, name) not in DYNAMIC_REFERENCE_FIELDS
		):
			report.findings.append(
				Finding(
					ERROR,
					meta.name,
					label,
					f"{name} is a {spec.fieldtype} field, not a link: a '@key' reference here "
					"would store a docname where the field expects a value",
				)
			)
		if isinstance(value, dict) and spec.fieldtype not in JSON_FIELDS:
			report.findings.append(
				Finding(
					ERROR,
					meta.name,
					label,
					f"{name} is a {spec.fieldtype} field, not JSON: store the value as a JSON string",
				)
			)
		elif isinstance(value, (list, tuple)) and not spec.is_table and spec.fieldtype != "Table MultiSelect":
			report.findings.append(
				Finding(
					ERROR,
					meta.name,
					label,
					f"{name} is a {spec.fieldtype} field, not a table: Frappe rejects a list value",
				)
			)


def _check_children(
	meta: Meta, record: dict, report: Report, label: str, keys: dict[str, str], known: dict[str, set[str]]
) -> None:
	for fieldname, child in meta.child_tables().items():
		rows = list(record.get(fieldname) or []) + list((record.get("_append") or {}).get(fieldname) or [])
		if not rows:
			continue
		if not isinstance(rows, list | tuple):
			report.findings.append(
				Finding(
					ERROR, meta.name, label, f"{fieldname} must be a list of rows, got {type(rows).__name__}"
				)
			)
			continue
		child_meta = meta_module.all_meta().get(child)
		if child_meta is None:
			report.findings.append(
				Finding(ERROR, meta.name, label, f"{fieldname} -> unknown child {child!r}")
			)
			continue
		for position, row in enumerate(rows):
			if not isinstance(row, dict):
				report.findings.append(
					Finding(ERROR, meta.name, label, f"{fieldname}[{position}] is not a dict")
				)
				continue
			row_label = f"{label}:{fieldname}[{position}]"
			for name, value in row.items():
				if name.startswith("_"):
					continue
				if name not in child_meta.fieldnames:
					report.findings.append(
						Finding(ERROR, child, row_label, f"field {name!r} does not exist on this child table")
					)
					continue
				_check_child_value(child_meta, name, value, report, row_label, keys, known)
			for fieldname_required in child_meta.required_fields():
				spec = child_meta.get(fieldname_required)
				if fieldname_required in row or (spec and spec.default not in (None, "")):
					continue
				report.findings.append(
					Finding(ERROR, child, row_label, f"required field {fieldname_required!r} is missing")
				)


def _check_child_value(
	child_meta: Meta,
	name: str,
	value,
	report: Report,
	row_label: str,
	keys: dict[str, str],
	known: dict[str, set[str]],
) -> None:
	"""Child rows get the same link and Select scrutiny as their parent."""
	spec = child_meta.get(name)
	if spec is None:
		return
	if spec.fieldtype == "Select":
		options = spec.select_options()
		for option in value if isinstance(value, list) else [value]:
			if options and option and str(option) not in options:
				report.findings.append(
					Finding(
						ERROR,
						child_meta.name,
						row_label,
						f"{name} = {option!r} is not one of {', '.join(options)}",
					)
				)
		return
	if not spec.is_link or not isinstance(value, str):
		return
	if not value.startswith("@"):
		# a literal in a child row is checked against the same list as a parent field:
		# most child links point at the seeded reference tables
		expected = known.get(spec.options or "", set())
		if expected and value not in expected:
			report.findings.append(
				Finding(
					ERROR,
					child_meta.name,
					row_label,
					f"{name} = {value!r} names no {spec.options} that will exist "
					f'({", ".join(sorted(expected)[:4])}, ...) - use "@key" for a sample record',
				)
			)
		return
	target_doctype = keys.get(value[1:])
	if target_doctype is None:
		report.findings.append(
			Finding(ERROR, child_meta.name, row_label, f"{name} points at unknown sample key {value!r}")
		)
	elif spec.fieldtype == "Link" and spec.options and spec.options != target_doctype:
		report.findings.append(
			Finding(
				ERROR,
				child_meta.name,
				row_label,
				f"{name} expects a {spec.options} but {value!r} is a {target_doctype}",
			)
		)


def _check_sequences(records: dict[str, list[dict]], report: Report) -> None:
	"""Ordering rules the controllers enforce, checked before the bench does."""
	for record in records.get("Operation Order") or []:
		start, end = record.get("start_datetime"), record.get("end_datetime")
		label = record.get("_key", "")
		if start and end and end < start:
			report.findings.append(
				Finding(ERROR, "Operation Order", label, "end_datetime is before start_datetime")
			)
		for row in record.get("tasks") or []:
			task_start, task_due = row.get("start_datetime"), row.get("due_datetime")
			if start and task_start and task_start < start:
				report.findings.append(
					Finding(
						ERROR,
						"Operation Order",
						label,
						f"task {row.get('task_code')} starts before the operation",
					)
				)
			if task_start and task_due and task_due < task_start:
				report.findings.append(
					Finding(
						ERROR,
						"Operation Order",
						label,
						f"task {row.get('task_code')} is due before it starts",
					)
				)
		if record.get("status") == "Active" and not record.get("assigned_forces"):
			report.findings.append(
				Finding(ERROR, "Operation Order", label, "an active operation needs assigned_forces")
			)
	for record in records.get("Evaluation Score Card") or []:
		start, end = record.get("period_from"), record.get("period_to")
		if start and end and end < start:
			report.findings.append(
				Finding(
					ERROR, "Evaluation Score Card", record.get("_key", ""), "period_to is before period_from"
				)
			)


def _check_matches(records: dict[str, list[dict]], report: Report) -> None:
	"""Every record must be findable again, and no two may share a key."""
	known_keys = {record.get("_key"): doctype for doctype, rows in records.items() for record in rows}
	seen: dict[tuple[str, str], str] = {}
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		for record in rows:
			match = derive_match(meta, record)
			if not match:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record.get("_key", ""),
						"cannot be recognised on a re-run: add a unique field, a name, or an explicit _match",
					)
				)
				continue
			_check_match_fields(meta, record, match, report, known_keys)
			fingerprint = (doctype, repr(sorted(match.items())))
			if fingerprint in seen:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record.get("_key", ""),
						f"same business key as {seen[fingerprint]}: {match} - the second would be skipped",
					)
				)
			seen[fingerprint] = record.get("_key", "")


def _check_match_fields(
	meta: Meta, record: dict, match: dict, report: Report, known_keys: dict[str, str]
) -> None:
	"""A business key must be made of real fields and real references."""
	label = record.get("_key", "")
	for fieldname, value in match.items():
		if fieldname not in meta.fieldnames:
			report.findings.append(
				Finding(ERROR, meta.name, label, f"_match uses field {fieldname!r}, which does not exist")
			)
			continue
		if not isinstance(value, str) or not value.startswith("@"):
			continue
		target = known_keys.get(value[1:])
		if target is None:
			report.findings.append(
				Finding(ERROR, meta.name, label, f"_match references unknown sample key {value!r}")
			)
		elif target == meta.name:
			report.findings.append(
				Finding(ERROR, meta.name, label, f"_match references itself through {value!r}")
			)


def _check_criteria_subjects(records: dict[str, list[dict]], report: Report) -> None:
	"""Criteria, groups and score cards must agree on who they are about.

	``EvaluationCriteriaGroup.validate`` compares each line's criterion against the
	group's ``applies_to``, and ``apply_group_to_card`` compares the group against
	the card - both checks are cheap to make here instead of on a bench.
	"""
	criteria = {
		record["_key"]: record for record in records.get("Evaluation Criteria") or [] if record.get("_key")
	}
	groups = {record["_key"]: record for record in records.get("Evaluation Criteria Group") or []}

	for group_key, group in groups.items():
		for row in group.get("criteria_lines") or []:
			criterion_key = str(row.get("criterion") or "").lstrip("@")
			criterion = criteria.get(criterion_key)
			if criterion is None:
				continue
			if criterion.get("applies_to") != group.get("applies_to"):
				report.findings.append(
					Finding(
						ERROR,
						"Evaluation Criteria Group",
						group_key,
						f"criterion {criterion_key} applies to {criterion.get('applies_to')}, "
						f"but the group applies to {group.get('applies_to')}",
					)
				)

	for record in records.get("Evaluation Score Card") or []:
		group_key = str(record.get("criteria_group") or "").lstrip("@")
		group = groups.get(group_key)
		if group and group.get("applies_to") != record.get("subject_type"):
			report.findings.append(
				Finding(
					ERROR,
					"Evaluation Score Card",
					record.get("_key", ""),
					f"group {group_key} applies to {group.get('applies_to')}, "
					f"but the card is about a {record.get('subject_type')}",
				)
			)


def _check_option_usage(records: dict[str, list[dict]], report: Report) -> None:
	"""Every option of every Select field must appear at least once.

	A dropdown nobody ever selects is a code path nobody ever runs.
	"""
	# parent DocTypes own their rows, child tables inherit them from a parent -
	# both have Selects that need exercising
	checked = set(records)
	for parent in list(records):
		try:
			checked |= set(meta_module.get_meta(parent).child_tables().values())
		except KeyError:
			continue

	for doctype in sorted(checked):
		rows = records.get(doctype, [])
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		for fieldname, options in meta.select_fields().items():
			if fieldname in NO_OPTION_REQUIREMENT or len(options) < 2:
				continue
			if fieldname in AUTO_FILLED.get(doctype, set()):
				# the controller derives this value; the dataset never writes it
				continue
			used = _values_used(meta, rows, fieldname, records)
			missing = [option for option in options if option not in used]
			if missing:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						"",
						f"{fieldname}: {len(missing)} of {len(options)} option(s) never used ({', '.join(missing)})",
					)
				)


def _values_used(meta: Meta, rows: list[dict], fieldname: str, records: dict[str, list[dict]]) -> set[str]:
	"""Values a field takes across the dataset, including child rows of parents."""
	used = {str(row.get(fieldname)) for row in rows if row.get(fieldname) not in (None, "", [])}
	# a child table's Selects are counted through its parents and through any
	# doctype that embeds it (only the parents declare rows)
	for parent, parent_rows in records.items():
		try:
			parent_meta = meta_module.get_meta(parent)
		except KeyError:
			continue
		if meta.name not in parent_meta.child_tables().values():
			continue
		for parent_row in parent_rows:
			for table_field, child in parent_meta.child_tables().items():
				if child != meta.name:
					continue
				for child_row in list(parent_row.get(table_field) or []) + list(
					(parent_row.get("_append") or {}).get(table_field) or []
				):
					if child_row.get(fieldname) not in (None, ""):
						used.add(str(child_row[fieldname]))
	return used


def _check_child_coverage(records: dict[str, list[dict]], report: Report) -> None:
	totals: dict[str, int] = {}
	rows_per_parent: dict[str, int] = {}
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		for fieldname, child in meta.child_tables().items():
			for record in rows:
				child_rows = list(record.get(fieldname) or []) + list(
					(record.get("_append") or {}).get(fieldname) or []
				)
				totals[child] = totals.get(child, 0) + len(child_rows)
				if len(child_rows) >= 2:
					rows_per_parent[child] = rows_per_parent.get(child, 0) + 1
	report.child_counts = totals

	for child in meta_module.child_doctypes():
		if not totals.get(child):
			report.findings.append(Finding(ERROR, child, "", "no child rows anywhere in the dataset"))
		elif not rows_per_parent.get(child):
			report.findings.append(
				Finding(WARNING, child, "", "every parent carries at most one row - no multi-row coverage")
			)


def _check_states(records: dict[str, list[dict]], report: Report) -> None:
	"""Submittable DocTypes need drafts, submitted documents and a cancellation."""
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		if not meta.is_submittable:
			continue
		seen = {_final_docstatus(doctype, record, report) for record in rows}
		if 0 not in seen:
			report.findings.append(Finding(WARNING, doctype, "", "no draft - the edit path stays untested"))
		if 1 not in seen:
			report.findings.append(Finding(ERROR, doctype, "", "no submitted document"))
		if 2 not in seen:
			report.findings.append(
				Finding(WARNING, doctype, "", "no cancelled document - on_cancel is only covered elsewhere")
			)


def _final_docstatus(doctype: str, record: dict, report: Report) -> int:
	"""The docstatus a record ends in, replaying its ``_actions``."""
	state = record.get("_state") or "Draft"
	actions = record.get("_actions") or ()
	if not actions:
		return int(record.get("_docstatus") or 0)

	workflow = _workflow_for(doctype)
	if workflow is None:
		report.findings.append(Finding(ERROR, doctype, record.get("_key", ""), f"no workflow for {doctype}"))
		return 0

	transitions = {(row["state"], row["action"]): row["next_state"] for row in workflow["transitions"]}
	for action in actions:
		key = (state, action)
		if key not in transitions:
			report.findings.append(
				Finding(
					ERROR,
					doctype,
					record.get("_key", ""),
					f"action {action!r} is not allowed from state {state!r}",
				)
			)
			return 0
		state = transitions[key]
	doc_status = {row["state"]: int(row["doc_status"]) for row in workflow["states"]}
	return doc_status.get(state, 0)


def _workflow_for(doctype: str) -> dict | None:
	from evaluation.setup_data import WORKFLOWS

	for workflow in WORKFLOWS:
		if workflow["document_type"] == doctype:
			return workflow
	return None


def _check_trees(records: dict[str, list[dict]], report: Report, keys: dict[str, str]) -> None:
	"""Every tree DocType needs at least one record hanging off a parent.

	A tree may hang off records that already exist on site - Target Category adds
	its sub-categories under the seeded groups - so one level below the dataset
	is enough; what must never happen is a flat tree.
	"""
	for doctype in meta_module.tree_doctypes():
		meta = meta_module.get_meta(doctype)
		parent_field = meta.nsm_parent_field or f"parent_{frappe_scrub(doctype)}"
		rows = records.get(doctype) or []
		if not any(row.get(parent_field) for row in rows):
			report.findings.append(
				Finding(ERROR, doctype, "", f"no record sets {parent_field} - the tree has one level")
			)


def frappe_scrub(value: str) -> str:
	"""``frappe.scrub`` without importing frappe (lower + underscores)."""
	return value.strip().lower().replace(" ", "_").replace("-", "_")


# ---------------------------------------------------------------------------
# Dataset helpers shared with the loader
# ---------------------------------------------------------------------------
def iter_child_rows(records: dict[str, list[dict]]):
	"""Yield ``(parent doctype, parent record, child doctype, child row)``."""
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		tables = meta.child_tables()
		for record in rows:
			for fieldname, child in tables.items():
				for row in record.get(fieldname) or []:
					yield doctype, record, child, row


def field_report(records: dict[str, list[dict]]) -> dict[str, dict]:
	"""Per DocType: how many fields are used, and which ones never are."""
	out: dict[str, dict] = {}
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		used = set()
		for record in rows:
			for name, value in record.items():
				if name.startswith("_"):
					continue
				if value not in (None, "", [], ()):
					used.add(name)
		skipped = AUTO_FILLED.get(meta.name, set())
		never = [
			field.fieldname
			for field in meta.fields
			if field.fieldname not in used
			and field.fieldname not in skipped
			and not field.read_only
			and not field.required
		]
		out[doctype] = {
			"used": len(used),
			"fields": len(meta.fields),
			"never_used": never,
		}
	return out


__all__ = ["ERROR", "WARNING", "Finding", "Report", "check", "field_report", "iter_child_rows"]
