// Operations Hub - single-frame directory of doctypes, reports and pages (no page scroll). Data: ...events.hub.get_hub
const $ = (id) => root_element.querySelector(id);
const FAV_KEY = "operations_hub_favs";
const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const PAGE_GRAD = ["linear-gradient(120deg,#4338ca,#2563eb)", "linear-gradient(120deg,#0f766e,#22c55e)", "linear-gradient(120deg,#be185d,#f97316)", "linear-gradient(120deg,#7c3aed,#06b6d4)"];
const PAGE_ICON = { "production-tracker": "🧭", "sales-order-ta": "🗓️" };
const ROW_H = 26;

let data = null, q = "", cards = [];
let favs = [];
try { favs = JSON.parse(localStorage.getItem(FAV_KEY) || "[]"); } catch (e) { favs = []; }
const saveFavs = () => { try { localStorage.setItem(FAV_KEY, JSON.stringify(favs)); } catch (e) { /* ignore */ } };
const isFav = (k) => favs.includes(k);
const match = (...p) => !q || p.some((x) => String(x || "").toLowerCase().includes(q));
const fmt = (n) => format_number(n, null, 0);
function hit(text) {
	const i = q ? String(text).toLowerCase().indexOf(q) : -1;
	return i < 0 ? esc(text) : esc(text.slice(0, i)) + "<mark>" + esc(text.slice(i, i + q.length)) + "</mark>" + esc(text.slice(i + q.length));
}

function dtRow(t, key) {
	return `<a class="oh-row" href="/app/${t.slug}" title="${esc(t.desc)}">${isFav(key) ? `<span class="oh-star">★</span>` : ""}<span class="nm">${hit(t.name)}</span>
		${t.single ? `<span class="oh-set">settings</span>` : `${t.draft ? `<span class="oh-n d">${fmt(t.draft)} draft</span>` : ""}<span class="oh-n">${t.total != null ? fmt(t.total) : ""}</span>`}
		<span class="oh-act">${t.single ? "" : `<button class="new" data-dt="${esc(t.name)}" title="New" type="button">+</button>`}<button class="fav ${isFav(key) ? "on" : ""}" data-key="${esc(key)}" title="Favourite" type="button">★</button></span></a>`;
}
function repRow(r) {
	const key = "rp:" + r.name;
	return `<a class="oh-row" href="${esc(r.url)}" title="${esc(r.type + (r.ref ? " · " + r.ref : ""))}">${isFav(key) ? `<span class="oh-star">★</span>` : ""}<span class="nm">${hit(r.name)}</span><span class="oh-n">${esc(r.ref || "")}</span>
		<span class="oh-act"><button class="fav ${isFav(key) ? "on" : ""}" data-key="${esc(key)}" title="Favourite" type="button">★</button></span></a>`;
}

function build() {
	cards = [];
	const fav = [];
	data.groups.forEach((g) => g.tiles.forEach((t) => { if (isFav("dt:" + t.name)) fav.push(dtRow(t, "dt:" + t.name)); }));
	data.reports.forEach((r) => { if (isFav("rp:" + r.name)) fav.push(repRow(r)); });
	if (fav.length && !q) cards.push({ title: "Favourites", icon: "⭐", color: "#f59e0b", rows: fav });
	data.groups.forEach((g) => {
		const rows = g.tiles.filter((t) => match(t.name, t.desc, g.title)).map((t) => dtRow(t, "dt:" + t.name));
		if (rows.length) cards.push({ title: g.title.replace(/ \(.*\)/, ""), icon: g.icon, color: g.color, rows });
	});
	const reps = data.reports.filter((r) => match(r.name, r.ref, r.type)).map(repRow);
	if (reps.length) cards.push({ title: "Reports", icon: "📊", color: "#0ea5e9", rows: reps });
	const bl = data.blocks.filter((b) => match(b)).map((b) => `<div class="oh-row" title="Custom HTML Block"><span class="nm">🧩 ${hit(b)}</span></div>`);
	if (bl.length && !q) cards.push({ title: "Workspace blocks", icon: "🧩", color: "#8b5cf6", rows: bl });
}

