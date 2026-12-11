// Yarn Dyed contract: only the yarn lots are shown
const YARN_HIDE_PARENT = [
	"status", "light_source", "process_type", "section_break_totals", "total_issue_qty", "total_received_qty",
	"section_break_1", "total_rolls_issued", "total_weight_issued_kg", "column_break_2", "total_rolls_received",
	"total_weight_received_kg", "column_break_3", "balance_qty", "balance_rolls", "balance_weight_kg"
];

function apply_contract_type(frm) {
	const yarn = frm.doc.contract_type === "Yarn Dyed";
	YARN_HIDE_PARENT.forEach((f) => frm.toggle_display(f, !yarn));
}

frappe.ui.form.on("Dyeing Contract", {
	contract_type(frm) {
		apply_contract_type(frm);
	},
	refresh(frm) {
		apply_contract_type(frm);
		const yarn_dyed = frm.doc.contract_type === "Yarn Dyed";
		if (frm.doc.docstatus === 0 && !yarn_dyed) {
			frm.add_custom_button(__("Sales Order"), () => get_items_from_sales_orders(frm), __("Get Items From"));
		}
		if (frm.doc.docstatus === 1 && yarn_dyed) {
			frm.add_custom_button(__("Issue Yarn"), () => issue_yarn_dialog(frm)).addClass("btn-primary");
			frm.add_custom_button(__("Create Dyeing Receipt"), () => create_dyeing_receipt(frm));
		} else if (frm.doc.docstatus === 1) {
			// "Create Dyeing Receipt": same "create a prefilled draft and route to
			// it" pattern already used by Weaving Contract's own "Weaving
			// Receipt" button, reusing Dyeing Receipt's existing
			// Get-Items-From-Dyeing-Contract row-building logic so both
			// paths stay consistent.
			// Issue Fabric: a Fabric Issuance Entry prefilled with this contract's rows (pick the rolls there, then submit)
			frm.add_custom_button(__("Issue Fabric"), () => issue_fabric(frm)).addClass("btn-primary");
			frm.add_custom_button(__("Create Dyeing Receipt"), () => create_dyeing_receipt(frm));
			// Self-heals Issued Qty/Rolls/Weight from a live query against
			// actually-submitted Stock Entries every time this form loads
			// (fabric is issued through Fabric Issuance Entry now).
			sync_issued_totals(frm);
		}
	}
});

// Get Items from Sales Order: pick one or several submitted Sales Orders; every row with a Color and some AB Qty
// still unassigned is added. The qty goes into Solid / Stripe / Yarn Dyed by the Dyeing Type on the Towel Costing Sheet.
function get_items_from_sales_orders(frm) {
	new frappe.ui.form.MultiSelectDialog({
		doctype: "Sales Order",
		target: frm,
		setters: { customer: null, transaction_date: null },
		add_filters_group: 1,
		get_query() {
			return { filters: { docstatus: 1 } };
		},
		action(selections) {
			if (!selections || !selections.length) {
				return;
			}
			frappe.call({
				method: "mjfsd_v3.loom_production.events.create_dyeing_contract.get_items_from_sales_orders",
				args: { sales_orders: selections },
				freeze: true,
				callback: (r) => {
					const rows = r.message || [];
					const have = new Set((frm.doc.items || []).map((x) => x.sales_order_item).filter(Boolean));
					let added = 0;
					rows.forEach((row) => {
						if (have.has(row.sales_order_item)) {
							return;
						}
						const child = frm.add_child("items");
						Object.keys(row).forEach((k) => {
							if (row[k] !== null && row[k] !== undefined) {
								child[k] = row[k];
							}
						});
						added++;
					});
					const orders = new Set((frm.doc.items || []).map((x) => x.sales_order).filter(Boolean));
					if (orders.size === 1) {
						frm.set_value("sales_order", [...orders][0]);
					}
					frm.refresh_field("items");
					recalc_contract_amount(frm);
					cur_dialog && cur_dialog.hide();
					frappe.show_alert({ message: __("{0} row(s) added", [added]), indicator: "green" });
				}
			});
		}
	});
}

// LBS = AB Qty x Finish Weight (Gram: /1000 x 2.2046, LBS/Dozen: /12); Amount = LBS x Rate.
// Live preview - the server recalculates the same on save.
frappe.ui.form.on("Dyeing Contract Item", {
	order_qty: (frm, cdt, cdn) => recalc_dyeing_row(frm, cdt, cdn),
	rate: (frm, cdt, cdn) => recalc_dyeing_row(frm, cdt, cdn),
	lbs: (frm, cdt, cdn) => recalc_dyeing_row(frm, cdt, cdn),
	ratio: (frm, cdt, cdn) => recalc_dyeing_row(frm, cdt, cdn),
	finish_weight: (frm, cdt, cdn) => recalc_dyeing_row(frm, cdt, cdn),
	items_remove: (frm) => recalc_contract_amount(frm)
});

