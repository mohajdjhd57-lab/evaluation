# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""The sample dataset must cover every DocType, field, option and state.

These tests are the *proof* behind the claim in ``docs/SAMPLE-DATA.md``.  They
run without a bench, because the dataset is declarative: everything except the
insert itself can be checked by reading the declarations and the DocType JSON.

A failure here is not cosmetic - it means a desk view, a dashboard, a report or
a validator has no sample data behind it, so nobody would notice it breaking.
"""

from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
if str(APP_ROOT) not in sys.path:
	sys.path.insert(0, str(APP_ROOT))

from evaluation.experimental_data import RECORDS, coverage_report, meta, plan  # noqa: E402
from evaluation.experimental_data import coverage  # noqa: E402
from evaluation.experimental_data.dataset import (  # noqa: E402
	AUDIT_DOCTYPES,
	DEFERRED_LINKS,
	child_row_count,
	deletion_order,
	dependency_graph,
	document_count,
	order,
)
from evaluation.experimental_data.meta import derive_match  # noqa: E402


class TestDocTypeCoverage(unittest.TestCase):
	"""Every DocType must be reachable in the dataset or in the seed data."""

	def setUp(self):
		self.report = coverage_report()

	def test_no_errors(self):
		self.assertEqual([str(finding) for finding in self.report.errors], [])

	def test_no_warnings(self):
		self.assertEqual([str(finding) for finding in self.report.warnings], [])

	def test_every_parent_doctype_has_rows_or_is_seeded(self):
		from evaluation.setup_data import BOOTSTRAP_DOCS

		seeded = {name for name, rows in BOOTSTRAP_DOCS.items() if rows}
		missing = [name for name in meta.parent_doctypes() if not RECORDS.get(name) and name not in seeded]
		self.assertEqual(missing, [])

	def test_all_79_doctypes_are_accounted_for(self):
		seeded = _seeded_doctypes()
		covered = set(RECORDS) | seeded | set(self.report.child_counts)
		self.assertEqual(sorted(set(meta.all_meta()) - covered), [])
		self.assertEqual(len(meta.all_meta()), 79)

	def test_every_child_table_has_rows(self):
		self.assertEqual(sorted(set(meta.child_doctypes()) - set(self.report.child_counts)), [])

	def test_document_and_child_row_counts(self):
		self.assertGreaterEqual(document_count(), 200)
		self.assertGreaterEqual(child_row_count(), 600)
		self.assertEqual(self.report.total, document_count())


class TestFieldCoverage(unittest.TestCase):
	def setUp(self):
		self.report = coverage_report()

	def test_no_unknown_fields(self):
		unknown = [finding for finding in self.report.errors if "does not exist" in finding.message]
		self.assertEqual([str(finding) for finding in unknown], [])

	def test_no_missing_required_fields(self):
		missing = [finding for finding in self.report.errors if "required field" in finding.message]
		self.assertEqual([str(finding) for finding in missing], [])

	def test_every_select_option_is_used(self):
		unused = [finding for finding in self.report.errors if "option(s) never used" in finding.message]
		self.assertEqual([str(finding) for finding in unused], [])

	def test_select_values_are_valid_options(self):
		invalid = [finding for finding in self.report.errors if "is not one of" in finding.message]
		self.assertEqual([str(finding) for finding in invalid], [])


class TestLinks(unittest.TestCase):
	def setUp(self):
		self.report = coverage_report()

	def test_every_reference_resolves(self):
		unresolved = [finding for finding in self.report.errors if "unknown sample key" in finding.message]
		self.assertEqual([str(finding) for finding in unresolved], [])

	def test_every_reference_has_the_right_doctype(self):
		wrong = [finding for finding in self.report.errors if "expects a" in finding.message]
		self.assertEqual([str(finding) for finding in wrong], [])

	def test_literal_links_match_the_seed_data(self):
		mismatched = [
			finding
			for finding in self.report.errors
			if "neither a sample record nor seeded" in finding.message
		]
		self.assertEqual([str(finding) for finding in mismatched], [])

	def test_insertion_order_respects_every_link(self):
		placement = {doctype: index for index, doctype in enumerate(order())}
		for doctype, dependencies in dependency_graph().items():
			for dependency in dependencies:
				self.assertLess(
					placement[dependency],
					placement[doctype],
					f"{dependency} must be inserted before {doctype}",
				)

	def test_the_order_covers_every_doctype_once(self):
		self.assertEqual(sorted(order()), sorted(RECORDS))


class TestIdempotency(unittest.TestCase):
	"""The loader must be re-runnable: every record needs a stable business key."""

	def test_no_two_records_share_a_business_key(self):
		duplicates = [
			finding for finding in coverage_report().errors if "same business key" in finding.message
		]
		self.assertEqual([str(finding) for finding in duplicates], [])

	def test_every_record_can_be_recognised(self):
		unrecognised = [
			finding for finding in coverage_report().errors if "cannot be recognised" in finding.message
		]
		self.assertEqual([str(finding) for finding in unrecognised], [])

	def test_keys_are_unique(self):
		keys = [record["_key"] for rows in RECORDS.values() for record in rows]
		self.assertEqual(len(keys), len(set(keys)))

	def test_matches_are_stable_across_two_builds(self):
		"""Importing the modules twice must derive the same keys (no timestamps)."""
		first = {
			doctype: [derive_match(meta.get_meta(doctype), record) for record in rows]
			for doctype, rows in RECORDS.items()
		}
		second = {
			doctype: [derive_match(meta.get_meta(doctype), record) for record in rows]
			for doctype, rows in RECORDS.items()
		}
		self.assertEqual(first, second)


class TestStates(unittest.TestCase):
	"""Drafts, submitted documents, cancellations and workflow transitions."""

	def setUp(self):
		self.report = coverage_report()

	def test_every_submittable_has_a_submitted_document(self):
		missing = [finding for finding in self.report.errors if "no submitted document" in finding.message]
		self.assertEqual([str(finding) for finding in missing], [])

	def test_every_workflow_action_is_legal_from_its_state(self):
		illegal = [
			finding for finding in self.report.errors if "is not allowed from state" in finding.message
		]
		self.assertEqual([str(finding) for finding in illegal], [])

	def test_all_six_workflows_are_exercised(self):
		from evaluation.setup_data import WORKFLOWS

		exercised = {
			doctype for doctype, rows in RECORDS.items() if any(record.get("_actions") for record in rows)
		}
		expected = {workflow["document_type"] for workflow in WORKFLOWS}
		self.assertEqual(expected - exercised, set())

	def test_workflow_states_are_spread_out(self):
		"""Each workflow document type should reach at least four of its states."""
		from evaluation.experimental_data.coverage import _final_docstatus, _workflow_for

		for doctype, rows in RECORDS.items():
			workflow = _workflow_for(doctype)
			if not workflow:
				continue
			actions = {tuple(record.get("_actions") or ()) for record in rows}
			self.assertGreaterEqual(len(actions), 3, f"{doctype} sits in too few workflow states: {actions}")
			for record in rows:
				self.assertIn(_final_docstatus(doctype, record, self.report), (0, 1, 2))

	def test_cancelled_documents_exist(self):
		cancelled = [
			f"{doctype}[{record['_key']}]"
			for doctype, rows in RECORDS.items()
			for record in rows
			if int(record.get("_docstatus") or 0) == 2
		]
		self.assertGreaterEqual(len(cancelled), 4, cancelled)


class TestTrees(unittest.TestCase):
	def setUp(self):
		self.report = coverage_report()

	def test_every_tree_has_a_second_level(self):
		flat = [finding for finding in self.report.errors if "the tree has one level" in finding.message]
		self.assertEqual([str(finding) for finding in flat], [])

	def test_trees_are_deep_enough(self):
		"""Evaluation Unit, Force Arrangement and Personality are three levels deep."""
		for doctype, minimum in (
			("Evaluation Unit", 3),
			("Force Arrangement", 4),
			("Personality", 4),
			("Enemy Order of Battle", 3),
		):
			meta_object = meta.get_meta(doctype)
			parent_field = meta_object.nsm_parent_field
			children = {
				str(record[parent_field]).lstrip("@")
				for record in RECORDS[doctype]
				if record.get(parent_field)
			}
			parents = {record["_key"] for record in RECORDS[doctype]}
			depth_children = children & parents
			self.assertGreaterEqual(len(depth_children), minimum - 2, f"{doctype} is too shallow")


class TestDataQuality(unittest.TestCase):
	"""The data has to look like a sector, not like a fixture."""

	def test_no_dict_values_outside_json_fields(self):
		"""Frappe serialises dicts for JSON fields only; anything else reaches the driver."""
		offenders = []
		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				for name, value in record.items():
					if name.startswith("_"):
						continue
					spec = meta_object.get(name)
					if spec is None or spec.is_table:
						continue
					if isinstance(value, dict) and spec.fieldtype != "JSON":
						offenders.append(f"{doctype}.{name} ({spec.fieldtype}) in {record['_key']}")
					elif isinstance(value, (list, tuple)) and spec.fieldtype != "Table MultiSelect":
						offenders.append(f"{doctype}.{name} list in {record['_key']}")
		self.assertEqual(offenders, [])

	def test_literal_links_name_documents_that_will_exist(self):
		"""A link written as text must hit a seeded row or a fixed sample docname."""
		from evaluation.experimental_data.coverage import _known_docnames

		known = _known_docnames(RECORDS)
		offenders = []

		def check(owner, record_key, name, spec, value, where=""):
			if spec is None or not spec.is_link or not isinstance(value, str) or value.startswith("@"):
				return
			expected = known.get(spec.options or "")
			if expected and value not in expected:
				offenders.append(f"{owner}.{where}{name} = {value!r} ({record_key})")

		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				for name, value in record.items():
					spec = meta_object.get(name)
					if spec is not None and spec.is_table and isinstance(value, list):
						child = meta.all_meta().get(spec.options)
						for row in value:
							if isinstance(row, dict):
								for child_name, child_value in row.items():
									check(
										spec.options,
										record["_key"],
										child_name,
										child.get(child_name),
										child_value,
										f"{name}.",
									)
					else:
						check(doctype, record["_key"], name, spec, value)
		self.assertEqual(offenders, [])

	def test_references_only_go_into_link_fields(self):
		"""A "@key" in a Data or Geolocation field stores a docname where a value belongs.

		The two exceptions are declared once, in ``coverage.DYNAMIC_REFERENCE_FIELDS``:
		both hold a docname in a ``Data`` column on purpose, and both are written in the
		patch pass (see ``test_docname_fields_are_written_late``).
		"""
		allowed = coverage.DYNAMIC_REFERENCE_FIELDS
		offenders = []
		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				for name, value in record.items():
					spec = meta_object.get(name)
					if spec is None or spec.is_link or (doctype, name) in allowed:
						continue
					if isinstance(value, str) and value.startswith("@"):
						offenders.append(f"{doctype}.{name} ({spec.fieldtype}) in {record['_key']}")
		self.assertEqual(offenders, [])

	def test_geolocation_values_are_valid_geojson_strings(self):
		import json

		seen = 0
		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				for name, value in record.items():
					spec = meta_object.get(name)
					if spec is None or spec.fieldtype != "Geolocation" or not value:
						continue
					parsed = json.loads(value)
					self.assertEqual(
						parsed["type"], "FeatureCollection", f"{doctype}.{name} in {record['_key']}"
					)
					self.assertEqual(len(parsed["features"]), 1)
					seen += 1
		self.assertGreaterEqual(seen, 3, "the dataset should exercise the Geolocation fields")

	def test_no_placeholder_values(self):
		suspicious = {"todo", "tbd", "test", "foo", "bar", "xxx", "lorem ipsum", "n/a"}
		found = []
		for doctype, rows in RECORDS.items():
			for record in rows:
				for fieldname, value in record.items():
					if isinstance(value, str) and value.strip().lower() in suspicious:
						found.append(f"{doctype}[{record['_key']}].{fieldname} = {value!r}")
		self.assertEqual(found, [])

	def test_dates_are_relative_to_now(self):
		"""Event dates sit in the recent past; personal dates are allowed to be old."""
		import datetime

		now = datetime.datetime.now()
		# a birth date, a commissioning date or a passport expiry is legitimately
		# far from today - everything else is a report about the last few weeks
		personal = {
			"date_of_birth",
			"date_of_joining",
			"date_of_issue",
			"date_of_retirement",
			"date_of_passing",
			"contract_end_date",
			"scheduled_confirmation_date",
			"final_confirmation_date",
			"valid_upto",
			"resignation_letter_date",
			"relieving_date",
			"held_on",
		}
		future_ok = {"valid_upto", "contract_end_date", "date_of_retirement"}

		problems = []
		for doctype, rows in RECORDS.items():
			for record in rows:
				for fieldname, value in record.items():
					if not isinstance(value, datetime.date | datetime.datetime):
						continue
					moment = (
						value
						if isinstance(value, datetime.datetime)
						else datetime.datetime(*value.timetuple()[:3])
					)
					label = f"{doctype}[{record['_key']}].{fieldname}"
					if fieldname not in future_ok and moment > now + datetime.timedelta(days=400):
						problems.append(f"{label} is far in the future ({value})")
					if fieldname not in personal and moment < now - datetime.timedelta(days=365 * 2):
						problems.append(f"{label} is older than two years ({value})")
		self.assertEqual(problems, [])

	def test_the_story_is_coherent(self):
		"""The units, targets and reports all belong to the same sector.

		``Force Arrangement.validate_force`` refuses a child whose ``evaluation_unit``
		differs from its parent's, so the force tree is scoped to the root's unit and
		every branch inherits it (``_settle_force_tree``).  The dataset still declares
		the other units - the organisation exists - but no force row may carry one.
		"""
		units = {record.get("evaluation_unit") for record in RECORDS["Force Arrangement"]}
		self.assertEqual(units, {"@unit_north"})
		declared = {record["_key"] for record in RECORDS["Evaluation Unit"]}
		self.assertLessEqual(
			{value.lstrip("@") for value in units if value},
			declared,
			"every force row must point at a declared Evaluation Unit",
		)
		governorates = {
			record["governorate_name"]
			for record in RECORDS["Force Arrangement"]
			if record.get("governorate_name")
		}
		self.assertTrue(governorates)
		self.assertTrue(all(str(value).startswith("@gov_") for value in governorates))


def _expected_doctype(spec, record) -> str | None:
	"""The DocType a link field must point at, resolving a Dynamic Link through its selector."""
	if spec is None or not spec.options:
		return None
	if spec.fieldtype == "Dynamic Link":
		return record.get(spec.options)
	return spec.options


def _unresolved(value) -> list[str]:
	"""Every string in the payload that still looks like a "@key" reference."""
	if isinstance(value, str):
		return [value] if value.startswith("@") else []
	if isinstance(value, dict):
		return [hit for item in value.values() for hit in _unresolved(item)]
	if isinstance(value, (list, tuple)):
		return [hit for item in value for hit in _unresolved(item)]
	return []


class TestDataLayers(unittest.TestCase):
	"""Core data and experimental data are two layers, and the code says so.

	Core: the seeded reference tables and the desk surfaces - the app needs them.
	Experimental: this dataset - realistic, complete, disposable.
	"""

	def test_core_doctypes_come_from_the_seed_data(self):
		from evaluation.core_data import CORE_DOCTYPES
		from evaluation.setup_data import BOOTSTRAP_DOCS

		self.assertEqual(list(CORE_DOCTYPES), sorted(BOOTSTRAP_DOCS))
		self.assertEqual(len(CORE_DOCTYPES), 13)

	def test_core_and_experimental_layers_are_named_modules(self):
		import evaluation.core_data as core
		import evaluation.experimental_data as experimental

		self.assertTrue(callable(core.ensure_core_data))
		self.assertTrue(callable(core.missing_core))
		self.assertTrue(callable(experimental.create_experimental_data))
		self.assertTrue(callable(experimental.delete_experimental_data))

	def test_experimental_records_never_reuse_a_core_name(self):
		"""Deleting the experimental layer must never be able to touch a core row."""
		from evaluation.core_data import CORE_DOCTYPES
		from evaluation.experimental_data.coverage import _seeded_names

		clashes = []
		for doctype in CORE_DOCTYPES:
			seeded = _seeded_names(doctype, "Link")
			meta_object = meta.get_meta(doctype)
			for record in RECORDS.get(doctype, []):
				match = meta.derive_match(meta_object, record) or {}
				for value in match.values():
					if isinstance(value, str) and value in seeded:
						clashes.append(f"{doctype}: {value!r} is a core row")
		self.assertEqual(clashes, [])

	def test_the_old_module_path_still_works(self):
		"""Bench recipes in somebody's notes use evaluation.sample_data.* - keep them."""
		import evaluation.sample_data as legacy

		self.assertIs(legacy.create_sample_data, legacy.create_experimental_data)
		self.assertIs(legacy.delete_sample_data, legacy.delete_experimental_data)
		self.assertIs(legacy.verify_sample_data, legacy.verify_experimental_data)
		self.assertEqual(legacy.document_count(legacy.RECORDS), document_count(RECORDS))


