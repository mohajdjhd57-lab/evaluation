# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Activity Processing Engine.

Turns a free-text daily observation into structured records:

1. :mod:`entity_extractor` pulls out persons, locations, organisations and dates.
2. :mod:`entity_matcher` scores them against the existing master records.
3. :mod:`personality_integrator` / :mod:`force_integrator` either link to an
   existing record or park the candidate in the review centre.
4. :mod:`coordinate_normalizer` stores usable coordinates.
5. :mod:`audit_trail` records every automatic decision.

Design rules
------------
* Nothing is written to a master record without a human decision unless the
  match score is very high (``AUTO_LINK_THRESHOLD``).
* The engine never commits on its own: it runs inside the caller's transaction
  (``Daily Activities.on_submit`` or the manual "process" button) so a failure
  rolls back cleanly.
* Every failure is logged with a traceback instead of being swallowed.
"""

from __future__ import annotations

import frappe
from frappe import _

from evaluation.activity_processing_engine.audit_trail import log_change
from evaluation.activity_processing_engine.coordinate_normalizer import normalize_and_store
from evaluation.activity_processing_engine.entity_extractor import extract_entities
from evaluation.activity_processing_engine.entity_matcher import (  # noqa: F401 - re-exported
	match_location,
	match_person,
	match_unit,
)
from evaluation.activity_processing_engine.force_integrator import (
	link_activity_to_unit,
	suggest_unit_links,
)
from evaluation.activity_processing_engine.personality_integrator import (
	add_activity_link_on_personality,
	create_or_link_personality,
)
from evaluation.activity_processing_engine.review_center import enqueue_for_review

#: a match at or above this score is linked without human review
AUTO_LINK_THRESHOLD = 0.80

__all__ = [
	"process_activity",
	"reprocess_activity",
	"extract_entities",
	"match_person",
	"match_unit",
	"match_location",
	"normalize_and_store",
	"enqueue_for_review",
	"create_or_link_personality",
	"add_activity_link_on_personality",
	"suggest_unit_links",
	"link_activity_to_unit",
	"AUTO_LINK_THRESHOLD",
]


def process_activity(doc) -> dict:
	"""Extract entities from ``doc`` and route them to the master records.

	Returns a summary dict::

		{"activity": "DA-ACTIV.-00001", "extracted": {...}, "summary": "..."}

	The caller owns the transaction; this function never commits.
	"""
	activity_name = doc.name
	text = doc.get("text_summary") or doc.get("notes") or doc.get("the_topic") or ""
	extracted = extract_entities(text, activity_name)
	summary_parts: list[str] = []

	# ---------------------------------------------------------------- persons
	for person in extracted.get("persons", []):
		result = create_or_link_personality(
			raw_name=person["raw_name"],
			normalized_name=person["normalized_name"],
			source_activity=activity_name,
			context=person.get("context", ""),
			role_hint=person.get("role_hint"),
			confidence=person.get("confidence", 0.0),
		)
		if result["needs_review"]:
			enqueue_for_review(
				item_type="Personality",
				entity_name=result["personality"],
				source_activity=activity_name,
				proposed_value=person["raw_name"],
				confidence=person.get("confidence", 0.0),
			)
			summary_parts.append(f"person pending: {person['raw_name']}")
		else:
			add_activity_link_on_personality(
				result["personality"],
				activity_name,
				context=person.get("context", ""),
				confidence=person.get("confidence", 0.0),
			)
			summary_parts.append(f"person linked: {person['raw_name']}")

	# -------------------------------------------------------------- locations
	for location in extracted.get("locations", []):
		has_coordinates = any(
			location.get(key) for key in ("latitude", "longitude", "mgrs")
		)
		if has_coordinates:
			location_name = normalize_and_store(
				raw_text=location["raw_text"],
				latitude=location.get("latitude"),
				longitude=location.get("longitude"),
				mgrs=location.get("mgrs"),
				source_activity=activity_name,
				coordinate_system=location.get("coordinate_system", "degrees"),
			)
			enqueue_for_review(
				item_type="Location",
				entity_name=location_name,
				source_activity=activity_name,
				proposed_value=location["raw_text"],
				confidence=location.get("confidence", 0.0),
			)
			summary_parts.append(f"location: {location['raw_text']}")
		else:
			enqueue_for_review(
				item_type="Location",
				entity_name=location["raw_text"][:100],
				source_activity=activity_name,
				proposed_value=location["raw_text"],
				confidence=location.get("confidence", 0.0),
			)
			summary_parts.append(f"unmapped location: {location['raw_text']}")

	# ------------------------------------------------------------------ forces
	if doc.get("military_division"):
		candidates = suggest_unit_links(
			activity_name,
			observed_force=doc.military_division,
			governorate=doc.get("governorate_name"),
			context="observed_unit",
		)
		if candidates and candidates[0]["score"] >= AUTO_LINK_THRESHOLD:
			best = candidates[0]
			link_activity_to_unit(
				activity_name,
				best["name"],
				relationship="observed",
				notes=_("Automatic match (similarity {0})").format(best["score"]),
			)
			summary_parts.append(f"force unit linked: {best['label']}")
		elif candidates:
			enqueue_for_review(
				item_type="Force Unit",
				entity_name=doc.military_division,
				source_activity=activity_name,
				proposed_value=doc.military_division,
				confidence=candidates[0]["score"],
			)
			summary_parts.append(f"force unit pending: {doc.military_division}")

	# -------------------------------------------------------------- bookkeeping
	summary = "; ".join(summary_parts) or _("No entities extracted")
	frappe.db.set_value(
		"Daily Activities",
		activity_name,
		{"entity_extraction_done": 1, "extraction_summary": summary},
		update_modified=False,
	)

	log_change(
		entity_type="Other",
		entity_name=activity_name,
		action="updated",
		source_activity=activity_name,
		source_doctype="Daily Activities",
		source_name=activity_name,
		new_value=summary,
		notes=_("Processed by the Activity Processing Engine"),
	)

	return {"activity": activity_name, "extracted": extracted, "summary": summary}


@frappe.whitelist()
def reprocess_activity(activity: str) -> dict:
	"""Re-run the engine for one submitted observation (form button)."""
	doc = frappe.get_doc("Daily Activities", activity)
	doc.check_permission("write")
	return process_activity(doc)
