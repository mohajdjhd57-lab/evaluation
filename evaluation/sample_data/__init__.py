# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Comprehensive sample data for every DocType of the Evaluation app.

What it is
----------
A **declarative** dataset - plain Python dictionaries in ``records_*.py`` - plus
three small machines around it:

``coverage``  proves offline that the data is complete: every DocType, every
              required field, every Select option, every child table, every tree
              level, every workflow action, every docstatus
``loader``    inserts it in dependency order, idempotently, and patches the links
              that could not be written on the first pass
``dataset``   owns the record set and computes the insertion order from the links

Because the checks do not need a bench, they run in CI; because the loader is
idempotent, you can re-run it after every schema change.

Commands
--------
```bash
# offline: what the dataset covers, without touching a site
python3 scripts/sample_data_report.py

# on a site
bench --site <site> execute evaluation.sample_data.create_sample_data
bench --site <site> execute evaluation.sample_data.delete_sample_data
```

The dataset is built around one coherent picture - a northern sector, six
governorates, a friendly task force and an opposing corps - so every report,
dashboard and workspace shows a story rather than random rows.
"""

from __future__ import annotations

from evaluation.sample_data.coverage import check, field_report
from evaluation.sample_data.dataset import (
	DEFERRED_LINKS,
	RECORDS,
	child_row_count,
	dependency_graph,
	document_count,
	order,
)

__all__ = [
	"DEFERRED_LINKS",
	"RECORDS",
	"check",
	"child_row_count",
	"coverage_report",
	"create_sample_data",
	"delete_sample_data",
	"dependency_graph",
	"document_count",
	"field_report",
	"order",
	"plan",
]


# ---------------------------------------------------------------------------
# Offline
# ---------------------------------------------------------------------------
def coverage_report():
	"""The offline coverage report (no site needed)."""
	return check(RECORDS)


def plan() -> list[tuple[str, int]]:
	"""``[(doctype, documents)]`` in the order the loader will insert them."""
	counts = {doctype: len(rows) for doctype, rows in RECORDS.items()}
	return [(doctype, counts[doctype]) for doctype in order()]


# ---------------------------------------------------------------------------
# On a site
# ---------------------------------------------------------------------------
def create_sample_data(verbose: bool = True, commit: bool = True) -> dict:
	"""Create the whole dataset.  Safe to run repeatedly."""
	from evaluation.sample_data.loader import create_sample_data as _create

	return _create(verbose=verbose, commit=commit)


def delete_sample_data(verbose: bool = True, commit: bool = True) -> dict:
	"""Remove the dataset, including what the activity engine generated."""
	from evaluation.sample_data.loader import delete_sample_data as _delete

	return _delete(verbose=verbose, commit=commit)


def verify_sample_data() -> dict:
	"""Compare the site against the declarations: how many of each exist?

	Returns ``{doctype: {"expected": n, "found": m}}`` and the list of missing
	business keys, which is what a post-load check actually wants to know.
	"""
	from evaluation.sample_data.loader import _match_for  # noqa: PLC0415

	import frappe

	from evaluation.sample_data import meta as meta_module
	from evaluation.sample_data.meta import derive_match

	index: dict[str, str] = {}
	result: dict[str, dict] = {}
	missing: list[str] = []

	for doctype in order():
		meta = meta_module.get_meta(doctype)
		expected = 0
		found = 0
		for record in RECORDS[doctype]:
			expected += 1
			match = derive_match(meta, record)
			match = _match_for(meta, record, index, doctype) if match else None
			name = frappe.db.get_value(doctype, match, "name") if match else None
			if name:
				found += 1
				index[record["_key"]] = name
			else:
				missing.append(f"{doctype} [{record['_key']}]")
		result[doctype] = {"expected": expected, "found": found}

	return {"doctypes": result, "missing": missing}
