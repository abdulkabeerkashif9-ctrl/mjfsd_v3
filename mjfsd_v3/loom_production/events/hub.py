"""Operations Hub: one searchable directory of the doctypes, reports and pages of the textile workflow (for the 'Operations Hub'
Custom HTML Block). The curated groups below give the order and the descriptions; every other doctype / report / page of the custom
apps is discovered automatically and listed under 'More'."""
import frappe

APPS = ("emadi_v3", "mjfsd_v3", "garments_app_v3")

# (group, icon, colour, [(doctype, one-line description)])
GROUPS = [
	("Orders & Planning", "🧾", "#6366f1", [
		("Sales Order", "Customer orders: A Qty, B %, AB Qty, Set, Assortment, delivery date"),
		("Planning", "Orders, yarn requirements and weaving plan on one sheet"),
		("Towel Costing Sheet", "Yarn, wastage, charges and trims cost per piece"),
		("Master Towel Costing", "Master costing template"),
		("Customer", "Customers"), ("Item", "Yarn, beams, fabric and finished items"),
	]),
	("Yarn", "🧶", "#f59e0b", [
		("Material Request", "Yarn / trims requests raised from Sales Orders"),
		("Purchase Order", "Yarn and trims purchases"), ("Purchase Receipt", "Yarn received"),
		("Purchase Invoice", "Supplier bills"), ("Batch", "Yarn batches (brand, PaperTip, contract) and beam batches"),
		("Brand", "Yarn brands"), ("PaperTip", "Paper tip colours"),
	]),
	("Weaving Contracts", "📝", "#f97316", [
		("Weaving Contract", "Contract per weaver: BOM yarn, Receive Yarn, terms"),
		("Weaving Type", "Standard / Commercial ..."), ("Weave", "Weave types"), ("Fabric Construction", "Fabric constructions"),
		("Fabric Type", "Fabric types"), ("Selvedge", "Selvedge types"),
	]),
	("Sizing & Beams", "📐", "#a855f7", [
		("Sizing Program", "Yarn issued to a sizing party, beam-wise rates"),
		("Sizing Receipt", "Beams received, costing and beam batches"),
		("Beam Size", "Beam sizes"),
	]),
	("Weaving Production", "🏭", "#3b82f6", [
		("Daily Loom Production", "Loom-wise daily production, rolls, beam balance and consumption"),
		("Weaving Receipt", "Fabric received from outside weavers (rolls)"),
		("Loom", "Looms, RPM, rate"), ("Loom Type", "Loom types"), ("Shift", "Shifts"),
	]),
	("Dyeing", "🎨", "#06b6d4", [
		("Dyeing Contract", "Colours and quantities to dye"),
		("Fabric Issuance Entry", "Issue greige rolls to the dyer"),
		("Dyeing Receipt", "Dyed fabric received, roll by roll"),
		("Dyed Fabric Issuance", "Dyed fabric sent on to cutting"),
		("Color", "Colours"),
	]),
	("Cutting to Packing", "✂️", "#22c55e", [
		("Long Hemming", "Hemming of dyed fabric"), ("Stitching and Finishing", "Stitching, finishing, packing and cartons"),
		("Delivery Note", "Deliveries to the customer"), ("Sales Invoice", "Customer invoices"),
	]),
	("Stock & Accounts", "📦", "#0ea5e9", [
		("Stock Entry", "All stock movements"), ("Warehouse", "Warehouses"), ("Stock Ledger Entry", "Stock ledger"),
		("Supplier", "Suppliers, weavers, dyers, sizing parties"), ("Journal Entry", "Journal entries"), ("Payment Entry", "Payments"),
	]),
	("Settings & Masters", "⚙️", "#64748b", [
		("Emadi Settings", "Default warehouses for every step"), ("TA Settings", "Lead times for the T&A sheet"),
		("Garments App Settings", "Garments app settings"), ("Item Group", "Item groups"), ("UOM", "Units of measure"),
	]),
]

# pages that are always offered (route, title, description) - shown when the page exists
PAGES = [
	("production-tracker", "Production Tracker", "Complete pipeline of a Sales Order, and the day-wise production report"),
	("sales-order-ta", "Sales Order T&A", "Time & Action sheet: planned vs actual date per milestone"),
]

# reports that are always offered when they exist: (report name, description)
REPORTS = [
	("Stock Ledger", "Stock movements"), ("Stock Balance", "Stock on hand"), ("Accounts Receivable", "Customer dues"),
	("Accounts Payable", "Supplier dues"), ("General Ledger", "Accounts"), ("Purchase Order Analysis", "Purchase status"),
	("Sales Order Analysis", "Sales order status"),
]


