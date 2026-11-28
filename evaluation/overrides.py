# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""DocType class overrides.

Only one, and for a reason that cannot be fixed from the report side.
"""

from __future__ import annotations

from frappe.core.doctype.report.report import Report

from evaluation.utils import fill_missing_filters


class EvaluationReport(Report):  # pragma: no cover - exercised through fill_missing_filters
	"""Make a Query Report survive filters the user left empty.

	The desk sends **only the filters that have a value** (``query_report.js``::

		return this.filters.filter((f) => f.get_value?.()).map(...)

	so a report opened without touching anything posts ``filters={}``. ``execute_query_report``
	then runs ``frappe.db.sql(self.query, filters)``, and pymysql raises ``KeyError`` for the
	first ``%(name)s`` placeholder that is missing - a 500 on the report page, seen on
	``CARVER Matrix`` in the bench run of 2026-11-28.

	Filling every *declared* filter with ``None`` is safe: the queries are written as
	``(%(x)s IS NULL OR column = %(x)s)``, so ``None`` means "no restriction" - which is what
	an untouched filter means.
	"""

	def execute_query_report(self, filters):
		declared = [row.fieldname for row in (getattr(self, "filters", None) or []) if row.fieldname]
		return super().execute_query_report(fill_missing_filters(filters or {}, declared))


__all__ = ["EvaluationReport"]
