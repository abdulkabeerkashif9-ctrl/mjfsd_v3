"""Order Pipeline Summary: one line per Sales Order showing how far it has travelled through every stage."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, pct, r2


def execute(filters=None):
	f = default_dates(filters, 180)
	data = []
	for r in order_stage_rows(f):
		data.append({
			"sales_order": r.so, "customer": r.customer_name, "delivery_date": r.delivery_date, "ordered": r.ab, "woven": r.woven, "dyed": r.dyed,
			"hemmed": r.hemmed, "finished": r.finished, "delivered": r.delivered, "progress": pct(r.finished, r.ab), "delivered_pct": pct(r.delivered, r.ab),
		})
	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 160},
		{"label": "Delivery Date", "fieldname": "delivery_date", "fieldtype": "Date", "width": 100},
		{"label": "Ordered (AB)", "fieldname": "ordered", "fieldtype": "Float", "width": 100},
		{"label": "Woven", "fieldname": "woven", "fieldtype": "Float", "width": 90},
		{"label": "Dyed", "fieldname": "dyed", "fieldtype": "Float", "width": 90},
		{"label": "Hemmed", "fieldname": "hemmed", "fieldtype": "Float", "width": 90},
		{"label": "Finished", "fieldname": "finished", "fieldtype": "Float", "width": 90},
		{"label": "Delivered", "fieldname": "delivered", "fieldtype": "Float", "width": 90},
		{"label": "% Finished", "fieldname": "progress", "fieldtype": "Percent", "width": 90},
		{"label": "% Delivered", "fieldname": "delivered_pct", "fieldtype": "Percent", "width": 90},
	]
	keys = ["ordered", "woven", "dyed", "hemmed", "finished", "delivered"]
	chart = {"data": {"labels": ["Ordered", "Woven", "Dyed", "Hemmed", "Finished", "Delivered"],
		"datasets": [{"name": "Pcs", "values": [r2(sum(d[k] for d in data)) for k in keys]}]}, "type": "bar", "colors": ["#1abc9c"]}
	return columns, data, "Click a Sales Order, then open Production Tracker for the date-by-date story.", chart