def _slug(name):
	return frappe.scrub(name).replace("_", "-")


def _can(dt):
	try:
		return bool(frappe.has_permission(dt, "read"))
	except Exception:
		return False


def _page_ok(name):
	try:
		return bool(frappe.get_doc("Page", name).is_permitted())
	except Exception:
		return False


def _report_ok(name):
	try:
		return bool(frappe.has_permission("Report", "read", doc=name))
	except Exception:
		return False


def _counts(dt, meta):
	try:
		total = frappe.db.count(dt)
		draft = frappe.db.count(dt, {"docstatus": 0}) if meta.is_submittable else None
		return total, draft
	except Exception:
		return None, None


@frappe.whitelist()
def get_hub():
	modules = frappe.get_all("Module Def", filters={"app_name": ["in", list(APPS)]}, pluck="name")
	app_doctypes = frappe.get_all(
		"DocType", filters={"module": ["in", modules], "istable": 0}, fields=["name", "issingle", "is_submittable", "module"], limit_page_length=1000
	) if modules else []
	app_names = {d.name: d for d in app_doctypes}

	curated_names = set()
	groups = []
	for title, icon, color, items in GROUPS:
		tiles = []
		for dt, desc in items:
			if not frappe.db.exists("DocType", dt) or not _can(dt):
				continue
			meta = frappe.get_meta(dt)
			total, draft = (None, None) if meta.issingle else _counts(dt, meta)
			tiles.append({
				"name": dt, "slug": _slug(dt), "desc": desc, "single": 1 if meta.issingle else 0,
				"total": total, "draft": draft, "submittable": 1 if meta.is_submittable else 0, "custom_app": 1 if dt in app_names else 0,
			})
			curated_names.add(dt)
		if tiles:
			groups.append({"title": title, "icon": icon, "color": color, "tiles": tiles})

	# every other doctype of the custom apps
	more = []
	for d in sorted(app_doctypes, key=lambda x: (x.module or "", x.name)):
		if d.name in curated_names or not _can(d.name):
			continue
		meta = frappe.get_meta(d.name)
		total, draft = (None, None) if d.issingle else _counts(d.name, meta)
		more.append({"name": d.name, "slug": _slug(d.name), "desc": d.module or "", "single": d.issingle, "total": total, "draft": draft, "submittable": d.is_submittable, "custom_app": 1})
	if more:
		groups.append({"title": "More (other doctypes of the apps)", "icon": "🗂️", "color": "#94a3b8", "tiles": more})

	# reports: custom apps' reports + the useful standard ones
	report_rows = frappe.get_all(
		"Report", filters={"disabled": 0}, fields=["name", "report_type", "ref_doctype", "module"], limit_page_length=2000
	)
	wanted = {n: d for n, d in REPORTS}
	reports = []
	for r in report_rows:
		if r.module in modules or r.name in wanted:
			if (r.ref_doctype and not _can(r.ref_doctype)) or not _report_ok(r.name):
				continue
			url = f"/app/query-report/{r.name}" if r.report_type in ("Script Report", "Query Report") else f"/app/{_slug(r.ref_doctype)}/view/report/{r.name}"
			reports.append({"name": r.name, "type": r.report_type, "ref": r.ref_doctype or "", "url": url, "desc": wanted.get(r.name, r.module or ""), "custom_app": 1 if r.module in modules else 0})
	reports.sort(key=lambda x: (-x["custom_app"], x["name"]))

	# pages: ours + pages of the apps
	pages = []
	known = {p[0] for p in PAGES}
	page_rows = {p.name: p for p in frappe.get_all("Page", fields=["name", "title", "module"], limit_page_length=500)}
	for route, title, desc in PAGES:
		if route in page_rows and _page_ok(route):
			pages.append({"name": title, "route": route, "desc": desc})
	for name, p in page_rows.items():
		if name not in known and p.module in modules and _page_ok(name):
			pages.append({"name": p.title or name, "route": name, "desc": p.module})

	# workspace blocks shipped with the apps
	blocks = []
	if frappe.db.exists("DocType", "Custom HTML Block"):
		blocks = [b for b in frappe.get_all("Custom HTML Block", filters={"private": 0}, pluck="name")]
	return {"groups": groups, "reports": reports, "pages": pages, "blocks": blocks}
