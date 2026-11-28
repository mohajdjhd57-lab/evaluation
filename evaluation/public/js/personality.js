// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// Client script for Personality - verification status and linked observations.

frappe.ui.form.on("Personality", {
	refresh: function (frm) {
		if (frm.doc.verification_status) {
			const status_color =
				{
					Unverified: "orange",
					"Under Review": "blue",
					Verified: "green",
				}[frm.doc.verification_status] || "grey";
			frm.dashboard.set_message(
				`<span class="indicator indicator-${status_color}">${__("Verification")}: ${
					frm.doc.verification_status
				}</span>`,
				true
			);
		}

		// the engine records person/activity links as timeline comments, so search
		// the observation text for the person's name
		if (!frm.is_new() && frm.doc.personality_name) {
			frm.add_custom_button(
				__("Observations mentioning this person"),
				function () {
					frappe.set_route("List", "Daily Activities", {
						text_summary: ["like", `%${frm.doc.personality_name}%`],
					});
				},
				__("Observations")
			);
		}
	},
});
