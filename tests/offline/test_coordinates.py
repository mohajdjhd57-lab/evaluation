# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Coordinate normalisation: precision, dedup filters and display names.

The regression these tests guard is the classic one: ``flt(0)`` is falsy, so a
coordinate that is exactly ``0`` used to be treated as "missing" and replaced
with a default.  Zero is a valid latitude and a valid longitude.
"""

from __future__ import annotations

import unittest

from tests.offline.frappe_stub import install

install()

import frappe  # noqa: E402  (the stub)

from evaluation.activity_processing_engine import coordinate_normalizer as cn  # noqa: E402


class TestCleanFloat(unittest.TestCase):
    def test_zero_is_a_valid_coordinate(self):
        self.assertEqual(cn._clean_float(0), 0.0)
        self.assertEqual(cn._clean_float("0"), 0.0)
        self.assertEqual(cn._clean_float(0.0), 0.0)
        self.assertIsNotNone(cn._clean_float(0))

    def test_empty_values_are_missing(self):
        self.assertIsNone(cn._clean_float(None))
        self.assertIsNone(cn._clean_float(""))

    def test_values_are_rounded_to_the_documented_precision(self):
        self.assertEqual(cn._clean_float("12.3456789"), 12.34568)
        self.assertEqual(cn._clean_float(12.3456789), round(12.3456789, 5))
        self.assertEqual(cn.COORD_PRECISION, 5)

    def test_non_numeric_input_becomes_zero_then_rounded(self):
        # flt() semantics: garbage is 0, which is still a valid coordinate here
        self.assertEqual(cn._clean_float("north"), 0.0)


class TestDedupFilters(unittest.TestCase):
    def setUp(self):
        frappe.db.get_value_calls.clear()

    def test_degrees_are_matched_on_both_axes(self):
        cn._find_existing(12.34568, 45.67891, None)
        doctype, filters, field = frappe.db.get_value_calls[-1]
        self.assertEqual(doctype, "Geolocation")
        self.assertEqual(filters, {"latitude": 12.34568, "longitude": 45.67891})
        self.assertEqual(field, "name")

    def test_mgrs_is_used_when_degrees_are_absent(self):
        cn._find_existing(None, None, "38SMB4488")
        _, filters, _ = frappe.db.get_value_calls[-1]
        self.assertEqual(filters, {"mgrs": "38SMB4488"})

    def test_no_identifier_means_no_query(self):
        self.assertIsNone(cn._find_existing(None, None, None))
        self.assertEqual(frappe.db.get_value_calls, [])


class TestDisplayName(unittest.TestCase):
    def setUp(self):
        frappe.db.exists = lambda *args, **kwargs: None

    def test_degrees_label(self):
        self.assertEqual(
            cn._make_display_name("some text", 12.34568, 45.67891, None),
            "12.34568, 45.67891",
        )

    def test_mgrs_label(self):
        self.assertEqual(cn._make_display_name("", None, None, "38SMB4488"), "38SMB4488")

    def test_text_is_truncated(self):
        label = cn._make_display_name("x" * 300, None, None, None)
        self.assertEqual(len(label), 100)

    def test_empty_text_falls_back_to_a_sentence(self):
        self.assertEqual(cn._make_display_name("", None, None, None), "Unmapped location")

    def test_collision_is_disambiguated(self):
        frappe.db.exists = lambda name, label=None, **kwargs: label == "same place"
        self.assertEqual(cn._make_display_name("same place", None, None, None), "same place (2)")

    def test_collision_search_is_bounded(self):
        calls = []

        def always_exists(doctype, label=None, **kwargs):
            calls.append(label)
            return True

        frappe.db.exists = always_exists
        label = cn._make_display_name("hopeless", None, None, None)
        self.assertTrue(label.startswith("hopeless"))
        # bounded scan + one final hash fallback, never an infinite loop
        self.assertLessEqual(len(calls), cn.MAX_NAME_ATTEMPTS + 2)


class TestSourceActivities(unittest.TestCase):
    def setUp(self):
        frappe.db.set_value_calls.clear()

    def test_new_activity_is_appended(self):
        frappe.db.values[("Geolocation", "GEO-1", "source_activities")] = "DA-1, DA-2"
        cn._add_source_activity("GEO-1", "DA-3")
        doctype, name, payload = frappe.db.set_value_calls[-1]
        self.assertEqual((doctype, name), ("Geolocation", "GEO-1"))
        self.assertEqual(payload, {"source_activities": "DA-1, DA-2, DA-3"})

    def test_duplicate_activity_is_ignored(self):
        frappe.db.values[("Geolocation", "GEO-1", "source_activities")] = "DA-1, DA-2"
        cn._add_source_activity("GEO-1", "DA-1")
        self.assertEqual(frappe.db.set_value_calls, [])

    def test_missing_activity_is_ignored(self):
        cn._add_source_activity("GEO-1", None)
        self.assertEqual(frappe.db.set_value_calls, [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
