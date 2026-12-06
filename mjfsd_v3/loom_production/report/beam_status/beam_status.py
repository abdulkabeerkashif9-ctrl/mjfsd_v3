"""Beam Status: every beam batch received from sizing - lbs received, consumed on looms, balance."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, q, r2


def _balance(batch):
	try:
		from erpnext.stock.doctype.batch.batch import get_batch_qty

		res = get_batch_qty(batch_no=batch)
		if isinstance(res, (list, tuple)):
			return sum(flt(x.get("qty")) for x in res)
		return flt(res)
	except Exception:
		return flt(frappe.db.get_value("Batch", batch, "batch_qty"))


def execute(filters=None):
	f = default_dates(filters, 180)
	conds, args = ["r.docstatus = 1", "r.date between %s and %s"], [f.from_date, f.to_date]
	if f.get("sales_order"):
		conds.append("r.sales_order = %s")
		args.append(f.sales_order)
	beams = q(
		"""select r.name, r.date, r.sales_order, r.item, r.set_no, r.beam_no, r.beem_length, r.lbs, r.final_cost_of_beam, r.manufacture_stock_entry
		from `tabSizing Receipt` r where """ + " and ".join(conds) + " and ifnull(r.type, 'Beam') = 'Beam' order by r.date desc, r.name desc", tuple(args))
	items = list({b.item for b in beams if b.item})
	batches = q("select name, item from `tabBatch` where item in (%s)" % ", ".join(["%s"] * len(items)), tuple(items)) if items else []
	data = []
	used = {r.k: r for r in q(
		"""select b as k, sum(m) as m, group_concat(distinct loom) as looms, max(dt) as last_used from (
			select i.pile_beam as b, i.pile_consumption_meters as m, i.loom, d.date as dt from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent where d.docstatus = 1 and ifnull(i.pile_beam, '') != ''
			union all
			select i.ground_beam, i.ground_consumption_meters, i.loom, d.date from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent where d.docstatus = 1 and ifnull(i.ground_beam, '') != '') x group by b""")}
	for b in batches:
		bal = _balance(b.name)
		u = used.get(b.name)
		data.append({"batch": b.name, "item": b.item, "balance_lbs": bal, "used_meters": flt(u.m) if u else 0, "looms": (u.looms or "") if u else "", "last_used": u.last_used if u else None,
			"status": "Empty" if bal <= 0.0001 else ("Running" if u else "Not Started")})
	if f.get("status"):
		data = [d for d in data if d["status"] == f.status]
	columns = [
		{"label": "Beam Batch", "fieldname": "batch", "fieldtype": "Link", "options": "Batch", "width": 160},
		{"label": "Beam Item", "fieldname": "item", "fieldtype": "Link", "options": "Item", "width": 160},
		{"label": "Balance (LBS)", "fieldname": "balance_lbs", "fieldtype": "Float", "width": 110},
		{"label": "Meters Woven Off", "fieldname": "used_meters", "fieldtype": "Float", "width": 120},
		{"label": "Looms Used", "fieldname": "looms", "fieldtype": "Data", "width": 150},
		{"label": "Last Used", "fieldname": "last_used", "fieldtype": "Date", "width": 100},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 100},
	]
	recv_lbs, recv_m = sum(flt(b.lbs) for b in beams), sum(flt(b.beem_length) for b in beams)
	counts = {s: sum(1 for d in data if d["status"] == s) for s in ("Not Started", "Running", "Empty")}
	chart = {"data": {"labels": list(counts), "datasets": [{"name": "Beams", "values": list(counts.values())}]}, "type": "donut", "colors": ["#95a5a6", "#2e86c1", "#27ae60"]} if data else None
	summary = [
		{"value": recv_lbs, "label": "Received from Sizing (LBS)", "datatype": "Float", "indicator": "Blue"},
		{"value": recv_m, "label": "Received (Meters)", "datatype": "Float", "indicator": "Grey"},
		{"value": sum(d["balance_lbs"] for d in data), "label": "Balance on Hand (LBS)", "datatype": "Float", "indicator": "Green"},
		{"value": counts["Running"], "label": "Beams Running", "datatype": "Int", "indicator": "Orange"},
	]
	return columns, data, "Beams are stocked in LBS; meters are shown for reporting.", chart, summary
