"""Production Tracker: (1) the complete pipeline of one Sales Order - yarn, contracts, sizing, weaving, dyeing, cutting to packing,
delivery - with quantities and parties, and (2) a day-wise production report (loom-wise weaving, colour-wise dyeing, cutting / stitching /
packing). Used by the 'production-tracker' page."""
import frappe
from frappe.utils import flt


def q(sql, args=()):
	return frappe.db.sql(sql, args, as_dict=True)


def r3(v):
	return round(flt(v), 3)


def section(title, columns, rows, note="", totals=True):
	"""columns: [(key, label, is_number)]"""
	return {
		"title": title,
		"note": note,
		"totals": 1 if totals else 0,
		"columns": [{"k": k, "label": lb, "num": 1 if num else 0} for k, lb, num in columns],
		"rows": rows,
	}


def color_map():
	"""{colour name: css colour} from the Color doctype (for the colour dots)."""
	try:
		if frappe.db.exists("DocType", "Color") and frappe.get_meta("Color").has_field("color"):
			return {r.name: r.color for r in q("select name, color from `tabColor` where ifnull(color, '') != ''")}
	except Exception:
		pass
	return {}


def _uniq(values, limit=3):
	out = []
	for v in values:
		if v and v not in out:
			out.append(v)
	return out[:limit] + (["+%d" % (len(out) - limit)] if len(out) > limit else [])


def build_steps(ordered_ab, yarn_rows, wc_rows, sizing_rows, weave_rows, dye, cut_rows, woven, dyed, hemmed, finished, cartons, delivered):
	"""The pipeline as a handful of steps (icon, main figure, parties, progress 0-1, state)."""
	def state(value, progress):
		if not value:
			return "idle"
		return "done" if progress is not None and progress >= 0.99 else "active"

	def ratio(a, b):
		return min(1.0, flt(a) / flt(b)) if flt(b) else None

	yarn_in = sum(flt(r["received"]) for r in yarn_rows)
	yarn_plan = sum(flt(r["qty"]) for r in yarn_rows if r["source"] == "Purchase Order")
	yarn_po_recv = sum(flt(r["received"]) for r in yarn_rows if r["source"] == "Purchase Order")
	size_prog = sum(flt(r["meters"]) for r in sizing_rows if r["kind"] == "Sizing Program")
	size_rec = sum(flt(r["meters"]) for r in sizing_rows if r["kind"] != "Sizing Program")
	contract_qty = sum(flt(r["qty"]) for r in wc_rows)
	dyed_sent = sum(v["sent"] for v in dye.values())
	steps = [
		{"key": "yarn", "label": "Yarn", "icon": "🧶", "value": r3(yarn_in), "unit": "lbs", "parties": _uniq([r["party"] for r in yarn_rows]), "progress": ratio(yarn_po_recv, yarn_plan) if yarn_plan else None},
		{"key": "contract", "label": "Weaving Contracts", "icon": "📝", "value": len(wc_rows), "unit": "contracts", "parties": _uniq([r["weaver"] for r in wc_rows]), "progress": ratio(contract_qty, ordered_ab)},
		{"key": "sizing", "label": "Sizing & Beams", "icon": "📐", "value": r3(size_rec), "unit": "m beams", "parties": _uniq([r["party"] for r in sizing_rows]), "progress": ratio(size_rec, size_prog)},
		{"key": "weaving", "label": "Weaving", "icon": "🏭", "value": r3(woven), "unit": "pcs", "parties": _uniq([r["weaver"] for r in weave_rows]), "progress": ratio(woven, ordered_ab), "note": "%d loom(s)" % len({r["loom"] for r in weave_rows if r["loom"]})},
		{"key": "dyeing", "label": "Dyeing", "icon": "🎨", "value": r3(dyed), "unit": "pcs", "parties": _uniq([k[0] for k in dye]), "progress": ratio(dyed, ordered_ab), "note": "%s sent" % r3(dyed_sent)},
		{"key": "cutting", "label": "Cutting & Hemming", "icon": "✂️", "value": r3(hemmed), "unit": "pcs", "parties": _uniq([r["party"] for r in cut_rows if r["stage"] == "Long hemming"]), "progress": ratio(hemmed, ordered_ab)},
		{"key": "finishing", "label": "Stitching & Packing", "icon": "📦", "value": r3(finished), "unit": "pcs", "parties": _uniq([r["party"] for r in cut_rows if r["stage"].startswith("Stitching")]), "progress": ratio(finished, ordered_ab), "note": "%s cartons" % r3(cartons)},
		{"key": "delivery", "label": "Delivered", "icon": "🚚", "value": r3(delivered), "unit": "pcs", "parties": [], "progress": ratio(delivered, ordered_ab)},
	]
	for st in steps:
		st["state"] = state(st["value"], st["progress"])
	return steps


