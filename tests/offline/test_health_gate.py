# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The deployment gate must translate a health report into an exit code.

``bench execute`` always exits 0, so without this the install gate cannot fail.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import tempfile
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = APP_ROOT / "scripts" / "health_gate.py"


def load():
    spec = importlib.util.spec_from_file_location("evaluation_health_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gate = load()


class TestExitCode(unittest.TestCase):
    def test_all_green_is_zero(self):
        self.assertEqual(gate.exit_code_for({"passed": 12, "failed": 0, "checks": []}), 0)

    def test_any_red_is_one(self):
        self.assertEqual(gate.exit_code_for({"passed": 11, "failed": 1, "checks": []}), 1)

    def test_missing_counter_is_an_error(self):
        self.assertEqual(gate.exit_code_for({}), 2)

    def test_non_numeric_counter_is_an_error(self):
        self.assertEqual(gate.exit_code_for({"failed": "many"}), 2)


class TestSiteResolution(unittest.TestCase):
    def test_reads_currentsite(self):
        with tempfile.TemporaryDirectory() as root:
            (pathlib.Path(root) / "sites").mkdir()
            (pathlib.Path(root) / "sites" / "currentsite.txt").write_text("eval.localhost\n")
            self.assertEqual(gate.bench_site(pathlib.Path(root)), "eval.localhost")

    def test_missing_currentsite_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(gate.bench_site(pathlib.Path(root)))

    def test_blank_currentsite_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            (pathlib.Path(root) / "sites").mkdir()
            (pathlib.Path(root) / "sites" / "currentsite.txt").write_text("  \n")
            self.assertIsNone(gate.bench_site(pathlib.Path(root)))


class TestFailedChecks(unittest.TestCase):
    def test_lists_only_failures(self):
        result = {
            "checks": [
                {"check": "frappe version", "ok": True, "detail": "15.53.1"},
                {"check": "all tables exist", "ok": False, "detail": "Target"},
            ]
        }
        self.assertEqual(gate.failed_checks(result), ["all tables exist: Target"])

    def test_empty_when_green(self):
        self.assertEqual(gate.failed_checks({"checks": [{"check": "x", "ok": True}]}), [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
