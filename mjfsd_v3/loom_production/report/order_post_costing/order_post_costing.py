"""Order Post Costing: what one piece of every article of a Sales Order actually cost, stage by stage.

Columns = the articles of the Sales Order; rows = cost per piece of each stage. Every figure is the actual cost booked at that stage
divided by the pieces that stage produced for the article:
  Yarn       = warp yarn on the Sizing Receipts (valuation rate when the receipt has none) + weft yarn consumed on the
               Weaving Receipt Manufacture Stock Entries                                   / pcs woven
  Sizing     = sizing charges on the Sizing Receipts          / pcs woven
  Weaving    = Unit Price on Daily Loom Production + actual lbs x Weaving Rate Per Lbs of external Weaving Receipts / pcs woven
  Dyeing     = amount on Dyeing Receipt rows                  / pcs dyed
  Hemming    = (A + B qty) x Hemming Rate on Long Hemming     / pcs hemmed
  Stitching  = Total Qty x (Stitching + Packing Charges) on Stitching & Finishing / pcs finished
  Trims      = trims & accessories consumed on Stitching & Finishing / pcs finished
  Final Cost = sum of the seven rows
Sizing Receipts that name no finished article are shared between the articles by their woven pieces."""
import frappe
from frappe import _
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import pct, q, r2

PARTICULARS = [
	("yarn", "Yarn Cost / Pcs"),
	("sizing", "Sizing Charges / Pcs"),
	("weaving", "Weaving Charges / Pcs"),
	("dyeing", "Dyeing Charges / Pcs"),
	("hemming", "Hemming Charges / Pcs"),
	("stitching", "Stitching & Finishing Charges / Pcs"),
	("trims", "Trims & Accessories / Pcs"),
]
SHORT = {"yarn": "Yarn", "sizing": "Sizing", "weaving": "Weaving", "dyeing": "Dyeing", "hemming": "Hemming", "stitching": "Stitching", "trims": "Trims"}
# stage that supplies the piece count of each cost row
BASIS = {"yarn": "woven", "sizing": "woven", "weaving": "woven", "dyeing": "dyed", "hemming": "hemmed", "stitching": "finished", "trims": "finished"}