function layout() {
	const n = Math.max(1, cards.length), w = root_element.querySelector(".oh").clientWidth;
	const cols = w < 800 ? 2 : w < 1200 ? 3 : 4;
	const grid = $("#oh-grid");
	grid.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
	grid.style.gridTemplateRows = `repeat(${Math.ceil(n / cols)}, minmax(0, 1fr))`;
}

function fit() {
	root_element.querySelectorAll(".oh-card").forEach((card, i) => {
		const body = card.querySelector(".oh-cb"), rows = [...body.children].filter((x) => !x.classList.contains("oh-more"));
		rows.forEach((r) => (r.hidden = false));
		const old = body.querySelector(".oh-more"); if (old) old.remove();
		const room = Math.floor(body.clientHeight / ROW_H);
		if (rows.length > room) {
			const keep = Math.max(1, room - 1);
			rows.forEach((r, k) => { r.hidden = k >= keep; });
			const m = document.createElement("div");
			m.className = "oh-more"; m.textContent = `+${rows.length - keep} more…`;
			m.addEventListener("click", () => openAll(i));
			body.appendChild(m);
		}
	});
}

function openAll(i) {
	const c = cards[i];
	$("#oh-over-t").textContent = `${c.icon} ${c.title} (${c.rows.length})`;
	$("#oh-over-b").innerHTML = c.rows.join("");
	$("#oh-over").hidden = false;
	wire($("#oh-over"));
}

function wire(scope) {
	scope.querySelectorAll(".oh-act .new").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); frappe.new_doc(b.getAttribute("data-dt")); }));
	scope.querySelectorAll(".oh-act .fav").forEach((b) => b.addEventListener("click", (e) => {
		e.preventDefault(); e.stopPropagation();
		const k = b.getAttribute("data-key"); favs = isFav(k) ? favs.filter((x) => x !== k) : favs.concat(k); saveFavs(); $("#oh-over").hidden = true; render();
	}));
}

function render() {
	if (!data) return;
	$("#oh-pages").innerHTML = data.pages.filter((p) => match(p.name, p.desc)).map((p, i) =>
		`<a class="oh-page" style="background:${PAGE_GRAD[i % 4]}" href="/app/${esc(p.route)}" title="${esc(p.desc)}"><i>${PAGE_ICON[p.route] || "📄"}</i>${esc(p.name)}</a>`).join("");
	build();
	const grid = $("#oh-grid");
	grid.innerHTML = cards.length ? cards.map((c) => `<div class="oh-card"><div class="oh-ch"><i style="background:${c.color}22">${c.icon}</i>${esc(c.title)}<small>${c.rows.length}</small></div><div class="oh-cb" style="border-top:2px solid ${c.color}33">${c.rows.join("")}</div></div>`).join("")
		: `<div class="oh-empty">Nothing matches “${esc(q)}”.</div>`;
	wire(grid);
	layout();
	fit();
}

function load() {
	$("#oh-sub").textContent = "Loading…";
	frappe.call({
		method: "mjfsd_v3.loom_production.events.hub.get_hub",
		callback: (r) => { data = r.message; $("#oh-sub").textContent = `${data.groups.reduce((s, g) => s + g.tiles.length, 0)} doctypes · ${data.reports.length} reports · ${data.pages.length} pages`; render(); },
		error: () => { $("#oh-sub").textContent = "Could not load the hub."; }
	});
}

$("#oh-q").addEventListener("input", (e) => { q = e.target.value.trim().toLowerCase(); render(); });
$("#oh-q").addEventListener("keydown", (e) => {
	if (e.key === "Enter") { const f = root_element.querySelector(".oh-row[href], .oh-page"); if (f) f.click(); }
	if (e.key === "Escape") { e.target.value = ""; q = ""; $("#oh-over").hidden = true; render(); }
});
$("#oh-refresh").addEventListener("click", load);
$("#oh-over-x").addEventListener("click", () => { $("#oh-over").hidden = true; });
$("#oh-over").addEventListener("click", (e) => { if (e.target.id === "oh-over") $("#oh-over").hidden = true; });
window.addEventListener("resize", () => { if (data) { layout(); fit(); } });
document.addEventListener("keydown", (e) => {
	if (e.key === "/" && !/input|textarea|select/i.test(e.target.tagName || "") && !e.target.isContentEditable && $("#oh-q")) { e.preventDefault(); $("#oh-q").focus(); }
});
load();
