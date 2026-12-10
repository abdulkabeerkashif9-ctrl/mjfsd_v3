import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from mjfsd_v3.loom_production.events.create_dyeing_receipt import resolve_color_fields
from mjfsd_v3.loom_production.events.create_yarn_dyeing_entry import create_yarn_dyeing_entry
from mjfsd_v3.loom_production.events.create_repack_stock_entry_from_dyeing_receipt import (
	cancel_linked_stock_entry,
	create_repack_stock_entry,
)


class DyeingReceipt(Document):
	def validate(self):
		# Color is chosen per row (default = the color the roll was issued for): Color Batch, Rate and Wastage % follow it
		if self.get("contract_type") == "Yarn Dyed":
			# yarn lots: Amount = Rate x Actual Weight (LBS); no rolls, pieces or stock movement
			for row in self.items or []:
				row.weight_received_lbs = flt(row.weight_received_kg)
				row.amount = flt(row.rate) * flt(row.weight_received_kg)
			return
		for row in self.items or []:
			resolve_color_fields(row)
		self.validate_rolls()
		self.recalculate_totals()

	def validate_rolls(self):
		"""A roll can be received once: not twice on this receipt, not on another receipt that is not cancelled."""
		refs = [r.fie_roll_ref for r in self.items or [] if r.get("fie_roll_ref")]
		if len(refs) != len(set(refs)):
			frappe.throw(_("A Roll# is listed twice."))
		if not refs:
			return
		other = frappe.db.sql(
			"""
			select di.roll_no, d.name from `tabDyeing Receipt Item` di
			inner join `tabDyeing Receipt` d on d.name = di.parent and di.parenttype = 'Dyeing Receipt'
			where d.docstatus < 2 and d.name != %s and di.fie_roll_ref in %s
			""",
			(self.name or "", tuple(refs)),
		)
		if other:
			frappe.throw(_("Roll# {0} is already received on {1}.").format(other[0][0], other[0][1]))

	def before_submit(self):
		if self.get("contract_type") == "Yarn Dyed":
			for row in self.items or []:
				if not flt(row.weight_received_kg):
					frappe.throw(_("Row {0}: Actual Weight (LBS) is required.").format(row.idx))
			return
		# Actual Rolls and Actual Weight are mandatory when something is received
		for row in self.items or []:
			if flt(row.received_qty) and not (flt(row.rolls_received) and flt(row.weight_received_kg)):
				frappe.throw(
					_("Row {0} ({1}): Actual Rolls and Actual Weight (LBS) are required.").format(row.idx, row.item)
				)

	def on_submit(self):
		if self.get("contract_type") == "Yarn Dyed":
			create_yarn_dyeing_entry(self)
			return
		create_repack_stock_entry(self)

	def before_cancel(self):
		# Stock Entries made from this document link back to it and it links to them; cancelling this document cancels
		# them, so that link must not block the cancel (otherwise neither can be cancelled)
		self.ignore_linked_doctypes = ("Stock Entry",)

	def on_cancel(self):
		self.ignore_linked_doctypes = ("Stock Entry",)
		if self.get("contract_type") == "Yarn Dyed":
			# no fabric totals were rolled up on submit, so only the Yarn Dyeing Entry is reversed
			if self.repack_stock_entry:
				se = frappe.get_doc("Stock Entry", self.repack_stock_entry)
				if se.docstatus == 1:
					se.cancel()
		else:
			cancel_linked_stock_entry(self)
		# any other submitted Stock Entry made from this receipt (not recorded on it) would keep it from cancelling
		for name in frappe.get_all(
			"Stock Entry", filters={"custom_dyeing_receipt": self.name, "docstatus": 1}, pluck="name"
		):
			frappe.get_doc("Stock Entry", name).cancel()

	def recalculate_totals(self):
		tcs_cache = {}
		for row in self.items or []:
			# 2026-09-15: Finish Weight is no longer a manual entry - it's
			# derived from the Towel Costing Sheet's own Finish Weight for
			# this row's Article ("finish weight (mentioned in towel cost
			# sheet)" - your words). Gross Weight is hidden client-side
			# (dyeing_receipt_item.json) since it's no longer part of this.
			tcs_finish_weight = _get_tcs_finish_weight(tcs_cache, row.towel_costing_sheet, row.item)
			row.finish_weight = (flt(tcs_finish_weight) / 1000) * flt(row.received_qty)

			# 2026-09-28 (feature v3) - "Rename the fields Weight Kg to
			# Weight LBS in Dyeing Documents ... calculate weight as
			# following ((Pcs * finish weight mentioned in TCS)/1000)
			# *2.2046" (your words). Weight Actual (Lbs) is now derived
			# straight from Received Qty x TCS Finish Weight (= Finish
			# Weight above x 2.2046) rather than converting the manually
			# entered Weight (kg) (Received) field - that field is still
			# there to record the actual scale reading, but no longer
			# drives the lbs figure or the amount below.
			# 2026-10-27: Actual Weight is now entered in LBS and, once entered,
			# is the weight the Amount uses; until then the TCS-derived weight
			# above is used.
			row.weight_received_lbs = flt(row.weight_received_kg) or flt(row.finish_weight) * 2.2046
			# 2026-09-16 fix: Rate is a rate PER LBS (fetched from the
			# Dyeing Contract), not per piece - `Rate x Received Qty` was
			# the same per-lbs/per-piece unit mismatch fixed the same day
			# on the Repack Stock Entry's finish row. This row's own
			# dyeing charge is Rate x total Lbs, not Rate x Pcs.
			# "Amounts calculated will be amount = dyeing rate * weight
			# (lbs)" (your words) - same formula, now derived rather than
			# from a manual weight.
			row.amount = flt(row.rate) * row.weight_received_lbs

		self.total_received_qty = sum(flt(row.received_qty) for row in self.items or [])


def _get_tcs_finish_weight(tcs_cache, towel_costing_sheet, item_code):
	if not towel_costing_sheet:
		return 0.0
	tcs = tcs_cache.get(towel_costing_sheet)
	if tcs is None:
		tcs = frappe.get_doc("Towel Costing Sheet", towel_costing_sheet)
		tcs_cache[towel_costing_sheet] = tcs
	for row in tcs.finish_item_towel_costing or []:
		if row.article == item_code:
			return flt(row.finish_weight)
	return 0.0