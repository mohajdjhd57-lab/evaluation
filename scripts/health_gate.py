#!/usr/bin/env python3
"""Fail a pipeline when ``evaluation.health.run_checks`` reports a failure.

``bench --site <site> execute evaluation.health.run_checks`` prints a report but always
exits 0, which makes it useless as a gate. This wrapper exits non-zero when anything is
red, so CI and a deployment checklist can rely on the exit code.

On a bench::

    cd <bench>
    ./env/bin/python apps/evaluation/scripts/health_gate.py --site eval.localhost --full

``--site`` defaults to ``sites/currentsite.txt`` when you run it from the bench root.

Exit codes: 0 = all checks passed, 1 = at least one check failed, 2 = could not run
(no site context / frappe import failed).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys


def exit_code_for(result: dict) -> int:
    """Map a ``run_checks`` result to a process exit code."""
    # Fail closed: a malformed report must never look green.
    if not isinstance(result, dict) or "failed" not in result:
        return 2
    try:
        failed = int(result["failed"])
    except (TypeError, ValueError):
        return 2
    return 1 if failed else 0


def bench_site(root: pathlib.Path) -> str | None:
    """Site name from ``<bench>/sites/currentsite.txt``, or None."""
    current = root / "sites" / "currentsite.txt"
    if not current.is_file():
        return None
    return current.read_text(encoding="utf-8").strip() or None


def failed_checks(result: dict) -> list[str]:
    """Human readable lines for the checks that failed."""
    return [
        f"{row.get('check')}: {row.get('detail')}"
        for row in result.get("checks", [])
        if not row.get("ok")
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", help="site name; defaults to sites/currentsite.txt")
    parser.add_argument("--full", action="store_true", help="also execute every report")
    parser.add_argument("--json", action="store_true", help="print the raw result as JSON")
    args = parser.parse_args(argv)

    try:
        import frappe
        from evaluation.health import run_checks
    except ImportError as exc:  # pragma: no cover - only reachable outside a bench
        print(f"health gate: cannot import frappe ({exc}); run this inside a bench", file=sys.stderr)
        return 2

    site = args.site or bench_site(pathlib.Path.cwd())
    if not site:
        print(
            "health gate: no site given; pass --site <name> or run from a bench that has "
            "sites/currentsite.txt",
            file=sys.stderr,
        )
        return 2
    try:
        if not getattr(frappe.local, "site", None):
            frappe.init(site=site, sites_path=str(pathlib.Path.cwd() / "sites"))
            frappe.connect()
    except Exception as exc:  # pragma: no cover - needs a real site
        print(f"health gate: cannot connect to {site}: {exc}", file=sys.stderr)
        return 2

    result = run_checks(verbose=not args.json, full=args.full)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        for line in failed_checks(result):
            print(f"FAILED {line}")

    code = exit_code_for(result)
    print(f"\nhealth gate: {result.get('passed', 0)} passed, {result.get('failed', 0)} failed")
    return code


if __name__ == "__main__":
    sys.exit(main())
