#!/usr/bin/env python3
"""Run the offline unit tests - no bench, no database, no Redis.

The suite covers the pure business logic (priority scoring, Arabic name
matching, coordinate normalisation, the repository contract checks) against a
minimal ``frappe`` stand-in. It is the part of the test suite that runs anywhere,
including the static CI job.

    python scripts/run_offline_tests.py            # quiet
    python scripts/run_offline_tests.py -v         # verbose
    python scripts/run_offline_tests.py --pattern test_coordinates.py

Anything that needs real document semantics must be tested on a bench with
``bench --site <site> run-tests --app evaluation`` (``evaluation/tests``).
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests" / "offline"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true", help="per-test output")
    parser.add_argument("--pattern", default="test_*.py", help="file pattern to collect")
    args = parser.parse_args()

    if not TESTS.is_dir():
        print(f"no offline tests found at {TESTS}", file=sys.stderr)
        return 2

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    suite = unittest.TestLoader().discover(
        start_dir=str(TESTS), pattern=args.pattern, top_level_dir=str(ROOT)
    )
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1)
    result = runner.run(suite)

    print(
        f"\noffline tests: {result.testsRun} run, "
        f"{len(result.failures)} failed, {len(result.errors)} errors, "
        f"{len(result.skipped)} skipped"
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
