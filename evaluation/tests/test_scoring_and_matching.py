# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Unit tests for the two scoring models of the app.

Both are pure functions, so these tests run without creating any document.
"""

from __future__ import annotations

from frappe.tests.utils import FrappeTestCase

from evaluation.activity_processing_engine.entity_matcher import (
	normalize_arabic_name,
	similarity_score,
)
from evaluation.targeting.doctype.target.target import (
	PRIORITY_BANDS,
	WEIGHTS,
	priority_range_for,
)


class TestTargetPriority(FrappeTestCase):
	def test_weights_are_a_distribution(self):
		self.assertAlmostEqual(sum(WEIGHTS.values()), 1.0, places=6)

	def test_bands_cover_the_whole_range(self):
		self.assertEqual(PRIORITY_BANDS[-1][0], 0.0)
		thresholds = [threshold for threshold, _ in PRIORITY_BANDS]
		self.assertEqual(thresholds, sorted(thresholds, reverse=True))

	def test_priority_range_boundaries(self):
		cases = {
			100.0: "Critical",
			90.0: "Critical",
			89.9: "High",
			70.0: "High",
			69.9: "Medium",
			40.0: "Medium",
			39.9: "Low",
			0.0: "Low",
		}
		for score, expected in cases.items():
			with self.subTest(score=score):
				self.assertEqual(priority_range_for(score), expected)

	def test_priority_range_accepts_strings_and_junk(self):
		self.assertEqual(priority_range_for("95"), "Critical")
		self.assertEqual(priority_range_for(None), "Low")


class TestEntityMatching(FrappeTestCase):
	def test_arabic_variants_fold_to_the_same_name(self):
		variants = ["أحمد", "احمد", "إحمد", "آحمد"]
		normalized = {normalize_arabic_name(name) for name in variants}
		self.assertEqual(len(normalized), 1, normalized)

	def test_ta_marbuta_and_alef_maksura_fold(self):
		self.assertEqual(normalize_arabic_name("حمزة"), normalize_arabic_name("حمزه"))
		self.assertEqual(normalize_arabic_name("مصطفى"), normalize_arabic_name("مصطفي"))

	def test_identical_names_score_one(self):
		self.assertAlmostEqual(similarity_score("احمد علي", "احمد علي"), 1.0, places=3)

	def test_different_names_score_low(self):
		self.assertLess(similarity_score("احمد علي", "محمد سعيد"), 0.8)

	def test_full_containment_scores_high(self):
		# "احمد" is fully contained in "احمد علي حسن": 0.85 floor + 0.15 bonus
		self.assertGreaterEqual(similarity_score("احمد", "احمد علي حسن"), 0.85)

	def test_partial_overlap_scores_between(self):
		score = similarity_score("احمد علي حسن", "احمد علي سعيد")
		self.assertGreater(score, 0.6)
		self.assertLess(score, 1.0)

	def test_empty_names_do_not_raise(self):
		self.assertEqual(similarity_score("", "احمد"), 0.0)
		self.assertEqual(similarity_score("", ""), 0.0)
