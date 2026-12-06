frappe.query_reports["Dyeing Report"] = {
	filters: [
 {
  "fieldname": "from_date",
  "label": "From Date",
  "fieldtype": "Date",
  "default": frappe.datetime.add_days(frappe.datetime.get_today(), -90)
 },
 {
  "fieldname": "to_date",
  "label": "To Date",
  "fieldtype": "Date",
  "default": frappe.datetime.get_today()
 },
 {
  "fieldname": "supplier",
  "label": "Supplier",
  "fieldtype": "Link",
  "options": "Supplier"
 },
 {
  "fieldname": "color",
  "label": "Color",
  "fieldtype": "Link",
  "options": "Color"
 },
 {
  "fieldname": "sales_order",
  "label": "Sales Order",
  "fieldtype": "Link",
  "options": "Sales Order"
 }
],
};
