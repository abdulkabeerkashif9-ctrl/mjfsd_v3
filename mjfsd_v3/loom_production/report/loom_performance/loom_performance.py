"""Loom Performance: production, A/B/C quality, weight and efficiency per loom / weaver / day."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, pct, q, r2

GROUPS = {"Loom": ("ifnull(i.loom, '')", "Loom"), "Weaver": ("ifnull(i.weaver, '')", "Weaver"), "Date": ("d.date", "Date"), "Item": ("ifnull(i.item, '')", "Item")}


def execute(filters=None):
	f = default_dates(filters, 30)
	gb = f.get("group_by") or "Loom"
	expr, label = GROUPS.get(gb, GROUPS["Loom"])
	conds, args = ["d.docstatus = 1", "d.date between %s and %s"], [f.from_date, f.to_date]
	if f.get("loom"):
		conds.append("i.loom = %s")
		args.append(f.loom)
	if f.get("weaver"):
		conds.append("i.weaver = %s")
		args.append(f.weaver)
	rows = q(
		"""select {e} as k, count(distinct d.date) as days, sum(i.finish_qty) as pcs, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.c_qty) as c,
			sum(i.weight_kg) as kg, avg(nullif(i.actual_efficiency, 0)) as eff
		from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where {c} group by {e} order by {o}""".format(e=expr, c=" and ".join(conds), o="k" if gb == "Date" else "pcs desc"),
		tuple(args),
	)
	data = []
	for r in rows:
		data.append({"key": str(r.k) if gb == "Date" else r.k, "days": r.days, "pcs": flt(r.pcs), "per_day": flt(r.pcs) / r.days if r.days else 0, "a": flt(r.a), "b": flt(r.b), "c": flt(r.c),
			"a_pct": pct(r.a, flt(r.a) + flt(r.b) + flt(r.c)), "kg": flt(r.kg), "eff": flt(r.eff)})
	columns = [
		{"label": label, "fieldname": "key", "fieldtype": "Link" if gb in ("Loom", "Item") else ("Date" if gb == "Date" else "Data"), "options": "Loom" if gb == "Loom" else ("Item" if gb == "Item" else ""), "width": 150},
		{"label": "Days Run", "fieldname": "days", "fieldtype": "Int", "width": 80},
		{"label": "Total Pcs", "fieldname": "pcs", "fieldtype": "Float", "width": 100},
		{"label": "Pcs / Day", "fieldname": "per_day", "fieldtype": "Float", "width": 90},
		{"label": "A", "fieldname": "a", "fieldtype": "Float", "width": 80},
		{"label": "B", "fieldname": "b", "fieldtype": "Float", "width": 80},
		{"label": "C", "fieldname": "c", "fieldtype": "Float", "width": 80},
		{"label": "A %", "fieldname": "a_pct", "fieldtype": "Percent", "width": 80},
		{"label": "Weight (Kg)", "fieldname": "kg", "fieldtype": "Float", "width": 100},
		{"label": "Avg Efficiency %", "fieldname": "eff", "fieldtype": "Percent", "width": 120},
	]
	chart = None
	if data:
		top = data if gb == "Date" else data[:12]
		chart = {"data": {"labels": [str(d["key"]) for d in top], "datasets": [
			{"name": "A", "values": [r2(d["a"]) for d in top]}, {"name": "B", "values": [r2(d["b"]) for d in top]}, {"name": "C", "values": [r2(d["c"]) for d in top]}]},
			"type": "line" if gb == "Date" else "bar", "colors": ["#27ae60", "#f39c12", "#c0392b"], "barOptions": {"stacked": 1}}
		if gb == "Date":
			chart["lineOptions"] = {"regionFill": 1}
	tp, ta = sum(d["pcs"] for d in data), sum(d["a"] for d in data)
	summary = [
		{"value": tp, "label": "Total Pcs", "datatype": "Float", "indicator": "Blue"},
		{"value": pct(ta, tp), "label": "A Grade %", "datatype": "Percent", "indicator": "Green"},
		{"value": sum(d["kg"] for d in data), "label": "Weight (Kg)", "datatype": "Float", "indicator": "Grey"},
	]
	if data and gb == "Loom":
		best = data[0]
		summary.append({"value": best["key"] or "-", "label": "Top Loom", "datatype": "Data", "indicator": "Green"})
	return columns, data, None, chart, summary
