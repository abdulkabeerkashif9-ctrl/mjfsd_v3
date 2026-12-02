// Sales Order Pipeline - KPI cards + column chart of Sales Orders per production stage; click a column to list its orders.
// Data: mjfsd_v3.loom_production.events.sales_order_pipeline.get_pipeline
const COLORS = ["#94a3b8", "#fbbf24", "#fb923c", "#c084fc", "#818cf8", "#60a5fa", "#22d3ee", "#2dd4bf", "#4ade80", "#16a34a"];
const SHORT = ["Not Started", "Yarn Procured", "Weaving Contract", "Sizing Planned", "Beam Received", "Towel Produced", "Sent to Dyeing", "Dyed Received", "Stitching & Finishing", "Delivered"];
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => root_element.querySelector(id);
let data = null;
let current = null;

const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));

function wrap(text, max) {
	const words = text.split(" "), lines = [];
	let line = "";
	words.forEach((w) => {
		if ((line + " " + w).trim().length > max && line) { lines.push(line); line = w; } else { line = (line + " " + w).trim(); }
	});
	if (line) lines.push(line);
	return lines;
}

function niceMax(n) {
	if (n <= 5) return 5;
	const p = Math.pow(10, Math.floor(Math.log10(n)));
	return Math.ceil(n / p) * p;
}

function kpis() {
	const today = frappe.datetime.get_today();
	const delivered = data.counts[9];
	const notStarted = data.counts[0];
	const inProd = data.total - delivered - notStarted;
	const late = data.orders.filter((o) => o.stage < 9 && o.delivery_date && o.delivery_date < today).length;
	const card = (n, label, cls) => `<div class="sop-kpi ${cls || ""}"><b>${n}</b><span>${label}</span></div>`;
	$("#sop-kpis").innerHTML =
		card(data.total, "Open Sales Orders") + card(notStarted, "Not started") + card(inProd, "In production") +
		card(late, "Past delivery date", late ? "warn" : "good");
}

function chart() {
	const host = $("#sop-chart");
	const W = 960, H = 330, left = 34, right = 8, top = 26, bottom = 62;
	const plotW = W - left - right, plotH = H - top - bottom;
	const max = niceMax(Math.max(1, ...data.counts));
	const n = data.stages.length, slot = plotW / n, bw = Math.min(54, slot * 0.62);
	let s = `<svg viewBox="0 0 ${W} ${H}" xmlns="${NS}" role="img" aria-label="Sales Orders per production stage">`;
	s += `<defs>${COLORS.map((c, i) => `<linearGradient id="g${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}"/><stop offset="1" stop-color="${c}" stop-opacity=".72"/></linearGradient>`).join("")}</defs>`;
	for (let t = 0; t <= 4; t++) {
		const v = (max / 4) * t, y = top + plotH - (v / max) * plotH;
		s += `<line class="grid" x1="${left}" x2="${W - right}" y1="${y}" y2="${y}"/><text class="axis" x="${left - 8}" y="${y + 4}" text-anchor="end">${Math.round(v)}</text>`;
	}
	data.counts.forEach((c, i) => {
		const cx = left + slot * i + slot / 2, h = (c / max) * plotH, y = top + plotH - h;
		const cls = current === i ? "on" : current !== null ? "dim" : "";
		s += `<g class="col ${cls}" data-i="${i}">`;
		s += `<rect class="hit" x="${left + slot * i}" y="${top}" width="${slot}" height="${plotH + bottom}"/>`;
		s += `<rect class="bar" x="${cx - bw / 2}" y="${c ? y : top + plotH - 2}" width="${bw}" height="${c ? h : 2}" rx="7" fill="url(#g${i})"/>`;
		s += `<text class="val" x="${cx}" y="${(c ? y : top + plotH) - 7}" text-anchor="middle">${c}</text>`;
		wrap(SHORT[i], 12).forEach((ln, k) => { s += `<text class="cat" x="${cx}" y="${top + plotH + 18 + k * 14}" text-anchor="middle">${esc(ln)}</text>`; });
		s += `</g>`;
	});
	s += `</svg>`;
	host.innerHTML = s;
	const tip = $("#sop-tip");
	host.querySelectorAll(".col").forEach((g) => {
		const i = parseInt(g.getAttribute("data-i"), 10);
		g.addEventListener("click", () => { current = current === i ? null : i; chart(); list(); });
		g.addEventListener("mousemove", (e) => {
			const box = root_element.querySelector(".sop").getBoundingClientRect();
			tip.hidden = false;
			tip.innerHTML = `<b>${esc(data.stages[i])}</b><br>${data.counts[i]} order${data.counts[i] === 1 ? "" : "s"} (${data.total ? Math.round((100 * data.counts[i]) / data.total) : 0}%)`;
			tip.style.left = Math.min(e.clientX - box.left + 14, box.width - 180) + "px";
			tip.style.top = e.clientY - box.top - 46 + "px";
		});
		g.addEventListener("mouseleave", () => { tip.hidden = true; });
	});
}

function list() {
	const box = $("#sop-list");
	if (current === null) { box.hidden = true; return; }
	const today = frappe.datetime.get_today();
	const rows = data.orders.filter((o) => o.stage === current);
	box.hidden = false;
	box.innerHTML = `<h4><span class="sop-dot" style="background:${COLORS[current]}"></span>${esc(data.stages[current])} - ${rows.length} order${rows.length === 1 ? "" : "s"}</h4>` +
		(rows.length
			? `<table class="sop-table"><thead><tr><th>Sales Order</th><th>Customer</th><th>Delivery Date</th><th class="num">Qty</th></tr></thead><tbody>` +
				rows.map((o) => {
					const late = o.delivery_date && o.delivery_date < today && current < 9;
					return `<tr><td><a href="/app/sales-order/${encodeURIComponent(o.name)}">${esc(o.name)}</a></td><td>${esc(o.customer)}</td>
						<td class="${late ? "sop-late" : ""}">${esc(o.delivery_date ? frappe.datetime.str_to_user(o.delivery_date) : "")}</td>
						<td class="num">${format_number(o.qty, null, 0)}</td></tr>`;
				}).join("") + `</tbody></table>`
			: `<div class="sop-sub">No Sales Orders in this stage.</div>`);
}

function load() {
	$("#sop-sub").textContent = "Loading…";
	frappe.call({
		method: "mjfsd_v3.loom_production.events.sales_order_pipeline.get_pipeline",
		callback: (r) => {
			data = r.message;
			$("#sop-sub").textContent = "Open Sales Orders by the furthest production stage reached - click a column to see its orders";
			kpis(); chart(); list();
		},
		error: () => { $("#sop-sub").textContent = "Could not load the pipeline."; }
	});
}

$("#sop-refresh").addEventListener("click", load);
load();
