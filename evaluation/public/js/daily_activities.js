// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// Client script for Daily Activities - Activity Processing Engine integration.

frappe.ui.form.on("Daily Activities", {
	refresh: function (frm) {
		// show the extraction summary once the engine has processed the document
		if (frm.doc.entity_extraction_done) {
			frm.set_df_property("extraction_summary", "hidden", 0);
			if (frm.doc.extraction_summary) {
				frm.dashboard.set_message(
					`<span class="indicator indicator-info">${__("Entities extracted")}</span> ${frm.doc.extraction_summary}`,
					true
				);
			}
		}

		// manual re-run of the entity extraction on a submitted observation
		if (!frm.is_new() && frm.doc.docstatus === 1) {
			frm.add_custom_button(
				__("Extract and review entities"),
				function () {
					frappe
						.call({
							method: "evaluation.activity_processing_engine.reprocess_activity",
							args: { activity: frm.doc.name },
							freeze: true,
							freeze_message: __("Extracting entities from the observation..."),
						})
						.then(function (r) {
							if (!r.message) return;
							frm.refresh();
							frappe.msgprint({
								title: __("Extraction complete"),
								message: r.message.summary || __("Entities extracted."),
								indicator: "green",
							});
						});
				},
				__("Processing")
			);
		}

		// open the observed unit
		if (frm.doc.military_division) {
			frm.add_custom_button(
				__("View observed unit"),
				function () {
					frappe.set_route("Form", "Force Arrangement", frm.doc.military_division);
				},
				__("Units")
			);
		}
	},

	before_save: function (frm) {
		if (
			frm.doc.start_of_event &&
			frappe.datetime.get_date_diff(frm.doc.start_of_event, frappe.datetime.now_date()) > 0
		) {
			frappe.throw(__("The observation date cannot be in the future."));
		}
	},

	military_division: function (frm) {
		if (!frm.doc.military_division) return;
		frappe.call({
			method: "frappe.client.get_value",
			args: {
				doctype: "Force Arrangement",
				fieldname: ["current_posture", "governorate_name", "directorate_name", "evaluation_unit"],
				filters: { name: frm.doc.military_division },
			},
			callback: function (r) {
				if (!r.message) return;
				if (!frm.doc.governorate_name && r.message.governorate_name) {
					frm.set_value("governorate_name", r.message.governorate_name);
				}
				if (!frm.doc.directorate_name && r.message.directorate_name) {
					frm.set_value("directorate_name", r.message.directorate_name);
				}
				if (!frm.doc.evaluation_unit && r.message.evaluation_unit) {
					frm.set_value("evaluation_unit", r.message.evaluation_unit);
				}
			},
		});
	},
});
