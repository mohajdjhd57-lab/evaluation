# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
from frappe.utils.nestedset import NestedSet

from evaluation.evaluation.mixins import MasterRecord


class ActivitySide(MasterRecord, NestedSet):
	"""Controller for Activity Side."""

	title_field = "side_name"
