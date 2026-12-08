// 'Create Purchase Invoice' button on the job-work receipts (Sizing / Weaving / Dyeing Receipt, Long Hemming, Stitching & Finishing).
// Creates a draft Purchase Invoice of the receipt's supplier with the matching charge item (see receipt_purchase_invoice.py).
// This one file is loaded for all five doctypes, so register the handlers only once.
if (!frappe._receipt_pinv_loaded) {
	frappe._receipt_pinv_loaded = 1;
	["Sizing Receipt", "Weaving Receipt", "Dyeing Receipt", "Long Hemming", "Stitching and Finishing"].forEach((dt) => {
		frappe.ui.form.on(dt, {
			refresh(frm) {
				if (frm.doc.docstatus !== 1) {
					return;
				}
				frm.add_custom_button(__("Create Purchase Invoice"), () => {
					frappe.call({
						method: "mjfsd_v3.loom_production.events.receipt_purchase_invoice.make_purchase_invoice",
						args: { doctype: frm.doctype, name: frm.doc.name },
						freeze: true,
						callback: (r) => {
							if (r.message) {
								frappe.show_alert({ message: __("Draft Purchase Invoice {0} created", [r.message]), indicator: "green" });
								frappe.set_route("Form", "Purchase Invoice", r.message);
							}
						}
					});
				}).addClass("btn-primary");
			}
		});
	});
}
