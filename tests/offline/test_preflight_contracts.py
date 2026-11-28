# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The repository contract checks must pass, and must actually detect drift.

Two things are verified here:

1. the real repository is clean according to every static contract check;
2. each checker reports a violation when one is deliberately introduced - a
   checker that never fails is worse than no checker at all.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
PREFLIGHT_PATH = APP_ROOT / "scripts" / "preflight.py"


def load_preflight():
    spec = importlib.util.spec_from_file_location("evaluation_preflight_offline", PREFLIGHT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve __module__ through sys.modules
    spec.loader.exec_module(module)
    return module


preflight = load_preflight()


def synthetic_doctype(tmp: pathlib.Path, name, fields, controller: str, extra: dict | None = None):
    """Write a DocType JSON + controller into ``tmp`` and return the schema map."""
    folder = tmp / "doctype" / name.lower().replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "doctype": "DocType",
        "name": name,
        "module": "Synthetic",
        "fields": [{"fieldname": field, "fieldtype": "Data"} for field in fields],
        "permissions": [{"role": "Evaluation User", "read": 1}],
    }
    payload.update(extra or {})
    json_path = folder / f"{name.lower().replace(' ', '_')}.json"
    json_path.write_text(json.dumps(payload), encoding="utf-8")
    (folder / f"{name.lower().replace(' ', '_')}.py").write_text(controller, encoding="utf-8")
    payload["_path"] = json_path
    return {name: payload}


