# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Evaluation - enemy reconnaissance app for Frappe Framework v15.

Modules
-------
Evaluation       Evaluation units, criteria, score cards, readiness & combat power
Reconnaissance   Daily observations, geography, spread layers
Order Of Battle  Enemy order of battle, force arrangement, logistics, fire support
Targeting        Targets, CARVER/BDA analysis, target categories
Operations       Operations orders, intel, situation reports, threat, casualties
Personnel        Persons under evaluation, ranks, affiliations, dependents
"""

from __future__ import annotations

import json
import pathlib

app_name = "evaluation"
app_title = "Evaluation"
app_publisher = "Aljahmi"
app_description = "Enemy reconnaissance: order of battle, daily observations, targets, and situation"
app_email = "gihadalgahmi@gmail.com"
app_license = "MIT"
app_version = "0.1.0"

required_apps = ["frappe"]

# ---------------------------------------------------------------------------
# Includes - loaded on every desk page
# ---------------------------------------------------------------------------
app_include_css = "evaluation.bundle.css"
app_include_js = "evaluation.bundle.js"

doctype_js = {
	"Target": "public/js/target.js",
	"Daily Activities": "public/js/daily_activities.js",
	"Force Arrangement": "public/js/force_arrangement.js",
	"Personality": "public/js/personality.js",
}

doctype_list_js = {
	"Target": "public/js/list/target_list.js",
	"Daily Activities": "public/js/list/daily_activities_list.js",
}


# ---------------------------------------------------------------------------
# DocType class overrides
# ---------------------------------------------------------------------------
override_doctype_class = {
	# a Query Report must not 500 when the user leaves every filter empty
	"Report": ["evaluation.overrides.EvaluationReport"],
}


# ---------------------------------------------------------------------------
# Document events
# ---------------------------------------------------------------------------
def _shipped_doctypes() -> tuple[str, ...]:
	"""DocType names that live in this app, read from the tree.

	No database and no site context: ``hooks.py`` is imported before a site is known, so
	this has to work from files. The list exists because a ``doc_events["*"]`` entry runs
	``validate_common_rules`` for **every** document of **every** installed app - ERPNext's
	and HRMS's included - which is a real cost on a busy site for a rule that only ever
	applies to this app's DocTypes.
	"""
	root = pathlib.Path(__file__).resolve().parent
	names = []
	for path in sorted(root.rglob("doctype/*/*.json")):
		try:
			meta = json.loads(path.read_text(encoding="utf-8"))
		except (OSError, ValueError):  # pragma: no cover - a broken JSON fails preflight
			continue
		# ``doctype/<name>/test_records.json`` is a list, not a DocType definition
		if isinstance(meta, dict) and meta.get("doctype") == "DocType" and meta.get("name"):
			names.append(meta["name"])
	return tuple(names)


#: app-wide rules; every DocType of this app runs them before its own ``validate``
COMMON_RULES = "evaluation.utils.validate_common_rules"

#: DocType specific hooks on top of the app-wide ones
_DOC_EVENT_HOOKS: dict[str, dict[str, str]] = {
	"Evaluation Criteria": {
		"validate": "evaluation.evaluation.doctype.evaluation_criteria.evaluation_criteria.validate_criteria",
	},
	"Evaluation Criteria Group": {
		"validate": "evaluation.evaluation.doctype.evaluation_criteria_group.evaluation_criteria_group.validate_group",
	},
	"Evaluation Score Card": {
		"validate": "evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card.compute_total",
		"on_update": "evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card.refresh_ranking",
	},
	"Force Arrangement": {
		"validate": "evaluation.order_of_battle.doctype.force_arrangement.force_arrangement.validate_force",
	},
	"Enemy Order of Battle": {
		"validate": "evaluation.order_of_battle.doctype.enemy_order_of_battle.enemy_order_of_battle.validate_ob",
	},
	"Daily Activities": {
		"validate": "evaluation.reconnaissance.doctype.daily_activities.daily_activities.validate_activity",
		"on_submit": "evaluation.reconnaissance.doctype.daily_activities.daily_activities.after_submit_activity",
		"on_cancel": "evaluation.reconnaissance.doctype.daily_activities.daily_activities.on_cancel_activity",
	},
	"Intel Report": {
		"validate": "evaluation.operations.doctype.intel_report.intel_report.validate_intel",
	},
	"Target": {
		# validate_target() also writes the status log, so there is no on_update
		# handler (that used to log every state change twice).
		"validate": "evaluation.targeting.doctype.target.target.validate_target",
	},
	"Operation Order": {
		"validate": "evaluation.operations.doctype.operation_order.operation_order.validate_operation",
	},
	"Situation Report": {
		"validate": "evaluation.operations.doctype.situation_report.situation_report.validate_sitrep",
	},
	"Casualty Report": {
		"validate": "evaluation.operations.doctype.casualty_report.casualty_report.compute_casualties",
	},
	"Personality": {
		"before_save": "evaluation.personnel.doctype.personality.personality.set_full_name",
	},
	"Threat Assessment": {
		"validate": "evaluation.operations.doctype.threat_assessment.threat_assessment.compute_threat",
	},
	# ------------------------------------------------------------------ access
	# Row level permissions are cached per user; drop the cache as soon as the
	# assignment can change so a revoked unit is revoked immediately.
	"User": {
		"on_update": "evaluation.permissions.clear_scope_cache",
		"after_delete": "evaluation.permissions.clear_scope_cache",
	},
	"Evaluation Unit": {
		"on_update": "evaluation.permissions.clear_scope_cache",
		"on_trash": "evaluation.permissions.clear_scope_cache",
	},
}


def _build_doc_events() -> dict[str, dict[str, list[str]]]:
	"""Merge the app-wide rules with the DocType specific hooks.

	Frappe composes every handler listed for an event (``Document.run_method`` walks
	``doc_events[doctype][event]`` and then ``doc_events["*"][event]``), so the common
	rules are a *list entry*, not a separate wildcard key: a wildcard would run for every
	document of every app installed on the site.
	"""
	events: dict[str, dict[str, list[str]]] = {
		doctype: {"validate": [COMMON_RULES]} for doctype in _shipped_doctypes()
	}
	for doctype, hooks_for_doctype in _DOC_EVENT_HOOKS.items():
		merged = events.setdefault(doctype, {})
		for event, handler in hooks_for_doctype.items():
			merged.setdefault(event, []).append(handler)
	return events


doc_events = _build_doc_events()

# ---------------------------------------------------------------------------
# Scheduled tasks
# ---------------------------------------------------------------------------
scheduler_events = {
	"daily": [
		"evaluation.tasks.expire_targets",
		"evaluation.tasks.refresh_observation_freshness",
	],
	"weekly": [
		"evaluation.tasks.flag_stale_intel",
	],
	"hourly": ["evaluation.tasks.recompute_priority_scores"],
}

# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
ROLE_HIERARCHY = {
	"Evaluation Manager": ("Evaluation User",),
	"Evaluation Commander": ("Evaluation Manager",),
	"Evaluation Intel Officer": ("Evaluation User",),
	"Evaluation Ops Officer": ("Evaluation User",),
	"Evaluation Fires Officer": ("Evaluation User",),
	"Evaluation Logistics Officer": ("Evaluation User",),
}

# Row level security: a user assigned to one Evaluation Unit must not see (or
# open) records of another unit.  ``evaluation.permissions.UNIT_SCOPED`` is the
# single source of truth; the functions are generated from it.
_UNIT_SCOPED = {
	"Daily Activities": "daily_activities",
	"Evaluation Score Card": "evaluation_score_card",
	"Casualty Report": "casualty_report",
	"Intel Report": "intel_report",
	"Operation Order": "operation_order",
	"Situation Report": "situation_report",
	"Threat Assessment": "threat_assessment",
	"Enemy Order of Battle": "enemy_order_of_battle",
	"Force Arrangement": "force_arrangement",
	"Personality": "personality",
	"Target": "target",
}

permission_query_conditions = {
	doctype: f"evaluation.permissions.{slug}_query" for doctype, slug in _UNIT_SCOPED.items()
}

has_permission = {
	doctype: f"evaluation.permissions.has_{slug}_permission" for doctype, slug in _UNIT_SCOPED.items()
}

# ---------------------------------------------------------------------------
# Global search
# ---------------------------------------------------------------------------
global_search_doctypes = {
	"Default": [
		{"doctype": "Target", "index": 1},
		{"doctype": "Enemy Order of Battle", "index": 2},
		{"doctype": "Force Arrangement", "index": 3},
		{"doctype": "Daily Activities", "index": 4},
		{"doctype": "Intel Report", "index": 5},
		{"doctype": "Situation Report", "index": 6},
		{"doctype": "Operation Order", "index": 7},
		{"doctype": "Personality", "index": 8},
		{"doctype": "Evaluation Unit", "index": 9},
		{"doctype": "Threat Assessment", "index": 10},
	]
}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
fixtures = [
	{"dt": "Role", "filters": [["name", "like", "Evaluation%"]]},
	{
		"dt": "Workflow",
		"filters": [
			[
				"document_type",
				"in",
				[
					"Daily Activities",
					"Intel Report",
					"Target",
					"Operation Order",
					"Situation Report",
					"Casualty Report",
					"Threat Assessment",
				],
			]
		],
	},
	# only this app's states/actions - an unfiltered fixture would export every
	# workflow state of every installed app
	{
		"dt": "Workflow State",
		"filters": [
			[
				"name",
				"in",
				[
					"Draft",
					"Pending Review",
					"Validated",
					"Approved",
					"Active",
					"Rejected",
					"Closed",
					"Cancelled",
				],
			]
		],
	},
	{
		"dt": "Workflow Action Master",
		"filters": [
			[
				"name",
				"in",
				["Submit for Review", "Validate", "Approve", "Reject", "Reopen", "Close", "Activate"],
			]
		],
	},
	{
		"dt": "Notification",
		"filters": [["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]]],
	},
	{
		"dt": "Dashboard",
		"filters": [["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]]],
	},
	{
		"dt": "Dashboard Chart",
		"filters": [["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]]],
	},
	{
		"dt": "Number Card",
		"filters": [["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]]],
	},
	{
		"dt": "Report",
		"filters": [
			["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]],
			["is_standard", "=", "Yes"],
		],
	},
	{
		"dt": "Print Format",
		"filters": [["module", "in", ["Evaluation", "Activity Processing Engine", "Data Review Center"]]],
	},
]

# ---------------------------------------------------------------------------
# Boot, install, jinja
# ---------------------------------------------------------------------------
boot_session = "evaluation.boot.boot_session"

after_install = "evaluation.setup.after_install"
after_migrate = "evaluation.setup.after_migrate"
before_uninstall = "evaluation.setup.before_uninstall"

jinja = {
	"methods": [
		"evaluation.utils.get_force_display_name",
		"evaluation.utils.get_readiness_color",
		"evaluation.utils.get_unit_strength",
	],
	"filters": [
		"evaluation.utils.mask_coordinates",
		"evaluation.utils.format_mgrs",
	],
}

extend_doctype_class = {}
