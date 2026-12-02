frappe.pages["production-tracker"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Production Tracker"), single_column: true });
	wrapper.production_tracker = new ProductionTracker(page);
};

const PT_STAGE_COLORS = {
	"Order": "#94a3b8", "Yarn": "#fbbf24", "Weaving Contract": "#fb923c", "Sizing": "#c084fc", "Beams": "#818cf8", "Weaving": "#60a5fa",
	"Dyeing": "#22d3ee", "Dyed fabric received": "#2dd4bf", "Dyed fabric issued": "#34d399", "Long hemming": "#4ade80", "Stitching & finishing": "#22c55e", "Delivered": "#15803d"
};

class ProductionTracker {
	constructor(page) {
		this.page = page;
		this.mode = "order";
		this.make_fields();
		page.set_primary_action(__("Refresh"), () => this.load(), "refresh");
		page.add_menu_item(__("Print"), () => window.print());
		this.$body = $(`<div class="pt"></div>`).appendTo(page.main);
		this.style();
		this.set_mode("order");
	}

	make_fields() {
		const p = this.page;
		this.f_mode = p.add_field({ fieldname: "mode", label: __("View"), fieldtype: "Select", options: "Sales Order\nDay-wise", default: "Sales Order", change: () => this.set_mode(this.f_mode.get_value() === "Day-wise" ? "day" : "order") });
		this.f_so = p.add_field({ fieldname: "sales_order", label: __("Sales Order"), fieldtype: "Link", options: "Sales Order", change: () => this.load() });
		this.f_from = p.add_field({ fieldname: "from_date", label: __("Date"), fieldtype: "Date", default: frappe.datetime.get_today(), change: () => this.load() });
		this.f_to = p.add_field({ fieldname: "to_date", label: __("To Date (optional)"), fieldtype: "Date", change: () => this.load() });
	}

	toggle(f, show) { (f.$wrapper || $(f.wrapper)).toggle(!!show); }

	set_mode(mode) {
		this.mode = mode;
		this.toggle(this.f_so, mode === "order");
		this.toggle(this.f_from, mode === "day");
		this.toggle(this.f_to, mode === "day");
		this.load();
	}

	load() {
		if (this.mode === "order") {
			const so = this.f_so.get_value();
			if (!so) { this.$body.html(`<div class="pt-empty">${__("Select a Sales Order to see its complete pipeline.")}</div>`); return; }
			this.busy();
			frappe.call({ method: "mjfsd_v3.loom_production.events.production_tracker.get_order_tracking", args: { sales_order: so }, callback: (r) => this.render_order(r.message) });
		} else {
			const d = this.f_from.get_value();
			if (!d) { this.$body.html(`<div class="pt-empty">${__("Pick a date.")}</div>`); return; }
			this.busy();
			frappe.call({ method: "mjfsd_v3.loom_production.events.production_tracker.get_day_report", args: { from_date: d, to_date: this.f_to.get_value() || null }, callback: (r) => this.render_day(r.message) });
		}
	}

	busy() { this.$body.html(`<div class="pt-empty">${__("Loading…")}</div>`); }
	esc(v) { return frappe.utils.escape_html(v == null ? "" : String(v)); }
	num(v) { return v === "" || v == null ? "" : format_number(v, null, 2).replace(/\.00$/, ""); }
	sd(d) { return d ? frappe.datetime.str_to_user(d) : ""; }
	link(dt, name) { return `<a href="/app/${encodeURIComponent(dt.toLowerCase().replace(/ /g, "-"))}/${encodeURIComponent(name)}">${this.esc(name)}</a>`; }

	table(sec, totals) {
		if (!sec.rows.length) return `<div class="pt-card"><h4>${this.esc(sec.title)}</h4><div class="pt-muted">${__("Nothing recorded.")}</div></div>`;
		const cols = sec.columns;
		const head = cols.map((c) => `<th class="${c.num ? "n" : ""}">${this.esc(c.label)}</th>`).join("");
		const body = sec.rows.map((r) => `<tr>${cols.map((c) => {
			let v = r[c.k];
			if (c.num) return `<td class="n">${this.num(v)}</td>`;
			if (c.k === "date" || c.k === "first" || c.k === "last") v = this.sd(v);
			return `<td>${this.esc(v)}</td>`;
		}).join("")}</tr>`).join("");
		let foot = "";
		if (totals) {
			foot = `<tfoot><tr>${cols.map((c, i) => c.num && !["days"].includes(c.k) ? `<td class="n">${this.num(sec.rows.reduce((s, r) => s + flt(r[c.k]), 0))}</td>` : `<td>${i === 0 ? __("Total") : ""}</td>`).join("")}</tr></tfoot>`;
		}
		return `<div class="pt-card"><h4>${this.esc(sec.title)}</h4><div class="pt-scroll"><table class="pt-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody>${foot}</table></div></div>`;
	}

