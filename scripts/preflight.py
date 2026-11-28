#!/usr/bin/env python3
"""Repository preflight checks for the Evaluation app.

Runs *without* a bench, a database or the ``frappe`` package, so it can be used
in CI and by a developer before ``bench get-app``.  It catches the classes of
mistakes that otherwise only show up at install time:

1. files that are not valid UTF-8 (a Windows-1252 dash in a Python file makes
   the module unimportable and the DocType unusable);
2. modules that do not parse;
3. a controller class whose name does not match its DocType (Frappe resolves
   ``"Enemy Order of Battle"`` to ``EnemyOrderOfBattle``);
4. tree DocTypes whose controller does not inherit ``NestedSet`` (lft/rgt would
   never be maintained, so every tree query returns nothing);
5. Link / Table options that point at a DocType the app does not ship;
6. permission rows for roles the app never creates;
7. dotted paths in ``hooks.py`` / ``scheduler_events`` that do not resolve;
8. ``doctype_js`` / ``doctype_list_js`` files that do not exist;
9. hooks that are registered on ``"*"`` and therefore run for every app.
10. fixtures whose child tables are encoded as JSON strings instead of lists
    (the importer dies with "'str' object does not support item assignment");
11. ``patches.txt`` at the repository root, which makes bench treat the app as
    not-an-app (``is_frappe_app`` globs ``<app>/*/patches.txt``).

Usage::

    python scripts/preflight.py             # full report
    python scripts/preflight.py --quiet     # only failures
    python scripts/preflight.py --json      # machine readable

Exit code is 1 when at least one error is found.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import sys
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "evaluation"
APP = ROOT / APP_NAME

TEXT_SUFFIXES = {".py", ".js", ".json", ".md", ".css", ".html", ".txt", ".csv"}

#: Child tables of core DocTypes this app ships fixtures for.  A fixture must
#: carry them as a list of rows; a JSON string makes frappe's importer iterate
#: characters and die with "'str' object does not support item assignment".
CORE_CHILD_TABLES = {
	"Report": {"filters", "columns", "roles"},
	"Dashboard": {"charts", "cards"},
	"Dashboard Chart": {"y_axis"},
	"Workspace": {
		"links",
		"shortcuts",
		"charts",
		"cards",
		"number_cards",
		"custom_blocks",
		"quick_lists",
		"roles",
	},
	"Module Onboarding": {"steps", "allow_roles"},
	"Notification": {"recipients"},
}

#: DocTypes shipped by Frappe itself that this app is allowed to link to.
CORE_DOCTYPES = {
	"Currency",
	"User",
	"Role",
	"File",
	"Comment",
	"Workflow",
	"Workflow State",
	"Workflow Action Master",
	"Notification",
	"Dashboard",
	"Dashboard Chart",
	"Number Card",
	"Report",
	"Print Format",
	"Email Template",
	"DocType",
	"DocField",
	"Custom Field",
	"Client Script",
	"Server Script",
}

#: roles created by ``evaluation.setup.create_roles``
APP_ROLES = {
	"Evaluation User",
	"Evaluation Manager",
	"Evaluation Commander",
	"Evaluation Intel Officer",
	"Evaluation Ops Officer",
	"Evaluation Fires Officer",
	"Evaluation Logistics Officer",
}

FRAPPE_ROLES = {"Administrator", "Guest", "All", "System Manager", "Desk User"}


@dataclass
class Result:
	errors: list[str] = field(default_factory=list)
	warnings: list[str] = field(default_factory=list)

	def error(self, message: str) -> None:
		self.errors.append(message)

	def warn(self, message: str) -> None:
		self.warnings.append(message)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def rel(path: Path) -> str:
	try:
		return str(Path(path).relative_to(ROOT))
	except ValueError:  # a path outside the repository (used by the tests)
		return str(path)


def iter_text_files():
	for path in sorted(APP.rglob("*")):
		if path.is_file() and path.suffix in TEXT_SUFFIXES:
			yield path


def load_doctypes() -> dict[str, dict]:
	doctypes: dict[str, dict] = {}
	for path in sorted(APP.rglob("*.json")):
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (UnicodeDecodeError, json.JSONDecodeError):
			continue
		if isinstance(data, dict) and data.get("doctype") == "DocType":
			data["_path"] = path
			doctypes[data["name"]] = data
	return doctypes


def python_functions(path: Path) -> set[str]:
	"""Top level function/class names defined in ``path``."""
	tree = ast.parse(path.read_text(encoding="utf-8"))
	names = set()
	for node in tree.body:
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
			names.add(node.name)
		elif isinstance(node, (ast.Assign, ast.AnnAssign)):
			targets = node.targets if isinstance(node, ast.Assign) else [node.target]
			for target in targets:
				if isinstance(target, ast.Name):
					names.add(target.id)
	return names


def module_names(path: Path) -> set[str]:
	"""Every name bound at module level, including aliases such as ``A = B``."""
	tree = ast.parse(path.read_text(encoding="utf-8"))
	names: set[str] = set()
	for node in tree.body:
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
			names.add(node.name)
		elif isinstance(node, ast.Assign):
			for target in node.targets:
				if isinstance(target, ast.Name):
					names.add(target.id)
		elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
			names.add(node.target.id)
	return names


def class_bases(path: Path) -> dict[str, list[str]]:
	"""Map every class in ``path`` to the names of its base classes."""
	tree = ast.parse(path.read_text(encoding="utf-8"))
	bases: dict[str, list[str]] = {}
	for node in ast.walk(tree):
		if not isinstance(node, ast.ClassDef):
			continue
		names = []
		for base in node.bases:
			if isinstance(base, ast.Name):
				names.append(base.id)
			elif isinstance(base, ast.Attribute):
				names.append(base.attr)
		bases[node.name] = names
	return bases


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------
def check_encoding(result: Result) -> None:
	for path in iter_text_files():
		try:
			path.read_bytes().decode("utf-8")
		except UnicodeDecodeError as exc:
			result.error(f"{rel(path)}: not valid UTF-8 ({exc})")


def check_syntax(result: Result) -> None:
	for path in sorted(APP.rglob("*.py")):
		try:
			ast.parse(path.read_text(encoding="utf-8"))
		except (UnicodeDecodeError, SyntaxError) as exc:
			result.error(f"{rel(path)}: does not parse ({exc})")


def check_controllers(result: Result, doctypes: dict[str, dict]) -> None:
	for name, meta in doctypes.items():
		json_path = meta["_path"]
		py_path = json_path.with_suffix(".py")
		if not py_path.exists():
			result.error(f"{rel(json_path)}: no controller file {py_path.name}")
			continue
		try:
			bases = class_bases(py_path)
			names = module_names(py_path)
		except (UnicodeDecodeError, SyntaxError):
			continue  # already reported by check_syntax

		expected = name.replace(" ", "").replace("-", "")
		if expected not in bases and expected not in names:
			result.error(
				f"{rel(py_path)}: expected controller class {expected!r} "
				f"(Frappe derives it from {name!r}); found {sorted(bases) or 'none'}"
			)
			continue

		# the alias may point at a class with a different (still readable) name
		controller = expected
		if controller not in bases:
			controller = next((name for name in bases if name.lower() == expected.lower()), expected)

		if meta.get("is_tree") and "NestedSet" not in bases.get(controller, []):
			result.error(
				f"{rel(py_path)}: {name!r} is a tree DocType but {expected} does not "
				"inherit NestedSet - lft/rgt would never be maintained"
			)


def check_tree_metadata(result: Result, doctypes: dict[str, dict]) -> None:
	"""``lft``/``rgt`` only make sense for a tree DocType that is not a child table."""
	for name, meta in doctypes.items():
		fieldnames = {df.get("fieldname") for df in meta.get("fields", [])}
		has_tree_columns = {"lft", "rgt"} <= fieldnames

		if meta.get("is_tree") and not has_tree_columns:
			result.error(
				f"{name}: is_tree is set but the DocType does not declare lft/rgt - "
				"NestedSet needs both columns"
			)
		if has_tree_columns and not meta.get("is_tree"):
			kind = "child table" if meta.get("istable") else "DocType"
			result.warn(
				f"{name}: {kind} declares lft/rgt but is_tree is not set - the columns are "
				"never maintained and confuse the tree rebuild command"
			)


def check_links(result: Result, doctypes: dict[str, dict]) -> None:
	known = set(doctypes) | CORE_DOCTYPES
	for name, meta in doctypes.items():
		for df in meta.get("fields", []):
			if df.get("fieldtype") not in ("Link", "Table", "Table MultiSelect"):
				continue
			option = df.get("options")
			if not option:
				result.warn(f"{name}.{df.get('fieldname')}: no options for a {df['fieldtype']}")
			elif option not in known:
				result.error(f"{name}.{df.get('fieldname')}: points at unknown DocType {option!r}")
			elif df["fieldtype"] in ("Table", "Table MultiSelect"):
				target = doctypes.get(option)
				if target is not None and not target.get("istable"):
					result.error(
						f"{name}.{df.get('fieldname')}: table target {option!r} is not a child table"
					)
			elif df["fieldtype"] == "Link" and doctypes.get(option, {}).get("istable"):
				# a Link to a child table resolves to a row that has no permissions,
				# no workflow and no autoname of its own - Frappe loads it as a document
				# and fails.  This is how `Evaluation Score Card.army_chief` was broken.
				result.error(
					f"{name}.{df.get('fieldname')}: Link target {option!r} is a child table, "
					"not a document DocType"
				)


#: fields Frappe adds to every document; a layout may reference them without declaring them
FRAMEWORK_FIELDS = {
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"idx",
	"docstatus",
	"parent",
	"parenttype",
	"parentfield",
	"amended_from",
	"lft",
	"rgt",
	"old_parent",
	"_user_tags",
	"_comments",
	"_assign",
	"_liked_by",
}


def check_doctype_links(result: Result, doctypes: dict[str, dict]) -> None:
	"""Every connection on the form must point at a field that exists.

	`links` is Frappe's *Connections* tab: for each entry the desk asks "how many
	<linked doctype> reference this document", filtering by `link_fieldname`. If that
	field is not on the linked DocType, opening the form 500s with
	``Unknown column 'tabTarget.evaluation_unit'`` - which is exactly what happened
	on a real bench. Nothing else in the repository looked at `links` at all.
	"""
	for name, meta in doctypes.items():
		for link in meta.get("links", []):
			linked = link.get("link_doctype")
			fieldname = link.get("link_fieldname")
			if not linked or not fieldname:
				result.error(f"{name}: a connection entry is missing link_doctype/link_fieldname")
				continue
			target = doctypes.get(linked)
			if target is None:
				continue  # an external DocType: check_links reports unknown targets
			fields = {df.get("fieldname"): df for df in target.get("fields", [])}
			spec = fields.get(fieldname)
			if spec is None:
				result.error(
					f"{name} -> {linked}: connection filters on {fieldname!r}, which {linked} does not have"
				)
			elif spec.get("fieldtype") not in ("Link", "Dynamic Link"):
				result.error(
					f"{name} -> {linked}: connection filters on {fieldname!r}, which is a "
					f"{spec.get('fieldtype')}, not a link"
				)
			elif spec.get("options") != name:
				result.warn(
					f"{name} -> {linked}.{fieldname}: link points at {spec.get('options')!r}, not {name!r}"
				)


def check_field_layout(result: Result, doctypes: dict[str, dict]) -> None:
	"""``field_order`` decides what the form renders - a field missing from it never shows.

	A field that exists on the DocType but not in the layout is invisible in the desk,
	so "fully populated" data would still look empty; a layout entry with no field is
	a section break the form cannot draw.
	"""
	for name, meta in doctypes.items():
		order = meta.get("field_order") or []
		if not order:
			continue
		declared = {df.get("fieldname") for df in meta.get("fields", [])}
		ordered = set(order)
		for fieldname in sorted(declared - ordered):
			result.error(f"{name}.{fieldname}: defined but missing from field_order (never rendered)")
		for fieldname in sorted(ordered - declared - FRAMEWORK_FIELDS):
			result.error(f"{name}.{fieldname}: in field_order but the DocType has no such field")


def check_roles(result: Result, doctypes: dict[str, dict]) -> None:
	for name, meta in doctypes.items():
		for perm in meta.get("permissions", []):
			role = perm.get("role")
			if role and role not in APP_ROLES | FRAPPE_ROLES:
				result.error(f"{name}: permission row for unknown role {role!r}")


def resolve_dotted(path: str) -> str | None:
	"""Return None when ``path`` resolves inside the repository, else a reason."""
	parts = path.split(".")
	if not parts or parts[0] != "evaluation":
		return None  # outside this app, cannot check statically
	module_parts = parts[:-1]
	attr = parts[-1]
	module_file = ROOT.joinpath(*module_parts).with_suffix(".py")
	package_init = ROOT.joinpath(*module_parts) / "__init__.py"

	if module_file.exists():
		target = module_file
	elif package_init.exists():
		target = package_init
	else:
		return f"module not found: {'/'.join(module_parts)}.py"

	try:
		names = python_functions(target)
	except (UnicodeDecodeError, SyntaxError):
		return f"module {rel(target)} cannot be parsed"
	if attr not in names:
		return f"{attr!r} is not defined in {rel(target)}"
	return None


def check_hooks(result: Result) -> None:
	hooks_path = APP / "hooks.py"
	source = hooks_path.read_text(encoding="utf-8")
	tree = ast.parse(source)

	# string literals that are only fragments of an f-string are not hook paths
	fstring_parts = {
		id(part)
		for joined in ast.walk(tree)
		if isinstance(joined, ast.JoinedStr)
		for part in ast.walk(joined)
		if isinstance(part, ast.Constant)
	}

	dotted: set[str] = set()
	for node in ast.walk(tree):
		if id(node) in fstring_parts:
			continue
		if isinstance(node, ast.Constant) and isinstance(node.value, str):
			value = node.value.strip()
			if ".bundle." in value:
				continue  # asset, checked below
			if re.fullmatch(r"evaluation(\.[A-Za-z_][A-Za-z0-9_]*)+", value):
				dotted.add(value)

	for path in sorted(dotted):
		problem = resolve_dotted(path)
		if problem:
			result.error(f"hooks.py: {path} -> {problem}")

	# static, checked explicitly because the file names are not dotted paths
	for node in ast.walk(tree):
		if not (isinstance(node, ast.Dict)):
			continue
		keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
		if not {"doctype_js", "doctype_list_js"} & set(keys):
			continue
		for value in node.values:
			if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
				continue
			asset = APP / value.value
			if not asset.exists():
				result.error(f"hooks.py: asset {value.value!r} does not exist")

	# assets referenced by app_include_js / app_include_css must ship with the app
	for match in re.finditer(r'"([A-Za-z0-9_./-]+\.bundle\.(?:js|ts|css|scss|sass|less))"', source):
		asset = match.group(1).split("/")[-1]
		if not list((APP / "public").rglob(asset)):
			result.error(f"hooks.py: bundle asset {match.group(1)!r} not found under evaluation/public")

	# override_doctype_class replaces a DocType controller for the whole site: a typo in the
	# path is an ImportError on the first validation of that DocType, not an import-time error
	override_block = re.search(r"^override_doctype_class\s*=\s*\{(.*?)^\}", source, re.MULTILINE | re.DOTALL)
	for dotted in re.findall(r'"(evaluation\.[\w.]+)"', override_block.group(1) if override_block else ""):
		module_path, _, classname = dotted.rpartition(".")
		target = APP.parent / (module_path.replace(".", "/") + ".py")
		if not target.exists():
			result.error(f"hooks.py: override_doctype_class -> {dotted}: module does not exist")
		elif not re.search(
			rf"^class {re.escape(classname)}\b", target.read_text(encoding="utf-8"), re.MULTILINE
		):
			result.error(f"hooks.py: override_doctype_class -> {dotted}: class not defined")

	# a "*" key (not a comment about one) makes every handler run for every document of
	# every installed app - ERPNext's and HRMS's included
	if re.search(r'^\s*"\*"\s*:', source, re.MULTILINE):
		result.warn(
			'hooks.py: doc_events registers a "*" handler - it runs for every DocType of '
			"every installed app, not just this app's"
		)


def check_locale_files(result: Result) -> None:
	for name in ("ar.csv", "en.csv"):
		path = APP / "translations" / name
		if not path.exists():
			result.warn(f"missing translation catalogue {rel(path)}")
			continue
		for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
			if not line.strip() or line.startswith("#"):
				continue
			if "," not in line:
				result.error(f"{rel(path)}:{lineno}: expected 'source,translation'")


def _query_report_specs() -> list[dict]:
	"""Read ``REPORT_SPECS`` without importing frappe (it is a literal list)."""
	source = (APP / "report_builder.py").read_text(encoding="utf-8")
	for node in ast.parse(source).body:
		if isinstance(node, ast.Assign) and any(
			getattr(target, "id", None) == "REPORT_SPECS" for target in node.targets
		):
			try:
				return ast.literal_eval(node.value)
			except ValueError:  # pragma: no cover - defensive
				return []
	return []


QUERY_REPORT_STANDARD_FIELDS = {
	"name",
	"docstatus",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"idx",
	"parent",
	"parenttype",
	"parentfield",
}


def check_fixture_shapes(result: Result, doctypes: dict[str, dict], app_root: Path | None = None) -> None:
	"""Shipped fixtures must encode child tables as lists, not JSON strings.

	``import_file`` builds the document with ``doc.update(row)``; for a Table
	field Frappe calls ``extend``/``append`` on the value, so a string is walked
	character by character and the install dies with
	``TypeError: 'str' object does not support item assignment``.  This is a
	silent data-shape mistake that only ever appears during ``install-app``.
	"""
	root = app_root or APP
	for path in sorted(root.rglob("*.json")):
		if "doctype" in path.parts:
			continue  # DocType definitions have their own checks
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (UnicodeDecodeError, json.JSONDecodeError):
			continue  # check_encoding / check_syntax report these
		if not isinstance(data, dict):
			continue
		doctype = data.get("doctype")
		if not doctype or doctype == "DocType":
			continue

		if doctype in doctypes:
			tables = {
				field["fieldname"]
				for field in doctypes[doctype].get("fields", [])
				if field.get("fieldtype") in ("Table", "TableMultiSelect")
			}
		else:
			tables = CORE_CHILD_TABLES.get(doctype, set())
		if not tables:
			continue

		for fieldname in sorted(tables):
			if fieldname not in data:
				continue
			value = data[fieldname]
			if not isinstance(value, list):
				result.error(
					f"{rel(path)}: {fieldname} is a child table of {doctype} but is a "
					f"{type(value).__name__}, not a list - the importer fails with "
					"'str' object does not support item assignment"
				)
			elif any(not isinstance(row, dict) for row in value):
				result.error(f"{rel(path)}: {fieldname} rows must be objects")


def check_report_queries(result: Result, doctypes: dict[str, dict]) -> None:
	"""Every column and placeholder of a query report must exist."""
	fields = {
		name: {df.get("fieldname") for df in meta.get("fields", []) if df.get("fieldname")}
		| QUERY_REPORT_STANDARD_FIELDS
		for name, meta in doctypes.items()
	}

	for spec in _query_report_specs():
		label = spec.get("report_name", "?")
		query = spec.get("query") or ""

		ref_doctype = spec.get("ref_doctype")
		if ref_doctype and ref_doctype not in doctypes:
			result.error(f"report {label!r}: ref_doctype {ref_doctype!r} does not exist")

		if spec.get("report_type") == "Script Report":
			_check_script_report(result, spec)
			continue

		alias = {
			match.group(2): match.group(1)
			for match in re.finditer(r"`tab([^`]+)`\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*)", query)
		}
		for match in re.finditer(r"`?([A-Za-z_][A-Za-z0-9_]*)`?\.`?([A-Za-z_][A-Za-z0-9_]*)`?", query):
			table_alias, column = match.groups()
			table = alias.get(table_alias)
			if not table:
				continue
			if table not in fields:
				result.error(f"report {label!r}: table {table!r} does not exist")
			elif column not in fields[table]:
				result.error(f"report {label!r}: column {table}.{column} does not exist")

		placeholders = set(re.findall(r"%\((\w+)\)s", query))
		declared = {flt.get("fieldname") for flt in spec.get("filters", [])}
		for missing in placeholders - declared:
			result.error(f"report {label!r}: placeholder %({missing})s has no filter")
		for unused in declared - placeholders:
			result.warn(f"report {label!r}: filter {unused!r} is not used in the query")


def _check_script_report(result: Result, spec: dict) -> None:
	"""A Script Report consumes its filters in Python, not in SQL.

	The check is therefore about the *module*: it must exist (Frappe resolves it from the
	record's ``module``) and it must mention every declared filter, or the filter is a
	control the user can move that changes nothing.
	"""
	label = spec.get("report_name", "?")
	module_folder = (spec.get("module") or "").lower().replace(" ", "_")
	snake = label.lower().replace(" ", "_")
	script = APP / module_folder / "report" / snake / f"{snake}.py"
	if not script.exists():
		result.error(f"report {label!r}: no script at {rel(script)}")
		return

	source = script.read_text(encoding="utf-8")
	if "def execute(" not in source:
		result.error(f"report {label!r}: {rel(script)} defines no execute()")
	for flt in spec.get("filters", []):
		fieldname = flt.get("fieldname")
		if fieldname and fieldname not in source:
			result.warn(f"report {label!r}: filter {fieldname!r} is never read by {rel(script)}")


#: fields Frappe adds to every DocType table (they never appear in the JSON)
BASE_FIELDS = {
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
	"idx",
	"parent",
	"parenttype",
	"parentfield",
	"amended_from",
	"doctype",
	"workflow_state",
	"_user_tags",
	"_comments",
	"_assign",
	"_liked_by",
	"lft",
	"rgt",
	"old_parent",
}

#: Document methods/properties that look like field access when scanned naively
DOCUMENT_MEMBERS = {
	"flags",
	"meta",
	"_meta",
	"fields",
	"get",
	"set",
	"db_set",
	"append",
	"extend",
	"save",
	"insert",
	"submit",
	"cancel",
	"delete",
	"reload",
	"run_method",
	"get_doc",
	"check_permission",
	"has_permission",
	"notify_update",
	"get_title",
	"set_title_field",
	"is_new",
	"load_doc",
	"get_parent",
	"parent_doc",
	"changed",
	"get_formatted",
	"set_new_name",
	"add_child",
	"is_dirty",
	"document_type",
	"as_dict",
	"get_valid_dict",
	"get_doc_before_save",
	"get_full_name",
	"add_comment",
	"add_seen",
	"add_viewed",
	"has_value_changed",
	"get",
	"_action",
	"_original_values",
	"db_insert",
	"update",
	"validate",
	"before_validate",
	"on_update",
	"after_insert",
	"on_submit",
	"on_cancel",
	"on_trash",
	"before_save",
	"after_save",
	"before_insert",
	"after_delete",
	"name",
}


def _mixin_members() -> set[str]:
	"""Methods/properties provided by the shared mixins (inherited, not declared)."""
	path = APP / "evaluation" / "mixins.py"
	if not path.exists():
		return set()
	try:
		tree = ast.parse(path.read_text(encoding="utf-8"))
	except (UnicodeDecodeError, SyntaxError):
		return set()
	members: set[str] = set()
	for node in ast.walk(tree):
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
			members.add(node.name)
		elif isinstance(node, ast.Assign):
			for target in node.targets:
				if isinstance(target, ast.Name):
					members.add(target.id)
	return members


def _js_field_references(source: str) -> set[str]:
	"""``frm.doc.x``, ``frm.set_value("x", ...)``, ``frm.set_df_property("x", ...)``."""
	found = set(re.findall(r"\b(?:frm|cur_frm)\.doc\.([A-Za-z_][A-Za-z0-9_]*)", source))
	found |= set(re.findall(r"\bset_value\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']", source))
	found |= set(re.findall(r"\bset_df_property\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']", source))
	return found


MIXIN_MEMBERS = _mixin_members()


def check_field_references(result: Result, doctypes: dict[str, dict]) -> None:
	"""Cross-check every field the code touches against the DocType schema.

	This is the contract that breaks silently in the other direction: Frappe
	accepts ``doc.some_missing_field = x`` (the value is simply dropped) and only
	fails much later, usually in a scheduled job nobody is watching.
	"""
	# ------------------------------------------------------------------ python
	for name, meta in doctypes.items():
		json_path = meta["_path"]
		py_path = json_path.with_suffix(".py")
		if not py_path.exists():
			continue
		try:
			source = py_path.read_text(encoding="utf-8")
			tree = ast.parse(source)
		except (UnicodeDecodeError, SyntaxError):
			continue  # reported by check_syntax

		fields = {df.get("fieldname") for df in meta.get("fields", [])} | BASE_FIELDS
		inherited = DOCUMENT_MEMBERS | MIXIN_MEMBERS
		local: set[str] = set()
		for node in ast.walk(tree):
			if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
				local.add(node.name)
				local |= {arg.arg for arg in node.args.args + node.args.kwonlyargs}
			elif isinstance(node, ast.ClassDef):
				local.add(node.name)
			elif isinstance(node, ast.Assign):
				for target in node.targets:
					if isinstance(target, ast.Name):
						local.add(target.id)

		for node in ast.walk(tree):
			if not isinstance(node, ast.Attribute):
				continue
			if not isinstance(node.value, ast.Name) or node.value.id not in ("self", "doc"):
				continue
			field = node.attr
			if field in fields or field in local or field in inherited:
				continue
			if field.startswith("__"):
				continue
			result.error(
				f"{rel(py_path)}:{node.lineno}: field {name}.{field} is not declared in the DocType JSON"
			)

		# doc.get("x") / doc.set("x", ...) / doc.db_set("x", ...) / self.append("x", ...)
		for pattern in (
			r"\b(?:self|doc)\.get\(\s*[\"']([a-z_][a-z0-9_]*)[\"']",
			r"\b(?:self|doc)\.set\(\s*[\"']([a-z_][a-z0-9_]*)[\"']",
			r"\b(?:self|doc)\.db_set\(\s*[\"']([a-z_][a-z0-9_]*)[\"']",
			r"\bself\.append\(\s*[\"']([a-z_][a-z0-9_]*)[\"']",
		):
			for match in re.finditer(pattern, source):
				field = match.group(1)
				if field not in fields:
					line = source[: match.start()].count("\n") + 1
					result.error(f"{rel(py_path)}:{line}: field {name}.{field} is used but not declared")

	# ---------------------------------------------------------------------- js
	hooks_path = APP / "hooks.py"
	if not hooks_path.exists():
		return
	hooks_source = hooks_path.read_text(encoding="utf-8")
	for doctype_js, doctype_list_js in (("doctype_js", "doctype_list_js"),):
		match = re.search(rf"{doctype_js}\s*=\s*{{(.*?)}}", hooks_source, re.DOTALL)
		if not match:
			continue
		for doctype, asset in re.findall(r'["\']([^"\']+)["\']\s*:\s*["\']([^"\']+)["\']', match.group(1)):
			path = APP / asset
			if not path.exists():
				result.error(f"hooks.py: asset {asset!r} does not exist")
				continue
			meta = doctypes.get(doctype)
			if meta is None:
				result.error(f"hooks.py: {doctype_js} refers to unknown DocType {doctype!r}")
				continue
			fields = {df.get("fieldname") for df in meta.get("fields", [])} | BASE_FIELDS
			source = path.read_text(encoding="utf-8")
			for field in _js_field_references(source):
				if field not in fields:
					result.error(f"{rel(path)}: field {doctype}.{field} is not declared")


def scrub(name: str) -> str:
	"""Frappe's folder scrubbing: lower case, non alphanumerics to underscores."""
	return re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")


def check_record_folders(result: Result) -> None:
	"""``<module>/<type>/<scrubbed name>/<scrubbed name>.json`` is the layout Frappe exports."""
	types = (
		"dashboard",
		"dashboard_chart",
		"number_card",
		"report",
		"print_format",
		"notification",
		"workspace",
		"module_onboarding",
		"onboarding_step",
	)
	for path in sorted(APP.rglob("*.json")):
		if not any(part in types for part in path.parts):
			continue
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (UnicodeDecodeError, json.JSONDecodeError):
			continue
		if not isinstance(data, dict) or not data.get("name"):
			continue
		expected = scrub(data["name"])
		if path.parent.name != expected or path.stem != expected:
			result.warn(f"{rel(path)}: expected folder and file name {expected!r} (record {data['name']!r})")


def check_patches(result: Result, root: Path | None = None) -> None:
	"""``evaluation/patches.txt`` must exist and every entry must be callable.

	The file has to live *inside* the package, not at the repository root:
	``bench.utils.is_frappe_app()`` globs ``<app>/*/patches.txt`` (one level
	deep) to decide what counts as an app, so a root-level ``patches.txt``
	makes ``bench get-app`` clone the app but drop it from ``sites/apps.txt``.
	Frappe reads the patches from ``<app>/<app>/patches.txt`` anyway.
	"""
	root = root or ROOT
	path = root / APP_NAME / "patches.txt"

	stray = root / "patches.txt"
	if stray.exists():
		result.error(
			"patches.txt is at the repository root; it must live in "
			f"{APP_NAME}/patches.txt, otherwise bench does not recognise the app"
		)
	if not path.exists():
		result.error(f"{APP_NAME}/patches.txt is missing; bench will not recognise the app")
		return
	for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
		line = line.split("#", 1)[0].strip()
		if not line:
			continue
		for dotted in (part.strip() for part in line.split(",") if part.strip()):
			# a patch entry points at a *module* (Frappe calls its execute()),
			# not at an attribute
			module_file = ROOT.joinpath(*dotted.split(".")).with_suffix(".py")
			if not module_file.exists():
				result.error(f"{APP_NAME}/patches.txt:{lineno}: module {dotted} does not exist")
				continue
			try:
				names = python_functions(module_file)
			except (UnicodeDecodeError, SyntaxError):
				result.error(f"{APP_NAME}/patches.txt:{lineno}: {dotted} cannot be parsed")
				continue
			if "execute" not in names:
				result.error(f"{APP_NAME}/patches.txt:{lineno}: {dotted} has no execute()")


def check_seed_data(result: Result, doctypes: dict[str, dict]) -> None:
	"""Every row of ``setup_data.BOOTSTRAP_DOCS`` must fit its DocType."""
	path = APP / "setup_data.py"
	if not path.exists():
		result.error("evaluation/setup_data.py is missing")
		return

	try:
		spec = importlib.util.spec_from_file_location("evaluation_setup_data", path)
		module = importlib.util.module_from_spec(spec)
		sys.modules[spec.name] = module
		spec.loader.exec_module(module)
	except Exception as exc:  # noqa: BLE001 - a data module must stay importable
		result.error(f"setup_data.py cannot be imported: {exc}")
		return

	for doctype, rows in getattr(module, "BOOTSTRAP_DOCS", {}).items():
		meta = doctypes.get(doctype)
		if meta is None:
			result.error(f"seed data: DocType {doctype!r} does not exist")
			continue
		fields = {df.get("fieldname") for df in meta.get("fields", [])} | {"name"}
		for row in rows:
			for key in row:
				if key not in fields:
					result.error(f"seed data: {doctype}.{key} does not exist")
					break

	roles = {row[0] for row in getattr(module, "DEFAULT_ROLES", [])}
	for workflow in getattr(module, "WORKFLOWS", []):
		for state in workflow.get("states", []):
			allow_edit = state.get("allow_edit")
			if allow_edit and allow_edit not in roles:
				result.error(
					f"workflow {workflow.get('workflow_name')!r}: state "
					f"{state.get('state')!r} allows an unknown role {allow_edit!r}"
				)


def check_custom_fields(result: Result, doctypes: dict[str, dict], app_root: Path | None = None) -> None:
	"""A Custom Field must not re-declare a field its DocType already ships.

	``Custom Field.validate()`` refuses a field name that exists on the target DocType
	("A field with the name entity_extraction_done already exists in Daily Activities"),
	and during ``install-app`` that throw arrives *after* the DocTypes are synced, so the
	app ends up half installed.  ``CUSTOM_FIELDS`` is a literal list, so it can be read
	without importing ``setup.py`` (which needs frappe).
	"""
	path = (app_root or APP) / "setup.py"
	if not path.exists():
		return

	tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
	specs = None
	for node in tree.body:
		if isinstance(node, ast.Assign) and any(
			getattr(target, "id", None) == "CUSTOM_FIELDS" for target in node.targets
		):
			try:
				specs = ast.literal_eval(node.value)
			except ValueError:
				result.warn("setup.py: CUSTOM_FIELDS is not a literal list; skipped")
				return
			break
	if specs is None:
		result.warn("setup.py: no CUSTOM_FIELDS list found")
		return

	for spec in specs:
		for key in ("dt", "fieldname", "fieldtype", "label"):
			if key not in spec:
				result.error(f"custom field spec is missing {key!r}: {spec}")
		doctype, fieldname = spec.get("dt"), spec.get("fieldname")
		meta = doctypes.get(doctype)
		if meta is None:
			continue  # DocType owned by another app: its schema is unknown here
		if fieldname in {df.get("fieldname") for df in meta.get("fields", [])}:
			result.error(f"custom field {doctype}.{fieldname} duplicates a field of that DocType")


def check_modules(result: Result) -> None:
	"""Every module in ``modules.txt`` needs a package folder (and vice versa)."""
	listing = APP / "modules.txt"
	if not listing.exists():
		result.error("evaluation/modules.txt is missing")
		return

	declared = [line.strip() for line in listing.read_text(encoding="utf-8").splitlines() if line.strip()]
	folder_for = {module: APP / module.lower().replace(" ", "_") for module in declared}

	for module, folder in folder_for.items():
		if not folder.exists():
			result.error(f"modules.txt: module {module!r} has no folder {rel(folder)}")
		elif not (folder / "__init__.py").exists():
			result.error(f"modules.txt: module folder {rel(folder)} has no __init__.py")

	known = set(folder_for.values())
	for path in sorted(APP.iterdir()):
		if not path.is_dir() or not (path / "doctype").exists():
			continue
		if path not in known:
			result.warn(f"{rel(path)}: holds DocTypes but is not listed in modules.txt")


def check_module_folders(result: Result) -> None:
	"""Standard records must live under ``<module>/<doctype folder>/<name>.json``."""
	folder_for = {
		"Dashboard": "dashboard",
		"Dashboard Chart": "dashboard_chart",
		"Number Card": "number_card",
		"Report": "report",
		"Notification": "notification",
	}
	for path in sorted(APP.rglob("*.json")):
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (UnicodeDecodeError, json.JSONDecodeError):
			continue
		if not isinstance(data, dict):
			continue
		doctype = data.get("doctype")
		if doctype == "DocType" or doctype not in folder_for:
			continue
		module = (data.get("module") or "").strip()
		if not module:
			continue
		expected = APP / module.lower().replace(" ", "_") / folder_for[doctype] / path.parent.name
		if path.parent != expected:
			result.warn(
				f"{rel(path)}: standard {doctype} for module {module!r} is expected under {rel(expected)}"
			)


# ---------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------
def main() -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--quiet", action="store_true", help="only print failures")
	parser.add_argument("--json", action="store_true", help="machine readable output")
	args = parser.parse_args()

	result = Result()
	doctypes = load_doctypes()

	check_encoding(result)
	check_syntax(result)
	check_controllers(result, doctypes)
	check_links(result, doctypes)
	check_doctype_links(result, doctypes)
	check_field_layout(result, doctypes)
	check_tree_metadata(result, doctypes)
	check_roles(result, doctypes)
	check_hooks(result)
	check_locale_files(result)
	check_report_queries(result, doctypes)
	check_fixture_shapes(result, doctypes)
	check_field_references(result, doctypes)
	check_seed_data(result, doctypes)
	check_custom_fields(result, doctypes)
	check_record_folders(result)
	check_patches(result)
	check_modules(result)
	check_module_folders(result)

	if args.json:
		print(
			json.dumps(
				{
					"doctypes": len(doctypes),
					"errors": result.errors,
					"warnings": result.warnings,
				},
				indent=2,
			)
		)
		return 1 if result.errors else 0

	grouped: dict[str, list[str]] = defaultdict(list)
	for message in result.errors:
		grouped["ERROR"].append(message)
	for message in result.warnings:
		grouped["WARN"].append(message)

	if not args.quiet:
		print(
			f"Evaluation preflight - {len(doctypes)} DocTypes, {len(result.errors)} errors, "
			f"{len(result.warnings)} warnings\n"
		)

	for level in ("ERROR", "WARN"):
		for message in grouped[level]:
			print(f"{level:5} {message}")

	if result.errors:
		print(f"\n{len(result.errors)} error(s) must be fixed before installing.")
		return 1

	if not args.quiet:
		print("All preflight checks passed.")
	return 0


if __name__ == "__main__":
	sys.exit(main())