function recalc_dyeing_row(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (frm.doc.contract_type === "Yarn Dyed") {
		// LBS = Order Qty x Greige Weight (TCS) x Ratio; Amount = LBS x Rate
		const finish_yarn = (lbs) => {
			frappe.model.set_value(cdt, cdn, "amount", flt(row.rate) * flt(lbs));
			recalc_contract_amount(frm);
		};
		if (row.towel_costing_sheet && row.item) {
			frappe.call({
				method: "mjfsd_v3.loom_production.events.create_dyeing_contract.get_tcs_yarn_basis",
				args: { towel_costing_sheet: row.towel_costing_sheet, item: row.item, material_row: row.tcs_material_row, yarn: row.yarn_item, purpose: row.purpose },
				callback: (r) => {
					const g = flt((r.message || {}).greige_weight), t = flt((r.message || {}).tcs_ratio);
					if (g && t) {
						const lbs = flt(row.order_qty) * (g / 1000) * 2.2046 * (t / 100) * (flt(row.ratio) / 100);
						frappe.model.set_value(cdt, cdn, "lbs", lbs);
						finish_yarn(lbs);
					} else finish_yarn(row.lbs);
				}
			});
		} else finish_yarn(row.lbs);
		return;
	}
	const fw = flt(row.finish_weight);
	const lbs = row.finish_weight_uom === "LBS/Dozen"
		? flt(row.order_qty) * (fw / 12)
		: flt(row.order_qty) * (fw / 1000) * 2.2046;
	frappe.model.set_value(cdt, cdn, "lbs", lbs);
	frappe.model.set_value(cdt, cdn, "amount", flt(row.rate) * lbs);
	recalc_contract_amount(frm);
}

function recalc_contract_amount(frm) {
	frm.set_value("contract_amount", (frm.doc.items || []).reduce((sum, r) => sum + flt(r.amount), 0));
}

function sync_issued_totals(frm) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.issue_fabric.sync_issued_totals",
		args: { dyeing_contract: frm.doc.name },
		callback: (r) => {
			if (r.message && r.message.changed) {
				frm.reload_doc();
			}
		}
	});
}

function create_dyeing_receipt(frm) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.create_dyeing_receipt.create_dyeing_receipt_from_dyeing_contract",
		args: { dyeing_contract: frm.doc.name },
		freeze: true,
		callback: (r) => {
			if (!r.message) return;
			frappe.model.sync(r.message);
			frappe.set_route("Form", r.message.doctype, r.message.name);
		}
	});
}


function issue_fabric(frm) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.fabric_issuance_entry.create_fabric_issuance_entry_from_dyeing_contract",
		args: { dyeing_contract: frm.doc.name },
		freeze: true,
		callback: (r) => {
			if (!r.message) {
				return;
			}
			frappe.model.sync(r.message);
			frappe.set_route("Form", r.message.doctype, r.message.name);
		}
	});
}


// Issue Yarn (Yarn Dyed contract): one line per yarn, Qty To Issue starts at what is still to be issued
function issue_yarn_dialog(frm) {
	frappe.call({
		method: "mjfsd_v3.loom_production.events.issue_yarn_dyeing.get_yarn_issue_rows",
		args: { dyeing_contract: frm.doc.name },
		callback: (r) => {
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No yarn rows on this Dyeing Contract."));
				return;
			}
			const esc = frappe.utils.escape_html;
			const d = new frappe.ui.Dialog({
				title: __("Issue Yarn"),
				size: "large",
				fields: [{ fieldtype: "HTML", fieldname: "rows_html" }],
				primary_action_label: __("Issue"),
				primary_action: () => {
					const entries = rows
						.map((x, i) => ({
							yarn_item: x.yarn_item,
							qty: flt(d.$wrapper.find(`[data-row-index="${i}"] [data-field="qty"]`).val())
						}))
						.filter((e) => e.qty > 0);
					if (!entries.length) {
						frappe.msgprint(__("Enter a qty to issue for at least one yarn."));
						return;
					}
					frappe.call({
						method: "mjfsd_v3.loom_production.events.issue_yarn_dyeing.issue_yarn",
						args: { dyeing_contract: frm.doc.name, rows: entries },
						freeze: true,
						callback: (res) => {
							if (!res.message) {
								return;
							}
							d.hide();
							frappe.model.sync(res.message);
							frappe.set_route("Form", res.message.doctype, res.message.name);
						}
					});
				}
			});
			const body = rows
				.map(
					(x, i) => `<tr data-row-index="${i}">
					<td>${esc(x.yarn_item)}</td>
					<td class="text-right">${format_number(x.lbs)}</td>
					<td class="text-right">${format_number(x.issued)}</td>
					<td class="text-right">${format_number(x.remaining)}</td>
					<td><input type="number" step="any" class="form-control" data-field="qty" value="${flt(x.remaining, 3)}"></td></tr>`
				)
				.join("");
			d.fields_dict.rows_html.$wrapper.html(`<div style="overflow-x:auto"><table class="table table-bordered">
				<thead><tr><th>${__("Yarn")}</th><th class="text-right">${__("Contract LBS")}</th><th class="text-right">${__("Issued So Far")}</th>
				<th class="text-right">${__("Remaining")}</th><th>${__("Qty To Issue (Lbs)")}</th></tr></thead><tbody>${body}</tbody></table></div>`);
			d.show();
		}
	});
}
