# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Write the standard desk documents this app owns - and fail loudly when one cannot be written.

The builders used to catch ``Exception``, log it, and carry on. On a real bench that
turned a rejected chart into a *successful* install: ``install-app`` reported success while
the workspace pointed at documents that had never been created, and the only evidence was a
line in the Error Log. Every writer here instead raises with the doctype and the name in the
message, so a broken desk surface stops the install (or the migration) at the point of
failure.
"""

from __future__ import annotations

import frappe
from frappe import _


def _set_only_once_fields(doctype: str) -> list[str]:
	"""Fieldnames Frappe refuses to change after the first save."""
	meta = frappe.get_meta(doctype)
	getter = getattr(meta, "get_set_only_once_fields", None)
	if callable(getter):
		return [field.fieldname for field in getter()]
	return [
		field.fieldname
		for field in getattr(meta, "fields", []) or []
		if getattr(field, "set_only_once", 0) and getattr(field, "fieldname", None)
	]


def _is_empty(value) -> bool:
	return value in (None, "", 0) and not isinstance(value, bool)


def settle_immutable_fields(doctype: str, name: str, values: dict) -> dict:
	"""Write ``set_only_once`` fields that a builder has to correct, and refuse the rest.

	``Dashboard Chart.chart_type``, ``Dashboard Chart.document_type`` and
	``Notification.channel`` are ``set_only_once``: ``Document.validate_set_only_once``
	throws ``CannotChangeConstantError`` when a save changes them. A record created by an
	older version (or by a fixture) can still lack the value - a chart with no
	``chart_type`` at all - and then *every* future save of it is stuck, because the same
	validate refuses to let the builder set it either.

	So: an empty stored value is filled with a direct write, a value that is already correct
	is dropped from ``values``, and a genuine conflict raises with both values in the message
	instead of silently rewriting something the framework calls immutable.

	Returns the ``values`` to save.
	"""
	values = dict(values)
	for fieldname in _set_only_once_fields(doctype):
		if fieldname not in values:
			continue
		desired = values.pop(fieldname)
		stored = frappe.db.get_value(doctype, name, fieldname)
		if (_is_empty(stored) and _is_empty(desired)) or stored == desired:
			continue
		if not _is_empty(stored):
			frappe.throw(
				_(
					"{0} {1}: {2} is set only once and is already {3}, the builder wants {4}. "
					"Delete the record and re-run the builder (or write a patch) - it cannot be "
					"changed in place."
				).format(
					doctype, name, frappe.bold(fieldname), frappe.bold(str(stored)), frappe.bold(str(desired))
				),
				exc=frappe.ValidationError,
			)
		frappe.db.set_value(doctype, name, fieldname, desired, update_modified=False)
		frappe.logger("evaluation").info(f"Filled {doctype} {name}: {fieldname} = {desired!r}")
	return values


def _standard_value(doctype: str, current) -> str | int:
	"""The "not standard" value for ``doctype.is_standard`` (Select → ``"No"``, Check → ``0``)."""
	field = frappe.get_meta(doctype).get_field("is_standard")
	if field is not None:
		return "No" if getattr(field, "fieldtype", None) == "Select" else 0
	return 0 if isinstance(current, int) else "No"


def adopt_standard_record(doctype: str, name: str) -> bool:
	"""Take ownership of a record an earlier version exported as a *standard* document.

	Builders wrote standard records before this app stopped doing that, and Frappe exported
	them into the app tree. Such a record cannot be saved:

	* ``Report.validate`` refuses any save while the stored ``is_standard`` is ``"Yes"``
	  (*"Cannot edit a standard report"*);
	* ``Dashboard Chart.validate`` refuses when the site is not in developer mode.

	The flag is therefore cleared with a direct ``db.set_value`` **first** - validate would
	block the very edit that fixes it - and only then does the normal ``save()`` run. Called
	once per record on the first migrate after the upgrade; afterwards the stored value is
	already non-standard and this is a no-op.

	Returns ``True`` when a record was adopted.
	"""
	if not frappe.db.has_column(doctype, "is_standard"):
		return False

	current = frappe.db.get_value(doctype, name, "is_standard")
	if current in (None, 0, "", "No", "0"):
		return False

	frappe.db.set_value(
		doctype, name, "is_standard", _standard_value(doctype, current), update_modified=False
	)
	frappe.logger("evaluation").info(f"Adopted standard {doctype} {name}: now built from the specs")
	return True


def save_standard_doc(doctype: str, name: str, values: dict, *, update: bool = True) -> str:
	"""Create ``name`` with ``values``, or update it when it already exists.

	Returns ``"created"`` or ``"updated"`` so builders can report counts.

	Raises ``frappe.ValidationError`` carrying the doctype, the document name and the
	original exception when the write fails. The error is also written to the Error Log,
	because during ``bench migrate`` the traceback alone is easy to lose in the noise.
	"""
	try:
		if update and frappe.db.exists(doctype, name):
			adopt_standard_record(doctype, name)
			values = settle_immutable_fields(doctype, name, values)
			doc = frappe.get_doc(doctype, name)
			doc.update(values)
			doc.flags.ignore_permissions = True
			doc.flags.ignore_links = True
			doc.save(ignore_permissions=True)
			return "updated"

		doc = frappe.get_doc({"doctype": doctype, "name": name, **values})
		doc.flags.ignore_permissions = True
		doc.flags.ignore_links = True
		doc.insert(ignore_permissions=True, ignore_if_duplicate=True, set_name=name)
		return "created"
	except Exception as exc:  # noqa: BLE001 - re-raised immediately with context
		frappe.log_error(
			title=f"Evaluation: could not write {doctype} {name}",
			message=f"{exc}\n\nvalues: {values!r}",
		)
		raise frappe.ValidationError(
			_("Could not write {0} <b>{1}</b>: {2}").format(doctype, name, exc)
		) from exc


__all__ = ["save_standard_doc"]