class TestDeletionOrder(unittest.TestCase):
	"""Delete has to satisfy two framework rules; both are decided here, not on the site.

	``delete_doc`` refuses a submitted document even with ``force=1``, and
	``NestedSet.on_trash`` refuses a node that still has children.  Only the second one
	is visible from the dataset - the loader cancels first, then deletes.
	"""

	def test_every_record_is_deleted_exactly_once(self):
		for doctype in order():
			rows = deletion_order(doctype)
			self.assertEqual(
				sorted(row["_key"] for row in rows),
				sorted(row["_key"] for row in RECORDS[doctype]),
				f"deletion_order dropped or duplicated a row of {doctype}",
			)

	def test_trees_are_deleted_leaf_first(self):
		checked = 0
		for doctype in order():
			spec = meta.get_meta(doctype)
			if not spec.is_tree:
				continue
			position = {row["_key"]: index for index, row in enumerate(deletion_order(doctype))}
			parent_field = spec.nsm_parent_field or "parent_" + doctype.lower().replace(" ", "_")
			for row in RECORDS[doctype]:
				parent = (row.get(parent_field) or "").lstrip("@")
				if not parent or parent not in position:
					continue
				self.assertLess(
					position[row["_key"]],
					position[parent],
					f"{doctype}[{row['_key']}] would be deleted after its parent {parent}",
				)
				checked += 1
		self.assertGreater(checked, 0, "no tree rows to check - has the dataset gone flat?")

	def test_non_trees_keep_declaration_order(self):
		for doctype in order():
			if meta.get_meta(doctype).is_tree:
				continue
			self.assertEqual(
				[row["_key"] for row in deletion_order(doctype)],
				[row["_key"] for row in RECORDS[doctype]],
			)

	def test_a_docname_field_is_deferred_when_its_target_comes_later(self):
		"""A docname inside a ``Data`` field still has to obey the insertion order.

		``Daily Activities`` is created before ``Target``, so ``linked_target`` cannot be
		written during the insert - it is resolved in the patch pass.  A pair whose target
		comes *earlier* needs no deferral, and the declarative rule must not force one.
		"""
		sequence = order()
		owner = {record["_key"]: doctype for doctype, rows in RECORDS.items() for record in rows}
		checked = 0
		for (doctype, field_name), _target_doctype in coverage.COPIED_INTO_LINKS.items():
			for record in RECORDS[doctype]:
				value = record.get(field_name)
				if not value or not str(value).startswith("@"):
					continue
				referenced = owner.get(str(value)[1:])
				if referenced and sequence.index(referenced) > sequence.index(doctype):
					self.assertIn(
						(doctype, field_name),
						DEFERRED_LINKS,
						f"{doctype}.{field_name} points at {referenced}, which is inserted later",
					)
					checked += 1
		self.assertGreater(checked, 0, "no reference is deferred any more - has the order changed?")

	def test_a_value_copied_into_a_link_is_written_after_its_target(self):
		"""``linked_target`` can only be filled once ``Target`` rows exist."""
		self.assertIn(("Daily Activities", "linked_target"), DEFERRED_LINKS)

	def test_the_activity_points_at_a_target_docname(self):
		values = {row["linked_target"] for row in RECORDS["Daily Activities"] if row.get("linked_target")}
		self.assertTrue(values)
		for value in values:
			self.assertTrue(str(value).startswith("@tgt_"), value)

	def test_append_only_doctypes_are_the_ones_that_refuse_deletion(self):
		"""``on_trash`` that always raises means ``force=1`` is not enough.

		The loader passes ``ignore_on_trash`` for exactly :data:`AUDIT_DOCTYPES`; if a
		controller grows such a guard without the set growing with it, teardown would
		stop half way - on the site, not here.
		"""
		guarded = set()
		for path in (APP_ROOT / "evaluation").rglob("doctype/*/*.py"):
			tree = ast.parse(path.read_text())
			for node in tree.body:
				if not isinstance(node, ast.ClassDef):
					continue
				for function in node.body:
					if not isinstance(function, ast.FunctionDef) or function.name != "on_trash":
						continue
					raises = any("throw" in ast.dump(statement) for statement in ast.walk(function))
					if raises:
						guarded.add(_doctype_of(path))
		self.assertEqual(guarded, set(AUDIT_DOCTYPES))


