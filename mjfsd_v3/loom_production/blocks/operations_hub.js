// Operations Hub - searchable directory of doctypes, reports and pages. Data: mjfsd_v3.loom_production.events.hub.get_hub
const $ = (id) => root_element.querySelector(id);
const FAV_KEY = "operations_hub_favs";
const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const PAGE_COLORS = ["linear-gradient(120deg,#4338ca,#2563eb)", "linear-gradient(120deg,#0f766e,#22c55e)", "linear-gradient(120deg,#be185d,#f97316)", "linear-gradient(120deg,#7c3aed,#06b6d4)"];
const PAGE_ICONS = { "production-tracker": "🧭", "sales-order-ta": "🗓️" };

let data = null, tab = "all", q = "";
let favs = [];
try { favs = JSON.parse(localStorage.getItem(FAV_KEY) || "[]"); } catch (e) { favs = []; }
const saveFavs = () => { try { localStorage.setItem(FAV_KEY, JSON.stringify(favs)); } catch (e) { /* ignore */ } };
const isFav = (k) => favs.includes(k);

function hit(text) {
	if (!q) return esc(text);
	const i = String(text).toLowerCase().indexOf(q);
	if (i < 0) return esc(text);
	return esc(text.slice(0, i)) + "<mark>" + esc(text.slice(i, i + q.length)) + "</mark>" + esc(text.slice(i + q.length));
}
const match = (...parts) => !q || parts.some((p) => String(p || "").toLowerCase().includes(q));
const fmt = (n) => (n == null ? "" : format_number(n, null, 0));

function tile(t, color) {
	const key = "dt:" + t.name;
	return `<a class="oh-tile" style="border-left-color:${color}" href="/app/${t.slug}" data-key="${esc(key)}">
		<div class="oh-act">${t.single ? "" : `<button class="new" data-dt="${esc(t.name)}" title="New ${esc(t.name)}" type="button">+</button>`}<button class="fav ${isFav(key) ? "on" : ""}" data-key="${esc(key)}" title="Favourite" type="button">★</button></div>
		<div class="oh-tn">${hit(t.name)}</div>
		<div class="oh-td">${hit(t.desc || "")}</div>
		<div class="oh-tb">${t.total != null ? `<span class="oh-badge">${fmt(t.total)} records</span>` : ""}${t.draft ? `<span class="oh-badge draft">${fmt(t.draft)} draft</span>` : ""}${t.single ? `<span class="oh-badge set">settings</span>` : ""}</div></a>`;
}

function render() {
	if (!data) return;
	const showDt = ["all", "doctypes", "favs"].includes(tab), showRep = ["all", "reports", "favs"].includes(tab), showPg = ["all", "pages", "favs"].includes(tab);
	const onlyFav = tab === "favs";

	// pages strip
	const pages = data.pages.filter((p) => showPg && match(p.name, p.desc) && (!onlyFav || isFav("pg:" + p.route)));
	$("#oh-pages").innerHTML = pages.length ? `<div class="oh-pages">${pages.map((p, i) =>
		`<a class="oh-page" style="background:${PAGE_COLORS[i % 4]}" href="/app/${esc(p.route)}"><i>${PAGE_ICONS[p.route] || "📄"}</i><div><b>${hit(p.name)}</b><span>${hit(p.desc)}</span></div></a>`).join("")}</div>` : "";

	let html = "", shown = 0;
	if (showDt) {
		data.groups.forEach((g) => {
			const tiles = g.tiles.filter((t) => match(t.name, t.desc, g.title) && (!onlyFav || isFav("dt:" + t.name)));
			if (!tiles.length) return;
			shown += tiles.length;
			html += `<div class="oh-group"><div class="oh-gh"><i style="background:${g.color}22">${g.icon}</i>${esc(g.title)} <small>${tiles.length}</small></div><div class="oh-grid">${tiles.map((t) => tile(t, g.color)).join("")}</div></div>`;
		});
	}
	if (showRep) {
		const reps = data.reports.filter((r) => match(r.name, r.ref, r.desc, r.type) && (!onlyFav || isFav("rp:" + r.name)));
		if (reps.length) {
			shown += reps.length;
			html += `<div class="oh-group"><div class="oh-gh"><i style="background:#0ea5e922">📊</i>Reports <small>${reps.length}</small></div><div class="oh-reports">${reps.map((r) =>
				`<a class="oh-rep" href="${esc(r.url)}"><i>${r.custom_app ? "📈" : "📉"}</i><div><b>${hit(r.name)}</b><span>${esc(r.type)}${r.ref ? " · " + hit(r.ref) : ""}</span></div></a>`).join("")}</div></div>`;
		}
	}
	if (tab === "all" && data.blocks.length) {
		const bl = data.blocks.filter((b) => match(b));
		if (bl.length) html += `<div class="oh-group"><div class="oh-gh"><i style="background:#8b5cf622">🧩</i>Workspace blocks <small>${bl.length}</small></div><div class="oh-reports">${bl.map((b) => `<div class="oh-rep"><i>🧩</i><div><b>${hit(b)}</b><span>Custom HTML Block - add it to a workspace (Edit > Add > Custom Block)</span></div></div>`).join("")}</div></div>`;
	}
	$("#oh-body").innerHTML = html || (pages.length ? "" : `<div class="oh-empty">${q ? "Nothing matches “" + esc(q) + "”." : onlyFav ? "No favourites yet - click ★ on a tile." : "Nothing to show."}</div>`);

	root_element.querySelectorAll(".oh-act .new").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); frappe.new_doc(b.getAttribute("data-dt")); }));
	root_element.querySelectorAll(".oh-act .fav").forEach((b) => b.addEventListener("click", (e) => {
		e.preventDefault(); e.stopPropagation();
		const k = b.getAttribute("data-key"); favs = isFav(k) ? favs.filter((x) => x !== k) : favs.concat(k); saveFavs(); render();
	}));
}

function summary() {
	const n = data.groups.reduce((s, g) => s + g.tiles.length, 0);
	$("#oh-sub").textContent = `${n} doctypes · ${data.reports.length} reports · ${data.pages.length} pages you can open`;
}

function load() {
	$("#oh-sub").textContent = "Loading…";
	frappe.call({ method: "mjfsd_v3.loom_production.events.hub.get_hub", callback: (r) => { data = r.message; summary(); render(); }, error: () => { $("#oh-sub").textContent = "Could not load the hub."; } });
}

$("#oh-q").addEventListener("input", (e) => { q = e.target.value.trim().toLowerCase(); render(); });
$("#oh-q").addEventListener("keydown", (e) => {
	if (e.key === "Enter") { const first = root_element.querySelector(".oh-tile, .oh-rep[href], .oh-page"); if (first) first.click(); }
	if (e.key === "Escape") { e.target.value = ""; q = ""; render(); }
});
root_element.querySelectorAll("#oh-tabs button[data-t]").forEach((b) => b.addEventListener("click", () => {
	tab = b.getAttribute("data-t");
	root_element.querySelectorAll("#oh-tabs button[data-t]").forEach((x) => x.classList.toggle("on", x === b)); render();
}));
$("#oh-refresh").addEventListener("click", load);
document.addEventListener("keydown", (e) => {
	if (e.key === "/" && !/input|textarea|select/i.test((e.target.tagName || "")) && !e.target.isContentEditable && $("#oh-q")) { e.preventDefault(); $("#oh-q").focus(); }
});
load();
