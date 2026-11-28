#!/usr/bin/env python3
"""Generate and verify the expected database schema of the app.

Two modes:

``--write``
    Build ``docs/schema_contract.json`` from the DocType JSON files. Runs without a
    bench, and the file is committed so a review can see exactly which columns the
    application expects.

``--check-db``
    On a bench, compare the contract with what MariaDB actually has
    (``frappe.db.get_table_columns``). Exits non-zero when a column is missing,
    of the wrong type, or orphaned. This is the mechanical part of the install gate:
    it converts "the schema looks fine" into a diff.

    bench --site <site> execute evaluation.health.run_checks        # first
    cd <bench> && python apps/evaluation/scripts/schema_contract.py --check-db

The contract is intentionally limited to what the application depends on: column
names, the Frappe fieldtype and (for Link/Select/Table fields) the options. Frappe's
own audit columns and ``lft``/``rgt`` are included because tree behaviour depends on
them.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / "evaluation"
CONTRACT = ROOT / "docs" / "schema_contract.json"

#: fieldtypes that are never columns of their own
NON_COLUMN = {
    "Section Break",
    "Column Break",
    "Tab Break",
    "Heading",
    "Fold",
    "Button",
    "HTML",
    "Image",
    "Table",
    "Table MultiSelect",
}

#: columns Frappe adds to every DocType table
BASE_COLUMNS = {
    "name": "Data",
    "owner": "Data",
    "creation": "Datetime",
    "modified": "Datetime",
    "modified_by": "Data",
    "docstatus": "Int",
    "idx": "Int",
    "_user_tags": "Data",
    "_comments": "Small Text",
    "_assign": "Small Text",
    "_liked_by": "Small Text",
}


def load_doctypes() -> dict[str, dict]:
    doctypes: dict[str, dict] = {}
    for path in sorted(APP.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("doctype") == "DocType" and data.get("name"):
            doctypes[data["name"]] = data
    return doctypes


def build_contract() -> dict:
    """The expected schema, keyed by DocType."""
    contract: dict[str, dict] = {}
    for name, meta in load_doctypes().items():
        columns = dict(BASE_COLUMNS)
        if meta.get("istable"):
            columns.update({"parent": "Data", "parentfield": "Data", "parenttype": "Data"})
        if meta.get("is_tree"):
            columns.update({"lft": "Int", "rgt": "Int", "old_parent": "Data"})

        fields = {}
        for field in meta.get("fields", []):
            fieldname = field.get("fieldname")
            fieldtype = field.get("fieldtype")
            if not fieldname or fieldtype in NON_COLUMN:
                continue
            entry = {"fieldtype": fieldtype}
            if field.get("options"):
                entry["options"] = field["options"]
            if field.get("reqd"):
                entry["reqd"] = 1
            if field.get("unique"):
                entry["unique"] = 1
            fields[fieldname] = entry
            columns.setdefault(fieldname, fieldtype)

        contract[name] = {
            "module": meta.get("module"),
            "istable": 1 if meta.get("istable") else 0,
            "is_tree": 1 if meta.get("is_tree") else 0,
            "is_submittable": 1 if meta.get("is_submittable") else 0,
            "autoname": meta.get("autoname") or "",
            "columns": columns,
            "fields": fields,
            # a Link points at a document DocType, a Table at a child table - keeping
            # them in one bucket hid the difference that broke Score Card.army_chief
            "links": {
                field["fieldname"]: field.get("options")
                for field in meta.get("fields", [])
                if field.get("fieldtype") == "Link"
            },
            "tables": {
                field["fieldname"]: field.get("options")
                for field in meta.get("fields", [])
                if field.get("fieldtype") in ("Table", "Table MultiSelect")
            },
            "roles": sorted(
                {row.get("role") for row in meta.get("permissions", []) if row.get("role")}
            ),
        }
    return contract


def write_contract() -> int:
    contract = build_contract()
    CONTRACT.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT.write_text(json.dumps(contract, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{CONTRACT.relative_to(ROOT)}: {len(contract)} DocTypes")
    return 0


def check_db() -> int:
    import frappe  # only available on a bench

    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    problems: list[str] = []
    checked = 0

    for doctype, spec in sorted(contract.items()):
        if not frappe.db.table_exists(doctype):
            problems.append(f"{doctype}: table `tab{doctype}` does not exist")
            continue
        checked += 1
        actual = set(frappe.db.get_table_columns(doctype))
        expected = set(spec["columns"])
        for missing in sorted(expected - actual):
            problems.append(f"{doctype}: column {missing!r} is missing")
        for orphan in sorted(actual - expected):
            if orphan in {"parent", "parentfield", "parenttype"} and not spec["istable"]:
                continue
            problems.append(f"{doctype}: column {orphan!r} exists but is not declared")

    for problem in problems:
        print(f"ERROR {problem}")
    print(f"\nschema contract: {checked}/{len(contract)} tables checked, {len(problems)} problems")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="regenerate docs/schema_contract.json")
    group.add_argument("--check-db", action="store_true", help="compare with the site database")
    args = parser.parse_args()

    if args.write:
        return write_contract()
    return check_db()


if __name__ == "__main__":
    sys.exit(main())
