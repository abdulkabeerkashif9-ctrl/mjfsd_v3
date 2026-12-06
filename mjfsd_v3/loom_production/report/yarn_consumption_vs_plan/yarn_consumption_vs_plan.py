"""Yarn Consumption vs Plan: yarn requested (Material Requests incl. wastage), bought, sent for sizing and returned as beams, per Sales Order."""
import frappe
from frappe.utils import flt

from mjfsd_v3.loom_production.report_utils import default_dates, order_stage_rows, pct, r2, sum_by


def execute(filters=None):
	f = default_dates(filters, 180)
	rows = order_stage_rows(f)
	names = [r.so for r in rows]
	mr = sum_by(
		"""select i.sales_order as k, sum(i.qty) as qty from `tabMaterial Request Item` i inner join `tabMaterial Request` m on m.name = i.parent
		where m.docstatus = 1 and m.material_request_type = 'Purchase' and i.sales_order in (__IN__) and i.item_code in (select name from `tabItem` where item_group like '%%Yarn%%')
		group by i.sales_order""", names)
	po = sum_by(
		"""select i.sales_order as k, sum(i.received_qty) as qty from `tabPurchase Order Item` i inner join `tabPurchase Order` p on p.name = i.parent
		where p.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	sp = sum_by("select sales_order as k, sum(lbs_issue) as lbs, sum(net_meter) as m from `tabSizing Program` where docstatus = 1 and sales_order in (__IN__) group by sales_order", names)
	sr = sum_by("select sales_order as k, sum(lbs) as lbs, sum(beem_length) as m, sum(yarn_wastage_qty) as waste from `tabSizing Receipt` where docstatus = 1 and sales_order in (__IN__) group by sales_order", names)
	data = []
	for r in rows:
		planned, bought = flt((mr.get(r.so) or {}).get("qty")), flt((po.get(r.so) or {}).get("qty"))
		issued, beams = flt((sp.get(r.so) or {}).get("lbs")), flt((sr.get(r.so) or {}).get("lbs"))
		waste = flt((sr.get(r.so) or {}).get("waste"))
		if not (planned or bought or issued or beams):
			continue
		data.append({
			"sales_order": r.so, "customer": r.customer_name, "planned": planned, "bought": bought, "issued": issued, "beams": beams, "waste": waste,
			"waste_pct": pct(waste, issued), "variance": issued - planned, "variance_pct": pct(issued - planned, planned), "meters": flt((sr.get(r.so) or {}).get("m")),
		})
	columns = [
		{"label": "Sales Order", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Data", "width": 140},
		{"label": "Planned Yarn (MR, lbs)", "fieldname": "planned", "fieldtype": "Float", "width": 140},
		{"label": "Purchased & Received (lbs)", "fieldname": "bought", "fieldtype": "Float", "width": 150},
		{"label": "Issued to Sizing (lbs)", "fieldname": "issued", "fieldtype": "Float", "width": 140},
		{"label": "Beams Received (lbs)", "fieldname": "beams", "fieldtype": "Float", "width": 130},
		{"label": "Beam Meters", "fieldname": "meters", "fieldtype": "Float", "width": 100},
		{"label": "Sizing Wastage (lbs)", "fieldname": "waste", "fieldtype": "Float", "width": 130},
		{"label": "Wastage %", "fieldname": "waste_pct", "fieldtype": "Percent", "width": 90},
		{"label": "Variance vs Plan (lbs)", "fieldname": "variance", "fieldtype": "Float", "width": 140},
		{"label": "Variance %", "fieldname": "variance_pct", "fieldtype": "Percent", "width": 90},
	]
	top = data[:10]
	chart = {"data": {"labels": [d["sales_order"] for d in top], "datasets": [
		{"name": "Planned", "values": [r2(d["planned"]) for d in top]}, {"name": "Issued to Sizing", "values": [r2(d["issued"]) for d in top]},
		{"name": "Beams Received", "values": [r2(d["beams"]) for d in top]}]}, "type": "bar", "colors": ["#2e86c1", "#e67e22", "#27ae60"]} if top else None
	tp, ti = sum(d["planned"] for d in data), sum(d["issued"] for d in data)
	summary = [
		{"value": tp, "label": "Planned (lbs)", "datatype": "Float", "indicator": "Blue"},
		{"value": ti, "label": "Issued to Sizing (lbs)", "datatype": "Float", "indicator": "Orange"},
		{"value": pct(ti - tp, tp), "label": "Variance %", "datatype": "Percent", "indicator": "Red" if ti > tp else "Green"},
	]
	return columns, data, None, chart, summary
