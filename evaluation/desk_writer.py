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


def save_standard_doc(doctype: str, name: str, values: dict, *, update: bool = True) -> str:
	"""Create ``name`` with ``values``, or update it when it already exists.

	Returns ``"created"`` or ``"updated"`` so builders can report counts.

	Raises ``frappe.ValidationError`` carrying the doctype, the document name and the
	original exception when the write fails. The error is also written to the Error Log,
	because during ``bench migrate`` the traceback alone is easy to lose in the noise.
	"""
	try:
		if update and frappe.db.exists(doctype, name):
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
