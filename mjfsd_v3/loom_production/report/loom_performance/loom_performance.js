frappe.query_reports["Loom Performance"] = {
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
  "fieldname": "group_by",
  "label": "Group By",
  "fieldtype": "Select",
  "options": "Loom\nWeaver\nDate\nItem",
  "default": "Loom"
 },
 {
  "fieldname": "loom",
  "label": "Loom",
  "fieldtype": "Link",
  "options": "Loom"
 },
 {
  "fieldname": "weaver",
  "label": "Weaver",
  "fieldtype": "Link",
  "options": "Supplier"
 }
],
};
