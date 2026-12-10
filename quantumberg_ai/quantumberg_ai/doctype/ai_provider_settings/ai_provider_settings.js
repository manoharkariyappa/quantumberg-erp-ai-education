// Copyright (c) 2026, manohar and contributors
// For license information, please see license.txt

frappe.ui.form.on("AI Provider Settings", {
    refresh(frm) {
        const currentModel = frm.doc.model_name;
        frm.set_df_property("model_name", "options", currentModel ? `\n${currentModel}` : "");

        if (!frm.is_new()) {
            frm.add_custom_button("Fetch Models", () => {
                if (frm.is_dirty()) {
                    frappe.msgprint(__("Save provider changes before fetching models."));
                    return;
                }

                frappe.call({
                    method: "quantumberg_ai.services.provider.get_provider_models",
                    args: {
                        name: frm.doc.name
                    },
                    freeze: true,
                    freeze_message: __("Fetching available models..."),
                    callback(r) {
                        if (!r.message || !Array.isArray(r.message.models)) {
                            frappe.msgprint(__("Could not read the model list returned by the provider."));
                            return;
                        }

                        const models = [...r.message.models];
                        if (!models.length) {
                            frappe.msgprint(__("No generation models were returned by this provider."));
                            return;
                        }
                        if (currentModel && !models.includes(currentModel)) {
                            models.push(currentModel);
                        }
                        models.sort();
                        frm.set_df_property("model_name", "options", ["", ...models].join("\n"));
                        frm.refresh_field("model_name");
                        frappe.show_alert({
                            message: __("Loaded {0} models.", [models.length]),
                            indicator: "green"
                        });
                    }
                });
            });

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
    },

    provider_name(frm) {
        frm.set_value("model_name", "");
        frm.set_df_property("model_name", "options", "");
        frm.refresh_field("model_name");
    }
});
