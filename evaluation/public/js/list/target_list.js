// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// List view for Target - priority range and workflow state.

frappe.listview_settings["Target"] = {
	add_fields: ["priority_range", "priority_score", "workflow_state", "target_type", "is_tst"],
	get_indicator(doc) {
		if (doc.is_tst) {
			return [__("Time sensitive"), "red", "is_tst,=,1"];
		}
		const colors = { Critical: "red", High: "orange", Medium: "yellow", Low: "blue" };
		const priority = doc.priority_range || "Low";
		return [__(priority), colors[priority] || "gray", `priority_range,=,${priority}`];
	},
	onload(listview) {
		listview.page.add_action_item(__("Recompute priorities"), () => {
			frappe
				.call({
					method: "evaluation.targeting.doctype.target.target.recompute_all_priorities",
					freeze: true,
				})
				.then(() => listview.refresh());
		});
	},
};
