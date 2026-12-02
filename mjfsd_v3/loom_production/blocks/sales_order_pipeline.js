// Sales Order Calendar - month calendar of Sales Orders (by delivery or order date), every order coloured by the production stage
// it has reached; a column chart of the same data is one click away. Data: mjfsd_v3...sales_order_pipeline.get_pipeline
const COLORS = ["#cbd5e1", "#fcd34d", "#fdba74", "#d8b4fe", "#a5b4fc", "#93c5fd", "#67e8f9", "#5eead4", "#86efac", "#4ade80"];
const SOLID = ["#94a3b8", "#fbbf24", "#fb923c", "#c084fc", "#818cf8", "#60a5fa", "#22d3ee", "#2dd4bf", "#4ade80", "#16a34a"];
const SHORT = ["Not Started", "Yarn Procured", "Weaving Contract", "Sizing Planned", "Beam Received", "Towel Produced", "Sent to Dyeing", "Dyed Received", "Stitching & Finishing", "Delivered"];
const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => root_element.querySelector(id);
const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const pad = (n) => String(n).padStart(2, "0");
const iso = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;

let data = null;
let basis = "delivery_date";
let view = "calendar";
let year, month;            // month shown (0-based)
let selDay = null;          // 'YYYY-MM-DD' selected in the calendar
let stageSel = null;        // stage selected in the chart view
let hidden = new Set();     // stages switched off in the legend

function dateOf(o) { return o[basis] || ""; }
function shown() { return data.orders.filter((o) => !hidden.has(o.stage)); }

function kpis() {
	const today = frappe.datetime.get_today();
	const delivered = data.counts[9], notStarted = data.counts[0];
	const late = data.orders.filter((o) => o.stage < 9 && o.delivery_date && o.delivery_date < today).length;
	const card = (n, label, cls) => `<div class="sop-kpi ${cls || ""}"><b>${n}</b><span>${label}</span></div>`;
	$("#sop-kpis").innerHTML = card(data.total, "Open Sales Orders") + card(notStarted, "Not started") +
		card(data.total - delivered - notStarted, "In production") + card(late, "Past delivery date", late ? "warn" : "good");
}

function legend() {
	$("#sop-legend").innerHTML = data.stages.map((name, i) =>
		`<span class="sop-pill ${hidden.has(i) ? "off" : ""}" data-i="${i}" title="Click to show / hide"><i style="background:${SOLID[i]}"></i>${esc(SHORT[i])} <em>${data.counts[i]}</em></span>`).join("");
	root_element.querySelectorAll(".sop-pill").forEach((p) => p.addEventListener("click", () => {
		const i = parseInt(p.getAttribute("data-i"), 10);
		hidden.has(i) ? hidden.delete(i) : hidden.add(i);
		legend(); render();
	}));
}