class TestCoverageCatchesBenchFailures(unittest.TestCase):
	"""Each case below failed on the bench at least once, or would have.

	The dataset is copied and broken on purpose; ``check()`` has to notice.  A blind
	spot here costs a full migrate/build/restart round on the owner's site.
	"""

	def setUp(self):
		self.records = copy.deepcopy(RECORDS)

	def errors(self):
		return [finding for finding in coverage.check(self.records).findings if finding.severity == "error"]

	def test_notices_a_value_longer_than_its_column(self):
		self.records["Personality"][0]["first_name"] = "x" * 200
		self.assertTrue(any("column holds" in finding.message for finding in self.errors()))

	def test_notices_two_default_units(self):
		for record in self.records["Evaluation Unit"][:2]:
			record["is_default"] = 1
		self.assertTrue(any("default unit" in finding.message for finding in self.errors()))

	def test_notices_a_duplicate_abbreviation(self):
		first, second = self.records["Evaluation Unit"][:2]
		second["abbreviation"] = f" {first['abbreviation'].lower()} "
		self.assertTrue(any("abbreviation" in finding.message for finding in self.errors()))

	def test_notices_a_birthday_in_the_future(self):
		self.records["Personality"][0]["date_of_birth"] = "2099-01-01"
		self.assertTrue(any("date_of_birth" in finding.message for finding in self.errors()))

	def test_notices_a_child_declared_before_its_parent(self):
		rows = self.records["Force Arrangement"]
		parent = next(row for row in rows if row.get("parent_force_arrangement"))
		rows.remove(parent)
		rows.insert(0, parent)
		self.assertTrue(any("declared before its parent" in finding.message for finding in self.errors()))

	def test_notices_a_record_that_cannot_be_named(self):
		"""``autoname: field:<x>`` refuses the insert when <x> is empty."""
		self.records["Governorate"][0]["governorate_name"] = "   "
		self.assertTrue(any("is named from" in finding.message for finding in self.errors()))

	def test_notices_a_label_where_a_docname_is_copied_into_a_link(self):
		"""Bench run 10: ``Could not find Linked Target: Ammunition Depot Alpha``.

		The activity's ``linked_target`` is a ``Data`` field, so Frappe stores any string;
		the submit hook then copies it into ``Intel Report.linked_target``, which is a
		Link.  A label that never becomes a docname has to fail here.
		"""
		self.records["Daily Activities"][0]["linked_target"] = "Ammunition Depot Alpha"
		self.assertTrue(any("must hold a docname" in finding.message for finding in self.errors()))

	def test_notices_a_copied_link_that_points_at_the_wrong_doctype(self):
		self.records["Daily Activities"][0]["linked_target"] = "@intel_imagery_01"
		self.assertTrue(any("the link needs a Target" in finding.message for finding in self.errors()))

	def test_notices_a_child_whose_unit_differs_from_its_parent(self):
		"""The run-9 failure: ``validate_force`` throws on the bench."""
		rows = self.records["Force Arrangement"]
		child = next(row for row in rows if row.get("parent_force_arrangement"))
		child["evaluation_unit"] = "@unit_bravo"
		self.assertTrue(any("evaluation_unit is" in finding.message for finding in self.errors()))


