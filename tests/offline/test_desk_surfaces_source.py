# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""One source of truth for the desk surfaces, and the records must be complete.

Two invariants are pinned here:

* **No fixture JSON.** Every report, chart, card and dashboard is built from the Python
  specs as a *non-standard* record, because Frappe re-exports standard records into the app
  tree whenever a developer-mode site saves one (`frappe/modules/export_file.py`). A JSON
  fixture next to a spec is a second source of truth that wins on `bench migrate` and
  silently undoes a spec change.
* **Nothing is declared and then dropped.** The specs carry more than the record fields the
  builders used to write: report filters, report roles, and telemetry that belongs to a
  dashboard because its module has no workspace. Those are written, and the shape rules are
  checked here so they cannot rot.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKAGE = APP_ROOT / "evaluation"
DESK_RECORD_FOLDERS = ("report", "dashboard_chart", "number_card", "dashboard")


def load(name: str, path: pathlib.Path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	sys.modules[spec.name] = module
	spec.loader.exec_module(module)
	return module


sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
sys.path.insert(0, str(APP_ROOT))
from frappe_stub import install  # noqa: E402

install()

from evaluation import report_builder, workspace_builder  # noqa: E402
from evaluation.report_builder import REPORT_SPECS  # noqa: E402
from evaluation.workspace_builder import (  # noqa: E402
	DASHBOARD_SPECS,
	iter_card_specs,
	iter_chart_specs,
)


class TestNoFixtureJson(unittest.TestCase):
	"""A shipped JSON record would be re-exported on every save of a developer-mode site."""

	def test_no_desk_record_ships_as_json(self):
		found = [
			str(path.relative_to(APP_ROOT))
			for folder in DESK_RECORD_FOLDERS
			for path in PACKAGE.rglob(f"{folder}/*/*.json")
		]
		self.assertEqual(
			found,
			[],
			"desk records are built from the specs, not imported from fixtures:\n" + "\n".join(found),
		)

	def test_the_scan_would_notice_a_fixture(self):
		"""Negative control: the glob above must match a file if one exists."""
		probe = PACKAGE / "targeting" / "report" / "probe" / "probe.json"
		probe.parent.mkdir(parents=True, exist_ok=True)
		probe.write_text("{}", encoding="utf-8")
		try:
			found = [path for folder in DESK_RECORD_FOLDERS for path in PACKAGE.rglob(f"{folder}/*/*.json")]
			self.assertTrue(found)
		finally:
			probe.unlink()
			probe.parent.rmdir()


class TestReportSpecs(unittest.TestCase):
	def test_query_reports_carry_sql_and_script_reports_do_not(self):
		for spec in REPORT_SPECS:
			kind = spec.get("report_type", "Query Report")
			self.assertIn(kind, ("Query Report", "Script Report"), spec["report_name"])
			if kind == "Query Report":
				self.assertTrue(spec.get("query", "").strip(), spec["report_name"])
			else:
				self.assertFalse(spec.get("query", "").strip(), spec["report_name"])

	def test_script_reports_have_their_python_module(self):
		"""Frappe resolves ``<module>/report/<snake>/<snake>.py`` from the record's module."""
		missing = []
		for spec in REPORT_SPECS:
			if spec.get("report_type") != "Script Report":
				continue
			folder = PACKAGE / spec["module"].lower().replace(" ", "_") / "report"
			snake = spec["report_name"].lower().replace(" ", "_")
			script = folder / snake / f"{snake}.py"
			if not script.exists():
				missing.append(str(script.relative_to(APP_ROOT)))
				continue
			if "def execute(" not in script.read_text(encoding="utf-8"):
				missing.append(f"{script.relative_to(APP_ROOT)}: no execute()")
		self.assertEqual(missing, [], "\n".join(missing))

	def test_filters_are_complete(self):
		allowed = {
			"Check",
			"Currency",
			"Data",
			"Date",
			"Datetime",
			"Dynamic Link",
			"Float",
			"Fold",
			"Int",
			"Link",
			"Select",
			"Time",
		}
		for spec in REPORT_SPECS:
			for flt in spec.get("filters") or []:
				where = f"{spec['report_name']}.{flt.get('fieldname')}"
				self.assertIn(flt.get("fieldtype"), allowed, where)
				self.assertTrue(flt.get("label"), where)
				if flt.get("fieldtype") in ("Link", "Select"):
					self.assertTrue(flt.get("options"), where)

	def test_build_writes_filters_roles_and_report_type(self):
		captured = {}
		original = report_builder.save_standard_doc

		def capture(doctype, name, values, **kwargs):
			captured[name] = values
			return "created"

		report_builder.save_standard_doc = capture
		try:
			report_builder.build_reports()
		finally:
			report_builder.save_standard_doc = original

		self.assertEqual(len(captured), len(REPORT_SPECS))
		for name, values in captured.items():
			self.assertEqual(values["is_standard"], "No", name)
			self.assertTrue(values["roles"], name)
			self.assertIn("Has Role", {row["doctype"] for row in values["roles"]}, name)
		with_filters = next(values for values in captured.values() if values["filters"])
		self.assertEqual(with_filters["filters"][0]["doctype"], "Report Filter")
		self.assertTrue(with_filters["filters"][0]["fieldname"])


class TestRunReportDispatch(unittest.TestCase):
	"""``run_report`` must not run an empty SQL string for a Script Report."""

	def test_script_report_is_dispatched_to_its_execute(self):
		import frappe

		calls = {}

		def fake_execute(filters):
			calls["filters"] = filters
			return ["col"], [{"col": 1}]

		original = frappe.get_attr
		frappe.get_attr = lambda path: fake_execute
		try:
			result = report_builder.run_report("Data Review Queue Report", {"status": "Pending Review"})
		finally:
			frappe.get_attr = original

		self.assertEqual(result["result"], [{"col": 1}])
		self.assertEqual(calls["filters"]["status"], "Pending Review")

	def test_query_report_still_runs_its_sql(self):
		import frappe

		executed = {}

		def fake_sql(query, values, **kwargs):
			executed["query"] = query
			return [{"Evaluation Unit": "1st", "Cards": 2}]

		original = frappe.db.sql
		frappe.db.sql = fake_sql
		try:
			result = report_builder.run_report("Unit Ranking", {})
		finally:
			frappe.db.sql = original

		self.assertIn("tabEvaluation Score Card", executed["query"])
		self.assertEqual(result["columns"], ["Evaluation Unit", "Cards"])


class TestDashboardTelemetry(unittest.TestCase):
	def test_dashboard_definitions_are_built(self):
		charts = {chart["chart_name"] for chart, _module in iter_chart_specs()}
		cards = {card["label"] for card, _module in iter_card_specs()}
		for spec in DASHBOARD_SPECS:
			for name in spec.get("charts", []):
				self.assertIn(name, charts, spec["dashboard_name"])
			for name in spec.get("cards", []):
				self.assertIn(name, cards, spec["dashboard_name"])

	def test_no_name_is_built_twice(self):
		charts = [chart["chart_name"] for chart, _module in iter_chart_specs()]
		cards = [card["label"] for card, _module in iter_card_specs()]
		self.assertEqual(len(charts), len(set(charts)))
		self.assertEqual(len(cards), len(set(cards)))

	def test_build_charts_and_cards_writes_every_record(self):
		captured = []
		original = workspace_builder._save_doc

		def capture(doctype, name, values):
			captured.append((doctype, name, values))
			return "created"

		workspace_builder._save_doc = capture
		try:
			workspace_builder.build_charts_and_cards()
		finally:
			workspace_builder._save_doc = original

		charts = [row for row in captured if row[0] == "Dashboard Chart"]
		cards = [row for row in captured if row[0] == "Number Card"]
		self.assertEqual(len(charts), len({chart["chart_name"] for chart, _ in iter_chart_specs()}))
		self.assertEqual(len(cards), len({card["label"] for card, _ in iter_card_specs()}))
		for doctype, name, values in captured:
			self.assertEqual(values["is_standard"], 0, f"{doctype} {name}")
			self.assertTrue(values["module"], f"{doctype} {name}")

	def test_the_review_dashboard_groups_by_a_real_field(self):
		spec = next(row for row in DASHBOARD_SPECS if row["dashboard_name"] == "Pending Reviews")
		chart = spec["chart_defs"][0]
		self.assertEqual(chart["chart_type"], "Group By")
		self.assertTrue(chart.get("group_by_based_on"), "a Group By chart without a field renders nothing")
		self.assertNotIn("based_on", chart)

		doctype = json.loads(
			(PACKAGE / "data_review_center/doctype/data_review_queue/data_review_queue.json").read_text(
				encoding="utf-8"
			)
		)
		fields = {field["fieldname"]: field for field in doctype["fields"]}
		self.assertIn(chart["group_by_based_on"], fields)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
