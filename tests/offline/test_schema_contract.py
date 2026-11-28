# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The committed schema contract must match the DocType JSON files.

``docs/schema_contract.json`` is what the install gate diffs a real database
against, so a DocType change that forgets to refresh it would make the gate lie.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = APP_ROOT / "scripts" / "schema_contract.py"
CONTRACT = APP_ROOT / "docs" / "schema_contract.json"

CORE_DOCTYPES = {
    "User", "Role", "File", "Comment", "Currency", "Workflow", "Workflow State",
    "Workflow Action Master", "Notification", "Dashboard", "Dashboard Chart",
    "Number Card", "Report", "Print Format", "Email Template", "DocType",
}


def load_script():
    spec = importlib.util.spec_from_file_location("evaluation_schema_contract", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestSchemaContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = load_script()
        cls.contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        cls.generated = cls.script.build_contract()

    def test_contract_is_current(self):
        self.assertEqual(
            self.generated,
            self.contract,
            "docs/schema_contract.json is stale - run python scripts/schema_contract.py --write",
        )

    def test_every_link_resolves(self):
        known = set(self.contract) | CORE_DOCTYPES
        for doctype, spec in self.contract.items():
            for fieldname, target in spec["links"].items():
                with self.subTest(doctype=doctype, field=fieldname):
                    self.assertIn(target, known, f"{doctype}.{fieldname} -> {target}")

    def test_every_table_resolves_to_a_child_table(self):
        for doctype, spec in self.contract.items():
            for fieldname, target in spec["tables"].items():
                with self.subTest(doctype=doctype, field=fieldname):
                    self.assertIn(target, self.contract, f"{doctype}.{fieldname} -> {target}")
                    self.assertEqual(self.contract[target]["istable"], 1)

    def test_child_tables_have_parent_columns(self):
        for doctype, spec in self.contract.items():
            if not spec["istable"]:
                continue
            for column in ("parent", "parenttype", "parentfield"):
                with self.subTest(doctype=doctype, column=column):
                    self.assertIn(column, spec["columns"])

    def test_tree_tables_have_nested_set_columns(self):
        for doctype, spec in self.contract.items():
            if not spec["is_tree"]:
                continue
            for column in ("lft", "rgt", "old_parent"):
                with self.subTest(doctype=doctype, column=column):
                    self.assertIn(column, spec["columns"])

    def test_every_field_maps_to_a_column(self):
        for doctype, spec in self.contract.items():
            for fieldname in spec["fields"]:
                with self.subTest(doctype=doctype, field=fieldname):
                    self.assertIn(fieldname, spec["columns"])

    def test_no_document_doctype_ships_without_permissions(self):
        # child tables have no permissions of their own: they are reached through
        # their parent, so only document DocTypes are checked here
        for doctype, spec in self.contract.items():
            if spec["istable"]:
                continue
            with self.subTest(doctype=doctype):
                self.assertTrue(spec["roles"], f"{doctype} has no permission rows")

    def test_all_roles_are_app_roles(self):
        from tests.offline.workflow_fixture import workflow_roles

        app_roles = workflow_roles() | {"System Manager", "Administrator", "All", "Guest"}
        for doctype, spec in self.contract.items():
            for role in spec["roles"]:
                with self.subTest(doctype=doctype, role=role):
                    self.assertIn(role, app_roles)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
