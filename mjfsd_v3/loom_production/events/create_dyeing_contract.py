import frappe
from frappe import _
from frappe.utils import flt

from mjfsd_v3.loom_production.events.dyeing_calc import apply_row_details, calc_yarn_lbs, get_tcs_finish_row, tcs_slot_ratio


@frappe.whitelist()
def get_tcs_yarn_basis(towel_costing_sheet, item, material_row=None, yarn=None, purpose=None):
	"""Greige weight (grams) of the item and the TCS ratio of the yarn line - for the Yarn Dyed LBS preview"""
	cache = {}
	return {
		"greige_weight": flt((get_tcs_finish_row(cache, towel_costing_sheet, item) or {}).get("greige_weight")),
		"tcs_ratio": tcs_slot_ratio(cache, towel_costing_sheet, item, material_row, yarn, purpose),
	}


@frappe.whitelist()
def create_dyeing_contract_from_sales_order(sales_order):
	so = frappe.get_doc("Sales Order", sales_order)
	if so.docstatus != 1:
		frappe.throw(_("Sales Order must be submitted first - Color/Greige batches are only created on submit."))

	dc = frappe.new_doc("Dyeing Contract")
	dc.contract_type = "Fabric Dyed"
	dc.sales_order = so.name

	# 2026-09-26 - several dyers per Sales Order: each new contract is
	# prefilled with only what's still unassigned of each row's AB Qty
	# (AB Qty minus every submitted Dyeing Contract's Order Qty for that
	# row). Reduce Order Qty / delete rows to give this dyer only part of it.
	rows, has_color_rows = _rows_from_sales_order(so, get_dyeing_used(so.name), {})
	for r in rows:
		dc.append("items", r)

	if not dc.items:
		if has_color_rows:
			frappe.throw(_("The full AB Qty of every row on {0} is already assigned to submitted Dyeing Contracts.").format(so.name))
		frappe.throw(_("No Sales Order Items have a Color set - nothing to send for dyeing."))

	return dc


def _non_solid(dyeing_type):
	return bool(dyeing_type) and dyeing_type != "Solid"


@frappe.whitelist()
def has_non_solid_dyeing(sales_order):
	"""True when a TCS of this Sales Order has a Finish Item row (of an article on the order) whose Dyeing Type is set and not Solid."""
	so = frappe.get_doc("Sales Order", sales_order)
	cache = {}
	for row in so.items:
		tcs = row.get("custom_towel_costing_sheet")
		if _non_solid((get_tcs_finish_row(cache, tcs, row.item_code) or {}).get("dyeing_type")):
			return True
	return False


@frappe.whitelist()
def create_yarn_dyeing_contract_from_sales_order(sales_order):
	"""Yarn Dyeing Contract: one row per TCS Materials row of every article whose Dyeing Type is not Solid. Weft Insertion articles
	take only the Weft yarn. LBS = Yarn Required (lbs per piece) x AB Qty (else Qty) of the order row; every figure stays editable,
	the user duplicates rows and sets the ratio / color of each dyed lot himself."""
	so = frappe.get_doc("Sales Order", sales_order)
	if so.docstatus != 1:
		frappe.throw(_("Sales Order must be submitted first."))

	dc = frappe.new_doc("Dyeing Contract")
	dc.contract_type = "Yarn Dyed"
	dc.sales_order = so.name
	cache = {}
	if not dc.items:
		if has_color_rows:
			frappe.throw(_("The full AB Qty of every row on {0} is already assigned to submitted Dyeing Contracts.").format(so.name))
		frappe.throw(_("No Sales Order Items have a Color set - nothing to send for dyeing."))

	return dc


def _non_solid(dyeing_type):
	return bool(dyeing_type) and dyeing_type != "Solid"


@frappe.whitelist()
def has_non_solid_dyeing(sales_order):
	"""True when a TCS of this Sales Order has a Finish Item row (of an article on the order) whose Dyeing Type is set and not Solid."""
	so = frappe.get_doc("Sales Order", sales_order)
	cache = {}
	for row in so.items:
		tcs = row.get("custom_towel_costing_sheet")
		if _non_solid((get_tcs_finish_row(cache, tcs, row.item_code) or {}).get("dyeing_type")):
			return True
	return False


