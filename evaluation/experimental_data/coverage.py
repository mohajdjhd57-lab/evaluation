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

from evaluation.experimental_data import clock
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
	_check_controller_rules(records, report)
	_check_tree_declaration_order(records, report)
	_check_master_uniqueness(records, report)
	_check_copied_links(records, report)
	_check_autoname_fields(records, report)
	_check_varchar_lengths(records, report)
	_check_personality_dates(records, report)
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
	("Daily Activities", "linked_target"),  # copied into Intel Report.linked_target
}

#: ``(doctype, field) -> doctype`` for a ``Data`` field whose value the *controller*
#: copies into a ``Link`` field of another document.  The value has to be a docname
#: there, so a human readable label is a defect even though Frappe stores it happily.
#:
#: ``after_submit_activity`` writes ``Daily Activities.linked_target`` straight into
#: ``Intel Report.linked_target`` (a Link to ``Target``).  "Ammunition Depot Alpha" is
#: that target's *name* field; its docname is a series value.  The insert therefore
#: failed on the bench with ``Could not find Linked Target: Ammunition Depot Alpha``.
COPIED_INTO_LINKS: dict[tuple[str, str], str] = {
	("Daily Activities", "linked_target"): "Target",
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


# ---------------------------------------------------------------------------
# Controller rules
# ---------------------------------------------------------------------------
#: tree DocTypes whose controller insists that a child sits in its parent's unit
SCOPED_TREES = {
	"Force Arrangement": ("evaluation_unit", "parent_force_arrangement"),
}

#: tree DocTypes whose controller auto-sets is_group on the parent
GROUP_TREES = {
	"Force Arrangement": ("is_group", "parent_force_arrangement"),
	"Enemy Order of Battle": ("is_group", "parent_enemy_ob"),
}

#: (doctype, start field, end field) pairs the controllers compare
ORDERED_RANGES = {
	"Operation Order": ("start_datetime", "end_datetime"),
	"Evaluation Score Card": ("period_from", "period_to"),
}


def _as_datetime(value):
	if value is None or value == "":
		return None
	if isinstance(value, datetime.datetime):
		return value
	if isinstance(value, datetime.date):
		return datetime.datetime(*value.timetuple()[:3])
	if isinstance(value, str):
		try:
			return datetime.datetime.fromisoformat(value)
		except ValueError:
			return None
	return None


def _check_controller_rules(records: dict[str, list[dict]], report: Report) -> None:
	"""Re-implement, offline, the cross-field rules the controllers enforce.

	Every bench run so far failed on a rule that only the *controller* knew about -
	``Sub-units must belong to the same Evaluation Unit as their parent`` is the
	first one data could have caught by itself. The rules below are the subset of
	``validate*()`` that depend on the dataset alone, so the same mistake fails here
	instead of on a site.
	"""
	for doctype, (unit_field, parent_field) in SCOPED_TREES.items():
		by_key = {record["_key"]: record for record in records.get(doctype, [])}
		for key, record in by_key.items():
			parent = by_key.get((record.get(parent_field) or "").lstrip("@"))
			if not parent:
				continue
			child_unit = record.get(unit_field)
			parent_unit = parent.get(unit_field)
			if parent_unit and child_unit != parent_unit:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						key,
						f"{unit_field} is {child_unit!r} but the parent {parent['_key']!r} is "
						f"{parent_unit!r} - the controller refuses that",
					)
				)

	for doctype, (group_field, parent_field) in GROUP_TREES.items():
		children: dict[str, int] = {}
		for record in records.get(doctype, []):
			parent = (record.get(parent_field) or "").lstrip("@")
			if parent:
				children[parent] = children.get(parent, 0) + 1
		for record in records.get(doctype, []):
			has_children = children.get(record["_key"], 0) > 0
			is_group = bool(record.get(group_field))
			if has_children and not is_group:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"has {children[record['_key']]} child row(s) but {group_field} is 0",
					)
				)
			elif is_group and not has_children:
				report.findings.append(
					Finding(
						WARNING, doctype, record["_key"], f"{group_field} is 1 but the node has no children"
					)
				)

	for doctype, (start_field, end_field) in ORDERED_RANGES.items():
		for record in records.get(doctype, []):
			start = _as_datetime(record.get(start_field))
			end = _as_datetime(record.get(end_field))
			if start and end and end < start:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"{end_field} {end} is earlier than {start_field} {start}",
					)
				)

	_check_operation_tasks(records, report)
	_check_operation_status(records, report)
	_check_coordinates(records, report)
	_check_score_card_subjects(records, report)
	_check_criteria_groups(records, report)
	_check_casualty_totals(records, report)


