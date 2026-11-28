# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Immutable audit trail for every automatic integration decision.

Writes :class:`Data Change Log` rows.  A logging failure must never break the
caller, and must never roll back the caller's transaction - it is reported in
the Error Log instead.
"""

from __future__ import annotations

import frappe

#: fields written to Data Change Log; kept in one place so the log stays valid
#: even when the caller passes extra context.
LOG_FIELDS = (
	"entity_type",
	"entity_name",
	"action",
	"source_activity",
	"source_doctype",
	"source_name",
	"old_value",
	"new_value",
	"changed_by",
	"decision",
	"notes",
)


def log_change(
	entity_type: str,
	entity_name: str,
	action: str,
	source_activity: str | None = None,
	source_doctype: str | None = None,
	source_name: str | None = None,
	old_value: str | None = None,
	new_value: str | None = None,
	changed_by: str | None = None,
	decision: str | None = None,
	notes: str | None = None,
) -> str | None:
	"""Insert one Data Change Log row and return its name.

	``entity_type`` must be one of the DocType's options (Personality, Location,
	Force Unit, Organization, Event, Other) and ``action`` one of its allowed
	values; invalid values are rejected by Frappe.
	"""
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Data Change Log",
				"entity_type": entity_type,
				"entity_name": entity_name,
				"action": action,
				"source_activity": source_activity,
				"source_doctype": source_doctype,
				"source_name": source_name,
				"old_value": old_value,
				"new_value": new_value,
				"changed_by": changed_by or frappe.session.user,
				"decision": decision,
				"notes": notes,
				"timestamp": frappe.utils.now(),
			}
		)
		doc.insert(ignore_permissions=True)
		return doc.name
	except Exception:
		# Never roll back the caller: the audit trail is important, but losing the
		# business transaction because of it would be worse.
		frappe.log_error(
			title="Evaluation: audit trail write failed",
			message=frappe.get_traceback(),
		)
		return None
