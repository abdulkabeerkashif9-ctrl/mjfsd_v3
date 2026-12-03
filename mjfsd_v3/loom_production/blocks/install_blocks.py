"""Creates / refreshes the Custom HTML Blocks shipped with this app (run after every migrate).

Add a block to a Workspace with: Edit Workspace > Add > Custom Block > pick it by name."""
from pathlib import Path

import frappe

HERE = Path(__file__).parent

BLOCKS = {
	"Sales Order Pipeline": "sales_order_pipeline",
	"Operations Hub": "operations_hub",
}


def sync():
	if not frappe.db.exists("DocType", "Custom HTML Block"):
		return
	for name, stem in BLOCKS.items():
		html = (HERE / f"{stem}.html").read_text(encoding="utf-8")
		script = (HERE / f"{stem}.js").read_text(encoding="utf-8")
		style = (HERE / f"{stem}.css").read_text(encoding="utf-8")
		if frappe.db.exists("Custom HTML Block", name):
			doc = frappe.get_doc("Custom HTML Block", name)
		else:
			doc = frappe.new_doc("Custom HTML Block")
			doc.name = name
		doc.html, doc.script, doc.style = html, script, style
		doc.private = 0
		doc.flags.ignore_permissions = True
		doc.save()
	frappe.db.commit()
