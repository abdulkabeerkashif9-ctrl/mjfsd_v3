// Sales Order Pipeline - donut + bar chart of Sales Orders per production stage; click a stage to list its orders.
// Data: mjfsd_v3.loom_production.events.sales_order_pipeline.get_pipeline
const COLORS = ["#9ca3af", "#f59e0b", "#f97316", "#a855f7", "#6366f1", "#3b82f6", "#06b6d4", "#14b8a6", "#22c55e", "#15803d"];
const $ = (id) => root_element.querySelector(id);
let data = null;
let current = null;

function esc(v) {
	return frappe.utils.escape_html(v == null ? "" : String(v));
}

function donut() {
	const svg = $("#sop-donut");
	const total = data.total || 1;
	const r = 46, c = 2 * Math.PI * r;
	let offset = 0;
	let html = `<circle cx="60" cy="60" r="${r}" fill="none" stroke="#e5e7eb" stroke-width="16"></circle>`;
	data.counts.forEach((n, i) => {
		if (!n) return;
		const len = (n / total) * c;
		html += `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${COLORS[i]}" stroke-width="16"
			stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}"><title>${esc(data.stages[i])}: ${n}</title></circle>`;
		offset += len;
	});
	svg.innerHTML = html;
	$("#sop-total").textContent = data.total;
}

function bars() {
	const max = Math.max(1, ...data.counts);
	$("#sop-bars").innerHTML = data.stages
		.map((name, i) => {
			const n = data.counts[i];
			const pct = data.total ? Math.round((100 * n) / data.total) : 0;
			return `<div class="sop-row ${current === i ? "on" : ""}" data-i="${i}" title="${esc(name)}">
				<div class="sop-name">${esc(name)}</div>
				<div class="sop-track"><div class="sop-fill" style="width:${(100 * n) / max}%;background:${COLORS[i]}"></div></div>
				<div class="sop-num">${n} <small>${pct}%</small></div></div>`;
		})
		.join("");
	root_element.querySelectorAll(".sop-row").forEach((row) => {
		row.addEventListener("click", () => {
			const i = parseInt(row.getAttribute("data-i"), 10);
			current = current === i ? null : i;
			bars();
			list();
		});
	});
}

function list() {
	const box = $("#sop-list");
	if (current === null) {
		box.hidden = true;
		return;
	}
	const today = frappe.datetime.get_today();
	const rows = data.orders.filter((o) => o.stage === current);
	box.hidden = false;
	box.innerHTML = `<h4>${esc(data.stages[current])} - ${rows.length} order${rows.length === 1 ? "" : "s"}</h4>` +
		(rows.length
			? `<table class="sop-table"><thead><tr><th>Sales Order</th><th>Customer</th><th>Delivery Date</th><th class="num">Qty</th></tr></thead><tbody>` +
				rows
					.map((o) => {
						const late = o.delivery_date && o.delivery_date < today && current < 9;
						return `<tr><td><a href="/app/sales-order/${encodeURIComponent(o.name)}">${esc(o.name)}</a></td>
							<td>${esc(o.customer)}</td>
							<td class="${late ? "sop-late" : ""}">${esc(o.delivery_date ? frappe.datetime.str_to_user(o.delivery_date) : "")}</td>
							<td class="num">${format_number(o.qty, null, 0)}</td></tr>`;
					})
					.join("") +
				`</tbody></table>`
			: `<div class="sop-sub">No Sales Orders in this stage.</div>`);
}

function load() {
	$("#sop-sub").textContent = "Loading…";
	frappe.call({
		method: "mjfsd_v3.loom_production.events.sales_order_pipeline.get_pipeline",
		callback: (r) => {
			data = r.message;
			$("#sop-sub").textContent = `${data.total} open Sales Orders by the furthest stage reached (red dates = past delivery date)`;
			donut();
			bars();
			list();
		},
		error: () => {
			$("#sop-sub").textContent = "Could not load the pipeline.";
		}
	});
}

$("#sop-refresh").addEventListener("click", load);
load();
