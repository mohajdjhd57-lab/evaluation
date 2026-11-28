# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Compatibility shim for the old module path.

The experimental layer used to be ``evaluation.sample_data``. It now lives in
:mod:`evaluation.experimental_data`, next to :mod:`evaluation.core_data`, so that
the two layers this app ships are named for what they are.

Existing commands keep working, because ``bench execute`` resolves the module path
in the recipe:

    bench --site <site> execute evaluation.sample_data.create_sample_data
    bench --site <site> execute evaluation.sample_data.verify_sample_data
    bench --site <site> execute evaluation.sample_data.delete_sample_data

Nothing else lives here: import from :mod:`evaluation.experimental_data` instead.
"""

from __future__ import annotations

from evaluation.experimental_data import (
	DEFERRED_LINKS,
	RECORDS,
	check,
	child_row_count,
	coverage_report,
	create_experimental_data,
	create_sample_data,
	delete_experimental_data,
	delete_sample_data,
	dependency_graph,
	document_count,
	field_report,
	order,
	plan,
	verify_experimental_data,
	verify_sample_data,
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
