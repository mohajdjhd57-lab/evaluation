# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Insert, patch and remove the sample dataset.

The loader is deliberately dumb: all the judgement lives in the declarations and
in :mod:`evaluation.sample_data.coverage`.  It walks the DocTypes in the order
:func:`evaluation.sample_data.dataset.order` computed from the links, inserts
what is missing, applies the workflow transitions each record asks for, and then
patches the two-way links that could not be written on the first pass.

Three properties matter:

**Idempotent** - a record is found again through its business key
(:func:`evaluation.sample_data.meta.derive_match`), so running the loader twice
creates nothing twice.

**Resumable** - a failure names the record, the DocType and the field, so the
declaration can be fixed and the loader re-run without cleaning up by hand.

**Reversible** - :func:`delete_sample_data` removes what the declarations
describe, in reverse order, including the documents the activity engine created
as a side effect.
"""

from __future__ import annotations

import frappe

from evaluation.sample_data import meta as meta_module
from evaluation.sample_data.dataset import DEFERRED_LINKS, RECORDS, order
from evaluation.sample_data.meta import derive_match


class SampleDataError(frappe.ValidationError):
	"""A declared record could not be created, with the declaration in the message."""


# ---------------------------------------------------------------------------
# Reference resolution
# ---------------------------------------------------------------------------
def _resolve(value, index: dict[str, str], where: str):
	"""Replace ``"@key"`` with the docname that key resolved to."""
	if isinstance(value, str):
		if value.startswith("@"):
			key = value[1:]
			if key not in index:
				raise SampleDataError(f"{where}: unknown sample key '@{key}'")
			return index[key]
		return value
	if isinstance(value, list):
		return [_resolve(item, index, where) for item in value]
	if isinstance(value, tuple):
		return [_resolve(item, index, where) for item in value]
	if isinstance(value, dict):
		return {key: _resolve(item, index, where) for key, item in value.items()}
	return value


def _values_for(meta, record: dict, index: dict[str, str], doctype: str) -> dict:
	"""The document payload: declared fields, minus everything deferred."""
	payload = {}
	for fieldname, value in record.items():
		if fieldname.startswith("_"):
			continue
		if (doctype, fieldname) in DEFERRED_LINKS:
			continue
		payload[fieldname] = _resolve(value, index, f"{doctype}.{fieldname}")
	return payload


def _match_for(meta, record: dict, index: dict[str, str], doctype: str) -> dict | None:
	match = derive_match(meta, record)
	if not match:
		return None
	return {field: _resolve(value, index, f"{doctype}._match") for field, value in match.items()}


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
#: masters that belong to the framework, not to this app: a site may legitimately
#: be missing one (a currency that is not enabled yet), and that is not a reason to
#: refuse to load sample data
FRAMEWORK_MASTERS = {"Currency", "Country", "Language", "User", "Role"}


def create_sample_data(verbose: bool = False, commit: bool = True) -> dict:
	"""Create every declared document.  Returns a summary of what happened."""
	_check_declarations()
	_ensure_reference_data()

	index: dict[str, str] = {}
	created: dict[str, int] = {}
	existing: dict[str, int] = {}

	for doctype in order():
		meta = meta_module.get_meta(doctype)
		if meta.istable:
			continue
		try:
			created[doctype], existing[doctype] = _create_doctype(doctype, meta, index)
		except Exception as exc:  # noqa: BLE001 - re-raised with context below
			raise SampleDataError(f"{doctype}: {exc}") from exc
		if verbose and (created[doctype] or existing[doctype]):
			print(f"  {doctype:32} {created[doctype]:>3} created, {existing[doctype]:>3} already there")
		if commit:
			frappe.db.commit()

	patched = apply_patches(index)
	if commit:
		frappe.db.commit()

	summary = {
		"created": {key: value for key, value in created.items() if value},
		"existing": {key: value for key, value in existing.items() if value},
		"patched": patched,
		"documents": sum(created.values()),
		"doctypes": len([key for key, value in created.items() if value]),
	}
	if verbose:
		print(
			f"\nSample data: {summary['documents']} document(s) created, {sum(existing.values())} already present"
		)
	return summary


def _check_declarations() -> None:
	"""Refuse to write half a dataset: the declarations must be complete first."""
	from evaluation.sample_data.coverage import check

	report = check(RECORDS)
	if not report.ok:
		details = "\n".join(str(finding) for finding in report.errors[:20])
		raise SampleDataError(
			f"the sample dataset is incomplete - run scripts/sample_data_report.py:\n{details}"
		)


def _prune_missing_framework_links(doctype: str, values: dict, meta, verbose: bool) -> dict:
	"""Blank a link to a framework master this site does not have."""
	for fieldname, target in meta.link_fields().items():
		if target not in FRAMEWORK_MASTERS:
			continue
		value = values.get(fieldname)
		if not isinstance(value, str) or value.startswith("@") or not value:
			continue
		if not frappe.db.exists(target, value):
			values.pop(fieldname)
			if verbose:
				print(f"  ! {doctype}.{fieldname}: no {target} {value!r} on this site - left empty")
	return values


def _create_doctype(doctype: str, meta, index: dict[str, str]) -> tuple[int, int]:
	created = existing = 0
	for record in RECORDS[doctype]:
		key = record["_key"]
		match = _match_for(meta, record, index, doctype)
		if match and frappe.db.exists(doctype, match):
			name = frappe.db.get_value(doctype, match, "name")
			index[key] = name
			existing += 1
			continue

		values = _prune_missing_framework_links(
			doctype, _values_for(meta, record, index, doctype), meta, False
		)
		try:
			doc = frappe.get_doc({"doctype": doctype, **values})
			doc.flags.ignore_permissions = True
			doc.insert()
			doc = _apply_states(doc, record)
		except Exception as exc:  # noqa: BLE001 - the caller adds the doctype
			raise SampleDataError(f"[{key}] {exc}") from exc
		index[key] = doc.name
		created += 1
	return created, existing


def _apply_states(doc, record: dict):
	"""Run the workflow actions, then submit or cancel as the record asks."""
	actions = record.get("_actions") or ()
	for action in actions:
		from frappe.model.workflow import apply_workflow

		doc = apply_workflow(doc, action)
		doc.reload()

	target = record.get("_docstatus")
	if target is None:
		return doc
	if int(target) == 1 and doc.docstatus == 0:
		doc.submit()
	elif int(target) == 2:
		if doc.docstatus == 0:
			doc.submit()
		if doc.docstatus == 1:
			doc.cancel()
	return doc


# ---------------------------------------------------------------------------
# Patch pass
# ---------------------------------------------------------------------------
def apply_patches(index: dict[str, str], commit: bool = False) -> dict[str, int]:
	"""Write the deferred links and append the child rows held back earlier."""
	counts: dict[str, int] = {}

	for doctype in order():
		for record in RECORDS[doctype]:
			name = index.get(record["_key"])
			if not name or not frappe.db.exists(doctype, name):
				continue

			deferred = {}
			for fieldname, value in record.items():
				if fieldname.startswith("_") or (doctype, fieldname) not in DEFERRED_LINKS:
					continue
				if value in (None, ""):
					continue
				deferred[fieldname] = _resolve(value, index, f"{doctype}.{fieldname}")
			if deferred:
				frappe.db.set_value(doctype, name, deferred, update_modified=False)
				counts[doctype] = counts.get(doctype, 0) + len(deferred)

			appended = record.get("_append") or {}
			if appended:
				doc = frappe.get_doc(doctype, name)
				for table, rows in appended.items():
					for row in rows:
						doc.append(table, _resolve(row, index, f"{doctype}.{table}"))
				doc.flags.ignore_permissions = True
				doc.save()
				counts[doctype] = counts.get(doctype, 0) + sum(len(rows) for rows in appended.values())

	if commit:
		frappe.db.commit()
	return counts


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------
def delete_sample_data(verbose: bool = False, commit: bool = True) -> dict:
	"""Remove what :func:`create_sample_data` created, and its side effects."""
	deleted: dict[str, int] = {}
	generated = _generated_names()

	for doctype in reversed(order()):
		meta = meta_module.get_meta(doctype)
		index: dict[str, str] = {}
		for record in RECORDS[doctype]:
			match = _match_for(meta, record, index, doctype)
			if not match:
				continue
			name = frappe.db.get_value(doctype, match, "name")
			if not name:
				continue
			index[record["_key"]] = name
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name, force=1, ignore_permissions=True)
				deleted[doctype] = deleted.get(doctype, 0) + 1
		if commit:
			frappe.db.commit()

	# documents the activity engine created from the observations
	for doctype, names in generated.items():
		for name in names:
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name, force=1, ignore_permissions=True)
				deleted[doctype] = deleted.get(doctype, 0) + 1
	cleanup_review_rows()
	if commit:
		frappe.db.commit()

	if verbose:
		total = sum(deleted.values())
		print(f"Sample data: {total} document(s) deleted")
	return deleted


def _activities() -> list[str]:
	"""Names of the sample Daily Activities that exist right now."""
	names = []
	meta = meta_module.get_meta("Daily Activities")
	for record in RECORDS["Daily Activities"]:
		match = derive_match(meta, record)
		if not match:
			continue
		name = frappe.db.get_value("Daily Activities", match, "name")
		if name:
			names.append(name)
	return names


def _generated_names() -> dict[str, list[str]]:
	"""Intel reports and targets the activity submit hook raised.

	They carry no sample key, so they are found through the link the hook writes
	back onto the observation.
	"""
	out: dict[str, list[str]] = {}
	activities = _activities()
	if not activities:
		return out

	rows = frappe.get_all(
		"Daily Activities",
		filters={"name": ("in", activities)},
		fields=["auto_intel_report"],
		limit_page_length=0,
	)
	intel = [row.auto_intel_report for row in rows if row.auto_intel_report]
	if intel:
		out["Intel Report"] = [name for name in intel if frappe.db.exists("Intel Report", name)]
	return out


def cleanup_review_rows() -> int:
	"""Delete review-queue rows the extraction engine created from sample activities."""
	activities = _activities()
	if not activities:
		return 0
	removed = 0
	for doctype in ("Data Review Queue", "Entity Match Candidate", "Data Change Log"):
		rows = frappe.get_all(
			doctype,
			filters={"source_activity": ("in", activities)},
			pluck="name",
			limit_page_length=0,
		)
		for name in rows:
			frappe.delete_doc(doctype, name, force=1, ignore_permissions=True)
			removed += 1
	return removed


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
def _ensure_reference_data() -> None:
	"""The dataset leans on the seeded lookups; make sure they are there."""
	from evaluation.setup import seed_reference_data

	seed_reference_data()
