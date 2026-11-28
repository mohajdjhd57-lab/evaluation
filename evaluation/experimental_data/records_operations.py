# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - the operations folder.

Six operation orders, five situation reports, four threat assessments and four
casualty reports, plus the eight intel reports the targets lean on.

The point of this slice is the workflow: every document type here has a review
chain, and between them the records park in every state the workflow defines -
Draft, Pending Review, Validated, Approved, Rejected, Closed - so the desk
shows work in each column rather than six identical drafts.
"""

from __future__ import annotations

import datetime

from evaluation.experimental_data.clock import at, date_ago
from evaluation.experimental_data.records_masters import geojson

OPERATIONS: dict[str, list[dict]] = {}


# ---------------------------------------------------------------------------
# Intel reports - the evidence the targets are built on
# ---------------------------------------------------------------------------
_INTEL = [
	# key, subject, source_type, reliability, credibility, force, enemy unit, geo, date offset, actions
	(
		"intel_imagery_01",
		"New revetments under construction at the ammunition depot",
		"IMINT",
		"B",
		"2",
		"@fa_5th_arty",
		"@ob_11th_div",
		"@geo_tal_afar",
		5,
		["Submit for Review", "Validate", "Approve"],
	),
	(
		"intel_sigint_02",
		"Burst transmission from the brigade command net",
		"SIGINT",
		"A",
		"1",
		"@fa_12th_bn",
		"@ob_31st_bde",
		"@geo_mosul_west",
		4,
		["Submit for Review", "Validate", "Approve"],
	),
	(
		"intel_patrol_03",
		"Twelve BMPs moving north on Highway 5",
		"Field Recon",
		"B",
		"3",
		"@fa_3rd_bde",
		"@ob_11th_div",
		"@geo_mosul_west",
		6,
		["Submit for Review", "Validate", "Approve"],
	),
	(
		"intel_husn_04",
		"Fuel truck shuttle to the wadi farm",
		"HUMINT",
		"C",
		"4",
		"@fa_9th_bn",
		"@ob_32nd_bde",
		"@geo_hawija_wadi",
		3,
		["Submit for Review", "Validate", "Approve", "Close"],
	),
	(
		"intel_osint_05",
		"Curfew bulletin on local radio",
		"OSINT",
		"E",
		"5",
		"@fa_2nd_mech_coy",
		None,
		"@geo_tikrit_ridge",
		8,
		["Submit for Review", "Reject"],
	),
	(
		"intel_aerial_06",
		"Troop carriers in the Fallujah farm compound",
		"IMINT",
		"A",
		"2",
		"@fa_3rd_inf_coy",
		"@ob_9th_mech_bde",
		"@geo_fallujah_north",
		3,
		[],
	),
	(
		"intel_border_07",
		"Night crossings on the border track",
		"Field Recon",
		"F",
		"6",
		"@fa_4th_inf_coy",
		"@ob_border_bn",
		"@geo_sinjar_road",
		2,
		[],
	),
]

_INTEL_SOURCE_ACTIVITY = {
	"intel_imagery_01": "@activity_imagery_02",
	"intel_sigint_02": "@activity_sigint_03",
	"intel_patrol_03": "@activity_patrol_01",
	"intel_husn_04": "@activity_husn_04",
	"intel_osint_05": "@activity_osint_07",
	"intel_aerial_06": "@activity_aerial_05",
	"intel_border_07": "@activity_border_06",
}

for _index, (
	key,
	subject,
	source_type,
	reliability,
	credibility,
	force,
	enemy,
	geo,
	offset,
	actions,
) in enumerate(_INTEL):
	OPERATIONS.setdefault("Intel Report", []).append(
		{
			"_key": key,
			"subject": subject,
			"naming_series": "INT-.YYYY.#####",
			"report_datetime": at(offset, hour=8 + _index % 6, minute=15),
			"source_type": source_type,
			"reliability": reliability,
			"credibility": credibility,
			"enemy_unit": enemy,
			"observed_force": force,
			"location": geojson(geo),
			"latitude": 36.30 + _index * 0.04,
			"longitude": 42.40 + _index * 0.09,
			"mgrs": f"38S {['MB', 'LC', 'MC', 'MD', 'ME'][_index % 5]} {1500 + _index * 233} {4000 + _index * 157}",
			"governorate": ["@gov_nineveh", "@gov_nineveh", "@gov_anbar", "@gov_kirkuk", "@gov_salah_aldin"][
				_index % 5
			],
			"directorate": ["@dir_mosul", "@dir_tal_afar", "@dir_fallujah", "@dir_hawija", "@dir_samarra"][
				_index % 5
			],
			"insulation": "@ins_mosul_north",
			"details": (
				f"<p>Reporting on {subject.lower()}. Collection method: {source_type}. "
				f"Admiralty rating {reliability}{credibility}.</p>"
				"<p>Corroborated against the standing patrol log; imagery available on request.</p>"
			),
			"source_daily_activity": _INTEL_SOURCE_ACTIVITY[key],
			"generates_target": 1 if key in ("intel_imagery_01", "intel_sigint_02") else 0,
			# the target this report nominated: written in the patch pass, because
			# Targets point back at this report through intel_source
			"linked_target": {
				"intel_imagery_01": "@tgt_ammo_depot",
				"intel_sigint_02": "@tgt_cmd_post",
			}.get(key),
			"evaluation_unit": ["@unit_alpha", "@unit_bravo"][_index % 2],
			"_actions": actions,
		}
	)

#: the amendment that fixes the vehicle count in the patrol report
OPERATIONS["Intel Report"].append(
	{
		"_key": "intel_amend_08",
		"subject": "Correction: fourteen vehicles, not twelve",
		"naming_series": "INT-.YYYY.#####",
		"report_datetime": at(5, hour=17, minute=40),
		"source_type": "Field Recon",
		"reliability": "A",
		"credibility": "2",
		"observed_force": "@fa_3rd_bde",
		"enemy_unit": "@ob_11th_div",
		"location": geojson("geo_mosul_west"),
		"latitude": 36.335,
		"longitude": 43.117,
		"mgrs": "38S MB 4521 7834",
		"governorate": "@gov_nineveh",
		"directorate": "@dir_mosul",
		"insulation": "@ins_mosul_north",
		"details": "<p>The patrol log was reconciled with the drone track: fourteen vehicles, not twelve.</p>",
		"source_daily_activity": "@activity_patrol_01_amend",
		"amended_from": "@intel_patrol_03",
		"evaluation_unit": "@unit_alpha",
		"_actions": ["Submit for Review", "Validate"],
		"_match": {"subject": "Correction: fourteen vehicles, not twelve"},
	}
)


# ---------------------------------------------------------------------------
# Operation orders - six, in six different states
# ---------------------------------------------------------------------------
_OPORDERS = [
	{
		"_key": "opord_sword_north",
		"operation_name": "Sword of the North",
		"operation_type": "Offensive",
		"commanding_unit": "@fa_ntf",
		"status": "Active",
		"start_offset": 12,
		"length": 4,
		"objective": "<p>Seize the river crossing at Kilometre 42 and deny the enemy the northern bank.</p>",
		"commander_intent": "<p>Push the enemy east of the river before they can consolidate, and hold the crossing with a company forward.</p>",
		"concept_of_ops": "<p>3rd Armoured Brigade attacks on two axes; 5th Artillery Regiment suppresses the far bank; 2nd Recon Company screens the open flank.</p>",
		"evaluation_unit": "@unit_north",
		"_actions": ["Submit for Review", "Approve", "Activate"],
		"phases": [
			("Phase 1 - Deploy", 1, "Move to the line of departure", "All units report in position"),
			("Phase 2 - Breach", 2, "Breach the defensive belt", "Engineers clear two lanes"),
			("Phase 3 - Exploit", 3, "Seize the crossing", "Bridgehead established"),
			("Phase 4 - Consolidate", 4, "Hold against counterattack", "Relief in place"),
		],
		"tasks": [
			(
				"T1",
				"Seize the line of departure and hold it",
				"@fa_12th_bn",
				"Seize",
				"Critical",
				"In Progress",
				65,
			),
			("T2", "Prepare counter-battery fire plan", "@fa_5th_arty", "Support", "High", "Completed", 100),
			(
				"T3",
				"Breach the minefield at grid 38S MB 45",
				"@fa_eng_spt",
				"Attack",
				"High",
				"In Progress",
				40,
			),
			("T4", "Screen the eastern flank", "@fa_2nd_recon", "Reconnaissance", "Medium", "Completed", 100),
			(
				"T5",
				"Hold the reserve behind Phase Line Blue",
				"@fa_1st_mech_coy",
				"Reserve",
				"Low",
				"Not Started",
				0,
			),
		],
		"forces": [
			("@fa_3rd_bde", "Main", "OPCON", 80),
			("@fa_5th_arty", "Support", "Support", 60),
			("@fa_2nd_recon", "Support", "TACON", 25),
			("@fa_1st_mech_coy", "Reserve", "OPCON", 20),
		],
		"append_targets": [
			("@tgt_km42_bridge", "Destroy", "Critical"),
			("@tgt_ammo_depot", "Neutralize", "High"),
			("@tgt_vehicle_park", "Deceive", "Low"),
		],
	},
	{
		"_key": "opord_iron_shield",
		"operation_name": "Iron Shield",
		"operation_type": "Defensive",
		"commanding_unit": "@fa_3rd_bde",
		"status": "Approved",
		"start_offset": 6,
		"length": 3,
		"objective": "<p>Hold the Tal Afar junction and keep the road open for resupply.</p>",
		"commander_intent": "<p>Trade space forward of the junction, but do not give up the junction itself.</p>",
		"concept_of_ops": "<p>12th Mechanized Battalion in the main defensive area, 9th Infantry delaying forward, artillery in general support.</p>",
		"evaluation_unit": "@unit_alpha",
		"_actions": ["Submit for Review", "Approve"],
		"phases": [
			("Phase 1 - Occupy", 1, "Occupy the defensive area", "All companies in position"),
			("Phase 2 - Delay", 2, "Delay forward of the junction", "Enemy reaches Phase Line Green"),
		],
		"tasks": [
			("T1", "Prepare the junction defences", "@fa_12th_bn", "Secure", "Critical", "In Progress", 55),
			(
				"T2",
				"Register artillery on the approaches",
				"@fa_5th_arty",
				"Support",
				"High",
				"Completed",
				100,
			),
			(
				"T3",
				"Coordinate the delay with 9th Battalion",
				"@fa_9th_bn",
				"Support",
				"Medium",
				"In Progress",
				30,
			),
		],
		"forces": [("@fa_3rd_bde", "Main", "OPCON", 90), ("@fa_9th_bn", "Support", "TACON", 40)],
		"append_targets": [("@tgt_fuel_farm", "Disrupt", "High")],
	},
	{
		"_key": "opord_steady_hand",
		"operation_name": "Steady Hand",
		"operation_type": "Stabilization",
		"commanding_unit": "@fa_log_bn",
		"status": "Planned",
		"start_offset": -5,
		"length": 10,
		"objective": "<p>Reopen the Baiji road and restore the supply corridor to the northern sector.</p>",
		"commander_intent": "<p>Slow, visible, and protected: the road stays open once it opens.</p>",
		"concept_of_ops": "<p>Engineers clear the route, military police hold the checkpoints, logistics runs the convoys.</p>",
		"evaluation_unit": "@unit_bravo",
		"_actions": [],
		"phases": [("Phase 1 - Clear", 1, "Clear the route", "Route declared open")],
		"tasks": [
			(
				"T1",
				"Clear the culverts along the Baiji road",
				"@fa_eng_spt",
				"Support",
				"High",
				"Not Started",
				0,
			),
			("T2", "Establish two checkpoints", "@fa_4th_inf_coy", "Secure", "Medium", "Not Started", 0),
		],
		"forces": [("@fa_log_bn", "Main", "OPCON", 50)],
		"append_targets": [],
	},
	{
		"_key": "opord_silent_falcon",
		"operation_name": "Silent Falcon",
		"operation_type": "Reconnaissance",
		"commanding_unit": "@fa_2nd_recon",
		"status": "Completed",
		"start_offset": 20,
		"length": 5,
		"objective": "<p>Confirm the enemy order of battle east of the river.</p>",
		"commander_intent": "<p>Eyes only - no engagement.</p>",
		"concept_of_ops": "<p>Dismounted patrols with UAV overwatch, reporting twice daily.</p>",
		"evaluation_unit": "@unit_alpha_recon",
		"_actions": ["Submit for Review", "Approve", "Activate", "Close"],
		"phases": [
			("Phase 1 - Insert", 1, "Insert patrols", "All patrols report in"),
			("Phase 2 - Observe", 2, "Observe and report", "Two reporting cycles complete"),
			("Phase 3 - Exfiltrate", 3, "Withdraw", "Patrols back at base"),
		],
		"tasks": [
			(
				"T1",
				"Insert three patrols across the river",
				"@fa_2nd_recon",
				"Reconnaissance",
				"High",
				"Completed",
				100,
			),
			("T2", "Maintain UAV overwatch", "@fa_2nd_recon", "Reconnaissance", "Medium", "Completed", 100),
		],
		"forces": [("@fa_2nd_recon", "Main", "OPCON", 30)],
		"append_targets": [("@tgt_relay_node", "Neutralize", "Medium")],
	},
	{
		"_key": "opord_bridgehead",
		"operation_name": "Bridgehead",
		"operation_type": "Transition",
		"commanding_unit": "@fa_9th_bn",
		"status": "Deferred",
		"start_offset": 2,
		"length": 2,
		"objective": "<p>Hand the crossing over to the follow-on force.</p>",
		"commander_intent": "<p>No gap in coverage during the handover.</p>",
		"concept_of_ops": "<p>Relief in place by 4th Infantry Company, then withdrawal of the advance party.</p>",
		"evaluation_unit": "@unit_bravo",
		"_actions": ["Submit for Review", "Reject"],
		"phases": [("Phase 1 - Relief", 1, "Relieve in place", "Handover signed")],
		"tasks": [
			("T1", "Hand over the crossing", "@fa_9th_bn", "Secure", "High", "Stalled", 20),
		],
		"forces": [("@fa_9th_bn", "Main", "OPCON", 45)],
		"append_targets": [],
	},
	{
		"_key": "opord_winter_ramp",
		"operation_name": "Winter Ramp",
		"operation_type": "Offensive",
		"commanding_unit": "@fa_1st_mech_coy",
		"status": "Cancelled",
		"start_offset": 15,
		"length": 1,
		"objective": "<p>Raid the fuel farm in the wadi.</p>",
		"commander_intent": "<p>Cancelled after the target was re-assessed as a decoy.</p>",
		"concept_of_ops": "<p>Company raid with artillery support.</p>",
		"evaluation_unit": "@unit_alpha",
		"_actions": ["Submit for Review", "Reject"],
		"phases": [("Phase 1 - Raid", 1, "Raid the farm", "Withdrawal complete")],
		"tasks": [
			("T1", "Rehearse the raid", "@fa_1st_mech_coy", "Attack", "High", "Cancelled", 0),
		],
		"forces": [("@fa_1st_mech_coy", "Main", "OPCON", 35)],
		"append_targets": [],
	},
]

for _spec in _OPORDERS:
	_start = at(_spec["start_offset"], hour=6)
	_end = _start + datetime.timedelta(days=_spec["length"])
	_record = {
		"_key": _spec["_key"],
		"operation_name": _spec["operation_name"],
		"naming_series": "OPORD-.YYYY.#####",
		"operation_type": _spec["operation_type"],
		"commanding_unit": _spec["commanding_unit"],
		"start_datetime": _start,
		"end_datetime": _end,
		"status": _spec["status"],
		"objective": _spec["objective"],
		"commander_intent": _spec["commander_intent"],
		"concept_of_ops": _spec["concept_of_ops"],
		"evaluation_unit": _spec["evaluation_unit"],
		"phases": [
			{
				"phase_name": name,
				"phase_order": order,
				"start_datetime": _start,
				"end_datetime": _end,
				"objective": objective,
				"trigger_condition": trigger,
			}
			for name, order, objective, trigger in _spec["phases"]
		],
		"tasks": [
			{
				"task_code": code,
				"task_description": description,
				"assigned_unit": unit,
				"task_type": task_type,
				"priority": priority,
				"status": status,
				"progress": progress,
				"start_datetime": _start,
				"due_datetime": _end,
				"depends_on": "T1" if code not in ("T1",) else "",
			}
			for code, description, unit, task_type, priority, status, progress in _spec["tasks"]
		],
		"assigned_forces": [
			{
				"force_arrangement": force,
				"role": role,
				"command_relationship": relationship,
				"commitment_pct": commitment,
			}
			for force, role, relationship, commitment in _spec["forces"]
		],
		"_actions": _spec["_actions"],
		"_match": {"operation_name": _spec["operation_name"]},
	}
	if _spec["append_targets"]:
		# the target rows point at documents that are inserted after the order:
		# appended in the patch phase (dataset.DEFERRED_LINKS)
		_record["_append"] = {
			"linked_targets": [
				{"target": target, "desired_effect": effect, "priority": priority}
				for target, effect, priority in _spec["append_targets"]
			]
		}
	OPERATIONS.setdefault("Operation Order", []).append(_record)


# ---------------------------------------------------------------------------
# Situation reports - a rolling picture, one per sector
# ---------------------------------------------------------------------------
_SITREPS = [
	(
		"sitrep_north_01",
		"@fa_3rd_bde",
		"Limited Contact",
		"Northern sector quiet except for patrol contacts along the river road.",
		"Eleven BMPs and two fuel bowsers moved north before first light.",
		"Clear, 24C, light wind from the north",
		["@fa_3rd_bde", "@fa_12th_bn", "@fa_5th_arty"],
		["@activity_patrol_01", "@activity_imagery_02"],
		2,
		["Submit for Review", "Validate", "Approve"],
	),
	(
		"sitrep_north_02",
		"@fa_9th_bn",
		"Heavy Contact",
		"Two companies in contact on the Tal Afar road; casualties evacuated.",
		"Enemy infantry with indirect fire support, at least two battalions.",
		"Dust haze, 31C, wind from the south",
		["@fa_9th_bn", "@fa_3rd_inf_coy", "@fa_4th_inf_coy"],
		["@activity_husn_04"],
		5,
		["Submit for Review", "Validate", "Approve", "Close"],
	),
	(
		"sitrep_recon_03",
		"@fa_2nd_recon",
		"Quiet",
		"No contact; patrols reporting on the enemy build-up east of the river.",
		"Enemy construction activity at the ammunition depot continues.",
		"Clear, 22C, calm",
		["@fa_2nd_recon", "@fa_1st_mech_coy"],
		["@activity_aerial_05"],
		7,
		["Submit for Review", "Validate"],
	),
	(
		"sitrep_anbar_04",
		"@fa_log_bn",
		"Limited Contact",
		"Supply corridor open; one vehicle damaged by an IED.",
		"Enemy presence along the Fallujah farm track.",
		"Overcast, 19C, light rain",
		["@fa_log_bn", "@fa_eng_spt"],
		["@activity_aerial_05"],
		9,
		["Submit for Review"],
	),
	(
		"sitrep_baiji_05",
		"@fa_4th_ad",
		"Critical",
		"Air defence battery lost contact with the sector headquarters for six hours.",
		"Enemy electronic warfare activity suspected in the Baiji corridor.",
		"Fog, 12C, no wind",
		["@fa_4th_ad", "@fa_4th_inf_coy"],
		["@activity_uav_08"],
		11,
		["Submit for Review", "Validate", "Approve"],
	),
]

for _index, (
	key,
	sector,
	status,
	friendly,
	enemy,
	weather,
	units,
	activities,
	offset,
	actions,
) in enumerate(_SITREPS):
	OPERATIONS.setdefault("Situation Report", []).append(
		{
			"_key": key,
			"naming_series": "SITREP-.YYYY.#####",
			"report_datetime": at(offset, hour=6 + _index * 3),
			"sector": sector,
			"overall_status": status,
			"friendly_summary": f"<p>{friendly}</p>",
			"enemy_summary": f"<p>{enemy}</p>",
			"weather": weather,
			"snapshot_lines": [
				{
					"force_arrangement": unit,
					"posture": ["Defend", "Delay", "Screen", "Consolidate", "Unlocated"][position % 5],
					"readiness_snapshot": 60 + _index * 5 + position * 3,
					"latitude": 36.0 + position * 0.05,
					"longitude": 43.0 + position * 0.07,
					"strength_pct": 90 - _index * 4 - position * 2,
					"contact_status": ["In Contact", "Out of Contact", "Encircled", "Surrounded"][
						(_index + position) % 4
					],
					"notes": "Snapshot taken from the unit's last reported state",
					"previous_posture": ["Reserve", "Reorganize", "Guard", "Ambush"][position % 4],
				}
				for position, unit in enumerate(units)
			],
			"linked_activities": [
				{"linked_activity": activity, "activity_side": "@side_ground", "the_topic": t}
				for activity, t in zip(
					activities,
					["Patrol contact", "Imagery of the depot", "Supply corridor check"],
				)
			],
			"map_snapshot_hash": f"snap-{key}",
			"evaluation_unit": ["@unit_alpha", "@unit_bravo"][_index % 2],
			"_actions": actions,
			"_match": {"map_snapshot_hash": f"snap-{key}"},
		}
	)


# ---------------------------------------------------------------------------
# Threat assessments - one per threat level
# ---------------------------------------------------------------------------
_THREATS = [
	(
		"threat_high_north",
		"@fa_3rd_bde",
		"High",
		"Enemy attacks across the river road to cut the northern axis.",
		"A full divisional attack with artillery preparation on the junction.",
		[
			("Armoured counterattack", 4, 4, 3, "@fa_12th_bn"),
			("Artillery suppression", 5, 3, 4, "@fa_5th_arty"),
			("Engineer obstacle belt", 3, 3, 5, "@fa_eng_spt"),
		],
		2,
		["Submit for Review", "Validate", "Approve"],
	),
	(
		"threat_critical_baiji",
		"@fa_4th_ad",
		"Critical",
		"Enemy special forces raid on the air defence battery.",
		"Coordinated raid with electronic jamming and a diversion in the north.",
		[
			("Special forces raid", 5, 5, 4, "@fa_4th_ad"),
			("Electronic jamming", 5, 4, 5, "@fa_4th_inf_coy"),
		],
		4,
		["Submit for Review", "Validate", "Approve", "Close"],
	),
	(
		"threat_medium_anbar",
		"@fa_9th_bn",
		"Medium",
		"Harassment of the supply corridor with IEDs.",
		"Sustained interdiction of the Fallujah road.",
		[
			("IED interdiction", 3, 4, 3, "@fa_log_bn"),
			("Sniper harassment", 2, 3, 4, "@fa_3rd_inf_coy"),
		],
		6,
		["Submit for Review", "Validate"],
	),
	(
		"threat_low_south",
		"@fa_log_bn",
		"Low",
		"Opportunistic looting of supply points.",
		"Small team raids on isolated checkpoints.",
		[("Looting of supply points", 1, 2, 3, "@fa_log_bn")],
		10,
		[],
	),
]

for _index, (key, sector, level, likely, dangerous, lines, offset, actions) in enumerate(_THREATS):
	OPERATIONS.setdefault("Threat Assessment", []).append(
		{
			"_key": key,
			"naming_series": "THR-.YYYY.#####",
			"sector": sector,
			"assessment_date": date_ago(offset),
			"overall_threat_level": level,
			"most_likely_coa": f"<p>{likely}</p>",
			"most_dangerous_coa": f"<p>{dangerous}</p>",
			"threat_lines": [
				{
					"threat_factor": factor,
					"capability": capability,
					"intent": intent,
					"opportunity": opportunity,
					"affected_unit": unit,
				}
				for factor, capability, intent, opportunity, unit in lines
			],
			"evaluation_unit": ["@unit_alpha", "@unit_bravo"][_index % 2],
			"_actions": actions,
			"_match": {"sector": sector, "overall_threat_level": level},
		}
	)


# ---------------------------------------------------------------------------
# Cancelled and draft copies
#
# Cancelling is a framework action, not a workflow transition - the workflows
# this app ships have no ``Cancelled`` state.  One document of each type is
# therefore inserted, submitted and cancelled, which is what exercises
# ``on_cancel`` and the cancelled desk views.
# ---------------------------------------------------------------------------
OPERATIONS["Intel Report"].append(
	{
		"_key": "intel_cancelled_09",
		"subject": "Sighting of a convoy at the Sinjar road checkpoint (withdrawn)",
		"naming_series": "INT-.YYYY.#####",
		"report_datetime": at(7, hour=11),
		"source_type": "HUMINT",
		"reliability": "D",
		"credibility": "5",
		"observed_force": "@fa_9th_bn",
		"location": geojson("geo_sinjar_road"),
		"governorate": "@gov_nineveh",
		"directorate": "@dir_sinjar",
		"insulation": "@ins_mosul_north",
		"details": "<p>Withdrawn: the source was reporting a friendly convoy.</p>",
		"source_daily_activity": "@activity_border_06",
		"evaluation_unit": "@unit_bravo",
		"_docstatus": 2,
	}
)

OPERATIONS["Operation Order"].append(
	{
		"_key": "opord_cancelled_07",
		"operation_name": "Cold Anvil",
		"naming_series": "OPORD-.YYYY.#####",
		"operation_type": "Transition",
		"commanding_unit": "@fa_4th_inf_coy",
		"start_datetime": at(18, hour=6),
		"end_datetime": at(17, hour=18),
		"status": "Cancelled",
		"objective": "<p>Relieve the checkpoint and hand it to the border guard.</p>",
		"commander_intent": "<p>Cancelled when the border guard rotation slipped a month.</p>",
		"concept_of_ops": "<p>Relief in place, then withdrawal.</p>",
		"evaluation_unit": "@unit_bravo",
		"phases": [
			{
				"phase_name": "Phase 1 - Relief",
				"phase_order": 1,
				"start_datetime": at(18, hour=6),
				"end_datetime": at(17, hour=18),
				"objective": "Handover complete",
			}
		],
		"tasks": [
			{
				"task_code": "T1",
				"task_description": "Prepare the handover file",
				"assigned_unit": "@fa_4th_inf_coy",
				"task_type": "Support",
				"priority": "Low",
				"status": "Cancelled",
				"progress": 0,
			}
		],
		"assigned_forces": [
			{
				"force_arrangement": "@fa_4th_inf_coy",
				"role": "Main",
				"command_relationship": "OPCON",
				"commitment_pct": 20,
			}
		],
		"_docstatus": 2,
	}
)

OPERATIONS["Situation Report"].append(
	{
		"_key": "sitrep_cancelled_06",
		"sector": "@fa_2nd_recon",
		"naming_series": "SITREP-.YYYY.#####",
		"report_datetime": at(13, hour=7),
		"overall_status": "Quiet",
		"friendly_summary": "<p>Withdrawn: filed against the wrong sector.</p>",
		"enemy_summary": "<p>No enemy activity reported.</p>",
		"weather": "Clear, 18C, calm",
		"snapshot_lines": [
			{
				"force_arrangement": "@fa_2nd_recon",
				"readiness_snapshot": 95,
				"strength_pct": 95,
				"contact_status": "Out of Contact",
			}
		],
		"map_snapshot_hash": "snap-cancelled-06",
		"evaluation_unit": "@unit_alpha_recon",
		"_docstatus": 2,
		"_match": {"map_snapshot_hash": "snap-cancelled-06"},
	}
)

OPERATIONS["Threat Assessment"].append(
	{
		"_key": "threat_cancelled_05",
		"sector": "@fa_5th_arty",
		"naming_series": "THR-.YYYY.#####",
		"assessment_date": date_ago(14),
		"overall_threat_level": "Low",
		"most_likely_coa": "<p>Withdrawn: superseded by the divisional assessment.</p>",
		"most_dangerous_coa": "<p>Counter-battery fire on the gun line.</p>",
		"threat_lines": [
			{
				"threat_factor": "Counter-battery fire",
				"capability": 2,
				"intent": 1,
				"opportunity": 2,
				"affected_unit": "@fa_5th_arty",
			}
		],
		"evaluation_unit": "@unit_alpha_fires",
		"_docstatus": 2,
		"_match": {"sector": "@fa_5th_arty", "overall_threat_level": "Low"},
	}
)


# ---------------------------------------------------------------------------
# Casualty reports - enemy losses, all four casualty types
# ---------------------------------------------------------------------------
_CASUALTIES = [
	(
		"casrep_9th_bn",
		"@fa_9th_bn",
		"Artillery strike on the forward position at first light.",
		[("KIA", 7, "@p_salim"), ("WIA", 19, "@p_ali"), ("MIA", 2, None), ("POW", 1, None)],
		[("Equipment Serviceability", "BMP-2 infantry fighting vehicle", 3)],
		3,
	),
	(
		"casrep_3rd_coy",
		"@fa_3rd_inf_coy",
		"Contact on the Tal Afar road; two vehicles destroyed.",
		[("KIA", 3, "@p_salim"), ("WIA", 11, None)],
		[("Equipment Serviceability", "M1117 armoured car", 2), ("Mobility / Transport", "Fuel tanker", 1)],
		5,
	),
	(
		"casrep_12th_bn",
		"@fa_12th_bn",
		"IED strike on the resupply convoy.",
		[("KIA", 1, None), ("WIA", 6, "@p_ali")],
		[("Equipment Serviceability", "MT-LB carrier", 1)],
		8,
	),
	(
		"casrep_4th_coy",
		"@fa_4th_inf_coy",
		"Night raid on the checkpoint; prisoners taken.",
		[("KIA", 0, None), ("WIA", 4, None), ("POW", 3, None)],
		[("Equipment Serviceability", "Machine gun position", 2)],
		11,
	),
]

for _index, (key, force, notes, personnel, equipment, offset) in enumerate(_CASUALTIES):
	OPERATIONS.setdefault("Casualty Report", []).append(
		{
			"_key": key,
			"naming_series": "CAS-.YYYY.#####",
			"report_datetime": at(offset, hour=7 + _index),
			"force_arrangement": force,
			"personnel_lines": [
				{
					"casualty_type": casualty_type,
					"count": count,
					"personality": person,
					"notes": f"{count} {casualty_type} confirmed by the medical officer",
				}
				for casualty_type, count, person in personnel
			],
			"equipment_lines": [
				{
					"readiness_metric": metric,
					"item_name": item,
					"quantity_lost": quantity,
					"notes": "Written off by the technical officer",
				}
				for metric, item, quantity in equipment
			],
			"notes": f"<p>{notes}</p>",
			"evaluation_unit": ["@unit_bravo", "@unit_bravo_manoeuvre", "@unit_alpha", "@unit_bravo"][
				_index % 4
			],
			"_docstatus": 1,
			"_match": {"force_arrangement": force},
		}
	)


OPERATIONS["Casualty Report"].append(
	{
		"_key": "casrep_draft_05",
		"naming_series": "CAS-.YYYY.#####",
		"report_datetime": at(1, hour=6, minute=30),
		"force_arrangement": "@fa_1st_mech_coy",
		"personnel_lines": [
			{"casualty_type": "WIA", "count": 2, "notes": "Still being verified with the medical officer"}
		],
		"notes": "<p>Draft: figures not yet confirmed.</p>",
		"evaluation_unit": "@unit_alpha",
		"_match": {"force_arrangement": "@fa_1st_mech_coy"},
	}
)

OPERATIONS["Casualty Report"].append(
	{
		"_key": "casrep_cancelled_06",
		"naming_series": "CAS-.YYYY.#####",
		"report_datetime": at(9, hour=9),
		"force_arrangement": "@fa_4th_ad",
		"personnel_lines": [
			{"casualty_type": "KIA", "count": 1, "notes": "Withdrawn: the casualty was from a different unit"}
		],
		"notes": "<p>Cancelled after the unit corrected the report.</p>",
		"evaluation_unit": "@unit_north",
		"_docstatus": 2,
		"_match": {"force_arrangement": "@fa_4th_ad"},
	}
)
