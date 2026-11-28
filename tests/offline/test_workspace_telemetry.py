# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Desk telemetry: the charts and number cards must be able to return a number.

A number card is a filter list plus an aggregate; a chart is a group-by or a timeseries.
Both fail *silently* when their configuration is wrong - the card shows 0, the chart shows
an empty frame - which is exactly what happened here:

* "Observations Today" compared a ``Date`` column to the string ``"Today"`` (always 0);
* "Active Targets" filtered on workflow state ``"Active"``, a state the Target workflow
  never reaches (always 0);
* a duplicate card ("Units Under Observation" == "Observed Units") sat on the same
  dashboard as its twin.

The rules below are checked here so the next one never reaches a bench.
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


sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
sys.path.insert(0, str(APP_ROOT))
from frappe_stub import install  # noqa: E402

install()

lint = load("evaluation_workspace_lint_telemetry", APP_ROOT / "scripts" / "workspace_lint.py")

from evaluation.workspace_builder import (  # noqa: E402
	DASHBOARD_SPECS,
	WORKSPACE_SPECS,
	workspace_values,
)

SCHEMA = {
	"Target": {
		"workflow_state": {"fieldname": "workflow_state", "fieldtype": "Link", "options": "Workflow State"},
		"priority_range": {
			"fieldname": "priority_range",
			"fieldtype": "Select",
			"options": "\nLow\nMedium\nHigh\nCritical",
		},
		"is_tst": {"fieldname": "is_tst", "fieldtype": "Check"},
		"score": {"fieldname": "score", "fieldtype": "Float"},
		"name_field": {"fieldname": "name_field", "fieldtype": "Data"},
	},
	"Daily Activities": {
		"start_of_event": {"fieldname": "start_of_event", "fieldtype": "Date"},
		"the_topic": {"fieldname": "the_topic", "fieldtype": "Data"},
	},
}
WORKFLOW_STATES = {"Target": {"Draft", "Validated", "Approved", "Closed"}}


def card(**overrides):
	payload = {
		"label": "Probe",
		"document_type": "Target",
		"function": "Count",
		"filters_json": "[]",
	}
	payload.update(overrides)
	return payload


class TestChartColour(unittest.TestCase):
	"""Line and bar charts are the only types whose `color` reaches the palette."""

	def test_line_chart_without_a_colour_is_reported(self):
		problems = lint.lint_chart_colour({"chart_name": "Probe", "type": "Line"})
		self.assertTrue(problems)
		self.assertIn("Probe", problems[0])

	def test_bar_chart_without_a_colour_is_reported(self):
		self.assertTrue(lint.lint_chart_colour({"chart_name": "Probe", "type": "Bar"}))

	def test_a_colour_satisfies_the_rule(self):
		self.assertEqual(
			lint.lint_chart_colour({"chart_name": "Probe", "type": "Bar", "color": "#2490ef"}), []
		)

	def test_other_types_do_not_need_a_colour(self):
		for chart_type in ("Donut", "Pie", "Percentage", "Heatmap"):
			self.assertEqual(
				lint.lint_chart_colour({"chart_name": "Probe", "type": chart_type}), [], chart_type
			)


class TestShippedTelemetry(unittest.TestCase):
	def test_every_shipped_chart_and_card_is_sound(self):
		rendered = lint.rendered_names([workspace_values(spec) for spec in WORKSPACE_SPECS])
		problems = lint.lint_collection(
			WORKSPACE_SPECS,
			DASHBOARD_SPECS,
			schema=lint.load_doctype_schema(),
			workflow_states=lint.load_workflow_states(),
			rendered=rendered,
		)
		self.assertEqual(problems, [], "\n".join(problems))


