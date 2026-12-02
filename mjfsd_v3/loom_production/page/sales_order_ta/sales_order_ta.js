frappe.pages["sales-order-ta"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Sales Order T&A"), single_column: true });
	new SalesOrderTA(page, wrapper);
};

class SalesOrderTA {
	constructor(page, wrapper) {
		this.page = page;
		this.data = null;
		this.focus = null;     // status filter set by clicking a summary chip
		this.make_filters();
		page.set_primary_action(__("Refresh"), () => this.load(), "refresh");
		page.add_menu_item(__("Export CSV"), () => this.export_csv());
		page.add_menu_item(__("Print"), () => window.print());
		page.add_menu_item(__("Lead times (TA Settings)"), () => frappe.set_route("Form", "TA Settings"));
		this.$body = $(`<div class="soa"></div>`).appendTo(page.main);
		this.style();
		this.load();
	}

	make_filters() {
		const p = this.page;
		this.f_customer = p.add_field({ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", change: () => this.load() });
		this.f_from = p.add_field({ fieldname: "from_date", label: __("Delivery From"), fieldtype: "Date", change: () => this.load() });
		this.f_to = p.add_field({ fieldname: "to_date", label: __("Delivery To"), fieldtype: "Date", change: () => this.load() });
		this.f_done = p.add_field({ fieldname: "show_delivered", label: __("Show Delivered"), fieldtype: "Check", change: () => this.load() });
	}

	load() {
		this.$body.html(`<div class="text-muted" style="padding:30px">${__("Loading…")}</div>`);
		frappe.call({
			method: "mjfsd_v3.loom_production.events.sales_order_ta.get_ta_sheet",
			args: {
				customer: this.f_customer.get_value() || null,
				from_date: this.f_from.get_value() || null,
				to_date: this.f_to.get_value() || null,
				show_delivered: this.f_done.get_value() ? 1 : 0
			},
			callback: (r) => { this.data = r.message; this.render(); }
		});
	}

	// "12 Dec" style short date
	sd(d) {
		if (!d) return "";
		const dt = frappe.datetime.str_to_obj(d);
		return dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
	}

	summary() {
		const rows = this.data.rows;
		const count = (fn) => rows.filter(fn).length;
		return [
			{ key: "all", label: __("Orders"), n: rows.length, cls: "" },
			{ key: "late", label: __("Late"), n: count((r) => r.days_late > 0), cls: "red" },
			{ key: "due", label: __("Due in 7 days"), n: count((r) => r.cells.some((c) => c.status === "due")), cls: "amber" },
			{ key: "ontrack", label: __("On track"), n: count((r) => r.days_late === 0 && !r.cells.some((c) => c.status === "due")), cls: "green" }
		];
	}

	visible_rows() {
		const f = this.focus;
		return this.data.rows.filter((r) => {
			if (!f || f === "all") return true;
			if (f === "late") return r.days_late > 0;
			if (f === "due") return r.cells.some((c) => c.status === "due");
			return r.days_late === 0 && !r.cells.some((c) => c.status === "due");
		});
	}

	render() {
		const d = this.data;
		const chips = this.summary().map((s) => `<div class="soa-chip ${s.cls} ${(this.focus || "all") === s.key ? "on" : ""}" data-k="${s.key}"><b>${s.n}</b><span>${s.label}</span></div>`).join("");
		const legend = [["done", __("On time")], ["late_done", __("Done late")], ["due", __("Due soon")], ["overdue", __("Overdue")], ["pending", __("Planned")]]
			.map(([k, l]) => `<span class="soa-key"><i class="soa-dot ${k}"></i>${l}</span>`).join("");
		const head = `<tr><th class="c1">${__("Sales Order")}</th><th class="c2">${__("Customer")}</th><th class="c3">${__("Delivery")}</th><th class="num">${__("Qty")}</th>` +
			d.milestones.map((m) => `<th class="ms">${frappe.utils.escape_html(m)}</th>`).join("") + `<th>${__("Status")}</th></tr>`;
		const rows = this.visible_rows().map((r) => {
			const cells = r.cells.map((c) => {
				if (!c.planned && !c.actual) return `<td class="cell pending">-</td>`;
				const tip = c.source ? ` title="${__("Planned date from")}: ${c.source}"` : "";
				return `<td class="cell ${c.status}"${tip}><div class="p">${__("Plan")} ${this.sd(c.planned)}</div><div class="a">${c.actual ? __("Act") + " " + this.sd(c.actual) : (c.status === "overdue" ? __("Late") + " " + frappe.datetime.get_diff(this.data.today, c.planned) + "d" : "&nbsp;")}</div></td>`;
			}).join("");
			const status = r.days_late > 0 ? `<span class="soa-pill red">${r.days_late}d ${__("late")}</span>` : `<span class="soa-pill green">${__("On track")}</span>`;
			return `<tr><td class="c1"><a href="/app/sales-order/${encodeURIComponent(r.name)}">${frappe.utils.escape_html(r.name)}</a></td>
				<td class="c2">${frappe.utils.escape_html(r.customer || "")}</td><td class="c3">${this.sd(r.delivery_date)}</td><td class="num">${format_number(r.qty, null, 0)}</td>${cells}
				<td>${status}<div class="soa-cur">${frappe.utils.escape_html(r.current_name)}</div></td></tr>`;
		}).join("");
		this.$body.html(`<div class="soa-chips">${chips}</div><div class="soa-legend">${legend}</div>
			<div class="soa-wrap"><table class="soa-table"><thead>${head}</thead><tbody>${rows || `<tr><td colspan="${d.milestones.length + 5}" class="text-muted" style="padding:24px;text-align:center">${__("No Sales Orders found.")}</td></tr>`}</tbody></table></div>`);
		this.$body.find(".soa-chip").on("click", (e) => {
			const k = $(e.currentTarget).data("k");
			this.focus = this.focus === k ? null : k;
			this.render();
		});
	}

	export_csv() {
		if (!this.data) return;
		const q = (v) => `"${String(v == null ? "" : v).replace(/"/g, '""')}"`;
		const head = ["Sales Order", "Customer", "Delivery Date", "Qty", ...this.data.milestones.flatMap((m) => [m + " (Planned)", m + " (Actual)"]), "Days Late", "Current Stage"];
		const lines = [head.map(q).join(",")];
		this.visible_rows().forEach((r) => lines.push([r.name, r.customer, r.delivery_date, r.qty, ...r.cells.flatMap((c) => [c.planned, c.actual]), r.days_late, r.current_name].map(q).join(",")));
		const a = document.createElement("a");
		a.href = URL.createObjectURL(new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" }));
		a.download = "sales_order_ta.csv";
		a.click();
	}

	style() {
		if (document.getElementById("soa-style")) return;
		$(`<style id="soa-style">
		.soa-chips { display: flex; gap: 10px; flex-wrap: wrap; margin: 4px 0 10px; }
		.soa-chip { border: 1px solid var(--border-color); border-radius: 10px; padding: 8px 16px; min-width: 120px; cursor: pointer; background: var(--card-bg); }
		.soa-chip b { display: block; font-size: 20px; line-height: 1.2; }
		.soa-chip span { font-size: 12px; color: var(--text-muted); }
		.soa-chip.on { box-shadow: 0 0 0 2px var(--primary); }
		.soa-chip.red b { color: #dc2626; } .soa-chip.amber b { color: #d97706; } .soa-chip.green b { color: #15803d; }
		.soa-legend { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 8px; font-size: 12px; color: var(--text-muted); }
		.soa-key { display: inline-flex; align-items: center; gap: 5px; }
		.soa-dot { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
		.soa-dot.done { background: #bbf7d0; } .soa-dot.late_done { background: #fed7aa; } .soa-dot.due { background: #fde68a; } .soa-dot.overdue { background: #fecaca; } .soa-dot.pending { background: #e5e7eb; }
		.soa-wrap { overflow: auto; max-height: calc(100vh - 290px); border: 1px solid var(--border-color); border-radius: 8px; background: var(--card-bg); }
		.soa-table { border-collapse: separate; border-spacing: 0; width: max-content; min-width: 100%; font-size: 12px; }
		.soa-table th { position: sticky; top: 0; z-index: 3; background: var(--control-bg); text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border-color); border-right: 1px solid var(--border-color); white-space: nowrap; font-weight: 600; }
		.soa-table th.ms { text-align: center; min-width: 96px; white-space: normal; line-height: 1.2; }
		.soa-table td { padding: 5px 10px; border-bottom: 1px solid var(--border-color); border-right: 1px solid var(--border-color); white-space: nowrap; vertical-align: middle; }
		.soa-table .c1 { position: sticky; left: 0; z-index: 2; background: var(--card-bg); min-width: 150px; }
		.soa-table th.c1 { z-index: 4; background: var(--control-bg); }
		.soa-table .num { text-align: right; font-variant-numeric: tabular-nums; }
		.soa-table td.cell { text-align: center; line-height: 1.35; min-width: 96px; }
		.soa-table .cell .p { color: var(--text-muted); font-size: 11px; } .soa-table .cell .a { font-weight: 600; }
		.soa-table td.done { background: #dcfce7; } .soa-table td.late_done { background: #ffedd5; } .soa-table td.due { background: #fef3c7; }
		.soa-table td.overdue { background: #fee2e2; } .soa-table td.overdue .a { color: #b91c1c; } .soa-table td.pending { background: #f3f4f6; }
		.soa-pill { display: inline-block; border-radius: 999px; padding: 1px 9px; font-size: 11px; font-weight: 600; }
		.soa-pill.red { background: #fee2e2; color: #b91c1c; } .soa-pill.green { background: #dcfce7; color: #166534; }
		.soa-cur { font-size: 11px; color: var(--text-muted); margin-top: 2px; }
		@media print { .soa-wrap { max-height: none; overflow: visible; } .layout-side-section, .page-head { display: none; } }
		</style>`).appendTo(document.head);
	}
}