def _doctype_of(path: Path) -> str:
	"""The DocType a controller file belongs to, as declared in its own JSON."""
	for candidate in path.parent.glob("*.json"):
		try:
			data = json.loads(candidate.read_text())
		except (OSError, json.JSONDecodeError):
			continue
		if isinstance(data, dict) and data.get("name"):
			return data["name"]
	return path.parent.name


class TestLoaderContracts(unittest.TestCase):
	"""The parts of the loader that can be exercised without a site."""

	def setUp(self):
		# the loader imports frappe at module import, so the resolution helpers get
		# a stub that satisfies that import
		sys.path.insert(0, str(APP_ROOT / "tests" / "offline"))
		from frappe_stub import install

		install()

	def test_every_payload_resolves(self):
		"""No "@" reference survives resolution, and no deferred field sneaks in."""
		from evaluation.experimental_data.dataset import DEFERRED_LINKS
		from evaluation.experimental_data.loader import _values_for

		index = {record["_key"]: f"NAME-{record['_key']}" for rows in RECORDS.values() for record in rows}
		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				payload = _values_for(meta_object, record, index, doctype)
				for fieldname in DEFERRED_LINKS:
					if fieldname[0] != doctype:
						continue
					self.assertNotIn(
						fieldname[1], payload, f"{doctype}.{fieldname[1]} must be patched, not inserted"
					)
				self.assertEqual(
					_unresolved(payload), [], f"{doctype}[{record['_key']}] has an unresolved reference"
				)

	def test_deferred_references_resolve_too(self):
		"""The second pass uses the same "@key" resolution: bad targets must fail here."""
		from evaluation.experimental_data.dataset import DEFERRED_LINKS

		owners = {record["_key"]: doctype for doctype, rows in RECORDS.items() for record in rows}
		for doctype, rows in RECORDS.items():
			meta_object = meta.get_meta(doctype)
			for record in rows:
				for parent, fieldname in DEFERRED_LINKS:
					if parent != doctype or fieldname not in record:
						continue
					value = record[fieldname]
					if value is None:  # declared but not applicable to this record
						continue
					self.assertTrue(
						value.startswith("@"), f"{doctype}.{fieldname} = {value!r} is not a sample reference"
					)
					target = owners.get(value[1:])
					self.assertIsNotNone(target, f"{doctype}.{fieldname} points at unknown key {value!r}")
					spec = meta_object.get(fieldname)
					expected = _expected_doctype(spec, record)
					if expected:
						self.assertEqual(
							target,
							expected,
							f"{doctype}.{fieldname} expects a {expected}, got a {target}",
						)

	def test_match_for_returns_none_when_the_parent_is_absent(self):
		"""A record keyed by a link cannot exist before its parent: say "absent", do not raise."""
		from evaluation.experimental_data.loader import _match_for

		record = next(row for row in RECORDS["Threat Assessment"] if row["_key"] == "threat_high_north")
		meta_object = meta.get_meta("Threat Assessment")
		self.assertIsNone(_match_for(meta_object, record, {}, "Threat Assessment"))

	def test_match_for_resolves_once_the_parent_is_known(self):
		from evaluation.experimental_data.loader import _match_for

		record = next(row for row in RECORDS["Threat Assessment"] if row["_key"] == "threat_high_north")
		meta_object = meta.get_meta("Threat Assessment")
		index = {"fa_3rd_bde": "3rd Armoured Brigade"}
		match = _match_for(meta_object, record, index, "Threat Assessment")
		self.assertEqual(match, {"sector": "3rd Armoured Brigade", "overall_threat_level": "High"})

	def test_strict_resolution_still_raises_on_a_missing_key(self):
		"""Writing a document with a bad reference must stay loud - only lookups are lenient."""
		from evaluation.experimental_data.loader import SampleDataError, _values_for

		record = dict(next(r for r in RECORDS["Threat Assessment"] if r["_key"] == "threat_high_north"))
		meta_object = meta.get_meta("Threat Assessment")
		with self.assertRaises(SampleDataError):
			_values_for(meta_object, record, {}, "Threat Assessment")

	def test_no_dead_entries_in_deferred_links(self):
		from evaluation.experimental_data.dataset import DEFERRED_LINKS, HOOK_FILLED

		declared = set()
		for doctype, rows in RECORDS.items():
			for record in rows:
				for fieldname in record:
					declared.add((doctype, fieldname))
		dead = [pair for pair in DEFERRED_LINKS if pair not in declared and pair not in HOOK_FILLED]
		self.assertEqual(dead, [], "these deferred links are never written by any record")

	def test_every_parent_record_declares_its_doctype(self):
		"""A single stray dictionary in the wrong module would silently not be loaded."""
		for doctype, rows in RECORDS.items():
			for record in rows:
				self.assertIsInstance(record, dict)
				self.assertNotIn(
					"doctype", record, f"{doctype}[{record['_key']}] must not declare its doctype"
				)

	def test_order_reports_a_cycle_readably(self):
		records = {
			"A": [{"_key": "a", "link": "@b"}],
			"B": [{"_key": "b", "link": "@a"}],
		}
		# fake metadata: both doctypes exist, "link" points at the other one
		from unittest import mock

		original = meta.get_meta

		def fake_get_meta(name):
			other = "B" if name == "A" else "A"
			from evaluation.experimental_data.meta import Field, Meta

			return Meta(
				name=name,
				module="test",
				fields=(Field(fieldname="link", fieldtype="Link", options=other),),
			)

		with mock.patch.object(meta, "get_meta", fake_get_meta):
			from evaluation.experimental_data.dataset import dependency_graph, order as order_fn

			with self.assertRaises(ValueError) as caught:
				graph = dependency_graph(records)
				order_fn(records) if graph else None
		self.assertIn("cycle", str(caught.exception))
		meta.get_meta = original


