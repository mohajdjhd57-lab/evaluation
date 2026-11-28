# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
from frappe.utils.nestedset import NestedSet

from evaluation.evaluation.mixins import MasterRecord


class MilitaryDivisions(MasterRecord, NestedSet):
	"""Controller for Military Divisions."""

	title_field = "military_divisions_name"
