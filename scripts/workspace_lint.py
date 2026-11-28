#!/usr/bin/env python3
"""Offline lint for Desk workspaces (Frappe v15).

A workspace is one JSON document: a ``content`` list of EditorJS-style blocks plus
four child tables that feed the left sidebar (``links``), the shortcut row
(``shortcuts``), the charts row (``charts``) and the number cards (``number_cards``).
Almost every mistake in it is silent: the desk renders, but a block points at a
chart that was never created, a sidebar card has no links under it, or a shortcut
declares ``type: "URL"`` with no ``url``.  This tool checks those invariants
without a bench, a database or a browser.

Usage::

    python3 scripts/workspace_lint.py                  # lint this app's WORKSPACE_SPECS
    python3 scripts/workspace_lint.py --json dump.json  # lint an exported Workspace
    python3 scripts/workspace_lint.py --specs ... --quiet

Exit codes: 0 = clean, 1 = problems found, 2 = could not load the input.

The rules come from ``frappe/desk/doctype/workspace/workspace.py`` (validation and
sidebar grouping) and from the block renderers in
``frappe/public/js/frappe/views/workspace/blocks/*.js`` (the ``data`` keys each block
reads).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any, Iterable

#: Block types the v15 renderer registers (``initialize_editorjs``), mapped to the
#: ``data`` key that names the object they render.  ``None`` = self-contained.
BLOCK_NAME_KEYS: dict[str, str | None] = {
	"header": None,  # data.text (HTML allowed)
	"paragraph": None,  # data.text
	"card": "card_name",  # a Card Break label from the ``links`` table
	"chart": "chart_name",  # name of a Dashboard Chart
	"shortcut": "shortcut_name",
	"number_card": "number_card_name",
	"quick_list": "quick_list_name",
	"custom_block": "custom_block_name",
	"onboarding": "onboarding_name",
	"spacer": None,  # data only carries the column width
}

#: The desk grid is 12 columns wide.  ``set_col_class()`` in
#: ``blocks/block.js`` maps 2-12 to breakpoint classes (12 = full row,
#: 7-12 = ``col-xs-N``, 5/6 = ``col-sm-N``, 4 = ``col-md-4``, 2/3 = ``col-lg-N``);
#: anything outside that range silently falls back to a full row.
BLOCK_COLUMNS = set(range(2, 13))

LINK_TYPES = {"DocType", "Page", "Report"}
SHORTCUT_TYPES = {"DocType", "Report", "Page", "Dashboard", "URL"}
#: Fields that actually exist on the child tables in v15.  Anything else is
#: silently dropped by ``Document.set`` and only shows up as a dead key in the
#: export, so treat it as a lint finding.
LINK_FIELDS = {
	"type",
	"label",
	"icon",
	"hidden",
	"link_type",
	"link_to",
	"dependencies",
	"only_for",
	"onboard",
	"is_query_report",
	"link_count",
	"description",
	"report_ref_doctype",
	"name",
	"parent",
	"parentfield",
	"parenttype",
	"idx",
	"doctype",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
}
SHORTCUT_FIELDS = {
	"type",
	"link_to",
	"doc_view",
	"label",
	"icon",
	"restrict_to_domain",
	"stats_filter",
	"color",
	"format",
	"url",
	"kanban_board",
	"report_ref_doctype",
	"name",
	"parent",
	"parentfield",
	"parenttype",
	"idx",
	"doctype",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
}

INDICATOR_COLORS = {
	"green",
	"cyan",
	"blue",
	"orange",
	"yellow",
	"gray",
	"grey",
	"red",
	"purple",
}


def _as_list(value: Any) -> list | None:
	"""``content`` is stored as a JSON string but must parse to a list."""
	if isinstance(value, list):
		return value
	if isinstance(value, str):
		try:
			parsed = json.loads(value)
		except json.JSONDecodeError:
			return None
		return parsed if isinstance(parsed, list) else None
	return None


def lint_content(content: Any, prefix: str = "content") -> list[str]:
	"""Every block must be a known type with its name key and a legal width."""
	problems: list[str] = []
	blocks = _as_list(content)
	if blocks is None:
		problems.append(
			f"{prefix}: must be a list (or a JSON string of a list), got {type(content).__name__}"
		)
		return problems

	if not blocks:
		problems.append(f"{prefix}: is empty, the workspace will render as a blank page")

	for index, block in enumerate(blocks):
		where = f"{prefix}[{index}]"
		if not isinstance(block, dict):
			problems.append(f"{where}: block must be an object, got {type(block).__name__}")
			continue

		btype = block.get("type")
		if btype not in BLOCK_NAME_KEYS:
			problems.append(
				f"{where}: unknown block type {btype!r} (known: {', '.join(sorted(BLOCK_NAME_KEYS))})"
			)
			continue

		data = block.get("data")
		if not isinstance(data, dict):
			problems.append(f"{where}: data must be an object, got {type(data).__name__}")
			continue

		col = data.get("col")
		if col is not None and col not in BLOCK_COLUMNS:
			problems.append(f"{where}: col={col!r} is outside the 12-column grid ({sorted(BLOCK_COLUMNS)})")

		key = BLOCK_NAME_KEYS[btype]
		if key and not str(data.get(key) or "").strip():
			problems.append(f"{where}: {btype} block has no {key!r}")
	return problems


def _unknown_keys(row: dict, allowed: set[str]) -> list[str]:
	"""Keys that are not fields of the target child DocType."""
	known = {"link_type", "link_to", "label", "type"}
	return sorted(key for key in row if key not in allowed and key not in known)


def lint_links(links: Iterable[dict]) -> list[str]:
	"""Sidebar groups: every ``Card Break`` needs at least one link under it."""
	problems: list[str] = []
	rows = list(links or [])
	if not rows:
		problems.append("links: empty, the workspace gets no sidebar section")

	pending_card: str | None = None
	pending_children = 0
	for index, row in enumerate(rows):
		where = f"links[{index}]"
		rtype = row.get("type")
		if rtype == "Card Break":
			if pending_card and pending_children == 0:
				problems.append(f"links[{index - 1}]: card {pending_card!r} has no links under it")
			pending_card, pending_children = str(row.get("label") or ""), 0
			if not pending_card:
				problems.append(f"{where}: card break has no label")
			continue

		if rtype != "Link":
			problems.append(f"{where}: type must be 'Link' or 'Card Break', got {rtype!r}")
			continue

		pending_children += 1
		link_type = row.get("link_type")
		if link_type not in LINK_TYPES:
			problems.append(f"{where}: link_type {link_type!r} is not one of {sorted(LINK_TYPES)}")
		if not str(row.get("link_to") or "").strip():
			problems.append(f"{where}: link has no link_to")
		if not str(row.get("label") or "").strip():
			problems.append(f"{where}: link has no label")
		for key in _unknown_keys(row, LINK_FIELDS):
			problems.append(f"{where}: {key!r} is not a field of Workspace Link")

	if pending_card and pending_children == 0:
		problems.append(f"links: last card {pending_card!r} has no links under it")
	return problems


def lint_shortcuts(shortcuts: Iterable[dict]) -> list[str]:
	"""A shortcut must name a target that its ``type`` can open."""
	problems: list[str] = []
	rows = list(shortcuts or [])
	if not rows:
		problems.append("shortcuts: empty, the workspace gets no shortcut row")

	for index, row in enumerate(rows):
		where = f"shortcuts[{index}]"
		stype = row.get("type") or row.get("link_type")
		if stype not in SHORTCUT_TYPES:
			problems.append(f"{where}: type {stype!r} is not one of {sorted(SHORTCUT_TYPES)}")
			continue
		if stype == "URL":
			if not str(row.get("url") or row.get("link_to") or "").strip():
				problems.append(f"{where}: URL shortcut has no url")
		elif not str(row.get("link_to") or "").strip():
			problems.append(f"{where}: {stype} shortcut has no link_to")
		if not str(row.get("label") or "").strip():
			problems.append(f"{where}: shortcut has no label")
		for key in _unknown_keys(row, SHORTCUT_FIELDS):
			problems.append(f"{where}: {key!r} is not a field of Workspace Shortcut")
	return problems


def lint_spec(
	spec: dict,
	known_doctypes: set[str] | None = None,
	known_reports: set[str] | None = None,
) -> list[str]:
	"""Lint one workspace spec (the shape this app's builder consumes)."""
	problems: list[str] = []
	label = spec.get("label") or spec.get("title") or "<unnamed>"

	for key in ("label", "title", "module"):
		if not str(spec.get(key) or "").strip():
			problems.append(f"{label}: missing {key}")
	if spec.get("indicator_color") and spec["indicator_color"] not in INDICATOR_COLORS:
		problems.append(f"{label}: indicator_color {spec['indicator_color']!r} is not a desk colour")

	charts = {row.get("chart_name") for row in spec.get("charts") or [] if isinstance(row, dict)}
	cards = {label_ for label_, _links in spec.get("cards") or []}
	shortcuts = {row.get("label") for row in spec.get("shortcuts") or []}

	if spec.get("content") is not None:
		problems.extend(f"{label}: {p}" for p in lint_content(spec["content"], "content"))

	blocks = _as_list(spec.get("content")) or []
	for index, block in enumerate(blocks):
		if not isinstance(block, dict) or not isinstance(block.get("data"), dict):
			continue
		btype = block.get("type")
		data = block["data"]
		if btype == "chart" and charts and data.get("chart_name") not in charts:
			problems.append(
				f"{label}: content[{index}] renders chart {data.get('chart_name')!r}, which this workspace does not define"
			)
		if btype == "card" and cards and data.get("card_name") not in cards:
			problems.append(
				f"{label}: content[{index}] renders card {data.get('card_name')!r}, which is not in this workspace's sidebar"
			)
		if btype == "shortcut" and shortcuts and data.get("shortcut_name") not in shortcuts:
			problems.append(
				f"{label}: content[{index}] renders shortcut {data.get('shortcut_name')!r}, which this workspace does not define"
			)

	if known_doctypes is not None:
		for row in spec.get("links") or []:
			if row.get("link_type") == "DocType" and row.get("link_to") not in known_doctypes:
				problems.append(f"{label}: sidebar links to unknown DocType {row.get('link_to')!r}")
		for row in spec.get("shortcuts") or []:
			if row.get("type") == "DocType" and row.get("link_to") not in known_doctypes:
				problems.append(f"{label}: shortcut opens unknown DocType {row.get('link_to')!r}")
			if (
				row.get("type") == "Report"
				and known_reports is not None
				and row.get("link_to") not in known_reports
			):
				problems.append(f"{label}: shortcut opens unknown Report {row.get('link_to')!r}")
	return problems


def lint_workspace_doc(doc: dict) -> list[str]:
	"""Lint an exported ``Workspace`` document (JSON fixture or ``bench execute`` dump)."""
	problems: list[str] = []
	name = doc.get("label") or doc.get("name") or "<unnamed>"
	links = doc.get("links") or []
	cards = {row.get("label") for row in links if isinstance(row, dict) and row.get("type") == "Card Break"}
	charts = {row.get("chart_name") for row in doc.get("charts") or [] if isinstance(row, dict)}
	shortcuts = {row.get("label") for row in doc.get("shortcuts") or [] if isinstance(row, dict)}

	problems.extend(f"{name}: {p}" for p in lint_content(doc.get("content"), "content"))
	problems.extend(f"{name}: {p}" for p in lint_links(links))
	problems.extend(f"{name}: {p}" for p in lint_shortcuts(doc.get("shortcuts")))

	if doc.get("public") in (0, "0", False) and not doc.get("for_user"):
		problems.append(f"{name}: private workspace has no for_user, nobody will see it")

	for index, block in enumerate(_as_list(doc.get("content")) or []):
		if not isinstance(block, dict) or not isinstance(block.get("data"), dict):
			continue
		data = block["data"]
		lookup = {
			"chart": (data.get("chart_name"), charts, "chart"),
			"card": (data.get("card_name"), cards, "sidebar card"),
			"shortcut": (data.get("shortcut_name"), shortcuts, "shortcut"),
		}
		btype = block.get("type")
		if btype in lookup:
			value, known, what = lookup[btype]
			if known and value not in known:
				problems.append(
					f"{name}: content[{index}] renders {what} {value!r} that the workspace does not declare"
				)
	return problems


# ---------------------------------------------------------------------------
# Telemetry: Dashboard Charts and Number Cards
# ---------------------------------------------------------------------------
#: ``Dashboard Chart.chart_type`` / ``.type`` / ``.group_by_type`` options in v15.
CHART_TYPES = {"Count", "Sum", "Average", "Group By", "Custom", "Report"}
CHART_VIEWS = {"Line", "Bar", "Percentage", "Pie", "Donut", "Heatmap"}
GROUP_BY_TYPES = {"Count", "Sum", "Average"}

#: ``Number Card.function`` options in v15.
CARD_FUNCTIONS = {"Count", "Sum", "Average", "Minimum", "Maximum"}

#: fieldtypes an aggregate can run on
NUMERIC_FIELDTYPES = {
	"Int",
	"Long Int",
	"Float",
	"Currency",
	"Percent",
	"Rating",
	"Duration",
	"Check",
}

#: accepted by ``frappe.utils.data.get_timespan_date_range`` (lower case on purpose)
TIMESPANS = {
	"today",
	"yesterday",
	"tomorrow",
	"this week",
	"last week",
	"this month",
	"last month",
	"this quarter",
	"last quarter",
	"this year",
	"last year",
	"last 7 days",
	"last 14 days",
	"last 30 days",
	"last 90 days",
	"last 6 months",
	"next 7 days",
	"next 14 days",
	"next 30 days",
}

#: columns every DocType has, declared in JSON or not
IMPLICIT_FIELDS = {
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
	"idx",
	"parent",
	"parentfield",
	"parenttype",
	"amended_from",
	"_user_tags",
	"_comments",
	"_assign",
	"_liked_by",
}

DATE_FIELDTYPES = {"Date", "Datetime"}


def load_doctype_schema(root: pathlib.Path | None = None) -> dict[str, dict[str, dict]]:
	"""Return ``{doctype: {fieldname: field}}`` for every DocType in this app."""
	root = root or pathlib.Path(__file__).resolve().parent.parent
	schema: dict[str, dict[str, dict]] = {}
	for path in sorted(root.glob("evaluation/**/doctype/*/*.json")):
		try:
			payload = json.loads(path.read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError):
			continue
		if not isinstance(payload, dict) or payload.get("doctype") != "DocType":
			continue
		schema[payload["name"]] = {
			field["fieldname"]: field for field in payload.get("fields", []) if "fieldname" in field
		}
	return schema


def load_workflow_states(root: pathlib.Path | None = None) -> dict[str, set[str]]:
	"""Return ``{doctype: {state, ...}}`` from ``setup_data.WORKFLOWS``.

	Needed because ``workflow_state`` is a Link: a filter on a state the workflow never
	reaches looks valid and counts zero for ever.
	"""
	root = root or pathlib.Path(__file__).resolve().parent.parent
	states: dict[str, set[str]] = {}
	try:
		sys.path.insert(0, str(root))
		from evaluation import setup_data
	except Exception:  # noqa: BLE001 - the workflow check is a bonus, not a requirement
		return states

	for workflow in getattr(setup_data, "WORKFLOWS", []):
		document_type = workflow.get("document_type")
		if not document_type:
			continue
		states.setdefault(document_type, set()).update(
			row.get("state") for row in workflow.get("states", []) if row.get("state")
		)
	return states


def _looks_like_date(value: Any) -> bool:
	text = str(value or "").strip()
	if len(text) < 8:
		return False
	return text[:4].isdigit() and "-" in text


def _lint_filter_value(
	label: str, doctype: str, field: dict, operator: str, value: Any, workflow_states: dict
) -> list[str]:
	"""One filter row of a Number Card."""
	problems: list[str] = []
	name = field.get("fieldname") or "?"
	fieldtype = field.get("fieldtype")
	values = value if isinstance(value, list) else [value]

	if fieldtype == "Select":
		options = [option for option in str(field.get("options") or "").split("\n") if option]
		for single in values:
			if str(single) not in options:
				problems.append(f"{label}: {doctype}.{name} = {single!r} is not one of {options}")
	elif fieldtype in DATE_FIELDTYPES:
		if operator.lower() == "timespan":
			for single in values:
				if str(single).lower() not in TIMESPANS:
					problems.append(f"{label}: {doctype}.{name} timespan {single!r} is not a known span")
		else:
			for single in values:
				if not _looks_like_date(single):
					problems.append(
						f"{label}: {doctype}.{name} is a {fieldtype} but is compared to {single!r}; "
						f"use the Timespan operator for relative dates"
					)
	elif fieldtype == "Link" and field.get("options") == "Workflow State":
		known = workflow_states.get(doctype)
		if known:
			for single in values:
				if str(single) not in known:
					problems.append(
						f"{label}: {doctype} has no workflow state {single!r} (it reaches {sorted(known)})"
					)
	return problems


def lint_chart_colour(chart: dict) -> list[str]:
	"""Line and bar charts must name a colour.

	``chart_widget.js`` builds ``colors = [chart.color || []]`` for those two types only, so
	an empty ``color`` becomes an empty string in the palette and the browser logs
	``"" is not a valid color`` once per chart.
	"""
	if chart.get("type") not in ("Line", "Bar"):
		return []
	if chart.get("color"):
		return []
	return [
		f"{chart.get('chart_name', '?')}: {chart['type']} chart without a colour "
		"(frappe-charts logs '"
		" is not a valid color')"
	]


def lint_number_card(
	card: dict, schema: dict[str, dict[str, dict]], workflow_states: dict[str, set[str]] | None = None
) -> list[str]:
	"""Lint one number-card spec against the DocType it counts."""
	problems: list[str] = []
	label = card.get("label") or "<unnamed card>"
	doctype = card.get("document_type")
	function = card.get("function")

	if function not in CARD_FUNCTIONS:
		problems.append(f"{label}: function {function!r} is not one of {sorted(CARD_FUNCTIONS)}")

	fields = schema.get(doctype or "")
	if fields is None:
		return [*problems, f"{label}: unknown DocType {doctype!r}"]

	based_on = card.get("aggregate_function_based_on")
	if function in {"Sum", "Average", "Minimum", "Maximum"}:
		if not based_on:
			problems.append(f"{label}: {function} needs aggregate_function_based_on")
		elif based_on not in fields and based_on not in IMPLICIT_FIELDS:
			problems.append(f"{label}: {doctype}.{based_on} does not exist")
		elif fields[based_on].get("fieldtype") not in NUMERIC_FIELDTYPES:
			problems.append(
				f"{label}: {function} on {doctype}.{based_on} "
				f"({fields[based_on].get('fieldtype')}) is not numeric"
			)

	try:
		filters = json.loads(card.get("filters_json") or "[]")
	except (TypeError, json.JSONDecodeError):
		return [*problems, f"{label}: filters_json is not valid JSON"]
	if not isinstance(filters, list):
		return [*problems, f"{label}: filters_json must hold a list of filter rows"]

	for row in filters:
		if not isinstance(row, (list, tuple)) or len(row) != 4:
			problems.append(f"{label}: filter {row!r} is not [doctype, field, operator, value]")
			continue
		row_doctype, fieldname, operator, value = row
		if row_doctype != doctype:
			problems.append(f"{label}: filter names {row_doctype!r} but the card counts {doctype!r}")
			continue
		if fieldname in IMPLICIT_FIELDS:
			continue
		field = fields.get(fieldname)
		if field is None:
			problems.append(f"{label}: {doctype}.{fieldname} does not exist")
			continue
		field = {**field, "fieldname": fieldname}
		problems.extend(_lint_filter_value(label, doctype, field, operator, value, workflow_states or {}))
	return problems


def lint_chart(chart: dict, schema: dict[str, dict[str, dict]]) -> list[str]:
	"""Lint one Dashboard Chart spec against the DocType it aggregates."""
	problems: list[str] = []
	name = chart.get("chart_name") or "<unnamed chart>"
	chart_type = chart.get("chart_type")
	doctype = chart.get("document_type")

	if chart_type not in CHART_TYPES:
		problems.append(f"{name}: chart_type {chart_type!r} is not one of {sorted(CHART_TYPES)}")
	if chart.get("type") and chart["type"] not in CHART_VIEWS:
		problems.append(f"{name}: view {chart['type']!r} is not one of {sorted(CHART_VIEWS)}")
	if chart_type == "Group By":
		if chart.get("group_by_type") not in GROUP_BY_TYPES:
			problems.append(f"{name}: group_by_type {chart.get('group_by_type')!r} is not a grouping")
		if not chart.get("group_by_based_on"):
			problems.append(f"{name}: Group By without group_by_based_on renders nothing")
	if chart_type in {"Sum", "Average"} and not chart.get("value_based_on"):
		problems.append(f"{name}: {chart_type} without value_based_on renders nothing")

	fields = schema.get(doctype or "")
	if fields is None:
		return [*problems, f"{name}: unknown DocType {doctype!r}"]

	for key in ("based_on", "value_based_on", "group_by_based_on"):
		fieldname = chart.get(key)
		if not fieldname:
			continue
		if fieldname not in fields and fieldname not in IMPLICIT_FIELDS:
			problems.append(f"{name}: {doctype}.{fieldname} ({key}) does not exist")
		elif key == "value_based_on" and fields.get(fieldname, {}).get("fieldtype") not in (
			NUMERIC_FIELDTYPES
		):
			problems.append(f"{name}: value_based_on {doctype}.{fieldname} is not numeric")
	return problems


def rendered_names(workspace_docs: Iterable[dict]) -> tuple[set[str], set[str]]:
	"""Return the chart and number-card names that a built workspace actually renders."""
	charts: set[str] = set()
	cards: set[str] = set()
	for doc in workspace_docs:
		for block in _as_list(doc.get("content")) or []:
			data = block.get("data") if isinstance(block, dict) else None
			if not isinstance(data, dict):
				continue
			if data.get("chart_name"):
				charts.add(data["chart_name"])
			if data.get("number_card_name"):
				cards.add(data["number_card_name"])
	return charts, cards


def lint_collection(
	specs: list[dict],
	dashboards: list[dict],
	schema: dict[str, dict[str, dict]] | None = None,
	workflow_states: dict[str, set[str]] | None = None,
	rendered: tuple[set[str], set[str]] | None = None,
) -> list[str]:
	"""Cross-workspace checks: telemetry, duplicates and entries nothing renders."""
	schema = schema if schema is not None else load_doctype_schema()
	workflow_states = workflow_states if workflow_states is not None else load_workflow_states()
	problems: list[str] = []

	seen_cards: dict[tuple, str] = {}
	declared_charts: set[str] = set()
	declared_cards: set[str] = set()

	for spec in specs:
		for chart in spec.get("charts") or []:
			name = chart.get("chart_name")
			problems.extend(lint_chart(chart, schema))
			if name in declared_charts:
				problems.append(f"{name}: chart is declared by more than one workspace")
			declared_charts.add(name)
		for card in spec.get("number_cards") or []:
			label = card.get("label")
			problems.extend(lint_number_card(card, schema, workflow_states))
			signature = (
				card.get("document_type"),
				card.get("function"),
				card.get("aggregate_function_based_on"),
				card.get("filters_json"),
			)
			if signature in seen_cards:
				problems.append(f"{label}: duplicates the number card {seen_cards[signature]!r}")
			seen_cards[signature] = label
			declared_cards.add(label)

	# a module without a workspace declares its telemetry on the dashboard itself
	for dashboard in dashboards:
		for chart in dashboard.get("chart_defs") or []:
			problems.extend(lint_chart(chart, schema))
			if chart["chart_name"] in declared_charts:
				problems.append(f"{chart['chart_name']}: chart is declared twice")
			declared_charts.add(chart["chart_name"])
		for card in dashboard.get("card_defs") or []:
			problems.extend(lint_number_card(card, schema, workflow_states))
			signature = (
				card.get("document_type"),
				card.get("function"),
				card.get("aggregate_function_based_on"),
				card.get("filters_json"),
			)
			if signature in seen_cards:
				problems.append(f"{card['label']}: duplicates the number card {seen_cards[signature]!r}")
			seen_cards[signature] = card["label"]
			declared_cards.add(card["label"])

	rendered_charts, rendered_cards = rendered or (set(), set())

	dashboard_charts = {name for dashboard in dashboards for name in dashboard.get("charts", [])}
	dashboard_cards = {name for dashboard in dashboards for name in dashboard.get("cards", [])}

	for name in sorted(declared_charts - rendered_charts - dashboard_charts):
		problems.append(f"{name}: chart is built but no workspace or dashboard shows it")
	for name in sorted(declared_cards - rendered_cards - dashboard_cards):
		problems.append(f"{name}: number card is built but no workspace or dashboard shows it")
	for name in sorted((dashboard_charts | dashboard_cards) - declared_charts - declared_cards):
		problems.append(f"{name}: referenced by a dashboard but never built")
	return problems


def load_builder_specs() -> list[dict]:
	"""Import this app's WORKSPACE_SPECS without a bench (frappe stub)."""
	scripts_dir = pathlib.Path(__file__).resolve().parent
	root = scripts_dir.parent
	sys.path.insert(0, str(root / "tests" / "offline"))
	sys.path.insert(0, str(root))
	from frappe_stub import install

	install()
	from evaluation.workspace_builder import WORKSPACE_SPECS

	return WORKSPACE_SPECS


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--json", help="lint an exported Workspace document")
	parser.add_argument("--specs", action="store_true", help="lint this app's WORKSPACE_SPECS (default)")
	parser.add_argument("--quiet", action="store_true", help="only print problems")
	args = parser.parse_args(argv)

	if args.json:
		path = pathlib.Path(args.json)
		try:
			doc = json.loads(path.read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError) as exc:
			print(f"error: cannot read {path}: {exc}", file=sys.stderr)
			return 2
		problems = lint_workspace_doc(doc)
		checked = 1
	else:
		try:
			specs = load_builder_specs()
		except Exception as exc:  # noqa: BLE001 - the CLI must explain, not traceback
			print(f"error: cannot load WORKSPACE_SPECS: {exc}", file=sys.stderr)
			return 2
		from evaluation.workspace_builder import workspace_values

		from evaluation.workspace_builder import DASHBOARD_SPECS

		docs = [workspace_values(spec) for spec in specs]
		problems = []
		for spec, doc in zip(specs, docs, strict=True):
			problems.extend(lint_spec(spec))
			problems.extend(lint_workspace_doc(doc))
		problems.extend(lint_collection(specs, DASHBOARD_SPECS, rendered=rendered_names(docs)))

		# the colour rule has to run on the *built* values: the builder supplies the default
		from evaluation.workspace_builder import chart_values

		for spec in specs:
			for chart in spec.get("charts") or []:
				problems.extend(lint_chart_colour(chart_values(chart, spec["module"])))
		for dashboard in DASHBOARD_SPECS:
			for chart in dashboard.get("chart_defs") or []:
				problems.extend(lint_chart_colour(chart_values(chart, dashboard["module"])))
		checked = len(specs)

	if not args.quiet:
		print(f"workspace lint: {checked} workspace(s), {len(problems)} problem(s)")
	for problem in problems:
		print(f"  - {problem}")
	return 1 if problems else 0


if __name__ == "__main__":
	sys.exit(main())
