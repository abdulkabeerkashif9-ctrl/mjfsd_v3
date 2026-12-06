frappe.query_reports["Cost per Piece Analysis"] = {
	filters: [
 {
  "fieldname": "from_date",
  "label": "From Date",
  "fieldtype": "Date",
  "default": frappe.datetime.add_days(frappe.datetime.get_today(), -30)
 },
 {
  "fieldname": "to_date",
  "label": "To Date",
  "fieldtype": "Date",
  "default": frappe.datetime.get_today()
 },
 {
  "fieldname": "customer",
  "label": "Customer",
  "fieldtype": "Link",
  "options": "Customer"
 },
 {
  "fieldname": "sales_order",
  "label": "Sales Order",
  "fieldtype": "Link",
  "options": "Sales Order"
 }
],
};
