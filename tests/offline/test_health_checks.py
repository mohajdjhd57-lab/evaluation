# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Pure predicates behind ``evaluation.health.run_checks``.

``run_checks`` itself needs a site (it queries the database), so the decisions that can be
wrong live in small functions and are tested here.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]

sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
sys.path.insert(0, str(APP_ROOT))
from frappe_stub import install  # noqa: E402

install()

from evaluation.health import tree_root_problem  # noqa: E402


class TestTreeRoots(unittest.TestCase):
	"""A tree with rows but no root cannot render: ``treeview.js`` reads message[0].value."""

	def test_an_empty_tree_is_fine(self):
		self.assertIsNone(tree_root_problem(0, 0))

	def test_a_tree_with_a_root_is_fine(self):
		self.assertIsNone(tree_root_problem(42, 1))
		self.assertIsNone(tree_root_problem(42, 7))

	def test_rows_without_a_root_are_reported(self):
		problem = tree_root_problem(5, 0)
		self.assertIsNotNone(problem)
		self.assertIn("5", problem)
		self.assertIn("blank", problem)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
