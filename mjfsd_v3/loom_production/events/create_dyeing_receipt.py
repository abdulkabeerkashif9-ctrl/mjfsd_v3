import frappe
from frappe import _
from frappe.utils import flt

# Mirrors Weaving Receipt's own "Get Items From" popup pattern - not
# spelled out in your spec for Dyeing Receipt (unlike Dyeing Contract,
# which explicitly says "Create Dyeing Contract button in sales order"),
# but "Rate (fetch rates from dyeing contract)" on Dyeing Receipt Items
# implies pulling from an existing submitted Dyeing Contract, so built the
# same way as every other receipt-style doctype in this project. Flag if
# Dyeing Receipts should instead be entered from scratch by hand.
#
# 2026-09-15: added create_dyeing_receipt_from_dyeing_contract (the new
# "Dyeing Receipt" button on Dyeing Contract itself - reuses
# get_dyeing_contract_items below so both paths build rows identically)
# and get_tcs_finish_weight (live-preview helper for dyeing_receipt.js's
# new Finish Weight calc - see dyeing_receipt.py's own recalculate_totals
# for the authoritative server-side version of the same lookup).


@frappe.whitelist()
def get_dyeing_contracts_for_selection():
	contracts = frappe.get_all(
		"Dyeing Contract",
		filters={"docstatus": 1},
		fields=["name", "supplier"],
		order_by="creation desc",
	)
	return contracts


@frappe.whitelist()
def get_dyeing_contract_items(dyeing_contracts):
	import json

	if isinstance(dyeing_contracts, str):
		dyeing_contracts = json.loads(dyeing_contracts)

	rows = []
	for dc_name in dyeing_contracts:
		dc = frappe.get_doc("Dyeing Contract", dc_name)
		if dc.get("contract_type") == "Yarn Dyed":
			for row in dc.items:
				rows.append(
					{
						"item": row.item,
						"yarn_item": row.yarn_item,
						"yarn_batch": row.get("yarn_batch"),
						"purpose": row.purpose,
						"ratio": row.ratio,
						"color": row.color,
						"weight_received_kg": flt(row.lbs),   # Actual Weight (LBS) starts from the contract LBS
						"dyeing_wastage_percent": row.dyeing_wastage_percent,
						"rate": row.rate,
						"sales_order": row.sales_order,
						"towel_costing_sheet": row.towel_costing_sheet,
						"dyeing_contract": dc.name,
						"dyeing_contract_item": row.name,
						"supplier": dc.supplier,
						"contract_type": "Yarn Dyed",
					}
				)
			continue
		for row in dc.items:
			color_batch = _get_color_batch(row.sales_order, row.item, row.color)
			rows.append(
				{
					"item": row.item,
					"weave": row.get("weave"),
					"color": row.color,
					"received_qty": 0,
					"dyeing_wastage_percent": row.dyeing_wastage_percent,
					"rate": row.rate,
					"sales_order": row.sales_order,
					"towel_costing_sheet": row.towel_costing_sheet,
					"dyeing_contract": dc.name,
					"dyeing_contract_item": row.name,
					"greige_batch": row.greige_batch,
					"color_batch": color_batch,
					# 2026-09-28 - "user can select different supplier in
					# Dyeing Receipt" (your words) - fetched here so
					# dyeing_receipt.js can set+lock it, same fix as
					# Weaving Receipt's weaver.
					"supplier": dc.supplier,
				}
			)

	return rows