function calendar() {
	const today = frappe.datetime.get_today();
	$("#sop-month").textContent = `${MONTHS[month]} ${year}`;
	const byDay = {};
	shown().forEach((o) => { const d = dateOf(o); if (d) (byDay[d] = byDay[d] || []).push(o); });
	const first = new Date(year, month, 1);
	const lead = (first.getDay() + 6) % 7;                // Monday first
	const days = new Date(year, month + 1, 0).getDate();
	const cells = Math.ceil((lead + days) / 7) * 7;
	let html = DOW.map((d) => `<div class="sop-dow">${d}</div>`).join("");
	for (let c = 0; c < cells; c++) {
		const dt = new Date(year, month, 1 - lead + c);
		const key = iso(dt.getFullYear(), dt.getMonth(), dt.getDate());
		const list = byDay[key] || [];
		const cls = ["sop-day", dt.getMonth() !== month ? "out" : "", key === today ? "today" : "", key === selDay ? "sel" : ""].join(" ");
		html += `<div class="${cls}" data-d="${key}"><div class="sop-dnum"><span>${dt.getDate()}</span>${list.length ? `<small>${list.length}</small>` : ""}</div>`;
		list.slice(0, 3).forEach((o) => {
			const late = o.stage < 9 && o.delivery_date && o.delivery_date < today;
			html += `<div class="sop-chip ${late ? "late" : ""}" style="background:${COLORS[o.stage]}33;border-left-color:${SOLID[o.stage]}" data-tip="${esc(o.name)}|${esc(o.customer)}|${esc(o.stage_name)}">` +
				`<b>${esc(o.customer)}</b><span>${esc(o.name.split("-").pop())}</span></div>`;
		});
		if (list.length > 3) html += `<div class="sop-more">+${list.length - 3} more</div>`;
		html += `</div>`;
	}
	const grid = $("#sop-grid");
	grid.innerHTML = html;
	const tip = $("#sop-tip");
	grid.querySelectorAll(".sop-day").forEach((cell) => cell.addEventListener("click", () => {
		selDay = selDay === cell.getAttribute("data-d") ? null : cell.getAttribute("data-d");
		calendar(); list();
	}));
	grid.querySelectorAll(".sop-chip").forEach((chip) => {
		chip.addEventListener("mousemove", (e) => {
			const [n, c, s] = chip.getAttribute("data-tip").split("|");
			const box = root_element.querySelector(".sop").getBoundingClientRect();
			tip.hidden = false; tip.innerHTML = `<b>${n}</b><br>${c}<br>${s}`;
			tip.style.left = Math.min(e.clientX - box.left + 12, box.width - 200) + "px"; tip.style.top = e.clientY - box.top + 14 + "px";
		});
		chip.addEventListener("mouseleave", () => { tip.hidden = true; });
	});
	const inMonth = shown().filter((o) => (dateOf(o) || "").startsWith(`${year}-${pad(month + 1)}`)).length;
	$("#sop-sub").textContent = `${inMonth} order${inMonth === 1 ? "" : "s"} in ${MONTHS[month]} by ${basis === "delivery_date" ? "delivery" : "order"} date - colour = production stage reached, red outline = past delivery date`;
}

function niceMax(n) { if (n <= 5) return 5; const p = Math.pow(10, Math.floor(Math.log10(n))); return Math.ceil(n / p) * p; }
function wrap(text, max) {
	const lines = []; let line = "";
	text.split(" ").forEach((w) => { if ((line + " " + w).trim().length > max && line) { lines.push(line); line = w; } else { line = (line + " " + w).trim(); } });
	if (line) lines.push(line); return lines;
}

function chart() {
	const counts = data.stages.map((_, i) => (hidden.has(i) ? 0 : data.counts[i]));
	const W = 960, H = 320, left = 34, right = 8, top = 26, bottom = 62, plotW = W - left - right, plotH = H - top - bottom;
	const max = niceMax(Math.max(1, ...counts)), n = data.stages.length, slot = plotW / n, bw = Math.min(54, slot * 0.62);
	let s = `<svg viewBox="0 0 ${W} ${H}" xmlns="${NS}">`;
	for (let t = 0; t <= 4; t++) { const v = (max / 4) * t, y = top + plotH - (v / max) * plotH; s += `<line class="grid" x1="${left}" x2="${W - right}" y1="${y}" y2="${y}"/><text class="axis" x="${left - 8}" y="${y + 4}" text-anchor="end">${Math.round(v)}</text>`; }
	counts.forEach((c, i) => {
		const cx = left + slot * i + slot / 2, h = (c / max) * plotH, y = top + plotH - h, cls = stageSel === i ? "on" : stageSel !== null ? "dim" : "";
		s += `<g class="col ${cls}" data-i="${i}"><rect class="hit" x="${left + slot * i}" y="${top}" width="${slot}" height="${plotH + bottom}"/>` +
			`<rect class="bar" x="${cx - bw / 2}" y="${c ? y : top + plotH - 2}" width="${bw}" height="${c ? h : 2}" rx="7" fill="${SOLID[i]}"/>` +
			`<text class="val" x="${cx}" y="${(c ? y : top + plotH) - 7}" text-anchor="middle">${c}</text>`;
		wrap(SHORT[i], 12).forEach((ln, k) => { s += `<text class="cat" x="${cx}" y="${top + plotH + 18 + k * 14}" text-anchor="middle">${esc(ln)}</text>`; });
		s += `</g>`;
	});
	$("#sop-chart").innerHTML = s + `</svg>`;
	root_element.querySelectorAll("#sop-chart .col").forEach((g) => g.addEventListener("click", () => {
		const i = parseInt(g.getAttribute("data-i"), 10); stageSel = stageSel === i ? null : i; chart(); list();
	}));
	$("#sop-sub").textContent = "Open Sales Orders by the furthest production stage reached - click a column to see its orders";
}

