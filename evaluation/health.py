# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Health checks for the Evaluation app.

Run with::

    bench --site mysite execute evaluation.health.run_checks

Returns a structured report so a deployment can verify that the environment,
the schema and the desk surfaces are all in place.
"""

from __future__ import annotations

import json
from pathlib import Path

import frappe

MODULES = (
	"Evaluation",
	"Reconnaissance",
	"Order Of Battle",
	"Targeting",
	"Operations",
	"Personnel",
	"Activity Processing Engine",
	"Data Review Center",
)


def seeded_doctypes() -> list[str]:
	"""The DocTypes ``seed_reference_data`` fills - and therefore the ones worth checking."""
	from evaluation.setup_data import BOOTSTRAP_DOCS

	return list(BOOTSTRAP_DOCS)


def tree_roots(doctype: str, parent_field: str) -> int:
	"""Rows that are tree roots: parent empty **or** null.

	Frappe's own tree reader uses ``ifnull(parent, '') = ''`` (``desk/treeview.py``), and a
	link field left unset is stored as ``NULL`` - so counting only ``""`` reports a healthy
	tree as rootless. ``{"field": ("in", ("", None))}`` does not help either: SQL
	``IN ('', NULL)`` never matches a NULL row.
	"""
	return frappe.db.count(doctype, {parent_field: ""}) + frappe.db.count(doctype, {parent_field: None})


def tree_root_problem(total: int, roots: int) -> str | None:
	"""Return why a tree DocType is unrenderable, or ``None`` when it is fine.

	An empty tree renders no page, so it is fine; a tree with rows but no root is not.
	"""
	if total and not roots:
		return f"{total} nodes but no root node - its tree view stays blank"
	return None


def field_drift(declared: list[str], actual: list[str]) -> list[str]:
	"""Fields the DocType JSON declares that the site's meta does not know about.

	``migrate`` compares the JSON's timestamp with the record in ``tabDocType`` and skips
	a DocType that does not look newer, so a site can run the current code against an
	older ``tabDocField``.  ``Governorate`` was in exactly that state on ``frappe.com``:
	the registry had no ``governorate_name``, so the autoname could not be built and the
	loader stopped with ``No Label is required`` - a message that names nothing useful.
	"""
	return sorted(set(declared) - set(actual))


#: DocType-level settings that decide how a document is named and stored.  A site whose
#: record differs from the file is running a different DocType than the app ships, even
#: when every field exists - ``autoname`` most of all.
META_KEYS = (
	"autoname",
	"module",
	"istable",
	"issingle",
	"is_tree",
	"nsm_parent_field",
	"title_field",
)


def meta_drift(declared: dict, actual: dict) -> list[str]:
	"""Differences between the DocType as shipped and the DocType as registered."""

	def normalise(value):
		if isinstance(value, bool):
			return value
		if value in (None, "", 0):
			return "" if isinstance(value, str) or value is None else value
		if isinstance(value, int):
			return bool(value)
		return str(value).strip()

	differences = []
	for key in META_KEYS:
		want = normalise(declared.get(key))
		got = normalise(actual.get(key))
		if want != got:
			differences.append(f"{key}: app {want!r}, site {got!r}")
	return differences


def _declared_doctypes() -> dict[str, dict]:
	"""``{doctype: {"module": ..., "fields": [names]}}`` from the JSON files this app ships."""
	import frappe as _frappe  # local alias keeps the pure helpers importable

	found: dict[str, dict] = {}
	for path in Path(_frappe.get_app_path("evaluation")).glob("*/doctype/*/*.json"):
		try:
			data = json.loads(path.read_text())
		except (OSError, json.JSONDecodeError):
			continue
		if not isinstance(data, dict) or not data.get("name"):
			continue
		found[data["name"]] = {
			"module": data.get("module") or "Evaluation",
			"autoname": data.get("autoname") or "",
			"istable": bool(data.get("istable")),
			"issingle": bool(data.get("issingle")),
			"is_tree": bool(data.get("is_tree")),
			"nsm_parent_field": data.get("nsm_parent_field") or "",
			"title_field": data.get("title_field") or "",
			"fields": [field["fieldname"] for field in data.get("fields") or [] if field.get("fieldname")],
		}
	return found


def schema_drift(doctypes: list[str]) -> list[str]:
	"""``DocType.field`` for every declared field the site does not have."""
	declared = _declared_doctypes()
	problems: list[str] = []
	for doctype in doctypes:
		spec = declared.get(doctype)
		if not spec:
			continue
		site_fields = [field.fieldname for field in frappe.get_meta(doctype).fields]
		for name in field_drift(spec["fields"], site_fields):
			problems.append(f"{doctype}.{name}")
	return problems


def doctype_meta_drift(doctypes: list[str]) -> list[str]:
	"""``DocType: key`` for every DocType whose registered settings differ from the file."""
	declared = _declared_doctypes()
	problems: list[str] = []
	for doctype in doctypes:
		spec = declared.get(doctype)
		if not spec:
			continue
		meta = frappe.get_meta(doctype)
		actual = {
			"module": frappe.db.get_value("DocType", doctype, "module"),
			"autoname": meta.autoname,
			"istable": bool(meta.istable),
			"issingle": bool(meta.issingle),
			"is_tree": bool(meta.get("is_tree")),
			"nsm_parent_field": meta.get("nsm_parent_field") or "",
			"title_field": meta.get("title_field") or "",
		}
		for difference in meta_drift(spec, actual):
			problems.append(f"{doctype}: {difference}")
	return problems


def resync_doctypes(verbose: bool = True) -> dict:
	"""Force Frappe to re-read every DocType JSON this app ships.

	Use it when ``run_checks`` reports *doctype fields match the code* as failed.  A plain
	``migrate`` can skip a DocType (see :func:`field_drift`); ``reload_doc(..., force=True)``
	cannot.
	"""
	declared = _declared_doctypes()
	failed: list[str] = []
	for name, spec in sorted(declared.items()):
		try:
			frappe.reload_doc(spec["module"], "doctype", name, force=True)
		except Exception:
			failed.append(name)
			if verbose:
				print(f"  ! {name}: {frappe.get_traceback(with_context=False).strip().splitlines()[-1]}")
	frappe.db.commit()
	frappe.clear_cache()
	if verbose:
		print(f"Resynced {len(declared) - len(failed)}/{len(declared)} DocTypes from the app's JSON")
	return {"doctypes": len(declared), "failed": failed}


def _check(name: str, ok: bool, detail: str = "") -> dict:
	return {"check": name, "ok": bool(ok), "detail": detail}


def run_checks(verbose: bool = True, full: bool = False) -> dict:
	"""Run every health check and return ``{"passed": n, "failed": n, "checks": [...]}``.

	:param verbose: print a human readable report.
	:param full: also *execute* every shipped report (slow - use it from the CLI,
		not from the HTTP endpoint).
	"""
	results: list[dict] = []

	# ------------------------------------------------------------------ runtime
	results.append(_check("frappe version 15.x or 16.x", _frappe_supported(), frappe.__version__))
	results.append(_check("python >= 3.10", _py_ok(), _py_version()))
	results.append(_check("site database reachable", _db_ok()))

	# ------------------------------------------------------------------ schema
	doctypes = frappe.get_all("DocType", filters={"module": ("in", MODULES)}, pluck="name")
	results.append(_check("evaluation doctypes installed", len(doctypes) >= 79, f"{len(doctypes)} doctypes"))

	broken = _broken_controllers(doctypes)
	results.append(_check("all controllers importable", not broken, ", ".join(broken) if broken else "ok"))

	missing_tables = [
		dt for dt in doctypes if not frappe.get_meta(dt).istable and not frappe.db.table_exists(dt)
	]
	results.append(
		_check(
			"all tables exist", not missing_tables, ", ".join(missing_tables[:5]) if missing_tables else "ok"
		)
	)

	drift = schema_drift(doctypes)
	results.append(
		_check(
			"doctype fields match the code",
			not drift,
			(
				f"{len(drift)} field(s) missing on this site: {', '.join(drift[:6])}"
				f"{' ...' if len(drift) > 6 else ''} - run evaluation.health.resync_doctypes"
				if drift
				else "ok"
			),
		)
	)

	meta_problems = doctype_meta_drift(doctypes)
	results.append(
		_check(
			"doctype definitions match the code",
			not meta_problems,
			(
				f"{len(meta_problems)} difference(s): {'; '.join(meta_problems[:4])}"
				f"{' ...' if len(meta_problems) > 4 else ''} - run evaluation.health.resync_doctypes"
				if meta_problems
				else "ok"
			),
		)
	)

	# ------------------------------------------------------------- reference data
	# the list comes from the seed data itself: this check used to demand an
	# "Evaluation Unit", which the app never seeds (units are the product owner's data,
	# created by the admin or by `evaluation.demo_data.create_demo_data`)
	for doctype in seeded_doctypes():
		count = frappe.db.count(doctype)
		results.append(_check(f"reference data: {doctype}", count >= 1, f"{count} rows"))

	# ------------------------------------------------------------ tree integrity
	# A tree DocType whose rows have no root (empty parent field) breaks its own desk page:
	# ``treeview.js::get_root`` reads ``r.message[0].value`` and the server returns ``[]``,
	# so the browser logs "Unable to handle success response {message: Array(0)}" and the
	# page stays blank (seen in the bench run of 2026-11-28). An *empty* tree is fine - no
	# page to break - but rows without a root never are.
	tree_doctypes = [
		dt for dt in doctypes if frappe.get_meta(dt).get("is_tree") and frappe.db.table_exists(dt)
	]
	tree_problems = []
	for doctype in tree_doctypes:
		parent_field = frappe.get_meta(doctype).get("nsm_parent_field")
		if not parent_field:
			continue
		total = frappe.db.count(doctype)
		problem = tree_root_problem(total, tree_roots(doctype, parent_field))
		if problem:
			tree_problems.append(f"{doctype}: {problem}")
	results.append(
		_check(
			"every tree has a root",
			not tree_problems,
			"; ".join(tree_problems) if tree_problems else f"{len(tree_doctypes)} trees",
		)
	)

	# ----------------------------------------------------------------- surfaces
	# the expected numbers come from the same specs the installer uses, so a spec that is
	# added or removed can never drift away from this check
	from evaluation.notification_builder import NOTIFICATIONS
	from evaluation.print_builder import PRINT_FORMATS
	from evaluation.report_builder import REPORT_SPECS
	from evaluation.workspace_builder import DASHBOARD_SPECS, WORKSPACE_SPECS

	expected_charts = sorted(
		{row["chart_name"] for spec in WORKSPACE_SPECS for row in spec.get("charts", []) or []}
		| {row["chart_name"] for spec in DASHBOARD_SPECS for row in spec.get("chart_defs", []) or []}
	)
	expected_cards = sorted(
		{row["label"] for spec in WORKSPACE_SPECS for row in spec.get("number_cards", []) or []}
		| {row["label"] for spec in DASHBOARD_SPECS for row in spec.get("card_defs", []) or []}
	)

	surfaces = (
		("Workspaces", frappe.db.count("Workspace", {"module": ("in", MODULES)}), len(WORKSPACE_SPECS)),
		("Reports", frappe.db.count("Report", {"module": ("in", MODULES)}), len(REPORT_SPECS)),
		(
			"Dashboard Charts",
			frappe.db.count("Dashboard Chart", {"name": ("in", expected_charts)}),
			len(expected_charts),
		),
		(
			"Number Cards",
			frappe.db.count("Number Card", {"name": ("in", expected_cards)}),
			len(expected_cards),
		),
		(
			"Dashboards",
			frappe.db.count(
				"Dashboard", {"name": ("in", [row["dashboard_name"] for row in DASHBOARD_SPECS])}
			),
			len(DASHBOARD_SPECS),
		),
		("Print Formats", frappe.db.count("Print Format", {"module": ("in", MODULES)}), len(PRINT_FORMATS)),
		("Notifications", frappe.db.count("Notification", {"module": ("in", MODULES)}), len(NOTIFICATIONS)),
		(
			"Workflows",
			frappe.db.count(
				"Workflow",
				{
					"document_type": (
						"in",
						[
							"Daily Activities",
							"Intel Report",
							"Target",
							"Operation Order",
							"Situation Report",
							"Threat Assessment",
						],
					)
				},
			),
			6,
		),
		("Roles", frappe.db.count("Role", {"name": ("like", "Evaluation%")}), 7),
	)
	for label, count, minimum in surfaces:
		results.append(_check(f"desk surface: {label}", count >= minimum, f"{count}"))

	# ------------------------------------------------------------- broken reports
	if full:
		bad_reports = _broken_reports()
		results.append(
			_check(
				"all query reports execute",
				not bad_reports,
				", ".join(bad_reports[:5]) if bad_reports else "ok",
			)
		)

	passed = sum(1 for r in results if r["ok"])
	failed = len(results) - passed

	if verbose:
		print(f"\nEvaluation health check — {passed} passed, {failed} failed\n")
		for row in results:
			mark = "✔" if row["ok"] else "✘"
			print(f"  {mark} {row['check']:44} {row['detail']}")

	return {"passed": passed, "failed": failed, "checks": results}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _py_version() -> str:
	import platform

	return platform.python_version()


def _py_ok() -> bool:
	import sys

	# Frappe v15 supports Python 3.10+; the app is tested on 3.11/3.12.
	return sys.version_info >= (3, 10)


def _frappe_supported() -> bool:
	"""True when the running framework is a supported major version."""
	return frappe.__version__.split(".", 1)[0] in ("15", "16")


def _db_ok() -> bool:
	try:
		frappe.db.sql("select 1")
		return True
	except Exception:
		return False


def _broken_controllers(doctypes: list[str]) -> list[str]:
	from frappe.model.document import import_controller

	broken = []
	for doctype in doctypes:
		try:
			import_controller(doctype)
		except Exception:
			broken.append(doctype)
	return broken


def _broken_reports() -> list[str]:
	from evaluation.report_builder import REPORT_SPECS, run_report

	broken = []
	for spec in REPORT_SPECS:
		try:
			run_report(spec["report_name"], {})
		except Exception:
			broken.append(spec["report_name"])
	return broken


@frappe.whitelist()
def health():
	"""Whitelisted variant for monitoring endpoints (``/api/method/evaluation.health.health``).

	Restricted to Evaluation Manager / System Manager: the payload lists DocType
	and table names, which is infrastructure information.
	"""
	frappe.only_for(("System Manager", "Evaluation Manager"))
	report = run_checks(verbose=False, full=False)
	report["status"] = "ok" if report["failed"] == 0 else "degraded"
	return report
