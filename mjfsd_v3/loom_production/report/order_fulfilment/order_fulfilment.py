"""Order Fulfilment: ordered vs finished vs delivered per Sales Order, overdue ageing."""
import frappe
from frappe.utils import date_diff, flt, nowdate

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, pct, r2


def execute(filters=None):
	f = default_dates(filters, 90)
	today = nowdate()
	data = []
	for r in order_stage_rows(f):
		pending = max(flt(r.ab) - flt(r.delivered), 0)
		if f.get("only_pending") and pending <= 0:
			continue
		overdue = date_diff(today, r.delivery_date) if r.delivery_date and pending > 0 else 0
		status = "Delivered" if pending <= 0 else ("Overdue" if overdue > 0 else "On Track")
		data.append({
			"sales_order": r.so, "customer": r.customer_name, "order_date": r.date, "delivery_date": r.delivery_date, "ordered": r.ab,
			"finished": r.finished, "delivered": r.delivered, "pending": pending, "fulfilled_pct": pct(r.delivered, r.ab),
			"ready_to_ship": max(flt(r.finished) - flt(r.delivered), 0), "days_overdue": max(overdue, 0), "status": status,
		})
	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 160},
		{"label": "Order Date", "fieldname": "order_date", "fieldtype": "Date", "width": 95},
		{"label": "Delivery Date", "fieldname": "delivery_date", "fieldtype": "Date", "width": 100},
		{"label": "Ordered (AB)", "fieldname": "ordered", "fieldtype": "Float", "width": 100},
		{"label": "Finished", "fieldname": "finished", "fieldtype": "Float", "width": 90},
		{"label": "Delivered", "fieldname": "delivered", "fieldtype": "Float", "width": 90},
		{"label": "Pending Delivery", "fieldname": "pending", "fieldtype": "Float", "width": 110},
		{"label": "Ready to Ship", "fieldname": "ready_to_ship", "fieldtype": "Float", "width": 100},
		{"label": "% Delivered", "fieldname": "fulfilled_pct", "fieldtype": "Percent", "width": 95},
		{"label": "Days Overdue", "fieldname": "days_overdue", "fieldtype": "Int", "width": 95},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 90},
	]
	by_cust = {}
	for d in data:
		by_cust[d["customer"]] = by_cust.get(d["customer"], 0) + d["pending"]
	top = sorted(by_cust.items(), key=lambda x: -x[1])[:8]
	chart = {"data": {"labels": [k for k, _ in top], "datasets": [{"name": "Pending pcs", "values": [r2(v) for _, v in top]}]}, "type": "bar", "colors": ["#c0392b"]} if top else None
	summary = [
		{"value": len(data), "label": "Orders", "datatype": "Int", "indicator": "Blue"},
		{"value": sum(1 for d in data if d["status"] == "Overdue"), "label": "Overdue Orders", "datatype": "Int", "indicator": "Red"},
		{"value": sum(d["pending"] for d in data), "label": "Pending Pcs", "datatype": "Float", "indicator": "Orange"},
		{"value": sum(d["ready_to_ship"] for d in data), "label": "Ready to Ship Pcs", "datatype": "Float", "indicator": "Green"},
	]
	return columns, data, None, chart, summary
