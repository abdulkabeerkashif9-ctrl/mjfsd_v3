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


def _weaving_rate(doc):
	"""Rate from the Weaving Contract(s) of the receipt rows (per-meter rate, else total charges per meter)."""
	for r in doc.get("items") or []:
		if not r.weaving_contract:
			continue
		v = frappe.db.get_value("Weaving Contract", r.weaving_contract, ["weaving_rate_per_meter", "total_charges_per_meter"], as_dict=True)
		if v and (flt(v.weaving_rate_per_meter) or flt(v.total_charges_per_meter)):
			return flt(v.weaving_rate_per_meter) or flt(v.total_charges_per_meter)
	return 0.0


def _qty_rate(doctype, doc):
	if doctype == "Sizing Receipt":
		qty = flt(doc.lbs) or sum(flt(r.lbs) for r in doc.get("yarn_items") or [])
		return qty, flt(doc.sizing_rate)
	if doctype == "Weaving Receipt":
		return sum(flt(r.weight_actual_lbs) or flt(r.weight_actual) * 2.2046 for r in doc.get("items") or []), _weaving_rate(doc)
	if doctype == "Dyeing Receipt":
		qty = sum(flt(r.weight_received_lbs) for r in doc.get("items") or [])
		amt = sum(flt(r.amount) for r in doc.get("items") or [])
		return qty, (amt / qty if qty else 0.0)
	if doctype == "Long Hemming":
		return sum(flt(r.a_qty) + flt(r.b_qty) for r in doc.get("items") or []), flt(doc.hemming_rate)
	if doctype == "Stitching and Finishing":
		return flt(doc.total_qty), flt(doc.get("stitching_rate"))
	return 0.0, 0.0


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


def line_for(doctype, name, billed=None):
	_check(doctype)
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus != 1:
		frappe.throw(_("{0} {1} must be submitted.").format(doctype, name))
	if name in (billed if billed is not None else billed_receipts()):
		frappe.throw(_("{0} is already on a Purchase Invoice.").format(name))
	item, uom = CONFIG[doctype]
	qty, rate = _qty_rate(doctype, doc)
	return {
		"supplier": _supplier(doctype, doc),
		"item_code": item,
		"qty": qty,
		"uom": uom,
		"rate": rate,
		"custom_receipt_reference": name,
		"date": str(doc.get("date") or ""),
	}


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
		qty, rate = _qty_rate(doctype, doc)
		out.append({"name": r.name, "date": str(doc.get("date") or ""), "supplier": party, "qty": qty, "rate": rate, "uom": CONFIG[doctype][1]})
	return out


@frappe.whitelist()
def get_receipt_lines(doctype, names):
	if isinstance(names, str):
		names = json.loads(names)
	billed = billed_receipts()
	return [line_for(doctype, n, billed) for n in names or []]


@frappe.whitelist()
def make_purchase_invoice(doctype, name):
	"""Draft Purchase Invoice of the receipt's supplier, dated today."""
	line = line_for(doctype, name)
	if not line["supplier"]:
		frappe.throw(_("No supplier found on {0} {1}.").format(doctype, name))
	if doctype == "Stitching and Finishing" and not flt(line["rate"]):
		frappe.throw(_("Set the Stitching Rate on {0} first.").format(name))
	pi = frappe.new_doc("Purchase Invoice")
	pi.supplier = line["supplier"]
	pi.posting_date = nowdate()
	pi.bill_date = nowdate()
	pi.append("items", {k: line[k] for k in ("item_code", "qty", "uom", "rate", "custom_receipt_reference")})
	pi.run_method("set_missing_values")
	for row in pi.items:  # item defaults must not replace the billed qty / UOM / rate
		row.qty, row.uom, row.rate, row.conversion_factor = line["qty"], line["uom"], line["rate"], 1
	pi.run_method("calculate_taxes_and_totals")
	pi.insert()
	return pi.name