def _check_operation_tasks(records: dict[str, list[dict]], report: Report) -> None:
	for record in records.get("Operation Order", []):
		start = _as_datetime(record.get("start_datetime"))
		phases = [row.get("phase_name") for row in record.get("phases") or [] if row.get("phase_name")]
		if len(phases) != len(set(phases)):
			report.findings.append(
				Finding(ERROR, "Operation Order", record["_key"], "duplicate phase name in phases")
			)
		for row in record.get("tasks") or []:
			task_start = _as_datetime(row.get("start_datetime"))
			due = _as_datetime(row.get("due_datetime"))
			label = row.get("task_code") or row.get("task_name") or "task"
			if start and task_start and task_start < start:
				report.findings.append(
					Finding(ERROR, "Operation Order", record["_key"], f"{label} starts before the operation")
				)
			if task_start and due and due < task_start:
				report.findings.append(
					Finding(ERROR, "Operation Order", record["_key"], f"{label} is due before it starts")
				)


def _check_operation_status(records: dict[str, list[dict]], report: Report) -> None:
	for record in records.get("Operation Order", []):
		if record.get("status") == "Active" and not record.get("assigned_forces"):
			report.findings.append(
				Finding(
					ERROR,
					"Operation Order",
					record["_key"],
					"status is Active but assigned_forces is empty - the controller refuses that",
				)
			)


def _check_coordinates(records: dict[str, list[dict]], report: Report) -> None:
	"""Latitude/longitude ranges, on every DocType that carries a pair."""
	for doctype, rows in records.items():
		if doctype not in ("Force Arrangement", "Enemy Order of Battle", "Intel Report", "Geolocation"):
			continue
		for record in rows:
			latitude = record.get("latitude")
			longitude = record.get("longitude")
			try:
				if latitude not in (None, "") and not -90 <= float(latitude) <= 90:
					report.findings.append(
						Finding(ERROR, doctype, record["_key"], f"latitude {latitude} is out of range")
					)
				if longitude not in (None, "") and not -180 <= float(longitude) <= 180:
					report.findings.append(
						Finding(ERROR, doctype, record["_key"], f"longitude {longitude} is out of range")
					)
			except (TypeError, ValueError):
				report.findings.append(Finding(ERROR, doctype, record["_key"], "coordinates are not numbers"))


def _check_score_card_subjects(records: dict[str, list[dict]], report: Report) -> None:
	"""``subject_type`` and the subject link must agree, and only one may be set."""
	subject_fields = {
		"Personality": "personality",
		"Army Chief": "army_chief",
		"Force Arrangement": "force_arrangement",
	}
	for record in records.get("Evaluation Score Card", []):
		expected = subject_fields.get(record.get("subject_type"))
		if expected is None:
			continue
		if not record.get(expected):
			report.findings.append(
				Finding(
					ERROR,
					"Evaluation Score Card",
					record["_key"],
					f"subject_type is {record['subject_type']!r} but {expected} is empty",
				)
			)
		for other in subject_fields.values():
			if other != expected and record.get(other):
				report.findings.append(
					Finding(
						ERROR,
						"Evaluation Score Card",
						record["_key"],
						f"{other} is set but subject_type is {record['subject_type']!r}",
					)
				)


