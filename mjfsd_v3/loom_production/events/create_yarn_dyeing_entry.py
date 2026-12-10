"""Yarn Dyed Dyeing Receipt submit -> one Stock Entry of type 'Yarn Dyeing Entry' (purpose Repack): the received LBS of each
yarn is consumed from the Supplier Warehouse out of the batch(es) issued on the contract, and the same yarn item is made
in the contract's dyed-lot batch (Dyeing Contract Item > Yarn Batch) in the receipt's target warehouse."""
import frappe
from frappe import _
from frappe.utils import flt

from mjfsd_v3.loom_production.events.yarn_batches import stock_of

ENTRY_TYPE = "Yarn Dyeing Entry"


def ensure_entry_type():
	"""after_migrate: the Stock Entry Type used by Yarn Dyeing Entries"""
	if not frappe.db.exists("Stock Entry Type", ENTRY_TYPE):
		frappe.get_doc({"doctype": "Stock Entry Type", "name": ENTRY_TYPE, "purpose": "Repack"}).insert(ignore_permissions=True)
		frappe.db.commit()


def _issued_batches(dyeing_contract, yarn_item, warehouse):
	"""Batches of this yarn moved to the supplier warehouse on submitted Stock Entries of the contract, oldest first.
	A batch can sit on the row itself or inside a Serial and Batch Bundle."""
	rows = frappe.db.sql(
		"""
		select d.batch_no, d.serial_and_batch_bundle from `tabStock Entry Detail` d
		inner join `tabStock Entry` s on s.name = d.parent
		where s.docstatus = 1 and s.custom_dyeing_contract = %s and d.item_code = %s and d.t_warehouse = %s
		order by s.posting_date, s.creation, d.idx
		""",
		(dyeing_contract, yarn_item, warehouse),
	)
	out = []
	for batch_no, bundle in rows:
		batches = [batch_no] if batch_no else []
		if not batches and bundle:
			batches = frappe.get_all("Serial and Batch Entry", filters={"parent": bundle}, pluck="batch_no")
		for b in batches:
			if b and b not in out:
				out.append(b)
	return out


def create_yarn_dyeing_entry(dr):
	supplier_warehouse = frappe.db.get_value("Supplier", dr.supplier, "custom_supplier_warehouse")
	if not supplier_warehouse:
		frappe.throw(_("Set the Supplier Warehouse on Supplier {0} first.").format(dr.supplier))
	if not dr.target_warehouse:
		frappe.throw(_("Target Warehouse is required to receive the dyed yarn."))

	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = ENTRY_TYPE
	se.purpose = "Repack"
	se.company = frappe.defaults.get_global_default("company")
	se.custom_dyeing_receipt = dr.name
	tracking = []   # (receipt row, consumed rows, finish row)
	planned = {}    # (batch) -> qty already planned in this entry

	for row in dr.items or []:
		qty = flt(row.weight_received_kg)
		if qty <= 0:
			continue
		if not row.yarn_item:
			frappe.throw(_("Row {0}: Yarn is missing.").format(row.idx))
		yarn_batch = row.get("yarn_batch") or (
			row.dyeing_contract_item and frappe.db.get_value("Dyeing Contract Item", row.dyeing_contract_item, "yarn_batch")
		)
		if not yarn_batch:
			frappe.throw(_("Row {0}: the Dyeing Contract {1} has no Yarn Batch - was it submitted?").format(row.idx, row.dyeing_contract))
		if not se.get("custom_dyeing_contract"):
			se.custom_dyeing_contract = row.dyeing_contract
		uom = frappe.db.get_value("Item", row.yarn_item, "stock_uom")

		batches = _issued_batches(row.dyeing_contract, row.yarn_item, supplier_warehouse)
		if not batches:
			frappe.throw(
				_("Row {0}: no batch of {1} was issued to {2} on {3}. Issue Yarn and pick the batch on the transfer first.").format(
					row.idx, row.yarn_item, supplier_warehouse, row.dyeing_contract
				)
			)
		need, consumed = qty, []
		for batch in batches:
			if need <= 0.0001:
				break
			free = stock_of(batch, supplier_warehouse) - planned.get(batch, 0)
			take = min(need, free)
			if take <= 0.0001:
				continue
			consumed.append(
				se.append(
					"items",
					{
						"item_code": row.yarn_item,
						"qty": take,
						"s_warehouse": supplier_warehouse,
						"batch_no": batch,
						"use_serial_batch_fields": 1,
						"uom": uom,
					},
				)
			)
			planned[batch] = planned.get(batch, 0) + take
			need -= take
		if need > 0.0001:
			frappe.throw(
				_("Row {0}: {1} LBS of {2} short in {3} (issued batches: {4}).").format(
					row.idx, round(need, 3), row.yarn_item, supplier_warehouse, ", ".join(batches)
				)
			)
		finish = se.append(
			"items",
			{
				"item_code": row.yarn_item,
				"qty": qty,
				"t_warehouse": dr.target_warehouse,
				"batch_no": yarn_batch,
				"use_serial_batch_fields": 1,
				"basic_rate": 0.0,
				"set_basic_rate_manually": 1,
				"is_finished_item": 1,
				"uom": uom,
			},
		)
		tracking.append((row, consumed, finish))

	if not tracking:
		frappe.throw(_("No row has an Actual Weight - nothing to post."))

	# insert() makes Frappe value the consumed rows; the finished rate is then consumed value / qty + the dyeing rate (per LBS)
	se.insert(ignore_permissions=True)
	for row, consumed, finish in tracking:
		value = sum(flt(c.amount) for c in consumed)
		finish.basic_rate = (value / flt(finish.qty) if flt(finish.qty) else 0) + flt(row.rate)
		finish.basic_amount = finish.amount = finish.basic_rate * flt(finish.qty)
	se.submit()
	frappe.db.set_value("Dyeing Receipt", dr.name, "repack_stock_entry", se.name)
