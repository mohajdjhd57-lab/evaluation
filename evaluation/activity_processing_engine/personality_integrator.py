# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Link extracted persons to ``Personality`` records, with a full audit trail.

Never silently mutates an existing person: a confident match is linked,
anything else is created as ``Unverified`` and parked in the review centre.
"""

from __future__ import annotations

import frappe
from frappe import _

from evaluation.activity_processing_engine.audit_trail import log_change

#: a score at or above this value links the activity to the existing record
EXACT_MATCH_THRESHOLD = 0.90


def create_or_link_personality(
	raw_name: str,
	normalized_name: str,
	source_activity: str,
	context: str = "",
	role_hint: str | None = None,
	confidence: float = 0.0,
) -> dict:
	"""Link the activity to a known person, or create a record awaiting review.

	Returns::

		{
		  "personality": "HR-EMP.-00001",
		  "action": "linked" | "created_pending",
		  "needs_review": bool,
		  "candidates": [...],
		}
	"""
	from evaluation.activity_processing_engine.entity_matcher import match_person

	candidates = match_person(
		normalized_name or raw_name, limit=5, threshold=0.50
	)

	if candidates and candidates[0]["score"] >= EXACT_MATCH_THRESHOLD:
		personality = candidates[0]["name"]
		_link_activity_to_personality(personality, source_activity, context, confidence)
		log_change(
			entity_type="Personality",
			entity_name=personality,
			action="linked",
			source_activity=source_activity,
			new_value=raw_name,
			notes=_("Automatically linked to activity {0} (similarity {1})").format(
				source_activity, candidates[0]["score"]
			),
		)
		return {
			"personality": personality,
			"action": "linked",
			"needs_review": False,
			"candidates": candidates,
		}

	personality = _create_unverified_personality(
		raw_name=raw_name,
		normalized_name=normalized_name,
		source_activity=source_activity,
		role_hint=role_hint,
		confidence=confidence,
	)
	log_change(
		entity_type="Personality",
		entity_name=personality,
		action="created_pending",
		source_activity=source_activity,
		new_value=raw_name,
		notes=_("Created from activity {0} and queued for review").format(source_activity),
	)
	return {
		"personality": personality,
		"action": "created_pending",
		"needs_review": True,
		"candidates": candidates,
	}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _create_unverified_personality(
	raw_name: str,
	normalized_name: str,
	source_activity: str,
	role_hint: str | None,
	confidence: float,
) -> str:
	"""Insert a person that still has to be verified by an analyst."""
	doc = frappe.new_doc("Personality")
	doc.status = "Active"
	doc.personality_name = raw_name
	doc.first_name = raw_name
	doc.normalized_name = normalized_name or raw_name
	doc.extraction_confidence = confidence
	doc.verification_status = "Unverified"
	if doc.meta.has_field("rank_name") and role_hint:
		rank = frappe.db.get_value("Military Rank", {"rank_name": role_hint}, "name")
		if rank:
			doc.rank_name = rank
	doc.insert(ignore_permissions=True)
	doc.add_comment(
		"Info",
		text=_("Extracted from {0} by the Activity Processing Engine").format(source_activity),
	)
	return doc.name


def _link_activity_to_personality(
	personality: str, source_activity: str, context: str, confidence: float
):
	"""Record the activity/person link.

	Uses the ``person_links`` child table when the DocType ships one, and falls
	back to a timeline comment so the link is never lost.
	"""
	if frappe.get_meta("Daily Activities").has_field("person_links"):
		activity = frappe.get_doc("Daily Activities", source_activity)
		already_linked = any(
			row.personality == personality for row in (activity.person_links or [])
		)
		if not already_linked:
			activity.append(
				"person_links",
				{
					"personality": personality,
					"context": context,
					"confidence": confidence,
					"source": "auto_extraction",
				},
			)
			activity.flags.ignore_permissions = True
			activity.save()
		return

	activity = frappe.get_doc("Daily Activities", source_activity)
	message = _("Linked person: {0}").format(personality)
	if context:
		message += f" ({context})"
	activity.add_comment("Info", text=message)


def add_activity_link_on_personality(
	personality: str, activity_name: str, context: str = "", confidence: float = 0.0
):
	"""Show the activity on the person's timeline."""
	person = frappe.get_doc("Personality", personality)

	if frappe.get_meta("Personality").has_field("activity_links"):
		already_linked = any(
			row.activity == activity_name for row in (person.activity_links or [])
		)
		if not already_linked:
			person.append(
				"activity_links",
				{
					"activity": activity_name,
					"context": context,
					"confidence": confidence,
					"linked_on": frappe.utils.now(),
				},
			)
			person.flags.ignore_permissions = True
			person.save()
		return

	person.add_comment(
		"Info",
		text=_("Observed in activity {0}").format(activity_name)
		+ (f" ({context})" if context else ""),
	)