class TestRepositoryIsClean(unittest.TestCase):
    """The shipped tree must satisfy every contract the installer relies on."""

    @classmethod
    def setUpClass(cls):
        cls.doctypes = preflight.load_doctypes()

    def _run_all(self):
        result = preflight.Result()
        checks = (
            ("check_encoding", (result,)),
            ("check_syntax", (result,)),
            ("check_controllers", (result, self.doctypes)),
            ("check_links", (result, self.doctypes)),
            ("check_roles", (result, self.doctypes)),
            ("check_hooks", (result,)),
            ("check_locale_files", (result,)),
            ("check_report_queries", (result, self.doctypes)),
            ("check_custom_fields", (result, self.doctypes)),
            ("check_fixture_shapes", (result, self.doctypes)),
            ("check_field_references", (result, self.doctypes)),
            ("check_seed_data", (result, self.doctypes)),
            ("check_record_folders", (result,)),
            ("check_patches", (result,)),
            ("check_modules", (result,)),
            ("check_module_folders", (result,)),
        )
        for name, args in checks:
            getattr(preflight, name)(*args)
        return result

    def test_no_errors(self):
        result = self._run_all()
        self.assertEqual(result.errors, [], "\n".join(result.errors))

    def test_expected_number_of_doctypes(self):
        self.assertGreaterEqual(len(self.doctypes), 79)

    def test_report_fixtures_encode_child_tables_as_lists(self):
        """A string ``filters`` makes install-app die at "'str' object ..."."""
        paths = sorted((APP_ROOT / "evaluation").rglob("report/*/*.json"))
        self.assertTrue(paths, "no report fixtures found")
        for path in paths:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsInstance(data.get("filters"), list, path)
            self.assertIsInstance(data.get("roles"), list, path)
            for row in data["filters"]:
                self.assertIsInstance(row, dict, path)

    def test_patches_txt_lives_inside_the_package(self):
        """bench only sees an app whose ``*/patches.txt`` is one level deep."""
        self.assertFalse((APP_ROOT / "patches.txt").exists())
        self.assertTrue((APP_ROOT / "evaluation" / "patches.txt").exists())

    def test_cli_exits_zero(self):
        completed = subprocess.run(
            [sys.executable, str(PREFLIGHT_PATH), "--quiet"],
            capture_output=True,
            text=True,
            cwd=APP_ROOT,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


class TestCheckersDetectDrift(unittest.TestCase):
    """Each check must fail when the invariant it guards is broken."""

    @classmethod
    def setUpClass(cls):
        # the JS branch of the field check reads hooks.py, so keep the real map
        cls.real_doctypes = preflight.load_doctypes()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)

    def probe_errors(self, doctypes) -> list[str]:
        """Errors that concern the synthetic probe, not the real repository."""
        result = preflight.Result()
        preflight.check_field_references(result, {**self.real_doctypes, **doctypes})
        return [error for error in result.errors if str(self.tmp) in error]

    def tearDown(self):
        self._tmp.cleanup()

    def test_undeclared_python_field_is_reported(self):
        doctypes = synthetic_doctype(
            self.tmp,
            "Probe Doc",
            ["declared_field"],
            "class ProbeDoc(Document):\n\tdef validate(self):\n\t\tself.missing_field = 1\n",
        )
        errors = self.probe_errors(doctypes)
        self.assertTrue(any("missing_field" in error for error in errors), errors)

    def test_undeclared_field_in_get_is_reported(self):
        doctypes = synthetic_doctype(
            self.tmp,
            "Probe Doc",
            ["declared_field"],
            'class ProbeDoc(Document):\n\tdef validate(self):\n\t\tself.get("ghost_field")\n',
        )
        errors = self.probe_errors(doctypes)
        self.assertTrue(any("ghost_field" in error for error in errors), errors)

    def test_declared_field_is_not_reported(self):
        doctypes = synthetic_doctype(
            self.tmp,
            "Probe Doc",
            ["declared_field"],
            "class ProbeDoc(Document):\n\tdef validate(self):\n\t\tself.declared_field = 1\n",
        )
        self.assertEqual(self.probe_errors(doctypes), [])

    def test_controller_name_mismatch_is_reported(self):
        doctypes = synthetic_doctype(
            self.tmp, "Probe Doc", ["f"], "class WrongName(Document):\n\tpass\n"
        )
        result = preflight.Result()
        preflight.check_controllers(result, doctypes)
        self.assertTrue(any("ProbeDoc" in error for error in result.errors), result.errors)

    def test_tree_without_nestedset_is_reported(self):
        doctypes = synthetic_doctype(
            self.tmp,
            "Probe Tree",
            ["f"],
            "class ProbeTree(Document):\n\tpass\n",
            extra={"is_tree": 1},
        )
        result = preflight.Result()
        preflight.check_controllers(result, doctypes)
        self.assertTrue(any("NestedSet" in error for error in result.errors), result.errors)

    def test_dangling_link_is_reported(self):
        doctypes = synthetic_doctype(self.tmp, "Probe Doc", ["f"], "class ProbeDoc(Document):\n\tpass\n")
        doctypes["Probe Doc"]["fields"].append(
            {"fieldname": "link", "fieldtype": "Link", "options": "Does Not Exist"}
        )
        result = preflight.Result()
        preflight.check_links(result, doctypes)
        self.assertTrue(any("Does Not Exist" in error for error in result.errors), result.errors)

    def test_link_to_a_child_table_is_reported(self):
        child = synthetic_doctype(self.tmp, "Probe Child", ["f"], "class ProbeChild(Document):\n\tpass\n")
        child["Probe Child"]["istable"] = 1
        parent = synthetic_doctype(self.tmp, "Probe Parent", ["f"], "class ProbeParent(Document):\n\tpass\n")
        parent["Probe Parent"]["fields"].append(
            {"fieldname": "link", "fieldtype": "Link", "options": "Probe Child"}
        )
        result = preflight.Result()
        preflight.check_links(result, {**child, **parent})
        self.assertTrue(
            any("child table" in error for error in result.errors), result.errors
        )

    def test_unknown_role_is_reported(self):
        doctypes = synthetic_doctype(self.tmp, "Probe Doc", ["f"], "class ProbeDoc(Document):\n\tpass\n")
        doctypes["Probe Doc"]["permissions"] = [{"role": "Phantom Role", "read": 1}]
        result = preflight.Result()
        preflight.check_roles(result, doctypes)
        self.assertTrue(any("Phantom Role" in error for error in result.errors), result.errors)

    def test_root_level_patches_txt_is_reported(self):
        (self.tmp / "patches.txt").write_text(
            "evaluation.patches.v0_1.normalize_naming_series\n", encoding="utf-8"
        )
        result = preflight.Result()
        preflight.check_patches(result, root=self.tmp)
        self.assertTrue(
            any("repository root" in error for error in result.errors), result.errors
        )

    def test_missing_package_patches_txt_is_reported(self):
        result = preflight.Result()
        preflight.check_patches(result, root=self.tmp)
        self.assertTrue(any("is missing" in error for error in result.errors), result.errors)

    def test_string_encoded_child_table_is_reported(self):
        folder = self.tmp / "probe" / "report" / "probe_report"
        folder.mkdir(parents=True)
        payload = {
            "doctype": "Report",
            "name": "Probe Report",
            "report_type": "Script Report",
            "filters": '[{"fieldname": "from_date"}]',
            "roles": [{"role": "System Manager"}],
        }
        (folder / "probe_report.json").write_text(json.dumps(payload), encoding="utf-8")
        result = preflight.Result()
        preflight.check_fixture_shapes(result, {}, app_root=self.tmp)
        self.assertTrue(any("child table" in error for error in result.errors), result.errors)

    def test_list_encoded_child_table_passes(self):
        folder = self.tmp / "probe" / "report" / "probe_report"
        folder.mkdir(parents=True)
        payload = {
            "doctype": "Report",
            "name": "Probe Report",
            "report_type": "Script Report",
            "filters": [{"fieldname": "from_date"}],
            "roles": [{"role": "System Manager"}],
        }
        (folder / "probe_report.json").write_text(json.dumps(payload), encoding="utf-8")
        result = preflight.Result()
        preflight.check_fixture_shapes(result, {}, app_root=self.tmp)
        self.assertEqual(result.errors, [])

    def test_js_field_reference_is_reported(self):
        js_path = self.tmp / "probe.js"
        js_path.write_text('frappe.ui.form.on("Probe Doc", { refresh(frm) { frm.doc.ghost_js_field; } });')
        fields = preflight._js_field_references(js_path.read_text())
        self.assertIn("ghost_js_field", fields)




