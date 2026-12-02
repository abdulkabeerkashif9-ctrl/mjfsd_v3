"""Sales Order Time & Action (T&A) sheet: one row per Sales Order, one column per production milestone with the PLANNED and the
ACTUAL (date the stage first started) date.

Planned date of a milestone = a date already held by a document when there is one (Planning yarn "Reqd By Date" / Purchase Order
schedule date for yarn, Planning weaving "Planned Start Date" for towel production, the Sales Order's Delivery Date for delivery),
otherwise the order's Delivery Date minus the lead time in TA Settings.
"""
import frappe
from frappe.utils import add_days, date_diff, flt, getdate, nowdate

from mjfsd_v3.loom_production.events.sales_order_pipeline import STAGES

MILESTONES = STAGES[1:]          # Yarn Procured ... Delivered (index i of MILESTONES = stage i + 1)

DEFAULT_DAYS = [80, 70, 60, 45, 35, 25, 15, 7, 0]


def seed_defaults():
	"""Create the lead-time table of TA Settings once (after migrate)."""
	if not frappe.db.exists("DocType", "TA Settings"):
		return
	doc = frappe.get_single("TA Settings")
	have = {r.milestone for r in doc.get("milestones") or []}
	changed = False
	for name, days in zip(MILESTONES, DEFAULT_DAYS):
		if name not in have:
			doc.append("milestones", {"milestone": name, "days_before_delivery": days})
			changed = True
	if changed:
		doc.flags.ignore_permissions = True
		doc.save()
		frappe.db.commit()


def _dict_min(sql, args=()):
	out = {}
	for key, d in frappe.db.sql(sql, args):
		if key and d:
			out[key] = min(out[key], d) if key in out else d
	return out


def _merge_min(target, source):
	for k, d in source.items():
		if k not in target or d < target[k]:
			target[k] = d


