# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Insert, patch and remove the sample dataset.

The loader is deliberately dumb: all the judgement lives in the declarations and
in :mod:`evaluation.experimental_data.coverage`.  It walks the DocTypes in the order
:func:`evaluation.experimental_data.dataset.order` computed from the links, inserts
what is missing, applies the workflow transitions each record asks for, and then
patches the two-way links that could not be written on the first pass.

Three properties matter:

**Idempotent** - a record is found again through its business key
(:func:`evaluation.experimental_data.meta.derive_match`), so running the loader twice
creates nothing twice.

**Resumable** - a failure names the record, the DocType and the field, so the
declaration can be fixed and the loader re-run without cleaning up by hand.

**Reversible** - :func:`delete_sample_data` removes what the declarations
describe, in reverse order, including the documents the activity engine created
as a side effect.
"""

from __future__ import annotations

import frappe

from evaluation.experimental_data import meta as meta_module
from evaluation.experimental_data.dataset import (
	AUDIT_DOCTYPES,
	DEFERRED_LINKS,
	RECORDS,
	deletion_order,
	order,
)
from evaluation.experimental_data.meta import derive_match


class SampleDataError(frappe.ValidationError):
	"""A declared record could not be created, with the declaration in the message."""


# ---------------------------------------------------------------------------
# Reference resolution
# ---------------------------------------------------------------------------
class _Unresolved(Exception):
	"""A ``@key`` whose document is not on the site (yet)."""


def _resolve(value, index: dict[str, str], where: str):
	"""Replace ``"@key"`` with the docname that key resolved to.

	Strict: an unknown key is a defect in the declaration and raises.
	"""
	return _walk(value, index, where, strict=True)


def _resolve_lenient(value, index: dict[str, str], where: str):
	"""Like :func:`_resolve`, but an unknown key means "that document is not here".

	Used when *looking a record up* rather than writing it: on an empty or partly
	loaded site the parent of a record is simply absent, and the right answer is
	"not found", not a traceback.
	"""
	return _walk(value, index, where, strict=False)


def _walk(value, index: dict[str, str], where: str, strict: bool):
	if isinstance(value, str):
		if not value.startswith("@"):
			return value
		key = value[1:]
		if key in index:
			return index[key]
		if strict:
			raise SampleDataError(f"{where}: unknown sample key '@{key}'")
		raise _Unresolved(f"{where}: '@{key}' is not on this site")
	if isinstance(value, (list, tuple)):
		return [_walk(item, index, where, strict) for item in value]
	if isinstance(value, dict):
		return {key: _walk(item, index, where, strict) for key, item in value.items()}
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
	"""The lookup filter for one record, or ``None`` when it cannot be on the site.

	A business key may contain a link (a Threat Assessment is keyed by its sector,
	a Casualty Report by its force). When the parent is absent the child cannot
	exist either, so an unresolved reference returns ``None`` instead of raising:
	``verify`` reports it missing and ``delete`` skips it.
	"""
	match = derive_match(meta, record)
	if not match:
		return None
	try:
		return _resolve_lenient(match, index, f"{doctype}._match")
	except _Unresolved:
		return None


def survey() -> tuple[dict[str, str], list[str], dict[str, dict]]:
	"""Walk the dataset in insertion order and find every record on this site.

	Returns ``(index, missing, counts)``:

	* ``index`` - ``sample key -> docname`` for the records that are there
	* ``missing`` - ``"DocType [key]"`` for the ones that are not
	* ``counts`` - ``{doctype: {"expected": n, "found": m}}``

	This is the single read path behind :func:`verify_sample_data` and
	:func:`delete_sample_data`; both used to walk the dataset themselves, and both
	walked it in a way that a keyed-by-link match could not survive.
	"""
	index: dict[str, str] = {}
	missing: list[str] = []
	counts: dict[str, dict] = {}

	for doctype in order():
		meta = meta_module.get_meta(doctype)
		if meta.istable:
			continue
		expected = found = 0
		for record in RECORDS[doctype]:
			key = record["_key"]
			expected += 1
			match = _match_for(meta, record, index, doctype)
			name = frappe.db.get_value(doctype, match, "name") if match else None
			if name:
				index[key] = name
				found += 1
			else:
				missing.append(f"{doctype} [{key}]")
		counts[doctype] = {"expected": expected, "found": found}

	return index, missing, counts


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
#: masters that belong to the framework, not to this app: a site may legitimately
#: be missing one (a currency that is not enabled yet), and that is not a reason to
#: refuse to load sample data
FRAMEWORK_MASTERS = {"Currency", "Country", "Language", "User", "Role"}


def create_experimental_data(verbose: bool = False, commit: bool = True, ensure_core: bool = True) -> dict:
	"""Create every declared experimental document.  Returns a summary.

	The experimental layer *depends on* the core layer (the reference tables) but
	never replaces it: with ``ensure_core`` the missing core rows are created first
	through :func:`evaluation.core_data.ensure_core_data`, without it a site whose
	core data is absent is refused with the command that fixes it.
	"""
	_check_declarations()
	_check_site_meta()
	_core_state(ensure_core, verbose)

	index: dict[str, str] = {}
	created: dict[str, int] = {}
	existing: dict[str, int] = {}
	fresh: set[str] = set()

	# One transaction for the whole dataset: a failure must leave the site exactly as it
	# was.  Committing per DocType (what this did until bench run 10) left twenty
	# DocTypes behind after an error and made the next `create` lie about what it found.
	try:
		for doctype in order():
			meta = meta_module.get_meta(doctype)
			if meta.istable:
				continue
			try:
				created[doctype], existing[doctype], keys = _create_doctype(doctype, meta, index)
			except Exception as exc:  # noqa: BLE001 - re-raised with context below
				raise SampleDataError(f"{doctype}: {exc}") from exc
			fresh |= keys
			if verbose and (created[doctype] or existing[doctype]):
				print(f"  {doctype:32} {created[doctype]:>3} created, {existing[doctype]:>3} already there")

		# deferred links and held-back child rows need every document to exist
		patched = apply_patches(index)

		# workflow actions, submits and cancels come last: their hooks write documents
		# of their own (an intel report, a target, review-queue rows) and read fields
		# only the patch pass can fill in
		transitioned = _apply_declared_states(index, fresh)
		if verbose and transitioned:
			print(f"\nExperimental data: {transitioned} document(s) submitted, approved or cancelled")
	except Exception:
		frappe.db.rollback()
		raise

	if commit:
		frappe.db.commit()

	summary = {
		"created": {key: value for key, value in created.items() if value},
		"existing": {key: value for key, value in existing.items() if value},
		"patched": patched,
		"transitioned": transitioned,
		"documents": sum(created.values()),
		"doctypes": len([key for key, value in created.items() if value]),
	}
	if verbose:
		print(
			f"\nExperimental data: {summary['documents']} document(s) created, "
			f"{sum(existing.values())} already present"
		)
	return summary


def _check_site_meta() -> None:
	"""Refuse to write a field this site's registry does not know.

	Frappe's ``get_valid_dict`` only serialises fields that are in the site's meta, so an
	unknown field is *dropped silently* and the failure surfaces later, somewhere else:
	``Governorate`` had no ``governorate_name`` in the registry on ``frappe.com`` (a stale
	registry or a skipped ``migrate``), the autoname therefore had nothing to build a name
	from, and the loader stopped with ``No Label is required`` - which names no field, no
	fix and no cause.
	"""
	from evaluation.health import field_drift  # noqa: PLC0415 - keeps this module app-free

	missing: list[str] = []
	for doctype in order():
		spec = meta_module.get_meta(doctype)
		if spec.istable:
			continue
		site = [field.fieldname for field in frappe.get_meta(doctype).fields]
		declared = [field.fieldname for field in spec.fields]
		missing.extend(f"{doctype}.{name}" for name in field_drift(declared, site))
		if spec.nsm_parent_field and spec.nsm_parent_field not in site:
			missing.append(f"{doctype}.{spec.nsm_parent_field}")
	if missing:
		raise SampleDataError(
			"this site's DocType registry is older than the app\n"
			f"  missing field(s): {', '.join(missing[:10])}"
			f"{' ...' if len(missing) > 10 else ''}\n"
			"  fix: bench --site <site> execute evaluation.health.resync_doctypes"
		)


def _check_declarations() -> None:
	"""Refuse to write half a dataset: the declarations must be complete first."""
	from evaluation.experimental_data.coverage import check

	report = check(RECORDS)
	if not report.ok:
		details = "\n".join(str(finding) for finding in report.errors[:20])
		raise SampleDataError(
			f"the sample dataset is incomplete - run scripts/experimental_data_report.py:\n{details}"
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


def _declared_name(meta, values: dict) -> str | None:
	"""The docname a ``autoname: "field:<name>"`` DocType would build, computed here.

	Frappe builds it from the DocType record in *its* registry, and that record can
	disagree with the JSON the app ships: on ``frappe.com`` the load stopped on
	``Governorate`` with ``No Label is required``, because that registry looked for a
	field called ``label`` and got none - a message that names neither the DocType nor
	the field.  The declared value is the same either way, so the loader sets the name
	itself; ``insert`` keeps a name that is already set.

	Series-named DocTypes return ``None``: their name has to come from Frappe's counter.
	"""
	if not (meta.autoname or "").startswith("field:"):
		return None
	value = values.get(meta.autoname[6:])
	if not value or not isinstance(value, str):
		return None
	return value.strip()


def _create_doctype(doctype: str, meta, index: dict[str, str]) -> tuple[int, int, set[str]]:
	created = existing = 0
	fresh: set[str] = set()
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
			name = _declared_name(meta, values)
			if name:
				# name it exactly as the DocType's own autoname would.  ``insert`` keeps
				# a name that is already set, so this is identical on a healthy site and
				# survives one whose registry disagrees with the file (see the docstring).
				doc.name = name
			doc.flags.ignore_permissions = True
			doc.insert()
		except Exception as exc:  # noqa: BLE001 - the caller adds the doctype
			raise SampleDataError(f"[{key}] {exc}") from exc
		index[key] = doc.name
		fresh.add(key)
		created += 1
	return created, existing, fresh


def _apply_declared_states(index: dict[str, str], fresh: set[str]) -> int:
	"""Run the declared workflow actions, submits and cancels, after every insert.

	A record is only transitioned when *this run* created it, so a second ``create``
	cannot replay a transition that has already happened (Frappe would answer "no
	transition from state X with action Y").
	"""
	transitioned = 0
	for doctype in order():
		meta = meta_module.get_meta(doctype)
		if meta.istable:
			continue
		for record in RECORDS[doctype]:
			key = record["_key"]
			if key not in fresh:
				continue
			if record.get("_docstatus") is None and not record.get("_actions"):
				continue
			name = index.get(key)
			if not name or not frappe.db.exists(doctype, name):
				continue
			try:
				doc = frappe.get_doc(doctype, name)
				doc.flags.ignore_permissions = True
				_apply_states(doc, record)
				transitioned += 1
			except Exception as exc:  # noqa: BLE001 - re-raised with the record key
				raise SampleDataError(f"{doctype} [{key}]: {exc}") from exc
	return transitioned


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
def delete_experimental_data(verbose: bool = False, commit: bool = True) -> dict:
	"""Remove what :func:`create_experimental_data` created, and its side effects.

	Only documents the dataset declares are touched, matched by business key; core
	reference rows are never candidates, so this cannot empty the reference tables.

	Two framework constraints decide the order, and both bite only on a bench:

	* ``delete_doc`` refuses a submitted document **even with** ``force=1**
	  (``check_permission_and_not_submitted`` ignores ``force``), so anything the
	  dataset submitted or approved through a workflow is cancelled first.
	* ``NestedSet.on_trash`` refuses a node that still has children, so each tree is
	  walked leaf first (see :func:`evaluation.experimental_data.dataset.deletion_order`).

	A document that cannot be removed - typically a row a human linked to afterwards -
	is reported and skipped instead of aborting the run, so a half-deleted dataset can
	still be retried.
	"""
	deleted: dict[str, int] = {}
	skipped: list[tuple[str, str, str]] = []

	# identities are resolved in insertion order, because a child's business key may
	# point at its parent's docname; deletion then runs the other way round
	index, _missing, _counts = survey()

	# documents the activity engine raised from the observations are the most
	# derived rows on the site, so they go before anything that points at them
	for doctype, names in _generated_names(index).items():
		for name in names:
			if _delete_one(doctype, name, skipped):
				deleted[doctype] = deleted.get(doctype, 0) + 1

	# the extraction engine's rows hang off the observations too; they have to be found
	# while the activities still exist (``_activities`` reads docnames from the site)
	for doctype, count in cleanup_review_rows(skipped).items():
		deleted[doctype] = deleted.get(doctype, 0) + count

	for doctype in reversed(order()):
		meta = meta_module.get_meta(doctype)
		if meta.istable:
			continue
		for record in deletion_order(doctype):
			name = index.get(record["_key"])
			if not name:
				continue
			if _delete_one(doctype, name, skipped):
				deleted[doctype] = deleted.get(doctype, 0) + 1
		if commit:
			frappe.db.commit()

	total = sum(deleted.values())
	if verbose:
		print(f"Experimental data: {total} document(s) deleted")
		for doctype, name, reason in skipped:
			print(f"  skipped {doctype} {name}: {reason}")
		left = orphans()
		if left:
			print("  rows left in the experimental DocTypes that no declaration matches:")
			for doctype, names in left.items():
				print(f"    {doctype}: {', '.join(names)}")
	return deleted


def _delete_one(doctype: str, name: str, skipped: list[tuple[str, str, str]]) -> bool:
	"""Delete one document, cancelling it first when it is submitted."""
	if not name or not frappe.db.exists(doctype, name):
		return False
	try:
		doc = frappe.get_doc(doctype, name)
		if doc.meta.is_submittable and doc.docstatus == 1:
			# ``delete_doc`` rejects submitted rows whatever ``force`` says
			doc.flags.ignore_permissions = True
			doc.cancel()
		frappe.delete_doc(
			doctype,
			name,
			force=1,
			ignore_permissions=True,
			# the two audit DocTypes raise from on_trash by design; ``force`` does not
			# skip that, only this flag does - see dataset.AUDIT_DOCTYPES
			ignore_on_trash=doctype in AUDIT_DOCTYPES,
		)
	except Exception as exc:  # noqa: BLE001 - one stuck row must not strand the rest
		reason = str(exc).strip().splitlines()
		skipped.append((doctype, name, reason[0] if reason else exc.__class__.__name__))
		return False
	return True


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


def orphans(limit: int = 20) -> dict[str, list[str]]:
	"""Rows in the experimental DocTypes that no declared record matches.

	They are what a *failed* load used to leave behind, before the loader became one
	transaction - and, on an older site, what a test run or a human may have left. The
	list is read-only: ``delete`` does not touch those rows and must not, because a
	person's own document looks exactly the same from here.

	Core DocTypes are skipped (their rows are the app's reference data, not orphans) and
	so are the documents the submit hooks raise (they have no declared key by design).
	"""
	from evaluation.core_data import is_core_doctype  # noqa: PLC0415

	index, _missing, _counts = survey()
	generated = {name for names in _generated_names(index).values() for name in names}
	found: dict[str, list[str]] = {}
	for doctype in order():
		meta = meta_module.get_meta(doctype)
		if meta.istable or is_core_doctype(doctype):
			continue
		declared = {index[record["_key"]] for record in RECORDS[doctype] if record["_key"] in index}
		names = frappe.get_all(doctype, pluck="name", limit_page_length=0)
		extra = sorted(name for name in names if name not in declared and name not in generated)
		if extra:
			found[doctype] = extra[:limit]
	return found


def _generated_names(index: dict[str, str]) -> dict[str, list[str]]:
	"""Intel reports and targets the activity submit hook raised.

	They carry no sample key, so they are found through the fields the hook writes
	back onto the observation: ``auto_intel_report`` always, and ``linked_target``
	when ``_make_target`` had to create one (a declared activity with
	``generates_target`` and no target to point at).
	"""
	out: dict[str, list[str]] = {}
	activities = _activities()
	if not activities:
		return out

	rows = frappe.get_all(
		"Daily Activities",
		filters={"name": ("in", activities)},
		fields=["auto_intel_report", "linked_target"],
		limit_page_length=0,
	)
	intel = [row.auto_intel_report for row in rows if row.auto_intel_report]
	if intel:
		out["Intel Report"] = [name for name in intel if frappe.db.exists("Intel Report", name)]

	declared_targets = {index[row["_key"]] for row in RECORDS["Target"] if row["_key"] in index}
	raised = {
		row.linked_target
		for row in rows
		if row.linked_target
		and row.linked_target not in declared_targets
		and frappe.db.exists("Target", row.linked_target)
	}
	if raised:
		out["Target"] = sorted(raised)
	return out


def cleanup_review_rows(skipped: list[tuple[str, str, str]] | None = None) -> dict[str, int]:
	"""Delete review-queue rows the extraction engine created from sample activities."""
	skipped = skipped if skipped is not None else []
	activities = _activities()
	if not activities:
		return {}
	removed: dict[str, int] = {}
	for doctype in ("Data Review Queue", "Entity Match Candidate", "Data Change Log"):
		rows = frappe.get_all(
			doctype,
			filters={"source_activity": ("in", activities)},
			pluck="name",
			limit_page_length=0,
		)
		for name in rows:
			if _delete_one(doctype, name, skipped):
				removed[doctype] = removed.get(doctype, 0) + 1
	return removed


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
def _core_state(ensure_core: bool, verbose: bool) -> None:
	"""Make sure the core layer is present before writing experimental documents."""
	from evaluation.core_data import ensure_core_data, missing_core, status  # noqa: PLC0415

	missing = missing_core()
	if missing and not ensure_core:
		raise SampleDataError(
			"core data is missing ("
			+ ", ".join(missing[:3])
			+ (", ...)" if len(missing) > 3 else ")")
			+ " - run `bench --site <site> migrate`, or pass ensure_core=True"
		)
	if missing:
		if verbose:
			print(f"  core data: seeding {len(missing)} missing reference table(s)")
		ensure_core_data()
	if verbose:
		summary = status()
		print(
			f"  core data: {summary['core_doctypes']} reference tables, "
			f"{summary['core_rows']} rows (not experimental - never deleted by this module)"
		)


# ---------------------------------------------------------------------------
# Historical names
# ---------------------------------------------------------------------------
#: the commands used to be called "sample data"; a bench recipe that already exists
#: in somebody's notes keeps working
create_sample_data = create_experimental_data
delete_sample_data = delete_experimental_data