@frappe.whitelist()
def create_yarn_dyeing_contract_from_sales_order(sales_order):
	"""Yarn Dyeing Contract: one row per TCS Materials row of every article whose Dyeing Type is not Solid. Weft Insertion articles
	take only the Weft yarn. LBS = Yarn Required (lbs per piece) x AB Qty (else Qty) of the order row; every figure stays editable,
	the user duplicates rows and sets the ratio / color of each dyed lot himself."""
	so = frappe.get_doc("Sales Order", sales_order)
	if so.docstatus != 1:
		frappe.throw(_("Sales Order must be submitted first."))

	dc = frappe.new_doc("Dyeing Contract")
	dc.contract_type = "Yarn Dyed"
	dc.sales_order = so.name
	cache = {}
	left = {}   # ratio still to be dyed per (SO row, yarn, purpose) - what submitted contracts took is not fetched again
	for key, used_ratio in get_yarn_dyeing_used(so.name).items():
		left[key] = -used_ratio
	for row in so.items:
		tcs_name = row.get("custom_towel_costing_sheet")
		finish = get_tcs_finish_row(cache, tcs_name, row.item_code) or {}
		dyeing_type = finish.get("dyeing_type")
		if not _non_solid(dyeing_type):
			continue
		qty = flt(row.get("custom_ab_qty")) or flt(row.qty)
		for m in cache[tcs_name].get("materials") or []:
			if m.item != row.item_code or not m.raw_material:
				continue
			if dyeing_type == "Weft Insertion" and m.get("for") != "Weft":
				continue
			key = (row.name, m.raw_material, m.get("for") or "")
			# a yarn repeated on the TCS is consumed in order
			remaining = flt(m.ratio) + left.get(key, 0)
			take = min(flt(m.ratio), remaining)
			left[key] = remaining - take
			if take <= 0.0001:
				continue
			m_ratio = take
			dc.append(
				"items",
				{
					"item": row.item_code,
					"yarn_item": m.raw_material,
					"purpose": m.get("for"),
					"ratio": m_ratio,
					"color": m.get("color") or row.get("custom_color"),
					"order_qty": qty,
					"lbs": calc_yarn_lbs(qty, finish.get("greige_weight"), m_ratio)
					if flt(finish.get("greige_weight"))
					else flt(m.yarn_required_in_lbs) * qty * (m_ratio / flt(m.ratio) if flt(m.ratio) else 1),
					"dyeing_wastage_percent": _get_dyeing_wastage_percent(tcs_name, row.item_code),
					"sales_order": so.name,
					"sales_order_item": row.name,
					"towel_costing_sheet": tcs_name,
				},
			)
	if not dc.items:
		frappe.throw(_("No yarn left to dye: no article of {0} has a Dyeing Type other than Solid with Materials, or all its yarn ratio is already on submitted Yarn Dyeing Contracts.").format(so.name))
	return dc


class _Row(dict):
	"""dict with attribute access and .set(), so it can go through dyeing_calc.apply_row_details like a document row"""

	def __getattr__(self, key):
		return self.get(key)

	def __setattr__(self, key, value):
		self[key] = value

	def set(self, key, value):
		self[key] = value


def _rows_from_sales_order(so, used, tcs_cache):
	"""Dyeing Contract Item dicts for one Sales Order: every row with a Color and some AB Qty still unassigned.
	The unassigned qty goes into Solid / Stripe / Yarn Dyed according to the Dyeing Type of the row's Towel Costing Sheet
	Finish Item row. Returns (rows, has_color_rows)."""
	rows = []
	has_color_rows = False
	for row in so.items:
		if not row.get("custom_color"):
			# Rows with no Color set aren't going through dyeing (e.g. a Greige-only line)
			continue
		has_color_rows = True

		balance = flt(row.get("custom_ab_qty")) - flt(used.get(row.name))
		if balance <= 0.0001:
			continue

		tcs = row.get("custom_towel_costing_sheet")
		item = _Row(
			{
				"item": row.item_code,
				"color": row.custom_color,
				"order_qty": balance,
				"so_balance": balance,
				"dyeing_wastage_percent": _get_dyeing_wastage_percent(tcs, row.item_code),
				"sales_order": so.name,
				"sales_order_item": row.name,
				"towel_costing_sheet": tcs,
				"greige_batch": row.get("custom_greige_batch"),
			}
		)
		apply_row_details(item, get_tcs_finish_row(tcs_cache, tcs, row.item_code))
		rows.append(dict(item))
	return rows, has_color_rows