	render_order(d) {
		const o = d.order, max = Math.max(1, ...d.funnel.map((f) => f.value));
		const head = `<div class="pt-hero"><div><div class="pt-so">${this.link("Sales Order", o.name)}</div><div class="pt-muted">${this.esc(o.customer)} · ${this.esc(o.status)}</div></div>
			<div class="pt-meta"><div><span>${__("Order date")}</span>${this.sd(o.order_date)}</div><div><span>${__("Delivery date")}</span>${this.sd(o.delivery_date)}</div>
			<div><span>${__("Ordered (A / AB)")}</span>${this.num(o.ordered)} / ${this.num(o.ordered_ab)}</div><div><span>${__("Yarn received (lbs)")}</span>${this.num(o.yarn_received)}</div><div><span>${__("Cartons packed")}</span>${this.num(o.cartons)}</div></div></div>`;
		const funnel = `<div class="pt-card"><h4>${__("How many pieces are where")}</h4>` + d.funnel.map((f, i) =>
			`<div class="pt-fun"><div class="pt-fl">${this.esc(f.label)}</div><div class="pt-ft"><div class="pt-ff" style="width:${(100 * f.value) / max}%;background:${["#94a3b8", "#60a5fa", "#2dd4bf", "#4ade80", "#22c55e", "#15803d"][i]}"></div></div>
			<div class="pt-fv">${this.num(f.value)} <small>${i && d.funnel[0].value ? Math.round((100 * f.value) / d.funnel[0].value) + "%" : ""}</small></div></div>`).join("") + `</div>`;
		const timeline = `<div class="pt-card"><h4>${__("Journey - where it has been")}</h4><div class="pt-tl">` + d.events.map((e) =>
			`<div class="pt-ev"><div class="pt-dot" style="background:${PT_STAGE_COLORS[e.stage] || "#94a3b8"}"></div><div class="pt-ed">${this.sd(e.date)}</div>
			<div class="pt-eb"><span class="pt-badge" style="background:${PT_STAGE_COLORS[e.stage] || "#94a3b8"}33;color:#111827">${this.esc(e.stage)}</span> ${this.link(e.doctype, e.name)}
			${e.party ? `<span class="pt-muted"> · ${this.esc(e.party)}</span>` : ""}<span class="pt-eq">${this.num(e.qty)} ${this.esc(e.unit)}</span></div></div>`).join("") + `</div></div>`;
		this.$body.html(head + funnel + `<div class="pt-grid">${timeline}<div>${d.sections.map((s) => this.table(s, false)).join("")}</div></div>`);
	}

	render_day(d) {
		const kpis = d.kpis.map((k) => `<div class="pt-kpi"><b>${this.num(k.value)}</b><span>${this.esc(k.label)}</span></div>`).join("");
		const range = d.from === d.to ? this.sd(d.from) : `${this.sd(d.from)} - ${this.sd(d.to)}`;
		this.$body.html(`<div class="pt-hero"><div><div class="pt-so">${__("Production on")} ${range}</div><div class="pt-muted">${__("Loom-wise weaving, colour-wise dyeing, cutting to packing")}</div></div></div>
			<div class="pt-kpis">${kpis}</div>${d.sections.map((s) => this.table(s, !!s.totals)).join("")}`);
	}

	style() {
		if (document.getElementById("pt-style")) return;
		$(`<style id="pt-style">
		.pt-empty { padding: 60px 20px; text-align: center; color: var(--text-muted); }
		.pt-hero { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; border: 1px solid var(--border-color); border-radius: 12px; background: var(--card-bg); padding: 14px 18px; margin: 4px 0 12px; }
		.pt-so { font-size: 18px; font-weight: 700; }
		.pt-muted { color: var(--text-muted); font-size: 12px; }
		.pt-meta { display: flex; gap: 22px; flex-wrap: wrap; font-weight: 600; }
		.pt-meta span { display: block; font-size: 11px; font-weight: 500; color: var(--text-muted); }
		.pt-card { border: 1px solid var(--border-color); border-radius: 12px; background: var(--card-bg); padding: 12px 16px; margin-bottom: 12px; }
		.pt-card h4 { margin: 0 0 10px; font-size: 14px; }
		.pt-fun { display: grid; grid-template-columns: 170px 1fr 110px; gap: 10px; align-items: center; margin: 5px 0; font-size: 12.5px; }
		.pt-ft { background: var(--control-bg); border-radius: 6px; height: 16px; overflow: hidden; } .pt-ff { height: 100%; border-radius: 6px; }
		.pt-fv { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; } .pt-fv small { color: var(--text-muted); font-weight: 400; }
		.pt-grid { display: grid; grid-template-columns: minmax(300px, 380px) 1fr; gap: 12px; align-items: start; }
		.pt-tl { position: relative; padding-left: 4px; max-height: 760px; overflow: auto; }
		.pt-ev { display: grid; grid-template-columns: 14px 86px 1fr; gap: 8px; padding: 6px 0; font-size: 12.5px; border-bottom: 1px dashed var(--border-color); align-items: start; }
		.pt-dot { width: 10px; height: 10px; border-radius: 50%; margin-top: 4px; } .pt-ed { color: var(--text-muted); }
		.pt-badge { border-radius: 999px; padding: 1px 8px; font-size: 11px; margin-right: 4px; } .pt-eq { display: block; font-weight: 600; margin-top: 1px; }
		.pt-scroll { overflow-x: auto; }
		.pt-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
		.pt-table th { text-align: left; color: var(--text-muted); font-weight: 600; padding: 5px 8px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
		.pt-table td { padding: 6px 8px; border-bottom: 1px solid var(--border-color); white-space: nowrap; }
		.pt-table .n { text-align: right; font-variant-numeric: tabular-nums; }
		.pt-table tfoot td { font-weight: 700; border-top: 2px solid var(--border-color); border-bottom: 0; }
		.pt-kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; margin-bottom: 12px; }
		.pt-kpi { border: 1px solid var(--border-color); border-radius: 12px; background: var(--card-bg); padding: 10px 14px; }
		.pt-kpi b { display: block; font-size: 22px; font-variant-numeric: tabular-nums; } .pt-kpi span { font-size: 12px; color: var(--text-muted); }
		@media (max-width: 900px) { .pt-grid { grid-template-columns: 1fr; } .pt-fun { grid-template-columns: 110px 1fr 90px; } }
		@media print { .layout-side-section, .page-head, .page-form { display: none; } .pt-tl { max-height: none; } }
		</style>`).appendTo(document.head);
	}
}
