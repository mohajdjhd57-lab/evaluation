#!/usr/bin/env python3
"""Make sure a bench lists this app in ``sites/apps.txt``, one app per line.

Both bench and Frappe read ``sites/apps.txt`` line by line and import every
entry (``frappe.setup_module_map`` calls ``get_module_list(app)`` for each):

    for app in apps:
        importlib.import_module(app + ".modules.txt" ...)

So a file whose last line has **no trailing newline** is a trap::

    $ tail -1 sites/apps.txt          # "naidapa_theme" with no final \n
    $ echo evaluation >> sites/apps.txt
    $ tail -1 sites/apps.txt
    naidapa_themeevaluation           # one ghost app, two lost ones

Every frappe command then dies with ``ModuleNotFoundError: No module named
'naidapa_themeevaluation'``, ``install-app evaluation`` still reports "App
evaluation not in apps.txt", and the real fix is to split the merged line.

This script repairs that state and keeps the file well formed:

    python3 scripts/register_app_in_bench.py --bench ~/frappe-bench           # dry run
    python3 scripts/register_app_in_bench.py --bench ~/frappe-bench --write

Exit codes: 0 = file already correct or repaired, 1 = needs a change but
``--write`` was not given, 2 = cannot be repaired automatically (no
``sites/apps.txt``, or an entry that names no app directory).
"""

from __future__ import annotations

import argparse
import pathlib
import sys

APP_NAME = "evaluation"


def read_apps(path: pathlib.Path) -> list[str]:
    """Non-empty, stripped lines of ``apps.txt``."""
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def known_app_names(bench: pathlib.Path) -> set[str]:
    """Directory names under ``<bench>/apps`` that look like Frappe apps."""
    apps_dir = bench / "apps"
    if not apps_dir.is_dir():
        return set()
    names = set()
    for candidate in sorted(apps_dir.iterdir()):
        if not candidate.is_dir() or "." in candidate.name:
            continue
        if (candidate / candidate.name / "hooks.py").is_file():
            names.add(candidate.name)
    return names


def repair(lines: list[str], app: str = APP_NAME, known: set[str] | None = None) -> tuple[list[str], list[str]]:
    """Return ``(fixed_lines, actions)`` for an ``apps.txt`` content.

    Splits a line that is two known app names run together, drops duplicates and
    blanks, keeps ``frappe`` first, and appends ``app`` when it is missing.
    """
    known = set(known or ())
    actions: list[str] = []
    fixed: list[str] = []

    for line in lines:
        entry = line.strip()
        if not entry:
            actions.append("dropped a blank line")
            continue

        if entry in known or entry == app:
            split = [entry]
        else:
            split = _split_merged(entry, app, known)
            if len(split) > 1:
                actions.append(f"split merged entry {entry!r} into {', '.join(split)}")

        for name in split:
            if name in fixed:
                actions.append(f"dropped duplicate {name!r}")
                continue
            fixed.append(name)

    if app not in fixed:
        fixed.append(app)
        actions.append(f"added {app!r}")

    if "frappe" in fixed and fixed[0] != "frappe":
        fixed.remove("frappe")
        fixed.insert(0, "frappe")
        actions.append("moved 'frappe' to the first line")

    return fixed, actions


def _split_merged(entry: str, app: str, known: set[str]) -> list[str]:
    """Split ``naidapa_themeevaluation`` into its two known app names."""
    if not entry.endswith(app) or entry == app:
        return [entry]
    stem = entry[: -len(app)]
    if stem in known:
        return [stem, app]
    return [entry]


def unresolved_entries(lines: list[str], app: str, known: set[str]) -> list[str]:
    """Entries that name neither this app nor a directory under ``apps/``.

    Writing such a file would "succeed" and leave the bench broken: every
    ``frappe.init`` imports every entry, so an entry with no module is a hard
    failure.  Refuse instead of pretending.
    """
    return [line for line in lines if line != app and line not in known]


def render(lines: list[str]) -> str:
    """File body with exactly one app per line and a trailing newline."""
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", default=".", help="bench root (the directory holding sites/)")
    parser.add_argument("--write", action="store_true", help="apply the repair")
    parser.add_argument("--app", default=APP_NAME, help="app name to ensure")
    args = parser.parse_args(argv)

    bench = pathlib.Path(args.bench).expanduser().resolve()
    path = bench / "sites" / "apps.txt"
    if not path.is_file():
        print(f"error: {path} does not exist - is {bench} a bench?", file=sys.stderr)
        return 2

    known = known_app_names(bench)
    current = read_apps(path)
    lines, actions = repair(current, app=args.app, known=known)
    # checked on the repaired list: a merged line is legitimately unknown until
    # it has been split
    unknown = unresolved_entries(lines, args.app, known)

    if unknown:
        print(
            "error: these entries name no directory under apps/ and would still break every "
            "frappe command:",
            file=sys.stderr,
        )
        for entry in unknown:
            print(f"  {entry!r}", file=sys.stderr)
        print(
            "\nfix them by hand (clone the app, or delete the line), then re-run this script. "
            "Nothing was written.",
            file=sys.stderr,
        )
        return 2

    if not actions:
        print(f"{path}: already correct ({len(lines)} apps, {args.app} present)")
        return 0

    for action in actions:
        print(f"- {action}")
    print()
    print(render(lines), end="")

    if not args.write:
        print("\ndry run: re-run with --write to apply", file=sys.stderr)
        return 1

    backup = path.with_suffix(".txt.bak")
    backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(render(lines), encoding="utf-8")
    print(f"\nupdated {path} (backup: {backup.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
