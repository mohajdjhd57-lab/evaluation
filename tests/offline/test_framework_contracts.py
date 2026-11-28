# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Contracts with the framework that the framework itself will not report offline.

Two classes of bug reached the bench because nothing checked them here:

* a Custom Field whose ``fieldname`` already ships in the DocType it targets -
  ``Custom Field.validate()`` throws and takes ``install-app`` and ``migrate`` down;
* ``super().<lifecycle hook>()`` where no base class defines that hook -
  ``Document`` in v15 defines none of them, so the call raises ``AttributeError``
  on the first save or delete that reaches it.

Both are decidable from the source, so they are decided here.
"""

from __future__ import annotations

import ast
import json
import pathlib
import sys
import types
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKAGE = APP_ROOT / "evaluation"

#: v15 defines *no* lifecycle hook on ``Document``; ``NestedSet`` defines exactly these.
FRAMEWORK_HOOK_PROVIDERS = {
	"Document": set(),
	"NestedSet": {"after_insert", "on_trash", "on_update"},
	"TransactionBase": set(),
	"BaseDocument": set(),
}

LIFECYCLE_HOOKS = {
	"before_insert",
	"autoname",
	"before_validate",
	"validate",
	"before_save",
	"before_submit",
	"on_submit",
	"before_cancel",
	"on_cancel",
	"before_update_after_submit",
	"on_update_after_submit",
	"on_update",
	"after_insert",
	"on_trash",
	"after_delete",
	"before_rename",
	"after_rename",
	"on_change",
}


def controller_files() -> list[pathlib.Path]:
	return sorted(PACKAGE.rglob("doctype/*/*.py")) + sorted(PACKAGE.rglob("mixins.py"))


def base_name(node: ast.expr) -> str | None:
	if isinstance(node, ast.Name):
		return node.id
	if isinstance(node, ast.Attribute):
		return node.attr
	return None


def collect_classes() -> dict[str, tuple[set[str], set[str], int]]:
	"""name -> (base names, method names, line of definition)."""
	found: dict[str, tuple[set[str], set[str], int]] = {}
	for path in controller_files():
		tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
		for node in ast.walk(tree):
			if not isinstance(node, ast.ClassDef):
				continue
			bases = {b for b in (base_name(base) for base in node.bases) if b}
			methods = {
				child.name
				for child in node.body
				if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
			}
			found[node.name] = (bases, methods, node.lineno)
	return found


def super_calls(tree: ast.ClassDef) -> list[tuple[str, int]]:
	"""Every ``super().<hook>()`` inside *tree*, with the hook name and line."""
	calls = []
	for node in ast.walk(tree):
		if not isinstance(node, ast.Call):
			continue
		func = node.func
		if not isinstance(func, ast.Attribute) or func.attr not in LIFECYCLE_HOOKS:
			continue
		inner = func.value
		if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "super":
			calls.append((func.attr, node.lineno))
	return calls


class TestSuperHookContract(unittest.TestCase):
	"""A hook may only be delegated to a base class that actually defines it."""

	@classmethod
	def setUpClass(cls):
		cls.classes = collect_classes()

	def providers(self, base: str, hook: str, seen: frozenset = frozenset()) -> bool | None:
		"""True/False, or None when the base is outside the scanned sources."""
		if base in seen:
			return False
		if base in FRAMEWORK_HOOK_PROVIDERS:
			return hook in FRAMEWORK_HOOK_PROVIDERS[base]
		if base not in self.classes:
			return None
		bases, methods, _ = self.classes[base]
		if hook in methods:
			return True
		results = [self.providers(b, hook, seen | {base}) for b in bases]
		if any(r is True for r in results):
			return True
		if any(r is None for r in results):
			return None
		return False

	def test_delegated_hooks_exist(self):
		problems = []
		for path in controller_files():
			tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
			for node in ast.walk(tree):
				if not isinstance(node, ast.ClassDef):
					continue
				for hook, line in super_calls(node):
					verdicts = [self.providers(base, hook) for base in self.classes[node.name][0]]
					if not verdicts or any(v is None for v in verdicts):
						continue  # base outside these sources: cannot prove either way
					if not any(verdicts):
						problems.append(
							f"{path.relative_to(APP_ROOT)}:{line}: {node.name} calls "
							f"super().{hook}() but no base class defines {hook}()"
						)
		self.assertEqual(problems, [], "\n".join(problems))

	def test_document_is_known_to_define_no_hooks(self):
		"""The assumption above is a fact about v15, not a convenience."""
		self.assertEqual(FRAMEWORK_HOOK_PROVIDERS["Document"], set())

	def test_every_controller_class_is_reachable(self):
		self.assertIn("MasterRecord", self.classes)
		self.assertTrue(any(name.endswith("Target") for name in self.classes))


class TestCustomFieldContract(unittest.TestCase):
	"""A Custom Field must not re-declare a field the DocType already ships."""

	@classmethod
	def setUpClass(cls):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		from evaluation.setup import CUSTOM_FIELDS

		cls.custom_fields = CUSTOM_FIELDS
		cls.shipped: dict[str, set[str]] = {}
		for path in PACKAGE.rglob("doctype/*/*.json"):
			try:
				doc = json.loads(path.read_text(encoding="utf-8"))
			except json.JSONDecodeError:  # pragma: no cover - preflight reports these
				continue
			if isinstance(doc, dict) and doc.get("doctype") == "DocType":
				cls.shipped[doc["name"]] = {f["fieldname"] for f in doc.get("fields", [])}

	def test_no_custom_field_duplicates_a_shipped_field(self):
		collisions = [
			f"{spec['dt']}.{spec['fieldname']}"
			for spec in self.custom_fields
			if spec["fieldname"] in self.shipped.get(spec["dt"], set())
		]
		self.assertEqual(collisions, [], "these Custom Fields duplicate a DocType field")

	def test_custom_fields_target_doctypes_the_app_does_not_own(self):
		owned = [
			f"{spec['dt']}.{spec['fieldname']}" for spec in self.custom_fields if spec["dt"] in self.shipped
		]
		self.assertEqual(owned, [], "fields of our own DocTypes belong in the DocType JSON")

	def test_every_spec_has_the_keys_a_custom_field_needs(self):
		for spec in self.custom_fields:
			for key in ("dt", "fieldname", "fieldtype", "label"):
				self.assertIn(key, spec, spec)


class TestHookTargets(unittest.TestCase):
	"""Every dotted path in ``hooks.py`` must resolve to a callable of this app.

	Deleting a helper that a hook names is a runtime failure on the first document of
	that DocType, not an import error - so it is checked here instead.
	"""

	@classmethod
	def setUpClass(cls):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		from evaluation import hooks

		cls.hooks = hooks

	def local_paths(self):
		"""Every dotted path in hooks that points into this app."""
		found = []

		def walk(value, origin):
			if isinstance(value, str):
				if value.startswith("evaluation."):
					found.append((origin, value))
			elif isinstance(value, dict):
				for key, item in value.items():
					walk(item, f"{origin}[{key!r}]")
			elif isinstance(value, (list, tuple)):
				for item in value:
					walk(item, origin)

		for name in (
			"has_permission",
			"permission_query_conditions",
			"doc_events",
			"scheduler_events",
			"after_install",
			"after_migrate",
			"before_uninstall",
			"boot_session",
			"on_session_creation",
		):
			walk(getattr(self.hooks, name, None), name)
		return found

	def test_every_hook_path_resolves(self):
		missing = []
		for origin, path in self.local_paths():
			module_path, _, attribute = path.rpartition(".")
			try:
				module = __import__(module_path, fromlist=["_"])
				target = getattr(module, attribute)
			except (ImportError, AttributeError) as exc:
				missing.append(f"{origin}: {path} ({exc})")
				continue
			if not callable(target):
				missing.append(f"{origin}: {path} is not callable")
		self.assertEqual(missing, [], "\n".join(missing))

	def test_there_are_hooks_to_check(self):
		self.assertGreater(len(self.local_paths()), 20)


class TestStandardRecordAdoption(unittest.TestCase):
	"""A record exported as standard by an older install must be adoptable, not fatal.

	The bench run of 2026-11-28 died at ``create_reports`` with *"Cannot edit a standard
	report"*: `Report.validate` refuses **any** save while the stored `is_standard` is
	``Yes``, so the flag has to be cleared with a direct write before the save.
	"""

	def setUp(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		self.frappe = frappe
		self.order = []
		self._columns = dict(frappe.db.columns)
		self._values = dict(frappe.db.values)
		self._set_value = frappe.db.set_value
		self._get_doc = frappe.get_doc
		self._get_meta = frappe.get_meta
		frappe.db.set_value = self._record_set_value

	def tearDown(self):
		self.frappe.db.columns = self._columns
		self.frappe.db.values = self._values
		self.frappe.db.set_value = self._set_value
		self.frappe.get_doc = self._get_doc
		self.frappe.get_meta = self._get_meta

	def _record_set_value(self, doctype, name, field, value=None, **kwargs):
		self.order.append(("set_value", field, value))

	def _fake_doc(self, doctype, name):
		order = self.order

		class FakeDoc:
			flags = types.SimpleNamespace()

			def update(self, values):
				order.append(("update", None, None))

			def save(self, **kwargs):
				order.append(("save", None, None))

			def insert(self, **kwargs):
				order.append(("insert", None, None))

		return FakeDoc()

	def _setup(self, doctype, fieldtype, stored):
		self.frappe.db.columns[doctype] = {"is_standard"}
		self.frappe.db.values[(doctype, name_of(doctype), "is_standard")] = stored
		self.frappe.get_meta = fake_meta(doctype, fieldtype)
		self.frappe.get_doc = self._fake_doc
		# exists() has to say yes, otherwise the writer takes the insert path
		self.frappe.db.exists = lambda doctype, name, **kwargs: name

	def test_a_standard_report_is_adopted_with_the_select_value(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Report", "Select", "Yes")
		result = save_standard_doc("Report", name_of("Report"), {"is_standard": "No"})
		self.assertEqual(result, "updated")
		self.assertEqual(self.order[0][:2], ("set_value", "is_standard"))
		self.assertEqual(self.order[0][2], "No")
		self.assertLess(
			self.order.index(("set_value", "is_standard", "No")),
			self.order.index(("save", None, None)),
			"the flag must be cleared before save(), validate() blocks the save otherwise",
		)

	def test_a_standard_chart_is_adopted_with_the_check_value(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Dashboard Chart", "Check", 1)
		save_standard_doc("Dashboard Chart", name_of("Dashboard Chart"), {"is_standard": 0})
		self.assertEqual(self.order[0][2], 0)

	def test_a_non_standard_record_is_left_alone(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Report", "Select", "No")
		save_standard_doc("Report", name_of("Report"), {"is_standard": "No"})
		self.assertEqual([row for row in self.order if row[0] == "set_value"], [])

	def test_a_doctype_without_the_flag_is_left_alone(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Workspace", "Check", 1)
		self.frappe.db.columns.pop("Workspace", None)
		save_standard_doc("Workspace", name_of("Workspace"), {"name": "x"})
		self.assertEqual([row for row in self.order if row[0] == "set_value"], [])

	def test_the_metadata_value_type_is_used_when_known(self):
		from evaluation.desk_writer import _standard_value

		self.assertEqual(_standard_value("Report", "Yes"), "No")
		self.assertEqual(_standard_value("Dashboard Chart", 1), 0)


def name_of(doctype: str) -> str:
	return f"{doctype} Probe"


def fake_meta(doctype: str, fieldtype: str):
	field = types.SimpleNamespace(fieldname="is_standard", fieldtype=fieldtype)
	meta = types.SimpleNamespace(fields=[field], has_field=lambda name: name == "is_standard")
	meta.get_field = lambda name: field if name == "is_standard" else None
	return lambda name: meta if name == doctype else types.SimpleNamespace(get_field=lambda _n: None)


class TestSetOnlyOnceFields(unittest.TestCase):
	"""``Dashboard Chart.chart_type`` is set-only-once, and an old record has no value at all.

	The bench run of 2026-11-28 died on exactly that: ``CannotChangeConstantError: Value
	cannot be changed for Chart Type`` while adopting ``Pending Reviews Count``, whose stored
	``chart_type`` was empty because the fixture that created it never had the field.
	"""

	def setUp(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		self.frappe = frappe
		self.order = []
		self.saved = {}
		self._get_doc = frappe.get_doc
		self._get_meta = frappe.get_meta
		self._set_value = frappe.db.set_value
		self._values = dict(frappe.db.values)
		frappe.db.set_value = self._record_set_value

	def tearDown(self):
		self.frappe.get_doc = self._get_doc
		self.frappe.get_meta = self._get_meta
		self.frappe.db.set_value = self._set_value
		self.frappe.db.values = self._values

	def _record_set_value(self, doctype, name, field, value=None, **kwargs):
		self.order.append((field, value))

	def _setup(self, stored):
		frappe = self.frappe
		fields = [
			types.SimpleNamespace(fieldname="chart_type", fieldtype="Select", set_only_once=1),
			types.SimpleNamespace(fieldname="document_type", fieldtype="Link", set_only_once=1),
			types.SimpleNamespace(fieldname="type", fieldtype="Select", set_only_once=0),
		]
		meta = types.SimpleNamespace(
			fields=fields,
			get_set_only_once_fields=lambda: [f for f in fields if f.set_only_once],
			get_field=lambda name: next((f for f in fields if f.fieldname == name), None),
		)
		frappe.get_meta = lambda doctype: meta
		frappe.db.values = {
			("Dashboard Chart", "Pending Reviews Count", "chart_type"): stored,
			("Dashboard Chart", "Pending Reviews Count", "document_type"): "Data Review Queue",
		}
		frappe.db.exists = lambda doctype, name, **kwargs: name
		frappe.get_doc = self._fake_doc

	def _fake_doc(self, doctype, name):
		saved = self.saved

		class FakeDoc:
			flags = types.SimpleNamespace()

			def update(self, values):
				saved.update(values)

			def save(self, **kwargs):
				saved["_saved"] = True

		return FakeDoc()

	def test_an_empty_immutable_field_is_filled(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup(None)
		save_standard_doc(
			"Dashboard Chart",
			"Pending Reviews Count",
			{"chart_type": "Group By", "document_type": "Data Review Queue", "type": "Donut"},
		)
		self.assertIn(("chart_type", "Group By"), self.order)
		self.assertNotIn("chart_type", self.saved)
		self.assertNotIn("document_type", self.saved)
		self.assertEqual(self.saved["type"], "Donut")
		self.assertTrue(self.saved["_saved"])

	def test_an_unchanged_immutable_field_is_not_written(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Group By")
		save_standard_doc("Dashboard Chart", "Pending Reviews Count", {"chart_type": "Group By"})
		self.assertEqual(self.order, [])

	def test_a_conflicting_immutable_field_raises_with_both_values(self):
		from evaluation.desk_writer import save_standard_doc

		self._setup("Percentage")
		with self.assertRaises(Exception) as caught:
			save_standard_doc("Dashboard Chart", "Pending Reviews Count", {"chart_type": "Group By"})
		message = str(caught.exception)
		self.assertIn("chart_type", message)
		self.assertIn("Percentage", message)
		self.assertIn("Group By", message)
		self.assertNotIn("_saved", self.saved)

	def test_a_doctype_without_immutable_fields_is_untouched(self):
		from evaluation.desk_writer import save_standard_doc

		self.frappe.get_meta = lambda doctype: types.SimpleNamespace(
			fields=[], get_set_only_once_fields=lambda: [], get_field=lambda name: None
		)
		self.frappe.db.exists = lambda doctype, name, **kwargs: name
		self.frappe.get_doc = self._fake_doc
		save_standard_doc("Report", "Unit Ranking", {"query": "select 1"})
		self.assertEqual(self.order, [])
		self.assertEqual(self.saved["query"], "select 1")


class TestDocEvents(unittest.TestCase):
	"""The app-wide validate rules run for *this app's* DocTypes, not for the whole site.

	A ``doc_events["*"]`` entry is composed into every document of every installed app
	(``Document.run_method``), so ERPNext's and HRMS's saves would pay for a rule that can
	only ever apply here. The rules are therefore listed per DocType, and the DocType list
	is read from the tree.
	"""

	@classmethod
	def setUpClass(cls):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		from evaluation import hooks

		cls.hooks = hooks

	def shipped_doctypes(self):
		import json

		names = set()
		for path in (APP_ROOT / "evaluation").rglob("doctype/*/*.json"):
			meta = json.loads(path.read_text(encoding="utf-8"))
			if isinstance(meta, dict) and meta.get("doctype") == "DocType":
				names.add(meta["name"])
		return names

	def test_there_is_no_wildcard_registration(self):
		self.assertNotIn(
			"*",
			self.hooks.doc_events,
			"a wildcard doc_events entry runs for every document of every installed app",
		)

	def test_every_shipped_doctype_runs_the_common_rules(self):
		missing = [
			doctype
			for doctype in self.shipped_doctypes()
			if self.hooks.COMMON_RULES not in self.hooks.doc_events.get(doctype, {}).get("validate", [])
		]
		self.assertEqual(missing, [])

	def test_the_common_rules_run_before_the_specific_ones(self):
		events = self.hooks.doc_events["Evaluation Criteria"]["validate"]
		self.assertEqual(events[0], self.hooks.COMMON_RULES)
		self.assertTrue(events[1].endswith("validate_criteria"), events)

	def test_every_handler_is_a_list_of_dotted_paths(self):
		"""Frappe composes a list; a bare string is silently normalised, a dict is not."""
		for doctype, events in self.hooks.doc_events.items():
			for event, handlers in events.items():
				self.assertIsInstance(handlers, list, f"{doctype}.{event}")
				for handler in handlers:
					self.assertIn(".", handler, f"{doctype}.{event}")

	def test_hooks_outside_the_app_are_kept(self):
		self.assertIn("on_update", self.hooks.doc_events["User"])


class TestDeskWritersFailLoudly(unittest.TestCase):
	"""A desk surface that cannot be written is a broken page, not a log line.

	Every builder used to swallow ``Exception`` into ``frappe.log_error``, so a rejected
	chart still produced a "successful" install with empty blocks on the workspaces.
	"""

	BUILDERS = (
		"evaluation/workspace_builder.py",
		"evaluation/report_builder.py",
		"evaluation/notification_builder.py",
		"evaluation/print_builder.py",
		"evaluation/dashboard_builder.py",
	)

	def test_builders_contain_no_bare_exception_handler(self):
		offenders = []
		for relative in sorted(set(self.BUILDERS)):
			path = APP_ROOT / relative
			if not path.exists():
				continue
			source = path.read_text(encoding="utf-8")
			if "except Exception" in source:
				offenders.append(relative)
		self.assertEqual(offenders, [], "these builders hide failures instead of raising")

	def test_save_standard_doc_propagates_the_failure(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		from evaluation.desk_writer import save_standard_doc

		original = frappe.get_doc

		def explode(*args, **kwargs):
			raise RuntimeError("refused by validation")

		frappe.get_doc = explode
		try:
			with self.assertRaises(Exception) as caught:
				save_standard_doc("Dashboard Chart", "Probe", {"chart_name": "Probe"})
		finally:
			frappe.get_doc = original

		self.assertIn("Dashboard Chart", str(caught.exception))
		self.assertIn("Probe", str(caught.exception))
		self.assertIn("refused by validation", str(caught.exception))


class TestSeedDataFailsLoudly(unittest.TestCase):
	"""A seed row that cannot be saved is missing reference data, not a warning."""

	def test_validation_error_propagates(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		from evaluation.setup import insert_if_missing

		original_get_doc = frappe.get_doc
		original_exists = frappe.db.exists
		original_meta = frappe.get_meta

		def explode(*args, **kwargs):
			raise frappe.ValidationError("Target Category cannot be saved")

		frappe.get_doc = explode
		frappe.db.exists = lambda *a, **k: False
		frappe.get_meta = lambda doctype, *a, **k: type(
			"Meta", (), {"fields": [type("F", (), {"fieldname": "name", "unique": True})()]}
		)()
		try:
			with self.assertRaises(frappe.ValidationError):
				insert_if_missing("Target Category", {"name": "Probe", "category_name": "Probe"})
		finally:
			frappe.get_doc = original_get_doc
			frappe.db.exists = original_exists
			frappe.get_meta = original_meta

	def test_duplicate_entry_is_tolerated(self):
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		sys.path.insert(0, str(APP_ROOT))
		from frappe_stub import install

		install()
		import frappe

		from evaluation.setup import insert_if_missing

		original_get_doc = frappe.get_doc
		original_exists = frappe.db.exists
		original_meta = frappe.get_meta

		def explode(*args, **kwargs):
			raise frappe.DuplicateEntryError("already there")

		frappe.get_doc = explode
		frappe.db.exists = lambda *a, **k: False
		frappe.get_meta = lambda doctype, *a, **k: type(
			"Meta", (), {"fields": [type("F", (), {"fieldname": "name", "unique": True})()]}
		)()
		try:
			insert_if_missing("Target Category", {"name": "Probe"})  # must not raise
		finally:
			frappe.get_doc = original_get_doc
			frappe.db.exists = original_exists
			frappe.get_meta = original_meta


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
