# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The desk surfaces must hold together before a bench ever renders them.

A Workspace is a JSON document: ``content`` blocks point at charts, cards and
shortcuts *by name*, and the sidebar is a flat list where a ``Card Break`` opens a
group.  Every one of those references fails silently in the desk - an empty
shortcut row, a chart block that renders nothing - so the invariants are pinned
here, offline, against the same specs the installer uses.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
LINT = APP_ROOT / "scripts" / "workspace_lint.py"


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

from evaluation import setup  # noqa: E402
from evaluation.workspace_builder import WORKSPACE_SPECS, workspace_values  # noqa: E402

lint = load("evaluation_workspace_lint", LINT)


class TestShippedWorkspaces(unittest.TestCase):
    def test_every_spec_lints_clean(self):
        problems = []
        for spec in WORKSPACE_SPECS:
            problems.extend(lint.lint_spec(spec))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_built_workspace_lints_clean(self):
        problems = []
        for spec in WORKSPACE_SPECS:
            problems.extend(lint.lint_workspace_doc(workspace_values(spec)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_shortcut_row_is_populated(self):
        """The shortcut blocks render from the ``shortcuts`` child table."""
        for spec in WORKSPACE_SPECS:
            doc = workspace_values(spec)
            self.assertEqual(len(doc["shortcuts"]), len(spec["shortcuts"]), spec["label"])
            self.assertEqual(
                {row["label"] for row in doc["shortcuts"]},
                {row["label"] for row in spec["shortcuts"]},
            )

    def test_content_references_only_declared_objects(self):
        for spec in WORKSPACE_SPECS:
            doc = workspace_values(spec)
            charts = {row["chart_name"] for row in doc["charts"]}
            cards = {row["label"] for row in doc["links"] if row["type"] == "Card Break"}
            shortcuts = {row["label"] for row in doc["shortcuts"]}
            for block in json.loads(doc["content"]):
                data, btype = block["data"], block["type"]
                if btype == "chart":
                    self.assertIn(data["chart_name"], charts, spec["label"])
                if btype == "card":
                    self.assertIn(data["card_name"], cards, spec["label"])
                if btype == "shortcut":
                    self.assertIn(data["shortcut_name"], shortcuts, spec["label"])

    def test_sidebar_links_are_grouped(self):
        for spec in WORKSPACE_SPECS:
            links = workspace_values(spec)["links"]
            self.assertEqual(links[0]["type"], "Link", spec["label"])
            self.assertTrue(any(row["type"] == "Card Break" for row in links), spec["label"])


class TestLintCatchesBreakage(unittest.TestCase):
    def test_unknown_block_type(self):
        problems = lint.lint_content([{"type": "widget", "data": {"col": 4}}])
        self.assertTrue(any("unknown block type" in p for p in problems), problems)

    def test_chart_block_without_a_name(self):
        problems = lint.lint_content([{"type": "chart", "data": {"col": 6}}])
        self.assertTrue(any("chart_name" in p for p in problems), problems)

    def test_column_outside_the_grid(self):
        problems = lint.lint_content([{"type": "spacer", "data": {"col": 13}}])
        self.assertTrue(any("12-column" in p for p in problems), problems)

    def test_content_must_parse_to_a_list(self):
        problems = lint.lint_content("{not json")
        self.assertTrue(any("must be a list" in p for p in problems), problems)

    def test_content_accepts_a_json_string(self):
        self.assertEqual(lint.lint_content("[]")[0][:22], "content: is empty, the "[:22])

    def test_card_break_without_links(self):
        problems = lint.lint_links([{"type": "Card Break", "label": "Empty"}])
        self.assertTrue(any("has no links" in p for p in problems), problems)

    def test_link_to_unknown_doctype(self):
        spec = {
            "label": "Probe",
            "title": "Probe",
            "module": "Evaluation",
            "links": [{"type": "Card Break", "label": "C"}, {"type": "Link", "label": "X", "link_type": "DocType", "link_to": "Ghost"}],
            "shortcuts": [{"type": "DocType", "label": "X", "link_to": "Ghost"}],
        }
        problems = lint.lint_spec(spec, known_doctypes={"Target"})
        self.assertTrue(any("unknown DocType 'Ghost'" in p for p in problems), problems)

    def test_url_shortcut_without_url(self):
        problems = lint.lint_shortcuts([{"type": "URL", "label": "Docs"}])
        self.assertTrue(any("no url" in p for p in problems), problems)

    def test_unknown_child_field_is_reported(self):
        problems = lint.lint_links(
            [
                {"type": "Card Break", "label": "C"},
                {"type": "Link", "label": "X", "link_type": "DocType", "link_to": "Target", "doc_type": "Target"},
            ]
        )
        self.assertTrue(any("not a field of Workspace Link" in p for p in problems), problems)

    def test_private_workspace_without_for_user(self):
        doc = {
            "label": "Mine",
            "public": 0,
            "content": [],
            "links": [{"type": "Card Break", "label": "C"}, {"type": "Link", "label": "X", "link_type": "DocType", "link_to": "Target"}],
            "shortcuts": [{"type": "DocType", "label": "X", "link_to": "Target"}],
        }
        problems = lint.lint_workspace_doc(doc)
        self.assertTrue(any("no for_user" in p for p in problems), problems)


class TestInstallOrder(unittest.TestCase):
    def test_charts_exist_before_workspaces_are_written(self):
        steps = setup.AFTER_INSTALL_STEPS
        self.assertLess(steps.index("create_dashboards"), steps.index("create_workspaces"))

    def test_reports_exist_before_workspaces_are_written(self):
        steps = setup.AFTER_INSTALL_STEPS
        self.assertLess(steps.index("create_reports"), steps.index("create_workspaces"))

    def test_every_step_is_callable(self):
        for step in setup.AFTER_INSTALL_STEPS + setup.AFTER_MIGRATE_STEPS:
            self.assertTrue(callable(getattr(setup, step, None)), step)

    def test_migrate_refreshes_the_same_surfaces(self):
        for step in ("create_reports", "create_dashboards", "create_workspaces"):
            self.assertIn(step, setup.AFTER_MIGRATE_STEPS)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
