frappe.pages["production-tracker"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Production Tracker"), single_column: true });
	wrapper.production_tracker = new ProductionTracker(page);
};

const PT = {
	stage: { "Order": "#94a3b8", "Yarn": "#f59e0b", "Weaving Contract": "#f97316", "Sizing": "#a855f7", "Beams": "#6366f1", "Weaving": "#3b82f6", "Dyeing": "#06b6d4",
		"Dyed fabric received": "#14b8a6", "Dyed fabric issued": "#10b981", "Long hemming": "#22c55e", "Stitching & finishing": "#16a34a", "Delivered": "#15803d" },
	icon: { "Order": "🧾", "Yarn": "🧶", "Weaving Contract": "📝", "Sizing": "📐", "Beams": "🧵", "Weaving": "🏭", "Dyeing": "🎨", "Dyed fabric received": "🎨",
		"Dyed fabric issued": "📤", "Long hemming": "✂️", "Stitching & finishing": "📦", "Delivered": "🚚" },
	kpi: [["#6366f1", "#8b5cf6"], ["#0ea5e9", "#38bdf8"], ["#f59e0b", "#fb923c"], ["#14b8a6", "#2dd4bf"], ["#ec4899", "#f472b6"], ["#22c55e", "#4ade80"], ["#16a34a", "#15803d"], ["#64748b", "#94a3b8"]],
	kpiIcon: ["🏭", "🧵", "📤", "🎨", "✂️", "🧷", "📦", "🗃️"]
};

