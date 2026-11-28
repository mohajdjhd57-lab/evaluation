# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Data Change Log - the append-only audit trail of the review centre."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class DataChangeLog(Document):
	def validate(self):
		if not self.timestamp:
			self.timestamp = frappe.utils.now()
		if not self.changed_by:
			self.changed_by = frappe.session.user

	def on_trash(self):
		# the audit trail must never be deleted
		frappe.throw(
			_("Audit log entries cannot be deleted; the historical record must stay intact."),
			frappe.PermissionError,
		)
