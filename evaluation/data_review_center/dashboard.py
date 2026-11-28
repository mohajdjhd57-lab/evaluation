# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Number cards for the pending-review dashboard."""

from __future__ import annotations

import frappe


def get_pending_count() -> int:
	"""Total number of review items still waiting for a decision."""
	return frappe.db.count("Data Review Queue", {"status": "Pending Review"})


def get_pending_by_type() -> list[dict]:
	"""Pending review items grouped by entity type (used by the chart)."""
	return frappe.db.sql(
		"""
		SELECT item_type AS label, COUNT(*) AS value
		FROM `tabData Review Queue`
		WHERE status = 'Pending Review'
		GROUP BY item_type
		ORDER BY value DESC
		""",
		as_dict=True,
	)
