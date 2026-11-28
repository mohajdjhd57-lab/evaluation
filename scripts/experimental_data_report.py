#!/usr/bin/env python3
# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Report what the experimental dataset covers - no bench, no database.

The report names both data layers, because they are easy to confuse: ``core`` is
the reference data the app ships and needs (13 tables, ``evaluation.core_data``),
``experimental`` is this dataset (optional, removable).


Exits non-zero when the dataset is incomplete, so it can gate a pull request the
same way ``preflight`` and ``workspace_lint`` do.

    python3 scripts/experimental_data_report.py
    python3 scripts/experimental_data_report.py --json
    python3 scripts/experimental_data_report.py --fields     # per-DocType field usage
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
	sys.path.insert(0, str(APP_ROOT))

from evaluation.core_data import CORE_DOCTYPES  # noqa: E402
from evaluation.experimental_data import RECORDS, coverage_report, field_report  # noqa: E402


def main() -> int:
	parser = argparse.ArgumentParser(description="Report the sample data coverage")
	parser.add_argument("--json", action="store_true", help="machine readable output")
	parser.add_argument("--fields", action="store_true", help="show field usage per DocType")
	parser.add_argument("--quiet", action="store_true", help="only print problems")
	args = parser.parse_args()

	report = coverage_report()

	if args.json:
		print(json.dumps(report.as_dict(), indent=2, sort_keys=True))
		return 0 if report.ok else 1

	if not args.quiet:
		print("Experimental data - documents per DocType (insertion order)")
		print("=" * 64)
		print(report.table())
		print()
		print("Coverage")
		print("=" * 64)
		total_parents = len(report.counts)
		seeded = _seeded_doctypes()
		print(f"  core reference tables (seeded)    : {len(CORE_DOCTYPES)}")
		print(f"  parent DocTypes with experimental rows: {total_parents}")
		print(f"  parent DocTypes satisfied by core only: {len(seeded)}")
		print(f"  child tables with rows           : {len(report.child_counts)}")
		print(f"  documents / child rows           : {report.total} / {report.child_total}")
		print(f"  errors / warnings                : {len(report.errors)} / {len(report.warnings)}")

		if args.fields:
			print()
			print("Field usage")
			print("=" * 64)
			for doctype, info in sorted(field_report(RECORDS).items()):
				if info["never_used"]:
					print(
						f"  {doctype:32} {info['used']:>2}/{info['fields']:<2} unused: {', '.join(info['never_used'])}"
					)

	problems = report.errors + report.warnings
	if problems:
		print()
		print("Problems")
		print("=" * 64)
		for finding in problems:
			print(f"  {finding}")

	if not report.ok:
		print(f"\nSAMPLE DATA INCOMPLETE - {len(report.errors)} error(s)", file=sys.stderr)
		return 1

	if not args.quiet:
		print()
		print("Experimental data complete: every DocType, field, option and state is exercised.")
	return 0


def _seeded_doctypes() -> set[str]:
	from evaluation.setup_data import BOOTSTRAP_DOCS

	return {name for name, rows in BOOTSTRAP_DOCS.items() if rows}


if __name__ == "__main__":
	raise SystemExit(main())
