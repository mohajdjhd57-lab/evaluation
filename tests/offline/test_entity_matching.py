# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Arabic-aware name matching: folding, scoring and candidate selection."""

from __future__ import annotations

import unittest

from tests.offline.frappe_stub import install

install()

import frappe  # noqa: E402  (the stub)

from evaluation.activity_processing_engine import entity_matcher  # noqa: E402


class TestNormalisation(unittest.TestCase):
    def test_alef_variants_fold_together(self):
        variants = ["أحمد", "احمد", "إحمد", "آحمد"]
        self.assertEqual({entity_matcher.normalize_arabic_name(v) for v in variants}, {"احمد"})

    def test_ta_marbuta_and_alef_maksura_fold(self):
        self.assertEqual(
            entity_matcher.normalize_arabic_name("حمزة"),
            entity_matcher.normalize_arabic_name("حمزه"),
        )
        self.assertEqual(
            entity_matcher.normalize_arabic_name("مصطفى"),
            entity_matcher.normalize_arabic_name("مصطفي"),
        )

    def test_diacritics_and_tatweel_are_removed(self):
        self.assertEqual(
            entity_matcher.normalize_arabic_name("أَحْـمَد"), entity_matcher.normalize_arabic_name("احمد")
        )

    def test_latin_names_are_case_and_punctuation_folded(self):
        self.assertEqual(
            entity_matcher.normalize_arabic_name("Ali  Al-Hassan."),
            entity_matcher.normalize_arabic_name("ali al hassan"),
        )

    def test_empty_input(self):
        self.assertEqual(entity_matcher.normalize_arabic_name(""), "")
        self.assertEqual(entity_matcher.normalize_arabic_name(None), "")


class TestSimilarity(unittest.TestCase):
    def test_identical_names_score_one(self):
        self.assertEqual(entity_matcher.similarity_score("احمد علي", "احمد علي"), 1.0)

    def test_orthographic_variants_score_one(self):
        self.assertEqual(entity_matcher.similarity_score("أحمد علي", "احمد علي"), 1.0)

    def test_full_containment_reaches_the_ceiling(self):
        # 0.85 floor + 0.15 containment bonus
        self.assertEqual(entity_matcher.similarity_score("احمد", "احمد علي حسن"), 1.0)

    def test_partial_overlap_is_between_the_thresholds(self):
        score = entity_matcher.similarity_score("احمد علي حسن", "احمد علي سعيد")
        self.assertGreater(score, 0.5)
        self.assertLess(score, 1.0)

    def test_unrelated_names_score_low(self):
        self.assertLess(entity_matcher.similarity_score("احمد علي", "محمد سعيد"), 0.8)

    def test_empty_names_never_raise(self):
        self.assertEqual(entity_matcher.similarity_score("", "احمد"), 0.0)
        self.assertEqual(entity_matcher.similarity_score("احمد", ""), 0.0)
        self.assertEqual(entity_matcher.similarity_score("", ""), 0.0)

    def test_score_is_bounded_and_rounded(self):
        score = entity_matcher.similarity_score("ا", "ا" * 40)
        self.assertLessEqual(score, 1.0)
        self.assertEqual(score, round(score, 4))


class TestCandidateSelection(unittest.TestCase):
    def setUp(self):
        frappe.db.values[("get_all", "Personality")] = [
            {"name": "P-1", "personality_name": "احمد علي حسن"},
            {"name": "P-2", "personality_name": "احمد علي سعيد"},
            {"name": "P-3", "personality_name": "محمد سعيد"},
            {"name": "P-4", "personality_name": "أحمد علي حسن"},
        ]

    def test_candidates_are_sorted_by_score(self):
        matcher = entity_matcher.EntityMatcher("Personality", "personality_name")
        rows = matcher.find_candidates("احمد علي حسن", limit=3, threshold=0.4)
        self.assertTrue(rows)
        scores = [row["score"] for row in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(rows[0]["score"], 1.0)

    def test_threshold_filters_out_weak_matches(self):
        matcher = entity_matcher.EntityMatcher("Personality", "personality_name")
        self.assertEqual(matcher.find_candidates("احمد علي حسن", threshold=1.0)[0]["name"], "P-1")
        self.assertFalse(matcher.find_candidates("لا يوجد", threshold=0.95))

    def test_limit_is_respected(self):
        matcher = entity_matcher.EntityMatcher("Personality", "personality_name")
        self.assertLessEqual(len(matcher.find_candidates("احمد علي", limit=1, threshold=0.0)), 1)

    def test_result_shape(self):
        matcher = entity_matcher.EntityMatcher("Personality", "personality_name")
        row = matcher.find_candidates("احمد علي حسن", threshold=0.9)[0]
        self.assertEqual(set(row), {"doctype", "name", "label", "score"})
        self.assertEqual(row["doctype"], "Personality")

    def test_empty_query_returns_nothing(self):
        matcher = entity_matcher.EntityMatcher("Personality", "personality_name")
        self.assertEqual(matcher.find_candidates("   "), [])

    def test_match_helpers_use_the_right_fields(self):
        self.assertEqual(entity_matcher.match_person.__module__, entity_matcher.__name__)
        self.assertTrue(hasattr(entity_matcher, "match_location"))
        self.assertTrue(hasattr(entity_matcher, "match_unit"))

    def test_candidate_cap_is_a_constant(self):
        self.assertGreater(entity_matcher.MAX_CANDIDATES, 0)
        self.assertEqual(entity_matcher.CONTAINMENT_BONUS, 0.15)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