def actual_dates():
	"""[ {sales order: first date} for each milestone ]."""
	wc_so = dict(frappe.db.sql("select name, sales_order from `tabWeaving Contract` where docstatus = 1 and ifnull(sales_order, '') != ''"))
	a = [dict() for _ in MILESTONES]

	# 1 yarn: first Purchase Receipt of a yarn on a PO of the order, or first Receive Yarn entry of one of its contracts
	a[0] = _dict_min(
		"""
		select poi.sales_order, pr.posting_date from `tabPurchase Receipt Item` pri
		inner join `tabPurchase Receipt` pr on pr.name = pri.parent
		inner join `tabPurchase Order Item` poi on poi.name = pri.purchase_order_item
		where pr.docstatus = 1 and ifnull(poi.sales_order, '') != ''
		"""
	)
	for wc, d in frappe.db.sql(
		"select weaving_contract, min(posting_date) from `tabStock Entry` where docstatus = 1 and purpose = 'Material Receipt' and ifnull(weaving_contract, '') != '' group by weaving_contract"
	):
		if wc in wc_so and d:
			_merge_min(a[0], {wc_so[wc]: d})

	# 2 contract
	a[1] = _dict_min("select sales_order, `date` from `tabWeaving Contract` where docstatus = 1 and ifnull(sales_order, '') != ''")

	# 3 sizing program
	a[2] = _dict_min("select sales_order, `date` from `tabSizing Program` where docstatus < 2 and ifnull(sales_order, '') != ''")
	for wc, d in frappe.db.sql(
		"""
		select y.weaving_contract, min(p.`date`) from `tabSizing Program Yarn` y inner join `tabSizing Program` p on p.name = y.parent
		where p.docstatus < 2 and ifnull(y.weaving_contract, '') != '' group by y.weaving_contract
		"""
	):
		if wc in wc_so and d:
			_merge_min(a[2], {wc_so[wc]: d})

	# 4 sizing receipt
	a[3] = _dict_min("select sales_order, `date` from `tabSizing Receipt` where docstatus = 1 and ifnull(sales_order, '') != ''")
	_merge_min(
		a[3],
		_dict_min(
			"""
			select y.sales_order, r.`date` from `tabSizing Receipt Yarn` y inner join `tabSizing Receipt` r on r.name = y.parent
			where r.docstatus = 1 and ifnull(y.sales_order, '') != ''
			"""
		),
	)

	# 5 towel production started (Daily Loom Production / Weaving Receipt)
	a[4] = _dict_min(
		"""
		select i.sales_order, d.`date` from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where d.docstatus = 1 and ifnull(i.sales_order, '') != '' and ifnull(i.finish_qty, 0) > 0
		"""
	)
	_merge_min(
		a[4],
		_dict_min(
			"""
			select i.sales_order, w.`date` from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent
			where w.docstatus = 1 and ifnull(i.sales_order, '') != '' and ifnull(i.pcs_actual, 0) > 0
			"""
		),
	)

	# 6 sent to dyeing, 7 dyed fabric received, 8 stitching & finishing
	a[5] = _dict_min(
		"""
		select i.sales_order, f.`date` from `tabFabric Issuance Entry Item` i inner join `tabFabric Issuance Entry` f on f.name = i.parent
		where f.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)
	a[6] = _dict_min(
		"""
		select i.sales_order, d.`date` from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent
		where d.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)
	a[7] = _dict_min(
		"""
		select i.sales_order, s.`date` from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` s on s.name = i.parent
		where s.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)

	# 9 delivered: first Delivery Note
	a[8] = _dict_min(
		"""
		select i.against_sales_order, d.posting_date from `tabDelivery Note Item` i inner join `tabDelivery Note` d on d.name = i.parent
		where d.docstatus = 1 and ifnull(i.against_sales_order, '') != ''
		"""
	)
	return a


def planned_from_documents():
	"""[ {sales order: planned date} for the milestones that can be read from documents ] (others empty)."""
	p = [dict() for _ in MILESTONES]
	# 1 yarn: Planning yarn 'Reqd By Date', else Purchase Order schedule date
	p[0] = _dict_min("select sales_order, reqd_by_date from `tabPlanning Yarn` where ifnull(sales_order, '') != '' and reqd_by_date is not null")
	if frappe.db.has_column("Purchase Order Item", "schedule_date"):
		po = _dict_min(
			"""
			select i.sales_order, i.schedule_date from `tabPurchase Order Item` i inner join `tabPurchase Order` o on o.name = i.parent
			where o.docstatus = 1 and ifnull(i.sales_order, '') != '' and i.schedule_date is not null
			"""
		)
		for k, d in po.items():
			p[0].setdefault(k, d)
	# 5 towel production: Planning weaving 'Planned Start Date'
	p[4] = _dict_min("select sales_order, planned_start_date from `tabPlanning Weaving` where ifnull(sales_order, '') != '' and planned_start_date is not null")
	return p


def lead_days():
	days = {}
	if frappe.db.exists("DocType", "TA Settings"):
		for r in frappe.get_single("TA Settings").get("milestones") or []:
			days[r.milestone] = r.days_before_delivery
	return [int(days[m]) if m in days and days[m] is not None else d for m, d in zip(MILESTONES, DEFAULT_DAYS)]


def cell_status(planned, actual, today):
	if actual:
		return "done" if getdate(actual) <= getdate(planned) else "late_done"
	if getdate(planned) < today:
		return "overdue"
	if date_diff(planned, today) <= 7:
		return "due"
	return "pending"


@frappe.whitelist()
def get_ta_sheet(customer=None, from_date=None, to_date=None, show_delivered=0):
	today = getdate(nowdate())
	filters = {"docstatus": 1, "status": ["not in", ["Closed", "Cancelled"]]}
	if customer:
		filters["customer"] = customer
	if from_date and to_date:
		filters["delivery_date"] = ["between", [from_date, to_date]]
	elif from_date:
		filters["delivery_date"] = [">=", from_date]
	elif to_date:
		filters["delivery_date"] = ["<=", to_date]
	orders = frappe.get_all(
		"Sales Order",
		filters=filters,
		fields=["name", "customer", "customer_name", "delivery_date", "total_qty", "per_delivered"],
		order_by="delivery_date asc, name asc",
		limit_page_length=3000,
	)
	actual = actual_dates()
	doc_planned = planned_from_documents()
	days = lead_days()

	rows = []
	for so in orders:
		if not int(show_delivered or 0) and so.name in actual[8]:
			continue
		delivery = so.delivery_date
		cells, current, late_days = [], 0, 0
		for i, name in enumerate(MILESTONES):
			act = actual[i].get(so.name)
			if i == len(MILESTONES) - 1:
				planned, source = delivery, "Sales Order"
			elif so.name in doc_planned[i]:
				planned, source = doc_planned[i][so.name], "Document"
			elif delivery:
				planned, source = add_days(delivery, -days[i]), "Template"
			else:
				planned, source = None, ""
			status = cell_status(planned, act, today) if planned else ("done" if act else "pending")
			if act:
				current = i + 1
			if status == "overdue":
				late_days = max(late_days, date_diff(today, planned))
			elif status == "late_done":
				late_days = max(late_days, 0)
			cells.append({"planned": str(planned) if planned else "", "actual": str(act) if act else "", "status": status, "source": source})
		rows.append(
			{
				"name": so.name,
				"customer": so.customer_name or so.customer,
				"delivery_date": str(delivery or ""),
				"qty": flt(so.total_qty),
				"current": current,
				"current_name": STAGES[current],
				"days_late": late_days,
				"cells": cells,
			}
		)
	return {"milestones": MILESTONES, "rows": rows, "today": str(today)}