def _valuation_rate(item_code, cache):
	"""Item valuation rate, else the last non-zero valuation rate on the Stock Ledger."""
	if item_code not in cache:
		rate = flt(frappe.db.get_value("Item", item_code, "valuation_rate")) if item_code else 0
		if not rate and item_code:
			rows = q("select valuation_rate from `tabStock Ledger Entry` where item_code = %s and is_cancelled = 0 and ifnull(valuation_rate, 0) > 0 "
				"order by posting_date desc, creation desc limit 1", (item_code,))
			rate = flt(rows[0].valuation_rate) if rows else 0
		cache[item_code] = rate
	return cache[item_code]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.get("sales_order"):
		return [{"label": _("Particulars"), "fieldname": "particulars", "fieldtype": "Data", "width": 260}], [], _("Select a Sales Order."), None, []

	so = filters.sales_order
	items = q(
		"select item_code, max(item_name) as item_name, sum(case when ifnull(custom_ab_qty, 0) > 0 then custom_ab_qty else qty end) as qty, "
		"min(custom_towel_costing_sheet) as tcs from `tabSales Order Item` where parent = %s group by item_code order by min(idx)",
		(so,),
	)
	articles = [i.item_code for i in items]
	cost = {k: {a: 0.0 for a in articles} for k in ("yarn", "sizing", "weaving", "dyeing", "hemming", "stitching", "trims")}
	pcs = {k: {a: 0.0 for a in articles} for k in ("woven", "dyed", "hemmed", "finished")}

	def add(target, rows, key="k", val="v"):
		for r in rows:
			if r[key] in target:
				target[r[key]] += flt(r[val])

	# ---- pieces per stage
	add(pcs["woven"], q("select i.item as k, sum(i.finish_qty) as v from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent "
		"where d.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(pcs["woven"], q("select i.finish_item as k, sum(i.pcs_actual) as v from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent "
		"where w.docstatus = 1 and i.sales_order = %s group by i.finish_item", (so,)))
	add(pcs["dyed"], q("select i.item as k, sum(i.received_qty) as v from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent "
		"where d.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(pcs["hemmed"], q("select i.item as k, sum(i.a_qty + i.b_qty) as v from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent "
		"where h.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(pcs["finished"], q("select i.finish_item as k, sum(i.total_qty) as v from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` s on s.name = i.parent "
		"where s.docstatus = 1 and i.sales_order = %s group by i.finish_item", (so,)))

	# ---- cost per stage
	add(cost["weaving"], q("select i.item as k, sum(ifnull(i.unit_price, 0)) as v from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent "
		"where d.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(cost["dyeing"], q("select i.item as k, sum(i.amount) as v from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent "
		"where d.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(cost["hemming"], q("select i.item as k, sum((i.a_qty + i.b_qty) * coalesce(nullif(i.hemming_rate, 0), h.hemming_rate, 0)) as v from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent "
		"where h.docstatus = 1 and i.sales_order = %s group by i.item", (so,)))
	add(cost["stitching"], q("select i.finish_item as k, sum(i.total_qty * (coalesce(nullif(i.stitching_charges, 0), s.stitching_rate, 0) + ifnull(i.packing_charges, 0))) as v from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` s on s.name = i.parent "
		"where s.docstatus = 1 and i.sales_order = %s group by i.finish_item", (so,)))

	# Trims & accessories: raw-material lines (not the towel itself) of the Manufacture Stock Entries of each Stitching and Finishing
	for sf in q("select distinct s.manufacture_stock_entries as v from `tabStitching and Finishing` s inner join `tabStitching and Finishing Item` i on i.parent = s.name "
		"where s.docstatus = 1 and i.sales_order = %s", (so,)):
		for se_name in [n.strip() for n in (sf.v or "").split("\n") if n.strip()]:
			lines = q("select item_code, amount, ifnull(s_warehouse, '') as s_warehouse, ifnull(is_finished_item, 0) as fin from `tabStock Entry Detail` where parent = %s", (se_name,))
			made = [l.item_code for l in lines if l.fin and l.item_code in cost["trims"]]
			if made:
				cost["trims"][made[0]] += sum(flt(l.amount) for l in lines if l.s_warehouse and not l.fin and l.item_code != made[0])

	# Sizing Receipts: yarn value + sizing charges, by finished article when named, else shared by woven pieces.
	# Yarn value = the receipt's Value of Yarn; when that is 0 (stock / free yarn with no rate on the receipt) the yarn lbs are
	# costed at the yarn's valuation rate (Item, else its last Stock Ledger rate).
	shared = {"yarn": 0.0, "sizing": 0.0}
	rate_cache = {}
	for r in q("select name, ifnull(fabric_construction, '') as art, ifnull(value_of_yarn, 0) as yarn, ifnull(sizing_amount, 0) as sizing, yarn_item, ifnull(lbs, 0) as lbs "
		"from `tabSizing Receipt` where docstatus = 1 and sales_order = %s", (so,)):
		yarn_value = flt(r.yarn)
		if not yarn_value:
			rows = q("select yarn_item, ifnull(lbs, 0) as lbs, ifnull(yarn_item_rate, 0) as rate from `tabSizing Receipt Yarn` where parent = %s", (r.name,)) or [
				frappe._dict(yarn_item=r.yarn_item, lbs=r.lbs, rate=0)
			]
			yarn_value = sum(flt(x.lbs) * (flt(x.rate) or _valuation_rate(x.yarn_item, rate_cache)) for x in rows)
		if r.art in cost["yarn"]:
			cost["yarn"][r.art] += yarn_value
			cost["sizing"][r.art] += flt(r.sizing)
		else:
			shared["yarn"] += yarn_value
			shared["sizing"] += flt(r.sizing)

	# Weft / other yarn consumed at weaving: the raw-material rows of the Manufacture Stock Entries of this order's Weaving Receipts,
	# booked on the finished article of each entry (split by finished qty when an entry has several)
	for se in q("select distinct se.name from `tabStock Entry` se where se.docstatus = 1 and ifnull(se.custom_weaving_receipt, '') != '' and se.custom_weaving_receipt in "
		"(select i.parent from `tabWeaving Receipt Item` i where i.sales_order = %s)", (so,)):
		lines = q("select item_code, qty, amount, ifnull(s_warehouse, '') as s_warehouse, ifnull(is_finished_item, 0) as fin from `tabStock Entry Detail` where parent = %s", (se.name,))
		consumed = sum(flt(l.amount) for l in lines if l.s_warehouse and not l.fin)
		made = {l.item_code: flt(l.qty) for l in lines if l.fin and l.item_code in cost["yarn"]}
		total_made = sum(made.values())
		for a, n in made.items():
			cost["yarn"][a] += consumed * (n / total_made if total_made else 0)

	# External weaving: Weaving Receipt Items woven under a contract that is not Internal (Internal is costed from Daily Loom Production)
	# = actual lbs x the contract's Weaving Rate Per Lbs
	for r in q("select i.finish_item as k, sum(ifnull(i.weight_actual_lbs, 0) * ifnull(wc.weaving_rate_per_lbs, 0)) as v from `tabWeaving Receipt Item` i "
		"inner join `tabWeaving Receipt` w on w.name = i.parent inner join `tabWeaving Contract` wc on wc.name = i.weaving_contract "
		"where w.docstatus = 1 and i.sales_order = %s and ifnull(wc.type, '') != 'Internal' group by i.finish_item", (so,)):
		if r.k in cost["weaving"]:
			cost["weaving"][r.k] += flt(r.v)
	woven_total = sum(pcs["woven"].values())
	for a in articles:
		share = (pcs["woven"][a] / woven_total) if woven_total else (1.0 / len(articles) if articles else 0)
		cost["yarn"][a] += shared["yarn"] * share
		cost["sizing"][a] += shared["sizing"] * share

	# ---- per piece
	def per_pc(key, art):
		n = pcs[BASIS[key]][art]
		return cost[key][art] / n if n else 0.0

	columns = [{"label": _("Particulars"), "fieldname": "particulars", "fieldtype": "Data", "width": 270}]
	for i, it in enumerate(items):
		columns.append({"label": it.item_name or it.item_code, "fieldname": "a%d" % i, "fieldtype": "Currency", "width": 150})
	columns.append({"label": _("All Articles (Avg)"), "fieldname": "avg", "fieldtype": "Currency", "width": 150})

	data = []
	finals = {a: 0.0 for a in articles}
	totals = {k: 0.0 for k, _l in PARTICULARS}
	avg_pc = {}
	for key, label in PARTICULARS:
		row = {"particulars": _(label)}
		for i, a in enumerate(articles):
			v = per_pc(key, a)
			row["a%d" % i] = v
			finals[a] += v
		tot_cost = sum(cost[key].values())
		tot_pcs = sum(pcs[BASIS[key]].values())
		avg_pc[key] = tot_cost / tot_pcs if tot_pcs else 0.0
		row["avg"] = avg_pc[key]
		totals[key] = tot_cost
		data.append(row)
	final = {"particulars": _("Final Cost"), "final_row": 1, "avg": sum(avg_pc.values())}
	for i, a in enumerate(articles):
		final["a%d" % i] = finals[a]
	data.append(final)

	# ---- dashboard
	ordered = sum(flt(i.qty) for i in items)
	finished = sum(pcs["finished"].values())
	total_cost = sum(totals.values())
	biggest = max(totals, key=lambda k: totals[k]) if total_cost else None
	label_of = dict(PARTICULARS)
	budget = 0.0
	for i in items:
		ct = frappe.db.get_value("Towel Costing Sheet Costing Total", {"parent": i.tcs, "finish_item": i.item_code}, "total_cost") if i.tcs else 0
		budget += flt(ct) * flt(i.qty)
	budget_pc = budget / ordered if ordered else 0.0
	summary = [
		{"value": ordered, "label": _("Order Qty (AB)"), "datatype": "Float", "indicator": "Blue"},
		{"value": sum(pcs["woven"].values()), "label": _("Pcs Woven"), "datatype": "Float", "indicator": "Blue"},
		{"value": sum(pcs["dyed"].values()), "label": _("Pcs Dyed"), "datatype": "Float", "indicator": "Blue"},
		{"value": finished, "label": _("Pcs Finished"), "datatype": "Float", "indicator": "Green"},
		{"value": total_cost, "label": _("Total Cost Booked"), "datatype": "Currency", "indicator": "Orange"},
		{"value": final["avg"], "label": _("Final Cost / Pc (Avg)"), "datatype": "Currency", "indicator": "Red" if budget_pc and final["avg"] > budget_pc else "Green"},
		{"value": budget_pc, "label": _("TCS Budget / Pc"), "datatype": "Currency", "indicator": "Grey"},
		{"value": pct(final["avg"] - budget_pc, budget_pc), "label": _("Over / Under Budget %"), "datatype": "Percent", "indicator": "Red" if final["avg"] > budget_pc else "Green"},
	]
	if biggest:
		summary.append({"value": pct(totals[biggest], total_cost), "label": _("Largest Share: {0}").format(_(label_of[biggest])), "datatype": "Percent", "indicator": "Purple"})

	# pie chart: share of every stage in the average Final Cost / Pc, percentages in the labels
	final_avg = final["avg"]
	chart = {
		"data": {
			"labels": ["%s %s%%" % (SHORT[k], pct(avg_pc[k], final_avg)) for k, _lbl in PARTICULARS],
			"datasets": [{"name": _("Cost / Pc"), "values": [r2(avg_pc[k]) for k, _lbl in PARTICULARS]}],
		},
		"type": "pie",
		"colors": ["#2e86c1", "#8e44ad", "#16a085", "#e67e22", "#c0392b", "#7f8c8d", "#f1c40f"],
	}
	message = _("Cost per piece = actual cost booked at the stage / pieces produced by that stage. Yarn is the warp yarn on the Sizing Receipts (at valuation rate when the receipt has no rate) plus the weft yarn consumed by the Weaving Receipts, Sizing the sizing charges, "
		"Weaving the Unit Price of Daily Loom Production plus external Weaving Receipts (actual lbs x contract rate), Dyeing the Dyeing Receipt amounts, Hemming the row rates of Long Hemming, Stitching the Stitching + Packing Charges of Stitching & Finishing and Trims the accessories consumed in Stitching & Finishing.")
	return columns, data, message, chart, summary
