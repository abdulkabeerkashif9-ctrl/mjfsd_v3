"""Issue Yarn on a submitted Yarn Dyed Dyeing Contract: a Material Transfer Stock Entry (draft - the user reviews and submits it)
from the Yarn Issue Source Warehouse of Emadi Settings to the Supplier Warehouse set on the dyer (Supplier)."""
import json

import frappe
from frappe import _
from frappe.utils import flt

from mjfsd_v3.loom_production.warehouse_defaults import pick


def _contract(name):
	dc = frappe.get_doc("Dyeing Contract", name)
	if dc.docstatus != 1:
		frappe.throw(_("Dyeing Contract must be submitted before yarn can be issued."))
	if dc.get("contract_type") != "Yarn Dyed":
		frappe.throw(_("Issue Yarn is only for Yarn Dyed contracts - use Issue Fabric."))
	return dc


def _issued(dc_name, yarn, source_warehouse):
	"""Yarn already moved on submitted Stock Entries of this contract."""
	r = frappe.db.sql(
		"""
		select sum(d.qty) from `tabStock Entry Detail` d
		inner join `tabStock Entry` s on s.name = d.parent
		where s.docstatus = 1 and s.custom_dyeing_contract = %s and d.item_code = %s and d.s_warehouse = %s
		""",
		(dc_name, yarn, source_warehouse),
	)
	return flt(r[0][0]) if r else 0.0


@frappe.whitelist()
def get_yarn_issue_rows(dyeing_contract):
	"""One line per yarn of the contract (every lot / colour of that yarn added up): contract LBS, issued so far, remaining."""
	dc = _contract(dyeing_contract)
	source = pick(None, "yarn_issue_source_warehouse")
	by_yarn = {}
	for row in dc.items or []:
		if not row.yarn_item:
			continue
		r = by_yarn.setdefault(row.yarn_item, {"yarn_item": row.yarn_item, "lbs": 0.0})
		r["lbs"] += flt(row.lbs)
	out = []
	for yarn, r in by_yarn.items():
		r["issued"] = _issued(dc.name, yarn, source)
		r["remaining"] = max(r["lbs"] - r["issued"], 0)
		out.append(r)
	return out


@frappe.whitelist()
def issue_yarn(dyeing_contract, rows):
	"""rows: JSON list of {"yarn_item", "qty"} (lbs). Returns the inserted draft Material Transfer Stock Entry."""
	if isinstance(rows, str):
		rows = json.loads(rows)
	dc = _contract(dyeing_contract)
	source = pick(None, "yarn_issue_source_warehouse")
	target = frappe.db.get_value("Supplier", dc.supplier, "custom_supplier_warehouse")
	if not target:
		frappe.throw(_("Set the Supplier Warehouse on Supplier {0} first.").format(dc.supplier))

	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = "Material Transfer"
	se.purpose = "Material Transfer"
	se.company = frappe.defaults.get_global_default("company")
	se.custom_dyeing_contract = dc.name
	if dc.get("sales_order"):
		se.custom_sales_order = dc.sales_order

	wanted = {r.get("yarn_item") for r in rows if flt(r.get("qty")) > 0}
	on_contract = {r.yarn_item for r in dc.items or [] if r.yarn_item}
	for yarn in wanted - on_contract:
		frappe.throw(_("Yarn {0} is not on {1}.").format(yarn, dc.name))
	for r in rows:
		qty = flt(r.get("qty"))
		if qty <= 0:
			continue
		se.append(
			"items",
			{
				"s_warehouse": source,
				"t_warehouse": target,
				"item_code": r["yarn_item"],
				"qty": qty,
				"uom": frappe.db.get_value("Item", r["yarn_item"], "stock_uom"),
			},
		)
	if not se.items:
		frappe.throw(_("Enter a qty to issue for at least one yarn."))
	se.insert(ignore_permissions=True)
	return se
