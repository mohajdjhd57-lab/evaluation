# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Human review centre for data extracted from daily observations.

Extraction is probabilistic, so every candidate that is not an obvious match is
parked in ``Data Review Queue``.  An analyst then approves, rejects, merges or
archives it; the decision is written to ``Data Review Decision`` and applied to
the master records.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now

from evaluation.activity_processing_engine.audit_trail import log_change

#: decisions accepted by :func:`decide_review`
DECISIONS = ("Approved", "Rejected", "Merged", "Archived")


def enqueue_for_review(
	item_type: str,
	entity_name: str,
	source_activity: str,
	proposed_value: str,
	confidence: float = 0.0,
	reviewed_by: str | None = None,
) -> str:
	"""Add one item to the review queue and return its name."""
	doc = frappe.new_doc("Data Review Queue")
	doc.item_type = item_type
	doc.entity_name = entity_name
	doc.source_activity = source_activity
	doc.proposed_value = proposed_value
	doc.confidence = confidence
	doc.status = "Pending Review"
	doc.created_on = now()
	doc.insert(ignore_permissions=True)

	log_change(
		entity_type=item_type,
		entity_name=entity_name,
		action="queued_for_review",
		source_activity=source_activity,
		new_value=proposed_value,
		notes=_("{0} queued for review").format(item_type),
	)
	return doc.name


def decide_review(
	review_queue_name: str,
	decision: str,
	decided_by: str | None = None,
	final_value: str | None = None,
	target_entity: str | None = None,
	merge_into: str | None = None,
	notes: str | None = None,
) -> dict:
	"""Apply a decision to a queued item.

	``decision`` is one of :data:`DECISIONS`.
	"""
	if decision not in DECISIONS:
		frappe.throw(
			_("Unknown decision {0}; expected one of {1}").format(
				decision, ", ".join(DECISIONS)
			)
		)

	queue = frappe.get_doc("Data Review Queue", review_queue_name)
	queue.check_permission("write")
	decided_by = decided_by or frappe.session.user
	decided_on = now()

	decision_doc = frappe.new_doc("Data Review Decision")
	decision_doc.update(
		{
			"review_queue": review_queue_name,
			"item_type": queue.item_type,
			"entity_name": queue.entity_name,
			"source_activity": queue.source_activity,
			"proposed_value": queue.proposed_value,
			"decision": decision,
			"final_value": final_value or queue.proposed_value,
			"decided_by": decided_by,
			"decided_on": decided_on,
			"notes": notes,
		}
	)
	decision_doc.insert(ignore_permissions=True)

	queue.status = decision
	queue.decided_by = decided_by
	queue.decided_on = decided_on
	queue.final_value = final_value or queue.proposed_value
	queue.review_decision = decision_doc.name
	if notes:
		queue.notes = notes
	queue.save(ignore_permissions=True)

	result = _apply_decision(queue, decision, final_value, merge_into, decided_by)
	result["review_decision"] = decision_doc.name
	result["decision"] = decision

	log_change(
		entity_type=queue.item_type,
		entity_name=queue.entity_name,
		action=f"review_{decision.lower()}",
		source_activity=queue.source_activity,
		old_value=queue.proposed_value,
		new_value=final_value or queue.proposed_value,
		changed_by=decided_by,
		decision=decision,
		notes=notes,
	)
	return result


# ---------------------------------------------------------------------------
# decision handlers
# ---------------------------------------------------------------------------
def _apply_decision(queue, decision: str, final_value, merge_into, decided_by) -> dict:
	if decision != "Approved" and decision != "Merged":
		return {"entity": queue.entity_name, "action": "no_change"}

	if queue.item_type == "Personality":
		if decision == "Merged":
			if not merge_into:
				frappe.throw(_("A merge target is required"))
			return _merge_personality(queue, merge_into, decided_by)
		return _approve_personality(queue, final_value)
	if queue.item_type == "Location":
		return _approve_location(queue, final_value)
	if queue.item_type == "Force Unit":
		return _approve_unit_link(queue, decided_by)

	return {"entity": queue.entity_name, "action": "no_change"}


def _approve_personality(queue, final_value) -> dict:
	from evaluation.activity_processing_engine.personality_integrator import (
		add_activity_link_on_personality,
	)

	personality = queue.entity_name
	if final_value and frappe.db.exists("Personality", personality):
		frappe.db.set_value(
			"Personality", personality, "personality_name", final_value, update_modified=False
		)
	if frappe.db.exists("Personality", personality):
		if frappe.get_meta("Personality").has_field("verification_status"):
			frappe.db.set_value(
				"Personality",
				personality,
				"verification_status",
				"Verified",
				update_modified=False,
			)
		add_activity_link_on_personality(
			personality,
			queue.source_activity,
			context="approved_from_review",
			confidence=queue.confidence,
		)
	return {"personality": personality, "action": "approved_and_linked"}


def _merge_personality(queue, merge_into: str, decided_by: str) -> dict:
	"""Merge a duplicate person into the surviving record."""
	from evaluation.activity_processing_engine.personality_integrator import (
		add_activity_link_on_personality,
	)

	dup_name = queue.entity_name
	if not frappe.db.exists("Personality", merge_into):
		return {"error": "merge_target_missing"}
	if dup_name == merge_into:
		return {"error": "cannot_merge_into_itself"}

	try:
		duplicate = frappe.get_doc("Personality", dup_name)

		if frappe.get_meta("Personality").has_field("activity_links"):
			for row in duplicate.activity_links or []:
				add_activity_link_on_personality(
					merge_into,
					row.activity,
					context=f"merged_from_{dup_name}",
					confidence=row.confidence,
				)

		# "Merged" is not an allowed Personality status, so the duplicate is
		# deactivated and the reason is kept on the timeline.
		duplicate.status = "Inactive"
		duplicate.add_comment(
			"Info",
			text=_("Merged into {0} by {1}").format(merge_into, decided_by),
		)
		duplicate.save(ignore_permissions=True)
	except Exception:
		frappe.log_error(
			title=f"Evaluation: failed to merge {dup_name} into {merge_into}",
			message=frappe.get_traceback(),
		)
		return {"error": "merge_failed"}

	return {"personality": merge_into, "action": "merged", "deactivated": dup_name}


def _approve_location(queue, final_value) -> dict:
	from evaluation.activity_processing_engine.coordinate_normalizer import (
		normalize_and_store,
	)

	if frappe.db.exists("Geolocation", queue.entity_name):
		frappe.db.set_value(
			"Geolocation",
			queue.entity_name,
			"verification_status",
			"Verified",
			update_modified=False,
		)
		return {"location": queue.entity_name, "action": "approved"}

	location = normalize_and_store(
		raw_text=final_value or queue.proposed_value,
		source_activity=queue.source_activity,
	)
	return {"location": location, "action": "approved_and_stored"}


def _approve_unit_link(queue, decided_by) -> dict:
	from evaluation.activity_processing_engine.force_integrator import link_activity_to_unit

	linked = link_activity_to_unit(
		activity_name=queue.source_activity,
		force_arrangement=queue.entity_name,
		relationship="observed",
		notes=queue.notes,
		changed_by=decided_by,
	)
	return {
		"unit": queue.entity_name,
		"action": "linked" if linked else "link_failed",
	}
