// 'Get Items from' dropdown on Purchase Invoice: pick one or many submitted, not-yet-billed receipts of the invoice's supplier
// (Sizing / Weaving / Dyeing Receipt = LBS, Long Hemming / Stitching & Finishing = Pcs). One item row per receipt, with the
// receipt name in Receipt Reference (custom_receipt_reference).
const RECEIPT_SOURCES = [
	["Sizing Receipt", __("Sizing Receipt")],
	["Weaving Receipt", __("Weaving Receipt")],
	["Dyeing Receipt", __("Dyeing Receipt")],
	["Long Hemming", __("Long Hemming")],
	["Stitching and Finishing", __("Stitching & Finishing")]
];

frappe.ui.form.on("Purchase Invoice", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0) {
			return;
		}
		RECEIPT_SOURCES.forEach(([dt, label]) => {
			frm.add_custom_button(label, () => pick_receipts(frm, dt, label), __("Get Items from"));
		});
	}
});

function pick_receipts(frm, doctype, label) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.receipt_purchase_invoice.get_billable_receipts",
		args: { doctype: doctype, supplier: frm.doc.supplier || null },
		freeze: true,
		callback: (r) => {
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No submitted {0} found{1} that are not already on a Purchase Invoice.", [
					label, frm.doc.supplier ? " " + __("for {0}", [frm.doc.supplier]) : ""
				]));
				return;
			}
			const d = new frappe.ui.Dialog({
				title: __("Get Items from {0}", [label]),
				fields: [
					{
						fieldname: "receipts",
						fieldtype: "MultiCheck",
						label: __("Select {0}", [label]),
						columns: 1,
						options: rows.map((x) => ({
							label: `${x.name} | ${x.date || ""} | ${x.supplier || ""} | ${flt(x.qty).toFixed(2)} ${x.uom} @ ${flt(x.rate).toFixed(2)}`,
							value: x.name,
							checked: 0
						}))
					}
				],
				primary_action_label: __("Get Items"),
				primary_action(values) {
					const names = values.receipts || [];
					if (!names.length) {
						frappe.msgprint(__("Select at least one {0}.", [label]));
						return;
					}
					frappe.call({
						method: "mjfsd_v3.loom_production.events.receipt_purchase_invoice.get_receipt_lines",
						args: { doctype: doctype, names: names },
						freeze: true,
						callback: (res) => {
							const have = new Set((frm.doc.items || []).map((i) => i.custom_receipt_reference).filter(Boolean));
							(res.message || []).forEach((line) => {
								if (have.has(line.custom_receipt_reference)) {
									return;
								}
								if (!frm.doc.supplier && line.supplier) {
									frm.set_value("supplier", line.supplier);
								}
								// drop the empty first row of a fresh invoice
								const first = (frm.doc.items || [])[0];
								const row = first && !first.item_code ? first : frm.add_child("items");
								Promise.resolve(frappe.model.set_value(row.doctype, row.name, "item_code", line.item_code)).then(() => {
									setTimeout(() => {
										frappe.model.set_value(row.doctype, row.name, "uom", line.uom);
										frappe.model.set_value(row.doctype, row.name, "qty", line.qty);
										frappe.model.set_value(row.doctype, row.name, "rate", line.rate);
										frappe.model.set_value(row.doctype, row.name, "custom_receipt_reference", line.custom_receipt_reference);
									}, 300);
								});
							});
							frm.refresh_field("items");
							d.hide();
						}
					});
				}
			});
			d.show();
		}
	});
}
