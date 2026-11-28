# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The repository preflight must stay green.

`scripts/preflight.py` is what CI runs before touching a database; a red result here
means the app would fail to install on a clean bench.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from frappe.tests.utils import FrappeTestCase

APP_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_preflight():
	path = APP_ROOT / "scripts" / "preflight.py"
	spec = importlib.util.spec_from_file_location("evaluation_preflight", path)
	module = importlib.util.module_from_spec(spec)
	# dataclasses resolves __module__ through sys.modules, so register first
	sys.modules[spec.name] = module
	spec.loader.exec_module(module)
	return module


class TestPreflight(FrappeTestCase):
	def test_no_errors(self):
		preflight = _load_preflight()
		result = preflight.Result()
		doctypes = preflight.load_doctypes()

		preflight.check_encoding(result)
		preflight.check_syntax(result)
		preflight.check_controllers(result, doctypes)
		preflight.check_links(result, doctypes)
		preflight.check_roles(result, doctypes)
		preflight.check_hooks(result)
		preflight.check_locale_files(result)
		preflight.check_report_queries(result, doctypes)
		preflight.check_seed_data(result, doctypes)
		preflight.check_record_folders(result)
		preflight.check_patches(result)
		preflight.check_modules(result)
		preflight.check_module_folders(result)

		self.assertEqual(result.errors, [], "\n".join(result.errors))
		self.assertGreater(len(doctypes), 70)
