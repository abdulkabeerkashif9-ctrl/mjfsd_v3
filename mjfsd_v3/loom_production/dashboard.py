"""Number card methods for the Management Dashboard (Number Card type 'Custom')."""
import frappe
from frappe.utils import add_days, flt, nowdate

from mjfsd_v3.loom_production.report_utils import order_stage_rows, pct, q

R = lambda name: ["query-report", name]


def _card(value, fieldtype="Int", report=None, route_options=None):
	out = {"value": flt(value), "fieldtype": fieldtype}
	if report:
		out["route"] = R(report)
		out["route_options"] = route_options or {}
	return out


@frappe.whitelist()
def weaving_last_7_days():
	row = q(
		"""select sum(i.finish_qty) as pcs from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where d.docstatus = 1 and d.date between %s and %s""", (add_days(nowdate(), -7), nowdate()))
	return _card(row[0].pcs if row else 0, "Int", "Loom Performance", {"group_by": "Date", "from_date": add_days(nowdate(), -7)})


@frappe.whitelist()
def a_grade_percent():
	row = q(
		"""select sum(i.a_qty) as a, sum(i.a_qty + i.b_qty + i.c_qty) as t from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where d.docstatus = 1 and d.date between %s and %s""", (add_days(nowdate(), -30), nowdate()))
	return _card(pct(row[0].a, row[0].t) if row else 0, "Percent", "Quality Mix")


@frappe.whitelist()
def open_orders():
	row = q("select count(*) as n from `tabSales Order` where docstatus = 1 and status not in ('Completed', 'Closed', 'Cancelled') and per_delivered < 100")
	return _card(row[0].n, "Int", "Order Fulfilment")


@frappe.whitelist()
def overdue_orders():
	row = q("select count(*) as n from `tabSales Order` where docstatus = 1 and status not in ('Completed', 'Closed', 'Cancelled') and per_delivered < 100 and delivery_date < %s", (nowdate(),))
	return _card(row[0].n, "Int", "Order Fulfilment")


def _stage_totals():
	t = {"in_process": 0.0, "ready": 0.0, "at_dyer": 0.0}
	for r in order_stage_rows({}):
		t["in_process"] += max(flt(r.woven) - flt(r.finished), 0)
		t["ready"] += max(flt(r.finished) - flt(r.delivered), 0)
		t["at_dyer"] += max(flt(r.sent) - flt(r.dyed), 0)
	return t


@frappe.whitelist()
def pcs_in_process():
	return _card(_stage_totals()["in_process"], "Int", "WIP by Stage")


@frappe.whitelist()
def ready_to_ship():
	return _card(_stage_totals()["ready"], "Int", "Order Fulfilment")


@frappe.whitelist()
def pending_at_dyer():
	return _card(_stage_totals()["at_dyer"], "Int", "Dyeing Report")


@frappe.whitelist()
def cost_variance_percent():
	from mjfsd_v3.loom_production.report.cost_per_piece_analysis.cost_per_piece_analysis import execute

	summary = execute({})[4]
	val = next((x["value"] for x in summary or [] if x["label"] == "Variance %"), 0)
	return _card(val, "Percent", "Cost per Piece Analysis")
