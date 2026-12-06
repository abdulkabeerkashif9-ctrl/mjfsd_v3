"""Cost per Piece Analysis: actual stage costs of every Sales Order against its Towel Costing Sheet budget (budget is pro-rated to the
pieces that reached each stage, so a half-finished order is compared fairly)."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, pct, q, r2, sum_by

STAGES = [
	("yarn", "Yarn + Sizing", "woven"),
	("weaving", "Weaving", "woven"),
	("dyeing", "Dyeing", "dyed"),
	("stitch", "Stitching / Hemming", "hemmed"),
]


def execute(filters=None):
	f = default_dates(filters, 90)
	rows = order_stage_rows(f)
	names = [r.so for r in rows]

	actual = {k: {} for k, _l, _b in STAGES}
	for key, sql in {
		"yarn": "select sales_order as k, sum(final_cost_of_beam) as v from `tabSizing Receipt` where docstatus = 1 and sales_order in (__IN__) group by sales_order",
		"weaving": """select i.sales_order as k, sum(i.finish_qty * ifnull(i.unit_price, 0)) as v from `tabDaily Loom Production Item` i
			inner join `tabDaily Loom Production` d on d.name = i.parent where d.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""",
		"dyeing": """select i.sales_order as k, sum(i.amount) as v from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent
			where d.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""",
		"stitch": """select i.sales_order as k, sum((i.a_qty + i.b_qty) * ifnull(h.hemming_rate, 0)) as v from `tabLong Hemming Item` i
			inner join `tabLong Hemming` h on h.name = i.parent where h.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""",
	}.items():
		actual[key] = {k: flt(v.v) for k, v in sum_by(sql, names).items()}

	# budget per piece for every order = quantity-weighted Towel Costing Sheet figures of its order lines
	tcs = {t.name: t for t in q(
		"""select name, qty, yarn_cost_total, weaving_oh_cost_total, dyeing_cost_total, stitching_cost_total, accessories_cost_total, clearing_freight_total, grand_total_cost,
			total_cogs_per_piece from `tabTowel Costing Sheet`""")}
	# when an order line has no Costing Sheet link, use the sheet stamped on the order's own production documents
	fallback = {}
	if names:
		marks = ", ".join(["%s"] * len(names))
		for tbl in ("Dyeing Receipt Item", "Weaving Receipt Item", "Fabric Issuance Entry Item"):
			for x in q("select sales_order as so, towel_costing_sheet as tcs from `tab%s` where sales_order in (%s) and ifnull(towel_costing_sheet, '') != '' group by sales_order, towel_costing_sheet" % (tbl, marks), tuple(names)):
				fallback.setdefault(x.so, x.tcs)
	lines = q("select parent, custom_towel_costing_sheet as tcs, qty from `tabSales Order Item` where parent in (%s)" % ", ".join(["%s"] * len(names)), tuple(names)) if names else []
	per_piece = {}
	notes = {}
	for ln in lines:
		sheet = ln.tcs or fallback.get(ln.parent)
		t = tcs.get(sheet)
		if not sheet:
			notes.setdefault(ln.parent, "No Costing Sheet on the order lines")
			continue
		if not t or not flt(t.qty):
			notes[ln.parent] = "Costing Sheet %s has no Qty" % sheet
			continue
		if not flt(t.grand_total_cost) and not flt(t.total_cogs_per_piece):
			notes[ln.parent] = "Costing Sheet %s has no cost totals - open it and Save again" % sheet
		ln.tcs = sheet
		if not flt(t.grand_total_cost) and flt(t.total_cogs_per_piece):
			t.grand_total_cost = flt(t.total_cogs_per_piece) * flt(t.qty)
		b = per_piece.setdefault(ln.parent, {"w": 0.0, "yarn": 0.0, "weaving": 0.0, "dyeing": 0.0, "stitch": 0.0, "acc": 0.0, "frt": 0.0, "total": 0.0, "tcs": ln.tcs})
		w = flt(ln.qty)
		b["w"] += w
		for key, fld in (("yarn", "yarn_cost_total"), ("weaving", "weaving_oh_cost_total"), ("dyeing", "dyeing_cost_total"), ("stitch", "stitching_cost_total"), ("acc", "accessories_cost_total"), ("frt", "clearing_freight_total"), ("total", "grand_total_cost")):
			b[key] += w * flt(t[fld]) / flt(t.qty)

	data, tot = [], {k: [0.0, 0.0] for k, _l, _b in STAGES}
	for r in rows:
		pp = per_piece.get(r.so)
		budget_pc = {k: (pp[k] / pp["w"]) if pp and pp["w"] else 0.0 for k in ("yarn", "weaving", "dyeing", "stitch", "acc", "frt", "total")}
		row = {"tcs": pp["tcs"] if pp else "", "note": notes.get(r.so, ""), "sales_order": r.so, "customer": r.customer_name, "woven": r.woven, "dyed": r.dyed, "hemmed": r.hemmed, "sales_value": r.value}
		tot_a = tot_b = 0.0
		for key, _l, basis in STAGES:
			a = flt(actual[key].get(r.so))
			b = budget_pc[key] * flt(r[basis])
			row[key + "_act"], row[key + "_bud"] = a, b
			tot[key][0] += a
			tot[key][1] += b
			tot_a += a
			tot_b += b
		row.update(acc_bud=budget_pc["acc"] * flt(r.finished), frt_bud=budget_pc["frt"] * flt(r.finished), full_bud=budget_pc["total"] * flt(r.ab), total_act=tot_a, total_bud=tot_b, variance=tot_a - tot_b, variance_pct=pct(tot_a - tot_b, tot_b),
			act_pc=(tot_a / r.woven) if r.woven else 0, bud_pc=budget_pc["total"])
		if tot_a or tot_b:
			data.append(row)

	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 140},
		{"label": "Costing Sheet", "fieldname": "tcs", "fieldtype": "Link", "options": "Towel Costing Sheet", "width": 120},
		{"label": "Budget Note", "fieldname": "note", "fieldtype": "Data", "width": 220},
		{"label": "Woven Pcs", "fieldname": "woven", "fieldtype": "Float", "width": 90},
		{"label": "Dyed Pcs", "fieldname": "dyed", "fieldtype": "Float", "width": 90},
		{"label": "Hemmed Pcs", "fieldname": "hemmed", "fieldtype": "Float", "width": 90},
	]
	for key, label, _b in STAGES:
		columns.append({"label": label + " - Actual", "fieldname": key + "_act", "fieldtype": "Currency", "width": 110})
		columns.append({"label": label + " - Budget", "fieldname": key + "_bud", "fieldtype": "Currency", "width": 110})
	columns += [
		{"label": "Accessories Budget (to date)", "fieldname": "acc_bud", "fieldtype": "Currency", "width": 130},
		{"label": "Clearing & Freight Budget (to date)", "fieldname": "frt_bud", "fieldtype": "Currency", "width": 140},
		{"label": "Total Actual", "fieldname": "total_act", "fieldtype": "Currency", "width": 120},
		{"label": "Total Budget (to date)", "fieldname": "total_bud", "fieldtype": "Currency", "width": 130},
		{"label": "Variance", "fieldname": "variance", "fieldtype": "Currency", "width": 110},
		{"label": "Variance %", "fieldname": "variance_pct", "fieldtype": "Percent", "width": 90},
		{"label": "Actual Cost / Pc", "fieldname": "act_pc", "fieldtype": "Currency", "width": 110},
		{"label": "Budget Cost / Pc", "fieldname": "bud_pc", "fieldtype": "Currency", "width": 110},
		{"label": "TCS Grand Total (full order)", "fieldname": "full_bud", "fieldtype": "Currency", "width": 140},
		{"label": "Sales Value", "fieldname": "sales_value", "fieldtype": "Currency", "width": 120},
	]
	ta = sum(v[0] for v in tot.values())
	tb = sum(v[1] for v in tot.values())
	chart = {
		"data": {"labels": [l for _k, l, _b in STAGES], "datasets": [
			{"name": "Actual", "values": [r2(tot[k][0]) for k, _l, _b in STAGES]},
			{"name": "Budget (to date)", "values": [r2(tot[k][1]) for k, _l, _b in STAGES]}]},
		"type": "bar", "colors": ["#e67e22", "#2e86c1"],
	}
	full = sum(d["full_bud"] for d in data)
	summary = [
		{"value": full, "label": "Full-Order TCS Budget", "datatype": "Currency", "indicator": "Purple"},
		{"value": ta, "label": "Actual Cost", "datatype": "Currency", "indicator": "Blue"},
		{"value": tb, "label": "Budget Cost (to date)", "datatype": "Currency", "indicator": "Grey"},
		{"value": ta - tb, "label": "Variance (+ = over budget)", "datatype": "Currency", "indicator": "Red" if ta > tb else "Green"},
		{"value": pct(ta - tb, tb), "label": "Variance %", "datatype": "Percent", "indicator": "Red" if ta > tb else "Green"},
	]
	msg = "Variance compares the four stages that have actuals (yarn + sizing, weaving, dyeing, stitching/hemming); accessories, freight and the full TCS grand total are budget-only. Weaving actual uses the Unit Price entered on Daily Loom Production; budget comes from each order line's Towel Costing Sheet."
	return columns, data, msg, chart, summary
