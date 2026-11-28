# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""``sites/apps.txt`` repairs must be predictable.

A missing trailing newline merges two app names into one ghost app, and every
frappe command then dies importing it.  These tests pin the repair rules.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import tempfile
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = APP_ROOT / "scripts" / "register_app_in_bench.py"


def load():
    spec = importlib.util.spec_from_file_location("evaluation_register_app", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


register = load()

KNOWN = {"frappe", "erpnext", "hrms", "naidapa_theme", "evaluation"}


def fake_app_dirs(bench: pathlib.Path, *names: str) -> None:
    """Create ``apps/<name>/<name>/hooks.py`` so the name counts as an app."""
    for name in names:
        package = bench / "apps" / name / name
        package.mkdir(parents=True, exist_ok=True)
        (package / "hooks.py").write_text("# hooks\n", encoding="utf-8")


class TestRepair(unittest.TestCase):
    def test_merged_line_is_split(self):
        lines, actions = register.repair(["frappe", "naidapa_themeevaluation"], known=KNOWN)
        self.assertEqual(lines, ["frappe", "naidapa_theme", "evaluation"])
        self.assertTrue(any("split merged entry" in a for a in actions), actions)

    def test_correct_file_is_untouched(self):
        lines = ["frappe", "erpnext", "evaluation"]
        fixed, actions = register.repair(lines, known=KNOWN)
        self.assertEqual(fixed, lines)
        self.assertEqual(actions, [])

    def test_missing_app_is_appended(self):
        fixed, actions = register.repair(["frappe", "erpnext"], known=KNOWN)
        self.assertEqual(fixed, ["frappe", "erpnext", "evaluation"])
        self.assertIn("added 'evaluation'", actions)

    def test_duplicates_and_blanks_are_dropped(self):
        fixed, actions = register.repair(["frappe", "", "erpnext", "erpnext", "evaluation"], known=KNOWN)
        self.assertEqual(fixed, ["frappe", "erpnext", "evaluation"])
        self.assertTrue(any("blank" in a for a in actions), actions)
        self.assertTrue(any("duplicate" in a for a in actions), actions)

    def test_frappe_is_kept_first(self):
        fixed, actions = register.repair(["erpnext", "frappe", "evaluation"], known=KNOWN)
        self.assertEqual(fixed[0], "frappe")
        self.assertIn("moved 'frappe' to the first line", actions)

    def test_unknown_line_is_preserved(self):
        fixed, _ = register.repair(["frappe", "third_party", "evaluation"], known=KNOWN)
        self.assertIn("third_party", fixed)

    def test_a_suffix_that_is_not_an_app_is_not_split(self):
        fixed, _ = register.repair(["frappe", "notanaidapaevaluation", "evaluation"], known=KNOWN)
        self.assertIn("notanaidapaevaluation", fixed)


class TestRenderAndFiles(unittest.TestCase):
    def test_render_ends_with_exactly_one_newline(self):
        self.assertEqual(register.render(["frappe", "evaluation"]), "frappe\nevaluation\n")

    def test_read_apps_ignores_blanks_and_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "apps.txt"
            path.write_text("frappe\n  erpnext  \n\n")
            self.assertEqual(register.read_apps(path), ["frappe", "erpnext"])

    def test_known_app_names_needs_the_package_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = pathlib.Path(tmp)
            real = bench / "apps" / "demo" / "demo"
            real.mkdir(parents=True)
            (real / "hooks.py").write_text("# hooks\n", encoding="utf-8")
            (bench / "apps" / "not_an_app").mkdir()
            self.assertEqual(register.known_app_names(bench), {"demo"})

    def test_cli_reports_a_clean_file_as_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = pathlib.Path(tmp)
            fake_app_dirs(bench, "frappe", "evaluation")
            (bench / "sites").mkdir()
            (bench / "sites" / "apps.txt").write_text("frappe\nevaluation\n", encoding="utf-8")
            self.assertEqual(register.main(["--bench", str(bench)]), 0)

    def test_an_entry_without_an_app_directory_blocks_the_write(self):
        """A ghost app must not be "repaired" into a different broken file."""
        with tempfile.TemporaryDirectory() as tmp:
            bench = pathlib.Path(tmp)
            fake_app_dirs(bench, "frappe")
            (bench / "sites").mkdir()
            apps = bench / "sites" / "apps.txt"
            apps.write_text("frappe\nghost_app\n", encoding="utf-8")
            self.assertEqual(register.main(["--bench", str(bench), "--write"]), 2)
            self.assertEqual(apps.read_text(encoding="utf-8"), "frappe\nghost_app\n")
            self.assertFalse((bench / "sites" / "apps.txt.bak").exists())

    def test_cli_requires_write_flag_to_change_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = pathlib.Path(tmp)
            (bench / "sites").mkdir()
            # a real bench: the merged line can only be split when the stem is a
            # directory that looks like an app
            fake_app_dirs(bench, "frappe", "naidapa_theme", "evaluation")
            apps = bench / "sites" / "apps.txt"
            apps.write_text("frappe\nnaidapa_themeevaluation", encoding="utf-8")
            self.assertEqual(register.main(["--bench", str(bench)]), 1)
            self.assertEqual(apps.read_text(encoding="utf-8"), "frappe\nnaidapa_themeevaluation")
            self.assertEqual(register.main(["--bench", str(bench), "--write"]), 0)
            self.assertEqual(apps.read_text(encoding="utf-8"), "frappe\nnaidapa_theme\nevaluation\n")
            self.assertTrue((bench / "sites" / "apps.txt.bak").exists())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
