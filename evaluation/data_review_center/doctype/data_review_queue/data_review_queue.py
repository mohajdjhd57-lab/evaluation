# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Data Review Queue - extracted data waiting for a human decision."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class DataReviewQueue(Document):
	def validate(self):
		if not self.created_on:
			self.created_on = frappe.utils.now()
		if not self.status:
			self.status = "Pending Review"
		if self.status != "Pending Review" and not self.decided_on:
			# a queue item can only leave "Pending Review" through decide_review()
			self.decided_on = frappe.utils.now()

	def on_update(self):
		if self.has_value_changed("status") and self.status != "Pending Review":
			frappe.msgprint(
				_("Review decisions should be recorded with the review centre action."),
				indicator="orange",
				alert=True,
			)
