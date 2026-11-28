#!/usr/bin/env python3
"""Regenerate ``docs/API.md`` from the whitelisted functions in the source.

The doc is generated rather than hand-maintained so the API surface cannot drift:
``tests/offline/test_api_doc.py`` fails when a whitelisted function is missing, and
running this script is the fix.

Usage::

    python3 scripts/api_index.py            # rewrite docs/API.md
    python3 scripts/api_index.py --check    # exit 1 if the file is stale

Exit codes: 0 = up to date (or written), 1 = stale (``--check`` only).
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import sys

APP_ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = APP_ROOT / "evaluation"
TARGET = APP_ROOT / "docs" / "API.md"

HEADER = """# Server API — whitelisted endpoints

Every function below is decorated with ``@frappe.whitelist()`` and is therefore reachable
at ``/api/method/<module>.<function>``. They are the **supported** server surface of the
app: the desk calls most of them with ``frappe.call``, and ``bench --site <site> execute``
runs them for maintenance. Everything else in the package is internal and may change.

Conventions that apply to all of them:

* **Authentication**: session cookie (desk), ``token <api_key>:<api_secret>`` or OAuth
  bearer. No endpoint is ``allow_guest``.
* **Permissions**: each function either starts from a document and calls
  ``doc.check_permission(...)`` / ``frappe.only_for(...)``, or is bound to a DocType whose
  role permissions and unit scoping already applied when the document was loaded. Never
  pass ``ignore_permissions`` from these entry points.
* **Arguments** are keyword arguments; the desk sends them as the ``args`` payload.
* **Errors** are raised as ``frappe.ValidationError`` / ``frappe.PermissionError`` and come
  back as HTTP 417 / 403 with the message in ``_server_messages``.

Generated from the source by ``scripts/api_index.py``; ``tests/offline/test_api_doc.py``
fails if a whitelisted function is missing from this table.
"""


def module_name(path: pathlib.Path) -> str:
	parts = list(path.with_suffix("").relative_to(APP_ROOT).parts)
	if parts[-1] == "__init__":
		parts.pop()
	return ".".join(parts)


def collect() -> dict[str, list[tuple[str, list[str], str]]]:
	found: dict[str, list[tuple[str, list[str], str]]] = collections.defaultdict(list)
	for path in sorted(PACKAGE.rglob("*.py")):
		tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
		for node in ast.walk(tree):
			if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
				continue
			if not any("whitelist" in ast.unparse(decorator) for decorator in node.decorator_list):
				continue
			args = [argument.arg for argument in node.args.args if argument.arg != "self"]
			doc = (ast.get_docstring(node) or "").split("\n")[0].strip() or "—"
			found[module_name(path)].append((node.name, args, doc))
	return found


def render() -> str:
	found = collect()
	lines = [HEADER]
	for module in sorted(found):
		lines.append(f"## `{module}`\n")
		lines.append("| Function | Arguments | Purpose |")
		lines.append("|---|---|---|")
		for name, args, doc in sorted(found[module]):
			arglist = ", ".join(f"`{argument}`" for argument in args) or "—"
			lines.append(f"| `{name}` | {arglist} | {doc} |")
		lines.append("")
	return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--check", action="store_true", help="fail if docs/API.md is stale")
	args = parser.parse_args(argv)

	rendered = render()
	current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
	if args.check:
		if current != rendered:
			print("docs/API.md is stale: run python3 scripts/api_index.py", file=sys.stderr)
			return 1
		print(f"docs/API.md is up to date ({sum(len(v) for v in collect().values())} endpoints)")
		return 0

	TARGET.write_text(rendered, encoding="utf-8")
	print(f"wrote {TARGET.relative_to(APP_ROOT)}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
