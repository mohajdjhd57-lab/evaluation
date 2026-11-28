# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Entity Match Candidate - a possible match shown to the reviewer."""

from __future__ import annotations

from frappe.model.document import Document


class EntityMatchCandidate(Document):
	"""Read-mostly record; matching is scored by the Activity Processing Engine."""
