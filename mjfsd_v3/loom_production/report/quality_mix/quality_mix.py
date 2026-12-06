"""Quality Mix: A / B / C share at weaving, B share at hemming and finishing - per Sales Order."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, pct, r2


def execute(filters=None):
	f = default_dates(filters, 180)
	data = []
	t = {"a": 0.0, "b": 0.0, "c": 0.0, "ha": 0.0, "hb": 0.0, "fa": 0.0, "fb": 0.0}
	for r in order_stage_rows(f):
		if not (r.woven or r.hemmed or r.finished):
			continue
		w_tot = flt(r.w_a) + flt(r.w_b) + flt(r.w_c)
		data.append({
			"sales_order": r.so, "customer": r.customer_name, "w_a": r.w_a, "w_b": r.w_b, "w_c": r.w_c, "w_a_pct": pct(r.w_a, w_tot), "w_b_pct": pct(r.w_b, w_tot), "w_c_pct": pct(r.w_c, w_tot),
			"h_a": r.h_a, "h_b": r.h_b, "h_b_pct": pct(r.h_b, flt(r.h_a) + flt(r.h_b)),
			"f_a": r.f_a, "f_b": r.f_b, "f_b_pct": pct(r.f_b, flt(r.f_a) + flt(r.f_b)),
		})
		for k, v in (("a", r.w_a), ("b", r.w_b), ("c", r.w_c), ("ha", r.h_a), ("hb", r.h_b), ("fa", r.f_a), ("fb", r.f_b)):
			t[k] += flt(v)
	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 140},
		{"label": "Weaving A", "fieldname": "w_a", "fieldtype": "Float", "width": 90},
		{"label": "Weaving B", "fieldname": "w_b", "fieldtype": "Float", "width": 90},
		{"label": "Weaving C", "fieldname": "w_c", "fieldtype": "Float", "width": 90},
		{"label": "Weaving A %", "fieldname": "w_a_pct", "fieldtype": "Percent", "width": 100},
		{"label": "Weaving B %", "fieldname": "w_b_pct", "fieldtype": "Percent", "width": 100},
		{"label": "Weaving C %", "fieldname": "w_c_pct", "fieldtype": "Percent", "width": 100},
		{"label": "Hemming A", "fieldname": "h_a", "fieldtype": "Float", "width": 90},
		{"label": "Hemming B", "fieldname": "h_b", "fieldtype": "Float", "width": 90},
		{"label": "Hemming B %", "fieldname": "h_b_pct", "fieldtype": "Percent", "width": 100},
		{"label": "Finishing A", "fieldname": "f_a", "fieldtype": "Float", "width": 90},
		{"label": "Finishing B", "fieldname": "f_b", "fieldtype": "Float", "width": 90},
		{"label": "Finishing B %", "fieldname": "f_b_pct", "fieldtype": "Percent", "width": 100},
	]
	chart = {"data": {"labels": ["Weaving", "Long Hemming", "Finishing"], "datasets": [
		{"name": "A", "values": [r2(t["a"]), r2(t["ha"]), r2(t["fa"])]},
		{"name": "B", "values": [r2(t["b"]), r2(t["hb"]), r2(t["fb"])]},
		{"name": "C", "values": [r2(t["c"]), 0, 0]}]}, "type": "bar", "colors": ["#27ae60", "#f39c12", "#c0392b"], "barOptions": {"stacked": 1}}
	wt = t["a"] + t["b"] + t["c"]
	summary = [
		{"value": pct(t["a"], wt), "label": "Weaving A %", "datatype": "Percent", "indicator": "Green"},
		{"value": pct(t["b"], wt), "label": "Weaving B %", "datatype": "Percent", "indicator": "Orange"},
		{"value": pct(t["c"], wt), "label": "Weaving C %", "datatype": "Percent", "indicator": "Red"},
		{"value": pct(t["fb"], t["fa"] + t["fb"]), "label": "Finishing B %", "datatype": "Percent", "indicator": "Orange"},
	]
	return columns, data, None, chart, summary
