"""Dyeing Report: sent vs received, pending balance, actual wastage and amount - by dyer and colour."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, pct, q, r2


def execute(filters=None):
	f = default_dates(filters, 90)
	sc, sa = ["fe.docstatus = 1", "fe.date between %s and %s"], [f.from_date, f.to_date]
	rc, ra = ["d.docstatus = 1", "d.date between %s and %s"], [f.from_date, f.to_date]
	for cond, arg, field_s, field_r in ((f.get("supplier"), f.get("supplier"), "fe.supplier", "d.supplier"), (f.get("color"), f.get("color"), "i.color", "i.color"), (f.get("sales_order"), f.get("sales_order"), "i.sales_order", "i.sales_order")):
		if cond:
			sc.append(field_s + " = %s"); sa.append(arg)
			rc.append(field_r + " = %s"); ra.append(arg)
	sent = q(
		"""select fe.supplier as supplier, ifnull(i.color, '') as color, sum(i.qty) as pcs, sum(i.weight_lbs) as lbs from `tabFabric Issuance Entry Item` i
		inner join `tabFabric Issuance Entry` fe on fe.name = i.parent where """ + " and ".join(sc) + " group by fe.supplier, i.color", tuple(sa))
	recv = q(
		"""select d.supplier as supplier, ifnull(i.color, '') as color, sum(i.received_qty) as pcs, sum(i.rolls_received) as rolls, sum(i.weight_received_kg) as lbs,
			sum(i.issued_weight) as issued_lbs, sum(i.amount) as amount, avg(nullif(i.dyeing_wastage_percent, 0)) as contract_waste, count(i.name) as rows_
		from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent where """ + " and ".join(rc) + " group by d.supplier, i.color", tuple(ra))
	book = {}
	for s in sent:
		book[(s.supplier, s.color)] = {"sent": flt(s.pcs), "sent_lbs": flt(s.lbs)}
	for r in recv:
		b = book.setdefault((r.supplier, r.color), {"sent": 0.0, "sent_lbs": 0.0})
		b.update(received=flt(r.pcs), rolls=flt(r.rolls), lbs=flt(r.lbs), issued_lbs=flt(r.issued_lbs), amount=flt(r.amount), contract_waste=flt(r.contract_waste))
	names = {s.name: s.supplier_name for s in q("select name, supplier_name from `tabSupplier`")}
	data = []
	for (sup, color), b in sorted(book.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
		got, lbs, issued_lbs = flt(b.get("received")), flt(b.get("lbs")), flt(b.get("issued_lbs"))
		data.append({
			"supplier": names.get(sup, sup), "color": color, "sent": b["sent"], "received": got, "pending": max(b["sent"] - got, 0), "rolls": flt(b.get("rolls")),
			"lbs": lbs, "waste_pct": pct(issued_lbs - lbs, issued_lbs) if issued_lbs else 0, "contract_waste": flt(b.get("contract_waste")),
			"amount": flt(b.get("amount")), "rate": (flt(b.get("amount")) / lbs) if lbs else 0,
		})
	columns = [
		{"label": "Dyer", "fieldname": "supplier", "fieldtype": "Data", "width": 170},
		{"label": "Color", "fieldname": "color", "fieldtype": "Link", "options": "Color", "width": 120},
		{"label": "Sent Pcs", "fieldname": "sent", "fieldtype": "Float", "width": 90},
		{"label": "Received Pcs", "fieldname": "received", "fieldtype": "Float", "width": 100},
		{"label": "Pending Pcs", "fieldname": "pending", "fieldtype": "Float", "width": 100},
		{"label": "Rolls Received", "fieldname": "rolls", "fieldtype": "Float", "width": 100},
		{"label": "Received Weight (LBS)", "fieldname": "lbs", "fieldtype": "Float", "width": 140},
		{"label": "Actual Wastage %", "fieldname": "waste_pct", "fieldtype": "Percent", "width": 110},
		{"label": "Contract Wastage %", "fieldname": "contract_waste", "fieldtype": "Percent", "width": 120},
		{"label": "Amount", "fieldname": "amount", "fieldtype": "Currency", "width": 110},
		{"label": "Avg Rate / LBS", "fieldname": "rate", "fieldtype": "Currency", "width": 110},
	]
	by_color = {}
	for d in data:
		x = by_color.setdefault(d["color"] or "-", [0.0, 0.0])
		x[0] += d["sent"]
		x[1] += d["received"]
	chart = {"data": {"labels": list(by_color), "datasets": [{"name": "Sent", "values": [r2(v[0]) for v in by_color.values()]}, {"name": "Received", "values": [r2(v[1]) for v in by_color.values()]}]},
		"type": "bar", "colors": ["#e67e22", "#27ae60"]} if by_color else None
	ts, tr = sum(d["sent"] for d in data), sum(d["received"] for d in data)
	summary = [
		{"value": ts, "label": "Sent Pcs", "datatype": "Float", "indicator": "Orange"},
		{"value": tr, "label": "Received Pcs", "datatype": "Float", "indicator": "Green"},
		{"value": max(ts - tr, 0), "label": "Pending at Dyer", "datatype": "Float", "indicator": "Red"},
		{"value": sum(d["amount"] for d in data), "label": "Dyeing Amount", "datatype": "Currency", "indicator": "Blue"},
	]
	return columns, data, "Actual wastage = (issued weight - received weight) / issued weight, from the rolls selected on each Dyeing Receipt.", chart, summary