# ───────────────────────────── one Sales Order ─────────────────────────────
@frappe.whitelist()
def get_order_tracking(sales_order):
	so = q(
		"select name, customer, customer_name, transaction_date, delivery_date, status, total_qty, per_delivered from `tabSales Order` where name = %s",
		(sales_order,),
	)
	if not so:
		frappe.throw("Sales Order {0} not found".format(sales_order))
	so = so[0]
	events = []   # chronological log: [date, stage, document type, document, party, qty, unit]

	def ev(date, stage, doctype, name, party, qty, unit="pcs"):
		if date:
			events.append({"date": str(date), "stage": stage, "doctype": doctype, "name": name, "party": party or "", "qty": r3(qty), "unit": unit})

	ev(so.transaction_date, "Order", "Sales Order", so.name, so.customer_name, so.total_qty)

	# ---- order lines
	lines = q(
		"select item_code, item_name, custom_color as color, qty, custom_ab_qty as ab_qty from `tabSales Order Item` where parent = %s order by idx",
		(sales_order,),
	)
	ordered = sum(flt(r.qty) for r in lines)
	ordered_ab = sum(flt(r.ab_qty) or flt(r.qty) for r in lines)
	sections = [section("Order lines", [("item_code", "Item", 0), ("color", "Color", 0), ("qty", "Order Qty (A)", 1), ("ab_qty", "AB Qty", 1)],
		[{"item_code": r.item_code, "color": r.color or "", "qty": r3(r.qty), "ab_qty": r3(r.ab_qty or r.qty)} for r in lines])]

	# ---- contracts of this order
	wcs = q(
		"""select w.name, w.date, w.weaver, ifnull(s.supplier_name, w.weaver) as weaver_name, w.type, w.construction, w.fabric_qty
		from `tabWeaving Contract` w left join `tabSupplier` s on s.name = w.weaver where w.docstatus = 1 and w.sales_order = %s order by w.date""",
		(sales_order,),
	)
	wc_names = [w.name for w in wcs] or ["__none__"]
	marks = ", ".join(["%s"] * len(wc_names))

	# ---- yarn: purchase orders + yarn received on the contracts (customer supplied)
	yarn_rows = []
	yarn_in = 0.0
	for r in q(
		"""select p.name, p.transaction_date, ifnull(p.supplier_name, p.supplier) as party, i.item_code, i.qty, i.received_qty, i.uom
		from `tabPurchase Order Item` i inner join `tabPurchase Order` p on p.name = i.parent
		where p.docstatus = 1 and i.sales_order = %s order by p.transaction_date""",
		(sales_order,),
	):
		yarn_rows.append({"source": "Purchase Order", "doc": r.name, "party": r.party, "item": r.item_code, "qty": r3(r.qty), "received": r3(r.received_qty), "balance": r3(flt(r.qty) - flt(r.received_qty)), "date": str(r.transaction_date or "")})
		yarn_in += flt(r.received_qty)
		ev(r.transaction_date, "Yarn", "Purchase Order", r.name, r.party, r.qty, r.uom or "lbs")
	for r in q(
		"""select se.name, se.posting_date, d.item_code, d.qty, d.brand, d.batch_no, w.customer
		from `tabStock Entry Detail` d inner join `tabStock Entry` se on se.name = d.parent inner join `tabWeaving Contract` w on w.name = se.weaving_contract
		where se.docstatus = 1 and se.purpose = 'Material Receipt' and se.weaving_contract in (%s) order by se.posting_date""" % marks,
		tuple(wc_names),
	):
		yarn_rows.append({"source": "Customer supplied", "doc": r.name, "party": r.customer or "", "item": r.item_code, "qty": r3(r.qty), "received": r3(r.qty), "balance": 0, "date": str(r.posting_date or "")})
		yarn_in += flt(r.qty)
		ev(r.posting_date, "Yarn", "Stock Entry", r.name, r.customer, r.qty, "lbs")
	sections.append(section("Yarn - where it came from", [("source", "Source", 0), ("doc", "Document", 0), ("party", "Supplier / Customer", 0), ("item", "Yarn", 0), ("qty", "Qty", 1), ("received", "Received", 1), ("balance", "Balance", 1), ("date", "Date", 0)], yarn_rows))

	# ---- weaving contracts (who weaves)
	woven_by_wc = {}
	for r in q("select weaving_contract as wc, sum(pcs_actual) as pcs from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent where w.docstatus = 1 and weaving_contract in (%s) group by weaving_contract" % marks, tuple(wc_names)):
		woven_by_wc[r.wc] = woven_by_wc.get(r.wc, 0) + flt(r.pcs)
	for r in q("select weaving_contract as wc, sum(finish_qty) as pcs from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent where d.docstatus = 1 and weaving_contract in (%s) group by weaving_contract" % marks, tuple(wc_names)):
		woven_by_wc[r.wc] = woven_by_wc.get(r.wc, 0) + flt(r.pcs)
	wc_rows = []
	for w in wcs:
		done = woven_by_wc.get(w.name, 0)
		wc_rows.append({"doc": w.name, "weaver": w.weaver_name, "type": w.type or "", "item": w.construction or "", "qty": r3(w.fabric_qty), "woven": r3(done), "balance": r3(flt(w.fabric_qty) - done), "date": str(w.date or "")})
		ev(w.date, "Weaving Contract", "Weaving Contract", w.name, w.weaver_name, w.fabric_qty)
	sections.append(section("Weaving contracts - who weaves", [("doc", "Contract", 0), ("weaver", "Weaver", 0), ("type", "Type", 0), ("item", "Item", 0), ("qty", "Contract Qty", 1), ("woven", "Woven", 1), ("balance", "Balance", 1), ("date", "Date", 0)], wc_rows))

	# ---- sizing
	sizing_rows = []
	for r in q(
		"""select p.name, p.date, ifnull(s.supplier_name, p.supplier) as party, p.lbs_issue, p.net_meter
		from `tabSizing Program` p left join `tabSupplier` s on s.name = p.supplier
		where p.docstatus < 2 and (p.sales_order = %s or p.weaving_contract in (%s)
			or exists (select 1 from `tabSizing Program Yarn` y where y.parent = p.name and y.weaving_contract in (%s))) order by p.date""" % ("%s", marks, marks),
		(sales_order,) + tuple(wc_names) + tuple(wc_names),
	):
		sizing_rows.append({"kind": "Sizing Program", "doc": r.name, "party": r.party or "", "date": str(r.date or ""), "lbs": r3(r.lbs_issue), "meters": r3(r.net_meter)})
		ev(r.date, "Sizing", "Sizing Program", r.name, r.party, r.lbs_issue, "lbs")
	for r in q(
		"""select r.name, r.date, ifnull(s.supplier_name, p.supplier) as party, r.lbs, r.beem_length, r.set_no
		from `tabSizing Receipt` r left join `tabSizing Program` p on p.name = r.sizing_program left join `tabSupplier` s on s.name = p.supplier
		where r.docstatus = 1 and (r.sales_order = %s or exists (select 1 from `tabSizing Receipt Yarn` y where y.parent = r.name and y.sales_order = %s)) order by r.date""",
		(sales_order, sales_order),
	):
		sizing_rows.append({"kind": "Sizing Receipt (beams)", "doc": r.name, "party": r.party or "", "date": str(r.date or ""), "lbs": r3(r.lbs), "meters": r3(r.beem_length)})
		ev(r.date, "Beams", "Sizing Receipt", r.name, r.party, r.beem_length, "m")
	sections.append(section("Sizing - who sized it", [("kind", "Document", 0), ("doc", "Name", 0), ("party", "Sizing Party", 0), ("date", "Date", 0), ("lbs", "LBS", 1), ("meters", "Meters", 1)], sizing_rows))

	# ---- weaving production (looms and outside weavers)
	weave_rows, woven = [], 0.0
	for r in q(
		"""select ifnull(i.loom, '') as loom, ifnull(s.supplier_name, i.weaver) as weaver, i.item, sum(i.finish_qty) as pcs, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.c_qty) as c,
			count(distinct d.date) as days, min(d.date) as first_day, max(d.date) as last_day
		from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent left join `tabSupplier` s on s.name = i.weaver
		where d.docstatus = 1 and i.sales_order = %s group by i.loom, s.supplier_name, i.weaver, i.item order by pcs desc""",
		(sales_order,),
	):
		weave_rows.append({"source": "Own looms", "loom": r.loom, "weaver": r.weaver or "", "item": r.item, "pcs": r3(r.pcs), "a": r3(r.a), "b": r3(r.b), "c": r3(r.c), "days": r.days, "first": str(r.first_day or ""), "last": str(r.last_day or "")})
		woven += flt(r.pcs)
	for r in q(
		"""select ifnull(s.supplier_name, w.weaver) as weaver, i.finish_item as item, sum(i.pcs_actual) as pcs, count(distinct w.date) as days, min(w.date) as first_day, max(w.date) as last_day, max(w.name) as doc
		from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent left join `tabSupplier` s on s.name = w.weaver
		where w.docstatus = 1 and i.sales_order = %s group by s.supplier_name, w.weaver, i.finish_item order by pcs desc""",
		(sales_order,),
	):
		weave_rows.append({"source": "Weaver receipts", "loom": "", "weaver": r.weaver or "", "item": r.item, "pcs": r3(r.pcs), "a": "", "b": "", "c": "", "days": r.days, "first": str(r.first_day or ""), "last": str(r.last_day or "")})
		woven += flt(r.pcs)
		ev(r.last_day, "Weaving", "Weaving Receipt", r.doc, r.weaver, r.pcs)
	for r in q(
		"""select d.date, d.name, ifnull(i.loom, '') as loom, ifnull(s.supplier_name, i.weaver) as weaver, sum(i.finish_qty) as pcs
		from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent left join `tabSupplier` s on s.name = i.weaver
		where d.docstatus = 1 and i.sales_order = %s group by d.date, d.name, i.loom, s.supplier_name, i.weaver""",
		(sales_order,),
	):
		ev(r.date, "Weaving", "Daily Loom Production", r.name, "{0} {1}".format(r.loom, r.weaver).strip(), r.pcs)
	sections.append(section("Weaving - looms and weavers", [("source", "Source", 0), ("loom", "Loom", 0), ("weaver", "Weaver", 0), ("item", "Item", 0), ("pcs", "Pcs", 1), ("a", "A", 1), ("b", "B", 1), ("c", "C", 1), ("days", "Days", 1), ("first", "First", 0), ("last", "Last", 0)], weave_rows))

	# ---- dyeing: sent / received, colour-wise
	dye = {}
	for r in q(
		"""select ifnull(i.color, '') as color, ifnull(s.supplier_name, f.supplier) as party, sum(i.qty) as qty, f.name, f.date
		from `tabFabric Issuance Entry Item` i inner join `tabFabric Issuance Entry` f on f.name = i.parent left join `tabSupplier` s on s.name = f.supplier
		where f.docstatus = 1 and i.sales_order = %s group by i.color, s.supplier_name, f.supplier, f.name, f.date""",
		(sales_order,),
	):
		d = dye.setdefault((r.party or "", r.color), {"sent": 0.0, "received": 0.0, "rolls": 0.0, "kg": 0.0})
		d["sent"] += flt(r.qty)
		ev(r.date, "Dyeing", "Fabric Issuance Entry", r.name, r.party, r.qty)
	dyed = 0.0
	for r in q(
		"""select ifnull(i.color, '') as color, ifnull(s.supplier_name, d.supplier) as party, sum(i.received_qty) as qty, sum(i.rolls_received) as rolls, sum(i.weight_received_kg) as lbs, d.name, d.date
		from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent left join `tabSupplier` s on s.name = d.supplier
		where d.docstatus = 1 and i.sales_order = %s group by i.color, s.supplier_name, d.supplier, d.name, d.date""",
		(sales_order,),
	):
		x = dye.setdefault((r.party or "", r.color), {"sent": 0.0, "received": 0.0, "rolls": 0.0, "kg": 0.0})
		x["received"] += flt(r.qty)
		x["rolls"] += flt(r.rolls)
		x["kg"] += flt(r.lbs)
		dyed += flt(r.qty)
		ev(r.date, "Dyed fabric received", "Dyeing Receipt", r.name, r.party, r.qty)
	sections.append(section("Dyeing - colour-wise", [("party", "Dyer", 0), ("color", "Color", 0), ("sent", "Sent", 1), ("received", "Received", 1), ("balance", "Balance", 1), ("rolls", "Rolls", 1), ("lbs", "Weight (LBS)", 1)],
		[{"party": k[0], "color": k[1], "sent": r3(v["sent"]), "received": r3(v["received"]), "balance": r3(v["sent"] - v["received"]), "rolls": r3(v["rolls"]), "lbs": r3(v["kg"])} for k, v in sorted(dye.items())]))

	# ---- cutting to packing
	cut_rows, hemmed, finished, cartons = [], 0.0, 0.0, 0.0
	for r in q(
		"""select i.color, sum(i.pcs) as pcs, d.name, d.date from `tabDyed Fabric Issuance Item` i inner join `tabDyed Fabric Issuance` d on d.name = i.parent
		where d.docstatus = 1 and i.sales_order = %s group by i.color, d.name, d.date""", (sales_order,)):
		cut_rows.append({"stage": "Dyed fabric issued", "party": "", "dept": "", "color": r.color or "", "a": "", "b": "", "pcs": r3(r.pcs), "ctn": "", "date": str(r.date or "")})
		ev(r.date, "Dyed fabric issued", "Dyed Fabric Issuance", r.name, "", r.pcs)
	for r in q(
		"""select i.color, ifnull(s.supplier_name, h.supplier) as party, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.issued_pcs) as pcs, h.name, h.date
		from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent left join `tabSupplier` s on s.name = h.supplier
		where h.docstatus = 1 and i.sales_order = %s group by i.color, s.supplier_name, h.supplier, h.name, h.date""", (sales_order,)):
		cut_rows.append({"stage": "Long hemming", "party": r.party or "", "dept": "", "color": r.color or "", "a": r3(r.a), "b": r3(r.b), "pcs": r3(flt(r.a) + flt(r.b)), "ctn": "", "date": str(r.date or "")})
		hemmed += flt(r.a) + flt(r.b)
		ev(r.date, "Long hemming", "Long Hemming", r.name, r.party, flt(r.a) + flt(r.b))
	for r in q(
		"""select i.color, ifnull(s.supplier_name, f.supplier) as party, ifnull(f.department, '') as dept, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.total_qty) as pcs, sum(i.total_ctn) as ctn, f.name, f.date
		from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` f on f.name = i.parent left join `tabSupplier` s on s.name = f.supplier
		where f.docstatus = 1 and i.sales_order = %s group by i.color, s.supplier_name, f.supplier, f.department, f.name, f.date""", (sales_order,)):
		cut_rows.append({"stage": "Stitching & finishing", "party": r.party or "", "dept": r.dept, "color": r.color or "", "a": r3(r.a), "b": r3(r.b), "pcs": r3(r.pcs), "ctn": r3(r.ctn), "date": str(r.date or "")})
		finished += flt(r.pcs)
		cartons += flt(r.ctn)
		ev(r.date, "Stitching & finishing", "Stitching and Finishing", r.name, r.party, r.pcs)
	sections.append(section("Cutting to packing", [("stage", "Stage", 0), ("party", "Party", 0), ("dept", "Department", 0), ("color", "Color", 0), ("a", "A", 1), ("b", "B", 1), ("pcs", "Pcs", 1), ("ctn", "Cartons", 1), ("date", "Date", 0)], cut_rows))

	# ---- delivery
	deliv_rows, delivered = [], 0.0
	for r in q(
		"""select d.name, d.posting_date, d.customer_name, sum(i.qty) as qty from `tabDelivery Note Item` i inner join `tabDelivery Note` d on d.name = i.parent
		where d.docstatus = 1 and i.against_sales_order = %s group by d.name, d.posting_date, d.customer_name""", (sales_order,)):
		deliv_rows.append({"doc": r.name, "date": str(r.posting_date or ""), "party": r.customer_name or "", "qty": r3(r.qty)})
		delivered += flt(r.qty)
		ev(r.posting_date, "Delivered", "Delivery Note", r.name, r.customer_name, r.qty)
	sections.append(section("Delivery", [("doc", "Delivery Note", 0), ("date", "Date", 0), ("party", "Customer", 0), ("qty", "Qty", 1)], deliv_rows))

	funnel = [
		{"label": "Ordered", "value": r3(ordered_ab), "unit": "pcs (AB)"},
		{"label": "Woven", "value": r3(woven), "unit": "pcs"},
		{"label": "Dyed fabric received", "value": r3(dyed), "unit": "pcs"},
		{"label": "Hemmed", "value": r3(hemmed), "unit": "pcs"},
		{"label": "Finished (ready)", "value": r3(finished), "unit": "pcs"},
		{"label": "Delivered", "value": r3(delivered), "unit": "pcs"},
	]
	events.sort(key=lambda e: e["date"])
	steps = build_steps(ordered_ab, yarn_rows, wc_rows, sizing_rows, weave_rows, dye, cut_rows, woven, dyed, hemmed, finished, cartons, delivered)
	return {
		"colors": color_map(),
		"steps": steps,
		"order": {"name": so.name, "customer": so.customer_name or so.customer, "delivery_date": str(so.delivery_date or ""), "order_date": str(so.transaction_date or ""),
			"status": so.status, "ordered": r3(ordered), "ordered_ab": r3(ordered_ab), "cartons": r3(cartons), "yarn_received": r3(yarn_in)},
		"funnel": funnel,
		"sections": sections,
		"events": events,
	}


