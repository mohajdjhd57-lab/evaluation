# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Sample data - the battlefield itself.

Three trees and the people around them:

* **Personality** - the reporting chain (its tree field is ``reports_to``)
* **Force Arrangement** - the friendly battle picture, four levels deep, with
  every child table populated (readiness, effectiveness, logistics, ammunition,
  fire support, training, spreads, engagement and reinforcement forces)
* **Enemy Order of Battle** - the opposing force, mapped onto the friendly
  picture node by node
"""

from __future__ import annotations

from evaluation.experimental_data.clock import at, date_ago
from evaluation.experimental_data.records_masters import geojson

BATTLEFIELD: dict[str, list[dict]] = {}


# ---------------------------------------------------------------------------
# Personalities - one reporting chain, four levels deep
# ---------------------------------------------------------------------------
_PEOPLE = [
	# key, first, middle, last, rank, gender, salutation, unit, reports_to, branch, status, dob years ago
	(
		"p_harbi",
		"Ahmed",
		"Salim",
		"Al-Harbi",
		"Colonel",
		"Male",
		"Col. ",
		"@unit_north",
		None,
		"@fa_ntf",
		"Active",
		1974,
	),
	(
		"p_sanaani",
		"Omar",
		"Khalid",
		"Al-Sanaani",
		"Major",
		"Male",
		"Col. ",
		"@unit_alpha",
		"@p_harbi",
		"@fa_3rd_bde",
		"Active",
		1982,
	),
	(
		"p_qadhi",
		"Yousef",
		"Ali",
		"Al-Qadhi",
		"Captain",
		"Male",
		"Col. ",
		"@unit_alpha_recon",
		"@p_sanaani",
		"@fa_2nd_recon",
		"Active",
		1990,
	),
	(
		"p_ibrahim",
		"Mustafa",
		"Naji",
		"Al-Ibrahim",
		"First Lieutenant",
		"Male",
		"Mr.",
		"@unit_alpha_recon",
		"@p_qadhi",
		"@fa_2nd_recon",
		"Suspended",
		1996,
	),
	(
		"p_zahra",
		"Zahra",
		"Hassan",
		"Al-Tikriti",
		"Captain",
		"Female",
		"Ms.",
		"@unit_alpha_fires",
		"@p_sanaani",
		"@fa_5th_arty",
		"Active",
		1991,
	),
	(
		"p_khalil",
		"Khalil",
		"Ibrahim",
		"Al-Dulaimi",
		"Lieutenant Colonel",
		"Male",
		"Col. ",
		"@unit_bravo",
		"@p_harbi",
		"@fa_9th_bn",
		"Active",
		1979,
	),
	(
		"p_rania",
		"Rania",
		"Mahmoud",
		"Al-Obaidi",
		"Major",
		"Female",
		"Ms.",
		"@unit_bravo_manoeuvre",
		"@p_khalil",
		"@fa_9th_bn",
		"Active",
		1985,
	),
	(
		"p_salim",
		"Salim",
		"Abdullah",
		"Al-Jubouri",
		"Captain",
		"Male",
		"Mr.",
		"@unit_bravo_manoeuvre",
		"@p_rania",
		"@fa_3rd_inf_coy",
		"Active",
		1992,
	),
	(
		"p_nizar",
		"Nizar",
		"Fawzi",
		"Al-Samarrai",
		"Brigadier General",
		"Male",
		"Col. ",
		"@unit_north",
		"@p_harbi",
		"@fa_ntf",
		"Active",
		1970,
	),
	(
		"p_huda",
		"Huda",
		"Kamal",
		"Al-Shammari",
		"Major",
		"Female",
		"Ms.",
		"@unit_bravo",
		"@p_khalil",
		"@fa_4th_inf_coy",
		"Active",
		1986,
	),
	(
		"p_faris",
		"Faris",
		"Yahya",
		"Al-Janabi",
		"Warrant Officer",
		"Male",
		"Mr.",
		"@unit_alpha",
		"@p_sanaani",
		"@fa_eng_spt",
		"Active",
		1984,
	),
	(
		"p_maha",
		"Maha",
		"Sadiq",
		"Al-Rawi",
		"Captain",
		"Female",
		"Ms.",
		"@unit_north",
		"@p_nizar",
		"@fa_log_bn",
		"Active",
		1993,
	),
	(
		"p_ali",
		"Ali",
		"Hussein",
		"Al-Mosuli",
		"Sergeant",
		"Male",
		"Mr.",
		"@unit_alpha_recon",
		"@p_qadhi",
		"@fa_1st_mech_coy",
		"Active",
		1998,
	),
	(
		"p_noor",
		"Noor",
		"Adnan",
		"Al-Din",
		"Second Lieutenant",
		"Female",
		"Ms.",
		"@unit_bravo",
		"@p_huda",
		"@fa_4th_ad",
		"Inactive",
		1999,
	),
	(
		"p_ghazi",
		"Ghazi",
		"Talal",
		"Al-Ubaidi",
		"Field Marshal",
		"Male",
		"Col. ",
		"@unit_north",
		None,
		"@fa_ntf",
		"Left",
		1958,
	),
]

BATTLEFIELD["Personality"] = [
	{
		"_key": key,
		"first_name": first,
		"middle_name": middle,
		"last_name": last,
		"rank_name": rank,
		"gender": gender,
		"salutation": salutation.strip(),
		"evaluation_unit": unit,
		"reports_to": reports_to,
		"branch": branch,
		"status": status,
		"date_of_birth": date_ago((2026 - born) * 365 + 30),
		"date_of_joining": date_ago((2026 - born - 22) * 365),
		"scheduled_confirmation_date": date_ago((2026 - born - 21) * 365),
		"final_confirmation_date": date_ago((2026 - born - 20) * 365),
		"notice_number_of_days": 30,
		"cell_number": f"+964 770 {400 + index:03d} {1000 + index * 37}",
		"personal_email": f"{first.lower()}.{last.lower().replace('-', '')}@example.mod",
		"current_address": f"Officers' quarters, block {1 + index % 4}, {last} Street",
		"permanent_address": f"{last} family compound, {['Mosul', 'Ramadi', 'Tikrit', 'Kirkuk', 'Baqubah'][index % 5]}",
		"current_accommodation_type": "Rented" if index % 2 else "Owned",
		"permanent_accommodation_type": "Owned" if index % 3 else "Rented",
		"salary_mode": ["Bank", "Cash", "Cheque"][index % 3],
		"salary_currency": "IQD",
		"ctc": 1_400_000 + index * 25_000,
		"bank_name": ["Rafidain Bank", "Rasheed Bank", "Trade Bank of Iraq"][index % 3],
		"bank_ac_no": f"0012{3000 + index}{700 + index}",
		"iban": f"IQ98RAFI0012{3000 + index}{700 + index}",
		"person_to_be_contacted": f"{middle} {last} (brother)",
		"emergency_phone_number": f"+964 770 {500 + index:03d} {2000 + index * 11}",
		"relation": "Sibling",
		"marital_status": ["Married", "Single", "Married", "Divorced", "Widowed"][index % 5],
		"blood_group": ["O+", "A+", "B+", "AB+", "O-", "A-", "B-", "AB-"][index % 8],
		"family_background": f"{last} family has served in the northern corps since 1985.",
		"passport_number": f"IQ{1_800_000 + index * 137}",
		"valid_upto": date_ago(-730),
		"date_of_issue": date_ago(1200),
		"place_of_issue": "Baghdad",
		"bio": f"{rank} {first} {last} - {['battalion command', 'reconnaissance', 'fires coordination', 'logistics', 'staff planning'][index % 5]}.",
		"verification_status": ["Verified", "Verified", "Under Review", "Unverified"][index % 4],
		"financial_number": f"FIN-{20_260_000 + index * 13}",
		"governorate_name": "@gov_nineveh" if index % 2 else "@gov_salah_aldin",
		"directorate_name": "@dir_mosul" if index % 2 else "@dir_tikrit",
		"insulation": "@ins_mosul_north" if index % 2 else "@ins_tikrit_south",
		"education": [
			{
				"school_univ": ["Military Academy, Baghdad", "Staff College, Baghdad", "University of Mosul"][
					index % 3
				],
				"qualification": ["BSc Military Science", "Staff Officer Course", "BA Political Science"][
					index % 3
				],
				"level": ["Graduate", "Post Graduate", "Under Graduate"][index % 3],
				"year_of_passing": 1995 + index % 20,
				"class_per": ["First", "Second", "Distinction"][index % 3],
				"maj_opt_subj": ["Tactics", "Logistics", "Intelligence"][index % 3],
			},
			*(
				[
					{
						"school_univ": "National Defence College",
						"qualification": "Command and Staff Course",
						"level": "Post Graduate",
						"year_of_passing": 2015,
						"class_per": "Distinction",
						"maj_opt_subj": "Operational planning",
					}
				]
				if index % 3 == 0
				else []
			),
		],
		"external_work_history": [
			{
				"company_name": "Ministry of Defence",
				"designation": "Staff Officer",
				"salary": 1_250_000 + index * 15_000,
				"address": "Baghdad, Iraq",
				"contact": f"+964 1 555 {1000 + index}",
				"total_experience": f"{8 + index % 12} years",
			},
			*(
				[
					{
						"company_name": "Ministry of Interior",
						"designation": "Liaison Officer",
						"salary": 980_000,
						"address": "Mosul, Iraq",
						"contact": f"+964 60 777 {2000 + index}",
						"total_experience": "2 years",
					}
				]
				if index % 4 == 0
				else []
			),
		],
		"boys_personality": [
			{
				"name1": f"{first} {last} Jr.",
				"date_of_birth": date_ago((2026 - 1990 - index % 8) * 365),
				"school_location": "Mosul",
				"means_of_transport": "School bus",
				"workplace": "Not applicable",
				"the_line": "Dependent",
				"note": "Emergency contact on file",
			},
			*(
				[
					{
						"name1": f"{middle} {last}",
						"date_of_birth": date_ago((2026 - 1995 - index % 6) * 365),
						"school_location": "Mosul",
						"means_of_transport": "Walking",
						"workplace": "University of Mosul",
						"the_line": "Dependent",
						"note": "Student, lives at home",
					}
				]
				if index % 5 == 0
				else []
			),
		],
	}
	for index, (
		key,
		first,
		middle,
		last,
		rank,
		gender,
		salutation,
		unit,
		reports_to,
		branch,
		status,
		born,
	) in enumerate(_PEOPLE)
]


# ---------------------------------------------------------------------------
# Army Chief - the two staff principals the score cards can be written about
# ---------------------------------------------------------------------------
BATTLEFIELD["Army Chief"] = [
	{
		"_key": "chief_kilani",
		"first_name": "Rashid",
		"middle_name": "Mahmoud",
		"last_name": "Al-Kilani",
		"employee_number": "AC-0001",
		"gender": "Male",
		"status": "Active",
		"evaluation_unit": "@unit_north",
		"designation": "Operations Officer",
		"branch": "General Staff",
		"army_commander": "@fa_ntf",
		"reports_to": "@p_harbi",
		"date_of_joining": date_ago(6000),
		"date_of_birth": date_ago(19_000),
		"scheduled_confirmation_date": date_ago(5600),
		"final_confirmation_date": date_ago(5200),
		"contract_end_date": date_ago(-900),
		"notice_number_of_days": 90,
		"date_of_retirement": date_ago(-1500),
		"date_of_issue": date_ago(2000),
		"valid_upto": date_ago(-700),
		"place_of_issue": "Baghdad",
		"bio": "Principal staff officer for operations; signs off on every operation order in the north.",
	},
	{
		"_key": "chief_jassim",
		"first_name": "Jassim",
		"middle_name": "Latif",
		"last_name": "Al-Zubaidi",
		"employee_number": "AC-0003",
		"gender": "Male",
		"status": "Inactive",
		"evaluation_unit": "@unit_alpha",
		"designation": "Logistics Officer",
		"branch": "Logistics",
		"army_commander": "@fa_log_bn",
		"reports_to": "@p_maha",
		"date_of_joining": date_ago(5000),
		"date_of_birth": date_ago(18_600),
		"date_of_retirement": at(2, hour=9),
		"notice_number_of_days": 60,
		"bio": "Retired on medical grounds; kept in the register as inactive.",
	},
	{
		"_key": "chief_fadhel",
		"first_name": "Fadhel",
		"middle_name": "Sattar",
		"last_name": "Al-Asadi",
		"employee_number": "AC-0004",
		"gender": "Male",
		"status": "Left",
		"evaluation_unit": "@unit_bravo_manoeuvre",
		"designation": "Reconnaissance Controller",
		"branch": "Intelligence",
		"army_commander": "@fa_2nd_recon",
		"reports_to": "@p_qadhi",
		"date_of_joining": date_ago(3800),
		"date_of_birth": date_ago(16_900),
		"resignation_letter_date": date_ago(120),
		"relieving_date": date_ago(90),
		"held_on": date_ago(85),
		"new_workplace": "Ministry of Defence",
		"reason_for_leaving": "Voluntary transfer",
		"feedback": "Solid controller; left on good terms.",
		"bio": "Left the directorate for a staff posting in Baghdad.",
	},
	{
		"_key": "chief_sabah",
		"first_name": "Sabah",
		"middle_name": "Adnan",
		"last_name": "Al-Rubaie",
		"employee_number": "AC-0002",
		"gender": "Female",
		"status": "Suspended",
		"evaluation_unit": "@unit_bravo",
		"designation": "Intelligence Analyst",
		"branch": "Intelligence",
		"army_commander": "@fa_9th_bn",
		"reports_to": "@p_khalil",
		"date_of_joining": date_ago(4200),
		"date_of_birth": date_ago(17_500),
		"notice_number_of_days": 30,
		"resignation_letter_date": date_ago(40),
		"relieving_date": date_ago(10),
		"held_on": date_ago(5),
		"new_workplace": "Ministry of Interior",
		"reason_for_leaving": "Secondment pending disciplinary review",
		"feedback": "Strong analytical work; suspension is administrative, not performance related.",
		"bio": "Lead analyst for the Bravo sector until the suspension took effect.",
	},
]


# ---------------------------------------------------------------------------
# Force Arrangement - the friendly picture, four levels deep
# ---------------------------------------------------------------------------
_FORCES = [
	# key, name, size, types, parent, unit, posture, strength, committed, group, lat, lon, gov, dir, confidence
	(
		"fa_ntf",
		"Northern Task Force",
		"Division",
		["Infantry", "Mechanized Infantry"],
		None,
		"@unit_north",
		"Reserve",
		92,
		65,
		1,
		36.311,
		43.152,
		"@gov_nineveh",
		"@dir_mosul",
		"Confirmed",
	),
	(
		"fa_3rd_bde",
		"3rd Armoured Brigade",
		"Brigade",
		["Armoured"],
		"@fa_ntf",
		"@unit_alpha",
		"Defend",
		86,
		80,
		1,
		36.335,
		43.117,
		"@gov_nineveh",
		"@dir_mosul",
		"Confirmed",
	),
	(
		"fa_12th_bn",
		"12th Mechanized Battalion",
		"Battalion",
		["Mechanized Infantry"],
		"@fa_3rd_bde",
		"@unit_alpha",
		"Defend",
		81,
		70,
		1,
		36.341,
		43.129,
		"@gov_nineveh",
		"@dir_mosul",
		"Probable",
	),
	(
		"fa_1st_mech_coy",
		"1st Mechanized Company",
		"Company",
		["Mechanized Infantry"],
		"@fa_12th_bn",
		"@unit_alpha",
		"Ambush",
		78,
		55,
		0,
		36.348,
		43.122,
		"@gov_nineveh",
		"@dir_mosul",
		"Probable",
	),
	(
		"fa_2nd_mech_coy",
		"2nd Mechanized Company",
		"Company",
		["Mechanized Infantry"],
		"@fa_12th_bn",
		"@unit_alpha",
		"Screen",
		74,
		40,
		0,
		36.352,
		43.141,
		"@gov_nineveh",
		"@dir_mosul",
		"Doubtful",
	),
	(
		"fa_5th_arty",
		"5th Artillery Regiment",
		"Regiment",
		["Artillery"],
		"@fa_3rd_bde",
		"@unit_alpha_fires",
		"Consolidate",
		88,
		60,
		1,
		36.327,
		43.166,
		"@gov_nineveh",
		"@dir_tal_afar",
		"Confirmed",
	),
	(
		"fa_alpha_bty",
		"Alpha Battery 155mm",
		"Company",
		["Artillery"],
		"@fa_5th_arty",
		"@unit_alpha_fires",
		"Attack",
		90,
		45,
		0,
		36.330,
		43.171,
		"@gov_nineveh",
		"@dir_tal_afar",
		"Confirmed",
	),
	(
		"fa_9th_bn",
		"9th Infantry Battalion",
		"Battalion",
		["Infantry"],
		"@fa_ntf",
		"@unit_bravo",
		"Delay",
		68,
		75,
		1,
		36.372,
		42.451,
		"@gov_nineveh",
		"@dir_tal_afar",
		"Probable",
	),
	(
		"fa_3rd_inf_coy",
		"3rd Infantry Company",
		"Company",
		["Infantry"],
		"@fa_9th_bn",
		"@unit_bravo_manoeuvre",
		"Withdraw",
		61,
		50,
		0,
		36.381,
		42.436,
		"@gov_nineveh",
		"@dir_tal_afar",
		"Doubtful",
	),
	(
		"fa_4th_inf_coy",
		"4th Infantry Company",
		"Company",
		["Infantry"],
		"@fa_9th_bn",
		"@unit_bravo_manoeuvre",
		"Guard",
		70,
		30,
		0,
		36.366,
		42.469,
		"@gov_nineveh",
		"@dir_tal_afar",
		"Probable",
	),
	(
		"fa_2nd_recon",
		"2nd Recon Company",
		"Company",
		["Reconnaissance"],
		"@fa_ntf",
		"@unit_alpha_recon",
		"Screen",
		95,
		20,
		0,
		36.358,
		43.083,
		"@gov_nineveh",
		"@dir_sinjar",
		"Confirmed",
	),
	(
		"fa_eng_spt",
		"Engineer Support Company",
		"Company",
		["Engineer"],
		"@fa_ntf",
		"@unit_north",
		"Reorganize",
		84,
		25,
		0,
		36.300,
		43.190,
		"@gov_nineveh",
		"@dir_mosul",
		"Confirmed",
	),
	(
		"fa_4th_ad",
		"4th Air Defence Battery",
		"Company",
		["Air Defence"],
		"@fa_ntf",
		"@unit_north",
		"Unlocated",
		55,
		10,
		0,
		34.932,
		43.493,
		"@gov_salah_aldin",
		"@dir_baiji",
		"Doubtful",
	),
	(
		"fa_log_bn",
		"Logistics Support Battalion",
		"Battalion",
		["Logistics"],
		"@fa_ntf",
		"@unit_bravo",
		"Consolidate",
		89,
		35,
		1,
		36.290,
		43.140,
		"@gov_nineveh",
		"@dir_mosul",
		"Confirmed",
	),
]

_LOGISTICS_PROFILE = {
	# strength band -> (class I/I II/V/VIII/IX days, status pattern)
	"high": ((18, 22, 26, 15, 20), ("Green", "Green", "Yellow")),
	"mid": ((11, 9, 7, 8, 12), ("Green", "Yellow", "Green")),
	"low": ((4, 3, 2, 5, 3), ("Red", "Yellow", "Red")),
}

_READINESS_LINES = [
	("Personnel Strength", "Personnel", "Manning level against authorised strength"),
	("Equipment Serviceability", "Equipment", "Serviceable vehicles and weapons"),
	("Ammunition Stocks", "Equipment", "Rounds on hand against the war reserve"),
	("Fuel Reserves", "General", "POL reserves in days"),
	("Medical Support", "Personnel", "Medical teams and evacuation chain"),
	("Command and Control", "General", "Staff integration and signal discipline"),
]

_EFFECTIVENESS_LINES = [
	("Manning Level", "Combat"),
	("Weapons Serviceability", "Combat"),
	("Mobility", "Combat"),
	("Morale", "Spiritual"),
	("Training Proficiency", "Spiritual"),
	("Logistics Support", "Other"),
]


def _band(strength: int) -> str:
	if strength >= 80:
		return "high"
	if strength >= 65:
		return "mid"
	return "low"


def _force_children(index: int, strength: int, posture: str, size: str, gov: str, directorate: str):
	"""Build the child rows of one force node.

	The rows are derived from the node's strength and posture so the numbers
	tell the same story the parent does - a destroyed unit cannot have a green
	logistics status.
	"""
	band = _band(strength)
	days, statuses = _LOGISTICS_PROFILE[band]
	drift = (index % 3) - 1

	readiness = [
		{
			"readiness_metric": metric,
			"item_name": label,
			"item_group": group,
			"typical": 100,
			"detective": max(0, min(100, strength - 6 + drift * 2)),
			"influencer": max(0, min(100, strength + 2 + drift)),
			"realist": max(0, min(100, strength - 2 + drift)),
			"detective_rate": max(0, min(100, strength - 8 + drift * 3)),
			"influencer_rate": max(0, min(100, strength - 1 + drift * 2)),
			"realist_rate": max(0, min(100, strength - 4 + drift)),
			"notes": f"{label} assessed by {['patrol report', 'drone imagery', 'signal intercept'][index % 3]}",
		}
		for metric, group, label in _READINESS_LINES
	]

	effectiveness = [
		{
			"combat_effectiveness_type": name,
			"factor_name": f"{name.lower()} factor",
			"factor_group": group,
			"value": f"{max(1, min(5, round(strength / 20) - drift))} / 5",
			"notes": "Scored against the unit's own training records",
		}
		for name, group in _EFFECTIVENESS_LINES
	]

	logistics = []
	for class_name, day_count, status in zip(
		(
			"Class I - Subsistence",
			"Class III - POL (Fuel & Lubricants)",
			"Class V - Ammunition",
			"Class VIII - Medical Supplies",
			"Class IX - Repair Parts",
		),
		days,
		statuses + statuses[:2],
	):
		logistics.append(
			{
				"supply_class": class_name,
				"on_hand": round(day_count * (strength / 100) * 12, 1),
				"critical_level": max(10, day_count * 3),
				"days_of_supply": day_count,
				"status": status,
				"notes": "Counted at the unit supply point"
				if status != "Red"
				else "Below critical level - resupply requested",
			}
		)

	ammunition = [
		{
			"fire_support_unit_type": fire_type,
			"on_hand": round(days[2] * 40 * (1 - 0.1 * position)),
			"daily_consumption": 40 if position == 0 else 90,
			"critical_level": 120,
			"days_of_supply": max(0, days[2] - position * 2),
			"notes": "War reserve held at the battery position"
			if position == 0
			else "MLRS rockets counted after the last fire mission",
		}
		for position, fire_type in enumerate(("Artillery 155mm", "Multiple Launch Rocket System"))
	]

	fire_support = [
		{
			"fire_support_unit_type": "Artillery 155mm",
			"unit_name": f"{size} direct support battery",
			"number": 6 if size in ("Brigade", "Division") else 3,
			"notes": "Direct support to the manoeuvre element",
			"standby_type": "Self-Propelled Guns",
		},
		{
			"fire_support_unit_type": "Mortar 120mm",
			"unit_name": f"{size} mortar platoon",
			"number": 4,
			"notes": "Fires from the unit position",
			"standby_type": "Troop Carriers",
		},
		{
			"fire_support_unit_type": "Multiple Launch Rocket System",
			"unit_name": f"{size} rocket section",
			"number": 2,
			"notes": "Held at the groupment, released on order",
			"standby_type": _STANDBY[index % len(_STANDBY)],
		},
	]

	training = [
		{
			"type_train": "Unit-based",
			"note": f"Collective training at {posture.lower()} posture, 2 weeks",
		},
		{
			"type_train": ["Individual", "Special", "Specialized", "Moral and Political Guidance"][index % 4],
			"note": "Recorded in the unit training log",
		},
	]

	spread = [
		{
			"governorate_name": gov,
			"directorate_name": directorate,
			"latitude": 36.0 + (index % 7) * 0.05,
			"longitude": 43.0 + (index % 5) * 0.06,
			"category": "Main position",
		}
	]

	second = index % 2 == 0

	return {
		"readiness_lines": readiness,
		"combat_effectiveness_lines": effectiveness,
		"logistics_lines": logistics,
		"ammunition_lines": ammunition,
		"fire_support_units": fire_support,
		"training": training,
		"moves_methods_used": [
			{
				"name_road": f"Route {['Tigris', 'Sinjar', 'Hawija', 'Baiji'][index % 4]} - {size} axis",
				"governorate_name": gov,
				"directorate_name": directorate,
				"latitude": 36.0 + (index % 6) * 0.04,
				"longitude": 43.0 + (index % 4) * 0.05,
				"category": "Primary" if index % 2 else "Alternate",
			},
			*(
				[
					{
						"name_road": f"Route {['Zab', 'Khazir', 'Adhaim', 'Diyala'][index % 4]} - alternate axis",
						"governorate_name": gov,
						"directorate_name": directorate,
						"latitude": 35.9 + (index % 5) * 0.05,
						"longitude": 42.9 + (index % 3) * 0.06,
						"category": "Alternate",
					}
				]
				if second
				else []
			),
		],
		"geographice_spread": spread
		+ (
			[
				{
					"governorate_name": gov,
					"directorate_name": directorate,
					"latitude": 36.1 + (index % 3) * 0.05,
					"longitude": 43.1 + (index % 4) * 0.04,
					"category": "Forward operating base",
				}
			]
			if second
			else []
		),
		"tactic_spread": [
			{
				"note": f"{posture} posture, dispersion {60 + index * 5}% of doctrinal frontage",
				"governorate_name": gov,
				"directorate_name": directorate,
				"latitude": 36.0 + (index % 5) * 0.05,
				"longitude": 43.0 + (index % 6) * 0.04,
				"category": posture,
			},
			*(
				[
					{
						"note": "Alternative position prepared for the counterattack",
						"governorate_name": gov,
						"directorate_name": directorate,
						"latitude": 35.95 + (index % 4) * 0.05,
						"longitude": 42.95 + (index % 5) * 0.04,
						"category": "Alternate",
					}
				]
				if second
				else []
			),
		],
		"management_spread": [
			{
				"governorate_name": gov,
				"directorate_name": directorate,
				"latitude": 36.0 + (index % 4) * 0.06,
				"longitude": 43.0 + (index % 7) * 0.03,
				"category": "Command post",
			},
			*(
				[
					{
						"governorate_name": gov,
						"directorate_name": directorate,
						"latitude": 36.2 + (index % 3) * 0.04,
						"longitude": 43.2 + (index % 5) * 0.04,
						"category": "Rear headquarters",
					}
				]
				if second
				else []
			),
		],
		"engagement_forces": [
			{"engagement_forces_name": _ENGAGEMENT[index % len(_ENGAGEMENT)]},
			*([{"engagement_forces_name": _ENGAGEMENT[(index + 1) % len(_ENGAGEMENT)]}] if second else []),
		],
		"reinforcement_forces": [
			{"reinforcement_forces_name": _REINFORCEMENT[index % len(_REINFORCEMENT)]},
			*(
				[{"reinforcement_forces_name": _REINFORCEMENT[(index + 2) % len(_REINFORCEMENT)]}]
				if second
				else []
			),
		],
	}


_STANDBY = [
	"Tank",
	"Trucks",
	"Troop Carriers",
	"Radar",
	"Launchers",
	"Missile Platforms",
	"Self-Propelled Guns",
	"Guided Missile Fists",
]

_ENGAGEMENT = ["@eng_1st_bn", "@eng_artillery", "@eng_recon", "@eng_engineer"]
_REINFORCEMENT = ["@rein_corps_reserve", "@rein_quick_reaction", "@rein_aviation", "@rein_mp"]

BATTLEFIELD["Force Arrangement"] = []
for _index, (
	key,
	name,
	size,
	types,
	parent,
	unit,
	posture,
	strength,
	committed,
	group,
	latitude,
	longitude,
	governorate,
	directorate,
	confidence,
) in enumerate(_FORCES):
	_record = {
		"_key": key,
		"name_div": name,
		"size_div": size,
		"type_div": [{"type_div_name": type_name} for type_name in types],
		"parent_force_arrangement": parent,
		"evaluation_unit": unit,
		"is_group": group,
		"current_posture": posture,
		"strength_pct": strength,
		"committed_pct": committed,
		"latitude": latitude,
		"longitude": longitude,
		"governorate_name": governorate,
		"directorate_name": directorate,
		"insulation": ["@ins_mosul_north", "@ins_ramadi_east", "@ins_tikrit_south", "@ins_hawija_west"][
			_index % 4
		],
		"location": geojson(
			["geo_mosul_west", "geo_tal_afar", "geo_tikrit_ridge", "geo_baiji_refinery"][_index % 4]
		),
		"date": date_ago(1 + _index % 5),
		"observation_confidence": confidence,
		"last_observed": at(1 + _index % 5, hour=7 + _index % 6),
		"augmentation_and_reduction_div": ["Normal", "Enhanced", "Reduced", "Normal"][_index % 4],
		"dependency_size_div": "Brigade" if size in ("Battalion", "Company") else None,
		"dependency_type_div": ["Operational", "Administrative"][_index % 2],
		"army_chief": "@chief_kilani" if _index % 3 == 0 else "@chief_sabah",
		"notes_div": f"{name} observed {1 + _index % 5} day(s) ago; posture assessed from patrol and imagery reporting.",
		"naming_series": "EV-AOF-",
	}
	_record.update(_force_children(_index, strength, posture, size, governorate, directorate))
	BATTLEFIELD["Force Arrangement"].append(_record)


def _settle_force_tree():
	"""Make the tree agree with the controller, the way the controller would.

	``validate_force`` cascades the evaluation unit down the tree and throws when a
	child disagrees with its parent, and it turns a parent with children into a
	group. The dataset cannot rely on that being done for it - a rejected insert
	stops the load - so the same two rules are applied here, once, after the tree is
	complete.
	"""
	records = BATTLEFIELD["Force Arrangement"]
	by_key = {record["_key"]: record for record in records}
	has_children: set[str] = set()

	for record in records:
		parent_key = (record.get("parent_force_arrangement") or "").lstrip("@")
		if parent_key:
			has_children.add(parent_key)
			parent = by_key.get(parent_key)
			if parent and parent.get("evaluation_unit"):
				record["evaluation_unit"] = parent["evaluation_unit"]

	for record in records:
		record["is_group"] = 1 if record["_key"] in has_children else 0


_settle_force_tree()


# ---------------------------------------------------------------------------
# Enemy Order of Battle - the opposing force, mapped to the friendly picture
# ---------------------------------------------------------------------------
_ENEMY = [
	# key, name, type, size, parent, strength, capability, confidence, fa link, unit
	(
		"ob_north_corps",
		"OPFOR Northern Corps",
		"Corps",
		"Corps",
		None,
		24_000,
		"Full",
		"Probable",
		None,
		"@unit_north",
	),
	(
		"ob_11th_div",
		"11th Infantry Division",
		"Infantry",
		"Division",
		"@ob_north_corps",
		9_000,
		"Full",
		"Confirmed",
		"@fa_9th_bn",
		"@unit_bravo",
	),
	(
		"ob_31st_bde",
		"31st Infantry Brigade",
		"Infantry",
		"Brigade",
		"@ob_11th_div",
		3_200,
		"Degraded",
		"Confirmed",
		"@fa_3rd_inf_coy",
		"@unit_bravo_manoeuvre",
	),
	(
		"ob_32nd_bde",
		"32nd Infantry Brigade",
		"Infantry",
		"Brigade",
		"@ob_11th_div",
		2_800,
		"Degraded",
		"Probable",
		"@fa_4th_inf_coy",
		"@unit_bravo_manoeuvre",
	),
	(
		"ob_4th_armd",
		"4th Armoured Division",
		"Armoured",
		"Division",
		"@ob_north_corps",
		7_500,
		"Full",
		"Probable",
		"@fa_3rd_bde",
		"@unit_alpha",
	),
	(
		"ob_8th_armd_bde",
		"8th Armoured Brigade",
		"Armoured",
		"Brigade",
		"@ob_4th_armd",
		2_900,
		"Full",
		"Doubtful",
		"@fa_12th_bn",
		"@unit_alpha",
	),
	(
		"ob_9th_mech_bde",
		"9th Mechanized Brigade",
		"Mechanized Infantry",
		"Brigade",
		"@ob_4th_armd",
		3_100,
		"Degraded",
		"Probable",
		"@fa_1st_mech_coy",
		"@unit_alpha",
	),
	(
		"ob_border_bn",
		"12th Border Guard Battalion",
		"Infantry",
		"Battalion",
		"@ob_north_corps",
		800,
		"Destroyed",
		"Confirmed",
		"@fa_2nd_recon",
		"@unit_alpha_recon",
	),
	(
		"ob_support_regt",
		"Northern Support Regiment",
		"Logistics",
		"Regiment",
		"@ob_north_corps",
		1_400,
		"Full",
		"Confirmed",
		"@fa_log_bn",
		"@unit_north",
	),
]

BATTLEFIELD["Enemy Order of Battle"] = [
	{
		"_key": key,
		"unit_name": name,
		"unit_type": unit_type,
		"estimated_size": size,
		"estimated_strength": strength,
		"capability_status": capability,
		"confidence_level": confidence,
		"parent_enemy_ob": parent,
		"is_group": 1 if parent is None or key in ("ob_11th_div", "ob_4th_armd") else 0,
		"linked_force_arrangement": fa_link,
		"evaluation_unit": unit,
		"latitude": 36.0 + (index % 6) * 0.07,
		"longitude": 42.4 + (index % 5) * 0.09,
		"mgrs": f"38S {['MB', 'LC', 'KC', 'MD', 'ME'][index % 5]} {1000 + index * 137} {2000 + index * 211}",
		"location": geojson(
			[
				"geo_mosul_west",
				"geo_tal_afar",
				"geo_sinjar_road",
				"geo_ramadi_bridge",
				"geo_tikrit_ridge",
			][index % 5]
		),
		"governorate": ["@gov_nineveh", "@gov_nineveh", "@gov_nineveh", "@gov_anbar", "@gov_salah_aldin"][
			index % 5
		],
		"directorate": ["@dir_mosul", "@dir_tal_afar", "@dir_sinjar", "@dir_ramadi", "@dir_tikrit"][
			index % 5
		],
		"last_observed": at(1 + index % 4, hour=6 + index % 8),
	}
	for index, (
		key,
		name,
		unit_type,
		size,
		parent,
		strength,
		capability,
		confidence,
		fa_link,
		unit,
	) in enumerate(_ENEMY)
]
