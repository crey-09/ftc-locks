// FTC Locks: static site reading data/*.json written by the fetcher.
"use strict";

const STATUS = {
  advanced: "Advanced", locked: "Locked", contention: "In contention",
  eliminated: "Eliminated", already_advanced: "Already advanced", not_eligible: "Not eligible",
  in_play: "Still eligible", out_of_chances: "Out of chances",
};
const STALE_MS = 15 * 60 * 1000;
const REFRESH_MS = 60 * 1000;

const app = document.getElementById("app");
const banner = document.getElementById("banner");
const updatedEl = document.getElementById("updated");
let timer = null;
let meta = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pill = (s) => s ? `<span class="pill s-${esc(s)}">${esc(STATUS[s] || s)}</span>` : "";
const num = (v) => (v === null || v === undefined ? "–" : esc(v));
const pct = (p) => p === null || p === undefined ? "–"
  : `<span class="bar" title="${Math.round(p * 100)}% of lock"><i style="--p:${Math.min(100, p * 100)}%"></i>${Math.round(p * 100)}%</span>`;
const chance = (p) => p === null || p === undefined ? "–"
  : `<span class="chance" title="Model estimate, not a guarantee">${p >= 0.995 && p < 1 ? ">99" : p > 0 && p < 0.005 ? "<1" : Math.round(p * 100)}%</span>`;
