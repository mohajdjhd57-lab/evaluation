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
    "header": None,          # data.text (HTML allowed)
    "paragraph": None,       # data.text
    "card": "card_name",     # a Card Break label from the ``links`` table
    "chart": "chart_name",   # name of a Dashboard Chart
    "shortcut": "shortcut_name",
    "number_card": "number_card_name",
    "quick_list": "quick_list_name",
    "custom_block": "custom_block_name",
    "onboarding": "onboarding_name",
    "spacer": None,          # data only carries the column width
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
    "type", "label", "icon", "hidden", "link_type", "link_to", "dependencies",
    "only_for", "onboard", "is_query_report", "link_count", "description",
    "report_ref_doctype", "name", "parent", "parentfield", "parenttype", "idx",
    "doctype", "owner", "creation", "modified", "modified_by", "docstatus",
}
SHORTCUT_FIELDS = {
    "type", "link_to", "doc_view", "label", "icon", "restrict_to_domain",
    "stats_filter", "color", "format", "url", "kanban_board", "report_ref_doctype",
    "name", "parent", "parentfield", "parenttype", "idx", "doctype", "owner",
    "creation", "modified", "modified_by", "docstatus",
}

INDICATOR_COLORS = {
    "green", "cyan", "blue", "orange", "yellow", "gray", "grey", "red", "purple",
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
        problems.append(f"{prefix}: must be a list (or a JSON string of a list), got {type(content).__name__}")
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
            problems.append(f"{where}: unknown block type {btype!r} (known: {', '.join(sorted(BLOCK_NAME_KEYS))})")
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
            problems.append(f"{label}: content[{index}] renders chart {data.get('chart_name')!r}, which this workspace does not define")
        if btype == "card" and cards and data.get("card_name") not in cards:
            problems.append(f"{label}: content[{index}] renders card {data.get('card_name')!r}, which is not in this workspace's sidebar")
        if btype == "shortcut" and shortcuts and data.get("shortcut_name") not in shortcuts:
            problems.append(f"{label}: content[{index}] renders shortcut {data.get('shortcut_name')!r}, which this workspace does not define")

    if known_doctypes is not None:
        for row in spec.get("links") or []:
            if row.get("link_type") == "DocType" and row.get("link_to") not in known_doctypes:
                problems.append(f"{label}: sidebar links to unknown DocType {row.get('link_to')!r}")
        for row in spec.get("shortcuts") or []:
            if row.get("type") == "DocType" and row.get("link_to") not in known_doctypes:
                problems.append(f"{label}: shortcut opens unknown DocType {row.get('link_to')!r}")
            if row.get("type") == "Report" and known_reports is not None and row.get("link_to") not in known_reports:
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
                problems.append(f"{name}: content[{index}] renders {what} {value!r} that the workspace does not declare")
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

        problems = []
        for spec in specs:
            problems.extend(lint_spec(spec))
            problems.extend(lint_workspace_doc(workspace_values(spec)))
        checked = len(specs)

    if not args.quiet:
        print(f"workspace lint: {checked} workspace(s), {len(problems)} problem(s)")
    for problem in problems:
        print(f"  - {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
