"""Shared helpers for the Loom Production script reports and dashboard cards."""
import frappe
from frappe.utils import add_days, flt, nowdate


def q(sql, args=()):
	return frappe.db.sql(sql, args, as_dict=True)


def r2(v):
	return round(flt(v), 2)


def default_dates(f, days=30):
	"""from/to default to the last `days` days so chart cards on the dashboard work without filters."""
	f = frappe._dict(f or {})
	f.to_date = f.to_date or nowdate()
	f.from_date = f.from_date or add_days(f.to_date, -days)
	return f


def pct(a, b):
	return round(flt(a) * 100.0 / flt(b), 1) if flt(b) else 0.0


def sum_by(sql, keys):
	"""Run `sql` (with the literal token __IN__ for the key list) -> {key: row}. First column must be called k."""
	if not keys:
		return {}
	marks = ", ".join(["%s"] * len(keys))
	return {r.k: r for r in q(sql.replace("__IN__", marks), tuple(keys))}


def order_stage_rows(f):
	"""One row per Sales Order with the quantity reached at every stage (pcs). Shared by the order reports and cards."""
	f = frappe._dict(f or {})
	conds, args = ["so.docstatus = 1", "so.status != 'Cancelled'"], []
	if f.get("from_date"):
		conds.append("so.transaction_date >= %s")
		args.append(f.from_date)
	if f.get("to_date"):
		conds.append("so.transaction_date <= %s")
		args.append(f.to_date)
	if f.get("customer"):
		conds.append("so.customer = %s")
		args.append(f.customer)
	if f.get("sales_order"):
		conds.append("so.name = %s")
		args.append(f.sales_order)
	sos = q(
		"select so.name, so.customer, so.customer_name, so.transaction_date, so.delivery_date, so.status from `tabSales Order` so where "
		+ " and ".join(conds)
		+ " order by so.transaction_date desc, so.name desc",
		tuple(args),
	)
	names = [s.name for s in sos]
	ordered = sum_by(
		"""select parent as k, sum(qty) as qty, sum(case when ifnull(custom_ab_qty, 0) > 0 then custom_ab_qty else qty end) as ab, sum(amount) as value
		from `tabSales Order Item` where parent in (__IN__) group by parent""", names)
	dlp = sum_by(
		"""select i.sales_order as k, sum(i.finish_qty) as pcs, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.c_qty) as c
		from `tabDaily Loom Production Item` i inner join `tabDaily Loom Production` d on d.name = i.parent
		where d.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	wr = sum_by(
		"""select i.sales_order as k, sum(i.pcs_actual) as pcs from `tabWeaving Receipt Item` i inner join `tabWeaving Receipt` w on w.name = i.parent
		where w.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	sent = sum_by(
		"""select i.sales_order as k, sum(i.qty) as pcs from `tabFabric Issuance Entry Item` i inner join `tabFabric Issuance Entry` f on f.name = i.parent
		where f.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	dyed = sum_by(
		"""select i.sales_order as k, sum(i.received_qty) as pcs from `tabDyeing Receipt Item` i inner join `tabDyeing Receipt` d on d.name = i.parent
		where d.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	hem = sum_by(
		"""select i.sales_order as k, sum(i.a_qty) as a, sum(i.b_qty) as b from `tabLong Hemming Item` i inner join `tabLong Hemming` h on h.name = i.parent
		where h.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	fin = sum_by(
		"""select i.sales_order as k, sum(i.a_qty) as a, sum(i.b_qty) as b, sum(i.total_qty) as pcs from `tabStitching and Finishing Item` i
		inner join `tabStitching and Finishing` s on s.name = i.parent where s.docstatus = 1 and i.sales_order in (__IN__) group by i.sales_order""", names)
	dele = sum_by(
		"""select i.against_sales_order as k, sum(i.qty) as pcs from `tabDelivery Note Item` i inner join `tabDelivery Note` d on d.name = i.parent
		where d.docstatus = 1 and i.against_sales_order in (__IN__) group by i.against_sales_order""", names)
	out = []
	for s in sos:
		o = ordered.get(s.name) or frappe._dict()
		g = lambda d, key="pcs": flt((d.get(s.name) or {}).get(key))
		out.append(frappe._dict(
			so=s.name, customer=s.customer, customer_name=s.customer_name or s.customer, date=s.transaction_date, delivery_date=s.delivery_date,
			status=s.status, ordered=flt(o.get("qty")), ab=flt(o.get("ab")) or flt(o.get("qty")), value=flt(o.get("value")),
			woven=g(dlp) + g(wr), w_a=g(dlp, "a"), w_b=g(dlp, "b"), w_c=g(dlp, "c"), sent=g(sent), dyed=g(dyed),
			h_a=g(hem, "a"), h_b=g(hem, "b"), hemmed=g(hem, "a") + g(hem, "b"),
			f_a=g(fin, "a"), f_b=g(fin, "b"), finished=g(fin), delivered=g(dele),
		))
	return out
