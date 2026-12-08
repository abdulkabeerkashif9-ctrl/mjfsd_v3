"""Creates / refreshes the Number Cards, Dashboard Charts and the 'Management Dashboard' workspace (runs after every migrate)."""
import json

import frappe

M = "mjfsd_v3.loom_production.dashboard."

CARDS = [
	("Weaving - Last 7 Days (pcs)", "weaving_last_7_days", "Blue"),
	("A Grade % (30 days)", "a_grade_percent", "Green"),
	("Open Orders", "open_orders", "Blue"),
	("Overdue Orders", "overdue_orders", "Red"),
	("Pcs In Process", "pcs_in_process", "Orange"),
	("Ready to Ship (pcs)", "ready_to_ship", "Green"),
	("Pending at Dyer (pcs)", "pending_at_dyer", "Orange"),
	("Cost Variance %", "cost_variance_percent", "Red"),
]

# (chart name, report, report filters, chart type)
CHARTS = [
	("WIP by Stage", "WIP by Stage", {}, "Bar"),
	("Weaving - Daily Trend", "Loom Performance", {"group_by": "Date"}, "Line"),
	("Loom Performance - Pcs by Loom", "Loom Performance", {"group_by": "Loom"}, "Bar"),
	("Quality Mix by Stage", "Quality Mix", {}, "Bar"),
	("Actual vs Budget Cost by Stage", "Cost per Piece Analysis", {}, "Bar"),
	("Pending Deliveries by Customer", "Order Fulfilment", {}, "Bar"),
]

REPORTS = [
	("Cost per Piece Analysis", "Sales Order"), ("Order Post Costing", "Sales Order"), ("Order Fulfilment", "Sales Order"), ("WIP by Stage", "Sales Order"), ("Order Pipeline Summary", "Sales Order"),
	("Loom Performance", "Daily Loom Production"), ("Quality Mix", "Sales Order"), ("Yarn Consumption vs Plan", "Sales Order"), ("Dyeing Report", "Dyeing Receipt"),
	("Beam Status", "Sizing Receipt"), ("Supplier Performance", "Supplier"),
]


def _upsert(doctype, name, values):
	doc = frappe.get_doc(doctype, name) if frappe.db.exists(doctype, name) else frappe.new_doc(doctype)
	doc.update(values)
	doc.flags.ignore_permissions = True
	doc.save()
	return doc


def sync():
	try:
		_sync()
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Management Dashboard install failed")


def _sync():
	for label, method, color in CARDS:
		_upsert("Number Card", label, {
			"label": label, "type": "Custom", "method": M + method, "is_public": 1, "is_standard": 0, "color": {"Blue": "#2e86c1", "Green": "#27ae60", "Red": "#c0392b", "Orange": "#e67e22"}[color],
			"show_percentage_stats": 0, "module": "Loom Production",
		})
	for name, report, filters, ctype in CHARTS:
		_upsert("Dashboard Chart", name, {
			"chart_name": name, "chart_type": "Report", "report_name": report, "use_report_chart": 1, "filters_json": json.dumps(filters), "type": ctype,
			"is_public": 1, "is_custom": 0, "timeseries": 0, "module": "Loom Production",
		})

	content = [{"id": "hdr1", "type": "header", "data": {"text": "<span class=\"h4\"><b>Factory at a Glance</b></span>", "col": 12}}]
	for i, (label, _m, _c) in enumerate(CARDS):
		content.append({"id": "nc%d" % i, "type": "number_card", "data": {"number_card_name": label, "col": 3}})
	content.append({"id": "sp1", "type": "spacer", "data": {"col": 12}})
	content.append({"id": "hdr2", "type": "header", "data": {"text": "<span class=\"h4\"><b>Production, Quality & Cost</b></span>", "col": 12}})
	for i, (name, *_r) in enumerate(CHARTS):
		content.append({"id": "ch%d" % i, "type": "chart", "data": {"chart_name": name, "col": 6}})
	content.append({"id": "sp2", "type": "spacer", "data": {"col": 12}})
	content.append({"id": "hdr3", "type": "header", "data": {"text": "<span class=\"h4\"><b>Reports</b></span>", "col": 12}})
	shortcuts = [("Production Tracker", "Page", "production-tracker", None)] + [(r, "Report", r, d) for r, d in REPORTS]
	for i, (label, *_r) in enumerate(shortcuts):
		content.append({"id": "sc%d" % i, "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})

	name = "Management Dashboard"
	ws = frappe.get_doc("Workspace", name) if frappe.db.exists("Workspace", name) else frappe.new_doc("Workspace")
	ws.update({"name": name, "label": name, "title": name, "module": "Loom Production", "public": 1, "is_hidden": 0, "icon": "chart", "sequence_id": 1,
		"content": json.dumps(content)})
	ws.set("number_cards", [])
	ws.set("charts", [])
	ws.set("shortcuts", [])
	for label, _m, _c in CARDS:
		ws.append("number_cards", {"label": label, "number_card_name": label})
	for cname, *_r in CHARTS:
		ws.append("charts", {"label": cname, "chart_name": cname})
	for label, typ, link, ref in shortcuts:
		ws.append("shortcuts", {"label": label, "type": typ, "link_to": link, "report_ref_doctype": ref, "doc_view": "" })
	ws.flags.ignore_permissions = True
	ws.save()