class TestCustomFieldContract(unittest.TestCase):
    """A Custom Field that re-declares a DocType field breaks install-app, so it is an error."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.doctypes = {
            "Daily Activities": {"fields": [{"fieldname": "notes", "fieldtype": "Text"}]}
        }

    def write_setup(self, specs: str) -> None:
        (self.tmp / "setup.py").write_text(
            "CUSTOM_FIELDS = [\n" + specs + "]\n", encoding="utf-8"
        )

    def test_duplicate_field_is_reported(self):
        self.write_setup(
            '    {"dt": "Daily Activities", "fieldname": "notes",'
            ' "fieldtype": "Text", "label": "Notes"},\n'
        )
        result = preflight.Result()
        preflight.check_custom_fields(result, self.doctypes, app_root=self.tmp)
        self.assertTrue(any("duplicates a field" in e for e in result.errors), result.errors[0] if result.errors else "")

    def test_field_of_a_foreign_doctype_is_allowed(self):
        self.write_setup(
            '    {"dt": "User", "fieldname": "evaluation_units",'
            ' "fieldtype": "Data", "label": "Units"},\n'
        )
        result = preflight.Result()
        preflight.check_custom_fields(result, self.doctypes, app_root=self.tmp)
        self.assertEqual(result.errors, [])

    def test_missing_keys_are_reported(self):
        self.write_setup('    {"dt": "User", "fieldname": "x"},\n')
        result = preflight.Result()
        preflight.check_custom_fields(result, self.doctypes, app_root=self.tmp)
        self.assertTrue(any("is missing" in e for e in result.errors), result.errors)

if __name__ == "__main__":  # pragma: no cover
    unittest.main()
