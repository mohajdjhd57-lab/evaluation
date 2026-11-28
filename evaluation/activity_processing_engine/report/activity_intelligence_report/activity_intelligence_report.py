# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Activity Intelligence Report - extracted entities and their review status."""

from __future__ import annotations

import frappe

from evaluation.permissions import get_user_units

COLUMNS = [
	{
		"label": "Activity",
		"fieldname": "activity",
		"fieldtype": "Link",
		"options": "Daily Activities",
		"width": 150,
	},
	{"label": "Date", "fieldname": "date", "fieldtype": "Date", "width": 100},
	{"label": "Unit", "fieldname": "unit", "fieldtype": "Link", "options": "Force Arrangement", "width": 150},
	{"label": "Extracted", "fieldname": "extracted", "fieldtype": "Check", "width": 80},
	{"label": "Entity Summary", "fieldname": "summary", "fieldtype": "Small Text", "width": 300},
	{"label": "Workflow State", "fieldname": "status", "fieldtype": "Data", "width": 100},
]

QUERY = """
	SELECT
		da.name                  AS activity,
		da.start_of_event        AS date,
		da.military_division     AS unit,
		da.entity_extraction_done AS extracted,
		da.extraction_summary    AS summary,
		da.workflow_state        AS status
	FROM `tabDaily Activities` da
	WHERE {conditions}
	ORDER BY da.start_of_event DESC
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

	if filters.get("from_date"):
		conditions += " AND da.start_of_event >= %(from_date)s"
		values["from_date"] = filters["from_date"]
	if filters.get("to_date"):
		conditions += " AND da.start_of_event <= %(to_date)s"
		values["to_date"] = filters["to_date"]
	if filters.get("unit"):
		conditions += " AND da.military_division = %(unit)s"
		values["unit"] = filters["unit"]
	if filters.get("extracted") is not None:
		conditions += " AND da.entity_extraction_done = %(extracted)s"
		values["extracted"] = int(filters["extracted"])

	# raw SQL bypasses permission_query_conditions, so apply the unit scope here
	units = get_user_units()
	if units:
		conditions += " AND da.evaluation_unit IN %(units)s"
		values["units"] = tuple(units)

	return conditions, values
