# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Data Review Decision - one immutable record per reviewed item."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class DataReviewDecision(Document):
	def validate(self):
		if not self.decided_on:
			self.decided_on = frappe.utils.now()
		if not self.decided_by:
			self.decided_by = frappe.session.user
		if self.decision not in ("Approved", "Rejected", "Merged", "Archived"):
			frappe.throw(_("Invalid review decision: {0}").format(self.decision))

	def on_trash(self):
		frappe.throw(
			_("Review decisions cannot be deleted; they are part of the audit trail."),
			frappe.PermissionError,
		)