function table(rows) {
	const today = frappe.datetime.get_today();
	return `<table class="sop-table"><thead><tr><th>Sales Order</th><th>Customer</th><th>Stage</th><th>Delivery Date</th><th class="num">Qty</th></tr></thead><tbody>` +
		rows.map((o) => {
			const late = o.delivery_date && o.delivery_date < today && o.stage < 9;
			return `<tr><td><a href="/app/sales-order/${encodeURIComponent(o.name)}">${esc(o.name)}</a></td><td>${esc(o.customer)}</td>
				<td><span class="sop-badge" style="background:${COLORS[o.stage]}">${esc(o.stage_name)}</span></td>
				<td class="${late ? "sop-late" : ""}">${esc(o.delivery_date ? frappe.datetime.str_to_user(o.delivery_date) : "")}</td>
				<td class="num">${format_number(o.qty, null, 0)}</td></tr>`;
		}).join("") + `</tbody></table>`;
}

function list() {
	const box = $("#sop-list");
	let rows = null, title = "";
	if (view === "calendar" && selDay) { rows = shown().filter((o) => dateOf(o) === selDay); title = frappe.datetime.str_to_user(selDay); }
	if (view === "chart" && stageSel !== null) { rows = data.orders.filter((o) => o.stage === stageSel); title = data.stages[stageSel]; }
	if (!rows) { box.hidden = true; return; }
	box.hidden = false;
	box.innerHTML = `<h4>${esc(title)} - ${rows.length} order${rows.length === 1 ? "" : "s"}</h4>` + (rows.length ? table(rows) : `<div class="sop-sub">No Sales Orders.</div>`);
}

function render() {
	$("#sop-calendar").hidden = view !== "calendar";
	$("#sop-chart").hidden = view !== "chart";
	$("#sop-basis").hidden = view !== "calendar";
	view === "calendar" ? calendar() : chart();
	list();
}

function load() {
	$("#sop-sub").textContent = "Loading…";
	frappe.call({
		method: "mjfsd_v3.loom_production.events.sales_order_pipeline.get_pipeline",
		callback: (r) => { data = r.message; kpis(); legend(); render(); },
		error: () => { $("#sop-sub").textContent = "Could not load the Sales Orders."; }
	});
}

const t = new Date(); year = t.getFullYear(); month = t.getMonth();
$("#sop-refresh").addEventListener("click", load);
$("#sop-prev").addEventListener("click", () => { month--; if (month < 0) { month = 11; year--; } selDay = null; render(); });
$("#sop-next").addEventListener("click", () => { month++; if (month > 11) { month = 0; year++; } selDay = null; render(); });
$("#sop-today").addEventListener("click", () => { const n = new Date(); year = n.getFullYear(); month = n.getMonth(); selDay = null; render(); });
root_element.querySelectorAll("#sop-basis button").forEach((b) => b.addEventListener("click", () => {
	basis = b.getAttribute("data-b"); selDay = null;
	root_element.querySelectorAll("#sop-basis button").forEach((x) => x.classList.toggle("on", x === b)); render();
}));
root_element.querySelectorAll("#sop-view button").forEach((b) => b.addEventListener("click", () => {
	view = b.getAttribute("data-v");
	root_element.querySelectorAll("#sop-view button").forEach((x) => x.classList.toggle("on", x === b));
	render();
}));
load();
