# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - scoring and the data review centre.

Two independent areas that both exist to judge reports rather than collect them:

* **Evaluation criteria → groups → score cards.** Nine criteria covering all four
  criterion types and all five subject types, three groups, and four score cards
  (one per subject type, in Draft, Reviewed and Approved states).
* **Data review centre.** Queued entities from the activity extraction engine,
  the decisions taken on them, the change log those decisions wrote, and the
  entity-match candidates left for a human to adjudicate.
"""

from __future__ import annotations

from evaluation.experimental_data.clock import at, date_ago

SCORING: dict[str, list[dict]] = {}


# ---------------------------------------------------------------------------
# Evaluation criteria - every type, every subject
# ---------------------------------------------------------------------------
_CRITERIA = [
	# key, name, type, applies_to, weight, max_value, description, formula
	(
		"crit_combat_readiness",
		"Combat Readiness",
		"Numeric",
		"Force Arrangement",
		20,
		100,
		"Readiness lines against the war reserve",
		None,
	),
	(
		"crit_personnel_manning",
		"Personnel Manning",
		"Percentage",
		"Personality",
		15,
		100,
		"Manning against the authorised establishment",
		None,
	),
	(
		"crit_training",
		"Training Compliance",
		"Percentage",
		"Force Arrangement",
		10,
		100,
		"Share of the training plan completed",
		None,
	),
	(
		"crit_leadership",
		"Leadership Effectiveness",
		"Numeric",
		"Personality",
		20,
		5,
		"Rated 1-5 by the reporting officer",
		None,
	),
	(
		"crit_staff_leadership",
		"Staff Leadership",
		"Numeric",
		"Army Chief",
		20,
		5,
		"Rated 1-5 by the director for a staff principal",
		None,
	),
	(
		"crit_discipline",
		"Discipline Index",
		"Numeric",
		"Army Chief",
		10,
		10,
		"Disciplinary incidents, weighted",
		None,
	),
	(
		"crit_mission",
		"Mission Accomplishment",
		"Formula",
		"Force Arrangement",
		15,
		100,
		"Weighted completion of the assigned tasks",
		"value / max_value * 100",
	),
	(
		"crit_equipment",
		"Equipment Availability",
		"Percentage",
		"Evaluation Unit",
		10,
		100,
		"Serviceable major equipment across the unit",
		None,
	),
	(
		"crit_reporting",
		"Reporting Timeliness",
		"Numeric",
		"Daily Activities",
		5,
		48,
		"Hours from event to report",
		None,
	),
	(
		"crit_force_protection",
		"Force Protection",
		"Boolean",
		"Force Arrangement",
		5,
		None,
		"Passed the force protection inspection",
		None,
	),
]

for key, name, criterion_type, applies_to, weight, max_value, description, formula in _CRITERIA:
	_record = {
		"_key": key,
		"criterion_name": name,
		"criterion_type": criterion_type,
		"applies_to": applies_to,
		"weight": weight,
		"is_active": 1,
		"description": description,
	}
	if max_value:
		_record["max_value"] = max_value
	if formula:
		_record["formula_expression"] = formula
	SCORING.setdefault("Evaluation Criteria", []).append(_record)


# ---------------------------------------------------------------------------
# Criteria groups
# ---------------------------------------------------------------------------
SCORING["Evaluation Criteria Group"] = [
	{
		"_key": "group_unit",
		"group_name": "Standard Unit Evaluation",
		"applies_to": "Force Arrangement",
		"is_active": 1,
		"description": "The standing quarterly assessment of an observed unit.",
		"criteria_lines": [
			{
				"criterion": "@crit_combat_readiness",
				"weight_override": 25,
				"notes": "Weighted up for this quarter",
			},
			{"criterion": "@crit_training", "weight_override": None, "notes": "Uses the criterion weight"},
			{
				"criterion": "@crit_mission",
				"weight_override": 20,
				"notes": "Mission success matters most in the north",
			},
			{"criterion": "@crit_force_protection", "weight_override": None, "notes": ""},
		],
	},
	{
		"_key": "group_person",
		"group_name": "Leader Assessment",
		"applies_to": "Personality",
		"is_active": 1,
		"description": "Annual assessment of a reporting officer.",
		"criteria_lines": [
			{"criterion": "@crit_leadership", "weight_override": 30, "notes": ""},
			{"criterion": "@crit_personnel_manning", "weight_override": None, "notes": ""},
		],
	},
	{
		"_key": "group_directorate",
		"group_name": "Directorate Readiness Review",
		"applies_to": "Evaluation Unit",
		"is_active": 1,
		"description": "How well equipped the analysis cells are.",
		"criteria_lines": [
			{
				"criterion": "@crit_equipment",
				"weight_override": None,
				"notes": "Serviceability of the cells' equipment",
			},
		],
	},
	{
		"_key": "group_staff",
		"group_name": "Staff Principal Review",
		"applies_to": "Army Chief",
		"is_active": 1,
		"description": "Disciplinary and leadership record of a staff principal.",
		"criteria_lines": [
			{"criterion": "@crit_discipline", "weight_override": 15, "notes": "Weighted up for the review"},
			{"criterion": "@crit_staff_leadership", "weight_override": None, "notes": ""},
		],
	},
	{
		"_key": "group_recon",
		"group_name": "Reconnaissance Discipline",
		"applies_to": "Daily Activities",
		"is_active": 0,
		"description": "Retired group kept for historical score cards (inactive).",
		"criteria_lines": [
			{"criterion": "@crit_reporting", "weight_override": None, "notes": "Timeliness is the whole job"},
		],
	},
]


# ---------------------------------------------------------------------------
# Score cards - one per subject type, three statuses
# ---------------------------------------------------------------------------
SCORING["Evaluation Score Card"] = [
	{
		"_key": "card_3rd_bde",
		"score_card_title": "3rd Armoured Brigade - November assessment",
		"evaluation_unit": "@unit_alpha",
		"subject_type": "Force Arrangement",
		"force_arrangement": "@fa_3rd_bde",
		"period_from": date_ago(30),
		"period_to": date_ago(1),
		"status": "Approved",
		"criteria_group": "@group_unit",
		"score_lines": [
			{
				"criterion": "@crit_combat_readiness",
				"criterion_weight": 25,
				"value": 84,
				"notes": "Readiness holding above the war reserve",
			},
			{
				"criterion": "@crit_training",
				"criterion_weight": 10,
				"value": 78,
				"notes": "Collective training behind plan",
			},
			{
				"criterion": "@crit_mission",
				"criterion_weight": 20,
				"value": 72,
				"notes": "Phase 1 complete, Phase 2 in progress",
			},
			{
				"criterion": "@crit_force_protection",
				"criterion_weight": 5,
				"value": 1,
				"notes": "Passed the inspection",
			},
		],
		"rank": 1,
		"notes": "<p>Strong quarter; the shortfall is training time, not equipment.</p>",
		"_match": {"score_card_title": "3rd Armoured Brigade - November assessment"},
	},
	{
		"_key": "card_9th_bn",
		"score_card_title": "9th Infantry Battalion - November assessment",
		"evaluation_unit": "@unit_bravo",
		"subject_type": "Force Arrangement",
		"force_arrangement": "@fa_9th_bn",
		"period_from": date_ago(30),
		"period_to": date_ago(1),
		"status": "Draft",
		"criteria_group": "@group_unit",
		"score_lines": [
			{
				"criterion": "@crit_combat_readiness",
				"criterion_weight": 25,
				"value": 61,
				"notes": "Casualties and supply shortages cut readiness",
			},
			{
				"criterion": "@crit_training",
				"criterion_weight": 10,
				"value": 55,
				"notes": "Training suspended during contact",
			},
			{
				"criterion": "@crit_mission",
				"criterion_weight": 20,
				"value": 48,
				"notes": "Delay mission partly achieved",
			},
			{
				"criterion": "@crit_force_protection",
				"criterion_weight": 5,
				"value": 0,
				"notes": "Failed the inspection - wiring in the checkpoint",
			},
		],
		"rank": 2,
		"_match": {"score_card_title": "9th Infantry Battalion - November assessment"},
	},
	{
		"_key": "card_harbi",
		"score_card_title": "Colonel Ahmed Al-Harbi - annual assessment",
		"evaluation_unit": "@unit_north",
		"subject_type": "Personality",
		"personality": "@p_harbi",
		"period_from": date_ago(365),
		"period_to": date_ago(1),
		"status": "Reviewed",
		"criteria_group": "@group_person",
		"score_lines": [
			{
				"criterion": "@crit_leadership",
				"criterion_weight": 30,
				"value": 4,
				"notes": "Rated 4 of 5 by the director",
			},
			{
				"criterion": "@crit_personnel_manning",
				"criterion_weight": 15,
				"value": 92,
				"notes": "Directorate fully manned",
			},
		],
		"rank": None,
		"notes": "<p>Reviewed by the deputy director; awaiting signature.</p>",
		"_match": {"score_card_title": "Colonel Ahmed Al-Harbi - annual assessment"},
	},
	{
		"_key": "card_alpha_cell",
		"score_card_title": "Alpha Sector Analysis - cell readiness",
		"evaluation_unit": "@unit_alpha",
		"subject_type": "Evaluation Unit",
		"period_from": date_ago(90),
		"period_to": date_ago(1),
		"status": "Draft",
		"criteria_group": "@group_directorate",
		"score_lines": [
			{
				"criterion": "@crit_equipment",
				"criterion_weight": 10,
				"value": 96,
				"notes": "All workstations and map displays serviceable",
			},
		],
		"_match": {"score_card_title": "Alpha Sector Analysis - cell readiness"},
	},
	{
		"_key": "card_kilani",
		"score_card_title": "Staff principal - operations (Kilani)",
		"evaluation_unit": "@unit_north",
		"subject_type": "Army Chief",
		"army_chief": "@chief_kilani",
		"period_from": date_ago(180),
		"period_to": date_ago(1),
		"status": "Approved",
		"criteria_group": None,
		"score_lines": [
			{
				"criterion": "@crit_discipline",
				"criterion_weight": 10,
				"value": 9,
				"notes": "One administrative warning in the period",
			},
			{
				"criterion": "@crit_staff_leadership",
				"criterion_weight": 20,
				"value": 5,
				"notes": "Rated 5 of 5",
			},
		],
		"_match": {"score_card_title": "Staff principal - operations (Kilani)"},
	},
]


# ---------------------------------------------------------------------------
# Data review centre - what the extraction engine produced, and what was decided
# ---------------------------------------------------------------------------
_QUEUE = [
	# key, item_type, entity_name, activity, proposed_value, confidence, status
	(
		"queue_entity_01",
		"Personality",
		"Hajji Mahmoud Al-Sabawi",
		"@activity_husn_04",
		"Hajji Mahmoud Al-Sabawi",
		78,
		"Approved",
	),
	(
		"queue_entity_02",
		"Location",
		"Wadi Hajar fuel farm",
		"@activity_husn_04",
		"Wadi Hajar (35.335, 43.773)",
		88,
		"Approved",
	),
	(
		"queue_entity_03",
		"Force Unit",
		"4th Armoured Division",
		"@activity_imagery_02",
		"4th Armoured Division",
		64,
		"Merged",
	),
	(
		"queue_entity_04",
		"Organization",
		"Northern Support Regiment",
		"@activity_uav_08",
		"Northern Support Regiment",
		41,
		"Rejected",
	),
	(
		"queue_entity_05",
		"Event",
		"Curfew announcement",
		"@activity_osint_07",
		"Curfew from 22:00",
		22,
		"Rejected",
	),
	(
		"queue_entity_06",
		"Other",
		"Unknown antenna array",
		"@activity_uav_08",
		"Unidentified antenna array",
		33,
		"Pending Review",
	),
	(
		"queue_entity_07",
		"Personality",
		"Source B-17",
		"@activity_husn_04",
		"Source B-17 (unverified)",
		55,
		"Archived",
	),
]

for key, item_type, entity_name, activity, proposed, confidence, status in _QUEUE:
	_record = {
		"_key": key,
		"item_type": item_type,
		"entity_name": entity_name,
		"source_activity": activity,
		"proposed_value": proposed,
		"confidence": confidence,
		"status": status,
		"created_on": at(3, hour=10),
		"notes": f"Extracted by the activity engine as {item_type.lower()} with {confidence}% confidence",
		"_match": {"entity_name": entity_name, "proposed_value": proposed},
	}
	if status != "Pending Review":
		_record["review_decision"] = {
			"queue_entity_01": "@decision_01",
			"queue_entity_02": "@decision_02",
			"queue_entity_03": "@decision_03",
			"queue_entity_04": "@decision_04",
			"queue_entity_07": "@decision_05",
		}.get(key)
		_record["decided_by"] = "Administrator"
		_record["decided_on"] = at(2, hour=16)
		_record["final_value"] = {
			"Approved": proposed,
			"Rejected": "",
			"Merged": "4th Armoured Division (existing record)",
			"Archived": "",
		}[status]
	SCORING.setdefault("Data Review Queue", []).append(_record)

SCORING["Data Review Decision"] = [
	{
		"_key": "decision_01",
		"review_queue": "@queue_entity_01",
		"_match": {"review_queue": "@queue_entity_01"},
		"item_type": "Personality",
		"entity_name": "Hajji Mahmoud Al-Sabawi",
		"source_activity": "@activity_husn_04",
		"proposed_value": "Hajji Mahmoud Al-Sabawi",
		"decision": "Approved",
		"final_value": "Hajji Mahmoud Al-Sabawi",
		"decided_by": "Administrator",
		"decided_on": at(2, hour=16),
		"notes": "Confirmed by the source handler.",
	},
	{
		"_key": "decision_02",
		"review_queue": "@queue_entity_02",
		"_match": {"review_queue": "@queue_entity_02"},
		"item_type": "Location",
		"entity_name": "Wadi Hajar fuel farm",
		"source_activity": "@activity_husn_04",
		"proposed_value": "Wadi Hajar (35.335, 43.773)",
		"decision": "Approved",
		"final_value": "Wadi Hajar (35.335, 43.773)",
		"decided_by": "Administrator",
		"decided_on": at(2, hour=16, minute=30),
		"notes": "Coordinates match the imagery.",
	},
	{
		"_key": "decision_03",
		"review_queue": "@queue_entity_03",
		"_match": {"review_queue": "@queue_entity_03"},
		"item_type": "Force Unit",
		"entity_name": "4th Armoured Division",
		"source_activity": "@activity_imagery_02",
		"proposed_value": "4th Armoured Division",
		"decision": "Merged",
		"final_value": "4th Armoured Division (existing record)",
		"decided_by": "Administrator",
		"decided_on": at(2, hour=17),
		"notes": "Duplicate of the order-of-battle node.",
	},
	{
		"_key": "decision_04",
		"review_queue": "@queue_entity_04",
		"_match": {"review_queue": "@queue_entity_04"},
		"item_type": "Organization",
		"entity_name": "Northern Support Regiment",
		"source_activity": "@activity_uav_08",
		"proposed_value": "Northern Support Regiment",
		"decision": "Rejected",
		"final_value": "",
		"decided_by": "Administrator",
		"decided_on": at(2, hour=17, minute=15),
		"notes": "The label on the imagery was misread.",
	},
	{
		"_key": "decision_05",
		"review_queue": "@queue_entity_07",
		"_match": {"review_queue": "@queue_entity_07"},
		"item_type": "Personality",
		"entity_name": "Source B-17",
		"source_activity": "@activity_husn_04",
		"proposed_value": "Source B-17 (unverified)",
		"decision": "Archived",
		"final_value": "",
		"decided_by": "Administrator",
		"decided_on": at(1, hour=9),
		"notes": "Source record archived after the handler rotation.",
	},
]

SCORING["Data Change Log"] = [
	{
		"_key": "changelog_01",
		"_match": {"action": "created_pending"},
		"entity_type": "Personality",
		"entity_name": "Hajji Mahmoud Al-Sabawi",
		"action": "created_pending",
		"source_activity": "@activity_husn_04",
		"source_doctype": "Data Review Queue",
		"source_name": "@queue_entity_01",
		"new_value": "Hajji Mahmoud Al-Sabawi",
		"changed_by": "Administrator",
		"decision": "Pending",
		"notes": "Queued by the extraction engine",
		"timestamp": at(3, hour=10),
	},
	{
		"_key": "changelog_02",
		"_match": {"action": "review_approved"},
		"entity_type": "Personality",
		"entity_name": "Hajji Mahmoud Al-Sabawi",
		"action": "review_approved",
		"source_activity": "@activity_husn_04",
		"source_doctype": "Data Review Decision",
		"source_name": "@decision_01",
		"old_value": "",
		"new_value": "Hajji Mahmoud Al-Sabawi",
		"changed_by": "Administrator",
		"decision": "Approved",
		"notes": "Approved by the review board",
		"timestamp": at(2, hour=16),
	},
	{
		"_key": "changelog_03",
		"_match": {"action": "linked"},
		"entity_type": "Location",
		"entity_name": "Wadi Hajar fuel farm",
		"action": "linked",
		"source_activity": "@activity_husn_04",
		"source_doctype": "Geolocation",
		"source_name": "@geo_hawija_wadi",
		"new_value": "Wadi Hajar (35.335, 43.773)",
		"changed_by": "Administrator",
		"decision": "Approved",
		"notes": "Linked to the verified geolocation",
		"timestamp": at(2, hour=16, minute=30),
	},
	{
		"_key": "changelog_04",
		"_match": {"action": "review_merged"},
		"entity_type": "Force Unit",
		"entity_name": "4th Armoured Division",
		"action": "review_merged",
		"source_activity": "@activity_imagery_02",
		"source_doctype": "Enemy Order of Battle",
		"source_name": "@ob_4th_armd",
		"old_value": "4th Armd Div",
		"new_value": "4th Armoured Division",
		"changed_by": "Administrator",
		"decision": "Merged",
		"notes": "Merged into the order-of-battle node",
		"timestamp": at(2, hour=17),
	},
	{
		"_key": "changelog_05",
		"_match": {"action": "review_rejected"},
		"entity_type": "Organization",
		"entity_name": "Northern Support Regiment",
		"action": "review_rejected",
		"source_activity": "@activity_uav_08",
		"source_doctype": "Data Review Queue",
		"source_name": "@queue_entity_04",
		"new_value": "",
		"changed_by": "Administrator",
		"decision": "Rejected",
		"notes": "Misread label",
		"timestamp": at(2, hour=17, minute=15),
	},
	{
		"_key": "changelog_06",
		"_match": {"action": "queued_for_review"},
		"entity_type": "Event",
		"entity_name": "Curfew announcement",
		"action": "queued_for_review",
		"source_activity": "@activity_osint_07",
		"source_doctype": "Data Review Queue",
		"source_name": "@queue_entity_05",
		"new_value": "Curfew from 22:00",
		"changed_by": "Administrator",
		"decision": "Rejected",
		"notes": "Single-source open source claim",
		"timestamp": at(2, hour=18),
	},
	{
		"_key": "changelog_07",
		"_match": {"action": "updated"},
		"entity_type": "Other",
		"entity_name": "Unknown antenna array",
		"action": "updated",
		"source_activity": "@activity_uav_08",
		"source_doctype": "Data Review Queue",
		"source_name": "@queue_entity_06",
		"old_value": "antenna",
		"new_value": "Unidentified antenna array",
		"changed_by": "Administrator",
		"decision": "Pending",
		"notes": "Reworded to match the report",
		"timestamp": at(2, hour=18, minute=20),
	},
	{
		"_key": "changelog_08",
		"_match": {"action": "review_archived"},
		"entity_type": "Personality",
		"entity_name": "Source B-17",
		"action": "review_archived",
		"source_activity": "@activity_husn_04",
		"source_doctype": "Data Review Queue",
		"source_name": "@queue_entity_07",
		"new_value": "",
		"changed_by": "Administrator",
		"decision": "Archived",
		"notes": "Source record archived after the handler rotation",
		"timestamp": at(1, hour=9),
	},
]

SCORING["Entity Match Candidate"] = [
	{
		"_key": "match_01",
		"source_activity": "@activity_husn_04",
		"entity_type": "Personality",
		"extracted_value": "Hajji Mahmoud Al-Sabawi",
		"matched_doctype": "Personality",
		"matched_name": "@p_faris",
		"score": 71,
		"status": "Pending",
		"_match": {"extracted_value": "Hajji Mahmoud Al-Sabawi"},
	},
	{
		"_key": "match_02",
		"source_activity": "@activity_imagery_02",
		"entity_type": "Force Unit",
		"extracted_value": "4th Armd Div",
		"matched_doctype": "Enemy Order of Battle",
		"matched_name": "@ob_4th_armd",
		"score": 88,
		"status": "Accepted",
		"reviewed_by": "Administrator",
		"reviewed_on": at(2, hour=17),
		"_match": {"extracted_value": "4th Armd Div"},
	},
	{
		"_key": "match_03",
		"source_activity": "@activity_uav_08",
		"entity_type": "Location",
		"extracted_value": "ridge antenna farm",
		"matched_doctype": "Geolocation",
		"matched_name": "@geo_kirkuk_relay",
		"score": 62,
		"status": "Rejected",
		"reviewed_by": "Administrator",
		"reviewed_on": at(2, hour=17, minute=10),
		"_match": {"extracted_value": "ridge antenna farm"},
	},
	{
		"_key": "match_04",
		"source_activity": "@activity_osint_07",
		"entity_type": "Organization",
		"extracted_value": "local radio station",
		"matched_doctype": None,
		"matched_name": None,
		"score": 0,
		"status": "No Match",
		"reviewed_by": "Administrator",
		"reviewed_on": at(2, hour=18),
		"_match": {"extracted_value": "local radio station"},
	},
	{
		"_key": "match_05",
		"source_activity": "@activity_border_06",
		"entity_type": "Location",
		"extracted_value": "border track crossing 9",
		"matched_doctype": "Geolocation",
		"matched_name": "@geo_sinjar_road",
		"score": 45,
		"status": "Pending",
		"_match": {"extracted_value": "border track crossing 9"},
	},
]
