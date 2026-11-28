# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Target - an enemy target with CARVER analysis and BDA assessment.

Business rules
--------------
* Approval requires coordinates and an intel source.
* A Time Sensitive Target (TST) is always at least ``High`` priority and is
  closed automatically once the validity window (``TST_VALIDITY_HOURS``) has
  passed since the linked intel report.
* ``priority_score`` (0-100) is derived from CARVER, confidence, source
  reliability and information freshness.  See :data:`WEIGHTS`.
* Every workflow state change is written to the ``status_log`` child table.

This module is intentionally free of side effects other than the target doctype
itself so it can be reused from scheduled jobs (see :mod:`evaluation.tasks`).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_datetime, now_datetime, time_diff_in_hours

# ---------------------------------------------------------------------------
# Scoring model
# ---------------------------------------------------------------------------
#: relative weight of each pillar of the priority score (must sum to 1.0)
WEIGHTS = {"carver": 0.45, "confidence": 0.25, "reliability": 0.20, "freshness": 0.10}

#: the six CARVER criteria, each scored 1-5 on the child table
CARVER_CRITERIA = (
	"Criticality",
	"Accessibility",
	"Recuperability",
	"Vulnerability",
	"Effect",
	"Recognizability",
)
CARVER_MAX_PER_LINE = 5
CARVER_MAX = CARVER_MAX_PER_LINE * len(CARVER_CRITERIA)

CONFIDENCE_SCORE = {"High": 1.0, "Medium": 0.7, "Low": 0.4}
RELIABILITY_SCORE = {"A": 1.0, "B": 0.85, "C": 0.7, "D": 0.5, "E": 0.3, "F": 0.1}

#: (minimum score, priority range) - evaluated top down
PRIORITY_BANDS = ((90.0, "Critical"), (70.0, "High"), (40.0, "Medium"), (0.0, "Low"))

#: a time sensitive target stops being actionable after this many hours
TST_VALIDITY_HOURS = 6

#: workflow states that mean "still live and actionable" - these are the only
#: states the Target Approval workflow reaches before it is closed.  Keep this
#: tuple in sync with ``setup_data.WORKFLOWS`` (a test enforces it).
LIVE_STATES = ("Validated", "Approved")


class Target(Document):
	def validate(self):
		validate_target(self, None)


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------
def validate_target(doc, method=None):
	"""Validate the target and refresh every derived field.

	Registered in ``hooks.py`` as the ``validate`` handler for Target.
	"""
	_apply_tst_rules(doc)
	_validate_required_for_approval(doc)
	doc.priority_score = compute_priority_score(doc)
	doc.priority_range = priority_range_for(doc.priority_score)
	log_status_change(doc)


def log_status_change(doc, method=None):
	"""Append a row to ``status_log`` whenever the workflow state changes."""
	previous = doc.get_doc_before_save()
	if previous is None:
		return
	old_state = previous.workflow_state
	new_state = doc.workflow_state
	if old_state == new_state:
		return

	doc.append(
		"status_log",
		{
			"changed_on": now_datetime(),
			"from_status": old_state or "",
			"to_status": new_state or "",
			"changed_by": frappe.session.user,
			"remarks": _("State changed from {0} to {1}").format(old_state or "-", new_state or "-"),
		},
	)


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def compute_priority_score(doc) -> float:
	"""Return the 0-100 priority score of a target document."""
	carver = _carver_ratio(doc)
	confidence = CONFIDENCE_SCORE.get(doc.confidence, 0.0)
	reliability = RELIABILITY_SCORE.get(doc.source_reliability, 0.0)
	freshness = _freshness_ratio(doc)

	score = (
		carver * WEIGHTS["carver"]
		+ confidence * WEIGHTS["confidence"]
		+ reliability * WEIGHTS["reliability"]
		+ freshness * WEIGHTS["freshness"]
	)
	return round(min(max(score, 0.0), 1.0) * 100, 2)


def priority_range_for(score: float) -> str:
	for threshold, label in PRIORITY_BANDS:
		if flt(score) >= threshold:
			return label
	return "Low"


def _carver_ratio(doc) -> float:
	lines = doc.get("carver_lines") or []
	if not lines:
		return 0.0
	total = sum(min(max(cint(line.score), 0), CARVER_MAX_PER_LINE) for line in lines)
	return min(total / CARVER_MAX, 1.0)


