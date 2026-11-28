// Copyright (c) 2026, Aljahmi and contributors
// For license information, please see license.txt
// Client script for Force Arrangement - the observed unit and its observations.

frappe.ui.form.on("Force Arrangement", {
	refresh: function (frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(
			__("Observations for this unit"),
			function () {
				frappe.set_route("List", "Daily Activities", {
					military_division: frm.doc.name,
				});
			},
			__("Observations")
		);
	},
});