@frappe.whitelist()
def get_items_from_sales_orders(sales_orders):
	"""Dyeing Contract > "Get Items from Sales Order": the rows (see _rows_from_sales_order) of every selected Sales Order."""
	import json

	if isinstance(sales_orders, str):
		sales_orders = json.loads(sales_orders)
	out, tcs_cache = [], {}
	for name in sales_orders or []:
		so = frappe.get_doc("Sales Order", name)
		if so.docstatus != 1:
			frappe.throw(_("Sales Order {0} must be submitted first.").format(name))
		rows, _has_color = _rows_from_sales_order(so, get_dyeing_used(so.name), tcs_cache)
		out.extend(rows)
	if not out:
		frappe.msgprint(_("Nothing left to send for dyeing on the selected Sales Order(s): no row with a Color, or the full AB Qty is already on submitted Dyeing Contracts."))
	return out


def _slot(material_row, yarn, purpose):
	"""A yarn line of the TCS: its Materials row when known (so the yarn can be replaced on the contract), else yarn + purpose"""
	return material_row or "{0}|{1}".format((yarn or "").strip().lower(), (purpose or "").strip().lower())


def get_yarn_dyeing_used(sales_order, exclude_contract=None):
	"""{(Sales Order Item row, yarn line): Ratio on SUBMITTED Yarn Dyed contracts} - the lots of a yarn add up to 100."""
	conditions = "dc.docstatus = 1 and dc.contract_type = 'Yarn Dyed' and dci.sales_order = %(so)s"
	values = {"so": sales_order}
	if exclude_contract:
		conditions += " and dc.name != %(exclude)s"
		values["exclude"] = exclude_contract
	rows = frappe.db.sql(
		f"""
		select dci.sales_order_item, dci.tcs_material_row, dci.yarn_item, ifnull(dci.purpose, '') as purpose, dci.ratio
		from `tabDyeing Contract Item` dci
		inner join `tabDyeing Contract` dc on dc.name = dci.parent and dci.parenttype = 'Dyeing Contract'
		where {conditions}
		""",
		values,
		as_dict=True,
	)
	out = {}
	for r in rows:
		key = (r.sales_order_item, _slot(r.tcs_material_row, r.yarn_item, r.purpose))
		out[key] = out.get(key, 0) + flt(r.ratio)
	return out


def validate_yarn_dyeing_balance(doc, hard=True):
	"""Yarn Dyed: the ratios of the lots of one yarn line of a Sales Order item (all submitted contracts and this one) add up
	to at most 100. The yarn item of a lot may be replaced - the line is tracked by its TCS Materials row."""
	asked, names = {}, {}
	for row in doc.get("items") or []:
		if row.get("sales_order_item"):
			key = (row.sales_order_item, _slot(row.get("tcs_material_row"), row.yarn_item, row.get("purpose")))
			asked[key] = asked.get(key, 0) + flt(row.ratio)
			names.setdefault(key, (row.item, row.yarn_item, row.get("purpose") or ""))
	if not asked:
		return
	used, over = {}, []
	for key, ratio in asked.items():
		so = doc.get("sales_order") or frappe.db.get_value("Sales Order Item", key[0], "parent")
		if so not in used:
			used[so] = get_yarn_dyeing_used(so, exclude_contract=doc.name)
		left = 100 - flt(used[so].get(key))
		if ratio > left + 0.001:
			item, yarn, purpose = names[key]
			over.append(_("{0} / {1} {2}: ratio {3} entered, only {4} of 100 left").format(item, yarn, purpose, ratio, max(left, 0)))
	if not over:
		return
	msg = _("The ratios of one yarn must add up to 100:") + "<br>" + "<br>".join(over)
	if hard:
		frappe.throw(msg, title=_("Ratio Balance Exceeded"))
	frappe.msgprint(msg + "<br><br>" + _("You can save, but it will be blocked on submit."), indicator="orange", title=_("Ratio Balance"))