class TestNumberCards(unittest.TestCase):
	def lint_card(self, **overrides):
		return lint.lint_number_card(card(**overrides), SCHEMA, WORKFLOW_STATES)

	def test_date_compared_to_a_word_is_reported(self):
		problems = self.lint_card(
			document_type="Daily Activities",
			filters_json='[["Daily Activities", "start_of_event", "=", "Today"]]',
		)
		self.assertTrue(any("Timespan" in problem for problem in problems), problems)

	def test_timespan_on_a_date_is_accepted(self):
		problems = self.lint_card(
			document_type="Daily Activities",
			filters_json='[["Daily Activities", "start_of_event", "Timespan", "today"]]',
		)
		self.assertEqual(problems, [])

	def test_unknown_timespan_is_reported(self):
		problems = self.lint_card(
			document_type="Daily Activities",
			filters_json='[["Daily Activities", "start_of_event", "Timespan", "sometime"]]',
		)
		self.assertTrue(any("not a known span" in problem for problem in problems), problems)

	def test_select_value_outside_the_options_is_reported(self):
		problems = self.lint_card(filters_json='[["Target", "priority_range", "=", "Urgent"]]')
		self.assertTrue(any("is not one of" in problem for problem in problems), problems)

	def test_in_operator_checks_every_value(self):
		problems = self.lint_card(filters_json='[["Target", "priority_range", "in", ["Critical", "Urgent"]]]')
		self.assertTrue(any("Urgent" in problem for problem in problems), problems)

	def test_workflow_state_the_workflow_never_reaches_is_reported(self):
		problems = self.lint_card(filters_json='[["Target", "workflow_state", "=", "Active"]]')
		self.assertTrue(any("no workflow state 'Active'" in problem for problem in problems), problems)

	def test_real_workflow_state_is_accepted(self):
		problems = self.lint_card(
			filters_json='[["Target", "workflow_state", "in", ["Validated", "Approved"]]]'
		)
		self.assertEqual(problems, [])

	def test_unknown_field_is_reported(self):
		problems = self.lint_card(filters_json='[["Target", "ghost_field", "=", 1]]')
		self.assertTrue(any("does not exist" in problem for problem in problems), problems)

	def test_filter_must_name_the_cards_own_doctype(self):
		problems = self.lint_card(filters_json='[["Daily Activities", "the_topic", "=", "x"]]')
		self.assertTrue(any("but the card counts" in problem for problem in problems), problems)

	def test_aggregate_without_a_field_is_reported(self):
		problems = self.lint_card(function="Sum")
		self.assertTrue(any("aggregate_function_based_on" in problem for problem in problems), problems)

	def test_aggregate_on_a_text_field_is_reported(self):
		problems = self.lint_card(function="Average", aggregate_function_based_on="name_field")
		self.assertTrue(any("is not numeric" in problem for problem in problems), problems)

	def test_aggregate_on_a_numeric_field_is_accepted(self):
		problems = self.lint_card(function="Sum", aggregate_function_based_on="score")
		self.assertEqual(problems, [])

	def test_unknown_function_is_reported(self):
		problems = self.lint_card(function="Median")
		self.assertTrue(any("function 'Median'" in problem for problem in problems), problems)


class TestCharts(unittest.TestCase):
	def lint_chart(self, **overrides):
		payload = {
			"chart_name": "Probe",
			"chart_type": "Group By",
			"document_type": "Target",
			"group_by_based_on": "priorityRange",
			"group_by_type": "Count",
			"type": "Donut",
		}
		payload.update(overrides)
		return lint.lint_chart(payload, SCHEMA)

	def test_group_by_without_a_field_renders_nothing(self):
		problems = self.lint_chart(group_by_based_on=None)
		self.assertTrue(any("group_by_based_on" in problem for problem in problems), problems)

	def test_group_by_on_a_missing_field_is_reported(self):
		problems = self.lint_chart(group_by_based_on="ghost")
		self.assertTrue(any("does not exist" in problem for problem in problems), problems)

	def test_sum_without_value_field_is_reported(self):
		problems = self.lint_chart(chart_type="Sum")
		self.assertTrue(any("value_based_on" in problem for problem in problems), problems)

	def test_value_field_must_be_numeric(self):
		problems = self.lint_chart(chart_type="Sum", value_based_on="name_field")
		self.assertTrue(any("is not numeric" in problem for problem in problems), problems)

	def test_unknown_view_is_reported(self):
		problems = self.lint_chart(type="Sankey")
		self.assertTrue(any("view 'Sankey'" in problem for problem in problems), problems)

	def test_valid_chart_is_clean(self):
		self.assertEqual(self.lint_chart(group_by_based_on="priority_range"), [])


class TestCollection(unittest.TestCase):
	def test_duplicate_number_cards_are_reported(self):
		spec = {
			"label": "Probe",
			"charts": [],
			"number_cards": [
				card(label="One", filters_json='[["Target", "is_tst", "=", 1]]'),
				card(label="Two", filters_json='[["Target", "is_tst", "=", 1]]'),
			],
		}
		problems = lint.lint_collection(
			[spec], [], schema=SCHEMA, workflow_states=WORKFLOW_STATES, rendered=({"One", "Two"}, set())
		)
		self.assertTrue(any("duplicates the number card" in problem for problem in problems), problems)

	def test_card_nobody_renders_is_reported(self):
		spec = {
			"label": "Probe",
			"charts": [],
			"number_cards": [card(label="Orphan")],
		}
		problems = lint.lint_collection(
			[spec], [], schema=SCHEMA, workflow_states=WORKFLOW_STATES, rendered=(set(), set())
		)
		self.assertTrue(
			any("no workspace or dashboard shows it" in problem for problem in problems), problems
		)

	def test_dashboard_pointing_at_a_missing_chart_is_reported(self):
		problems = lint.lint_collection(
			[{"label": "Probe", "charts": [], "number_cards": []}],
			[{"dashboard_name": "D", "charts": ["Ghost"], "cards": []}],
			schema=SCHEMA,
			workflow_states=WORKFLOW_STATES,
			rendered=(set(), set()),
		)
		self.assertTrue(any("never built" in problem for problem in problems), problems)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
