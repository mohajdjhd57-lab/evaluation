// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// Client script for Target - CARVER analysis, status log and priority score.

frappe.ui.form.on("Target", {
	refresh: function (frm) {
		// computed fields are always read-only in the form
		frm.set_df_property("priority_score", "read_only", 1);
		frm.set_df_property("priority_range", "read_only", 1);

		// time sensitive targets keep a locked priority range
		if (frm.doc.is_tst) {
			frm.set_df_property("priority_range", "read_only", 1);
		}

		// open the intel report this target came from
		if (frm.doc.intel_source) {
			frm.add_custom_button(
				__("View source intel report"),
				function () {
					frappe.set_route("Form", "Intel Report", frm.doc.intel_source);
				},
				__("Intel")
			);
		}

		if (!frm.is_new()) {
			frm.add_custom_button(__("Refresh priority"), function () {
				frappe
					.call({
						method: "evaluation.targeting.doctype.target.target.refresh_priority",
						args: { target: frm.doc.name },
						freeze: true,
					})
					.then(function (r) {
						if (!r.message) return;
						frm.set_value("priority_score", r.message.priority_score);
						frm.set_value("priority_range", r.message.priority_range);
						frappe.show_alert({
							message: __("Priority score: {0} ({1})", [
								r.message.priority_score,
								r.message.priority_range,
							]),
							indicator: "green",
						});
					});
			});
		}
	},

	target_type: function (frm) {
		if (!frm.doc.target_type) return;
		frappe.db.get_value("Target Type", frm.doc.target_type, "is_tst").then(function (r) {
			if (r.message && r.message.is_tst) {
				frm.set_value("is_tst", 1);
				if (frm.doc.priority_range === "Low" || frm.doc.priority_range === "Medium") {
					frm.set_value("priority_range", "High");
				}
			}
		});
	},
});
