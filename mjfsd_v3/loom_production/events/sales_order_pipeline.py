"""Sales Order pipeline: which production stage every Sales Order has reached (for the 'Sales Order Pipeline' Custom HTML Block).

The status of an order is the furthest stage that has started for it:
    Not Started -> Yarn Procured -> Weaving Contract Created -> Sizing Planned -> Beam Received -> Towel Produced
    -> Sent to Dyeing -> Dyed Fabric Received -> Stitching & Finishing -> Delivered
"""
import frappe
from frappe.utils import flt

STAGES = [
	"Not Started",
	"Yarn Procured",
	"Weaving Contract Created",
	"Sizing Planned",
	"Beam Received",
	"Towel Produced",
	"Sent to Dyeing",
	"Dyed Fabric Received",
	"Stitching & Finishing",
	"Delivered",
]


def _rows(sql, args=()):
	return frappe.db.sql(sql, args)


def _one_col(sql, args=()):
	return {r[0] for r in _rows(sql, args) if r[0]}


def stage_sets():
	"""{stage index: set of Sales Order names that have reached it (that stage on its own, not the furthest)}."""
	sets = {i: set() for i in range(1, len(STAGES))}

	# Weaving Contracts (submitted) and their Sales Order, to map contract-linked documents back to orders
	wc_so = dict(
		_rows("select name, sales_order from `tabWeaving Contract` where docstatus = 1 and ifnull(sales_order, '') != ''")
	)
	sets[2] = set(wc_so.values())

	# Yarn procured: yarn received against a Purchase Order of the order, or yarn received on its Weaving Contract
	sets[1] = _one_col(
		"""
		select i.sales_order from `tabPurchase Order Item` i
		inner join `tabPurchase Order` p on p.name = i.parent
		where p.docstatus = 1 and ifnull(i.sales_order, '') != '' and ifnull(i.received_qty, 0) > 0
		"""
	)
	for (wc,) in _rows(
		"select distinct weaving_contract from `tabStock Entry` where docstatus = 1 and purpose = 'Material Receipt' and ifnull(weaving_contract, '') != ''"
	):
		if wc in wc_so:
			sets[1].add(wc_so[wc])

	# Sizing planned: a Sizing Program (not cancelled) of the order, or whose yarn rows are on one of its Weaving Contracts
	sets[3] = _one_col("select sales_order from `tabSizing Program` where docstatus < 2 and ifnull(sales_order, '') != ''")
	for (wc,) in _rows(
		"""
		select distinct y.weaving_contract from `tabSizing Program Yarn` y
		inner join `tabSizing Program` p on p.name = y.parent where p.docstatus < 2 and ifnull(y.weaving_contract, '') != ''
		"""
	):
		if wc in wc_so:
			sets[3].add(wc_so[wc])
	for (wc,) in _rows("select distinct weaving_contract from `tabSizing Program` where docstatus < 2 and ifnull(weaving_contract, '') != ''"):
		if wc in wc_so:
			sets[3].add(wc_so[wc])

	# Beam received: submitted Sizing Receipt
	sets[4] = _one_col("select sales_order from `tabSizing Receipt` where docstatus = 1 and ifnull(sales_order, '') != ''")
	sets[4] |= _one_col(
		"""
		select y.sales_order from `tabSizing Receipt Yarn` y inner join `tabSizing Receipt` r on r.name = y.parent
		where r.docstatus = 1 and ifnull(y.sales_order, '') != ''
		"""
	)

	# Towel produced: Daily Loom Production rows or Weaving Receipt items (submitted)
	sets[5] = _one_col(
		"""
		select i.sales_order from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where d.docstatus = 1 and ifnull(i.sales_order, '') != '' and ifnull(i.finish_qty, 0) > 0
		"""
	)
	sets[5] |= _one_col(
		"""
		select i.sales_order from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent
		where w.docstatus = 1 and ifnull(i.sales_order, '') != '' and ifnull(i.pcs_actual, 0) > 0
		"""
	)

	# Sent to dyeing: submitted Fabric Issuance Entry
	sets[6] = _one_col(
		"""
		select i.sales_order from `tabFabric Issuance Entry Item` i inner join `tabFabric Issuance Entry` f on f.name = i.parent
		where f.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)

	# Dyed fabric received: submitted Dyeing Receipt
	sets[7] = _one_col(
		"""
		select i.sales_order from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent
		where d.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)

	# Stitching & finishing: submitted Stitching and Finishing
	sets[8] = _one_col(
		"""
		select i.sales_order from `tabStitching and Finishing Item` i inner join `tabStitching and Finishing` s on s.name = i.parent
		where s.docstatus = 1 and ifnull(i.sales_order, '') != ''
		"""
	)

	# Delivered: Sales Order already (partly) delivered
	sets[9] = _one_col("select name from `tabSales Order` where docstatus = 1 and ifnull(per_delivered, 0) > 0")
	return sets


def stage_of(name, sets):
	"""Furthest stage the order has reached."""
	for i in range(len(STAGES) - 1, 0, -1):
		if name in sets[i]:
			return i
	return 0


@frappe.whitelist()
def get_pipeline(customer=None, from_date=None, to_date=None, include_closed=0):
	"""Counts per stage and the list of Sales Orders with their stage."""
	filters = {"docstatus": 1}
	if not int(include_closed or 0):
		filters["status"] = ["not in", ["Closed", "Cancelled"]]
	if customer:
		filters["customer"] = customer
	if from_date:
		filters["delivery_date"] = [">=", from_date]
	if to_date:
		filters["delivery_date"] = ["between", [from_date, to_date]] if from_date else ["<=", to_date]

	orders = frappe.get_all(
		"Sales Order",
		filters=filters,
		fields=["name", "customer", "customer_name", "transaction_date", "delivery_date", "status", "total_qty"],
		order_by="delivery_date asc, name asc",
		limit_page_length=5000,
	)
	sets = stage_sets()
	counts = [0] * len(STAGES)
	out = []
	for so in orders:
		i = stage_of(so.name, sets)
		counts[i] += 1
		out.append(
			{
				"name": so.name,
				"customer": so.customer_name or so.customer,
				"delivery_date": str(so.delivery_date or ""),
				"order_date": str(so.transaction_date or ""),
				"qty": flt(so.total_qty),
				"stage": i,
				"stage_name": STAGES[i],
			}
		)
	return {"stages": STAGES, "counts": counts, "total": len(out), "orders": out}
