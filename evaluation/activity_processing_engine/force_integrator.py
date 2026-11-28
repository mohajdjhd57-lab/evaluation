# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Link daily observations to ``Force Arrangement`` units.

A submitted observation is never re-saved here: Frappe forbids editing a
submitted document.  Links are recorded through the link fields when the
DocType ships them, and through timeline comments otherwise.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from evaluation.activity_processing_engine.audit_trail import log_change


def suggest_unit_links(
	activity_name: str,
	observed_force: str | None = None,
	governorate: str | None = None,
	context: str = "",
) -> list[dict]:
	"""Return candidate units for an observation, best match first.

	Each candidate is ``{"doctype", "name", "label", "score"}``; an empty list
	means "no plausible match, ask the analyst".
	"""
	from evaluation.activity_processing_engine.entity_matcher import match_unit

	query = (observed_force or "").strip()
	if governorate:
		query = f"{governorate} {query}".strip()
	if not query:
		return []
	return match_unit(query, limit=5, threshold=0.45)


def link_activity_to_unit(
	activity_name: str,
	force_arrangement: str,
	relationship: str = "observed",
	notes: str | None = None,
	changed_by: str | None = None,
) -> bool:
	"""Link an observation to a unit and refresh the unit's observation stamps.

	Returns ``True`` when the link was recorded.
	"""
	if not frappe.db.exists("Force Arrangement", force_arrangement):
		frappe.log_error(
			title="Evaluation: cannot link activity to unknown unit",
			message=f"{activity_name} -> {force_arrangement}",
		)
		return False

	try:
		activity = frappe.get_doc("Daily Activities", activity_name)
		meta = frappe.get_meta("Daily Activities")

		link_values = {}
		if meta.has_field("force_arrangement_link"):
			link_values["force_arrangement_link"] = force_arrangement
		if meta.has_field("relationship_type"):
			link_values["relationship_type"] = relationship
		if link_values:
			frappe.db.set_value(
				"Daily Activities", activity_name, link_values, update_modified=False
			)

		message = _("Linked to unit {0} ({1})").format(force_arrangement, relationship)
		if notes:
			message += f" - {notes}"
		activity.add_comment("Info", text=message)

		observed_on = activity.get("date") or now_datetime()
		frappe.db.set_value(
			"Force Arrangement",
			force_arrangement,
			{"last_daily_activity": activity_name, "last_observed": observed_on},
			update_modified=False,
		)

		log_change(
			entity_type="Force Unit",
			entity_name=force_arrangement,
			action="linked",
			source_activity=activity_name,
			new_value=relationship,
			changed_by=changed_by or frappe.session.user,
			notes=notes or _("Activity {0} linked to the unit").format(activity_name),
		)
		return True
	except Exception:
		frappe.log_error(
			title=f"Evaluation: failed to link {activity_name} to {force_arrangement}",
			message=frappe.get_traceback(),
		)
		return False
