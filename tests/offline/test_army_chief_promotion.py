# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""`Army Chief` must be a document DocType, not a child table.

Decision (2026-11-28): the army commander is an evaluation subject, so it has to
exist as a document - ``Evaluation Score Card.subject_type`` offers it and the
Link has to resolve. The regression guards below fail if it is demoted again or
if any Link is pointed at a child table.
"""

from __future__ import annotations

import json
import pathlib
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTRACT = json.loads((APP_ROOT / "docs" / "schema_contract.json").read_text(encoding="utf-8"))

#: DocTypes provided by Frappe itself, not by this app
CORE_DOCTYPES = {
    "User", "Role", "File", "Comment", "Currency", "Workflow", "Workflow State",
    "Workflow Action Master", "Notification", "Dashboard", "Dashboard Chart",
    "Number Card", "Report", "Print Format", "Email Template", "DocType",
}
PATCH = APP_ROOT / "evaluation/patches/v0_2/promote_army_chief.py"
PATCHES_TXT = APP_ROOT / "evaluation" / "patches.txt"


class TestArmyChiefIsADocument(unittest.TestCase):
    def test_not_a_child_table(self):
        self.assertEqual(CONTRACT["Army Chief"]["istable"], 0)

    def test_has_permissions(self):
        self.assertIn("Evaluation Manager", CONTRACT["Army Chief"]["roles"])
        self.assertIn("Evaluation User", CONTRACT["Army Chief"]["roles"])

    def test_tree_columns_are_gone(self):
        columns = CONTRACT["Army Chief"]["columns"]
        for column in ("lft", "rgt", "old_parent"):
            self.assertNotIn(column, columns)

    def test_key_fields_survive(self):
        columns = CONTRACT["Army Chief"]["columns"]
        for column in ("first_name", "employee_name", "evaluation_unit", "army_commander"):
            self.assertIn(column, columns)

    def test_shows_a_readable_title_in_links(self):
        meta = json.loads(
            (APP_ROOT / "evaluation/personnel/doctype/army_chief/army_chief.json").read_text()
        )
        self.assertEqual(meta.get("title_field"), "employee_name")
        self.assertEqual(meta.get("show_title_field_in_link"), 1)


class TestRelationshipsAreValid(unittest.TestCase):
    def test_force_arrangement_links_to_the_document(self):
        links = CONTRACT["Force Arrangement"]["links"]
        self.assertEqual(links["army_chief"], "Army Chief")
        self.assertEqual(CONTRACT["Army Chief"]["istable"], 0)
        # the field must not slide back to a Table (that is what the patch migrated)
        self.assertNotIn("army_chief", CONTRACT["Force Arrangement"]["tables"])

    def test_every_link_targets_a_document(self):
        for doctype, spec in CONTRACT.items():
            for fieldname, target in spec["links"].items():
                if target in CORE_DOCTYPES:
                    continue
                with self.subTest(doctype=doctype, field=fieldname):
                    self.assertIn(target, CONTRACT, f"{doctype}.{fieldname} -> {target}")
                    self.assertEqual(
                        CONTRACT[target]["istable"], 0,
                        f"{doctype}.{fieldname} links to the child table {target}",
                    )

    def test_every_table_targets_a_child_table(self):
        for doctype, spec in CONTRACT.items():
            for fieldname, target in spec["tables"].items():
                with self.subTest(doctype=doctype, field=fieldname):
                    self.assertIn(target, CONTRACT, f"{doctype}.{fieldname} -> {target}")
                    self.assertEqual(
                        CONTRACT[target]["istable"], 1,
                        f"{doctype}.{fieldname} is a Table but {target} is a document",
                    )

    def test_subject_links_target_documents(self):
        card = CONTRACT["Evaluation Score Card"]
        for subject, fieldname in (
            ("Personality", "personality"),
            ("Army Chief", "army_chief"),
            ("Force Arrangement", "force_arrangement"),
        ):
            with self.subTest(subject=subject):
                self.assertEqual(card["links"][fieldname], subject)
                self.assertEqual(CONTRACT[subject]["istable"], 0)


class TestMigrationPatch(unittest.TestCase):
    def test_patch_is_registered(self):
        self.assertTrue(PATCH.exists())
        self.assertIn("evaluation.patches.v0_2.promote_army_chief", PATCHES_TXT.read_text())

    def test_patch_defines_execute_and_is_guarded(self):
        source = PATCH.read_text(encoding="utf-8")
        self.assertIn("def execute()", source)
        # it must never drop a column that still carries data
        self.assertIn("carry data", source)
        self.assertIn("has_column", source)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
