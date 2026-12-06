"""WIP by Stage: where the pieces of every Sales Order are sitting right now."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, r2

STAGE_COLS = [
	("await_weaving", "Awaiting Weaving"),
	("at_dyer", "At Dyer"),
	("await_hemming", "Dyed, Awaiting Hemming"),
	("in_stitching", "Hemmed, In Stitching"),
	("ready", "Finished, Not Delivered"),
]


def execute(filters=None):
	f = default_dates(filters, 180)
	data = []
	tot = {k: 0.0 for k, _l in STAGE_COLS}
	for r in order_stage_rows(f):
		row = {
			"sales_order": r.so, "customer": r.customer_name, "ordered": r.ab,
			"await_weaving": max(flt(r.ab) - flt(r.woven), 0),
			"at_dyer": max(flt(r.sent) - flt(r.dyed), 0),
			"await_hemming": max(flt(r.dyed) - flt(r.hemmed), 0),
			"in_stitching": max(flt(r.hemmed) - flt(r.finished), 0),
			"ready": max(flt(r.finished) - flt(r.delivered), 0),
		}
		row["in_process"] = row["at_dyer"] + row["await_hemming"] + row["in_stitching"]
		if not (row["await_weaving"] or row["in_process"] or row["ready"]):
			continue
		for k, _l in STAGE_COLS:
			tot[k] += row[k]
		data.append(row)
	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 160},
		{"label": "Ordered (AB)", "fieldname": "ordered", "fieldtype": "Float", "width": 100},
	] + [{"label": l, "fieldname": k, "fieldtype": "Float", "width": 130} for k, l in STAGE_COLS] + [
		{"label": "Total In Process", "fieldname": "in_process", "fieldtype": "Float", "width": 120}]
	chart = {"data": {"labels": [l for _k, l in STAGE_COLS], "datasets": [{"name": "Pcs", "values": [r2(tot[k]) for k, _l in STAGE_COLS]}]},
		"type": "bar", "colors": ["#2e86c1"]}
	summary = [{"value": tot[k], "label": l, "datatype": "Float", "indicator": c} for (k, l), c in zip(STAGE_COLS, ["Grey", "Orange", "Blue", "Purple", "Green"])]
	return columns, data, "Awaiting Weaving = ordered (AB) minus woven. Open the Production Tracker for the full pipeline of one order.", chart, summary
