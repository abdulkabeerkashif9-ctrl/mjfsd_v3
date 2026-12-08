"""Creates the five service items used to bill job-work charges (idempotent, runs after every migrate)."""
import frappe

ITEMS = [
	("Sizing Charges", "Lbs"),
	("Weaving Charges", "Lbs"),
	("Dyeing Charges", "Lbs"),
	("Hemming Charges", "Pcs"),
	("Stitching & Finishing Charges", "Pcs"),
	("Packing Charges", "Pcs"),
]


def sync():
	for item, uom in ITEMS:
		try:
			if not frappe.db.exists("UOM", uom):
				frappe.get_doc({"doctype": "UOM", "uom_name": uom}).insert(ignore_permissions=True)
			if frappe.db.exists("Item", item):
				continue
			group = "Services" if frappe.db.exists("Item Group", "Services") else "All Item Groups"
			frappe.get_doc(
				{"doctype": "Item", "item_code": item, "item_name": item, "item_group": group, "stock_uom": uom, "is_stock_item": 0,
				 "is_purchase_item": 1, "is_sales_item": 0, "description": item}
			).insert(ignore_permissions=True)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title="Charge item install failed: " + item)