def _check_criteria_groups(records: dict[str, list[dict]], report: Report) -> None:
	criteria = {record["_key"]: record for record in records.get("Evaluation Criteria", [])}
	weights = {record["_key"]: record.get("weight") for record in criteria.values()}
	for record in records.get("Evaluation Criteria Group", []):
		lines = record.get("criteria_lines") or []
		if not lines:
			report.findings.append(
				Finding(ERROR, "Evaluation Criteria Group", record["_key"], "no criteria_lines")
			)
			continue
		seen = set()
		total = 0.0
		for row in lines:
			criterion = (row.get("criterion") or "").lstrip("@")
			if criterion in seen:
				report.findings.append(
					Finding(
						ERROR, "Evaluation Criteria Group", record["_key"], f"{criterion} is listed twice"
					)
				)
			seen.add(criterion)
			total += float(row.get("weight_override") or weights.get(criterion) or 0)
		if total <= 0:
			report.findings.append(
				Finding(
					ERROR,
					"Evaluation Criteria Group",
					record["_key"],
					"the total weight is not greater than zero",
				)
			)


def _check_casualty_totals(records: dict[str, list[dict]], report: Report) -> None:
	"""The controller recomputes the totals from the lines; a lying total is a defect."""
	for record in records.get("Casualty Report", []):
		kia = sum(
			int(row.get("count") or 0)
			for row in record.get("personnel_lines") or []
			if (row.get("casualty_type") or "") == "KIA"
		)
		wia = sum(
			int(row.get("count") or 0)
			for row in record.get("personnel_lines") or []
			if (row.get("casualty_type") or "") == "WIA"
		)
		for field_name, expected in (("total_kia", kia), ("total_wia", wia)):
			if (
				field_name in record
				and record[field_name] is not None
				and int(record[field_name]) != expected
			):
				report.findings.append(
					Finding(
						ERROR,
						"Casualty Report",
						record["_key"],
						f"{field_name} is {record[field_name]} but the personnel lines add up to {expected}",
					)
				)


def _check_tree_declaration_order(records: dict[str, list[dict]], report: Report) -> None:
	"""A tree node must be declared after its parent.

	Frappe's ``NestedSet.on_update`` calls ``update_nsm``, which loads the parent with
	``frappe.get_doc`` - so inserting a child whose parent does not exist yet raises
	``DoesNotExistError``. A self-reference is invisible to :func:`order`, which works
	on DocTypes, so the constraint has to be checked per row.
	"""
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		if not meta.is_tree:
			continue
		parent_field = meta.nsm_parent_field or "parent_" + meta.name.lower().replace(" ", "_")
		seen: set[str] = set()
		for record in rows:
			raw = record.get(parent_field) or ""
			parent = raw.lstrip("@")
			# a literal parent is a seeded row (a sub-category hanging off a core
			# category): it exists on the site before the dataset runs at all
			if parent and raw.startswith("@") and parent not in seen:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"declared before its parent {parent!r}: NestedSet.on_update needs the parent row to exist",
					)
				)
			seen.add(record["_key"])


#: ``frappe.database.database.VARCHAR_LEN`` - the column width every varchar-like
#: fieldtype gets unless the DocType sets ``length``.
VARCHAR_LIMIT = 140
VARCHAR_TYPES = frozenset(
	{"Data", "Link", "Dynamic Link", "Select", "Read Only", "Colour", "Color", "Icon", "Phone"}
)


def _check_varchar_lengths(records: dict[str, list[dict]], report: Report) -> None:
	"""``Document._validate_length`` truncates nothing - it raises ``CharacterLengthExceeded``.

	A 141-character ``Data`` value therefore fails on the bench, after the row before it
	was already written. MariaDB stores these as ``varchar(140)`` (or the field's own
	``length``), so the limit is known offline.
	"""
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		for record in rows:
			for label, value, limit in _varchar_values(meta, record):
				if len(str(value)) > limit:
					report.findings.append(
						Finding(
							ERROR,
							doctype,
							record["_key"],
							f"{label} is {len(str(value))} characters, the column holds {limit}",
						)
					)


