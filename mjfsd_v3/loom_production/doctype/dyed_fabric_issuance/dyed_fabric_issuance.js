frappe.ui.form.on("Dyed Fabric Issuance", {
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(
				__("Dyeing Receipt"),
				() => open_dyeing_receipt_dialog(frm),
				__("Get Items From")
			);
		}
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				__("Long Hemming"),
				() => create_long_hemming(frm),
				__("Create")
			);
		}
	},

	items_remove(frm) {
		recalc_parent_total(frm);
	}
});

frappe.ui.form.on("Dyed Fabric Issuance Item", {
	pcs(frm) {
		recalc_parent_total(frm);
	}
});

function open_dyeing_receipt_dialog(frm) {
	const have = (frm.doc.items || []).map((x) => x.dyeing_receipt_item).filter(Boolean);
	frappe.call({
		method: "mjfsd_v3.loom_production.events.create_dyed_fabric_issuance.get_issuable_rolls",
		args: { exclude: have },
		freeze: true,
		callback: (r) => {
			const rolls = r.message || [];
			if (!rolls.length) {
				frappe.msgprint(__("No rolls are left to issue on submitted Dyeing Receipts."));
				return;
			}
			const esc = frappe.utils.escape_html;
			let body = "";
			rolls.forEach((x, i) => {
				body += `<tr><td><input type="checkbox" class="dfi-roll" data-i="${i}"></td>
					<td>${esc(x.roll_no || "")}</td><td>${esc(x.item)}</td><td>${esc(x.color || "")}</td>
					<td>${esc(x.dyeing_receipt)}</td><td>${esc(x.sales_order || "")}</td>
					<td class="text-right">${format_number(x.pcs)}</td><td class="text-right">${format_number(x.weight_kg)}</td></tr>`;
			});
			const d = new frappe.ui.Dialog({
				title: __("Select Rolls from Dyeing Receipts"),
				size: "large",
				fields: [{ fieldtype: "HTML", fieldname: "rolls_html" }],
				primary_action_label: __("Add"),
				primary_action: () => {
					const chosen = [];
					d.$wrapper.find(".dfi-roll:checked").each(function () {
						chosen.push(rolls[parseInt($(this).attr("data-i"))]);
					});
					if (!chosen.length) {
						frappe.msgprint(__("Tick at least one roll."));
						return;
					}
					chosen.forEach((data) => frm.add_child("items", data));
					frm.refresh_field("items");
					recalc_parent_total(frm);
					d.hide();
				}
			});
			d.fields_dict.rolls_html.$wrapper.html(`
				<div style="overflow-x:auto"><table class="table table-bordered">
				<thead><tr><th style="width:36px"><input type="checkbox" class="dfi-all" title="${__("Select all")}"></th>
				<th>${__("Roll#")}</th><th>${__("Item")}</th><th>${__("Color")}</th><th>${__("Dyeing Receipt")}</th>
				<th>${__("Sales Order")}</th><th class="text-right">${__("Qty")}</th><th class="text-right">${__("Weight (LBS)")}</th></tr></thead>
				<tbody>${body}</tbody></table></div>`);
			d.$wrapper.find(".dfi-all").on("change", function () {
				d.$wrapper.find(".dfi-roll").prop("checked", this.checked);
			});
			d.show();
		}
	});
}

function create_long_hemming(frm) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.create_long_hemming.create_long_hemming_from_dyed_fabric_issuance",
		args: { dyed_fabric_issuance: frm.doc.name },
		freeze: true,
		callback: (r) => {
			if (!r.message) return;
			let doc = r.message;
			frappe.model.sync(doc);
			frappe.set_route("Form", doc.doctype, doc.name);
		}
	});
}

function recalc_parent_total(frm) {
	let total = 0;
	(frm.doc.items || []).forEach((row) => {
		total += flt(row.pcs);
	});
	frm.set_value("total_fabric_issued", total);
}