def get_dyeing_used(sales_order, exclude_contract=None):
	"""{Sales Order Item row name: Order Qty on SUBMITTED Dyeing Contracts}.
	Always re-read, never stored - cancelling a contract frees its qty."""
	conditions = (
		"dc.docstatus = 1 and ifnull(dc.contract_type, '') != 'Yarn Dyed' and dci.sales_order = %(so)s "
		"and ifnull(dci.sales_order_item, '') != ''"
	)
	values = {"so": sales_order}
	if exclude_contract:
		conditions += " and dc.name != %(exclude)s"
		values["exclude"] = exclude_contract
	rows = frappe.db.sql(
		f"""
		select dci.sales_order_item, sum(dci.order_qty) as qty
		from `tabDyeing Contract Item` dci
		inner join `tabDyeing Contract` dc on dc.name = dci.parent and dci.parenttype = 'Dyeing Contract'
		where {conditions}
		group by dci.sales_order_item
		""",
		values,
		as_dict=True,
	)
	return {r.sales_order_item: flt(r.qty) for r in rows}


def validate_dyeing_balance(doc, hard=True):
	"""Order Qty per Sales Order row must fit inside that row's AB Qty minus
	what other submitted Dyeing Contracts already took."""
	so_rows = {}
	for row in doc.get("items") or []:
		if row.get("sales_order") and row.get("sales_order_item"):
			key = (row.sales_order, row.sales_order_item)
			so_rows[key] = so_rows.get(key, 0) + flt(row.order_qty)
	if not so_rows:
		return

	over = []
	used_by_so = {}
	for (sales_order, so_item), asked in so_rows.items():
		if sales_order not in used_by_so:
			used_by_so[sales_order] = get_dyeing_used(sales_order, exclude_contract=doc.name)
		ab_qty, item_code, color = frappe.db.get_value(
			"Sales Order Item", so_item, ["custom_ab_qty", "item_code", "custom_color"]
		) or (0, so_item, "")
		balance = flt(ab_qty) - flt(used_by_so[sales_order].get(so_item))
		if asked > balance + 0.001:
			over.append(
				_("{0} / {1}: {2} entered, only {3} of AB Qty {4} left").format(
					item_code, color or "-", asked, max(balance, 0), flt(ab_qty)
				)
			)

	if not over:
		return
	msg = _("Order Qty exceeds the Sales Order AB Qty still unassigned:") + "<br>" + "<br>".join(over)
	if hard:
		frappe.throw(msg, title=_("AB Qty Balance Exceeded"))
	frappe.msgprint(msg + "<br><br>" + _("You can save, but it will be blocked on submit."), indicator="orange", title=_("AB Qty Balance"))


def _get_dyeing_wastage_percent(towel_costing_sheet, item_code):
	"""Looks up Dyeing Wastage % from the Towel Costing Sheet's Finish Item
	Towel Costing row for this item. Doesn't hard-code that child table's
	fieldname on the parent - finds it via meta instead - since the exact
	fieldname wasn't confirmed; if it can't find a match it returns 0
	(non-blocking: this only pre-fills a suggested value, which you review
	before saving/submitting the Dyeing Contract, not a stock-posting
	number). Flag if this comes back 0 when it shouldn't.
	"""
	if not towel_costing_sheet:
		return 0

	table_fieldname = None
	for df in frappe.get_meta("Towel Costing Sheet").get_table_fields():
		if df.options == "Finish Item Towel Costing":
			table_fieldname = df.fieldname
			break
	if not table_fieldname:
		return 0

	tcs = frappe.get_doc("Towel Costing Sheet", towel_costing_sheet)
	for row in tcs.get(table_fieldname) or []:
		# "article" confirmed as the real fieldname (see
		# create_stock_entry_from_weaving_receipt.py's own
		# _get_weaving_wastage_percent) - item/finish_item kept as
		# fallbacks only.
		row_item = row.get("article") or row.get("item") or row.get("finish_item")
		if row_item == item_code:
			return flt(row.get("custom_dyeing_wastage_percent"))

	return 0
