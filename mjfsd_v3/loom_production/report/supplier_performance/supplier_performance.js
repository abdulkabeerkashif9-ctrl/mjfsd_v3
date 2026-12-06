frappe.query_reports["Supplier Performance"] = {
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
  "fieldname": "process",
  "label": "Process",
  "fieldtype": "Select",
  "options": "\nDyeing\nLong Hemming\nStitching & Finishing\nSizing\nWeaving (outside)"
 }
],
};
