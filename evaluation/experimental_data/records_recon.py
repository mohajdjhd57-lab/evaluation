# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - daily reconnaissance activity.

Ten observations straight off the patrol and collection nets.  They are the
app's entry point: submitting one fans out into an intel report, a drafted
target, entity extraction and a data-review queue entry, so these records are
what makes the rest of the pipeline look lived-in.

Coverage notes:

* all three ``spread_type`` values, readiness deltas in both directions
* every ``augmentation_and_reduction_div`` value
* drafts, submitted and one cancelled observation
* workflow states Draft, Pending Review, Validated, Approved, Rejected, Closed
* one amendment (``amended_from``) of an observation that was mis-logged
"""

from __future__ import annotations

import json

from evaluation.experimental_data.clock import at, date_ago

RECON: dict[str, list[dict]] = {}


def _spread_map(latitude: float, longitude: float) -> str:
	"""A GeoJSON point as a string: ``spread_map`` is a ``Geolocation`` field."""
	return json.dumps(
		{
			"type": "FeatureCollection",
			"features": [
				{
					"type": "Feature",
					"properties": {"source": "field report"},
					"geometry": {"type": "Point", "coordinates": [longitude, latitude]},
				}
			],
		},
		separators=(",", ":"),
	)


def _readiness(item: str, group: str, baseline: float, adjustment: float, metric: str) -> dict:
	return {
		"readiness_metric": metric,
		"item_name": item,
		"item_group": group,
		"baseline": baseline,
		"adjustment": adjustment,
		"resulting": round(baseline + adjustment, 2),
		"notes": "Delta from the unit's last consolidated readiness state",
	}


_ACTIVITIES = [
	{
		"_key": "activity_patrol_01",
		"the_topic": "Convoy of twelve BMPs moving north on Highway 5",
		"activity_side": "@side_ground",
		"military_division": "@fa_3rd_bde",
		"military_divisions_name": "@md_6th_bde",
		"activity_worker": "@worker_group_2",
		"activity_reporter": "@rep_hassan",
		"start_of_event": date_ago(6),
		"public_activity": "@pub_patrol",
		"insulation": "@ins_mosul_north",
		"governorate_name": "@gov_nineveh",
		"directorate_name": "@dir_mosul",
		"latitude": 36.335,
		"longitude": 43.117,
		"generates_intel": 1,
		"generates_target": 1,
		"_actions": ["Submit for Review", "Validate", "Approve"],
		"text_summary": "Patrol 2/3 counted twelve BMP-2 moving north at first light, spaced 80 m apart.",
		"notes": "Counted twice; the second count matched.",
		"readiness_changes": [
			_readiness("Manning level", "Personnel", 86, -4, "Personnel Strength"),
			_readiness("Serviceable vehicles", "Equipment", 81, -2, "Equipment Serviceability"),
			_readiness("Rounds on hand", "Equipment", 90, 5, "Ammunition Stocks"),
		],
		"spread_changes": [
			{
				"spread_type": "Geographic",
				"latitude": "36.335",
				"longitude": "43.117",
				"category": "Main position",
				"governorate_name": "@gov_nineveh",
				"directorate_name": "@dir_mosul",
				"notes": "Convoy axis along the river road",
			},
			{
				"spread_type": "Tactic",
				"latitude": "36.341",
				"longitude": "43.129",
				"category": "Defend",
				"governorate_name": "@gov_nineveh",
				"directorate_name": "@dir_mosul",
				"notes": "Battalion still in prepared positions",
			},
		],
		"operation_task_links": [
			{
				"operation_task_row": "T1",
				"task_code": "T1",
				"task_description": "Occupy defensive positions along the ridge",
				"contribution_pct": 60,
			},
			{
				"operation_task_row": "T2",
				"task_code": "T2",
				"task_description": "Prepare counter-battery fire plan",
				"contribution_pct": 15,
			},
		],
	},
	{
		"_key": "activity_imagery_02",
		"the_topic": "New revetments under construction at the ammunition depot",
		"activity_side": "@side_aerial",
		"military_division": "@fa_5th_arty",
		"military_divisions_name": "@md_9th_armd",
		"activity_worker": "@worker_uav",
		"activity_reporter": "@rep_layla",
		"start_of_event": date_ago(5),
		"public_activity": "@pub_overflight",
		"insulation": "@ins_tikrit_south",
		"governorate_name": "@gov_nineveh",
		"directorate_name": "@dir_tal_afar",
		"latitude": 36.352,
		"longitude": 43.146,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review", "Validate"],
		"text_summary": "UAV imagery shows four new revetments and a bunker extension on the depot's north edge.",
		"extraction_summary": "Two locations, one unit reference, one target candidate",
		"entity_extraction_done": 1,
		"readiness_changes": [
			_readiness("Serviceable vehicles", "Equipment", 88, -6, "Equipment Serviceability"),
		],
		"spread_changes": [
			{
				"spread_type": "Management",
				"latitude": "36.352",
				"longitude": "43.146",
				"category": "Depot",
				"governorate_name": "@gov_nineveh",
				"directorate_name": "@dir_tal_afar",
				"notes": "Construction activity implies a sustained presence",
			}
		],
	},
	{
		"_key": "activity_sigint_03",
		"the_topic": "Burst transmission from the brigade command net",
		"activity_side": "@side_technical",
		"military_division": "@fa_12th_bn",
		"military_divisions_name": "@md_9th_armd",
		"activity_worker": "@worker_signals",
		"activity_reporter": "@rep_karim",
		"start_of_event": date_ago(4),
		"public_activity": "@pub_checkpoint",
		"insulation": "@ins_mosul_north",
		"governorate_name": "@gov_nineveh",
		"directorate_name": "@dir_mosul",
		"latitude": 36.341,
		"longitude": 43.129,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review", "Validate", "Approve"],
		"text_summary": "Three-minute burst on the brigade command net, direction finding narrows the origin to the orchard.",
		"readiness_changes": [
			_readiness("Signal discipline", "General", 80, 3, "Communications Integrity"),
		],
		"spread_changes": [
			{
				"spread_type": "Geographic",
				"latitude": "36.341",
				"longitude": "43.129",
				"category": "Command post",
				"governorate_name": "@gov_nineveh",
				"directorate_name": "@dir_mosul",
				"notes": "Likely command post location",
			}
		],
	},
	{
		"_key": "activity_husn_04",
		"the_topic": "Source reports a fuel truck shuttle to the wadi farm",
		"activity_side": "@side_husn",
		"military_division": "@fa_9th_bn",
		"military_divisions_name": "@md_6th_bde",
		"activity_worker": "@worker_husn",
		"activity_reporter": "@rep_nadia",
		"start_of_event": date_ago(3),
		"public_activity": "@pub_convoy",
		"insulation": "@ins_hawija_west",
		"governorate_name": "@gov_kirkuk",
		"directorate_name": "@dir_hawija",
		"latitude": 35.335,
		"longitude": 43.773,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review", "Validate", "Approve", "Close"],
		"text_summary": "Source B-17 reports three fuel trucks a day entering the wadi farm, always before noon.",
		"readiness_changes": [
			_readiness("Fuel reserves", "General", 62, -8, "Fuel Reserves"),
		],
		"spread_changes": [
			{
				"spread_type": "Tactic",
				"latitude": "35.335",
				"longitude": "43.773",
				"category": "Reorganize",
				"governorate_name": "@gov_kirkuk",
				"directorate_name": "@dir_hawija",
				"notes": "Rear area activity behind the forward line",
			}
		],
	},
	{
		"_key": "activity_aerial_05",
		"the_topic": "Troop carriers parked in the Fallujah farm compound",
		"activity_side": "@side_aerial",
		"military_division": "@fa_3rd_inf_coy",
		"military_divisions_name": "@md_6th_bde",
		"activity_worker": "@worker_uav",
		"activity_reporter": "@rep_layla",
		"start_of_event": date_ago(3),
		"public_activity": "@pub_overflight",
		"insulation": "@ins_ramadi_east",
		"governorate_name": "@gov_anbar",
		"directorate_name": "@dir_fallujah",
		"latitude": 33.381,
		"longitude": 43.771,
		"generates_intel": 0,
		"generates_target": 1,
		"_actions": ["Submit for Review", "Validate", "Approve"],
		"text_summary": "Eleven troop carriers under camouflage netting, no movement during a 40-minute orbit.",
		"readiness_changes": [
			_readiness("Manning level", "Personnel", 61, -6, "Personnel Strength"),
		],
		"spread_changes": [
			{
				"spread_type": "Geographic",
				"latitude": "33.381",
				"longitude": "43.771",
				"category": "Concentration",
				"governorate_name": "@gov_anbar",
				"directorate_name": "@dir_fallujah",
				"notes": "Concentration of transport in a farm compound",
			}
		],
	},
	{
		"_key": "activity_border_06",
		"the_topic": "Foot traffic across the border track after dark",
		"activity_side": "@side_border",
		"military_division": "@fa_4th_inf_coy",
		"military_divisions_name": "@md_6th_bde",
		"activity_worker": "@worker_border",
		"activity_reporter": "@rep_tariq",
		"start_of_event": date_ago(2),
		"public_activity": "@pub_checkpoint",
		"insulation": "@ins_hawija_west",
		"governorate_name": "@gov_kirkuk",
		"directorate_name": "@dir_hawija",
		"latitude": 35.335,
		"longitude": 43.760,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review"],
		"text_summary": "Observation post 12 counted nine crossings on the border track between 22:00 and 02:00.",
		"readiness_changes": [
			_readiness("Manning level", "Personnel", 70, -3, "Personnel Strength"),
		],
	},
	{
		"_key": "activity_osint_07",
		"the_topic": "Local radio claims a curfew in the northern districts",
		"activity_side": "@side_osint",
		"military_division": "@fa_2nd_mech_coy",
		"military_divisions_name": "@md_9th_armd",
		"activity_worker": "@worker_husn",
		"activity_reporter": "@rep_nadia",
		"start_of_event": date_ago(8),
		"public_activity": "@pub_patrol",
		"governorate_name": "@gov_salah_aldin",
		"directorate_name": "@dir_samarra",
		"latitude": 34.198,
		"longitude": 43.874,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review", "Reject"],
		"text_summary": "Open source monitoring found a local radio bulletin announcing a curfew; no second source.",
		"notes": "Rejected: single source, no corroboration.",
	},
	{
		"_key": "activity_uav_08",
		"the_topic": "Relay mast antenna array extended on the ridge",
		"activity_side": "@side_aerial",
		"military_division": "@fa_4th_ad",
		"military_divisions_name": "@md_9th_armd",
		"activity_worker": "@worker_uav",
		"activity_reporter": "@rep_layla",
		"start_of_event": date_ago(9),
		"public_activity": "@pub_overflight",
		"governorate_name": "@gov_salah_aldin",
		"directorate_name": "@dir_baiji",
		"latitude": 34.932,
		"longitude": 43.493,
		"generates_intel": 0,
		"generates_target": 0,
		"_docstatus": 2,
		"text_summary": "Antenna array on the ridge looked extended; later imagery showed the same configuration as last month.",
		"notes": "Cancelled - the observation was a false positive.",
	},
	{
		"_key": "activity_patrol_09",
		"the_topic": "Checkpoint moved 400 m south of the junction",
		"activity_side": "@side_ground",
		"military_division": "@fa_1st_mech_coy",
		"military_divisions_name": "@md_9th_armd",
		"activity_worker": "@worker_group_2",
		"activity_reporter": "@rep_hassan",
		"start_of_event": date_ago(12),
		"public_activity": "@pub_checkpoint",
		"governorate_name": "@gov_nineveh",
		"directorate_name": "@dir_tal_afar",
		"latitude": 36.372,
		"longitude": 42.451,
		"generates_intel": 1,
		"generates_target": 0,
		"_actions": ["Submit for Review", "Validate", "Approve"],
		"text_summary": "The checkpoint that sat at the junction is now 400 m south, with two extra vehicle positions.",
		"readiness_changes": [
			_readiness("Manning level", "Personnel", 78, 4, "Personnel Strength"),
		],
	},
	{
		"_key": "activity_patrol_01_amend",
		"the_topic": "Convoy of twelve BMPs moving north on Highway 5 (amended count)",
		"activity_side": "@side_ground",
		"military_division": "@fa_3rd_bde",
		"military_divisions_name": "@md_6th_bde",
		"activity_worker": "@worker_group_2",
		"activity_reporter": "@rep_hassan",
		"start_of_event": date_ago(6),
		"public_activity": "@pub_patrol",
		"governorate_name": "@gov_nineveh",
		"directorate_name": "@dir_mosul",
		"latitude": 36.335,
		"longitude": 43.117,
		"generates_intel": 0,
		"generates_target": 0,
		"amended_from": "@activity_patrol_01",
		"text_summary": "Re-counted with the patrol log: fourteen vehicles, not twelve.",
		"notes": "Amendment of activity_patrol_01 after the patrol log was reconciled.",
	},
]

_UNITS = ["@unit_alpha", "@unit_alpha_recon", "@unit_bravo", "@unit_bravo_manoeuvre"]

for _index, _activity in enumerate(_ACTIVITIES):
	# ``latitude``/``longitude`` only exist here as a convenience for the map
	# preview - Daily Activities has no such fields, the coordinates live in
	# ``spread_map`` and ``spread_changes``
	_record = {key: value for key, value in _activity.items() if key not in ("latitude", "longitude")}
	_record.setdefault("evaluation_unit", _UNITS[_index % len(_UNITS)])
	_record.setdefault("date", at(1 + _index, hour=14))
	_record.setdefault("naming_series", "DA-ACTIV.-.#####")
	_record.setdefault("creator_of_the_report", "Administrator")
	_record.setdefault("text", _activity.get("text_summary", ""))
	_record.setdefault("today", _activity["start_of_event"].strftime("%A"))
	_record.setdefault("insulation_name", "Northern sector insulation")
	_record.setdefault(
		"spread_map",
		_spread_map(_activity.get("latitude") or 36.3, _activity.get("longitude") or 43.1),
	)
	_record.setdefault("augmentation_and_reduction_div", ["Normal", "Enhanced", "Reduced"][_index % 3])
	if _record["_key"] in ("activity_patrol_01", "activity_patrol_09"):
		_record.setdefault("operation_order", "@opord_sword_north")
	if _record["_key"] == "activity_patrol_01":
		_record.setdefault("operation_task", "T1")
		# a *docname*, not the label: ``after_submit_activity`` copies this value into
		# ``Intel Report.linked_target``, which is a Link.  Targets are named by series,
		# so "Ammunition Depot Alpha" is not a document - it is ``tgt_ammo_depot``'s label.
		_record.setdefault("linked_target", "@tgt_ammo_depot")
		_record.setdefault("situation_report", "@sitrep_north_01")
	if _record["_key"] == "activity_aerial_05":
		_record.setdefault("situation_report", "@sitrep_recon_03")
	RECON.setdefault("Daily Activities", []).append(_record)
