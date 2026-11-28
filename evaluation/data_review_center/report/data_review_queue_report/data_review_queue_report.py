# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Review Queue Report - every item awaiting human approval."""

from __future__ import annotations

import frappe

from evaluation.permissions import get_user_units

COLUMNS = [
	{
		"label": "Review Item",
		"fieldname": "review_id",
		"fieldtype": "Link",
		"options": "Data Review Queue",
		"width": 160,
	},
	{"label": "Type", "fieldname": "type", "fieldtype": "Data", "width": 100},
	{"label": "Entity", "fieldname": "entity", "fieldtype": "Data", "width": 150},
	{
		"label": "Source Activity",
		"fieldname": "activity",
		"fieldtype": "Link",
		"options": "Daily Activities",
		"width": 150,
	},
	{"label": "Proposed Value", "fieldname": "proposed", "fieldtype": "Small Text", "width": 200},
	{"label": "Confidence (%)", "fieldname": "confidence", "fieldtype": "Percent", "width": 80},
	{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 100},
	{"label": "Created On", "fieldname": "created", "fieldtype": "Datetime", "width": 150},
	{"label": "Decided By", "fieldname": "decided_by", "fieldtype": "Link", "options": "User", "width": 150},
	{"label": "Decided On", "fieldname": "decided_on", "fieldtype": "Datetime", "width": 150},
	{"label": "Notes", "fieldname": "notes", "fieldtype": "Small Text", "width": 200},
]

QUERY = """
	SELECT
		drq.name            AS review_id,
		drq.item_type       AS type,
		drq.entity_name     AS entity,
		drq.source_activity AS activity,
		drq.proposed_value  AS proposed,
		drq.confidence      AS confidence,
		drq.status          AS status,
		drq.created_on      AS created,
		drq.decided_by      AS decided_by,
		drq.decided_on      AS decided_on,
		drq.notes           AS notes
	FROM `tabData Review Queue` drq
	LEFT JOIN `tabDaily Activities` da ON da.name = drq.source_activity
	WHERE {conditions}
	ORDER BY drq.created_on DESC
	LIMIT 500
"""


def execute(filters: dict | None = None):
	"""Return ``(columns, data)`` for the desk report engine."""
	conditions, values = _build_conditions(filters or {})
	data = frappe.db.sql(QUERY.format(conditions=conditions), values, as_dict=True)
	return COLUMNS, data


def _build_conditions(filters: dict) -> tuple[str, dict]:
	conditions = "1=1"
	values: dict = {}

	if filters.get("status"):
		conditions += " AND drq.status = %(status)s"
		values["status"] = filters["status"]
	if filters.get("item_type"):
		conditions += " AND drq.item_type = %(item_type)s"
		values["item_type"] = filters["item_type"]
	if filters.get("from_date"):
		conditions += " AND drq.created_on >= %(from_date)s"
		values["from_date"] = filters["from_date"]

	units = get_user_units()
	if units:
		conditions += " AND da.evaluation_unit IN %(units)s"
		values["units"] = tuple(units)

	return conditions, values
