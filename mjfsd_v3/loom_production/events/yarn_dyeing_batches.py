"""Yarn Dyed Dyeing Contract: one Batch per dyed lot, named '{Yarn Item Code} - {Sales Order number} - {Color}',
created when the contract is submitted and written on the row (Yarn Batch)."""
import re

import frappe
from frappe import _


def so_digits(sales_order):
	"""The last run of digits of the Sales Order name (SAL-ORD-2026-00045 -> 00045)"""
	found = re.findall(r"\d+", sales_order or "")
	return found[-1] if found else (sales_order or "")


def batch_name(yarn_item, sales_order, color):
	return " - ".join([yarn_item, so_digits(sales_order), color or ""]).strip(" -")


def create_yarn_batches(doc):
	for row in doc.items or []:
		if not row.yarn_item:
			continue
		if not frappe.db.get_value("Item", row.yarn_item, "has_batch_no"):
			frappe.throw(_("Row {0}: yarn {1} is not a batch item - tick 'Has Batch No' on the Item first.").format(row.idx, row.yarn_item))
		name = batch_name(row.yarn_item, row.get("sales_order") or doc.get("sales_order"), row.color)
		if frappe.db.exists("Batch", name):
			frappe.db.set_value("Batch", name, "disabled", 0)
		else:
			frappe.get_doc({"doctype": "Batch", "batch_id": name, "item": row.yarn_item}).insert(ignore_permissions=True)
		row.db_set("yarn_batch", name)


def release_yarn_batches(doc):
	"""On cancel: forget the batches; a batch that never had stock and is not used elsewhere is disabled."""
	for row in doc.items or []:
		batch = row.get("yarn_batch")
		if not batch:
			continue
		row.db_set("yarn_batch", None)
		used = frappe.db.exists("Stock Ledger Entry", {"batch_no": batch, "is_cancelled": 0}) or frappe.db.exists(
			"Dyeing Contract Item", {"yarn_batch": batch, "parent": ["!=", doc.name], "docstatus": 1}
		)
		if not used and frappe.db.exists("Batch", batch):
			frappe.db.set_value("Batch", batch, "disabled", 1)