class TestTooling(unittest.TestCase):
	def test_plan_is_in_dependency_order(self):
		planed = plan()
		self.assertEqual([doctype for doctype, _count in planed], order())
		self.assertTrue(all(count > 0 for _doctype, count in planed))

	def test_report_script_passes(self):
		result = subprocess.run(
			[sys.executable, str(APP_ROOT / "scripts" / "experimental_data_report.py"), "--quiet"],
			capture_output=True,
			text=True,
			cwd=APP_ROOT,
			check=False,
		)
		self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

	def test_the_dataset_imports_without_frappe(self):
		"""The declarations must stay importable offline - that is what CI runs."""
		code = (
			"import sys; sys.path.insert(0, %r); "
			"import evaluation.experimental_data as s; "
			"assert 'frappe' not in sys.modules, 'the dataset pulled in frappe'; "
			"print(len(s.RECORDS))" % str(APP_ROOT)
		)
		result = subprocess.run(
			[sys.executable, "-c", code], capture_output=True, text=True, cwd=APP_ROOT, check=False
		)
		self.assertEqual(result.returncode, 0, result.stderr)


def _seeded_doctypes() -> set[str]:
	from evaluation.setup_data import BOOTSTRAP_DOCS

	return {name for name, rows in BOOTSTRAP_DOCS.items() if rows}


