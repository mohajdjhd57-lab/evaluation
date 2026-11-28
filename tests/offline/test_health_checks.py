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

from evaluation.health import (  # noqa: E402
	field_drift,
	meta_drift,
	seeded_doctypes,
	tree_root_problem,
	tree_roots,
)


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


class TestSeededReferenceData(unittest.TestCase):
	"""The expectation must come from the seed data, not from what sounded right.

	Bench run 6 failed ``reference data: Evaluation Unit - 0 rows``: the app never seeds an
	Evaluation Unit (units are the product owner's data), so the check could only ever fail
	on a real site.
	"""

	def test_every_seeded_doctype_is_checked(self):
		from evaluation.setup_data import BOOTSTRAP_DOCS

		self.assertEqual(sorted(seeded_doctypes()), sorted(BOOTSTRAP_DOCS))

	def test_evaluation_unit_is_not_demanded(self):
		self.assertNotIn("Evaluation Unit", seeded_doctypes())

	def test_the_list_is_not_empty(self):
		self.assertGreater(len(seeded_doctypes()), 5)


class TestTreeRootCounting(unittest.TestCase):
	"""A root is ``""`` **or** ``NULL``; SQL ``IN ('', NULL)`` matches neither NULL."""

	def setUp(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		self.frappe = frappe
		self.filters = []
		self._count = frappe.db.count

	def tearDown(self):
		self.frappe.db.count = self._count

	def test_both_filter_shapes_are_counted(self):
		answers = {"": 0, None: 10}

		def fake_count(doctype, filters=None, **kwargs):
			self.filters.append(filters)
			return answers[filters["parent_target_category"]]

		self.frappe.db.count = fake_count
		self.assertEqual(tree_roots("Target Category", "parent_target_category"), 10)
		self.assertEqual(
			[f["parent_target_category"] for f in self.filters],
			["", None],
			"an empty-parent count alone reports a NULL-parent tree as rootless",
		)

	def test_an_empty_tree_is_zero(self):
		self.frappe.db.count = lambda doctype, filters=None, **kwargs: 0
		self.assertEqual(tree_roots("Target Category", "parent_target_category"), 0)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()


class TestFieldDrift(unittest.TestCase):
	"""A site can run current code against an older ``tabDocField``.

	``migrate`` skips a DocType whose JSON timestamp is not newer than its record, so
	``frappe.com`` ended up with a ``Governorate`` that had no ``governorate_name``: the
	autoname could not be built and the loader stopped with ``No Label is required``.
	"""

	def test_matching_fields_are_quiet(self):
		self.assertEqual(field_drift(["a", "b"], ["a", "b", "c"]), [])

	def test_a_field_the_site_lacks_is_reported(self):
		self.assertEqual(field_drift(["a", "b"], ["a"]), ["b"])

	def test_it_is_sorted_and_unique(self):
		self.assertEqual(field_drift(["b", "a", "b"], []), ["a", "b"])


class TestMetaDrift(unittest.TestCase):
	"""A site can register the same DocType with different settings - ``autoname`` first.

	``Governorate`` on ``frappe.com`` answered ``No Label is required`` from Frappe's
	naming code while every field the app ships was present: the registered DocType was
	looking for a field called ``label``.
	"""

	def test_identical_definitions_are_quiet(self):
		spec = {"autoname": "field:x", "istable": False, "module": "Evaluation"}
		self.assertEqual(meta_drift(spec, dict(spec)), [])

	def test_a_different_autoname_is_reported(self):
		declared = {"autoname": "field:governorate_name"}
		differences = meta_drift(declared, {"autoname": "field:label"})
		self.assertEqual(len(differences), 1)
		self.assertIn("autoname", differences[0])

	def test_ints_and_bools_compare_equal(self):
		declared = {"istable": False, "is_tree": True}
		self.assertEqual(meta_drift(declared, {"istable": 0, "is_tree": 1}), [])

	def test_empty_and_missing_are_the_same(self):
		self.assertEqual(meta_drift({"nsm_parent_field": ""}, {"nsm_parent_field": None}), [])