const teamLink = (n, name) => `<a href="#/team/${esc(n)}">${esc(n)}</a>${name ? `<small>${esc(name)}</small>` : ""}`;
const fmtTime = (iso) => iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
const fmtDate = (d) => d ? new Date(d + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" }) : "";

async function getJSON(path) {
  const res = await fetch(`data/${path}?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} loading ${path}`);
  return res.json();
}

function showUpdated(iso) {
  updatedEl.textContent = iso ? `Last updated ${fmtTime(iso)}` : "";
  const live = meta && meta.live_events && meta.live_events.length;
  const msgs = [];
  if (meta && meta.demo) msgs.push("Demo data: made-up teams and events.");
  if (live && iso && Date.now() - new Date(iso).getTime() > STALE_MS) {
    msgs.push("Data is more than 15 minutes old during a live event. Check FTC-Events.");
  }
  banner.hidden = !msgs.length;
  banner.textContent = msgs.join(" ");
}

function table(cols, rows) {
  const head = cols.map((c) => `<th class="${c.l ? "l" : ""}" scope="col">${esc(c.h)}</th>`).join("");
  const body = rows.map((r) => `<tr>${cols.map((c) =>
    `<td class="${c.cls || ""}${c.l ? " l" : ""}">${c.f(r)}</td>`).join("")}</tr>`).join("");
  return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

// ---------- pages ----------

async function home() {
  const live = (meta.live_events || []).map((e) =>
    `<a class="card" href="#/event/${esc(e.season)}/${esc(e.code)}"><span class="live">Live</span><b>${esc(e.name)}</b><span class="muted">${esc(e.code)}</span></a>`).join("");
  const regions = (meta.regions || []).map((r) =>
    `<a class="card" href="#/region/${esc(r.code)}"><b>${esc(r.name)}</b><span class="muted">Region ${esc(r.code)}</span></a>`).join("");
  app.innerHTML = `
    <h1>FTC Locks</h1>
    <p class="sub">Which teams are mathematically guaranteed to advance from an FTC event, and how many spots are really left.</p>
    ${live ? `<h2>Live now</h2><div class="cards">${live}</div>` : ""}
    <h2>Regions</h2><div class="cards">${regions}</div>`;
  document.title = "FTC Locks";
  showUpdated(meta.updated);
}

async function region(code) {
  const d = await getJSON(`region/${code}.json`);
  const s = d.summary;
  const evRows = d.events.map((e) => ({ ...e }));
  app.innerHTML = `
    <h1>${esc(d.name)}</h1>
    <p class="sub">${esc(d.season)} season · advancement to the Regional Championship</p>
    <div class="stats">
      <div class="stat"><b>${num(s.spots_total)}</b><span>Spots this season</span></div>
      <div class="stat"><b>${num(s.spots_filled)}</b><span>Spots filled</span></div>
      <div class="stat"><b>${s.spots_left_est > s.spots_left ? "~" + esc(s.spots_left_est) : num(s.spots_left)}</b><span>Spots left${s.spots_left_est > s.spots_left ? " (some estimated)" : ""}</span></div>
      <div class="stat"><b>${num(s.in_play)}</b><span>Eligible teams not yet advanced</span></div>
      <div class="stat"><b>${num(s.out_of_chances)}</b><span>Out of chances</span></div>
    </div>
    ${s.missing_n.length ? `<p class="muted">Spots not posted yet for ${s.missing_n.map(esc).join(", ")}.</p>` : ""}
    <h2>Events</h2>
    ${table([
      { h: "Date", l: 1, f: (e) => esc(fmtDate(e.date)) },
      { h: "Event", l: 1, f: (e) => (e.status === "upcoming" ? esc(e.name)
          : `<a href="#/event/${esc(d.season)}/${esc(e.code)}">${esc(e.name)}</a>`)
          + (e.status === "live" ? ' <span class="live">Live</span>' : "") },
      { h: "Spots", f: (e) => e.n_spots != null ? num(e.n_spots)
          : e.n_est != null ? `<span class="muted" title="Estimated: not posted yet">~${esc(e.n_est)}</span>` : "–" },
      { h: "Registered", f: (e) => num(e.registered) },
      { h: "Contenders", f: (e) => num(e.contenders) },
      { h: "Already adv.", f: (e) => num(e.already_advanced) },
      { h: "Spots / contender", f: (e) => e.spots_per_contender == null ? "–" : e.spots_per_contender.toFixed(2) },
      { h: "Advanced", f: (e) => e.status === "done" ? num(e.advanced) : "–" },
    ], evRows)}
    <h2>Teams</h2>
    <p class="explain"><b>Chance to make State</b> plays out every remaining qualifier in date order, thousands of times, with each team's strength estimated from its results so far. It's a model estimate, not a guarantee, and it is least reliable for the very highest chances. <a href="https://github.com/crey-09/ftc-locks/blob/main/docs/calibration.md#season-level-check-chance-to-make-the-regional-championship">How accurate it was last season</a>.</p>
    ${table([
      { h: "Team", l: 1, cls: "team", f: (t) => teamLink(t.number, t.name) },
      { h: "Chance to make State", f: (t) => chance(t.chance) },
      { h: "Status", l: 1, f: (t) => pill(t.status) },
      { h: "Events used", f: (t) => `${num(t.events_used)} / 3` },
      { h: "Advanced from", l: 1, f: (t) => esc(t.advanced_from || "–") },
      { h: "Remaining eligible", l: 1, f: (t) => esc(t.remaining_events.join(", ") || "–") },
    ], [...d.teams].sort((a, b) => (b.chance ?? -1) - (a.chance ?? -1) || a.number - b.number))}`;
  document.title = `${d.name} · FTC Locks`;
  showUpdated(d.updated);
  return d.live && d.live.length;
}

async function event(season, code) {
  const d = await getJSON(`event/${season}/${code}.json`);
  app.innerHTML = `
    <h1>${esc(d.name)}</h1>
    <p class="sub">${esc(d.code)} · ${esc(fmtDate(d.date))} · ${esc(d.type)}</p>
    <div class="phase"><strong>${esc(d.phase_label)}</strong>
      ${d.n_missing ? "Advancing spots (N) not posted yet: no locks until they are." :
        `${num(d.n_spots)} advancing spots · any ${num(d.n_spots)} contenders together could still gain at most <b>${num(d.pool_n)}</b> points (pool).`}
    </div>
    ${table([
      { h: "Rank", f: (r) => num(r.rank) },
      { h: "Team", l: 1, cls: "team", f: (r) => teamLink(r.team, r.name) },
      { h: "Qual", f: (r) => r.projected_qual != null ? `<span class="muted" title="Projected from live rank">~${r.projected_qual}</span>` : num(r.qual) },
      { h: "Selection", f: (r) => num(r.selection) },
      { h: "Playoff", f: (r) => num(r.playoff) },
      { h: "Awards", f: (r) => num(r.awards) },
      { h: "Total", f: (r) => `<b>${num(r.total)}</b>` },
      { h: "Max possible", f: (r) => num(r.max) },
      { h: "Status", l: 1, f: (r) => pill(r.status) },
      { h: "% of lock", l: 1, f: (r) => pct(r.lock_pct) },
      { h: "Chance", f: (r) => chance(r.chance) },
    ], d.standings)}
    <p class="explain">A team is locked when the points left at this event cannot lift ${num(d.n_spots)} other contenders to its guaranteed total. A tie counts as being passed.</p>
    <p class="explain"><b>Chance</b> is a model estimate, not a guarantee: the rest of the event simulated thousands of times, with playoff and judged-award odds learned from last season. Judging can't be seen in the data, so treat it as a rough guide. <a href="https://github.com/crey-09/ftc-locks/blob/main/docs/calibration.md">How accurate it was last season</a>.</p>`;
  document.title = `${d.code} · FTC Locks`;
  showUpdated(d.updated);
  return d.status === "live";
}

async function team(n) {
  let d;
  try { d = await getJSON(`team/${n}.json`); } catch (e) {
    app.innerHTML = `<h1>Team ${esc(n)}</h1><p>No data for this team in the tracked regions.</p>`;
    showUpdated(meta.updated);
    return false;
  }
  const f = d.focus;
  let math = "";
  if (f && f.status && f.lock_pct !== undefined) {
    const threats = (f.threats || []).map((t) => ({ ...t }));
    math = `
      <h2>Lock math at ${esc(f.name)}</h2>
      <p class="sub">${esc(f.phase_label)} · ${pill(f.status)}</p>
      <div class="math"><dl>
        <dt>Guaranteed points (floor)</dt><dd>${num(f.floor)}</dd>
        <dt>Teams that would need to pass (N)</dt><dd>${num(f.n_spots)}</dd>
        <dt>Points those teams would need together</dt><dd>${num(f.need_sum)}</dd>
        <dt>Most points they could still get (pool)</dt><dd>${num(f.pool_n)}</dd>
        <dt>% of lock achieved</dt><dd>${pct(f.lock_pct)}</dd>
        <dt>Chance to advance (model estimate)</dt><dd>${chance(f.chance)}</dd>
      </dl>
      <p class="explain">Locked once the points needed is more than the pool. Teams that cannot reach ${num(f.floor)} even with everything going their way are left out.</p></div>
      ${threats.length ? `<h2>Closest threats</h2>${table([
        { h: "Team", l: 1, cls: "team", f: (t) => teamLink(t.team, t.name) },
        { h: "Rank", f: (t) => num(t.rank) },
        { h: "Current", f: (t) => num(t.cur) },
        { h: "Max possible", f: (t) => num(t.max) },
        { h: "Points to tie", f: (t) => num(t.to_tie) },
      ], threats)}` : ""}`;
  } else if (f) {
    math = `<h2>Next event</h2><p><b>${esc(f.name)}</b> · ${esc(fmtDate(f.date))}</p>`;
  }
  app.innerHTML = `
    <h1>Team ${esc(d.number)}</h1>
    <p class="sub">${esc(d.name)} · ${esc(d.home_region)} · ${pill(d.status)}
      ${d.advanced_from ? ` from ${esc(d.advanced_from)}` : ""}</p>
    <div class="stats">
      <div class="stat"><b>${num(d.events_used)} / 3</b><span>Entry-level events used</span></div>
      <div class="stat"><b>${num(d.remaining_events.length)}</b><span>Eligible events left</span></div>
      <div class="stat"><b>${chance(d.state_chance)}</b><span>Chance to make State (model estimate)</span></div>
    </div>
    ${math}
    <h2>Season</h2>
    ${table([
      { h: "Date", l: 1, f: (e) => esc(fmtDate(e.date)) },
      { h: "Event", l: 1, f: (e) => e.event_status === "upcoming" ? esc(e.name)
          : `<a href="#/event/${esc(d.season)}/${esc(e.code)}">${esc(e.name)}</a>` },
      { h: "Counts", l: 1, f: (e) => e.eligible ? "Yes" : "No" },
      { h: "Points", f: (e) => num(e.total) },
      { h: "Chance", f: (e) => chance(e.chance) },
      { h: "Status", l: 1, f: (e) => pill(e.status) },
    ], d.events)}`;
  document.title = `Team ${d.number} · FTC Locks`;
  showUpdated(d.updated);
  return f && f.event_status === "live";
}

// ---------- router ----------

async function route() {
  clearInterval(timer);
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  try {
    meta = await getJSON("meta.json");
    let live = false;
    if (parts[0] === "region" && parts[1]) live = await region(parts[1]);
    else if (parts[0] === "event" && parts[2]) live = await event(parts[1], parts[2]);
    else if (parts[0] === "team" && parts[1]) live = await team(parts[1]);
    else await home();
    if (live) timer = setInterval(() => route(), REFRESH_MS);
  } catch (err) {
    app.innerHTML = `<h1>Not found</h1><p class="muted">${esc(err.message)}</p><p><a href="#/">Home</a></p>`;
  }
}

document.getElementById("team-search").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const n = document.getElementById("team-q").value.trim();
  if (/^\d+$/.test(n)) location.hash = `#/team/${n}`;
});
window.addEventListener("hashchange", () => { window.scrollTo(0, 0); route(); });
route();
