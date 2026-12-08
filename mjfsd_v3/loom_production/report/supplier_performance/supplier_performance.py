"""Supplier Performance: dyers, hemming / stitching parties, sizing parties and weavers side by side - volume, turnaround, wastage / B %, rate."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, pct, q, r2


def execute(filters=None):
	f = default_dates(filters, 180)
	args = (f.from_date, f.to_date)
	names = {s.name: s.supplier_name for s in q("select name, supplier_name from `tabSupplier`")}
	data = []

	def add(process, sup, docs, qty, uom, turnaround, quality_pct, quality_label, rate, amount):
		data.append({"process": process, "supplier": names.get(sup, sup) or "-", "docs": docs, "qty": flt(qty), "uom": uom, "turnaround": flt(turnaround),
			"quality": flt(quality_pct), "quality_label": quality_label, "rate": flt(rate), "amount": flt(amount)})

	for r in q(
		"""select d.supplier, count(distinct d.name) as docs, sum(i.received_qty) as pcs, sum(i.weight_received_kg) as lbs, sum(i.issued_weight) as issued_lbs, sum(i.amount) as amount,
			avg(datediff(d.date, fe.date)) as tat
		from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent left join `tabFabric Issuance Entry` fe on fe.name = i.fabric_issuance_entry
		where d.docstatus = 1 and d.date between %s and %s group by d.supplier""", args):
		add("Dyeing", r.supplier, r.docs, r.pcs, "pcs", r.tat, pct(flt(r.issued_lbs) - flt(r.lbs), r.issued_lbs) if flt(r.issued_lbs) else 0, "Wastage %", (flt(r.amount) / flt(r.lbs)) if flt(r.lbs) else 0, r.amount)
	for r in q(
		"""select h.supplier, count(distinct h.name) as docs, sum(i.a_qty + i.b_qty) as pcs, sum(i.b_qty) as b, avg(coalesce(nullif(i.hemming_rate, 0), h.hemming_rate, 0)) as rate, sum((i.a_qty + i.b_qty) * coalesce(nullif(i.hemming_rate, 0), h.hemming_rate, 0)) as amount,
			avg(datediff(h.date, d.date)) as tat
		from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent left join `tabDyed Fabric Issuance` d on d.name = h.dyed_fabric_issuance
		where h.docstatus = 1 and h.date between %s and %s group by h.supplier""", args):
		add("Long Hemming", r.supplier, r.docs, r.pcs, "pcs", r.tat, pct(r.b, r.pcs), "B %", r.rate, r.amount)
	for r in q(
		"""select s.supplier, count(distinct s.name) as docs, sum(i.total_qty) as pcs, sum(i.b_qty) as b, avg(datediff(s.date, h.date)) as tat
		from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` s on s.name = i.parent left join `tabLong Hemming` h on h.name = s.long_hemming
		where s.docstatus = 1 and s.date between %s and %s group by s.supplier""", args):
		add("Stitching & Finishing", r.supplier, r.docs, r.pcs, "pcs", r.tat, pct(r.b, r.pcs), "B %", 0, 0)
	for r in q(
		"""select p.supplier, count(distinct r.name) as docs, sum(r.lbs) as lbs, avg(r.wastage_percentage) as waste, avg(r.sizing_rate) as rate, sum(r.sizing_amount) as amount,
			avg(datediff(r.date, p.date)) as tat
		from `tabSizing Receipt` r inner join `tabSizing Program` p on p.name = r.sizing_program where r.docstatus = 1 and r.date between %s and %s group by p.supplier""", args):
		add("Sizing", r.supplier, r.docs, r.lbs, "lbs", r.tat, r.waste, "Wastage %", r.rate, r.amount)
	for r in q(
		"""select w.weaver as supplier, count(distinct w.name) as docs, sum(i.pcs_actual) as pcs, sum(i.weight_actual) as kg, sum(i.weight_challan) as challan
		from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent where w.docstatus = 1 and w.date between %s and %s group by w.weaver""", args):
		add("Weaving (outside)", r.supplier, r.docs, r.pcs, "pcs", 0, pct(abs(flt(r.challan) - flt(r.kg)), r.challan) if flt(r.challan) else 0, "Weight Diff %", 0, 0)
	if f.get("process"):
		data = [d for d in data if d["process"] == f.process]
	data.sort(key=lambda d: (d["process"], -d["qty"]))
	columns = [
		{"label": "Process", "fieldname": "process", "fieldtype": "Data", "width": 150},
		{"label": "Supplier", "fieldname": "supplier", "fieldtype": "Data", "width": 190},
		{"label": "Documents", "fieldname": "docs", "fieldtype": "Int", "width": 90},
		{"label": "Quantity", "fieldname": "qty", "fieldtype": "Float", "width": 100},
		{"label": "UOM", "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": "Avg Turnaround (days)", "fieldname": "turnaround", "fieldtype": "Float", "width": 140},
		{"label": "Quality Loss %", "fieldname": "quality", "fieldtype": "Percent", "width": 110},
		{"label": "Measured As", "fieldname": "quality_label", "fieldtype": "Data", "width": 110},
		{"label": "Avg Rate", "fieldname": "rate", "fieldtype": "Currency", "width": 100},
		{"label": "Amount", "fieldname": "amount", "fieldtype": "Currency", "width": 120},
	]
	top = sorted(data, key=lambda d: -d["amount"])[:10]
	chart = {"data": {"labels": ["%s - %s" % (d["process"], d["supplier"]) for d in top], "datasets": [{"name": "Turnaround (days)", "values": [r2(d["turnaround"]) for d in top]}]}, "type": "bar", "colors": ["#8e44ad"]} if top else None
	return columns, data, "Turnaround = days from the previous stage document to this party's receipt. Quality loss: wastage % (dyeing, sizing), B % (hemming, finishing), weight difference % (weavers).", chart
