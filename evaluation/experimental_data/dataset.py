# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The sample dataset: every document, declared as data.

The declarations live in sibling modules by domain and are merged here, so this
file owns only the two things that are *about the whole set*:

* :data:`RECORDS` - ``{doctype: [record, ...]}``
* :func:`order` - the insertion order, derived from the links themselves

Record anatomy
--------------
```python
{
    "_key": "tgt_ammo_depot",          # symbolic id, unique across the dataset
    "target_name": "Ammunition Depot Alpha",
    "target_category": "Fire Support",  # a literal name: seeded or already on site
    "intel_source": "@intel_patrol_04", # "@" prefix: another sample record
    "carver_lines": [{"criterion": "Criticality", "score": 5}],  # child rows inline
    "_actions": ["Validate", "Approve"],  # workflow transitions, applied in order
    "_docstatus": 1,                      # or insert + submit (+ cancel for 2)
    "_match": {"target_name": "..."},     # how to find it again (idempotency)
}
```

``_match`` is only needed when the record cannot be recognised from its own
unique/required fields - :func:`evaluation.experimental_data.meta.derive_match` works
it out otherwise, and the coverage checker proves no two records collide.
"""

from __future__ import annotations

from evaluation.experimental_data import meta as meta_module
from evaluation.experimental_data.records_battlefield import BATTLEFIELD
from evaluation.experimental_data.records_masters import MASTERS
from evaluation.experimental_data.records_operations import OPERATIONS
from evaluation.experimental_data.records_recon import RECON
from evaluation.experimental_data.records_scoring import SCORING
from evaluation.experimental_data.records_targeting import TARGETING

RECORDS: dict[str, list[dict]] = {
	**MASTERS,
	**BATTLEFIELD,
	**TARGETING,
	**RECON,
	**OPERATIONS,
	**SCORING,
}

#: Deferred links that a DocType hook writes on submit: the declaration must not
#: set them, but drafts still need them patched in the second pass.
HOOK_FILLED = {
	("Daily Activities", "auto_intel_report"),
}

#: Links filled in a second pass, after every document exists.
#:
#: Two documents that point at each other cannot both be inserted first: one of
#: the links has to be a back-reference.  These are them - the loader patches
#: the field once the target exists (see ``loader.apply_patches``).
DEFERRED_LINKS: frozenset[tuple[str, str]] = frozenset(
	{
		("Force Arrangement", "army_chief"),
		("Geolocation", "source_activity"),
		("Intel Report", "linked_target"),
		("Target", "operation_order"),
		("Target", "amended_from"),
		("Daily Activities", "situation_report"),
		("Daily Activities", "auto_intel_report"),
		("Data Review Queue", "review_decision"),
		("Data Change Log", "source_activity"),
		("Entity Match Candidate", "matched_name"),
	}
)


def _link_dependencies(
	doctype: str, rows: list[dict], available: set[str], owners: dict[str, str]
) -> set[str]:
	"""DocTypes that must exist before ``doctype`` can be inserted.

	Every ``"@key"`` is a dependency, whatever the field type: the loader resolves
	them in *all* declared fields, so a Data field holding a document name (``Data
	Change Log.source_name``) constrains the order exactly like a Link does. Deriving
	the order from Link fields alone is what let ``Data Change Log`` be inserted
	before the ``Data Review Queue`` rows it names.
	"""
	try:
		meta = meta_module.get_meta(doctype)
	except KeyError:  # pragma: no cover - the checker reports unknown doctypes
		return set()
	dependencies: set[str] = set()

	def scan(fields, values, owner: str) -> None:
		for field in fields:
			if field.fieldname.startswith("_"):
				continue
			if (owner, field.fieldname) in DEFERRED_LINKS:
				continue
			value = values.get(field.fieldname)
			if field.is_table and field.options:
				child_meta = meta_module.all_meta().get(field.options)
				for child_row in value or ():
					if child_meta and isinstance(child_row, dict):
						scan(child_meta.fields, child_row, field.options)
			elif _uses_reference(value):
				target = owners.get(value[1:])
				if target:
					dependencies.add(target)

	for record in rows:
		scan(meta.fields, record, doctype)

	dependencies.discard(doctype)
	return {name for name in dependencies if name in available}


def _uses_reference(value) -> bool:
	"""True when a link value points at another *sample* record."""
	return isinstance(value, str) and value.startswith("@")


def dependency_graph(records: dict[str, list[dict]] | None = None) -> dict[str, set[str]]:
	records = records if records is not None else RECORDS
	available = set(records)
	owners = {record["_key"]: doctype for doctype, rows in records.items() for record in rows}
	return {
		doctype: _link_dependencies(doctype, rows, available, owners) for doctype, rows in records.items()
	}


def order(records: dict[str, list[dict]] | None = None) -> list[str]:
	"""Insertion order: a stable topological sort of the link graph.

	Raises ``ValueError`` naming the cycle when the declarations contain one -
	which means a back-reference is missing from :data:`DEFERRED_LINKS`.
	"""
	records = records if records is not None else RECORDS
	graph = dependency_graph(records)
	declared = list(records)
	position = {name: index for index, name in enumerate(declared)}

	resolved: list[str] = []
	placed: set[str] = set()
	remaining = list(declared)

	while remaining:
		ready = [name for name in remaining if graph.get(name, set()) <= placed]
		if not ready:
			raise ValueError(_describe_cycle(graph, remaining))
		ready.sort(key=position.__getitem__)
		for name in ready:
			resolved.append(name)
			placed.add(name)
		remaining = [name for name in remaining if name not in placed]

	return resolved


def _describe_cycle(graph: dict[str, set[str]], remaining: list[str]) -> str:
	"""A readable cycle, e.g. ``A -> B -> A``."""
	pending = set(remaining)
	stack: list[str] = []
	seen: set[str] = set()
	node = sorted(pending)[0]
	while node not in seen:
		seen.add(node)
		stack.append(node)
		blocked = sorted(dependency for dependency in graph.get(node, set()) if dependency in pending)
		if not blocked:
			break
		node = blocked[0]
	cycle = " -> ".join(stack + [node] if stack and stack[-1] != node else stack)
	return (
		f"the link graph has a cycle ({cycle}); "
		"add the back-reference to dataset.DEFERRED_LINKS and patch it in the loader"
	)


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------
def document_count(records: dict[str, list[dict]] | None = None) -> int:
	records = records if records is not None else RECORDS
	return sum(len(rows) for rows in records.values())


def child_row_count(records: dict[str, list[dict]] | None = None) -> int:
	records = records if records is not None else RECORDS
	total = 0
	for doctype, rows in records.items():
		try:
			meta = meta_module.get_meta(doctype)
		except KeyError:
			continue
		for record in rows:
			appended = record.get("_append") or {}
			for fieldname in meta.child_tables():
				# ``_append`` rows are added to a document that already exists, so they
				# are child rows too - the coverage report counts them, and so must this
				total += len(record.get(fieldname) or ()) + len(appended.get(fieldname) or ())
	return total


__all__ = [
	"DEFERRED_LINKS",
	"RECORDS",
	"child_row_count",
	"dependency_graph",
	"document_count",
	"order",
]
