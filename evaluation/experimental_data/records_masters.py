# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - the master and lookup layer.

Everything a field officer has to set up before there is a battlefield: the
evaluation directorate's own structure, the geography, the map layers, the
reconnaissance sides, and the small controlled vocabularies the app ships
without.

The heavy reference tables (Division Size, Military Rank, Combat Posture, ...)
are **seeded** by ``seed_reference_data`` - the records below point at those
names rather than duplicating them.
"""

from __future__ import annotations

import json

from evaluation.experimental_data.clock import date_ago

MASTERS: dict[str, list[dict]] = {}


# ---------------------------------------------------------------------------
# Evaluation Unit - the directorate that owns the whole picture (tree, 3 levels)
# ---------------------------------------------------------------------------
MASTERS["Evaluation Unit"] = [
	{
		"_key": "unit_north",
		"unit_name": "Northern Evaluation Directorate",
		"abbreviation": "NED",
		"is_default": 1,
		"is_group": 1,
	},
	{
		"_key": "unit_alpha",
		"unit_name": "Alpha Sector Analysis",
		"abbreviation": "ASA",
		"is_group": 1,
		"parent_evaluation_unit": "@unit_north",
	},
	{
		"_key": "unit_bravo",
		"unit_name": "Bravo Sector Analysis",
		"abbreviation": "BSA",
		"is_group": 1,
		"parent_evaluation_unit": "@unit_north",
	},
	{
		"_key": "unit_alpha_recon",
		"unit_name": "Alpha Reconnaissance Cell",
		"abbreviation": "ARC",
		"parent_evaluation_unit": "@unit_alpha",
	},
	{
		"_key": "unit_alpha_fires",
		"unit_name": "Alpha Fires Assessment Cell",
		"abbreviation": "AFA",
		"parent_evaluation_unit": "@unit_alpha",
	},
	{
		"_key": "unit_bravo_manoeuvre",
		"unit_name": "Bravo Manoeuvre Cell",
		"abbreviation": "BMC",
		"parent_evaluation_unit": "@unit_bravo",
	},
]


# ---------------------------------------------------------------------------
# Small master vocabularies the seed data does not ship
# ---------------------------------------------------------------------------
MASTERS["Gender"] = [
	{"_key": "gender_male", "gender": "Male"},
	{"_key": "gender_female", "gender": "Female"},
]

MASTERS["Evaluation Salutation"] = [
	{"_key": "salutation_mr", "salutation": "Mr."},
	{"_key": "salutation_mrs", "salutation": "Mrs."},
	{"_key": "salutation_ms", "salutation": "Ms."},
	{"_key": "salutation_col", "salutation": "Col."},
]


# ---------------------------------------------------------------------------
# Geography - six northern governorates, two directorates each
# ---------------------------------------------------------------------------
MASTERS["Governorate"] = [
	{"_key": "gov_nineveh", "governorate_name": "Nineveh"},
	{"_key": "gov_anbar", "governorate_name": "Anbar"},
	{"_key": "gov_salah_aldin", "governorate_name": "Salah al-Din"},
	{"_key": "gov_kirkuk", "governorate_name": "Kirkuk"},
	{"_key": "gov_diyala", "governorate_name": "Diyala"},
	{"_key": "gov_baghdad", "governorate_name": "Baghdad"},
]

_DIRECTORATES = [
	("dir_mosul", "Mosul", "@gov_nineveh"),
	("dir_tal_afar", "Tal Afar", "@gov_nineveh"),
	("dir_sinjar", "Sinjar", "@gov_nineveh"),
	("dir_ramadi", "Ramadi", "@gov_anbar"),
	("dir_fallujah", "Fallujah", "@gov_anbar"),
	("dir_tikrit", "Tikrit", "@gov_salah_aldin"),
	("dir_samarra", "Samarra", "@gov_salah_aldin"),
	("dir_baiji", "Baiji", "@gov_salah_aldin"),
	("dir_kirkuk_city", "Kirkuk City", "@gov_kirkuk"),
	("dir_hawija", "Hawija", "@gov_kirkuk"),
	("dir_baqubah", "Baqubah", "@gov_diyala"),
	("dir_muqdadiyah", "Muqdadiyah", "@gov_diyala"),
]

MASTERS["Governorate Directorate"] = [
	{"_key": key, "directorate_name": name, "governorate_name": governorate}
	for key, name, governorate in _DIRECTORATES
]


# ---------------------------------------------------------------------------
# Insulation - the "need to know" pockets reports get filed into
# ---------------------------------------------------------------------------
MASTERS["Insulation"] = [
	{
		"_key": "ins_mosul_north",
		"insulation": "Mosul North Insulation",
		"directorate_name": "@dir_mosul",
		"governorate_name": "Nineveh",
	},
	{
		"_key": "ins_ramadi_east",
		"insulation": "Ramadi East Insulation",
		"directorate_name": "@dir_ramadi",
		"governorate_name": "Anbar",
	},
	{
		"_key": "ins_tikrit_south",
		"insulation": "Tikrit South Insulation",
		"directorate_name": "@dir_tikrit",
		"governorate_name": "Salah al-Din",
	},
	{
		"_key": "ins_hawija_west",
		"insulation": "Hawija West Insulation",
		"directorate_name": "@dir_hawija",
		"governorate_name": "Kirkuk",
	},
]


def _feature(latitude: float, longitude: float) -> str:
	"""A one-point GeoJSON collection, serialised the way Frappe stores it.

	``Geolocation`` is a data-like field, not ``JSON``: Frappe only runs
	``json.dumps`` for the latter, so a dict reaching the column is a ``TypeError``
	from the driver (see ``_check_value_shapes`` in the coverage checker).
	"""
	return json.dumps(
		{
			"type": "FeatureCollection",
			"features": [
				{
					"type": "Feature",
					"properties": {},
					"geometry": {"type": "Point", "coordinates": [longitude, latitude]},
				}
			],
		},
		separators=(",", ":"),
	)


#: ``geo_key -> (latitude, longitude)`` - one source for a point, so a record that
#: sits at "Mosul West Bank" shows the same coordinates as the Geolocation record
GEO_COORDINATES: dict[str, tuple[float, float]] = {}


def geojson(key: str) -> str:
	"""The GeoJSON string a ``Geolocation`` field stores, for a sample location.

	``location`` and ``map`` are ``Geolocation`` columns, not links: they hold
	GeoJSON, so a ``@geo_key`` reference there would store a docname in a map field.
	Accepts the key with or without the ``@``.
	"""
	latitude, longitude = GEO_COORDINATES[key.lstrip("@")]
	return _feature(latitude, longitude)


_GEO_POINTS = [
	(
		"geo_mosul_west",
		"Mosul West Bank Crossing",
		"Mosul, west bank of the Tigris",
		36.335,
		43.117,
		"38S MB 4521 7834",
		"degrees",
		"Verified",
	),
	(
		"geo_tal_afar",
		"Tal Afar Junction",
		"Highway 47 junction, 12 km east of Tal Afar",
		36.372,
		42.451,
		"38S LC 8812 2109",
		"degrees",
		"Verified",
	),
	(
		"geo_sinjar_road",
		"Sinjar Road Checkpoint",
		"Sinjar road, checkpoint 4",
		36.322,
		41.864,
		"38S KC 5510 4471",
		"degrees",
		"Under Review",
	),
	(
		"geo_ramadi_bridge",
		"Ramadi Iron Bridge",
		"Iron bridge over the Euphrates",
		33.425,
		43.299,
		"38S MC 2214 0588",
		"MGRS",
		"Verified",
	),
	(
		"geo_fallujah_north",
		"Fallujah North Farms",
		"Farm track north of Fallujah",
		33.381,
		43.771,
		"38S MC 6633 5120",
		"degrees",
		"Unverified",
	),
	(
		"geo_tikrit_ridge",
		"Tikrit Ridge Line",
		"Ridge line overlooking the Tigris",
		34.598,
		43.678,
		"38S MD 1177 3322",
		"degrees",
		"Verified",
	),
	(
		"geo_baiji_refinery",
		"Baiji Refinery Perimeter",
		"Northern perimeter road",
		34.932,
		43.493,
		"38S MD 0048 6115",
		"MGRS",
		"Verified",
	),
	(
		"geo_kirkuk_relay",
		"Kirkuk Relay Site",
		"Radio relay site on the ridge",
		35.468,
		44.392,
		"38S ME 4491 2298",
		"degrees",
		"Under Review",
	),
	(
		"geo_hawija_wadi",
		"Hawija Wadi Crossing",
		"Wadi crossing on the Hawija road",
		35.335,
		43.773,
		"38S ME 2011 1004",
		"degrees",
		"Verified",
	),
	(
		"geo_baqubah_bridge",
		"Baqubah Canal Bridge",
		"Canal bridge, north approach",
		33.744,
		44.643,
		"38S ME 8890 3412",
		"UTM",
		"Unverified",
	),
	(
		"geo_water_tower",
		"White water tower, Tal Afar road",
		"Free-text description only - no grid given",
		None,
		None,
		"",
		"text",
		"Unverified",
	),
]

MASTERS["Geolocation"] = [
	{
		"_key": key,
		"name1": name,
		"address": address,
		"latitude": latitude,
		"longitude": longitude,
		"mgrs": mgrs,
		"coordinate_system": system,
		"verification_status": status,
		"raw_text": (
			"Two kilometres past the white water tower on the Tal Afar road, north side"
			if system == "text"
			else (f"Reported as {name} ({mgrs})" if system != "degrees" else "")
		),
		"map": _feature(latitude, longitude) if index in (0, 5) else None,
		"_coordinates": (latitude, longitude),
		# which observation produced this location (patched after the activity exists)
		"source_activity": "@activity_patrol_01" if index == 0 else None,
		"date": date_ago(6 + index * 2),
	}
	for index, (key, name, address, latitude, longitude, mgrs, system, status) in enumerate(_GEO_POINTS)
]

GEO_COORDINATES.update({record["_key"]: record["_coordinates"] for record in MASTERS["Geolocation"]})


# ---------------------------------------------------------------------------
# Map layers - what the situation map draws, and in which order
# ---------------------------------------------------------------------------
MASTERS["Situation Layer"] = [
	{
		"_key": "layer_units",
		"layer_name": "Friendly Units",
		"layer_key": "units",
		"color": "#1565c0",
		"icon": "users",
		"z_index": 40,
		"default_visible": 1,
		"sort_order": 10,
	},
	{
		"_key": "layer_threat",
		"layer_name": "Enemy Order of Battle",
		"layer_key": "enemy_ob",
		"color": "#c62828",
		"icon": "target",
		"z_index": 50,
		"default_visible": 1,
		"sort_order": 20,
	},
	{
		"_key": "layer_targets",
		"layer_name": "Targets",
		"layer_key": "targets",
		"color": "#ef6c00",
		"icon": "crosshair",
		"z_index": 60,
		"default_visible": 1,
		"sort_order": 30,
	},
	{
		"_key": "layer_activities",
		"layer_name": "Reconnaissance Activity",
		"layer_key": "activities",
		"color": "#2e7d32",
		"icon": "activity",
		"z_index": 30,
		"default_visible": 1,
		"sort_order": 40,
	},
	{
		"_key": "layer_routes",
		"layer_name": "Movement Routes",
		"layer_key": "routes",
		"color": "#6a1b9a",
		"icon": "route",
		"z_index": 20,
		"default_visible": 0,
		"sort_order": 50,
	},
	{
		"_key": "layer_geo",
		"layer_name": "Verified Locations",
		"layer_key": "geolocations",
		"color": "#00838f",
		"icon": "map-pin",
		"z_index": 10,
		"default_visible": 0,
		"sort_order": 60,
	},
]


# ---------------------------------------------------------------------------
# Target Category - sub-categories under the seeded top-level groups
# ---------------------------------------------------------------------------
MASTERS["Target Category"] = [
	{
		"_key": "tcat_bridges",
		"category_name": "Bridges and Culverts",
		"is_group": 0,
		"parent_target_category": "Transportation",
	},
	{
		"_key": "tcat_substations",
		"category_name": "Power Substations",
		"is_group": 0,
		"parent_target_category": "Energy",
	},
	{
		"_key": "tcat_relay",
		"category_name": "Radio Relay Sites",
		"is_group": 0,
		"parent_target_category": "Communications",
	},
	{
		"_key": "tcat_fuel_farm",
		"category_name": "Fuel Storage Farms",
		"is_group": 0,
		"parent_target_category": "Logistics and Sustainment",
	},
]


# ---------------------------------------------------------------------------
# Reconnaissance sides (tree) - who reports, and through which channel
# ---------------------------------------------------------------------------
MASTERS["Activity Side"] = [
	{"_key": "side_recon", "side_name": "Reconnaissance", "is_group": 1},
	{"_key": "side_ground", "side_name": "Ground Recon", "parent_activity_side": "@side_recon"},
	{"_key": "side_aerial", "side_name": "Aerial Recon", "parent_activity_side": "@side_recon"},
	{"_key": "side_technical", "side_name": "Technical Collection", "parent_activity_side": "@side_recon"},
	{"_key": "side_human", "side_name": "Human Intelligence", "is_group": 1},
	{"_key": "side_husn", "side_name": "Human Source Network", "parent_activity_side": "@side_human"},
	{"_key": "side_osint", "side_name": "Open Source Monitoring", "parent_activity_side": "@side_human"},
	{"_key": "side_border", "side_name": "Border Observation"},
]

MASTERS["Public Activity"] = [
	{
		"_key": "pub_patrol",
		"activity_name": "Motorised Patrol",
		"infers_posture": "Screen",
		"generates_intel": 1,
		"generates_target": 0,
	},
	{
		"_key": "pub_checkpoint",
		"activity_name": "Static Checkpoint",
		"infers_posture": "Defend",
		"generates_intel": 1,
		"generates_target": 0,
	},
	{
		"_key": "pub_convoy",
		"activity_name": "Convoy Escort",
		"infers_posture": "Consolidate",
		"generates_intel": 0,
		"generates_target": 0,
	},
	{
		"_key": "pub_crossing",
		"activity_name": "River Crossing",
		"infers_posture": "Attack",
		"generates_intel": 1,
		"generates_target": 1,
	},
	{
		"_key": "pub_overflight",
		"activity_name": "Drone Overflight",
		"infers_posture": "Screen",
		"generates_intel": 1,
		"generates_target": 1,
	},
	{
		"_key": "pub_sweep",
		"activity_name": "Cache Sweep",
		"infers_posture": "Reorganize",
		"generates_intel": 0,
		"generates_target": 1,
	},
]

MASTERS["Activity Reporter"] = [
	{"_key": "rep_hassan", "the_employee_name": "Hassan Al-Jubouri"},
	{"_key": "rep_layla", "the_employee_name": "Layla Al-Obaidi"},
	{"_key": "rep_karim", "the_employee_name": "Karim Al-Dulaimi"},
	{"_key": "rep_nadia", "the_employee_name": "Nadia Al-Samarrai"},
	{"_key": "rep_tariq", "the_employee_name": "Tariq Al-Shammari"},
]

MASTERS["Activity Worker"] = [
	{"_key": "worker_group_2", "worker_name": "2nd Recon Platoon"},
	{"_key": "worker_uav", "worker_name": "UAV Troop 3"},
	{"_key": "worker_signals", "worker_name": "Signals Intercept Section"},
	{"_key": "worker_husn", "worker_name": "Source Handling Team B"},
	{"_key": "worker_border", "worker_name": "Border Observation Post 12"},
]

MASTERS["Engagement Force"] = [
	{"_key": "eng_1st_bn", "engagement_forces_name": "1st Battalion Engagement Group"},
	{"_key": "eng_artillery", "engagement_forces_name": "Artillery Engagement Group"},
	{"_key": "eng_recon", "engagement_forces_name": "Recon Engagement Detachment"},
	{"_key": "eng_engineer", "engagement_forces_name": "Engineer Engagement Section"},
]

MASTERS["Reinforcement Force"] = [
	{"_key": "rein_corps_reserve", "reinforcement_forces_name": "Corps Reserve Brigade"},
	{"_key": "rein_quick_reaction", "reinforcement_forces_name": "Quick Reaction Force"},
	{"_key": "rein_aviation", "reinforcement_forces_name": "Aviation Support Element"},
	{"_key": "rein_mp", "reinforcement_forces_name": "Military Police Company"},
]

MASTERS["Military Divisions"] = [
	{"_key": "md_corps", "military_divisions_name": "Northern Corps", "is_group": 1},
	{
		"_key": "md_2nd_div",
		"military_divisions_name": "2nd Infantry Division",
		"is_group": 1,
		"parent_military_divisions": "@md_corps",
	},
	{
		"_key": "md_6th_bde",
		"military_divisions_name": "6th Infantry Brigade",
		"parent_military_divisions": "@md_2nd_div",
	},
	{
		"_key": "md_9th_armd",
		"military_divisions_name": "9th Armoured Brigade",
		"parent_military_divisions": "@md_2nd_div",
	},
]