# ───────────────────────────── day-wise ─────────────────────────────
@frappe.whitelist()
def get_day_report(from_date, to_date=None):
	to_date = to_date or from_date
	args = (from_date, to_date)
	sections = []

	loom = q(
		"""select d.date, ifnull(i.loom, '') as loom, ifnull(s.supplier_name, i.weaver) as weaver, i.item, sum(i.finish_qty) as pcs, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.c_qty) as c,
			sum(i.cut_pcs_qty) as cut, sum(i.weight_kg) as kg, group_concat(distinct i.sales_order) as orders
		from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent left join `tabSupplier` s on s.name = i.weaver
		where d.docstatus = 1 and d.date between %s and %s group by d.date, i.loom, s.supplier_name, i.weaver, i.item order by d.date, i.loom""", args)
	loom_rows = [{"date": str(r.date), "loom": r.loom, "weaver": r.weaver or "", "item": r.item or "", "pcs": r3(r.pcs), "a": r3(r.a), "b": r3(r.b), "c": r3(r.c), "cut": r3(r.cut), "kg": r3(r.kg), "orders": r.orders or ""} for r in loom]
	sections.append(section("Weaving - loom-wise", [("date", "Date", 0), ("loom", "Loom", 0), ("weaver", "Weaver", 0), ("item", "Item", 0), ("pcs", "Pcs", 1), ("a", "A", 1), ("b", "B", 1), ("c", "C", 1), ("cut", "Cut Pcs", 1), ("kg", "Weight (Kg)", 1), ("orders", "Sales Orders", 0)], loom_rows))

	wr = q(
		"""select w.date, ifnull(s.supplier_name, w.weaver) as weaver, i.finish_item as item, sum(i.pcs_actual) as pcs, sum(i.no_of_rolls) as rolls, sum(i.weight_actual) as kg, group_concat(distinct i.sales_order) as orders
		from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent left join `tabSupplier` s on s.name = w.weaver
		where w.docstatus = 1 and w.date between %s and %s group by w.date, s.supplier_name, w.weaver, i.finish_item order by w.date""", args)
	sections.append(section("Weaving - received from weavers", [("date", "Date", 0), ("weaver", "Weaver", 0), ("item", "Item", 0), ("pcs", "Pcs", 1), ("rolls", "Rolls", 1), ("kg", "Weight", 1), ("orders", "Sales Orders", 0)],
		[{"date": str(r.date), "weaver": r.weaver or "", "item": r.item or "", "pcs": r3(r.pcs), "rolls": r3(r.rolls), "kg": r3(r.kg), "orders": r.orders or ""} for r in wr]))

	sent = q(
		"""select f.date, ifnull(i.color, '') as color, ifnull(s.supplier_name, f.supplier) as party, sum(i.qty) as pcs, sum(i.weight_kg) as kg, group_concat(distinct i.sales_order) as orders
		from `tabFabric Issuance Entry Item` i inner join `tabFabric Issuance Entry` f on f.name = i.parent left join `tabSupplier` s on s.name = f.supplier
		where f.docstatus = 1 and f.date between %s and %s group by f.date, i.color, s.supplier_name, f.supplier order by f.date, i.color""", args)
	sections.append(section("Dyeing - sent to dyer, colour-wise", [("date", "Date", 0), ("color", "Color", 0), ("party", "Dyer", 0), ("pcs", "Pcs", 1), ("kg", "Weight (Kg)", 1), ("orders", "Sales Orders", 0)],
		[{"date": str(r.date), "color": r.color, "party": r.party or "", "pcs": r3(r.pcs), "kg": r3(r.kg), "orders": r.orders or ""} for r in sent]))

	dyed = q(
		"""select d.date, ifnull(i.color, '') as color, ifnull(s.supplier_name, d.supplier) as party, sum(i.received_qty) as pcs, sum(i.rolls_received) as rolls, sum(i.weight_received_kg) as lbs, group_concat(distinct i.sales_order) as orders
		from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent left join `tabSupplier` s on s.name = d.supplier
		where d.docstatus = 1 and d.date between %s and %s group by d.date, i.color, s.supplier_name, d.supplier order by d.date, i.color""", args)
	sections.append(section("Dyeing - received, colour-wise", [("date", "Date", 0), ("color", "Color", 0), ("party", "Dyer", 0), ("pcs", "Pcs", 1), ("rolls", "Rolls", 1), ("lbs", "Weight (LBS)", 1), ("orders", "Sales Orders", 0)],
		[{"date": str(r.date), "color": r.color, "party": r.party or "", "pcs": r3(r.pcs), "rolls": r3(r.rolls), "lbs": r3(r.lbs), "orders": r.orders or ""} for r in dyed]))

	pack = []
	for r in q(
		"""select d.date, ifnull(i.color, '') as color, sum(i.pcs) as pcs, group_concat(distinct i.sales_order) as orders from `tabDyed Fabric Issuance Item` i
		inner join `tabDyed Fabric Issuance` d on d.name = i.parent where d.docstatus = 1 and d.date between %s and %s group by d.date, i.color""", args):
		pack.append({"date": str(r.date), "stage": "Dyed fabric issued (to cutting)", "party": "", "dept": "", "color": r.color, "a": "", "b": "", "pcs": r3(r.pcs), "ctn": "", "orders": r.orders or ""})
	for r in q(
		"""select h.date, ifnull(i.color, '') as color, ifnull(s.supplier_name, h.supplier) as party, sum(i.a_qty) as a, sum(i.b_qty) as b, group_concat(distinct i.sales_order) as orders
		from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent left join `tabSupplier` s on s.name = h.supplier
		where h.docstatus = 1 and h.date between %s and %s group by h.date, i.color, s.supplier_name, h.supplier""", args):
		pack.append({"date": str(r.date), "stage": "Long hemming", "party": r.party or "", "dept": "", "color": r.color, "a": r3(r.a), "b": r3(r.b), "pcs": r3(flt(r.a) + flt(r.b)), "ctn": "", "orders": r.orders or ""})
	for r in q(
		"""select f.date, ifnull(i.color, '') as color, ifnull(s.supplier_name, f.supplier) as party, ifnull(f.department, '') as dept, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.total_qty) as pcs, sum(i.total_ctn) as ctn,
			group_concat(distinct i.sales_order) as orders
		from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` f on f.name = i.parent left join `tabSupplier` s on s.name = f.supplier
		where f.docstatus = 1 and f.date between %s and %s group by f.date, i.color, s.supplier_name, f.supplier, f.department""", args):
		pack.append({"date": str(r.date), "stage": "Stitching & finishing", "party": r.party or "", "dept": r.dept, "color": r.color, "a": r3(r.a), "b": r3(r.b), "pcs": r3(r.pcs), "ctn": r3(r.ctn), "orders": r.orders or ""})
	pack.sort(key=lambda x: (x["date"], x["stage"]))
	sections.append(section("Cutting to packing", [("date", "Date", 0), ("stage", "Stage", 0), ("party", "Party", 0), ("dept", "Department", 0), ("color", "Color", 0), ("a", "A", 1), ("b", "B", 1), ("pcs", "Pcs", 1), ("ctn", "Cartons", 1), ("orders", "Sales Orders", 0)], pack, totals=False))

	def tot(rows, key):
		return r3(sum(flt(r.get(key)) for r in rows if r.get(key) != ""))

	kpis = [
		{"label": "Woven (own looms)", "value": tot(loom_rows, "pcs"), "unit": "pcs"},
		{"label": "Received from weavers", "value": r3(sum(flt(r.pcs) for r in wr)), "unit": "pcs"},
		{"label": "Sent to dyeing", "value": r3(sum(flt(r.pcs) for r in sent)), "unit": "pcs"},
		{"label": "Dyed fabric received", "value": r3(sum(flt(r.pcs) for r in dyed)), "unit": "pcs"},
		{"label": "Issued to cutting", "value": tot([p for p in pack if p["stage"].startswith("Dyed")], "pcs"), "unit": "pcs"},
		{"label": "Hemmed", "value": tot([p for p in pack if p["stage"] == "Long hemming"], "pcs"), "unit": "pcs"},
		{"label": "Finished / packed", "value": tot([p for p in pack if p["stage"].startswith("Stitching")], "pcs"), "unit": "pcs"},
		{"label": "Cartons", "value": tot([p for p in pack if p["stage"].startswith("Stitching")], "ctn"), "unit": "ctn"},
	]
	return {"from": str(from_date), "to": str(to_date), "kpis": kpis, "sections": sections, "colors": color_map()}
