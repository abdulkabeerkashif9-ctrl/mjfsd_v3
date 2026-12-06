# Copyright (c) 2026, Tech Ventures and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from mjfsd_v3.loom_production.events.create_stock_entry_from_sizing_receipt import (
	create_manufacture_stock_entry,
	create_material_transfer_stock_entry,
	cancel_linked_stock_entries,
)


from mjfsd_v3.loom_production.events.sizing_receipt_batches import (
	create_batches,
	disable_batches,
	validate_before_submit,
	validate_beam_no,
)
from mjfsd_v3.loom_production.events import sizing_yarn_rows
from mjfsd_v3.loom_production import warehouse_defaults


class SizingReceipt(Document):
	def before_submit(self):
		validate_before_submit(self)

	def validate(self):
		# hidden legacy field; a value pointing to an account that does not exist would fail link validation on every save
		if self.get("waste_account") and not frappe.db.exists("Account", self.waste_account):
			self.waste_account = None
		# Source Warehouse is read-only here (and hidden once there are Yarn rows) and is fetched from the Sizing
		# Program, i.e. the STORES warehouse the yarn was issued FROM. The receipt consumes the yarn the sizer holds, so
		# Emadi Settings > Sizing Receipt Source Warehouse (e.g. Supplier - AI) must win over that fetched value.
		default_source = warehouse_defaults.default_warehouse("sizing_receipt_source_warehouse")
		if default_source:
			self.source_warehouse = default_source
		warehouse_defaults.fill_empty(self, {
			"source_warehouse": "sizing_receipt_source_warehouse",
			"target_warehouse": "sizing_receipt_target_warehouse",
		})
		sizing_yarn_rows.apply_receipt_totals(self)
		validate_beam_no(self)
		# Weaving Contract reference always follows the Sizing Program, so a
		# receipt created any way (button, Create menu, manual) carries it.
		if self.sizing_program and not self.get("weaving_contract"):
			self.weaving_contract = frappe.db.get_value(
				"Sizing Program", self.sizing_program, "weaving_contract"
			)

	def on_submit(self):
		# Round 13: submitting a Sizing Receipt now automatically raises the
		# Beem Receipt (Manufacture) Stock Entry, and - only if the Stock
		# Return Item table has rows - a Material Transfer Stock Entry too.
		# The created Stock Entry names are stored back on this document
		# (manufacture_stock_entry / material_transfer_stock_entry, both
		# hidden) so on_cancel below knows exactly what to cancel.
		# one Batch per beam (Set No 01, Beam No 2 -> 01-1, 01-2)
		batches = create_batches(self)
		manufacture_se = create_manufacture_stock_entry(self, batches)
		self.db_set("manufacture_stock_entry", manufacture_se, update_modified=False)

		if self.stock_return_item:
			transfer_se = create_material_transfer_stock_entry(self)
			self.db_set("material_transfer_stock_entry", transfer_se, update_modified=False)

	def before_cancel(self):
		# Stock Entries made from this document link back to it and it links to them; cancelling this document cancels
		# them, so that link must not block the cancel (otherwise neither can be cancelled)
		self.ignore_linked_doctypes = ("Stock Entry",)

	def on_cancel(self):
		self.ignore_linked_doctypes = ("Stock Entry",)
		cancel_linked_stock_entries(self)
		disable_batches(self)
