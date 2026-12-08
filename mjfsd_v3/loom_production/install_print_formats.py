"""Creates / refreshes the 'MJ ...' print formats shipped with this app (runs after every migrate).

Each template in print_formats/ is a Jinja print format; the shared CSS, company header and signature block are injected here so the
look is defined once. Existing default formats are not touched - pick an 'MJ ...' format from the Print menu (or set it as the Default
in Customize Form > Default Print Format)."""
from pathlib import Path

import frappe

HERE = Path(__file__).parent / "print_formats"

# template file -> (Print Format name, DocType)
FORMATS = {
	"tcs": ("MJ Towel Costing Sheet", "Towel Costing Sheet"),
	"sales_order": ("MJ Sales Order", "Sales Order"),
	"weaving_contract": ("MJ Weaving Contract", "Weaving Contract"),
	"weaving_receipt": ("MJ Weaving Receipt", "Weaving Receipt"),
	"sizing_program": ("MJ Sizing Program", "Sizing Program"),
	"sizing_receipt": ("MJ Sizing Receipt", "Sizing Receipt"),
	"dyeing_contract": ("MJ Dyeing Contract", "Dyeing Contract"),
	"fabric_issuance_entry": ("MJ Fabric Issuance Entry", "Fabric Issuance Entry"),
	"dyeing_receipt": ("MJ Dyeing Receipt", "Dyeing Receipt"),
	"dyed_fabric_issuance": ("MJ Dyed Fabric Issuance", "Dyed Fabric Issuance"),
	"long_hemming": ("MJ Long Hemming", "Long Hemming"),
	"stitching_and_finishing": ("MJ Stitching and Finishing", "Stitching and Finishing"),
	"delivery_note": ("MJ Delivery Note", "Delivery Note"),
	"sales_invoice": ("MJ Sales Invoice", "Sales Invoice"),
	"purchase_invoice": ("MJ Purchase Invoice", "Purchase Invoice"),
	"stock_entry": ("MJ Yarn Issuance (Sizing / Weaving)", "Stock Entry"),
	# report print format: (name, ref doctype, report)
	"order_post_costing": ("MJ Order Post Costing", "Sales Order", "Order Post Costing"),
}


def build_html(stem):
	read = lambda n: (HERE / n).read_text(encoding="utf-8")
	header = read("_header.html")
	title = '<div class="doc-title">{{ doc_title }}</div>'
	html = read(stem + ".html")
	return (
		html.replace("<!--CSS-->", read("_css.html"))
		.replace("<!--HEADER_NOTITLE-->", header)
		.replace("<!--HEADER-->", header + title)
		.replace("<!--SIGN-->", read("_sign.html"))
		.replace("<!--JS-->", read("_js.html"))
	)


def sync():
	for stem, spec in FORMATS.items():
		name, doctype = spec[0], spec[1]
		report = spec[2] if len(spec) > 2 else None
		try:
			if not frappe.db.exists("DocType", doctype):
				continue
			doc = frappe.get_doc("Print Format", name) if frappe.db.exists("Print Format", name) else frappe.new_doc("Print Format")
			doc.update({
				"name": name, "doc_type": doctype, "print_format_type": "Jinja", "custom_format": 1, "standard": "No", "disabled": 0,
				"raw_printing": 0, "align_labels_right": 0, "show_section_headings": 0, "line_breaks": 0, "html": build_html(stem),
			})
			if report:  # a print format for a script report
				doc.update({"print_format_for": "Report", "report": report})
			doc.flags.ignore_permissions = True
			doc.save()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title="MJ print format install failed: " + name)
