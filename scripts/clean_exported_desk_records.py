#!/usr/bin/env python3
"""Delete the desk-record JSON files an older version exported into this checkout.

Before this app stopped creating *standard* documents, Frappe's developer mode wrote every
report, chart, number card, dashboard, notification and print format into
``evaluation/<module>/<type>/<record>/<record>.json`` (see
``frappe/modules/export_file.py``). Those files are not part of the app and are not tracked by
git - but they are not harmless either:

* Frappe **re-imports** them on migrate (``IMPORTABLE_DOCTYPES`` in ``frappe/model/sync.py``
  covers report, workspace, notification and print format), which re-creates them as standard
  records and overwrites whatever the specs just built;
* a standard record cannot be saved (``Report.validate`` throws), so the next
  ``install-app``/``migrate`` fails;
* a fresh clone that contained them would ship them to every site.

Delete them once, then migrate: ``evaluation.desk_writer.adopt_standard_record()`` takes the
existing database records over and clears their ``is_standard`` flag.

Usage::

    python3 scripts/clean_exported_desk_records.py            # show what would go
    python3 scripts/clean_exported_desk_records.py --write    # delete it

Exit codes: 0 = nothing to do or done, 1 = files are tracked by git (refuses to delete).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

APP_ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = APP_ROOT / "evaluation"

#: the desk records a builder owns; a JSON file for one of these was exported by Frappe
DESK_RECORD_DOCTYPES = {
	"Dashboard",
	"Dashboard Chart",
	"Number Card",
	"Notification",
	"Print Format",
	"Report",
	"Workspace",
}


def find_record_files() -> list[pathlib.Path]:
	"""Every exported desk record in the package.

	Frappe writes ``<module path>/<doctype folder>/<record name>/<record name>.json``
	(``export_file.write_document_file``), and an older version of this app filed some of them
	under a folder that no longer exists (``evaluation_dashboard/``). The layout - a JSON in a
	folder named after it - plus the ``doctype`` inside identify a file, so a stale export
	cannot hide behind a rename.
	"""
	found = []
	for path in PACKAGE.rglob("*/*/*.json"):
		if "doctype" in path.parts or path.parent.name != path.stem:
			continue
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (OSError, ValueError):
			continue
		if isinstance(data, dict) and data.get("doctype") in DESK_RECORD_DOCTYPES:
			found.append(path)
	return sorted(set(found))


def tracked(paths: list[pathlib.Path]) -> set[str]:
	"""Paths git knows about, relative to the app root."""
	if not paths:
		return set()
	relatives = [str(path.relative_to(APP_ROOT)) for path in paths]
	try:
		result = subprocess.run(
			["git", "ls-files", "--", *relatives],
			cwd=APP_ROOT,
			capture_output=True,
			text=True,
			check=False,
		)
	except OSError:
		return set()
	if result.returncode != 0:
		return set()
	return set(result.stdout.split())


def remove_empty_dirs(paths: list[pathlib.Path]) -> None:
	"""Drop the record folder and the type folder the export created, if now empty."""
	for path in paths:
		parent = path.parent
		while parent != PACKAGE and parent.exists() and not any(parent.iterdir()):
			parent.rmdir()
			parent = parent.parent


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--write", action="store_true", help="delete the files (default: dry run)")
	parser.add_argument("--quiet", action="store_true", help="only print problems")
	args = parser.parse_args(argv)

	files = find_record_files()
	if not files:
		if not args.quiet:
			print("nothing to clean: the app ships no exported desk records")
		return 0

	kept = tracked(files)
	if kept:
		print(
			"these files are tracked by git, so they are part of the app - "
			"delete them in a commit instead of with this script:",
			file=sys.stderr,
		)
		for path in sorted(kept):
			print(f"  tracked: {path}", file=sys.stderr)
		return 1

	if not args.quiet:
		print(f"{len(files)} exported desk record(s) found:")
		for path in files:
			print(f"  {path.relative_to(APP_ROOT)}")

	if not args.write:
		if not args.quiet:
			print("\ndry run: re-run with --write to delete them")
		return 0

	for path in files:
		path.unlink()
	remove_empty_dirs(files)
	print(f"\ndeleted {len(files)} exported desk record(s); now run 'bench --site <site> migrate'")
	return 0


if __name__ == "__main__":
	sys.exit(main())
