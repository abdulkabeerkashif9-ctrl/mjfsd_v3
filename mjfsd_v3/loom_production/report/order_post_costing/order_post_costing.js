frappe.query_reports["Order Post Costing"] = {
	filters: [
		{
			fieldname: "sales_order",
			label: __("Sales Order"),
			fieldtype: "Link",
			options: "Sales Order",
			reqd: 1,
			get_query: () => ({ filters: { docstatus: 1 } })
		}
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.final_row) {
			value = "<b>" + value + "</b>";
		}
		return value;
	}
};