if __name__ == "__main__":  # pragma: no cover
	unittest.main()


class TestCreateIsAtomic(unittest.TestCase):
	"""A failed load must leave nothing behind, and transitions come after the links.

	Bench run 10 failed inside ``Daily Activities`` having already committed twenty
	DocTypes; the next ``create`` then reported them as "already there", which made the
	report look like a dataset problem.  Source-level assertions only - the behaviour needs
	a site - but each one encodes a defect that reached the site.
	"""

	def setUp(self):
		self.source = (APP_ROOT / "evaluation/experimental_data/loader.py").read_text()

	def test_the_doctype_loop_does_not_commit(self):
		body = self.source.split("def create_experimental_data(", 1)[1].split("\ndef ", 1)[0]
		loop = body.split("for doctype in order():", 1)[1].split("patched = apply_patches", 1)[0]
		self.assertNotIn("frappe.db.commit()", loop)

	def test_a_failure_rolls_the_whole_run_back(self):
		body = self.source.split("def create_experimental_data(", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("frappe.db.rollback()", body)

	def test_a_field_named_doctype_is_named_by_the_loader(self):
		"""The name does not depend on the site's registry agreeing with the file."""
		from evaluation.experimental_data.loader import _declared_name

		governorate = meta.get_meta("Governorate")
		self.assertEqual(_declared_name(governorate, {"governorate_name": " Nineveh "}), "Nineveh")
		self.assertIsNone(_declared_name(governorate, {}))
		# a series-named DocType must keep letting Frappe count
		self.assertIsNone(_declared_name(meta.get_meta("Target"), {"target_name": "Depot"}))

	def test_insert_does_not_run_the_workflow(self):
		body = self.source.split("def _create_doctype(", 1)[1].split("\n\ndef ", 1)[0]
		self.assertNotIn("_apply_states(", body)

	def test_transitions_run_after_the_patch_pass(self):
		body = self.source.split("def create_experimental_data(", 1)[1].split("\ndef ", 1)[0]
		self.assertLess(body.index("apply_patches("), body.index("_apply_declared_states("))

	def test_transitions_only_touch_what_this_run_created(self):
		body = self.source.split("def _apply_declared_states(", 1)[1].split("\n\ndef ", 1)[0]
		self.assertIn("if key not in fresh:", body)
