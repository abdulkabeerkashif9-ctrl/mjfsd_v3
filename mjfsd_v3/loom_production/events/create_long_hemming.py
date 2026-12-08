import frappe
from frappe import _
from frappe.utils import flt

from mjfsd_v3.loom_production.events.actual_charges import get_actual_charges, tcs_of

# "Create" button on a submitted Dyed Fabric Issuance (your confirmed
# answer: "Manual Create button") seeds a new Long Hemming from that one
# Dyed Fabric Issuance's rows - unlike Dyed Fabric Issuance itself, there's
# no separate multi-select fetch dialog here, since your spec doesn't
# describe pulling multiple Dyed Fabric Issuances into one Long Hemming
# the way it does for Dyeing Receipts into a Dyed Fabric Issuance.
#
# Only one (non-cancelled) Long Hemming is allowed per Dyed Fabric
# Issuance - blocked with a clear message naming the existing one, rather
# than silently allowing the same issued fabric to be hemmed twice.


@frappe.whitelist()
def create_long_hemming_from_dyed_fabric_issuance(dyed_fabric_issuance):
	dfi = frappe.get_doc("Dyed Fabric Issuance", dyed_fabric_issuance)
	if dfi.docstatus != 1:
		frappe.throw(_("Dyed Fabric Issuance must be submitted first."))

	existing = frappe.db.get_value(
		"Long Hemming", {"dyed_fabric_issuance": dfi.name, "docstatus": ["!=", 2]}, "name"
	)
	if existing:
		frappe.throw(
			_(
				"Dyed Fabric Issuance {0} already has a Long Hemming ({1}) - open/amend that one "
				"instead of creating another."
			).format(dfi.name, existing)
		)

	lh = frappe.new_doc("Long Hemming")
	lh.dyed_fabric_issuance = dfi.name
	lh.source_warehouse = dfi.target_warehouse

	# rows of the same size and colour (item + colour + sales order + colour batch) become ONE row
	grouped = {}
	for row in dfi.items:
		key = (row.item, row.color, row.sales_order, row.color_batch)
		g = grouped.get(key)
		if not g:
			grouped[key] = {
				"item": row.item,
				"color": row.color,
				"issued_pcs": 0,
				"issued_weight_kg": 0,
				"sales_order": row.sales_order,
				"dyeing_receipt": row.dyeing_receipt,
				"dyeing_contract": row.dyeing_contract,
				"dyed_fabric_issuance_item": row.name,
				"color_batch": row.color_batch,
			}
			g = grouped[key]
		g["issued_pcs"] += flt(row.pcs)
		g["issued_weight_kg"] += flt(row.weight_kg)

	for g in grouped.values():
		g["a_qty"] = g["issued_pcs"]   # issued qty is the A Qty by default
		tcs = tcs_of(g["sales_order"], g["item"], g["color"])
		g["hemming_rate"] = get_actual_charges(tcs, g["item"])["cutting"]   # Cutting Charges of the TCS, editable
		lh.append("items", g)

	if not lh.items:
		frappe.throw(_("{0} has no Issuance Details rows - nothing to hem.").format(dfi.name))

	return lh
