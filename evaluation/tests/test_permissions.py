# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Row level security: wiring, schema guards and cache invalidation."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from evaluation import hooks, permissions


class TestPermissionWiring(FrappeTestCase):
	def test_hooks_cover_every_scoped_doctype(self):
		self.assertEqual(set(hooks._UNIT_SCOPED), set(permissions.UNIT_SCOPED))
		self.assertEqual(
			set(hooks.permission_query_conditions), set(permissions.UNIT_SCOPED)
		)
		self.assertEqual(set(hooks.has_permission), set(permissions.UNIT_SCOPED))

	def test_every_hook_path_resolves(self):
		for doctype, path in hooks.permission_query_conditions.items():
			with self.subTest(doctype=doctype):
				self.assertTrue(callable(frappe.get_attr(path)))

		for doctype, path in hooks.has_permission.items():
			with self.subTest(doctype=doctype):
				self.assertTrue(callable(frappe.get_attr(path)))

	def test_query_function_returns_sql_or_empty_string(self):
		for doctype, path in hooks.permission_query_conditions.items():
			with self.subTest(doctype=doctype):
				condition = frappe.get_attr(path)("Administrator")
				self.assertIsInstance(condition, str)

	def test_has_permission_without_docname_is_neutral(self):
		self.assertIsNone(permissions.has_target_permission(frappe._dict(name=None)))


class TestScopeCache(FrappeTestCase):
	def test_clear_scope_cache_bumps_generation(self):
		before = permissions._scope_epoch()
		permissions.clear_scope_cache()
		self.assertGreater(permissions._scope_epoch(), before)

	def test_admin_has_no_restriction(self):
		self.assertEqual(permissions.get_user_units("Administrator"), [])