class ProductionTracker {
	constructor(page) {
		this.page = page;
		this.mode = "order";
		this.colors = {};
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
			if (!so) { this.$body.html(this.empty("🧭", __("Pick a Sales Order"), __("See where every piece of it has been: yarn, weaving, sizing, dyeing, cutting, packing and delivery."))); return; }
			this.busy();
			frappe.call({ method: "mjfsd_v3.loom_production.events.production_tracker.get_order_tracking", args: { sales_order: so }, callback: (r) => { this.colors = r.message.colors || {}; this.render_order(r.message); } });
		} else {
			const d = this.f_from.get_value();
			if (!d) { this.$body.html(this.empty("📅", __("Pick a date"), "")); return; }
			this.busy();
			frappe.call({ method: "mjfsd_v3.loom_production.events.production_tracker.get_day_report", args: { from_date: d, to_date: this.f_to.get_value() || null }, callback: (r) => { this.colors = r.message.colors || {}; this.render_day(r.message); } });
		}
	}

	empty(icon, title, sub) { return `<div class="pt-empty"><div class="pt-empty-i">${icon}</div><div class="pt-empty-t">${title}</div><div>${sub}</div></div>`; }
	busy() { this.$body.html(this.empty("⏳", __("Loading…"), "")); }
	esc(v) { return frappe.utils.escape_html(v == null ? "" : String(v)); }
	num(v) { return v === "" || v == null ? "" : format_number(v, null, 2).replace(/\.00$/, ""); }
	sd(d) { return d ? frappe.datetime.str_to_user(d) : ""; }
	link(dt, name) { return `<a href="/app/${encodeURIComponent(dt.toLowerCase().replace(/ /g, "-"))}/${encodeURIComponent(name)}">${this.esc(name)}</a>`; }
	dot(color) { return color ? `<span class="pt-cdot" style="background:${this.esc(this.colors[color] || "#cbd5e1")}"></span>${this.esc(color)}` : ""; }

	ring(pct, label) {
		const r = 44, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, pct));
		return `<div class="pt-ring"><svg viewBox="0 0 110 110"><circle cx="55" cy="55" r="${r}" class="pt-ring-bg"/><circle cx="55" cy="55" r="${r}" class="pt-ring-fg" stroke-dasharray="${(c * v) / 100} ${c}"/></svg>
			<div class="pt-ring-t"><b>${Math.round(v)}%</b><span>${label}</span></div></div>`;
	}

	table(sec, totals, color) {
		const head = `<div class="pt-sec-h" style="border-left-color:${color}">${this.esc(sec.title)}<span>${sec.rows.length}</span></div>`;
		if (!sec.rows.length) return `<div class="pt-card pt-sec">${head}<div class="pt-muted" style="padding:10px 4px">${__("Nothing recorded yet.")}</div></div>`;
		const cols = sec.columns;
		const th = cols.map((c) => `<th class="${c.num ? "n" : ""}">${this.esc(c.label)}</th>`).join("");
		const body = sec.rows.map((r) => `<tr>${cols.map((c) => {
			const v = r[c.k];
			if (c.num) return `<td class="n">${this.num(v)}</td>`;
			if (["date", "first", "last"].includes(c.k)) return `<td>${this.sd(v)}</td>`;
			if (c.k === "color") return `<td>${this.dot(v)}</td>`;
			if (["party", "weaver", "loom"].includes(c.k) && v) return `<td><span class="pt-chip">${this.esc(v)}</span></td>`;
			return `<td>${this.esc(v)}</td>`;
		}).join("")}</tr>`).join("");
		const foot = totals ? `<tfoot><tr>${cols.map((c, i) => c.num && c.k !== "days" ? `<td class="n">${this.num(sec.rows.reduce((s, r) => s + flt(r[c.k]), 0))}</td>` : `<td>${i === 0 ? __("Total") : ""}</td>`).join("")}</tr></tfoot>` : "";
		return `<div class="pt-card pt-sec">${head}<div class="pt-scroll"><table class="pt-table"><thead><tr>${th}</tr></thead><tbody>${body}</tbody>${foot}</table></div></div>`;
	}

	render_order(d) {
		const o = d.order, f = d.funnel, ordered = f[0].value || 1;
		const ready = f[4].value, pct = (100 * ready) / ordered;
		const hero = `<div class="pt-hero"><div class="pt-hero-l"><div class="pt-eyebrow">${__("Sales Order")}</div><div class="pt-big">${this.link("Sales Order", o.name)}</div>
			<div class="pt-sub">${this.esc(o.customer)} <span class="pt-status">${this.esc(o.status)}</span></div>
			<div class="pt-hero-meta"><div><span>${__("Order date")}</span>${this.sd(o.order_date)}</div><div><span>${__("Delivery date")}</span>${this.sd(o.delivery_date)}</div>
			<div><span>${__("Ordered (AB)")}</span>${this.num(o.ordered_ab)} pcs</div><div><span>${__("Yarn received")}</span>${this.num(o.yarn_received)} lbs</div><div><span>${__("Cartons packed")}</span>${this.num(o.cartons)}</div></div></div>
			<div class="pt-hero-r">${this.ring(pct, __("ready"))}<div class="pt-ring-sub">${this.num(ready)} / ${this.num(o.ordered_ab)} ${__("pcs finished")}</div></div></div>`;

		const steps = d.steps.map((s, i) => {
			const pg = s.progress == null ? (s.value ? 100 : 0) : Math.round(100 * s.progress);
			return `<div class="pt-step ${s.state}"><div class="pt-step-i">${s.icon}</div><div class="pt-step-l">${this.esc(s.label)}</div>
				<div class="pt-step-v">${this.num(s.value)} <small>${this.esc(s.unit)}</small></div>
				<div class="pt-step-bar"><i style="width:${pg}%"></i></div>
				<div class="pt-step-p">${s.progress == null ? (s.value ? "" : __("Not started")) : pg + "%"} ${s.note ? `<em>${this.esc(s.note)}</em>` : ""}</div>
				<div class="pt-step-who">${s.parties.map((p) => `<span class="pt-chip">${this.esc(p)}</span>`).join("")}</div></div>${i < d.steps.length - 1 ? `<div class="pt-arrow">›</div>` : ""}`;
		}).join("");

		const colors = ["#94a3b8", "#3b82f6", "#14b8a6", "#22c55e", "#16a34a", "#15803d"];
		const funnel = `<div class="pt-card"><div class="pt-card-h">${__("Pieces by stage")}</div>` + f.map((x, i) =>
			`<div class="pt-fun"><div class="pt-fl">${this.esc(x.label)}</div><div class="pt-ft"><div class="pt-ff" style="width:${(100 * x.value) / ordered}%;background:linear-gradient(90deg,${colors[i]},${colors[i]}aa)"></div></div>
			<div class="pt-fv">${this.num(x.value)} <small>${i && f[0].value ? Math.round((100 * x.value) / f[0].value) + "%" : ""}</small></div></div>`).join("") + `</div>`;

		const timeline = `<div class="pt-card"><div class="pt-card-h">${__("Journey - where it has been")}</div><div class="pt-tl">` + d.events.map((e) => {
			const c = PT.stage[e.stage] || "#94a3b8";
			return `<div class="pt-ev"><div class="pt-ev-i" style="background:${c}22;border-color:${c}">${PT.icon[e.stage] || "•"}</div>
				<div class="pt-ev-b"><div class="pt-ev-t"><span class="pt-badge" style="background:${c}22;color:${c}">${this.esc(e.stage)}</span><span class="pt-ev-d">${this.sd(e.date)}</span></div>
				<div class="pt-ev-m">${this.link(e.doctype, e.name)} ${e.party ? `<span class="pt-chip">${this.esc(e.party)}</span>` : ""}</div><div class="pt-ev-q">${this.num(e.qty)} ${this.esc(e.unit)}</div></div></div>`;
		}).join("") + `</div></div>`;

		const palette = ["#94a3b8", "#f59e0b", "#f97316", "#a855f7", "#3b82f6", "#06b6d4", "#22c55e", "#15803d"];
		this.$body.html(hero + `<div class="pt-steps">${steps}</div>` + `<div class="pt-grid"><div>${funnel}${timeline}</div><div>${d.sections.map((s, i) => this.table(s, false, palette[i % palette.length])).join("")}</div></div>`);
	}

	bars(rows, labelFn, valueKeys, colors) {
		const max = Math.max(1, ...rows.map((r) => valueKeys.reduce((s, k) => s + flt(r[k]), 0)));
		return rows.map((r) => {
			const tot = valueKeys.reduce((s, k) => s + flt(r[k]), 0);
			return `<div class="pt-hb"><div class="pt-hb-l">${labelFn(r)}</div><div class="pt-hb-t">${valueKeys.map((k, i) => flt(r[k]) ? `<i style="width:${(100 * flt(r[k])) / max}%;background:${colors[i]}" title="${k}: ${this.num(r[k])}"></i>` : "").join("")}</div><div class="pt-hb-v">${this.num(tot)}</div></div>`;
		}).join("");
	}

	render_day(d) {
		const range = d.from === d.to ? this.sd(d.from) : `${this.sd(d.from)} - ${this.sd(d.to)}`;
		const kpis = d.kpis.map((k, i) => `<div class="pt-kpi" style="background:linear-gradient(135deg,${PT.kpi[i % 8][0]},${PT.kpi[i % 8][1]})"><div class="pt-kpi-i">${PT.kpiIcon[i % 8]}</div><b>${this.num(k.value)}</b><span>${this.esc(k.label)}</span></div>`).join("");
		const S = (t) => d.sections.find((s) => s.title.startsWith(t));
		const loom = S("Weaving - loom"), dyed = S("Dyeing - received"), pack = S("Cutting");
		const loomAgg = {};
		(loom ? loom.rows : []).forEach((r) => { const k = r.loom || "-"; const a = (loomAgg[k] = loomAgg[k] || { loom: k, a: 0, b: 0, c: 0 }); a.a += flt(r.a); a.b += flt(r.b); a.c += flt(r.c); });
		const loomRows = Object.values(loomAgg).sort((x, y) => (y.a + y.b + y.c) - (x.a + x.b + x.c));
		const colAgg = {};
		(dyed ? dyed.rows : []).forEach((r) => { colAgg[r.color] = (colAgg[r.color] || 0) + flt(r.pcs); });
		const colRows = Object.keys(colAgg).map((c) => ({ color: c, pcs: colAgg[c] })).sort((x, y) => y.pcs - x.pcs);
		const flow = [["Dyed fabric issued", "📤"], ["Long hemming", "✂️"], ["Stitching & finishing", "📦"]].map(([st, ic]) => {
			const rows = (pack ? pack.rows : []).filter((r) => r.stage.startsWith(st.split(" ")[0]));
			return `<div class="pt-flow"><div class="pt-flow-i">${ic}</div><b>${this.num(rows.reduce((s, r) => s + flt(r.pcs), 0))}</b><span>${this.esc(st)}</span>${st.startsWith("Stitch") ? `<em>${this.num(rows.reduce((s, r) => s + flt(r.ctn), 0))} ${__("cartons")}</em>` : ""}</div>`;
		}).join(`<div class="pt-arrow">›</div>`);
		const charts = `<div class="pt-charts">
			<div class="pt-card"><div class="pt-card-h">${__("Weaving by loom")} <span class="pt-leg"><i style="background:#22c55e"></i>A <i style="background:#f59e0b"></i>B <i style="background:#ef4444"></i>C</span></div>${loomRows.length ? this.bars(loomRows, (r) => `<span class="pt-chip">${this.esc(r.loom)}</span>`, ["a", "b", "c"], ["#22c55e", "#f59e0b", "#ef4444"]) : `<div class="pt-muted">${__("No weaving.")}</div>`}</div>
			<div class="pt-card"><div class="pt-card-h">${__("Dyed fabric received by colour")}</div>${colRows.length ? this.bars(colRows, (r) => this.dot(r.color), ["pcs"], ["#14b8a6"]) : `<div class="pt-muted">${__("No dyeing receipts.")}</div>`}</div>
			<div class="pt-card"><div class="pt-card-h">${__("Cutting to packing")}</div><div class="pt-flows">${flow}</div></div></div>`;
		this.$body.html(`<div class="pt-hero pt-hero-day"><div class="pt-hero-l"><div class="pt-eyebrow">${__("Day-wise production")}</div><div class="pt-big">${range}</div><div class="pt-sub">${__("Loom-wise weaving, colour-wise dyeing, cutting to packing")}</div></div></div>
			<div class="pt-kpis">${kpis}</div>${charts}<div>${d.sections.map((s) => this.table(s, !!s.totals, "#6366f1")).join("")}</div>`);
	}

	style() {
		if (document.getElementById("pt-style")) return;
		$(`<style id="pt-style">
		.pt { --pt-r: 16px; }
		.pt-empty { padding: 70px 20px; text-align: center; color: var(--text-muted); } .pt-empty-i { font-size: 54px; } .pt-empty-t { font-size: 18px; font-weight: 700; color: var(--text-color); margin: 6px 0; }
		.pt-hero { display: flex; justify-content: space-between; align-items: center; gap: 20px; flex-wrap: wrap; border-radius: 20px; padding: 22px 28px; margin: 4px 0 16px; color: #fff;
			background: radial-gradient(1200px 300px at 90% -40%, rgba(255,255,255,.22), transparent), linear-gradient(120deg, #4338ca, #2563eb 55%, #0ea5e9); box-shadow: 0 10px 30px rgba(37,99,235,.25); }
		.pt-hero-day { background: radial-gradient(1200px 300px at 90% -40%, rgba(255,255,255,.22), transparent), linear-gradient(120deg, #0f766e, #14b8a6 55%, #22c55e); box-shadow: 0 10px 30px rgba(20,184,166,.25); }
		.pt-eyebrow { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; opacity: .8; }
		.pt-big { font-size: 30px; font-weight: 800; line-height: 1.15; } .pt-big a { color: #fff; text-decoration: none; }
		.pt-sub { opacity: .92; margin-top: 2px; } .pt-status { background: rgba(255,255,255,.22); border-radius: 999px; padding: 1px 10px; font-size: 11.5px; margin-left: 8px; }
		.pt-hero-meta { display: flex; gap: 26px; flex-wrap: wrap; margin-top: 14px; font-weight: 700; } .pt-hero-meta span { display: block; font-size: 11px; font-weight: 500; opacity: .75; }
		.pt-hero-r { display: flex; flex-direction: column; align-items: center; } .pt-ring-sub { font-size: 12px; opacity: .9; margin-top: 4px; }
		.pt-ring { position: relative; width: 132px; height: 132px; } .pt-ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
		.pt-ring-bg { fill: none; stroke: rgba(255,255,255,.25); stroke-width: 11; } .pt-ring-fg { fill: none; stroke: #fff; stroke-width: 11; stroke-linecap: round; transition: stroke-dasharray .6s; }
		.pt-ring-t { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; } .pt-ring-t b { font-size: 28px; } .pt-ring-t span { font-size: 11px; opacity: .85; }

		.pt-steps { display: flex; align-items: stretch; gap: 0; overflow-x: auto; padding: 4px 2px 14px; margin-bottom: 4px; }
		.pt-step { flex: 1 1 120px; min-width: 120px; background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--pt-r); padding: 14px 14px 12px; position: relative; }
		.pt-step.done { border-color: #16a34a; background: linear-gradient(180deg, #16a34a14, transparent 60%), var(--card-bg); } .pt-step.active { border-color: #3b82f6; background: linear-gradient(180deg, #3b82f614, transparent 60%), var(--card-bg); } .pt-step.idle { opacity: .6; }
		.pt-step-i { font-size: 26px; } .pt-step-l { font-size: 11.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; color: var(--text-muted); margin-top: 2px; }
		.pt-step-v { font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; } .pt-step-v small { font-size: 11px; font-weight: 500; color: var(--text-muted); }
		.pt-step-bar { height: 6px; border-radius: 6px; background: var(--control-bg); overflow: hidden; margin: 6px 0 3px; } .pt-step-bar i { display: block; height: 100%; border-radius: 6px; background: linear-gradient(90deg, #3b82f6, #22c55e); }
		.pt-step.done .pt-step-bar i { background: #16a34a; } .pt-step-p { font-size: 11px; color: var(--text-muted); } .pt-step-p em { font-style: normal; font-weight: 600; color: var(--text-color); margin-left: 4px; }
		.pt-step-who { margin-top: 6px; display: flex; gap: 4px; flex-wrap: wrap; }
		.pt-arrow { align-self: center; padding: 0 2px; font-size: 22px; color: var(--text-muted); }

		.pt-grid { display: grid; grid-template-columns: minmax(320px, 400px) 1fr; gap: 14px; align-items: start; }
		.pt-card { border: 1px solid var(--border-color); border-radius: var(--pt-r); background: var(--card-bg); padding: 14px 16px; margin-bottom: 14px; }
		.pt-card-h { font-weight: 700; font-size: 14px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
		.pt-fun { display: grid; grid-template-columns: 130px 1fr 92px; gap: 10px; align-items: center; margin: 7px 0; font-size: 12.5px; }
		.pt-ft { background: var(--control-bg); border-radius: 8px; height: 14px; overflow: hidden; } .pt-ff { height: 100%; border-radius: 8px; }
		.pt-fv { text-align: right; font-weight: 700; font-variant-numeric: tabular-nums; } .pt-fv small { color: var(--text-muted); font-weight: 400; }
		.pt-tl { max-height: 640px; overflow: auto; position: relative; } .pt-tl:before { content: ""; position: absolute; left: 17px; top: 6px; bottom: 6px; width: 2px; background: var(--border-color); }
		.pt-ev { display: flex; gap: 12px; padding: 7px 0; position: relative; }
		.pt-ev-i { flex: 0 0 36px; height: 36px; border-radius: 50%; border: 2px solid; display: flex; align-items: center; justify-content: center; font-size: 16px; z-index: 1; background: var(--card-bg); }
		.pt-ev-b { flex: 1; min-width: 0; } .pt-ev-t { display: flex; justify-content: space-between; gap: 8px; align-items: center; } .pt-ev-d { font-size: 11.5px; color: var(--text-muted); }
		.pt-badge { border-radius: 999px; padding: 1px 9px; font-size: 11px; font-weight: 700; } .pt-ev-m { margin-top: 2px; font-size: 12.5px; } .pt-ev-q { font-weight: 700; font-size: 12.5px; }
		.pt-chip { display: inline-block; background: var(--control-bg); border-radius: 999px; padding: 1px 9px; font-size: 11px; margin: 1px 3px 1px 0; white-space: nowrap; }
		.pt-cdot { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px; border: 1px solid rgba(0,0,0,.15); vertical-align: -1px; }
		.pt-muted { color: var(--text-muted); font-size: 12px; }

		.pt-sec { padding: 0 0 6px; overflow: hidden; } .pt-sec-h { font-weight: 700; font-size: 14px; padding: 12px 16px; border-left: 5px solid; display: flex; justify-content: space-between; background: var(--control-bg); }
		.pt-sec-h span { background: var(--card-bg); border-radius: 999px; padding: 0 9px; font-size: 11.5px; } .pt-scroll { overflow-x: auto; padding: 0 12px; }
		.pt-table { width: 100%; border-collapse: collapse; font-size: 12.5px; } .pt-table th { text-align: left; color: var(--text-muted); font-weight: 600; padding: 8px; border-bottom: 1px solid var(--border-color); white-space: nowrap; font-size: 11.5px; }
		.pt-table td { padding: 7px 8px; border-bottom: 1px solid var(--border-color); white-space: nowrap; } .pt-table tr:hover td { background: var(--fg-hover-color); } .pt-table .n { text-align: right; font-variant-numeric: tabular-nums; }
		.pt-table tfoot td { font-weight: 800; border-top: 2px solid var(--border-color); border-bottom: 0; }

		.pt-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 14px; }
		.pt-kpi { position: relative; color: #fff; border-radius: 18px; padding: 16px 18px; overflow: hidden; box-shadow: 0 6px 18px rgba(0,0,0,.12); }
		.pt-kpi b { display: block; font-size: 30px; line-height: 1.1; font-variant-numeric: tabular-nums; } .pt-kpi span { font-size: 12px; opacity: .92; } .pt-kpi-i { position: absolute; right: 12px; top: 8px; font-size: 34px; opacity: .3; }
		.pt-charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
		.pt-hb { display: grid; grid-template-columns: 110px 1fr 56px; gap: 8px; align-items: center; margin: 7px 0; font-size: 12.5px; }
		.pt-hb-t { display: flex; background: var(--control-bg); height: 16px; border-radius: 8px; overflow: hidden; } .pt-hb-t i { display: block; height: 100%; } .pt-hb-v { text-align: right; font-weight: 700; font-variant-numeric: tabular-nums; }
		.pt-leg { font-size: 11px; font-weight: 500; color: var(--text-muted); } .pt-leg i { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin: 0 3px 0 8px; }
		.pt-flows { display: flex; align-items: center; justify-content: space-between; gap: 4px; flex-wrap: wrap; }
		.pt-flow { flex: 1 1 90px; text-align: center; background: var(--control-bg); border-radius: 14px; padding: 12px 6px; } .pt-flow-i { font-size: 24px; } .pt-flow b { display: block; font-size: 22px; } .pt-flow span, .pt-flow em { display: block; font-size: 11px; color: var(--text-muted); font-style: normal; }
		@media (max-width: 1000px) { .pt-grid { grid-template-columns: 1fr; } .pt-hero { padding: 18px; } .pt-big { font-size: 24px; } }
		@media print { .layout-side-section, .page-head, .page-form { display: none; } .pt-tl { max-height: none; } .pt-hero, .pt-kpi { box-shadow: none; -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
		</style>`).appendTo(document.head);
	}
}
