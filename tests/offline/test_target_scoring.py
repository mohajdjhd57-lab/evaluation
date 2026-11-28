# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Priority score contract tests (no bench required).

Every assertion here corresponds to a rule stated in
``targeting/doctype/target/target.py``; if a rule changes, one of these fails.
"""

from __future__ import annotations

import json
import pathlib
import unittest

from tests.offline.frappe_stub import install

install()

from evaluation.targeting.doctype.target import target as target_module  # noqa: E402

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
TARGET_JSON = APP_ROOT / "evaluation/targeting/doctype/target/target.json"


class FakeLine:
    def __init__(self, score):
        self.score = score


class FakeDoc:
    """The subset of a Target document the scoring functions read."""

    def __init__(self, **values):
        self._values = {
            "carver_lines": [],
            "confidence": "High",
            "source_reliability": "A",
            "intel_source": None,
            "is_tst": 0,
            "target_type": None,
            "priority_score": 0.0,
        }
        self._values.update(values)

    def get(self, key, default=None):
        return self._values.get(key, default)

    def __getattr__(self, item):
        try:
            return self._values[item]
        except KeyError as exc:  # pragma: no cover - defensive
            raise AttributeError(item) from exc

    def __setattr__(self, key, value):
        if key == "_values":
            super().__setattr__(key, value)
        else:
            self._values[key] = value


def doc(score=5, count=6, **values):
    return FakeDoc(carver_lines=[FakeLine(score) for _ in range(count)], **values)


class TestScoringModel(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(target_module.WEIGHTS.values()), 1.0, places=9)

    def test_maximum_inputs_score_95(self):
        # CARVER full, confidence High, reliability A, no intel link -> freshness 0.5
        self.assertEqual(target_module.compute_priority_score(doc()), 95.0)

    def test_mid_inputs_score_matches_formula(self):
        score = target_module.compute_priority_score(
            doc(score=3, confidence="Medium", source_reliability="C")
        )
        # carver 18/30 = 0.6, confidence 0.7, reliability 0.7, freshness 0.5
        expected = round((0.6 * 0.45 + 0.7 * 0.25 + 0.7 * 0.20 + 0.5 * 0.10) * 100, 2)
        self.assertAlmostEqual(score, expected, places=2)
        self.assertAlmostEqual(score, 63.5, places=2)

    def test_carver_line_is_capped_per_criterion(self):
        # a score above 5 must not be able to push the ratio over 1.0
        self.assertEqual(
            target_module.compute_priority_score(doc(score=50)), 95.0
        )

    def test_negative_carver_scores_are_floored(self):
        self.assertEqual(
            target_module.compute_priority_score(doc(score=-5)), round(
                (0.0 * 0.45 + 1.0 * 0.25 + 1.0 * 0.20 + 0.5 * 0.10) * 100, 2
            )
        )

    def test_missing_carver_lines_score_zero(self):
        # no CARVER data at all: only confidence + reliability + freshness remain
        self.assertEqual(target_module.compute_priority_score(FakeDoc()), 50.0)

    def test_unknown_confidence_and_reliability_contribute_nothing(self):
        score = target_module.compute_priority_score(
            doc(confidence="Bogus", source_reliability="Z")
        )
        self.assertEqual(score, round((1.0 * 0.45 + 0.5 * 0.10) * 100, 2))

    def test_score_is_bounded(self):
        for score in (target_module.compute_priority_score(doc(score=5)),
                      target_module.compute_priority_score(doc(score=0))):
            self.assertGreaterEqual(score, 0.0)
            self.assertLessEqual(score, 100.0)


class TestPriorityBands(unittest.TestCase):
    def test_boundaries(self):
        cases = {
            100.0: "Critical", 90.0: "Critical", 89.99: "High", 70.0: "High",
            69.99: "Medium", 40.0: "Medium", 39.99: "Low", 0.0: "Low",
        }
        for score, expected in cases.items():
            with self.subTest(score=score):
                self.assertEqual(target_module.priority_range_for(score), expected)

    def test_accepts_strings_and_none(self):
        self.assertEqual(target_module.priority_range_for("95"), "Critical")
        self.assertEqual(target_module.priority_range_for(None), "Low")

    def test_bands_are_descending_and_cover_zero(self):
        thresholds = [threshold for threshold, _ in target_module.PRIORITY_BANDS]
        self.assertEqual(thresholds, sorted(thresholds, reverse=True))
        self.assertEqual(thresholds[-1], 0.0)


class TestTimeSensitiveRules(unittest.TestCase):
    def test_tst_is_flagged_from_the_target_type(self):
        import frappe

        frappe.db.columns["Target Type"] = {"is_tst"}
        frappe.db.values[("Target Type", "TST", "is_tst")] = 1

        document = doc(is_tst=0, target_type="TST")
        target_module._apply_tst_rules(document)
        self.assertEqual(document.is_tst, 1)

    def test_tst_priority_floor_is_high(self):
        document = doc(is_tst=1, priority_score=12.0)
        target_module._apply_tst_rules(document)
        self.assertGreaterEqual(document.priority_score, 70.0)
        self.assertEqual(
            target_module.priority_range_for(document.priority_score), "High"
        )

    def test_non_tst_is_left_alone(self):
        document = doc(is_tst=0, priority_score=12.0)
        target_module._apply_tst_rules(document)
        self.assertEqual(document.priority_score, 12.0)


class TestScoringVocabularyMatchesSchema(unittest.TestCase):
    """The maps in code must only contain values the DocType actually offers."""

    @classmethod
    def setUpClass(cls):
        cls.meta = json.loads(TARGET_JSON.read_text(encoding="utf-8"))
        cls.options = {
            field["fieldname"]: (field.get("options") or "").split("\n")
            for field in cls.meta["fields"]
            if field.get("fieldtype") == "Select"
        }

    def test_confidence_values_exist(self):
        for value in target_module.CONFIDENCE_SCORE:
            self.assertIn(value, self.options["confidence"], value)

    def test_reliability_values_exist(self):
        for value in target_module.RELIABILITY_SCORE:
            self.assertIn(value, self.options["source_reliability"], value)

    def test_priority_bands_exist(self):
        for _, label in target_module.PRIORITY_BANDS:
            self.assertIn(label, self.options["priority_range"], label)

    def test_live_states_exist_in_the_workflow(self):
        from tests.offline.workflow_fixture import workflow_states

        states = workflow_states("Target")
        for state in target_module.LIVE_STATES:
            self.assertIn(state, states, state)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