@frappe.whitelist()
def create_dyeing_receipt_from_dyeing_contract(dyeing_contract):
	"""'There should be a create dyeing receipt button in dyeing contract'
	(your words). Builds an unsaved Dyeing Receipt prefilled with this one
	Dyeing Contract's rows, via the exact same get_dyeing_contract_items()
	used by Dyeing Receipt's own 'Get Items From > Dyeing Contract' popup,
	then routes you to it (save/submit yourself) - same pattern as Weaving
	Contract's own 'Weaving Receipt' button."""
	dc = frappe.get_doc("Dyeing Contract", dyeing_contract)
	if dc.docstatus != 1:
		frappe.throw(_("Dyeing Contract must be submitted before a Dyeing Receipt can be created from it."))

	rows = get_dyeing_contract_items([dc.name])
	if not rows:
		frappe.throw(_("{0} has no items to receive.").format(dc.name))

	dr = frappe.new_doc("Dyeing Receipt")
	dr.supplier = dc.supplier
	dr.contract_type = dc.get("contract_type") or "Fabric Dyed"
	if dr.contract_type != "Yarn Dyed":
		_default_warehouses(dr)
	for data in rows:
		data.pop("contract_type", None)
		dr.append("items", data)

	return dr


@frappe.whitelist()
def get_tcs_finish_weight(towel_costing_sheet, item_code):
	"""Live-preview helper for dyeing_receipt.js's Finish Weight calc -
	Dyeing Receipt's own validate() (recalculate_totals in
	dyeing_receipt.py) recomputes this authoritatively on every save
	regardless, same 'server is the source of truth' pattern as
	everywhere else in this project."""
	if not towel_costing_sheet or not item_code:
		return 0

	tcs = frappe.get_doc("Towel Costing Sheet", towel_costing_sheet)
	for row in tcs.finish_item_towel_costing or []:
		if row.article == item_code:
			return flt(row.finish_weight)
	return 0


def _get_color_batch(sales_order, item_code, color):
	if not (sales_order and item_code and color):
		return None
	return frappe.db.get_value(
		"Sales Order Item",
		{"parent": sales_order, "item_code": item_code, "custom_color": color},
		"custom_batch",
	)


def _default_warehouses(dr):
	"""Receipt Source = supplier warehouse, Target = greige/dyeing warehouse - both from Emadi Settings (Dyeing pair)."""
	from mjfsd_v3.loom_production.warehouse_defaults import fill_empty

	fill_empty(dr, {"source_warehouse": "dyeing_target_warehouse", "target_warehouse": "dyeing_source_warehouse"})


@frappe.whitelist()
def get_issued_rolls(supplier, exclude_receipt=None):
	"""Rolls issued to this supplier on submitted Fabric Issuance Entries and not yet on another Dyeing Receipt (not cancelled)."""
	if not supplier:
		frappe.throw(_("Select the Supplier first."))
	rows = frappe.db.sql(
		"""
		select r.name as fie_roll_ref, f.name as fabric_issuance_entry, r.roll_no, r.pcs, r.weight_kg,
		       i.item_code, i.color, i.sales_order, i.towel_costing_sheet, i.greige_batch,
		       i.dyeing_contract, i.dyeing_contract_item
		from `tabFabric Issuance Entry Roll` r
		inner join `tabFabric Issuance Entry` f on f.name = r.parent and r.parenttype = 'Fabric Issuance Entry'
		inner join `tabFabric Issuance Entry Item` i on i.parent = f.name and i.row_key = r.item_row
		where f.docstatus = 1 and f.supplier = %s
		order by i.item_code, i.color, f.name, r.idx
		""",
		(supplier,),
		as_dict=True,
	)
	taken = {
		x[0]
		for x in frappe.db.sql(
			"""
			select di.fie_roll_ref from `tabDyeing Receipt Item` di
			inner join `tabDyeing Receipt` d on d.name = di.parent and di.parenttype = 'Dyeing Receipt'
			where d.docstatus < 2 and d.name != %s and ifnull(di.fie_roll_ref, '') != ''
			""",
			(exclude_receipt or "",),
		)
	}
	out = []
	tcs_weights = {}
	for r in rows:
		if r.fie_roll_ref in taken:
			continue
		# Weight (Kg) = (TCS finish weight x pcs) / 1000, LBS = Kg x 2.2046 (issued weight only when the TCS has none)
		key = (r.towel_costing_sheet, r.item_code)
		if key not in tcs_weights:
			tcs_weights[key] = flt(get_tcs_finish_weight(*key))
		if tcs_weights[key]:
			r.weight_kg = tcs_weights[key] * flt(r.pcs) / 1000
		r.weight_lbs = flt(r.weight_kg) * 2.2046
		dci = r.dyeing_contract_item and frappe.db.get_value(
			"Dyeing Contract Item", r.dyeing_contract_item, ["rate", "dyeing_wastage_percent"], as_dict=True
		)
		r.rate = flt(dci.rate) if dci else 0
		r.dyeing_wastage_percent = flt(dci.dyeing_wastage_percent) if dci else 0
		r.color_batch = _get_color_batch(r.sales_order, r.item_code, r.color)
		out.append(r)
	return out


