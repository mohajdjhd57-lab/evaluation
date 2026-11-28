# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
from frappe.utils.nestedset import NestedSet

from evaluation.evaluation.mixins import MasterRecord


class TargetCategory(MasterRecord, NestedSet):
	"""Controller for Target Category."""

	title_field = "category_name"
