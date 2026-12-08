"""Actual Charges table of a Towel Costing Sheet (cutting / stitching / packing charges per Finish Item), used to default the rates
on Long Hemming and Stitching and Finishing rows. The rates stay editable on those rows."""
import frappe
from frappe.utils import flt


def get_actual_charges(towel_costing_sheet, finish_item):
	"""{'cutting', 'stitching', 'packing'} of this Finish Item on the sheet (0 when not defined)."""
	out = {"cutting": 0.0, "stitching": 0.0, "packing": 0.0}
	if not (towel_costing_sheet and finish_item):
		return out
	row = frappe.db.get_value(
		"Towel Costing Sheet Actual Charge",
		{"parent": towel_costing_sheet, "parenttype": "Towel Costing Sheet", "finish_item": finish_item},
		["cutting_charges", "stitching_charges", "packing_charges"],
		as_dict=True,
	)
	if row:
		out = {"cutting": flt(row.cutting_charges), "stitching": flt(row.stitching_charges), "packing": flt(row.packing_charges)}
	return out


def tcs_of(sales_order, item_code, color=None):
	"""Towel Costing Sheet on the Sales Order line of this item (colour first, then any line of the item)."""
	if not (sales_order and item_code):
		return None
	filters = {"parent": sales_order, "item_code": item_code}
	if color:
		tcs = frappe.db.get_value("Sales Order Item", dict(filters, custom_color=color), "custom_towel_costing_sheet")
		if tcs:
			return tcs
	return frappe.db.get_value("Sales Order Item", filters, "custom_towel_costing_sheet")