@frappe.whitelist()
def get_sales_order_colors(sales_order, item_code=None):
	"""Colors that are on the Sales Order's items (for this Item when given) - the only colors a Dyeing Receipt row can
	be received in."""
	if not sales_order:
		return []
	filters = {"parent": sales_order}
	if item_code:
		filters["item_code"] = item_code
	rows = frappe.get_all("Sales Order Item", filters=filters, pluck="custom_color", order_by="idx asc")
	return list(dict.fromkeys(c for c in rows if c))


@frappe.whitelist()
def get_color_fields(sales_order, item_code, color, dyeing_contract=None):
	"""Everything on a Dyeing Receipt row that depends on its Color: the Color Batch of the Sales Order Item, and the
	Rate / Dyeing Wastage % of the Dyeing Contract line for that color (empty keys when there is none, so the row keeps
	what it has)."""
	out = {}
	if not (sales_order and item_code and color):
		return out
	if color not in get_sales_order_colors(sales_order, item_code):
		frappe.throw(
			_("Color {0} is not on Sales Order {1} for item {2}. Choose one of: {3}.").format(
				color, sales_order, item_code, ", ".join(get_sales_order_colors(sales_order, item_code)) or "-"
			)
		)
	batch = _get_color_batch(sales_order, item_code, color)
	if not batch:
		frappe.throw(
			_("Sales Order {0} / {1} / {2} has no Color Batch yet (batches are created when the Sales Order is submitted).").format(
				sales_order, item_code, color
			)
		)
	out["color_batch"] = batch

	filters = "di.sales_order = %(so)s and di.item = %(item)s and di.color = %(color)s and dc.docstatus = 1"
	values = {"so": sales_order, "item": item_code, "color": color, "dc": dyeing_contract or ""}
	dci = frappe.db.sql(
		f"""
		select di.rate, di.dyeing_wastage_percent from `tabDyeing Contract Item` di
		inner join `tabDyeing Contract` dc on dc.name = di.parent and di.parenttype = 'Dyeing Contract'
		where {filters}
		order by (dc.name = %(dc)s) desc, dc.creation desc limit 1
		""",
		values,
		as_dict=True,
	)
	if dci:
		out["rate"] = flt(dci[0].rate)
		out["dyeing_wastage_percent"] = flt(dci[0].dyeing_wastage_percent)
	return out


def resolve_color_fields(row):
	"""Server side of the Color change on a Dyeing Receipt row (see get_color_fields)."""
	if not (row.get("sales_order") and row.get("item") and row.get("color")):
		return
	for key, value in get_color_fields(row.sales_order, row.item, row.color, row.get("dyeing_contract")).items():
		row.set(key, value)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def so_color_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link query for Dyeing Receipt Item > Color: the colors on the row's Sales Order (for its Item)."""
	filters = filters or {}
	if isinstance(filters, str):
		import json

		filters = json.loads(filters)
	txt = (txt or "").lower()
	return [(c,) for c in get_sales_order_colors(filters.get("sales_order"), filters.get("item_code")) if txt in c.lower()]
