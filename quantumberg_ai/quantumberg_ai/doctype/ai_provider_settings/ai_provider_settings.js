// Copyright (c) 2026, manohar and contributors
// For license information, please see license.txt

// frappe.ui.form.on("AI Provider Settings", {
// 	refresh(frm) {

// 	},
// });

frappe.ui.form.on("AI Provider Settings", {
    refresh(frm) {
        if (!frm.is_new()) {
            frm.add_custom_button("Test Connection", () => {
                frappe.call({
                    method: "quantumberg_ai.services.provider.test_provider",
                    args: {
                        name: frm.doc.name
                    },
                    freeze: true,
                    freeze_message: __("Testing AI provider..."),
                    callback(r) {
                        if (r.message && r.message.success) {
                            frappe.show_alert({
                                message: r.message.message,
                                indicator: "green"
                            });
                        }
                    }
                });
            });
        }
    }
});