def _varchar_values(meta, record: dict):
	"""Yield ``(label, value, column width)`` for the varchar-like values a record sets."""

	def width(definition) -> int:
		return definition.length or VARCHAR_LIMIT

	for definition in meta.fields:
		if definition.fieldtype not in VARCHAR_TYPES:
			continue
		value = record.get(definition.fieldname)
		if value:
			yield definition.fieldname, value, width(definition)

	for table_field, child_doctype in meta.child_tables().items():
		try:
			child_meta = meta_module.get_meta(child_doctype)
		except KeyError:
			continue
		for row in record.get(table_field) or ():
			for definition in child_meta.fields:
				if definition.fieldtype not in VARCHAR_TYPES:
					continue
				value = row.get(definition.fieldname)
				if value:
					yield f"{table_field}.{definition.fieldname}", value, width(definition)


def _check_autoname_fields(records: dict[str, list[dict]], report: Report) -> None:
	"""``autoname: "field:<name>"`` builds the docname from that field.

	Frappe refuses the insert when the value is missing, with a message that names the
	field's *label* - or "No Label" when its registry does not know the field at all.
	Either way the failure is decided by the declaration, so it belongs here.
	"""
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		if not (meta.autoname or "").startswith("field:"):
			continue
		source = meta.autoname.split(":", 1)[1]
		taken: dict[str, str] = {}
		for record in rows:
			value = record.get(source)
			if value is None or not str(value).strip():
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"{doctype} is named from {source!r}, which this record leaves empty",
					)
				)
				continue
			name = str(value).strip()
			other = taken.get(name)
			if other:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"{source} is {name!r}, the same docname as {other}: the insert would be a duplicate",
					)
				)
			else:
				taken[name] = record["_key"]


def _check_copied_links(records: dict[str, list[dict]], report: Report) -> None:
	"""A ``Data`` value that becomes a ``Link`` value has to be a docname."""
	owner = {record["_key"]: doctype for doctype, rows in records.items() for record in rows}
	for (doctype, field_name), target_doctype in COPIED_INTO_LINKS.items():
		for record in records.get(doctype, []):
			value = record.get(field_name)
			if not value:
				continue
			if not str(value).startswith("@"):
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"{field_name} is copied into a Link to {target_doctype}, so it must hold a "
						f'docname - use "@key", not the label {value!r}',
					)
				)
				continue
			referenced = str(value)[1:]
			actual = owner.get(referenced)
			if actual != target_doctype:
				report.findings.append(
					Finding(
						ERROR,
						doctype,
						record["_key"],
						f"{field_name} points at {referenced!r}, which is "
						f"{actual or 'no record'} - the link needs a {target_doctype}",
					)
				)


def _check_master_uniqueness(records: dict[str, list[dict]], report: Report) -> None:
	"""Rules that only make sense once the whole table is known.

	``Evaluation Unit.validate`` enforces both of these in the controller, and both
	fail *after* other rows were already written, so they have to fail offline:

	* only one unit may be the default - the controller silently resets the others,
	  which would mean the loader mutates a row it did not touch this run;
	* an abbreviation is normalised (upper-cased, trimmed to ten characters) and
	  then has to be unique.
	"""
	units = records.get("Evaluation Unit", [])
	defaults = [row["_key"] for row in units if row.get("is_default")]
	if len(defaults) > 1:
		report.findings.append(
			Finding(
				ERROR,
				"Evaluation Unit",
				defaults[1],
				f"more than one default unit ({', '.join(defaults)}): the controller keeps only the last one written",
			)
		)

	seen: dict[str, str] = {}
	for row in units:
		abbreviation = (row.get("abbreviation") or "").strip().upper()[:10]
		if not abbreviation:
			continue
		other = seen.get(abbreviation)
		if other:
			report.findings.append(
				Finding(
					ERROR,
					"Evaluation Unit",
					row["_key"],
					f"abbreviation {abbreviation!r} is already used by {other}",
				)
			)
		else:
			seen[abbreviation] = row["_key"]


def _check_personality_dates(records: dict[str, list[dict]], report: Report) -> None:
	"""``Personality.validate`` refuses a date of birth in the future."""
	today = clock.today().isoformat()
	for row in records.get("Personality", []):
		born = row.get("date_of_birth")
		if not born:
			continue
		if str(born)[:10] > today:
			report.findings.append(
				Finding(ERROR, "Personality", row["_key"], f"date_of_birth {born} is in the future")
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
