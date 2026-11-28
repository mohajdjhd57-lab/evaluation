# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""``docs/API.md`` must describe every whitelisted endpoint, and nothing invented.

The API table is generated from the source, so the only failure mode is drift: someone
adds ``@frappe.whitelist()`` and forgets to regenerate, or deletes an endpoint and leaves
it documented. Both are checked here.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(name: str, path: pathlib.Path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	sys.modules[spec.name] = module
	spec.loader.exec_module(module)
	return module


api_index = load("evaluation_api_index", APP_ROOT / "scripts" / "api_index.py")


class TestApiDoc(unittest.TestCase):
	def setUp(self):
		self.doc = (APP_ROOT / "docs" / "API.md").read_text(encoding="utf-8")
		self.endpoints = api_index.collect()

	def test_the_doc_is_generated_and_current(self):
		self.assertEqual(
			self.doc,
			api_index.render(),
			"docs/API.md is stale: run python3 scripts/api_index.py",
		)

	def test_every_endpoint_is_listed_with_its_module(self):
		for module, functions in self.endpoints.items():
			self.assertIn(f"## `{module}`", self.doc, module)
			for name, _args, _doc in functions:
				self.assertIn(f"| `{name}` |", self.doc, f"{module}.{name}")

	def test_the_surface_is_not_empty(self):
		total = sum(len(functions) for functions in self.endpoints.values())
		self.assertGreaterEqual(total, 30)

	def test_no_endpoint_is_guest_accessible(self):
		source = "\n".join(
			path.read_text(encoding="utf-8") for path in (APP_ROOT / "evaluation").rglob("*.py")
		)
		self.assertNotIn("allow_guest=True", source)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
