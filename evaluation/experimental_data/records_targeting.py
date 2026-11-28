# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - the targeting folder.

Twelve targets that between them exercise the whole targeting model:

* every seeded target type and both levels of target category (the four
  sub-categories the dataset adds under the seeded groups)
* CARVER scores from 1 to 5, including one deliberately weak target that stays
  at ``Low`` priority
* all four priority bands, all three confidence levels, all six source
  reliabilities
* BDA in every damage state, including a restrike
* workflow states Draft, Validated, Approved, Rejected and Closed
* one amended target that carries the original as ``amended_from``
"""

from __future__ import annotations

from evaluation.experimental_data.clock import at, date_ago

TARGETING: dict[str, list[dict]] = {}

CARVER = (
	"Criticality",
	"Accessibility",
	"Recuperability",
	"Vulnerability",
	"Effect",
	"Recognizability",
)

_TARGETS = [
	# key, name, category, type, confidence, reliability, carver, coords, tst, intel, actions
	(
		"tgt_ammo_depot",
		"Ammunition Depot Alpha",
		"Fire Support",
		"Ammunition Depot",
		"High",
		"A",
		(5, 4, 2, 5, 5, 4),
		(36.352, 43.146),
		False,
		"@intel_imagery_01",
		["Validate", "Approve"],
	),
	(
		"tgt_cmd_post",
		"Command Post Bravo",
		"Command and Control",
		"Command Post",
		"High",
		"B",
		(5, 3, 3, 4, 5, 3),
		(36.341, 43.129),
		True,
		"@intel_sigint_02",
		["Validate", "Approve", "Close"],
	),
	(
		"tgt_km42_bridge",
		"Bridge at Kilometre 42",
		"Transportation",
		"Bridge",
		"Medium",
		"C",
		(3, 5, 2, 3, 4, 5),
		(36.322, 41.864),
		False,
		"@intel_patrol_03",
		["Validate"],
	),
	(
		"tgt_fuel_farm",
		"Fuel Storage Farm - Wadi Hajar",
		"Logistics and Sustainment",
		"Fuel Depot",
		"High",
		"A",
		(4, 3, 4, 5, 5, 4),
		(35.335, 43.773),
		False,
		"@intel_imagery_01",
		["Validate", "Approve"],
	),
	(
		"tgt_radar_site",
		"Early Warning Radar Site",
		"Air Defence",
		"Radar Site",
		"Medium",
		"B",
		(4, 2, 3, 4, 4, 3),
		(35.468, 44.392),
		True,
		"@intel_sigint_02",
		["Validate", "Reject"],
	),
	(
		"tgt_arty_bty",
		"Artillery Battery in the Orchard",
		"Fire Support",
		"Artillery Battery",
		"High",
		"B",
		(4, 4, 3, 5, 4, 5),
		(34.598, 43.678),
		True,
		"@intel_husn_04",
		["Validate", "Approve", "Close"],
	),
	(
		"tgt_relay_node",
		"Radio Relay on the Ridge",
		"Communications",
		"Communications Node",
		"Medium",
		"D",
		(3, 3, 3, 3, 3, 3),
		(36.372, 42.451),
		False,
		"@intel_osint_05",
		[],
	),
	(
		"tgt_vehicle_park",
		"Vehicle Park - Sinjar Road",
		"Logistics and Sustainment",
		"Vehicle Park",
		"Low",
		"E",
		(2, 4, 2, 3, 2, 4),
		(36.322, 41.864),
		False,
		"@intel_osint_05",
		[],
	),
	(
		"tgt_ad_battery",
		"Air Defence Battery - Baiji",
		"Air Defence",
		"Air Defence Battery",
		"High",
		"A",
		(5, 3, 4, 5, 5, 3),
		(34.932, 43.493),
		True,
		"@intel_imagery_01",
		["Validate", "Approve"],
	),
	(
		"tgt_troop_conc",
		"Troop Concentration - Fallujah North",
		"Personnel Concentrations",
		"Troop Concentration",
		"Medium",
		"C",
		(3, 4, 2, 4, 3, 4),
		(33.381, 43.771),
		False,
		"@intel_aerial_06",
		["Validate", "Approve", "Close"],
	),
	(
		"tgt_water_plant",
		"Water Treatment Plant - Samarra",
		"Infrastructure",
		"Water Treatment Plant",
		"Low",
		"F",
		(1, 2, 1, 2, 2, 3),
		(34.198, 43.874),
		False,
		None,
		[],
	),
	(
		"tgt_hq_alt",
		"Headquarters - Alternative Site",
		"Command and Control",
		"Headquarters",
		"Medium",
		"B",
		(4, 3, 4, 3, 4, 2),
		(36.358, 43.083),
		False,
		"@intel_sigint_02",
		["Validate", "Approve", "Close"],
	),
]

_BDA = {
	"tgt_ammo_depot": ("Destroyed", True, "@activity_patrol_01"),
	"tgt_cmd_post": ("Severe", False, "@activity_sigint_03"),
	"tgt_km42_bridge": ("Moderate", True, None),
	"tgt_fuel_farm": ("Severe", True, "@activity_uav_08"),
	"tgt_radar_site": ("No Damage", True, None),
	"tgt_arty_bty": ("Destroyed", False, "@activity_husn_04"),
	"tgt_ad_battery": ("Light", False, None),
	"tgt_troop_conc": ("Moderate", False, "@activity_aerial_05"),
}

_CATEGORY_OVERRIDES = {
	"tgt_km42_bridge": "@tcat_bridges",
	"tgt_fuel_farm": "@tcat_fuel_farm",
	"tgt_radar_site": "@tcat_relay",
	"tgt_relay_node": "@tcat_relay",
	"tgt_water_plant": "@tcat_substations",
}

for _index, (
	key,
	name,
	category,
	target_type,
	confidence,
	reliability,
	carver,
	(latitude, longitude),
	is_tst,
	intel_source,
	actions,
) in enumerate(_TARGETS):
	_record: dict = {
		"_key": key,
		"target_name": name,
		"target_category": _CATEGORY_OVERRIDES.get(key, category),
		"target_type": target_type,
		"is_tst": 1 if is_tst else 0,
		"latitude": latitude,
		"longitude": longitude,
		"mgrs": f"38S {['MB', 'LC', 'MC', 'MD', 'ME'][_index % 5]} {2000 + _index * 311} {3000 + _index * 173}",
		"confidence": confidence,
		"source_reliability": reliability,
		"intel_source": intel_source,
		# which cell owns the target: the field the Evaluation Unit connections tab and
		# the row-level scope both read
		"evaluation_unit": ["@unit_alpha_recon", "@unit_alpha_fires", "@unit_bravo_manoeuvre"][_index % 3],
		# the operation this target was nominated for (patched after the order exists)
		"operation_order": {
			"tgt_km42_bridge": "@opord_sword_north",
			"tgt_ammo_depot": "@opord_sword_north",
			"tgt_vehicle_park": "@opord_sword_north",
			"tgt_fuel_farm": "@opord_iron_shield",
			"tgt_relay_node": "@opord_silent_falcon",
		}.get(key),
		"carver_lines": [
			{
				"criterion": criterion,
				"score": score,
				"notes": f"{criterion} scored {score} by the targeting board",
			}
			for criterion, score in zip(CARVER, carver)
		],
	}

	if _BDA.get(key):
		damage, restrike, activity = _BDA[key]
		_record["bda_lines"] = [
			{
				"assessment_datetime": at(2 + _index % 3, hour=15),
				"damage_level": damage,
				"assessed_by": ["@p_qadhi", "@p_ibrahim", "@p_zahra", "@p_rania"][_index % 4],
				"linked_activity": activity,
				"restrike_needed": 1 if restrike else 0,
				"notes": f"Battle damage assessed as {damage.lower()} from post-strike imagery.",
			},
			*(
				[
					{
						"assessment_datetime": at(1, hour=9),
						"damage_level": ["Light", "Moderate", "Severe"][_index % 3],
						"assessed_by": "@p_zahra",
						"restrike_needed": 0,
						"notes": "Follow-up assessment 24 hours later confirmed the earlier reading.",
					}
				]
				if _index % 3 == 0
				else []
			),
		]

	if actions:
		_record["_actions"] = actions
		_record["status_log"] = [
			{
				"changed_on": at(4 + _index, hour=11),
				"from_status": "",
				"to_status": "Draft",
				"changed_by": "Administrator",
				"remarks": "Target nominated from intel reporting",
			}
		]
		if "Validate" in actions:
			_record["status_log"].append(
				{
					"changed_on": at(3 + _index, hour=9),
					"from_status": "Draft",
					"to_status": "Validated",
					"changed_by": "Administrator",
					"remarks": "CARVER checked against imagery",
				}
			)

	TARGETING.setdefault("Target", []).append(_record)


#: one amended target - the original stays closed, the amendment carries it
TARGETING.setdefault("Target", []).append(
	{
		"_key": "tgt_ammo_depot_amend",
		"target_name": "Ammunition Depot Alpha (amended - second bunker)",
		"target_category": "Fire Support",
		"target_type": "Ammunition Depot",
		"is_tst": 0,
		"latitude": 36.3535,
		"longitude": 43.1472,
		"mgrs": "38S MB 4530 7841",
		"confidence": "High",
		"source_reliability": "A",
		"intel_source": "@intel_imagery_01",
		"evaluation_unit": "@unit_alpha_fires",
		"amended_from": "@tgt_ammo_depot",
		"carver_lines": [
			{"criterion": "Criticality", "score": 5},
			{"criterion": "Accessibility", "score": 4},
			{"criterion": "Recuperability", "score": 3},
			{"criterion": "Vulnerability", "score": 5},
			{"criterion": "Effect", "score": 4},
			{"criterion": "Recognizability", "score": 4},
		],
		"_actions": ["Validate"],
		"_match": {"target_name": "Ammunition Depot Alpha (amended - second bunker)"},
		"status_log": [
			{
				"changed_on": date_ago(1),
				"from_status": "Closed",
				"to_status": "Draft",
				"changed_by": "Administrator",
				"remarks": "Amended to add the second bunker found on the follow-up imagery",
			}
		],
	}
)