def _freshness_ratio(doc) -> float:
	"""How recent the underlying intel is, as a 0-1 ratio."""
	if not doc.intel_source:
		return 0.5
	reported_on = frappe.db.get_value("Intel Report", doc.intel_source, "report_datetime")
	if not reported_on:
		return 0.5

	age_hours = time_diff_in_hours(now_datetime(), get_datetime(reported_on))
	if age_hours < 0:
		return 1.0
	for limit, ratio in ((24, 1.0), (72, 0.8), (24 * 7, 0.6), (24 * 30, 0.4)):
		if age_hours <= limit:
			return ratio
	return 0.2


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
def _apply_tst_rules(doc):
	"""Time sensitive targets are flagged and never fall below High priority."""
	if not doc.is_tst and doc.target_type:
		doc.is_tst = cint(frappe.db.get_value("Target Type", doc.target_type, "is_tst"))
	if not doc.is_tst:
		return

	doc.priority_score = max(flt(doc.priority_score), 70.0)
	doc.priority_range = priority_range_for(doc.priority_score)


def _validate_required_for_approval(doc):
	if doc.workflow_state != "Approved":
		return
	if not (doc.latitude and doc.longitude):
		frappe.throw(
			_("Target {0} cannot be approved without coordinates.").format(doc.name),
			title=_("Missing coordinates"),
		)
	if not doc.intel_source:
		frappe.throw(
			_("Target {0} cannot be approved without an intel source.").format(doc.name),
			title=_("Missing intel source"),
		)


# ---------------------------------------------------------------------------
# Scheduled jobs (wired in evaluation.tasks)
# ---------------------------------------------------------------------------
def expire_targets() -> int:
	"""Close time sensitive targets whose validity window has passed.

	Only documents in a live workflow state (validated or approved) are
	touched, so drafts and already closed targets are left alone.  Returns the
	number of targets that were closed.
	"""
	rows = frappe.get_all(
		"Target",
		filters={"is_tst": 1, "workflow_state": ("in", LIVE_STATES)},
		fields=["name", "intel_source", "modified"],
		limit_page_length=0,
	)
	closed = 0
	for row in rows:
		reference = row.intel_source and frappe.db.get_value(
			"Intel Report", row.intel_source, "report_datetime"
		)
		reference = get_datetime(reference or row.modified)
		if time_diff_in_hours(now_datetime(), reference) < TST_VALIDITY_HOURS:
			continue

		doc = frappe.get_doc("Target", row.name)
		doc.append(
			"status_log",
			{
				"changed_on": now_datetime(),
				"from_status": doc.workflow_state or "",
				"to_status": "Closed",
				"changed_by": frappe.session.user or "Administrator",
				"remarks": _("Closed automatically after {0}h as a time sensitive target").format(
					TST_VALIDITY_HOURS
				),
			},
		)
		doc.workflow_state = "Closed"
		# the workflow transition is bypassed on purpose: this is a system action
		doc.flags.ignore_validate = True
		doc.flags.ignore_permissions = True
		doc.save()
		closed += 1

	return closed


def recompute_priorities(limit: int | None = None) -> int:
	"""Refresh ``priority_score`` / ``priority_range`` on every open target."""
	filters = {"workflow_state": ("not in", ("Closed", "Rejected"))}
	names = frappe.get_all(
		"Target", filters=filters, pluck="name", limit_page_length=limit or 0
	)
	changed = 0
	for name in names:
		doc = frappe.get_doc("Target", name)
		score = compute_priority_score(doc)
		priority_range = priority_range_for(score)
		if flt(doc.priority_score) == score and doc.priority_range == priority_range:
			continue
		frappe.db.set_value(
			"Target",
			name,
			{"priority_score": score, "priority_range": priority_range},
			update_modified=False,
		)
		changed += 1
	return changed


# ---------------------------------------------------------------------------
# Whitelisted helpers
# ---------------------------------------------------------------------------
@frappe.whitelist()
def refresh_priority(target: str) -> dict:
	"""Recompute the priority of a single target (used by the form button)."""
	doc = frappe.get_doc("Target", target)
	doc.check_permission("write")
	score = compute_priority_score(doc)
	priority_range = priority_range_for(score)
	doc.db_set(
		{"priority_score": score, "priority_range": priority_range}, update_modified=False
	)
	return {"priority_score": score, "priority_range": priority_range}


@frappe.whitelist()
def recompute_all_priorities(limit: int | None = None) -> dict:
	"""Recompute every open target's priority (list view action)."""
	frappe.only_for(("System Manager", "Evaluation Manager", "Evaluation Commander"))
	updated = recompute_priorities(limit=cint(limit) or None)
	return {"updated": updated}
