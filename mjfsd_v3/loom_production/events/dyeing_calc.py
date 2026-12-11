import frappe
from frappe.utils import flt

LBS_PER_KG = 2.2046
# Dyeing Type on the Towel Costing Sheet's Finish Item row -> the qty field it fills
DYEING_TYPE_FIELDS = {"Solid": "solid", "Stripe": "stripe", "Yarn Dyed": "yarn_dyed", "Weft Insertion": "weft_insertion"}


def get_tcs_finish_row(cache, towel_costing_sheet, item_code):
	"""The Finish Item Towel Costing row of this item on the sheet (cached), as a dict."""
	if not (towel_costing_sheet and item_code):
		return None
	tcs = cache.get(towel_costing_sheet)
	if tcs is None:
		tcs = frappe.get_doc("Towel Costing Sheet", towel_costing_sheet)
		cache[towel_costing_sheet] = tcs
	for row in tcs.finish_item_towel_costing or []:
		if row.article == item_code:
			return {
				"finish_weight": flt(row.finish_weight),
				"greige_weight": flt(row.get("greige_weight")),
				"uom": row.uom or "Gram",
				"dyeing_type": row.get("custom_dyeing_type"),
				"cut_size": row.get("custom_cut_size"),
			}
	return None


def calc_lbs(ab_qty, finish_weight, uom):
	"""LBS of a Dyeing Contract row.
	UOM Gram     : AB Qty x (Finish Weight / 1000) x 2.2046   (grams per piece -> lbs)
	UOM LBS/Dozen: AB Qty x (Finish Weight / 12)
	"""
	if uom == "LBS/Dozen":
		return flt(ab_qty) * (flt(finish_weight) / 12)
	return flt(ab_qty) * (flt(finish_weight) / 1000) * LBS_PER_KG


def calc_yarn_lbs(order_qty, greige_weight, tcs_ratio, row_ratio=100):
	"""Yarn Dyed lot LBS = Order Qty x (Greige Weight g / 1000) x 2.2046 x TCS Ratio / 100 x Row Ratio / 100
	(Row Ratio = this lot's share of the yarn, all lots of a yarn add up to 100)"""
	return flt(order_qty) * (flt(greige_weight) / 1000) * LBS_PER_KG * flt(tcs_ratio) / 100 * flt(row_ratio) / 100


def tcs_slot_ratio(cache, towel_costing_sheet, item_code, slot=None, yarn=None, purpose=None):
	"""TCS ratio of the Materials line a Yarn Dyed row stands for: by the stored Materials row name, else by item + yarn + purpose."""
	if not (towel_costing_sheet and item_code):
		return 0.0
	get_tcs_finish_row(cache, towel_costing_sheet, item_code)
	tcs = cache.get(towel_costing_sheet)
	norm = lambda v: (v or "").strip().lower()
	mats = [m for m in (tcs.get("materials") if tcs else None) or [] if norm(m.item) == norm(item_code)]
	if slot:
		for m in mats:
			if m.name == slot:
				return flt(m.ratio)
	same = [m for m in mats if norm(m.raw_material) == norm(yarn)]
	same = [m for m in same if norm(m.get("for")) == norm(purpose)] or same
	return flt(same[0].ratio) if same else 0.0


def apply_row_details(row, tcs_row):
	"""Fill a Dyeing Contract Item from its TCS Finish Item row: Finish Weight,
	Cut Size (only if blank), LBS, and the AB Qty into Solid / Stripe / Yarn Dyed
	according to the row's Dyeing Type."""
	if tcs_row:
		row.finish_weight = tcs_row["finish_weight"]
		row.finish_weight_uom = tcs_row["uom"]
		if not row.cut_size and tcs_row.get("cut_size"):
			row.cut_size = tcs_row["cut_size"]
	row.lbs = calc_lbs(row.order_qty, row.finish_weight, row.finish_weight_uom)

	for fieldname in DYEING_TYPE_FIELDS.values():
		row.set(fieldname, 0)
	field = DYEING_TYPE_FIELDS.get((tcs_row or {}).get("dyeing_type"))
	if field:
		row.set(field, flt(row.order_qty))
