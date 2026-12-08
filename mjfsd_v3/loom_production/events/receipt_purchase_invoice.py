"""Bill job-work charges from receipts: Sizing / Weaving / Dyeing Receipt (LBS) and Long Hemming / Stitching & Finishing (Pcs).

* make_purchase_invoice(doctype, name)  - the 'Create Purchase Invoice' button on each receipt -> draft Purchase Invoice
* get_billable_receipts(doctype, supplier) / get_receipt_lines(doctype, names) - 'Get Items from' dropdown on Purchase Invoice
Each Purchase Invoice Item remembers its receipt in custom_receipt_reference; a receipt that is already on a non-cancelled
Purchase Invoice is not offered / created again."""
import json

import frappe
from frappe import _
from frappe.utils import flt, nowdate

# receipt doctype -> (charge item, UOM, short label)
CONFIG = {
	"Sizing Receipt": ("Sizing Charges", "Lbs"),
	"Weaving Receipt": ("Weaving Charges", "Lbs"),
	"Dyeing Receipt": ("Dyeing Charges", "Lbs"),
	"Long Hemming": ("Hemming Charges", "Pcs"),
	"Stitching and Finishing": ("Stitching & Finishing Charges", "Pcs"),
}


def _supplier(doctype, doc):
	if doctype == "Sizing Receipt":
		return frappe.db.get_value("Sizing Program", doc.sizing_program, "supplier") if doc.sizing_program else None
	if doctype == "Weaving Receipt":
		return doc.weaver
	return doc.supplier


def _desc(*parts):
	return " | ".join(str(p) for p in parts if p)


def _rows(doctype, doc):
	"""One line per receipt row (same rows as the receipt, each with its own qty and rate - nothing is averaged)."""
	out = []
	if doctype == "Sizing Receipt":
		rows = doc.get("yarn_items") or []
		if rows:
			for r in rows:
				out.append((flt(r.lbs), flt(r.sizing_rate), _desc(r.beam_item or r.yarn_item, ("Set " + str(r.set_no)) if r.set_no else "", r.sales_order)))
		else:
			out.append((flt(doc.lbs), flt(doc.sizing_rate), _desc(doc.item or doc.yarn_item, doc.sales_order)))
	elif doctype == "Weaving Receipt":
		rate_of = {}
		for r in doc.get("items") or []:
			if r.weaving_contract and r.weaving_contract not in rate_of:
				rate_of[r.weaving_contract] = flt(frappe.db.get_value("Weaving Contract", r.weaving_contract, "weaving_rate_per_lbs"))
			qty = flt(r.weight_actual_lbs) or flt(r.weight_actual) * 2.2046
			out.append((qty, rate_of.get(r.weaving_contract, 0.0), _desc(r.finish_item, r.weaving_contract, r.sales_order)))
	elif doctype == "Dyeing Receipt":
		for r in doc.get("items") or []:
			out.append((flt(r.weight_received_lbs), flt(r.rate), _desc(r.item, r.color, ("Roll " + str(r.roll_no)) if r.roll_no else "", r.sales_order)))
	elif doctype == "Long Hemming":
		for r in doc.get("items") or []:
			out.append((flt(r.a_qty) + flt(r.b_qty), flt(r.get("hemming_rate")) or flt(doc.get("hemming_rate")), _desc(r.item, r.color, ("Roll " + str(r.roll_no)) if r.roll_no else "", r.sales_order)))
	elif doctype == "Stitching and Finishing":
		for r in doc.get("items") or []:
			desc = _desc(r.finish_item, r.color, r.sales_order)
			out.append((flt(r.total_qty), flt(r.get("stitching_charges")) or flt(doc.get("stitching_rate")), desc))
			if flt(r.get("packing_charges")):   # packing is billed on its own item
				out.append((flt(r.total_qty), flt(r.packing_charges), desc, "Packing Charges"))
	return [x for x in out if x[0]]


def _check(doctype):
	if doctype not in CONFIG:
		frappe.throw(_("{0} cannot be billed from here.").format(doctype))


def billed_receipts():
	return {
		r[0]
		for r in frappe.db.sql(
			"""select i.custom_receipt_reference from `tabPurchase Invoice Item` i
			inner join `tabPurchase Invoice` p on p.name = i.parent
			where p.docstatus < 2 and ifnull(i.custom_receipt_reference, '') != ''"""
		)
	}


def lines_for(doctype, name, billed=None):
	"""Purchase Invoice item lines of a receipt: one per receipt row."""
	_check(doctype)
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus != 1:
		frappe.throw(_("{0} {1} must be submitted.").format(doctype, name))
	if name in (billed if billed is not None else billed_receipts()):
		frappe.throw(_("{0} is already on a Purchase Invoice.").format(name))
	item, uom = CONFIG[doctype]
	supplier = _supplier(doctype, doc)
	return [
		{"supplier": supplier, "item_code": x[3] if len(x) > 3 else item, "qty": x[0], "uom": uom, "rate": x[1], "description": x[2], "custom_receipt_reference": name}
		for x in _rows(doctype, doc)
	]


@frappe.whitelist()
def get_billable_receipts(doctype, supplier=None):
	"""Submitted receipts of this doctype (of this supplier when given) that are not on a Purchase Invoice yet."""
	_check(doctype)
	billed = billed_receipts()
	out = []
	for r in frappe.get_all(doctype, filters={"docstatus": 1}, fields=["name"], order_by="creation desc", limit=300):
		if r.name in billed:
			continue
		doc = frappe.get_doc(doctype, r.name)
		party = _supplier(doctype, doc)
		if supplier and party != supplier:
			continue
		rows = [x for x in _rows(doctype, doc) if len(x) == 3]   # (packing lines repeat the same pieces)
		out.append(
			{"name": r.name, "date": str(doc.get("date") or ""), "supplier": party, "qty": sum(x[0] for x in rows), "rows": len(rows), "uom": CONFIG[doctype][1]}
		)
	return out


@frappe.whitelist()
def get_receipt_lines(doctype, names):
	if isinstance(names, str):
		names = json.loads(names)
	billed = billed_receipts()
	return [line for n in names or [] for line in lines_for(doctype, n, billed)]


@frappe.whitelist()
def make_purchase_invoice(doctype, name):
	"""Draft Purchase Invoice of the receipt's supplier, dated today, with the receipt's rows."""
	lines = lines_for(doctype, name)
	if not lines:
		frappe.throw(_("{0} {1} has no quantity to bill.").format(doctype, name))
	if not lines[0]["supplier"]:
		frappe.throw(_("No supplier found on {0} {1}.").format(doctype, name))
	if doctype == "Stitching and Finishing" and not flt(lines[0]["rate"]):
		frappe.throw(_("Set the Stitching Charges on {0} first.").format(name))
	pi = frappe.new_doc("Purchase Invoice")
	pi.supplier = lines[0]["supplier"]
	pi.posting_date = nowdate()
	pi.bill_date = nowdate()
	for ln in lines:
		pi.append("items", {k: ln[k] for k in ("item_code", "qty", "uom", "rate", "description", "custom_receipt_reference")})
	pi.run_method("set_missing_values")
	for row, ln in zip(pi.items, lines):  # item defaults must not replace the billed qty / UOM / rate / row text
		row.qty, row.uom, row.rate, row.conversion_factor, row.description = ln["qty"], ln["uom"], ln["rate"], 1, ln["description"]
	pi.run_method("calculate_taxes_and_totals")
	pi.insert()
	return pi.name
