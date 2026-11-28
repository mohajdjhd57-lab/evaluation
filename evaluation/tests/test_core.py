# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Unit tests for the Evaluation app core logic."""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from evaluation.utils import clamp, haversine_km, mask_coordinates, pct, weighted_average


class TestUtils(FrappeTestCase):
	def test_clamp(self):
		self.assertEqual(clamp(150), 100)
		self.assertEqual(clamp(-20), 0)
		self.assertEqual(clamp(55.5), 55.5)

	def test_pct(self):
		self.assertEqual(pct(25, 100), 25)
		self.assertEqual(pct(1, 0), 0)  # no ZeroDivisionError

	def test_weighted_average(self):
		self.assertEqual(weighted_average([(100, 1), (0, 1)]), 50)
		self.assertEqual(weighted_average([]), 0)
		self.assertEqual(weighted_average([(100, 0)]), 0)

	def test_haversine(self):
		# Sana'a -> Aden is roughly 300 km
		distance = haversine_km(15.3694, 44.1910, 12.7855, 45.0187)
		self.assertGreater(distance, 250)
		self.assertLess(distance, 350)

	def test_mask_coordinates(self):
		self.assertEqual(mask_coordinates("15.369412", 2), "15.37")

	def test_mgrs_format(self):
		from evaluation.utils import format_mgrs

		self.assertEqual(format_mgrs("38SMB45217834"), "38S MB 4521 7834")


class TestScoreCardEngine(FrappeTestCase):
	def setUp(self):
		self.criterion = frappe.get_doc(
			{
				"doctype": "Evaluation Criteria",
				"criterion_name": f"Test Criterion {frappe.generate_hash(length=6)}",
				"criterion_type": "Percentage",
				"applies_to": "Force Arrangement",
				"weight": 50,
				"max_value": 100,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def test_normalize_percentage(self):
		from evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card import (
			normalize_value,
		)

		self.assertAlmostEqual(normalize_value(self.criterion, 80), 0.8)
		self.assertAlmostEqual(normalize_value(self.criterion, 130), 1.0)

	def test_normalize_boolean(self):
		from evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card import (
			normalize_value,
		)

		self.criterion.criterion_type = "Boolean"
		self.assertEqual(normalize_value(self.criterion, 1), 1.0)
		self.assertEqual(normalize_value(self.criterion, 0), 0.0)

	def test_formula_is_sandboxed(self):
		from evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card import (
			safe_eval,
		)

		self.assertEqual(safe_eval("value * 2", {"value": 10}), 20)
		with self.assertRaises(Exception):
			safe_eval("__import__('os').system('echo hacked')", {})

	def tearDown(self):
		frappe.delete_doc("Evaluation Criteria", self.criterion.name, force=1,
						  ignore_permissions=True)


class TestTargetLogic(FrappeTestCase):
	"""The priority score is a weighted sum of four 0-1 dimensions.

	``target.WEIGHTS``: CARVER 0.45, confidence 0.25, source reliability 0.20,
	freshness 0.10 (their sum is asserted to be 1 in
	``test_scoring_and_matching.TestTargetScoring.test_weights_are_a_distribution``).
	The earlier version of this test set ``confidence = "Probable"`` and a
	``priority`` attribute; neither exists on Target (the Select holds
	High/Medium/Low and there is no manual priority field), so every score came out
	at 50.0 and the band assertion failed against a document that could not be saved.
	"""

	CARVER_CRITERIA = (
		"Criticality",
		"Accessibility",
		"Recuperability",
		"Vulnerability",
		"Effect",
		"Recognizability",
	)

	def _target(self, score, confidence=None, reliability=None):
		from frappe.model.document import Document

		doc = Document({"doctype": "Target"})
		doc.carver_lines = [
			frappe._dict(criterion=criterion, score=score) for criterion in self.CARVER_CRITERIA
		]
		doc.confidence = confidence
		doc.source_reliability = reliability
		return doc

	def test_priority_score_composition(self):
		"""Exact value, so a weights change cannot pass unnoticed."""
		from evaluation.targeting.doctype.target.target import compute_priority_score

		# 0.45 carver + 0.25 confidence + 0.20 reliability + 0.10 * 0.5 freshness
		# (no intel_source -> the neutral 0.5 freshness ratio)
		perfect = self._target(score=5, confidence="High", reliability="A")
		self.assertAlmostEqual(compute_priority_score(perfect), 95.0, places=2)

	def test_priority_score_bands(self):
		from evaluation.targeting.doctype.target.target import (
			compute_priority_score,
			priority_range_for,
		)

		critical = compute_priority_score(self._target(score=5, confidence="High", reliability="A"))
		low = compute_priority_score(self._target(score=1, confidence="Low", reliability="F"))
		self.assertGreater(critical, low)
		self.assertGreaterEqual(critical, 90)
		self.assertLessEqual(low, 39)
		self.assertEqual(priority_range_for(critical), "Critical")
		self.assertEqual(priority_range_for(low), "Low")

	def test_unrated_sourcing_cannot_reach_critical(self):
		"""A strong target nobody can vouch for is High at best, not Critical."""
		from evaluation.targeting.doctype.target.target import (
			compute_priority_score,
			priority_range_for,
		)

		unrated = compute_priority_score(self._target(score=5))
		self.assertAlmostEqual(unrated, 50.0, places=2)  # 45 carver + 5 freshness
		self.assertEqual(priority_range_for(unrated), "Medium")

	def test_unknown_vocabulary_scores_zero(self):
		"""A value outside the Select options is not silently credited."""
		from evaluation.targeting.doctype.target.target import (
			CONFIDENCE_SCORE,
			RELIABILITY_SCORE,
			compute_priority_score,
		)

		self.assertNotIn("Probable", CONFIDENCE_SCORE)
		self.assertNotIn("Z", RELIABILITY_SCORE)
		odd = self._target(score=5, confidence="Probable", reliability="Z")
		self.assertAlmostEqual(compute_priority_score(odd), 50.0, places=2)

	def test_threat_scale(self):
		from evaluation.operations.doctype.threat_assessment.threat_assessment import (
			compute_threat,
		)
		from frappe.model.document import Document

		doc = Document({"doctype": "Threat Assessment"})
		doc.assessment_date = nowdate()
		doc.threat_lines = [
			frappe._dict(capability=5, intent=5, opportunity=5, threat_score=0, idx=1),
			frappe._dict(capability=4, intent=4, opportunity=4, threat_score=0, idx=2),
		]
		compute_threat(doc)
		self.assertEqual(doc.overall_threat_level, "Critical")
		self.assertEqual(doc.threat_lines[0].threat_score, 100)


class TestPermissions(FrappeTestCase):
	def test_admin_has_no_scope(self):
		from evaluation.permissions import get_user_units

		frappe.set_user("Administrator")
		self.assertEqual(get_user_units(), [])

	def test_coordinate_masking(self):
		from evaluation.permissions import can_view_precise_coordinates

		frappe.set_user("Administrator")
		self.assertTrue(can_view_precise_coordinates())
