# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Experimental data for every DocType of the Evaluation app.

What it is - and is not
-----------------------
This is the **experimental layer**, not the core layer. Core data is the reference
tables and desk surfaces the app needs in order to work; it is created by
``bench install-app`` / ``bench migrate`` and lives in
:mod:`evaluation.core_data`. Nothing here is required for the app to function: the
experimental layer is a realistic sector for one month, loaded on demand so every
doctype, dropdown, tree level, workflow and print format can be exercised on a
fresh site - and removed again in one command.

The loader insists on the core layer being present before it writes anything
(``ensure_core``), and deletion only ever targets documents this dataset declares,
so core rows cannot be removed by accident.

What it is made of
------------------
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
python3 scripts/experimental_data_report.py

# on a site
bench --site <site> execute evaluation.experimental_data.create_experimental_data
bench --site <site> execute evaluation.experimental_data.verify_experimental_data
bench --site <site> execute evaluation.experimental_data.delete_experimental_data
```

The dataset is built around one coherent picture - a northern sector, six
governorates, a friendly task force and an opposing corps - so every report,
dashboard and workspace shows a story rather than random rows.
"""

from __future__ import annotations

from evaluation.experimental_data.coverage import check, field_report
from evaluation.experimental_data.dataset import (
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
	"create_experimental_data",
	"create_sample_data",
	"delete_experimental_data",
	"delete_sample_data",
	"dependency_graph",
	"document_count",
	"field_report",
	"order",
	"plan",
	"verify_experimental_data",
	"verify_sample_data",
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
def create_experimental_data(verbose: bool = True, commit: bool = True, ensure_core: bool = True) -> dict:
	"""Create the whole experimental dataset.  Safe to run repeatedly."""
	from evaluation.experimental_data.loader import create_experimental_data as _create

	return _create(verbose=verbose, commit=commit, ensure_core=ensure_core)


def delete_experimental_data(verbose: bool = True, commit: bool = True) -> dict:
	"""Remove the experimental dataset, including what the activity engine generated."""
	from evaluation.experimental_data.loader import delete_experimental_data as _delete

	return _delete(verbose=verbose, commit=commit)


def verify_experimental_data() -> dict:
	"""Compare the site against the declarations: how many of each exist?

	Returns ``{doctype: {"expected": n, "found": m}}``, the list of missing business
	keys, and ``orphans`` - rows in the experimental DocTypes that no declaration
	matches (a failed load from an older revision, or somebody's own document; read
	only, never deleted by this module).
	"""
	from evaluation.experimental_data.loader import orphans, survey  # noqa: PLC0415

	_index, missing, counts = survey()
	left = orphans()
	return {"doctypes": counts, "missing": missing, "orphans": left}


#: historical names - the layer used to be called "sample data"
create_sample_data = create_experimental_data
delete_sample_data = delete_experimental_data
verify_sample_data = verify_experimental_data
