// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// List view for Daily Activities - processing indicators.

frappe.listview_settings["Daily Activities"] = {
	add_fields: [
		"entity_extraction_done",
		"extraction_summary",
		"military_division",
		"start_of_event",
		"workflow_state",
	],
	get_indicator: function (doc) {
		if (doc.docstatus === 2) {
			return [__("Cancelled"), "red", "docstatus,=,2"];
		}
		if (doc.docstatus === 0) {
			return [__("Draft"), "blue", "docstatus,=,0"];
		}
		if (doc.entity_extraction_done) {
			return [__("Processed"), "green", "entity_extraction_done,=,1"];
		}
		return [__("Awaiting processing"), "orange", "entity_extraction_done,=,0"];
	},
};
