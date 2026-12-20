/* BlackFox Multi-Harness — интерфейс (общий для APK и браузера на ПК). */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const native = window.HarnessNative || null;
const I = window.BF_I18N;
const t = window.t || ((k) => k);
const tAdapter = window.tAdapter || ((s) => s);
const tHub = window.tHub || ((s) => s);

const S = {
  url: "", token: "",
  hubs: [], hubId: "",
  state: null,
  tab: "agents",
  open: null,             // {kind:'s'|'r', id}
  events: new Map(),      // id -> DOM-элемент события открытого чата
  live: new Set(),        // "adapter:session_id"
  es: null,
  mcp: null,
  artifacts: [],          // кэш списка артефактов
  artFilter: { q: "", agent: "", kind: "" },
  studio: null,           // {artifact, versions, mode:'preview'|'edit'|'diff', mobile:false, light:false}
  chatArtCount: 0,
};

const TABS = ["agents", "sessions", "coop", "artifacts", "memory", "settings"];

/* ================================================================ ВЕКТОРНЫЕ ИКОНКИ И ЭМБЛЕМЫ */
const ICO = {
  search: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  plus: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  layers: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
  send: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 2 11 13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>',
  copy: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  check: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
  spark: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z"/></svg>',
  radar: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19.07 4.93A10 10 0 0 0 6.99 3.34"/><path d="M4 6h.01"/><path d="M2.29 9.62A10 10 0 1 0 21.31 8.35"/><path d="M16.24 7.76A6 6 0 1 0 8.23 16.67"/><circle cx="12" cy="12" r="2"/><path d="m13.41 10.59 5.66-5.66"/></svg>',
  folder: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>',
  file: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
  download: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  trash: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>',
  shield: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  bolt: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  stop: '<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>',
  monitor: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>',
  terminal: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>',
  tasks: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
  edit: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>',
  diff: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v14M5 10h14M5 21h14"/></svg>',
  eye: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>',
  code: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
  close: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>',
  wrench: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>',
  refresh: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>',
  phone: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="6" y="2" width="12" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>',
  back: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>',
};

function agentSvg(id) {
  if (id === "claude") return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9"/><circle cx="12" cy="12" r="2.2" fill="currentColor"/></svg>';
  if (id === "codex") return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2.5 20 7 20 17 12 21.5 4 17 4 7"/><path d="M9.5 9.5 7 12l2.5 2.5M14.5 9.5 17 12l-2.5 2.5"/></svg>';
  if (id === "antigravity") return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 20h16L12 3z"/><ellipse cx="12" cy="14" rx="8.5" ry="2.8" transform="rotate(-14 12 14)"/></svg>';
  if (id === "mistral") return '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="3" y="4" width="4" height="4" rx=".8"/><rect x="17" y="4" width="4" height="4" rx=".8"/><rect x="3" y="10" width="8" height="4" rx=".8"/><rect x="13" y="10" width="8" height="4" rx=".8"/><rect x="3" y="16" width="4" height="4" rx=".8"/><rect x="10" y="16" width="4" height="4" rx=".8"/><rect x="17" y="16" width="4" height="4" rx=".8"/></svg>';
  if (id === "gemini") return '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2c1 5.5 4.5 9 10 10-5.5 1-9 4.5-10 10-1-5.5-4.5-9-10-10 5.5-1 9-4.5 10-10z"/></svg>';
  if (id === "user") return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M5 20a7 7 0 0 1 14 0"/></svg>';
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>';
}

const KIND_COLOR = {
  html:     "#f28c28",
  svg:      "#e287f5",
  mermaid:  "#4c8bf5",
  code:     "#5cc28a",
  markdown: "#70b5ff",
  plan:     "#e8b85b",
  json:     "#67d4c4",
  diff:     "#f05a5a",
  image:    "#c084fc",
  file:     "#8e99a8",
};
const KIND_KEYS = Object.keys(KIND_COLOR);
const kindColor = (k) => KIND_COLOR[k] || KIND_COLOR.file;
const kindLabel = (k) => t("kind." + (KIND_COLOR[k] ? k : "file"));

/* ================================================================ СВЯЗЬ С ХАБОМ */
const normUrl = (u) => (u || "").trim().replace(/\/+$/, "");

function saveHubs() {
  localStorage.setItem("bfh.hubs", JSON.stringify(S.hubs));
  localStorage.setItem("bfh.active", S.hubId);
}

function addHub(url, token, name) {
  url = normUrl(url);
  let h = S.hubs.find((x) => normUrl(x.url) === url);
  if (h) { h.token = token; if (name) h.name = name; }
  else { h = { id: "h" + Date.now().toString(36), name: name || "", url, token }; S.hubs.push(h); }
  return h;
}

function useHub(h) {
  S.hubId = h.id; S.url = normUrl(h.url); S.token = h.token;
  saveHubs();
}

const hubName = (h) => (h && (h.name || h.url.replace(/^https?:\/\//, ""))) || t("common.hub");

function loadConn() {
  try { S.hubs = JSON.parse(localStorage.getItem("bfh.hubs") || "[]"); } catch (e) { S.hubs = []; }
  const oldUrl = localStorage.getItem("bfh.url"), oldTok = localStorage.getItem("bfh.token");
  if (!S.hubs.length && oldUrl && oldTok) { const h = addHub(oldUrl, oldTok, t("common.pc")); S.hubId = h.id; }
  else S.hubId = localStorage.getItem("bfh.active") || "";
  const h = new URLSearchParams(location.hash.slice(1));
  let fresh = null;
  if (h.get("token")) {
    fresh = addHub(h.get("url") || location.origin, h.get("token"), h.get("name") || "");
    history.replaceState(null, "", location.pathname);
  }
  if (native && native.getPairing) {
    try {
      const p = JSON.parse(native.getPairing() || "{}");
      if (p.url && p.token) fresh = addHub(p.url, p.token, p.name || "");
    } catch (e) { /* нет данных сопряжения */ }
  }
  const cur = fresh || S.hubs.find((x) => x.id === S.hubId) || S.hubs[0];
  if (cur) useHub(cur);
  else { S.url = location.protocol.startsWith("http") ? normUrl(location.origin) : ""; S.token = ""; }
}

async function switchHub(id) {
  const h = S.hubs.find((x) => x.id === id);
  if (!h) return;
  if (S.es) { S.es.close(); S.es = null; }
  clearTimeout(S.retry);
  S.open = null; $("#chat").hidden = true;
  closeStudio(true);
  S.state = null; S.mcp = null; S.live = new Set(); S.events.clear(); S.artifacts = [];
  useHub(h);
  setConn(false, t("conn.connecting"));
  await refresh(); stream();
  toast(S.state ? t("hub.switched", { name: hubName(h) }) : t("hub.noResponse", { name: hubName(h) }));
}

function removeHub(id) {
  const wasActive = id === S.hubId;
  S.hubs = S.hubs.filter((x) => x.id !== id);
  if (wasActive) {
    if (S.es) { S.es.close(); S.es = null; }
    S.state = null; S.url = ""; S.token = ""; S.hubId = "";
    if (S.hubs.length) { switchHub(S.hubs[0].id); return; }
    saveHubs(); setConn(false); render();
  } else saveHubs();
}

async function api(path, opts = {}) {
  if (!S.url) throw new Error(t("hub.noUrl"));
  const r = await fetch(S.url + path, {
    method: opts.method || (opts.body ? "POST" : "GET"),
    headers: { "X-Harness-Token": S.token, "Content-Type": "application/json" },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  let data = null;
  try { data = await r.json(); } catch (e) { /* пусто */ }
  if (!r.ok) throw new Error((data && data.error && tHub(data.error)) || t("hub.httpError", { status: r.status }));
  return data;
}

function toast(text, ms = 2500) {
  document.querySelectorAll(".toast").forEach((x) => x.remove());
  const t0 = document.createElement("div");
  t0.className = "toast"; t0.textContent = text;
  document.body.appendChild(t0);
  setTimeout(() => {
    t0.classList.add("out");
    setTimeout(() => t0.remove(), 210);
  }, ms);
}

function setConn(ok, text) {
  const c = $("#conn");
  c.classList.toggle("on", ok);
  c.classList.toggle("busy", ok && S.live.size > 0);
  const cur = S.hubs.find((x) => x.id === S.hubId);
  const state = text || (ok ? (S.live.size ? t("conn.busy", { n: S.live.size }) : t("conn.online")) : t("conn.offline"));
  const lbl = c.querySelector(".conn-label");
  if (lbl) lbl.textContent = cur ? `${hubName(cur)} · ${state}` : state;
}

function updateArtBadge(n) {
  const b = $("#artNavBadge");
  if (!b) return;
  const count = Number(n) || 0;
  b.hidden = count <= 0;
  b.textContent = count > 99 ? "99+" : String(count);
}

async function refresh() {
  try {
    S.state = await api("/api/state");
    const cur = S.hubs.find((x) => x.id === S.hubId);
    if (cur && !cur.name && S.state.pair && S.state.pair.name) { cur.name = S.state.pair.name; saveHubs(); }
    S.live = new Set(S.state.sessions.filter((s) => s.status === "running").map((s) => s.adapter + ":" + s.id));
    setConn(true);
    updateArtBadge(S.state.artifacts_count || 0);
  } catch (e) {
    setConn(false);
    S.state = S.state || null;
    if (!S.state && !S.token) S.tab = "settings";
    reconnect();
  }
  drawHarness();
  render(false);
  if (S.open) chatHeader();
  if (S.state && (S.live.size || S.state.rooms.some((r) => r.status === "running"))) watchTurns();
}

function reconnect() {
  clearTimeout(S.retry);
  if (!S.url || !S.token) return;
  S.retry = setTimeout(async () => {
    if (document.hidden) return;
    try { await api("/api/state"); } catch (e) { return reconnect(); }
    await refresh(); stream(); loadChat();
  }, 3000);
}

function stream() {
  if (S.es) S.es.close();
  if (!S.url || !S.token) return;
  const scopes = ["sessions", "rooms", "memory", "artifacts"];
  if (S.open) scopes.push(`${S.open.kind}:${S.open.id}`);
  const es = new EventSource(`${S.url}/api/stream?scopes=${encodeURIComponent(scopes.join(","))}&token=${encodeURIComponent(S.token)}`);
  let dropped = false;
  es.onopen = () => { setConn(true); if (dropped) { dropped = false; refresh(); loadChat(); } };
  es.onerror = () => { dropped = true; setConn(false, t("conn.reconnecting")); };
  es.onmessage = (m) => onBus(JSON.parse(m.data));
  S.es = es;
}

function onBus(msg) {
  const st = S.state;
  if (msg.type === "session" && st) {
    const i = st.sessions.findIndex((x) => x.id === msg.session.id);
    if (msg.session.status === "running" || msg.session.status === "queued") watchTurns();
    if (msg.session.kind === "solo" || msg.session.kind === "ask") { if (i >= 0) st.sessions[i] = msg.session; else st.sessions.unshift(msg.session); }
    trackLive(msg.session);
    if (S.open && S.open.kind === "s" && S.open.id === msg.session.id) chatHeader();
    if (S.tab === "sessions" && $("#chat").hidden) renderList();
    if (S.tab === "agents" && $("#chat").hidden) render(false);
  } else if (msg.type === "session_deleted" && st) {
    st.sessions = st.sessions.filter((x) => x.id !== msg.id);
    if (S.tab === "sessions") render(false);
  } else if (msg.type === "room" && st) {
    const i = st.rooms.findIndex((x) => x.id === msg.room.id);
    if (i >= 0) st.rooms[i] = msg.room; else st.rooms.unshift(msg.room);
    if (msg.room.status === "running") watchTurns();
    if (S.open && S.open.kind === "r" && S.open.id === msg.room.id) chatHeader();
    if (S.tab === "coop" && $("#chat").hidden) render(false);
  } else if (msg.type === "room_deleted" && st) {
    st.rooms = st.rooms.filter((x) => x.id !== msg.id);
    if (S.tab === "coop") render(false);
  } else if (msg.type === "event") {
    const ev = msg.event;
    if (S.open && ev.scope === `${S.open.kind}:${S.open.id}`) putEvent(ev, true);
    if (ev.meta && ev.meta.done && document.hidden && native && native.notify && !native.watchTurns) {
      native.notify("BlackFox Multi-Harness", t("hub.turnDoneNotif", { agent: agentName(ev.agent) }));
    }
  } else if (msg.type === "event_deleted") {
    const el = S.events.get(msg.id);
    if (el) { el.remove(); S.events.delete(msg.id); }
  } else if (msg.type === "timers") {
    if (S.onTimers) S.onTimers();
  } else if (msg.type === "typing") {
    S.typing = msg.agent || ""; tick();
  } else if (msg.type === "task") {
    if (S.open && S.open.kind === "r") loadTasks();
  } else if (msg.type === "memory" || msg.type === "memory_deleted") {
    if (S.tab === "memory") render(false);
  } else if (msg.type === "artifact" && st) {
    const idx = S.artifacts.findIndex((x) => x.id === msg.artifact.id);
    if (idx >= 0) S.artifacts[idx] = msg.artifact;
    else { S.artifacts.unshift(msg.artifact); st.artifacts_count = (st.artifacts_count || 0) + 1; }
    updateArtBadge(Math.max(st.artifacts_count || 0, S.artifacts.length));
    if (S.open && msg.artifact.scope === `${S.open.kind}:${S.open.id}`) refreshChatArtCount();
    if (S.tab === "artifacts" && $("#chat").hidden && $("#studio").hidden) renderArtifactCards();
  } else if (msg.type === "artifact_deleted" && st) {
    S.artifacts = S.artifacts.filter((x) => x.id !== msg.id);
    st.artifacts_count = Math.max(0, (st.artifacts_count || 1) - 1);
    updateArtBadge(st.artifacts_count);
    if (S.open) refreshChatArtCount();
    if (S.tab === "artifacts" && $("#chat").hidden && $("#studio").hidden) renderArtifactCards();
  }
}

/* ================================================================ ЖГУТ ПРОВОДОВ */
function trackLive(s) {
  if (s.status === "running") S.live.add(s.adapter + ":" + s.id); else S.live.delete(s.adapter + ":" + s.id);
  setConn(Boolean(S.state));
  drawHarness();
}

function drawHarness() {
  const h = $("#harness");
  h.textContent = "";
  const ads = (S.state ? S.state.adapters : []).filter((a) => a.enabled);
  if (!ads.length) { h.innerHTML = `<div class="wire" style="--c:var(--line)"></div>`; return; }
  for (const a of ads) {
    const w = document.createElement("div");
    w.className = "wire";
    w.style.setProperty("--c", a.color);
    if ([...S.live].some((k) => k.startsWith(a.id + ":"))) w.classList.add("live");
    w.title = a.name;
    h.appendChild(w);
  }
}

/* ================================================================ ПОМОЩНИКИ И MARKDOWN */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const adapter = (id) => (S.state ? S.state.adapters.find((a) => a.id === id) : null);
const agentName = (id) => id === "user" ? t("common.you") : ((adapter(id) || {}).name || id || t("common.agent"));
const agentColor = (id) => id === "user" ? "#f28c28" : ((adapter(id) || {}).color || "#8e99a8");
const glyph = (id) => `<span class="glyph" style="--c:${esc(agentColor(id))}">${agentSvg(id)}</span>`;
const statusLabel = (s) => (["idle", "running", "queued", "error", "native"].includes(s) ? t("status." + s) : s);

function ago(ts) {
  if (!ts) return "";
  const d = (Date.now() / 1000 - ts);
  if (d < 60) return t("common.justNow");
  if (d < 3600) return t("common.minAgo", { n: Math.floor(d / 60) });
  if (d < 86400) return t("common.hrAgo", { n: Math.floor(d / 3600) });
  return new Date(ts * 1000).toLocaleDateString(I ? I.locale() : undefined);
}

function fmtBytes(n) {
  if (!n) return t("common.bytesB", { n: 0 });
  if (n < 1024) return t("common.bytesB", { n });
  if (n < 1024 * 1024) return t("common.bytesKB", { n: (n / 1024).toFixed(1) });
  return t("common.bytesMB", { n: (n / (1024 * 1024)).toFixed(1) });
}

const inline = (s) => s
  .replace(/`([^`\n]+)`/g, "<code>$1</code>")
  .replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>")
  .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');

function guessBlockKind(lang, code) {
  const l = (lang || "").toLowerCase();
  const t = (code || "").trim().toLowerCase();
  if (l === "html" || l === "htm" || t.startsWith("<!doctype html") || t.startsWith("<html")) return "html";
  if (l === "svg" || (t.startsWith("<svg") && t.includes("</svg>"))) return "svg";
  if (l === "mermaid" || l === "mmd" || /^(flowchart|graph|sequencediagram|statediagram)\b/.test(t)) return "mermaid";
  if (l === "diff" || l === "patch" || t.startsWith("diff --git ")) return "diff";
  if (l === "json") return "json";
  if (l === "md" || l === "markdown") return "markdown";
  return "code";
}

function md(text, opts = {}) {
  const rich = Boolean(opts.rich);
  const agent = opts.agent || "";
  return String(text || "").split(/```/).map((b, i) => {
    if (i % 2) {
      const m = b.match(/^([A-Za-z0-9_+#.-]*)(?:[ \t]+([^\r\n]+))?\r?\n([\s\S]*)$/);
      const lang = m ? m[1] : "";
      const titleHint = m ? (m[2] || "").trim() : "";
      const body = m ? m[3].replace(/\r?\n$/, "") : b;
      const lines = body ? body.split("\n").length : 0;
      const kind = guessBlockKind(lang, body);
      const previewable = ["html", "svg", "mermaid", "json", "diff", "markdown"].includes(kind) || lines >= 6;
      return `<div class="code" data-lang="${esc(lang)}" data-kind="${esc(kind)}" data-title="${esc(titleHint)}" data-agent="${esc(agent)}">
        <div class="code-bar">
          ${ICO.code}
          <span class="lang-tag">${esc(titleHint || lang || kind)}</span>
          <span class="num">${esc(t("common.linesShort", { n: lines }))}</span>
          <div class="code-acts">
            ${previewable ? `<button type="button" class="mini-act accent" data-block="open">${ICO.eye} ${esc(t("code.open"))}</button>` : ""}
            <button type="button" class="mini-act" data-block="save">${ICO.layers} ${esc(t("code.toArtifacts"))}</button>
            <button type="button" class="copy" data-copy="code">${ICO.copy} ${esc(t("common.copy"))}</button>
          </div>
        </div>
        <pre><code>${esc(body)}</code></pre>
      </div>`;
    }
    let html = "", para = [], list = "", table = [];
    const flush = () => { if (para.length) html += `<p>${para.join("<br>")}</p>`; para = []; };
    const endList = () => { if (list) html += `</${list}>`; list = ""; };
    const endTable = () => {
      if (!table.length) return;
      const rows = table.filter((r) => !/^[\s|:-]+$/.test(r));
      if (rows.length) {
        const parse = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim()));
        const head = parse(rows[0]);
        html += `<table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>` +
          rows.slice(1).map((r) => `<tr>${parse(r).map((c) => `<td>${c}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
      }
      table = [];
    };
    for (const line of esc(b).split("\n")) {
      const rule = line.match(/^`?\s*([^─`]*?)\s*─{5,}`?$/);
      if (rule) { flush(); endList(); endTable(); html += rule[1] ? `<h4>${inline(rule[1])}</h4>` : "<hr>"; continue; }
      if (rich && line.trim().startsWith("|") && line.trim().endsWith("|")) {
        flush(); endList(); table.push(line.trim()); continue;
      } else endTable();
      if (rich && line.startsWith("&gt; ")) {
        flush(); endList(); html += `<blockquote>${inline(line.slice(5))}</blockquote>`; continue;
      }
      const h = line.match(/^(#{1,4})\s+(.*)/);
      const li = line.match(/^\s*(?:([-*•])|(\d+)[.)])\s+(.*)/);
      if (h) {
        flush(); endList();
        const tag = rich ? `h${Math.min(4, h[1].length)}` : "h4";
        html += `<${tag}>${inline(h[2])}</${tag}>`;
      } else if (li) {
        flush();
        const tag = li[1] ? "ul" : "ol";
        if (list !== tag) { endList(); list = tag; html += `<${tag}>`; }
        let body = li[3];
        if (body.startsWith("[x] ") || body.startsWith("[X] ")) body = `<span style="color:var(--ok)">☑</span> ` + body.slice(4);
        else if (body.startsWith("[ ] ")) body = `<span style="color:var(--muted)">☐</span> ` + body.slice(4);
        html += `<li${li[2] ? ` value="${li[2]}"` : ""}>${inline(body)}</li>`;
      } else if (!line.trim()) { flush(); endList(); }
      else { endList(); para.push(inline(line)); }
    }
    flush(); endList(); endTable();
    return html;
  }).join("");
}

function copyText(text, btn) {
  if (native && native.copy) native.copy(text);
  else if (navigator.clipboard) navigator.clipboard.writeText(text).catch(() => {});
  else return toast(t("common.clipboardUnavailable"));
  if (btn) {
    const old = btn.innerHTML;
    btn.innerHTML = `${ICO.check} ${esc(t("common.done"))}`;
    btn.style.color = "var(--ok)";
    setTimeout(() => { btn.innerHTML = old; btn.style.color = ""; }, 1200);
  }
  toast(t("common.copied"), 1400);
}

/* Подсветка синтаксиса без внешних зависимостей */
function highlightLine(raw, lang) {
  const s = esc(raw);
  const l = (lang || "").toLowerCase();
  if (l === "diff" || l === "patch") return s;
  const tokens = [];
  const stash = (cls, txt) => {
    const idx = tokens.length;
    tokens.push(`<span class="tok-${cls}">${txt}</span>`);
    return `\x00${idx}\x00`;
  };
  let out = s
    .replace(/(\/\/.*$|#(?![0-9a-fA-F]{3,6}\b).*$)/g, (m) => stash("com", m))
    .replace(/(&quot;(?:\\.|[^&]|&(?!quot;))*?&quot;|&#39;(?:\\.|[^&]|&(?!#39;))*?&#39;|`[^`]*`)/g, (m) => stash("str", m));
  if (l === "html" || l === "xml" || l === "svg") {
    out = out.replace(/(&lt;\/?[A-Za-z][A-Za-z0-9:-]*)/g, (m) => stash("tag", m));
  } else if (l === "json") {
    out = out.replace(/(\x00\d+\x00)(\s*:)/g, (_, tk, colon) => {
      const i = Number(tk.slice(1, -1));
      tokens[i] = tokens[i].replace("tok-str", "tok-key");
      return tk + colon;
    });
  } else {
    out = out.replace(/\b(const|let|var|function|async|await|return|if|else|for|while|switch|case|break|continue|class|extends|import|export|from|default|try|catch|finally|throw|new|def|elif|pass|with|as|yield|lambda|None|True|False|true|false|null|undefined|pub|fn|struct|enum|impl|match|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|CREATE|TABLE)\b/g,
      (m) => stash("kw", m));
    out = out.replace(/\b([A-Za-z_][A-Za-z0-9_]*)(?=\s*\()/g, (m) => stash("fn", m));
  }
  out = out.replace(/\b(\d+(?:\.\d+)?)\b/g, (m) => stash("num", m));
  return out.replace(/\x00(\d+)\x00/g, (_, i) => tokens[Number(i)]);
}

function renderCodeLines(text, lang) {
  const lines = String(text || "").split("\n");
  return `<div class="code-stage"><div class="code-lines">${lines.map((ln, i) =>
    `<div class="code-line"><span class="code-ln">${i + 1}</span><span class="code-tx">${highlightLine(ln, lang) || " "}</span></div>`
  ).join("")}</div></div>`;
}

/* Автономный оффлайн-рендерер простых Mermaid-диаграмм (flowchart / graph / sequenceDiagram) */
function renderMermaidSvg(src) {
  const lines = String(src || "").split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("%%"));
  if (!lines.length) return null;
  const head = lines[0];
  if (/^(?:flowchart|graph)\b/i.test(head)) {
    const dir = /\b(LR|RL)\b/i.test(head) ? "LR" : "TD";
    const nodes = new Map();
    const edges = [];
    const parseNode = (tok) => {
      const m = tok.trim().match(/^([A-Za-z0-9_-]+)(?:\[\s*"?([^"\]]+)"?\s*\]|\(\s*"?([^")]+)"?\s*\)|\{\s*"?([^"}]+)"?\s*\})?/);
      if (!m) return null;
      const id = m[1];
      const label = (m[2] || m[3] || m[4] || id).trim();
      const shape = m[4] ? "diamond" : m[3] ? "round" : "rect";
      if (!nodes.has(id)) nodes.set(id, { id, label, shape, level: 0 });
      else if (m[2] || m[3] || m[4]) { nodes.get(id).label = label; nodes.get(id).shape = shape; }
      return id;
    };
    for (const ln of lines.slice(1)) {
      if (/^(subgraph|end|style|classDef|class|linkStyle)\b/i.test(ln)) continue;
      const em = ln.match(/^(.+?)\s*(?:-->|==>|-.->|---)(?:\|([^|]+)\|)?\s*(.+)$/);
      if (em) {
        const a = parseNode(em[1]);
        const b = parseNode(em[3]);
        if (a && b) edges.push({ from: a, to: b, label: (em[2] || "").trim() });
      } else {
        parseNode(ln);
      }
    }
    if (!nodes.size) return null;
    // Расчёт уровней (топологическая глубина)
    for (let k = 0; k < nodes.size; k++) {
      for (const e of edges) {
        const na = nodes.get(e.from), nb = nodes.get(e.to);
        if (na && nb && nb.level <= na.level && na.level < 12) nb.level = na.level + 1;
      }
    }
    const layers = new Map();
    for (const n of nodes.values()) {
      if (!layers.has(n.level)) layers.set(n.level, []);
      layers.get(n.level).push(n);
    }
    const sortedLevels = [...layers.keys()].sort((a, b) => a - b);
    const nw = 152, nh = 44, gx = 54, gy = 56, pad = 28;
    let maxW = 0, maxH = 0;
    sortedLevels.forEach((lv, li) => {
      const row = layers.get(lv);
      row.forEach((n, ri) => {
        if (dir === "LR") {
          n.x = pad + li * (nw + gx);
          n.y = pad + ri * (nh + gy);
        } else {
          n.x = pad + ri * (nw + gx);
          n.y = pad + li * (nh + gy);
        }
        maxW = Math.max(maxW, n.x + nw + pad);
        maxH = Math.max(maxH, n.y + nh + pad);
      });
    });
    const svgEdges = edges.map((e) => {
      const a = nodes.get(e.from), b = nodes.get(e.to);
      if (!a || !b) return "";
      const x1 = dir === "LR" ? a.x + nw : a.x + nw / 2;
      const y1 = dir === "LR" ? a.y + nh / 2 : a.y + nh;
      const x2 = dir === "LR" ? b.x : b.x + nw / 2;
      const y2 = dir === "LR" ? b.y + nh / 2 : b.y;
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const d = dir === "LR"
        ? `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`
        : `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`;
      return `<path d="${d}" fill="none" stroke="#64748b" stroke-width="1.8" marker-end="url(#m-arr)"/>` +
        (e.label ? `<rect x="${mx - 36}" y="${my - 10}" width="72" height="18" rx="6" fill="#14171c" stroke="#303945"/><text x="${mx}" y="${my + 3}" text-anchor="middle" fill="#a8b3c2" font-size="10.5">${esc(e.label.slice(0, 14))}</text>` : "");
    }).join("");
    const svgNodes = [...nodes.values()].map((n, idx) => {
      const col = idx === 0 ? "#f28c28" : "#4c8bf5";
      const rx = n.shape === "round" ? 22 : 10;
      const lbl = n.label.length > 20 ? n.label.slice(0, 19) + "…" : n.label;
      return `<g>
        <rect x="${n.x}" y="${n.y}" width="${nw}" height="${nh}" rx="${rx}" fill="#1c2128" stroke="${col}" stroke-width="1.6"/>
        <text x="${n.x + nw / 2}" y="${n.y + nh / 2 + 4}" text-anchor="middle" fill="#f0ebe2" font-size="12.5" font-weight="600">${esc(lbl)}</text>
      </g>`;
    }).join("");
    return `<svg viewBox="0 0 ${Math.max(300, maxW)} ${Math.max(140, maxH)}" width="${Math.max(300, maxW)}" height="${Math.max(140, maxH)}" xmlns="http://www.w3.org/2000/svg">
      <defs><marker id="m-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="#8e99a8"/></marker></defs>
      ${svgEdges}${svgNodes}
    </svg>`;
  }
  return null;
}

function renderJsonTree(val, key = null, depth = 0) {
  const kHtml = key !== null ? `<span class="tok-key">"${esc(key)}"</span>: ` : "";
  if (val === null) return `<div class="json-row">${kHtml}<span class="tok-kw">null</span></div>`;
  if (typeof val === "boolean") return `<div class="json-row">${kHtml}<span class="tok-kw">${val}</span></div>`;
  if (typeof val === "number") return `<div class="json-row">${kHtml}<span class="tok-num">${val}</span></div>`;
  if (typeof val === "string") return `<div class="json-row">${kHtml}<span class="tok-str">"${esc(val)}"</span></div>`;
  const isArr = Array.isArray(val);
  const entries = isArr ? val.map((v, i) => [i, v]) : Object.entries(val);
  const open = depth < 2 ? "open" : "";
  const badge = isArr ? `[${entries.length}]` : `{${entries.length}}`;
  return `<details ${open}><summary>${kHtml}<span class="hint">${badge}</span></summary>${entries.map(([k, v]) => renderJsonTree(v, isArr ? null : k, depth + 1)).join("")}</details>`;
}

function renderDiffView(diffText) {
  const lines = String(diffText || "").split("\n");
  if (!lines.length || (lines.length === 1 && !lines[0])) return `<p class="hint" style="padding:14px">${esc(t("diff.noChanges"))}</p>`;
  return `<div class="diff-stage">${lines.map((ln) => {
    let cls = "";
    if (ln.startsWith("+") && !ln.startsWith("+++")) cls = "add";
    else if (ln.startsWith("-") && !ln.startsWith("---")) cls = "del";
    else if (ln.startsWith("@@") || ln.startsWith("---") || ln.startsWith("+++")) cls = "hunk";
    return `<div class="diff-ln ${cls}">${esc(ln) || " "}</div>`;
  }).join("")}</div>`;
}

/* ================================================================ АВТОРАЗРЕШЕНИЕ */
const LEVEL_KEYS = ["off", "auto", "full"];
const levelName = (l) => t("level." + (LEVEL_KEYS.includes(l) ? l : "off"));
const levelHint = (l) => t("level.hint." + (LEVEL_KEYS.includes(l) ? l : "off"));
const fullWarning = () => t("level.fullWarning");

function levelOf(item) {
  const own = item && item.options && item.options.autonomy;
  if (own) return own;
  if (item && item.room_id) { const r = S.state.rooms.find((x) => x.id === item.room_id); if (r) return levelOf(r); }
  return (S.state && S.state.config.autonomy) || "off";
}

const levelSeg = (cur) => `<div class="seg levels">${LEVEL_KEYS.map((k) =>
  `<button type="button" data-level="${k}" class="${k === cur ? "on" : ""} lv-${k}">${k === "full" ? ICO.bolt : k === "auto" ? ICO.shield : ""}${esc(levelName(k))}</button>`).join("")}</div>
  <p class="hint levelHint">${esc(levelHint(cur))}</p>`;

function bindLevel(root) {
  root.querySelectorAll("[data-level]").forEach((b) => (b.onclick = async () => {
    const level = b.dataset.level;
    if (level === "full" && S.state.config.autonomy !== "full" && !confirm(fullWarning())) return;
    try {
      await api("/api/config", { body: { autonomy: level } });
      S.state.config.autonomy = level;
      root.querySelectorAll("[data-level]").forEach((x) => x.classList.toggle("on", x === b));
      root.querySelector(".levelHint").textContent = levelHint(level);
      toast(t("level.toast", { level: levelName(level).toLowerCase() }));
    } catch (e) { toast(e.message); }
  }));
}

const levelSelect = (val) => `<label class="field"><span>${esc(t("level.fieldLabel"))}</span><select data-opt="autonomy" id="lvl">
  <option value="">${esc(t("level.asHub", { level: levelName(S.state.config.autonomy).toLowerCase() }))}</option>
  ${LEVEL_KEYS.map((k) => `<option value="${k}" ${k === val ? "selected" : ""}>${esc(levelName(k))}</option>`).join("")}</select></label>`;

/* ================================================================ ФОН, ТАЙМЕР И ЛИСТЫ */
function watchTurns() {
  if (native && native.watchTurns && S.url && S.token) native.watchTurns(S.url, S.token);
}

function tick() {
  let html = "";
  const o = S.open;
  if (o && S.state) {
    if (o.kind === "s") {
      const s = S.state.sessions.find((x) => x.id === o.id);
      if (s && (s.status === "running" || s.status === "queued")) {
        const sec = Math.max(0, Math.round(Date.now() / 1000 - s.updated));
        const dur = sec < 60 ? t("common.secShort", { s: sec }) : t("common.minSecShort", { m: Math.floor(sec / 60), s: sec % 60 });
        const txt = s.status === "queued" ? t("chat.typingQueued") : t("chat.typingWorking", { agent: agentName(s.adapter), time: dur });
        html = `<span class="eq"><i></i><i></i><i></i></span><span>${esc(txt)}</span>`;
      }
    } else if (S.typing) {
      html = `<span class="eq"><i></i><i></i><i></i></span><span>${esc(t("chat.typingRoom", { agent: agentName(S.typing) }))}</span>`;
    }
  }
  const el = $("#typing");
  if (el && el.innerHTML !== html) el.innerHTML = html;
}
setInterval(tick, 1000);

function sheet(html, onMount) {
  const bg = document.createElement("div");
  bg.className = "sheet-bg";
  bg.innerHTML = `<div class="sheet" role="dialog"><div class="grab"></div>${html}</div>`;
  const close = () => {
    if (bg.classList.contains("closing")) return;
    bg.classList.add("closing");
    setTimeout(() => bg.remove(), 170);
  };
  bg.addEventListener("click", (e) => { if (e.target === bg) close(); });
  document.body.appendChild(bg);
  onMount && onMount(bg.querySelector(".sheet"), close);
  return close;
}

/* ================================================================ ВКЛАДКИ И ПЕРЕХОДЫ */
function moveTabIndicator() {
  const idx = Math.max(0, TABS.indexOf(S.tab));
  const ind = $("#tabIndicator");
  if (ind) ind.style.transform = `translateX(${idx * 100}%)`;
}

function render(animate = true) {
  const v = $("#view");
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === S.tab));
  moveTabIndicator();
  if (animate) {
    v.classList.remove("view-enter");
    void v.offsetWidth;
    v.classList.add("view-enter");
  }
  ({
    agents: viewAgents,
    sessions: viewSessions,
    coop: viewCoop,
    artifacts: viewArtifacts,
    memory: viewMemory,
    settings: viewSettings,
  }[S.tab])(v);
}

function needHub(v) {
  v.innerHTML = `<div class="empty" style="margin-top:24px">
    <svg viewBox="0 0 64 64" width="52" height="52" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
      <rect x="10" y="14" width="44" height="16" rx="4"/><rect x="10" y="36" width="44" height="16" rx="4"/>
      <circle cx="19" cy="22" r="2" fill="#f05a5a" stroke="none"/><path d="M27 22h18M27 44h18"/>
    </svg>
    <strong>${esc(t("hub.needTitle"))}</strong>
    <p>${t("hub.needDesc")}</p>
    <button class="btn primary" id="goHub" style="margin-top:6px">${esc(t("hub.openSettings"))}</button>
  </div>`;
  $("#goHub").onclick = () => { S.tab = "settings"; render(); };
}

/* ================================================================ ГРАФИЧЕСКАЯ ТОПОЛОГИЯ ЖГУТА */
function renderTopologySvg(ads) {
  const activeAds = ads.filter((a) => a.enabled);
  const rows = Math.max(activeAds.length, 1);
  const h = Math.max(122, rows * 34 + 22);
  const hubX = 456, hubY = h / 2;

  const wires = activeAds.map((a, i) => {
    const y = 24 + i * ((h - 48) / Math.max(rows - 1, 1));
    const isLive = [...S.live].some((k) => k.startsWith(a.id + ":"));
    const d = `M 152 ${y} C 276 ${y}, 312 ${hubY}, ${hubX - 30} ${hubY}`;
    return `
      <path d="${d}" class="topo-wire ${isLive ? "live" : ""}" stroke="${esc(a.color)}"/>
      ${isLive ? `<path d="${d}" class="topo-pulse" stroke="#ffffff"/>` : ""}
      <g class="topo-node" data-topo-agent="${esc(a.id)}" opacity="${a.installed ? 1 : 0.42}">
        <rect x="6" y="${y - 14}" width="144" height="28" rx="9" fill="#14171c" stroke="${esc(a.color)}" stroke-opacity="${isLive ? 0.95 : 0.4}" stroke-width="${isLive ? 1.5 : 1}" class="node-ring"/>
        <circle cx="22" cy="${y}" r="4.5" fill="${a.installed ? esc(a.color) : "#546070"}"/>
        <text x="34" y="${y + 4}" fill="#f0ebe2" font-size="12" font-weight="650">${esc(a.name)}</text>
        ${isLive ? `<circle cx="137" cy="${y}" r="3.5" fill="#f28c28"/>` : ""}
      </g>`;
  }).join("");

  const anyLive = S.live.size > 0;
  return `<svg class="topo-svg" viewBox="0 0 540 ${h}" role="img" aria-label="${esc(t("agents.topoAria"))}">
    <defs>
      <radialGradient id="hubGlow" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#f28c28" stop-opacity="0.45"/>
        <stop offset="100%" stop-color="#f28c28" stop-opacity="0"/>
      </radialGradient>
    </defs>
    ${wires}
    <circle cx="${hubX}" cy="${hubY}" r="${anyLive ? 44 : 36}" fill="url(#hubGlow)" class="topo-hub-pulse"/>
    <circle cx="${hubX}" cy="${hubY}" r="28" fill="#14171c" stroke="#f28c28" stroke-width="1.8"/>
    <g transform="translate(${hubX - 15}, ${hubY - 15}) scale(0.84)">
      <path d="M5 12 L12 4 L16 14 L22 14 L26 4 L33 12 L29 29 L19 36 L9 29 Z" fill="#F28C28"/>
      <rect x="13" y="21" width="3" height="3" rx=".6" fill="#14171C"/>
      <rect x="22" y="21" width="3" height="3" rx=".6" fill="#14171C"/>
    </g>
    <text x="${hubX}" y="${hubY + 42}" text-anchor="middle" fill="#8e99a8" font-size="10.5" font-weight="600">BlackFox Hub</text>
  </svg>`;
}

function viewAgents(v) {
  if (!S.state) return needHub(v);
  const ads = S.state.adapters;
  const installedCount = ads.filter((a) => a.enabled && a.installed).length;
  const mcpOk = S.mcp ? S.mcp.filter((m) => m.registered).length : "—";
  v.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${esc(t("agents.title"))}</h1>
        <p class="lead" style="margin-bottom:0">${esc(t("agents.lead"))}</p>
      </div>
    </div>

    <section class="topo-card">
      <div class="topo-head">
        <div class="topo-title">${ICO.spark} ${esc(t("agents.topoTitle"))}</div>
        <span class="hint num">${esc(S.live.size ? t("agents.topoActiveTurns", { n: S.live.size }) : t("agents.topoReadyClients", { n: installedCount }))}</span>
      </div>
      ${renderTopologySvg(ads)}
      <div class="telemetry-strip">
        <div class="metric clickable" data-jump="sessions"><b class="num ${S.live.size ? "accent" : ""}">${S.state.sessions.length}</b><span>${esc(t("agents.metricSessions"))}</span></div>
        <div class="metric clickable" data-jump="coop"><b class="num">${S.state.rooms.length}</b><span>${esc(t("agents.metricRooms"))}</span></div>
        <div class="metric clickable" data-jump="artifacts"><b class="num accent">${S.state.artifacts_count || 0}</b><span>${esc(t("agents.metricArtifacts"))}</span></div>
        <div class="metric clickable" data-jump="settings"><b class="num ok">${mcpOk}</b><span>${esc(t("agents.metricMcp"))}</span></div>
      </div>
    </section>

    <section class="autonomy">
      <div class="cap">${ICO.shield} ${esc(t("agents.autonomyCap"))}</div>
      ${levelSeg(S.state.config.autonomy)}
    </section>

    <div class="agents">${ads.map((a) => {
      const isLive = [...S.live].some((k) => k.startsWith(a.id + ":"));
      const m = S.mcp && S.mcp.find((x) => x.id === a.id);
      return `
      <article class="agent ${a.enabled && a.installed ? "" : "off"} ${isLive ? "live" : ""}" style="--c:${esc(a.color)}">
        <div class="body">
          <div class="agent-top">
            <div class="agent-emblem">${agentSvg(a.id)}</div>
            <div class="grow">
              <div class="name">${esc(a.name)}<span class="vendor">${esc(tAdapter(a.vendor))}</span></div>
              <div class="state">
                ${!a.installed ? `<span class="bad">${esc(t("agents.notFoundPc"))}</span>` : !a.enabled ? esc(t("agents.disabledManifest")) : isLive ? `<span style="color:var(--fox);font-weight:600">${esc(t("agents.runningTurn"))}</span>` : esc(t("agents.ready"))}
                ${m ? `<span class="mcp-pill ${m.registered ? "" : "off"}">${esc(m.registered ? t("agents.mcpActive") : t("agents.mcpOff"))}</span>` : ""}
              </div>
            </div>
          </div>
          ${a.note ? `<p class="note">${esc(tAdapter(a.note))}</p>` : ""}
          <div class="chips">${a.features.map((f) => `<span class="chip">${esc(tAdapter(f))}</span>`).join("")}</div>
          <div class="agent-foot">
            <button class="btn primary grow" data-new="${esc(a.id)}" ${a.enabled && a.installed ? "" : "disabled"}>${ICO.plus} ${esc(t("agents.newSession"))}</button>
            <button class="btn small" data-art-agent="${esc(a.id)}" title="${esc(t("agents.artifactsOf", { name: a.name }))}">${ICO.layers}</button>
          </div>
        </div>
      </article>`;
    }).join("")}</div>
    <p class="hint" style="margin-top:16px">${t("agents.manifestHint")}</p>`;

  v.querySelectorAll("[data-new]").forEach((b) => (b.onclick = () => newSessionSheet(b.dataset.new)));
  v.querySelectorAll("[data-topo-agent]").forEach((g) => (g.onclick = () => {
    const a = adapter(g.dataset.topoAgent);
    if (a && a.enabled && a.installed) newSessionSheet(a.id);
    else toast(t("agents.notInstalledToast", { name: a ? a.name : t("agents.clientFallback") }));
  }));
  v.querySelectorAll("[data-art-agent]").forEach((b) => (b.onclick = () => {
    S.artFilter.agent = b.dataset.artAgent;
    S.tab = "artifacts";
    render();
  }));
  v.querySelectorAll("[data-jump]").forEach((m) => (m.onclick = () => { S.tab = m.dataset.jump; render(); }));
  bindLevel(v);
}

/* ================================================================ ПОЛЯ НАСТРОЕК КЛИЕНТА */
function optionFields(a, values = {}) {
  return Object.entries(a.options || {}).map(([k, o]) => {
    const val = values[k] ?? o.default ?? "";
    const lbl = tAdapter(o.label);
    if (o.type === "choice") {
      return `<label class="field"><span>${esc(lbl)}</span><select data-opt="${esc(k)}">${o.choices.map((c) =>
        `<option value="${esc(c.value)}" ${String(c.value) === String(val) ? "selected" : ""}>${esc(tAdapter(c.label))}</option>`).join("")}</select></label>`;
    }
    if (o.type === "bool") {
      return `<label class="switch"><input type="checkbox" data-opt="${esc(k)}" ${val ? "checked" : ""}> ${esc(lbl)}</label>`;
    }
    const list = o.suggest && o.suggest.length ? `list="dl-${esc(a.id)}-${esc(k)}"` : "";
    return `<label class="field"><span>${esc(lbl)}</span><input type="${o.type === "number" ? "number" : "text"}" data-opt="${esc(k)}" value="${esc(val)}" ${list}>
      ${list ? `<datalist id="dl-${esc(a.id)}-${esc(k)}">${o.suggest.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>` : ""}</label>`;
  }).join("");
}

function readOptions(root) {
  const o = {};
  root.querySelectorAll("[data-opt]").forEach((el) => { o[el.dataset.opt] = el.type === "checkbox" ? el.checked : el.value; });
  return o;
}

function cwdField(value) {
  const ws = S.state.config.workspaces || [];
  return `<label class="field"><span>${esc(t("cwd.label"))}</span>
    <div class="row"><select id="cwd" class="grow">${[...new Set([value || S.state.config.default_cwd, ...ws])].map((w) =>
      `<option ${w === value ? "selected" : ""}>${esc(w)}</option>`).join("")}</select>
    <button type="button" class="btn small" id="browse">${ICO.folder} ${esc(t("cwd.browse"))}</button></div></label>`;
}

function bindCwd(root) {
  root.querySelector("#browse").onclick = () => folderPicker((p) => {
    const sel = root.querySelector("#cwd");
    const o = document.createElement("option"); o.textContent = p; o.selected = true; sel.prepend(o);
  });
}

function folderPicker(done, { pickFile = false } = {}) {
  let cur = S.state.config.default_cwd;
  sheet(`<h2>${esc(pickFile ? t("fp.titleFile") : t("fp.titleFolder"))}</h2>
    <div class="hint" id="fpPath"></div>
    <div class="dirs" id="fpList"></div>
    <div class="actions">
      <button class="btn" id="fpUp">${esc(t("fp.up"))}</button>
      ${pickFile ? "" : `<button class="btn primary" id="fpOk">${esc(t("fp.pickThis"))}</button>`}
    </div>`, (el, close) => {
    const load = async (p) => {
      try {
        const d = await api(`/api/fs?path=${encodeURIComponent(p)}&files=${pickFile ? "1" : "0"}`);
        cur = d.path;
        el.querySelector("#fpPath").textContent = d.path || t("fp.drives");
        const dirBtns = (d.dirs || []).map((x) => `<button data-d="${esc(x)}">${ICO.folder}<span>${esc(x)}</span></button>`).join("");
        const fileBtns = pickFile ? (d.files || []).map((f) =>
          `<button data-f="${esc(f.name)}">${ICO.file}<span class="grow">${esc(f.name)}</span><span class="hint num">${fmtBytes(f.size)}</span></button>`).join("") : "";
        el.querySelector("#fpList").innerHTML = (dirBtns + fileBtns) || `<p class="hint" style="padding:12px">${esc(t("common.empty"))}</p>`;
        el.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => load(d.path ? (d.path.replace(/\\$/, "") + "\\" + b.dataset.d) : b.dataset.d)));
        el.querySelectorAll("[data-f]").forEach((b) => (b.onclick = () => {
          const full = d.path.replace(/\\$/, "") + "\\" + b.dataset.f;
          close(); done(full);
        }));
        el.querySelector("#fpUp").onclick = () => load(d.path && d.parent !== d.path ? d.parent : "");
      } catch (e) { toast(e.message); }
    };
    const ok = el.querySelector("#fpOk");
    if (ok) ok.onclick = () => { if (cur) { done(cur); close(); } };
    load(cur);
  });
}

function newSessionSheet(aid) {
  const a = adapter(aid);
  sheet(`<h2>${esc(t("newSess.title", { name: a.name }))}</h2>
    ${cwdField(S.state.config.default_cwd)}
    <label class="field"><span>${esc(t("newSess.firstMsg"))}</span><textarea id="first" rows="3" placeholder="${esc(t("newSess.firstPlaceholder"))}"></textarea></label>
    <label class="switch"><input type="checkbox" id="openPc" ${S.state.config.open_on_pc ? "checked" : ""}> ${esc(t("newSess.openPc"))}</label>
    ${a.autonomy ? levelSelect("") : ""}
    <details><summary class="hint">${esc(t("newSess.clientOpts"))}</summary>${optionFields(a)}</details>
    <div class="actions"><button class="btn ghost" id="cancel">${esc(t("common.cancel"))}</button><button class="btn primary" id="go">${esc(t("newSess.start"))}</button></div>`, (el, close) => {
    bindCwd(el);
    el.querySelector("#cancel").onclick = close;
    el.querySelector("#go").onclick = async () => {
      try {
        const opts = readOptions(el);
        if ((opts.autonomy === "full" || dangerous(a, opts)) && !confirm(fullWarning())) return;
        const r = await api("/api/sessions", { body: { adapter: aid, cwd: el.querySelector("#cwd").value, options: opts,
          text: el.querySelector("#first").value.trim(), open_pc: el.querySelector("#openPc").checked } });
        close();
        if (r.opened) toast(t("newSess.openedPcToast"));
        openChat("s", r.session.id);
      } catch (e) { toast(e.message); }
    };
  });
}

function dangerous(a, opts) {
  return Object.entries(a.options || {}).some(([k, o]) => o.type === "choice" && o.choices.some((c) => c.danger && String(c.value) === String(opts[k])));
}

/* ================================================================ СЕССИИ */
function viewSessions(v) {
  if (!S.state) return needHub(v);
  v.innerHTML = `<div class="page-head"><div><h1>${esc(t("sessions.title"))}</h1>
    <p class="lead" style="margin-bottom:0">${esc(t("sessions.lead"))}</p></div></div>
    <div class="search-wrap">${ICO.search}<input type="text" id="sq" placeholder="${esc(t("sessions.search"))}" value="${esc(S.query || "")}"></div>
    <div id="slist"></div>`;
  $("#sq").oninput = () => { S.query = $("#sq").value; renderList(); };
  renderList();
}

function renderList() {
  const box = $("#slist");
  if (!box) return;
  const q = (S.query || "").trim().toLowerCase();
  const ss = S.state.sessions.filter((s) => !q || `${s.title} ${agentName(s.adapter)} ${s.cwd}`.toLowerCase().includes(q));
  box.innerHTML = `${ss.length ? `<div class="list">${ss.map((s) => `
      <button class="item" data-open="${esc(s.id)}">${glyph(s.adapter)}
        <div class="grow"><div class="t">${esc(s.title || t("common.untitled"))}</div><div class="s">${esc(agentName(s.adapter))} · ${esc(s.cwd)}</div></div>
        <div class="status ${esc(s.status)}">${esc(statusLabel(s.status))}<br>${ago(s.updated)}</div>
      </button>`).join("")}</div>`
    : q ? `<div class="empty" style="margin-top:14px"><strong>${esc(t("sessions.notFoundTitle"))}</strong><p>${esc(t("sessions.notFoundDesc"))}</p></div>`
    : `<div class="empty" style="margin-top:14px"><strong>${esc(t("sessions.emptyTitle"))}</strong><p>${esc(t("sessions.emptyDesc"))}</p></div>`}`;
  box.querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => openChat("s", b.dataset.open)));
}

/* ================================================================ ВМЕСТЕ (КОМНАТЫ) */
const MODE_KEYS = ["round", "parallel", "lead", "chain"];
const modeLabel = (m) => (MODE_KEYS.includes(m) ? t("mode." + m) : m);
const modeHint = (m) => (MODE_KEYS.includes(m) ? t("mode.hint." + m) : "");

function viewCoop(v) {
  if (!S.state) return needHub(v);
  const rs = S.state.rooms;
  v.innerHTML = `<div class="page-head">
      <div><h1>${esc(t("coop.title"))}</h1><p class="lead" style="margin-bottom:0">${esc(t("coop.lead"))}</p></div>
      <button class="btn primary" id="newRoom">${ICO.plus} ${esc(t("coop.newRoom"))}</button>
    </div>
    ${rs.length ? `<div class="list">${rs.map((r) => `
      <button class="item" data-room="${esc(r.id)}"><span class="glyphs">${r.agents.map(glyph).join("")}</span>
        <div class="grow"><div class="t">${esc(r.title)}</div><div class="s">${esc(modeLabel(r.mode))} · ${esc(r.cwd)}</div></div>
        <div class="status ${r.status === "running" ? "running" : ""}">${r.status === "running" ? esc(t("coop.running")) : ago(r.updated)}</div>
      </button>`).join("")}</div>`
    : `<div class="empty"><strong>${esc(t("coop.emptyTitle"))}</strong><p>${esc(t("coop.emptyDesc"))}</p></div>`}`;
  $("#newRoom").onclick = newRoomSheet;
  v.querySelectorAll("[data-room]").forEach((b) => (b.onclick = () => openChat("r", b.dataset.room)));
}

function newRoomSheet() {
  const ads = S.state.adapters.filter((a) => a.enabled && a.installed);
  let mode = "round";
  sheet(`<h2>${esc(t("newRoom.title"))}</h2>
    <label class="field"><span>${esc(t("newRoom.name"))}</span><input type="text" id="rt" placeholder="${esc(t("newRoom.namePlaceholder"))}"></label>
    <label class="field"><span>${esc(t("newRoom.who"))}</span></label>
    <div class="pick">${ads.map((a) => `<label style="--c:${esc(a.color)}"><input type="checkbox" value="${esc(a.id)}" checked><span class="dot"></span>${esc(a.name)}</label>`).join("")}</div>
    <label class="field"><span>${esc(t("newRoom.how"))}</span></label>
    <div class="seg" id="seg">${MODE_KEYS.map((k) => `<button type="button" data-m="${k}" class="${k === mode ? "on" : ""}">${esc(modeLabel(k))}</button>`).join("")}</div>
    <p class="hint" id="modeHint">${esc(modeHint(mode))}</p>
    <label class="field" id="roundsF"><span>${esc(t("newRoom.rounds"))}</span><input type="number" id="rounds" value="1" min="1" max="5"></label>
    ${cwdField(S.state.config.default_cwd)}
    ${levelSelect("")}
    <label class="field"><span>${esc(t("newRoom.task"))}</span><textarea id="first" rows="3" placeholder="${esc(t("newRoom.taskPlaceholder"))}"></textarea></label>
    <label class="switch"><input type="checkbox" id="openPc" ${S.state.config.open_on_pc ? "checked" : ""}> ${esc(t("newRoom.openPc"))}</label>
    <div class="actions"><button class="btn ghost" id="cancel">${esc(t("common.cancel"))}</button><button class="btn primary" id="go">${esc(t("newRoom.create"))}</button></div>`, (el, close) => {
    bindCwd(el);
    el.querySelectorAll("#seg button").forEach((b) => (b.onclick = () => {
      mode = b.dataset.m;
      el.querySelectorAll("#seg button").forEach((x) => x.classList.toggle("on", x === b));
      el.querySelector("#modeHint").textContent = modeHint(mode);
      el.querySelector("#roundsF").hidden = mode !== "round";
    }));
    el.querySelector("#cancel").onclick = close;
    el.querySelector("#go").onclick = async () => {
      const agents = [...el.querySelectorAll(".pick input:checked")].map((i) => i.value);
      if (!agents.length) return toast(t("newRoom.pickOneToast"));
      const level = el.querySelector("#lvl").value;
      if (level === "full" && !confirm(fullWarning())) return;
      try {
        const first = el.querySelector("#first").value.trim();
        // Для своей цепочки комната создаётся в обычном режиме: режим включится, когда цепочка будет собрана.
        const r = await api("/api/rooms", { body: { title: el.querySelector("#rt").value.trim(), agents,
          mode: mode === "chain" ? "round" : mode, cwd: el.querySelector("#cwd").value, text: mode === "chain" ? "" : first,
          open_pc: el.querySelector("#openPc").checked, options: { rounds: +el.querySelector("#rounds").value || 1, autonomy: level } } });
        close();
        await openChat("r", r.room.id);
        if (mode === "chain") { if (first) input.value = first; roomEditor("chain"); }
      } catch (e) { toast(e.message); }
    };
  });
}

/* ================================================================ АРТЕФАКТЫ НЕЙРОСЕТЕЙ */
async function loadArtifacts() {
  if (!S.state) return [];
  const f = S.artFilter;
  const qs = new URLSearchParams();
  if (f.q) qs.set("q", f.q);
  if (f.agent) qs.set("agent", f.agent);
  if (f.kind) qs.set("kind", f.kind);
  S.artifacts = await api(`/api/artifacts?${qs.toString()}`);
  if (!f.q && !f.agent && !f.kind) {
    S.state.artifacts_count = S.artifacts.length;
    updateArtBadge(S.artifacts.length);
  }
  return S.artifacts;
}

function viewArtifacts(v) {
  if (!S.state) return needHub(v);
  const f = S.artFilter;
  const agentChips = [
    { id: "", name: t("art.allAgents"), color: "#f28c28" },
    ...S.state.adapters.map((a) => ({ id: a.id, name: a.name, color: a.color })),
    { id: "user", name: t("art.user"), color: "#8e99a8" },
  ];
  const kindChips = [
    ["", t("art.allKinds")],
    ["html", "HTML"],
    ["svg", "SVG"],
    ["mermaid", t("art.kindDiagrams")],
    ["code", t("kind.code")],
    ["markdown", "Markdown"],
    ["plan", t("art.kindPlans")],
    ["json", "JSON"],
    ["diff", "Diff"],
    ["image", t("art.kindImages")],
  ];
  v.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${esc(t("art.title"))}</h1>
        <p class="lead" style="margin-bottom:0">${esc(t("art.lead"))}</p>
      </div>
    </div>
    <div class="row" style="margin-bottom:12px">
      <button class="btn primary small" id="artNew">${ICO.plus} ${esc(t("art.create"))}</button>
      <button class="btn small" id="artDiscover">${ICO.radar} ${esc(t("art.discover"))}</button>
      <button class="btn small" id="artExtract">${ICO.spark} ${esc(t("art.extract"))}</button>
      <button class="btn small" id="artPickFile">${ICO.folder} ${esc(t("art.pickFile"))}</button>
    </div>
    <div class="filter-bar">
      <div class="search-wrap">${ICO.search}<input type="text" id="artQ" placeholder="${esc(t("art.search"))}" value="${esc(f.q)}"></div>
      <div class="pill-row" id="artAgents">${agentChips.map((a) =>
        `<button type="button" class="pill ${f.agent === a.id ? "on" : ""}" style="--c:${esc(a.color)}" data-fa="${esc(a.id)}"><span class="dot"></span>${esc(a.name)}</button>`).join("")}</div>
      <div class="pill-row" id="artKinds">${kindChips.map(([k, lbl]) =>
        `<button type="button" class="pill ${f.kind === k ? "on" : ""}" style="--c:${k ? kindColor(k) : "#f28c28"}" data-fk="${esc(k)}">${esc(lbl)}</button>`).join("")}</div>
    </div>
    <div id="artBox"><p class="hint">${esc(t("art.loading"))}</p></div>`;

  let timer;
  $("#artQ").oninput = () => {
    S.artFilter.q = $("#artQ").value;
    clearTimeout(timer);
    timer = setTimeout(() => loadArtifacts().then(renderArtifactCards).catch((e) => toast(e.message)), 220);
  };
  v.querySelectorAll("[data-fa]").forEach((b) => (b.onclick = () => {
    S.artFilter.agent = b.dataset.fa;
    v.querySelectorAll("[data-fa]").forEach((x) => x.classList.toggle("on", x === b));
    loadArtifacts().then(renderArtifactCards).catch((e) => toast(e.message));
  }));
  v.querySelectorAll("[data-fk]").forEach((b) => (b.onclick = () => {
    S.artFilter.kind = b.dataset.fk;
    v.querySelectorAll("[data-fk]").forEach((x) => x.classList.toggle("on", x === b));
    loadArtifacts().then(renderArtifactCards).catch((e) => toast(e.message));
  }));

  $("#artNew").onclick = () => createArtifactSheet();
  $("#artDiscover").onclick = () => discoverArtifactsSheet();
  $("#artExtract").onclick = async () => {
    try {
      const r = await api("/api/artifacts/extract", { body: {} });
      toast(r.count ? t("art.extractedToast", { n: r.count }) : t("art.noNewExtracted"));
      await loadArtifacts(); renderArtifactCards();
    } catch (e) { toast(e.message); }
  };
  $("#artPickFile").onclick = () => folderPicker(async (path) => {
    try {
      const art = await api("/api/artifacts/import", { body: { path, agent: "user", origin: "file_picker" } });
      toast(t("art.importedToast", { title: art.title }));
      await loadArtifacts(); renderArtifactCards();
      openStudio(art.id);
    } catch (e) { toast(e.message); }
  }, { pickFile: true });

  loadArtifacts().then(renderArtifactCards).catch((e) => { $("#artBox").innerHTML = `<p class="hint">${esc(e.message)}</p>`; });
}

function artifactCardThumb(a) {
  const kCol = kindColor(a.kind);
  const kLbl = kindLabel(a.kind);
  const badge = `<span class="art-thumb-badge" style="border-color:${kCol}55;color:${kCol}">${esc(a.language && a.kind === "code" ? a.language : kLbl)}</span>`;
  if (a.kind === "image" && a.preview && a.preview.startsWith("data:image/")) {
    return `<div class="art-thumb visual"><img src="${esc(a.preview)}" alt="${esc(a.title)}">${badge}</div>`;
  }
  if (a.kind === "svg" && a.preview && a.preview.trim().startsWith("<svg")) {
    // Безопасный рендер миниатюры SVG через data-URI img (скрипты внутри SVG не выполняются)
    const uri = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(a.preview);
    return `<div class="art-thumb visual"><img src="${uri}" alt="${esc(a.title)}">${badge}</div>`;
  }
  return `<div class="art-thumb"><pre>${esc(a.preview || t("art.emptyPreview"))}</pre>${badge}</div>`;
}

function renderArtifactCards() {
  const box = $("#artBox");
  if (!box) return;
  if (!S.artifacts.length) {
    box.innerHTML = `<div class="empty">
      <svg viewBox="0 0 64 64" width="52" height="52" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">
        <polygon points="32 8 8 20 32 32 56 20 32 8"/><polyline points="8 32 32 44 56 32"/><polyline points="8 44 32 56 56 44"/>
      </svg>
      <strong>${esc(t("art.emptyTitle"))}</strong>
      <p>${t("art.emptyDesc")}</p>
      <div class="row" style="margin-top:6px">
        <button class="btn primary small" id="eDisc">${ICO.radar} ${esc(t("art.findPcBtn"))}</button>
        <button class="btn small" id="eExtr">${ICO.spark} ${esc(t("art.extractBtn"))}</button>
      </div>
    </div>`;
    const d = $("#eDisc"); if (d) d.onclick = () => discoverArtifactsSheet();
    const x = $("#eExtr"); if (x) x.onclick = () => $("#artExtract") && $("#artExtract").click();
    return;
  }
  box.innerHTML = `<div class="art-grid">${S.artifacts.map((a) => {
    const col = agentColor(a.source_agent);
    return `<article class="art-card" style="--c:${esc(col)}" data-art-open="${esc(a.id)}">
      ${artifactCardThumb(a)}
      <div class="art-body">
        <div class="art-title">${esc(a.title)}</div>
        <div class="art-meta">
          <span class="agent-tag" style="--c:${esc(col)}"><span class="dot"></span>${esc(agentName(a.source_agent))}</span>
          <span class="num">v${a.version || 1}</span>
          ${a.lines ? `<span class="num">${esc(t("common.linesShort", { n: a.lines }))}</span>` : `<span class="num">${fmtBytes(a.size)}</span>`}
          <span>${ago(a.updated)}</span>
        </div>
        <div class="art-actions">
          <button type="button" class="btn small grow" data-art-open="${esc(a.id)}">${ICO.eye} ${esc(t("common.open"))}</button>
          <button type="button" class="btn small" data-art-send="${esc(a.id)}" title="${esc(t("art.handoffTitle"))}">${ICO.send} ${esc(t("art.handoff"))}</button>
        </div>
      </div>
    </article>`;
  }).join("")}</div>`;

  box.querySelectorAll("[data-art-open]").forEach((el) => (el.onclick = (e) => {
    if (e.target.closest("[data-art-send]")) return;
    e.stopPropagation();
    openStudio(el.dataset.artOpen);
  }));
  box.querySelectorAll("[data-art-send]").forEach((el) => (el.onclick = (e) => {
    e.stopPropagation();
    handoffArtifactSheet(el.dataset.artSend);
  }));
}

function createArtifactSheet(prefill = {}) {
  sheet(`<h2>${esc(t("art.newTitle"))}</h2>
    <label class="field"><span>${esc(t("art.fieldTitle"))}</span><input type="text" id="caTitle" placeholder="${esc(t("art.fieldTitlePlaceholder"))}" value="${esc(prefill.title || "")}"></label>
    <div class="row">
      <label class="field grow" style="margin:0"><span>${esc(t("art.fieldKind"))}</span><select id="caKind">
        ${KIND_KEYS.filter((k) => k !== "image").map((k) =>
          `<option value="${k}" ${k === (prefill.kind || "code") ? "selected" : ""}>${esc(kindLabel(k))}</option>`).join("")}
      </select></label>
      <label class="field grow" style="margin:0"><span>${esc(t("art.fieldLang"))}</span><input type="text" id="caLang" placeholder="${esc(t("art.fieldLangPlaceholder"))}" value="${esc(prefill.language || "")}"></label>
    </div>
    <label class="field"><span>${esc(t("art.fieldContent"))}</span><textarea id="caBody" rows="8" style="font-family:var(--mono);font-size:12.5px" placeholder="${esc(t("art.fieldContentPlaceholder"))}">${esc(prefill.content || "")}</textarea></label>
    <label class="field"><span>${esc(t("art.fieldTags"))}</span><input type="text" id="caTags" placeholder="${esc(t("art.fieldTagsPlaceholder"))}"></label>
    <div class="actions"><button class="btn ghost" id="caCancel">${esc(t("common.cancel"))}</button><button class="btn primary" id="caSave">${esc(t("common.save"))}</button></div>`, (el, close) => {
    el.querySelector("#caCancel").onclick = close;
    el.querySelector("#caSave").onclick = async () => {
      const content = el.querySelector("#caBody").value;
      if (!content.trim()) return toast(t("art.addContentToast"));
      try {
        const art = await api("/api/artifacts", { body: {
          title: el.querySelector("#caTitle").value.trim(),
          kind: el.querySelector("#caKind").value,
          language: el.querySelector("#caLang").value.trim(),
          content,
          tags: el.querySelector("#caTags").value.trim(),
          source_agent: prefill.source_agent || "user",
          scope: prefill.scope || "",
        } });
        close();
        toast(t("art.savedToast"));
        if (S.tab === "artifacts") { await loadArtifacts(); renderArtifactCards(); }
        openStudio(art.id);
      } catch (e) { toast(e.message); }
    };
  });
}

function discoverArtifactsSheet() {
  sheet(`<h2>${esc(t("art.discoverTitle"))}</h2>
    <p class="hint">${esc(t("art.discoverHint"))}</p>
    <div id="discList"><p class="hint">${esc(t("art.scanning"))}</p></div>
    <div class="actions"><button class="btn" id="discClose">${esc(t("common.close"))}</button></div>`, async (el, close) => {
    el.querySelector("#discClose").onclick = close;
    try {
      const items = await api("/api/artifacts/discover");
      const box = el.querySelector("#discList");
      if (!items.length) {
        box.innerHTML = `<div class="empty"><strong>${esc(t("art.discoverEmptyTitle"))}</strong><p>${esc(t("art.discoverEmptyDesc"))}</p></div>`;
        return;
      }
      box.innerHTML = `<div class="list">${items.map((it, idx) => `
        <div class="dev" style="align-items:flex-start">
          ${glyph(it.agent)}
          <div class="grow">
            <div class="t">${esc(it.name)}</div>
            <div class="hint">${esc(agentName(it.agent))} · ${esc(kindLabel(it.kind))} · ${fmtBytes(it.size)} · ${ago(it.mtime)}</div>
            ${it.preview ? `<div class="hint" style="margin-top:4px;font-family:var(--mono);font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(it.preview.slice(0, 90))}</div>` : ""}
          </div>
          <button class="btn small primary" data-imp="${idx}">${esc(t("art.import"))}</button>
        </div>`).join("")}</div>`;
      box.querySelectorAll("[data-imp]").forEach((b) => (b.onclick = async () => {
        const it = items[Number(b.dataset.imp)];
        b.disabled = true; b.textContent = "…";
        try {
          const art = await api("/api/artifacts/import", { body: { path: it.path, agent: it.agent, origin: it.origin, title: it.name } });
          b.textContent = t("common.done");
          toast(t("art.importedToast", { title: art.title }));
          if (S.tab === "artifacts") { await loadArtifacts(); renderArtifactCards(); }
        } catch (e) { b.disabled = false; b.textContent = t("art.import"); toast(e.message); }
      }));
    } catch (e) { el.querySelector("#discList").innerHTML = `<p class="hint">${esc(e.message)}</p>`; }
  });
}

/* ================================================================ СТУДИЯ АРТЕФАКТОВ */
async function openStudio(id, inlinePayload = null) {
  const stEl = $("#studio");
  stEl.classList.remove("closing");
  stEl.hidden = false;
  if (native && native.setBackHandler) native.setBackHandler(true);

  if (inlinePayload) {
    S.studio = { artifact: inlinePayload, versions: [], mode: "preview", mobile: false, light: false, unsaved: true };
    drawStudio();
    return;
  }
  stEl.innerHTML = `<div class="studio-head"><button class="icon-btn" id="stBack">${ICO.back}</button><div class="grow"><div class="title">${esc(t("studio.loading"))}</div></div></div>`;
  $("#stBack").onclick = () => closeStudio();
  try {
    const d = await api(`/api/artifacts/${id}`);
    S.studio = { artifact: d.artifact, versions: d.versions || [], mode: "preview", mobile: false, light: false, unsaved: false };
    drawStudio();
  } catch (e) {
    toast(e.message);
    closeStudio(true);
  }
}

function closeStudio(instant = false) {
  const el = $("#studio");
  if (!el || el.hidden) return;
  S.studio = null;
  if (instant) {
    el.hidden = true;
    el.classList.remove("closing");
  } else {
    el.classList.add("closing");
    setTimeout(() => { el.hidden = true; el.classList.remove("closing"); }, 180);
  }
  if (native && native.setBackHandler) native.setBackHandler(Boolean(S.open));
}

function drawStudio() {
  const st = S.studio; if (!st) return;
  const a = st.artifact;
  const col = agentColor(a.source_agent);
  const kCol = kindColor(a.kind);
  const kLbl = kindLabel(a.kind);
  const el = $("#studio");

  el.innerHTML = `
    <div class="studio-head">
      <button class="icon-btn" id="stBack" aria-label="${esc(t("common.close"))}">${ICO.back}</button>
      ${glyph(a.source_agent)}
      <div class="grow">
        <div class="title">${esc(a.title)}</div>
        <div class="sub">
          <span class="agent-tag" style="--c:${esc(col)}"><span class="dot"></span>${esc(agentName(a.source_agent))}</span>
          <span style="color:${kCol};font-weight:600">${esc(a.language && a.kind === "code" ? a.language : kLbl)}</span>
          ${a.lines ? `<span class="num">${esc(t("common.linesShort", { n: a.lines }))}</span>` : `<span class="num">${fmtBytes(a.size)}</span>`}
          ${a.file_path ? `<span title="${esc(a.file_path)}">${esc(a.file_path.split(/[\\/]/).pop())}</span>` : ""}
        </div>
      </div>
      ${st.unsaved ? `<button class="btn primary small" id="stSaveNew">${ICO.layers} ${esc(t("common.save"))}</button>` :
        `<button class="btn primary small" id="stSend">${ICO.send} ${esc(t("art.handoff"))}</button>`}
    </div>
    <div class="studio-bar">
      <div class="studio-tabs">
        <button data-sm="preview" class="${st.mode === "preview" ? "on" : ""}">${ICO.eye} ${esc(t("studio.tabPreview"))}</button>
        ${a.kind !== "image" ? `<button data-sm="edit" class="${st.mode === "edit" ? "on" : ""}">${ICO.edit} ${esc(t("studio.tabEdit"))}</button>` : ""}
        ${!st.unsaved && a.kind !== "image" ? `<button data-sm="diff" class="${st.mode === "diff" ? "on" : ""}">${ICO.diff} ${esc(t("studio.tabDiff"))}</button>` : ""}
      </div>
      <div class="spacer"></div>
      ${st.versions.length > 1 ? `<select class="studio-ver" id="stVer">${st.versions.map((v) =>
        `<option value="${v.version}" ${v.version === a.version ? "selected" : ""}>v${v.version} · ${esc(agentName(v.author))}</option>`).join("")}</select>` : ""}
      ${a.kind !== "image" ? `<button class="btn small" id="stCopy">${ICO.copy} ${esc(t("common.copy"))}</button>` : ""}
      ${!st.unsaved ? `<button class="btn small" id="stExport">${ICO.download} ${esc(t("studio.toPc"))}</button>
        <button class="btn small ghost danger" id="stDel" aria-label="${esc(t("common.delete"))}">${ICO.trash}</button>` : ""}
    </div>
    <div class="studio-body" id="stBody"></div>`;

  $("#stBack").onclick = () => closeStudio();
  el.querySelectorAll("[data-sm]").forEach((b) => (b.onclick = () => {
    st.mode = b.dataset.sm;
    drawStudio();
  }));
  const cp = $("#stCopy");
  if (cp) cp.onclick = () => copyText(a.content, cp);
  const snd = $("#stSend");
  if (snd) snd.onclick = () => handoffArtifactSheet(a.id);
  const saveNew = $("#stSaveNew");
  if (saveNew) saveNew.onclick = async () => {
    try {
      const saved = await api("/api/artifacts", { body: {
        title: a.title, content: a.content, kind: a.kind, language: a.language,
        source_agent: a.source_agent, scope: a.scope || "",
      } });
      toast(t("studio.savedArtifacts"));
      openStudio(saved.id);
    } catch (e) { toast(e.message); }
  };
  const exp = $("#stExport");
  if (exp) exp.onclick = () => exportArtifactSheet(a);
  const del = $("#stDel");
  if (del) del.onclick = async () => {
    if (!confirm(t("studio.deleteConfirm", { title: a.title }))) return;
    await api(`/api/artifacts/${a.id}`, { method: "DELETE" });
    toast(t("studio.deletedToast"));
    closeStudio();
  };
  const verSel = $("#stVer");
  if (verSel) verSel.onchange = async () => {
    try {
      const v = await api(`/api/artifacts/${a.id}/version/${verSel.value}`);
      st.artifact = { ...a, content: v.content, version: v.version, title: v.title, source_agent: v.author };
      drawStudioBody();
    } catch (e) { toast(e.message); }
  };

  drawStudioBody();
}

function drawStudioBody() {
  const st = S.studio; if (!st) return;
  const a = st.artifact;
  const body = $("#stBody");

  if (st.mode === "preview") {
    if (a.kind === "html") {
      body.innerHTML = `<div class="preview-stage">
        <div class="preview-controls">
          <button class="btn small ${!st.mobile ? "primary" : ""}" id="vpDesk">${ICO.monitor} ${esc(t("studio.desktop"))}</button>
          <button class="btn small ${st.mobile ? "primary" : ""}" id="vpMob">${ICO.phone} ${esc(t("studio.mobile"))}</button>
          <button class="btn small" id="vpReload">${ICO.refresh} ${esc(t("studio.reload"))}</button>
          <span class="hint" style="margin-left:auto">${esc(t("studio.sandboxHint"))}</span>
        </div>
        <div class="html-frame-wrap ${st.mobile ? "mobile" : ""}">
          <iframe id="artIframe" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe>
        </div>
      </div>`;
      $("#artIframe").srcdoc = a.content;
      $("#vpDesk").onclick = () => { st.mobile = false; drawStudioBody(); };
      $("#vpMob").onclick = () => { st.mobile = true; drawStudioBody(); };
      $("#vpReload").onclick = () => { $("#artIframe").srcdoc = a.content; };
    } else if (a.kind === "svg") {
      const uri = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(a.content);
      body.innerHTML = `<div class="preview-stage">
        <div class="preview-controls">
          <button class="btn small" id="svgBg">${esc(st.light ? t("studio.darkBg") : t("studio.lightBg"))}</button>
          <span class="hint" style="margin-left:auto">${esc(t("studio.vectorHint"))}</span>
        </div>
        <div class="svg-stage ${st.light ? "light" : ""}"><img src="${uri}" alt="${esc(a.title)}"></div>
      </div>`;
      $("#svgBg").onclick = () => { st.light = !st.light; drawStudioBody(); };
    } else if (a.kind === "image") {
      body.innerHTML = `<div class="preview-stage"><div class="svg-stage"><img src="${esc(a.content)}" alt="${esc(a.title)}"></div></div>`;
    } else if (a.kind === "mermaid") {
      const svg = renderMermaidSvg(a.content);
      body.innerHTML = `<div class="preview-stage">
        ${svg ? `<div class="svg-stage">${svg}</div>` : `<div class="empty" style="width:100%;max-width:760px"><strong>${esc(t("studio.diagramPreview"))}</strong><p>${esc(t("studio.diagramFallback"))}</p></div>`}
        <div style="width:100%;max-width:960px;margin-top:12px">${renderCodeLines(a.content, "mermaid")}</div>
      </div>`;
    } else if (a.kind === "markdown" || a.kind === "plan") {
      body.innerHTML = `<div class="preview-stage"><article class="md-stage">${md(a.content, { rich: true, agent: a.source_agent })}</article></div>`;
    } else if (a.kind === "json") {
      try {
        const parsed = JSON.parse(a.content);
        body.innerHTML = `<div class="preview-stage"><div class="json-tree">${renderJsonTree(parsed)}</div></div>`;
      } catch (e) {
        body.innerHTML = `<div class="preview-stage">${renderCodeLines(a.content, "json")}</div>`;
      }
    } else if (a.kind === "diff") {
      body.innerHTML = `<div class="preview-stage">${renderDiffView(a.content)}</div>`;
    } else {
      body.innerHTML = `<div class="preview-stage">${renderCodeLines(a.content, a.language)}</div>`;
    }
    return;
  }

  if (st.mode === "edit") {
    body.innerHTML = `<div class="editor-wrap">
      <div class="row">
        <label class="field grow" style="margin:0"><span>${esc(t("art.fieldTitle"))}</span><input type="text" id="edTitle" value="${esc(a.title)}"></label>
        <label class="field" style="margin:0;width:150px"><span>${esc(t("art.fieldKind"))}</span><select id="edKind">
          ${KIND_KEYS.filter((k) => k !== "image").map((k) =>
            `<option value="${k}" ${k === a.kind ? "selected" : ""}>${esc(kindLabel(k))}</option>`).join("")}
        </select></label>
      </div>
      <textarea class="editor-area" id="edText">${esc(a.content)}</textarea>
      <div class="row">
        <input type="text" id="edNote" class="grow" placeholder="${esc(t("studio.notePlaceholder"))}">
        <button class="btn primary" id="edSave">${esc(t("studio.saveAsVer", { v: (a.version || 1) + (st.unsaved ? 0 : 1) }))}</button>
      </div>
    </div>`;
    $("#edSave").onclick = async () => {
      try {
        const saved = await api("/api/artifacts", { body: {
          id: st.unsaved ? "" : a.id,
          title: $("#edTitle").value.trim() || a.title,
          kind: $("#edKind").value,
          language: a.language,
          content: $("#edText").value,
          source_agent: "user",
          note: $("#edNote").value.trim() || t("studio.userEditNote"),
        } });
        toast(t("studio.savedVerToast", { v: saved.version }));
        openStudio(saved.id);
      } catch (e) { toast(e.message); }
    };
    return;
  }

  if (st.mode === "diff") {
    const others = S.artifacts.filter((x) => x.id !== a.id && x.kind !== "image");
    body.innerHTML = `<div class="preview-stage" style="align-items:stretch;max-width:980px;width:100%;margin:0 auto">
      <div class="row" style="margin-bottom:10px">
        <select id="diffTarget" class="grow">
          ${st.versions.filter((v) => v.version !== a.version).map((v) =>
            `<option value="ver:${v.version}">${esc(t("studio.versionOf", { v: v.version, author: agentName(v.author) }))}</option>`).join("")}
          ${others.map((x) => `<option value="art:${esc(x.id)}">${esc(x.title)} · ${esc(agentName(x.source_agent))} (v${x.version})</option>`).join("")}
        </select>
        <button class="btn primary small" id="diffGo">${esc(t("studio.compare"))}</button>
      </div>
      <div id="diffOut"><p class="hint">${esc(t("studio.diffHint"))}</p></div>
    </div>`;
    const runDiff = async () => {
      const val = $("#diffTarget").value;
      if (!val) return;
      try {
        const req = val.startsWith("ver:")
          ? { id: a.id, v1: Number(val.slice(4)), v2: a.version }
          : { a_id: val.slice(4), b_id: a.id };
        const r = await api("/api/artifacts/diff", { body: req });
        $("#diffOut").innerHTML = `<div class="row" style="margin-bottom:8px">
          <span class="chip" style="color:var(--ok)">${esc(t("studio.added", { n: r.added }))}</span>
          <span class="chip" style="color:var(--danger)">${esc(t("studio.removed", { n: r.removed }))}</span>
        </div>${renderDiffView(r.diff)}`;
      } catch (e) { toast(e.message); }
    };
    $("#diffGo").onclick = runDiff;
    if ($("#diffTarget").value) runDiff();
  }
}

function handoffArtifactSheet(aid) {
  const ads = (S.state ? S.state.adapters : []).filter((a) => a.enabled && a.installed);
  const presets = [
    [t("ho.presetReview"), t("ho.presetReviewText")],
    [t("ho.presetImprove"), t("ho.presetImproveText")],
    [t("ho.presetTests"), t("ho.presetTestsText")],
    [t("ho.presetExplain"), t("ho.presetExplainText")],
    [t("ho.presetOptimize"), t("ho.presetOptimizeText")],
  ];
  let mode = "new_session";
  sheet(`<h2>${esc(t("ho.title"))}</h2>
    <p class="hint">${esc(t("ho.hint"))}</p>
    <div class="seg" id="hoMode">
      <button type="button" data-hm="new_session" class="on">${esc(t("ho.modeNew"))}</button>
      <button type="button" data-hm="session">${esc(t("ho.modeSession"))}</button>
      <button type="button" data-hm="room">${esc(t("ho.modeRoom"))}</button>
    </div>
    <div id="hoTarget" style="margin-top:10px"></div>
    <label class="field"><span>${esc(t("ho.presets"))}</span>
      <div class="preset-grid">${presets.map(([lbl], i) => `<button type="button" class="preset" data-pr="${i}">${esc(lbl)}</button>`).join("")}</div>
    </label>
    <label class="field"><span>${esc(t("ho.instrLabel"))}</span>
      <textarea id="hoInstr" rows="3" placeholder="${esc(t("ho.instrPlaceholder"))}">${esc(presets[0][1])}</textarea>
    </label>
    <div class="actions"><button class="btn ghost" id="hoCancel">${esc(t("common.cancel"))}</button><button class="btn primary" id="hoGo">${ICO.send} ${esc(t("ho.send"))}</button></div>`, (el, close) => {
    const drawTarget = () => {
      const box = el.querySelector("#hoTarget");
      if (mode === "new_session") {
        box.innerHTML = `<label class="field"><span>${esc(t("ho.aiLabel"))}</span><select id="hoAd">${ads.map((a) =>
          `<option value="${esc(a.id)}">${esc(a.name)} (${esc(tAdapter(a.vendor))})</option>`).join("")}</select></label>${cwdField(S.state.config.default_cwd)}`;
        bindCwd(box);
      } else if (mode === "session") {
        box.innerHTML = `<label class="field"><span>${esc(t("ho.sessionLabel"))}</span><select id="hoSid">${S.state.sessions.map((s) =>
          `<option value="${esc(s.id)}">${esc(agentName(s.adapter))} · ${esc(s.title || s.id)}</option>`).join("") || `<option value="">${esc(t("ho.noSessions"))}</option>`}</select></label>`;
      } else {
        box.innerHTML = `<label class="field"><span>${esc(t("ho.roomLabel"))}</span><select id="hoRid">${S.state.rooms.map((r) =>
          `<option value="${esc(r.id)}">${esc(r.title)} (${r.agents.map(agentName).join(", ")})</option>`).join("") || `<option value="">${esc(t("ho.noRooms"))}</option>`}</select></label>`;
      }
    };
    drawTarget();
    el.querySelectorAll("#hoMode button").forEach((b) => (b.onclick = () => {
      mode = b.dataset.hm;
      el.querySelectorAll("#hoMode button").forEach((x) => x.classList.toggle("on", x === b));
      drawTarget();
    }));
    el.querySelectorAll("[data-pr]").forEach((b) => (b.onclick = () => {
      el.querySelectorAll("[data-pr]").forEach((x) => x.classList.toggle("on", x === b));
      el.querySelector("#hoInstr").value = presets[Number(b.dataset.pr)][1];
    }));
    el.querySelector("#hoCancel").onclick = close;
    el.querySelector("#hoGo").onclick = async () => {
      const instruction = el.querySelector("#hoInstr").value.trim();
      const body = { target_type: mode, instruction };
      if (mode === "new_session") {
        body.adapter = el.querySelector("#hoAd").value;
        body.cwd = el.querySelector("#cwd").value;
        body.open_pc = S.state.config.open_on_pc;
      } else if (mode === "session") {
        body.target_id = el.querySelector("#hoSid").value;
        if (!body.target_id) return toast(t("ho.pickSessionToast"));
      } else {
        body.target_id = el.querySelector("#hoRid").value;
        if (!body.target_id) return toast(t("ho.pickRoomToast"));
      }
      try {
        const r = await api(`/api/artifacts/${aid}/send`, { body });
        close();
        closeStudio(true);
        toast(t("ho.sentToast"));
        openChat(r.kind, r.id);
      } catch (e) { toast(e.message); }
    };
  });
}

function exportArtifactSheet(a) {
  sheet(`<h2>${esc(t("ex.title"))}</h2>
    ${cwdField(S.state.config.default_cwd)}
    <label class="field"><span>${esc(t("ex.filename"))}</span><input type="text" id="exName" value="${esc(a.title)}"></label>
    <div class="actions"><button class="btn ghost" id="exCancel">${esc(t("common.cancel"))}</button><button class="btn primary" id="exGo">${ICO.download} ${esc(t("common.save"))}</button></div>`, (el, close) => {
    bindCwd(el);
    el.querySelector("#exCancel").onclick = close;
    el.querySelector("#exGo").onclick = async () => {
      try {
        const r = await api(`/api/artifacts/${a.id}/export`, { body: { cwd: el.querySelector("#cwd").value, filename: el.querySelector("#exName").value.trim() } });
        close();
        toast(t("ex.savedToast", { name: r.name }));
      } catch (e) { toast(e.message); }
    };
  });
}

/* ================================================================ ОБЩАЯ ПАМЯТЬ */
async function viewMemory(v) {
  if (!S.state) return needHub(v);
  v.innerHTML = `<div class="page-head"><div><h1>${esc(t("mem.title"))}</h1>
    <p class="lead" style="margin-bottom:0">${esc(t("mem.lead"))}</p></div>
    <button class="btn primary small" id="madd">${ICO.plus} ${esc(t("mem.add"))}</button></div>
    <div class="search-wrap">${ICO.search}<input type="text" id="mq" placeholder="${esc(t("mem.search"))}"></div>
    <div id="mlist" style="margin-top:8px"><p class="hint">${esc(t("common.loading"))}</p></div>
    <h2>${esc(t("mem.exportTitle"))}</h2>
    <p class="hint">${esc(t("mem.exportHint"))}</p>
    <div class="row"><div class="grow" id="mcwd"></div><button class="btn" id="mexp">${ICO.download} ${esc(t("mem.exportBtn"))}</button></div>`;
  $("#mcwd").innerHTML = cwdField(S.state.config.default_cwd);
  bindCwd($("#mcwd"));
  const load = async () => {
    try {
      const items = await api(`/api/memory?q=${encodeURIComponent($("#mq").value)}`);
      $("#mlist").innerHTML = items.length ? items.map((m) => `<div class="memo"><div class="row"><div class="grow">
        ${m.key ? `<span class="k">${esc(m.key)}</span> ` : ""}${esc(m.text)}</div><button class="icon-btn" data-del="${m.id}" aria-label="${esc(t("common.delete"))}">${ICO.close}</button></div>
        <div class="m">${esc(agentName(m.author))} · ${ago(m.ts)}</div></div>`).join("")
        : `<div class="empty"><strong>${esc(t("mem.emptyTitle"))}</strong><p>${esc(t("mem.emptyDesc"))}</p></div>`;
      $("#mlist").querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => { await api(`/api/memory/${b.dataset.del}`, { method: "DELETE" }); load(); }));
    } catch (e) { toast(e.message); }
  };
  let tmr; $("#mq").oninput = () => { clearTimeout(tmr); tmr = setTimeout(load, 260); };
  $("#madd").onclick = () => sheet(`<h2>${esc(t("mem.sheetTitle"))}</h2>
    <label class="field"><span>${esc(t("mem.keyLabel"))}</span><input type="text" id="mk"></label>
    <label class="field"><span>${esc(t("mem.textLabel"))}</span><textarea id="mt" rows="4"></textarea></label>
    <div class="actions"><button class="btn primary" id="ms">${esc(t("common.save"))}</button></div>`, (el, close) => {
    el.querySelector("#ms").onclick = async () => {
      const text = el.querySelector("#mt").value.trim(); if (!text) return;
      await api("/api/memory", { body: { text, key: el.querySelector("#mk").value.trim() } }); close(); load();
    };
  });
  $("#mexp").onclick = async () => {
    try { const r = await api("/api/memory/export", { body: { cwd: $("#cwd").value } }); toast(t("mem.exportedToast", { n: r.files.length })); }
    catch (e) { toast(e.message); }
  };
  load();
}

/* ================================================================ НАСТРОЙКИ И УСТРОЙСТВА */
function drawDevs(box, close) {
  box.innerHTML = S.hubs.length ? S.hubs.map((h) => `<div class="dev ${h.id === S.hubId ? "on" : ""}">
      <div class="grow"><b>${esc(hubName(h))}</b><div class="hint">${esc(h.url)}</div></div>
      ${h.id === S.hubId ? `<span class="hint">${esc(S.state ? t("set.active") : t("conn.offline"))}</span>` : `<button class="btn small" data-use="${h.id}">${esc(t("common.open"))}</button>`}
      <button class="btn small ghost danger" data-del="${h.id}" aria-label="${esc(t("common.delete"))}">${ICO.close}</button></div>`).join("")
    : `<p class="hint">${esc(t("set.noDevices"))}</p>`;
  box.querySelectorAll("[data-use]").forEach((b) => (b.onclick = async () => { close && close(); S.tab = "agents"; await switchHub(b.dataset.use); render(); }));
  box.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => {
    const h = S.hubs.find((x) => x.id === b.dataset.del);
    if (!confirm(t("set.deleteDeviceConfirm", { name: hubName(h) }))) return;
    removeHub(h.id); drawDevs(box, close);
  }));
}

function viewSettings(v) {
  const st = S.state;
  const curLang = I ? I.getPref() : "";
  v.innerHTML = `<h1>${esc(t("set.title"))}</h1>
    <p class="lead">${esc(t("set.lead"))}</p>
    <h2>${esc(t("set.langTitle"))}</h2>
    <div class="seg" id="langSeg">
      <button type="button" data-lang="" class="${curLang === "" ? "on" : ""}">${esc(t("set.langSystem"))}</button>
      <button type="button" data-lang="en" class="${curLang === "en" ? "on" : ""}">${esc(t("set.langEn"))}</button>
      <button type="button" data-lang="uk" class="${curLang === "uk" ? "on" : ""}">${esc(t("set.langUk"))}</button>
      <button type="button" data-lang="ru" class="${curLang === "ru" ? "on" : ""}">${esc(t("set.langRu"))}</button>
    </div>
    <p class="hint">${esc(t("set.langHint"))}</p>
    <div class="devs" id="devs"></div>
    <h2>${esc(t("set.addDevice"))}</h2>
    <label class="field"><span>${esc(t("set.devName"))}</span><input type="text" id="hname" placeholder="${esc(t("set.devNamePlaceholder"))}"></label>
    <label class="field"><span>${esc(t("set.hubUrl"))}</span><input type="url" id="hurl" placeholder="${esc(t("set.hubUrlPlaceholder"))}"></label>
    <label class="field"><span>${esc(t("set.token"))}</span><input type="password" id="htok"></label>
    <div class="row"><button class="btn primary" id="hsave">${esc(t("set.addConnect"))}</button><span class="hint" id="hres"></span></div>
    ${st ? `
    <h2>${esc(t("set.autonomy"))}</h2>
    ${levelSeg(st.config.autonomy)}
    <h2>${esc(t("set.mcpTitle"))}</h2>
    <p class="hint">${esc(t("set.mcpHint"))}</p>
    <div class="kv" id="mcpkv"><span class="hint">${esc(t("set.checking"))}</span></div>
    <div class="row" style="margin-top:10px"><button class="btn" id="mcpReg">${esc(t("set.mcpRegAll"))}</button><button class="btn ghost" id="mcpCheck">${esc(t("set.mcpCheck"))}</button></div>
    <h2>${esc(t("set.cloudTitle"))}</h2>
    <p class="hint">${esc(t("set.cloudHint"))}</p>
    <div class="kv" id="cloudkv"><span class="hint">${esc(t("common.loading"))}</span></div>
    <label class="field"><span>${esc(t("set.cloudAgentId"))}</span><input type="text" id="clAgent" placeholder="agent_01…" autocomplete="off"></label>
    <label class="field"><span>${esc(t("set.cloudEnv"))}</span><input type="text" id="clEnv" placeholder="${esc(t("set.cloudEnvPh"))}" autocomplete="off"></label>
    <label class="field"><span>${esc(t("set.cloudSeed"))}</span><input type="text" id="clSeed" placeholder="sesn_…" autocomplete="off"></label>
    <label class="field"><span>${esc(t("set.cloudApiKey"))}</span><input type="password" id="clKey" placeholder="${esc(t("set.cloudApiKeyPh"))}" autocomplete="off"></label>
    <label class="field"><span>${esc(t("set.cloudRoots"))}</span><textarea id="clRoots" rows="3" placeholder="${esc(t("set.cloudRootsPh"))}"></textarea></label>
    <div class="row"><button class="btn primary" id="clSave">${esc(t("common.save"))}</button><button class="btn" id="clCheck">${esc(t("set.mcpCheck"))}</button><button class="btn ghost" id="clEnvNew">${esc(t("set.cloudCreateEnv"))}</button></div>
    <h2>${esc(t("set.defaultsTitle"))}</h2>
    ${cwdField(st.config.default_cwd)}
    <label class="switch"><input type="checkbox" id="openPc" ${st.config.open_on_pc ? "checked" : ""}> ${esc(t("set.openPcDefault"))}</label>
    <div class="row"><button class="btn" id="csave">${esc(t("common.save"))}</button><button class="btn ghost" id="reload">${esc(t("set.reloadClients"))}</button></div>
    <p class="hint" style="margin-top:18px">${esc(t("set.hubFooter", { ver: st.version, urls: st.pair.urls.join(", ") }))}</p>` : ""}`;
  v.querySelectorAll("#langSeg [data-lang]").forEach((b) => (b.onclick = () => {
    if (I) I.setLang(b.dataset.lang);
  }));
  drawDevs($("#devs"));
  $("#hsave").onclick = async () => {
    const url = normUrl($("#hurl").value), token = $("#htok").value.trim();
    if (!url || !token) { $("#hres").textContent = t("set.needUrlToken"); return; }
    const h = addHub(url, token, $("#hname").value.trim());
    saveHubs();
    $("#hres").textContent = t("set.checking");
    await switchHub(h.id);
    if (S.tab === "settings") render();
  };
  if (!st) return;
  bindCwd(v);
  bindLevel(v);
  const drawMcp = () => {
    $("#mcpkv").innerHTML = (S.mcp || []).map((m) => `<span>${esc(agentName(m.id))}</span><span class="${m.registered ? "ok" : "no"}">${esc(m.registered ? t("set.mcpConnected") : m.supported ? t("set.mcpNotConnected") : t("set.mcpUnsupported"))}</span>`).join("") || `<span class="hint">${esc(t("set.mcpNoClients"))}</span>`;
  };
  const check = async () => { try { S.mcp = await api("/api/mcp/status"); drawMcp(); } catch (e) { toast(e.message); } };
  S.mcp ? drawMcp() : check();
  $("#mcpCheck").onclick = check;
  $("#mcpReg").onclick = async () => {
    $("#mcpkv").innerHTML = `<span class="hint">${esc(t("set.mcpRegistering"))}</span>`;
    try { const r = await api("/api/mcp/register", { body: { adapter: "all" } }); toast(r.map((x) => `${agentName(x.id)}: ${x.ok ? t("common.ok") : t("common.error")}`).join(", "), 4000); }
    catch (e) { toast(e.message); }
    check();
  };
  const drawCloud = (c) => {
    const ag = c.agent || {};
    $("#cloudkv").innerHTML = [
      [t("set.cloudState"), c.ready ? `<span class="ok">${esc(t("set.cloudReady"))}</span>` : `<span class="no">${esc(c.sdk ? t("set.cloudNoAgent") : t("set.cloudNoSdk"))}</span>`],
      [t("set.cloudAgent"), ag.name ? `${esc(ag.name)} · v${esc(ag.version)} · ${esc(ag.model)}` : `<span class="no">${esc(t("set.cloudUnchecked"))}</span>`],
      [t("set.cloudTools"), ag.tools ? esc(ag.tools.join(", ")) : "—"],
      [t("set.cloudEnv"), c.environment_id ? esc(c.environment_id) : `<span class="no">${esc(t("set.cloudNotSet"))}</span>`],
      [t("set.cloudApiKey"), c.has_key ? `<span class="ok">${esc(t("set.cloudKeySaved"))}</span>` : esc(t("set.cloudKeyEnv"))],
      ...(c.last_error ? [[t("set.cloudError"), `<span class="no">${esc(tHub(c.last_error))}</span>`]] : []),
    ].map(([k, val]) => `<span>${esc(k)}</span><span>${val}</span>`).join("");
    $("#clAgent").value = c.agent_id || ""; $("#clEnv").value = c.environment_id || "";
    $("#clSeed").value = c.seed_session || ""; $("#clRoots").value = (c.project_roots || []).join("\n");
    $("#clKey").value = ""; $("#clKey").placeholder = c.has_key ? t("set.cloudApiKeySavedPh") : t("set.cloudApiKeyPh");
  };
  const cloudBody = () => {
    const body = { agent_id: $("#clAgent").value, environment_id: $("#clEnv").value, seed_session: $("#clSeed").value,
                   project_roots: $("#clRoots").value };
    const key = $("#clKey").value;
    if (key) body.api_key = key.trim();
    return body;
  };
  const cloudDo = async (path, body, msg) => {
    try { drawCloud(await api(path, { body })); if (msg) toast(msg); refresh(); }
    catch (e) { toast(e.message, 5000); try { drawCloud(await api("/api/cloud")); } catch (_) { /* хаб старее 0.6 */ } }
  };
  api("/api/cloud").then(drawCloud).catch(() => { $("#cloudkv").innerHTML = `<span class="hint">${esc(t("set.cloudOldHub"))}</span>`; });
  $("#clSave").onclick = () => cloudDo("/api/cloud", cloudBody(), t("set.savedToast"));
  $("#clCheck").onclick = async () => { await api("/api/cloud", { body: cloudBody() }).catch(() => {}); cloudDo("/api/cloud/check", {}, t("set.cloudFoundToast")); };
  $("#clEnvNew").onclick = () => cloudDo("/api/cloud/environment", {}, t("set.cloudEnvCreatedToast"));
  $("#csave").onclick = async () => {
    const cwd = $("#cwd").value;
    const ws = [...new Set([cwd, ...st.config.workspaces])];
    await api("/api/config", { body: { default_cwd: cwd, workspaces: ws, open_on_pc: $("#openPc").checked } });
    toast(t("set.savedToast")); refresh();
  };
  $("#reload").onclick = async () => { await api("/api/adapters/reload", { method: "POST", body: {} }); toast(t("set.reloadedToast")); refresh(); };
}


/* ================================================================ РЕДАКТОР КОМНАТЫ: СОСТАВ, ЦЕПОЧКА, ТАЙМЕРЫ */
const clone = (o) => JSON.parse(JSON.stringify(o));
const curRoom = () => S.state.rooms.find((x) => x.id === S.open.id);
const agentChips = (all, on, attr) => `<div class="pick">${all.map((a) => `<label style="--c:${esc(agentColor(a))}"><input type="checkbox" ${attr}="${esc(a)}" ${on.includes(a) ? "checked" : ""}><span class="dot"></span>${esc(agentName(a))}</label>`).join("")}</div>`;

function editMessageSheet(eid) {
  const el0 = S.events.get(eid); if (!el0) return;
  const text = el0.dataset.text || el0.textContent;
  sheet(`<h2>${esc(t("ed.msgTitle", { id: eid }))}</h2>
    <p class="hint">${esc(t("ed.msgHint"))}</p>
    <label class="field"><textarea id="mt" rows="8">${esc(text)}</textarea></label>
    <div class="actions"><button class="btn ghost danger" id="mdel">${ICO.trash} ${esc(t("common.delete"))}</button><button class="btn primary" id="msave">${esc(t("common.save"))}</button></div>`, (el, close) => {
    const base = `/api/rooms/${S.open.id}/events/${eid}`;
    el.querySelector("#msave").onclick = async () => {
      try { await api(base, { body: { text: el.querySelector("#mt").value } }); close(); toast(t("ed.msgEditedToast")); } catch (e) { toast(e.message); }
    };
    el.querySelector("#mdel").onclick = async () => {
      if (!confirm(t("ed.msgDelConfirm"))) return;
      try { await api(base, { method: "DELETE" }); close(); } catch (e) { toast(e.message); }
    };
  });
}

function turnNowSheet(preset) {
  const r = curRoom(); if (!r) return;
  sheet(`<h2>${esc(t("ed.turnNowTitle"))}</h2>
    <p class="hint">${esc(t("ed.turnNowHint"))}</p>
    ${agentChips(r.agents, preset ? [preset] : [], "data-tn")}
    <label class="field"><span>${esc(t("ed.turnNowMsg"))}</span><textarea id="tnt" rows="3" placeholder="${esc(t("ed.turnNowPh"))}"></textarea></label>
    <div class="actions"><button class="btn primary" id="tngo">${ICO.bolt} ${esc(t("ed.turnNowGo"))}</button></div>`, (el, close) => {
    el.querySelector("#tngo").onclick = async () => {
      const agents = [...el.querySelectorAll("[data-tn]:checked")].map((i) => i.dataset.tn);
      if (!agents.length) return toast(t("ed.turnNowPickToast"));
      try { await api(`/api/rooms/${r.id}/turn`, { body: { agents, text: el.querySelector("#tnt").value } }); close(); } catch (e) { toast(e.message); }
    };
  });
}

function roomEditor(startTab = "members") {
  const r = curRoom(); if (!r) return;
  const opts = clone(r.options || {});
  const ed = {
    tab: startTab,
    agents: [...r.agents],
    roles: clone(opts.roles || {}),
    agentOpts: clone(opts.agent_options || {}),
    chain: clone(opts.chain || { lanes: [{ name: "A", steps: [{ agents: r.agents.slice(0, 1), text: "" }] }], repeat: 1 }),
    chainMode: r.mode === "chain" || (startTab === "chain" && !opts.chain),
    timers: [], templates: [],
  };
  const TABS_ED = [["members", t("ed.tabMembers")], ["chain", t("ed.tabChain")], ["timers", t("ed.tabTimers")]];
  sheet(`<h2>${esc(t("ed.title"))}</h2>
    <div class="seg" id="edTabs">${TABS_ED.map(([k, l]) => `<button type="button" data-t="${k}">${esc(l)}</button>`).join("")}</div>
    <div id="edBody" class="ed-body"></div>
    <div class="actions" id="edActions"><button class="btn ghost" id="edCancel">${esc(t("common.close"))}</button><button class="btn primary" id="edSave">${esc(t("common.save"))}</button></div>`, (el, close) => {
    const body = el.querySelector("#edBody");
    const installed = S.state.adapters.filter((a) => a.enabled && a.installed).map((a) => a.id);

    const harvest = () => {
      if (ed.tab === "members") {
        body.querySelectorAll("[data-agent-opts]").forEach((box) => { ed.agentOpts[box.dataset.agentOpts] = readOptions(box); });
        body.querySelectorAll("[data-role]").forEach((ta) => { ed.roles[ta.dataset.role] = ta.value; });
      } else if (ed.tab === "chain") {
        ed.chain.repeat = +body.querySelector("#chRep").value || 1;
        ed.chainMode = body.querySelector("#chMode").checked;
        body.querySelectorAll("[data-lane]").forEach((laneEl) => {
          const lane = ed.chain.lanes[+laneEl.dataset.lane]; if (!lane) return;
          lane.name = laneEl.querySelector("[data-lname]").value;
          laneEl.querySelectorAll("[data-step]").forEach((stEl) => {
            const st = lane.steps[+stEl.dataset.step]; if (!st) return;
            st.agents = [...stEl.querySelectorAll("[data-sa]:checked")].map((i) => i.dataset.sa);
            st.text = stEl.querySelector("[data-stext]") ? stEl.querySelector("[data-stext]").value : "";
            const kind = stEl.querySelector("[data-wkind]").value, val = stEl.querySelector("[data-wval]").value.trim();
            delete st.delay_min; delete st.at;
            if (kind === "delay" && val) st.delay_min = +val.replace(",", ".");
            if (kind === "at" && val) st.at = val;
          });
        });
      }
    };

    const drawMembers = () => {
      const free = installed.filter((a) => !ed.agents.includes(a));
      body.innerHTML = `<p class="hint">${esc(t("ed.membersHint"))}</p>
        ${ed.agents.map((a, i) => { const ad = adapter(a); return `<div class="member" style="--c:${esc(agentColor(a))}">
          <div class="member-head">${glyph(a)}<b class="grow">${i + 1}. ${esc(agentName(a))}</b>
            <button type="button" class="btn small ghost" data-mv="${i}" data-d="-1" ${i ? "" : "disabled"}>↑</button>
            <button type="button" class="btn small ghost" data-mv="${i}" data-d="1" ${i < ed.agents.length - 1 ? "" : "disabled"}>↓</button>
            <button type="button" class="btn small" data-now="${esc(a)}">${ICO.bolt}</button>
            <button type="button" class="btn small ghost danger" data-rm="${i}" ${ed.agents.length > 1 ? "" : "disabled"}>✕</button></div>
          <details><summary>${esc(t("ed.memberDetails"))}</summary>
            <div data-agent-opts="${esc(a)}">${ad ? optionFields(ad, ed.agentOpts[a] || {}) : ""}</div>
            <label class="field"><span>${esc(t("ed.memberRole"))}</span><textarea rows="2" data-role="${esc(a)}" placeholder="${esc(t("ed.memberRolePh"))}">${esc(ed.roles[a] || "")}</textarea></label>
          </details></div>`; }).join("")}
        ${free.length ? `<div class="row" style="margin-top:10px"><select id="addAg">${free.map((a) => `<option value="${esc(a)}">${esc(agentName(a))}</option>`).join("")}</select><button type="button" class="btn small" id="addAgBtn">${ICO.plus} ${esc(t("ed.addToRoom"))}</button></div>` : ""}`;
      body.querySelectorAll("[data-mv]").forEach((b) => (b.onclick = () => { harvest(); const i = +b.dataset.mv, j = i + +b.dataset.d; [ed.agents[i], ed.agents[j]] = [ed.agents[j], ed.agents[i]]; draw(); }));
      body.querySelectorAll("[data-rm]").forEach((b) => (b.onclick = () => { harvest(); ed.agents.splice(+b.dataset.rm, 1); draw(); }));
      body.querySelectorAll("[data-now]").forEach((b) => (b.onclick = () => { close(); turnNowSheet(b.dataset.now); }));
      const add = body.querySelector("#addAgBtn");
      if (add) add.onclick = () => { harvest(); ed.agents.push(body.querySelector("#addAg").value); draw(); };
    };

    const waitKind = (st) => (st.at ? "at" : st.delay_min ? "delay" : "none");
    const drawChain = () => {
      const c = ed.chain;
      body.innerHTML = `<p class="hint">${esc(t("ed.chainHint"))}</p>
        ${c.lanes.map((ln, li) => `<div class="lane" data-lane="${li}">
          <div class="row"><input type="text" data-lname value="${esc(ln.name)}" style="flex:1" placeholder="${esc(t("ed.laneNamePh"))}">
            <button type="button" class="btn small ghost danger" data-lrm="${li}" ${c.lanes.length > 1 ? "" : "disabled"}>${esc(t("ed.removeLane"))}</button></div>
          ${ln.steps.map((st, si) => `<div class="step" data-step="${si}">
            <div class="row"><b class="num">${esc(t("ed.stepN", { n: si + 1 }))}</b><span class="grow"></span>
              <button type="button" class="btn small ghost" data-smv="${li}:${si}:-1" ${si ? "" : "disabled"}>↑</button>
              <button type="button" class="btn small ghost" data-smv="${li}:${si}:1" ${si < ln.steps.length - 1 ? "" : "disabled"}>↓</button>
              <button type="button" class="btn small ghost danger" data-srm="${li}:${si}">✕</button></div>
            <div class="row">
              <select data-wkind><option value="none" ${waitKind(st) === "none" ? "selected" : ""}>${esc(t("ed.waitNow"))}</option><option value="delay" ${waitKind(st) === "delay" ? "selected" : ""}>${esc(t("ed.waitDelay"))}</option><option value="at" ${waitKind(st) === "at" ? "selected" : ""}>${esc(t("ed.waitAt"))}</option></select>
              <input type="text" data-wval value="${esc(st.at || st.delay_min || "")}" placeholder="${esc(st.at ? "03:00" : t("ed.waitMinPh"))}" ${waitKind(st) === "none" ? "hidden" : ""}></div>
            ${agentChips(ed.agents, st.agents || [], "data-sa")}
            <input type="text" data-stext value="${esc(st.text || "")}" placeholder="${esc(t("ed.stepTextPh"))}">
          </div>`).join("")}
          <div class="row"><button type="button" class="btn small" data-sadd="${li}">${ICO.plus} ${esc(t("ed.addStep"))}</button><button type="button" class="btn small ghost" data-padd="${li}">${esc(t("ed.addPause"))}</button></div>
        </div>`).join("")}
        <div class="row" style="margin:10px 0"><button type="button" class="btn small" id="laneAdd">${ICO.plus} ${esc(t("ed.addLane"))}</button>
          <label class="field" style="margin:0"><span>${esc(t("ed.repeatChain"))}</span><input type="number" id="chRep" min="1" max="20" value="${c.repeat || 1}" style="width:80px"></label></div>
        <label class="switch"><input type="checkbox" id="chMode" ${ed.chainMode ? "checked" : ""}> ${esc(t("ed.chainModeSwitch"))}</label>
        <h3>${esc(t("ed.templates"))}</h3>
        <div class="row"><select id="tplSel" style="flex:1"><option value="">${esc(t("ed.savedChainsPh"))}</option>${ed.templates.map((x) => `<option value="${esc(x.id)}">${esc(x.title)}</option>`).join("")}</select>
          <button type="button" class="btn small" id="tplLoad">${esc(t("ed.load"))}</button><button type="button" class="btn small ghost danger" id="tplDel">✕</button></div>
        <div class="row" style="margin-top:8px"><button type="button" class="btn small" id="tplSave">${esc(t("ed.saveTemplate"))}</button>
          <button type="button" class="btn small primary" id="chRun">${ICO.bolt} ${esc(t("ed.runNow"))}</button></div>`;
      body.querySelectorAll("[data-wkind]").forEach((s) => (s.onchange = () => { const v0 = s.closest(".step").querySelector("[data-wval]"); v0.hidden = s.value === "none"; v0.placeholder = s.value === "at" ? t("ed.waitAtPh") : t("ed.waitMinPh"); }));
      body.querySelectorAll("[data-lrm]").forEach((b) => (b.onclick = () => { harvest(); c.lanes.splice(+b.dataset.lrm, 1); draw(); }));
      body.querySelectorAll("[data-sadd]").forEach((b) => (b.onclick = () => { harvest(); c.lanes[+b.dataset.sadd].steps.push({ agents: [], text: "" }); draw(); }));
      body.querySelectorAll("[data-padd]").forEach((b) => (b.onclick = () => { harvest(); c.lanes[+b.dataset.padd].steps.push({ agents: [], text: "", delay_min: 5 }); draw(); }));
      body.querySelectorAll("[data-srm]").forEach((b) => (b.onclick = () => { harvest(); const [li, si] = b.dataset.srm.split(":").map(Number); c.lanes[li].steps.splice(si, 1); draw(); }));
      body.querySelectorAll("[data-smv]").forEach((b) => (b.onclick = () => { harvest(); const [li, si, d] = b.dataset.smv.split(":").map(Number); const s = c.lanes[li].steps; [s[si], s[si + d]] = [s[si + d], s[si]]; draw(); }));
      body.querySelector("#laneAdd").onclick = () => { harvest(); c.lanes.push({ name: String.fromCharCode(65 + c.lanes.length), steps: [{ agents: [], text: "" }] }); draw(); };
      body.querySelector("#tplLoad").onclick = () => { const x = ed.templates.find((tp) => tp.id === body.querySelector("#tplSel").value); if (!x) return; ed.chain = clone(x.spec); draw(); toast(t("ed.loadedToast", { title: x.title })); };
      body.querySelector("#tplDel").onclick = async () => { const id = body.querySelector("#tplSel").value; if (!id || !confirm(t("ed.delTplConfirm"))) return; await api(`/api/chains/${id}`, { method: "DELETE" }); await loadTemplates(); draw(); };
      body.querySelector("#tplSave").onclick = async () => {
        harvest(); const title = prompt(t("ed.tplNamePrompt"), ""); if (title === null) return;
        try { await api("/api/chains", { body: { title, spec: ed.chain } }); await loadTemplates(); draw(); toast(t("ed.tplSavedToast")); } catch (e) { toast(e.message, 5000); }
      };
      body.querySelector("#chRun").onclick = async () => {
        harvest(); const text = prompt(t("ed.chainRunPrompt"), ""); if (text === null) return;
        try { await save(false); await api(`/api/rooms/${r.id}/chain`, { body: { spec: ed.chain, text } }); close(); toast(t("ed.chainStartedToast")); } catch (e) { toast(e.message, 5000); }
      };
    };

    const fmtTime = (ts) => new Date(ts * 1000).toLocaleString(I ? I.locale() : undefined, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    const drawTimers = () => {
      body.innerHTML = `<p class="hint">${esc(t("ed.timersHint"))}</p>
        <div class="list">${ed.timers.length ? ed.timers.map((tm) => `<div class="dev"><div class="grow">
            <div class="t">${esc(tm.spec.use_chain ? t("ed.roomChain") : tm.spec.agents.map(agentName).join(", "))}${tm.spec.text ? ` — ${esc(tm.spec.text.slice(0, 80))}` : ""}</div>
            <div class="hint">${esc(tm.status === "active" ? t("ed.timerNext", { time: fmtTime(tm.next_at) }) : t("ed.timerDone"))}${tm.spec.every_min ? esc(t("ed.timerEvery", { m: tm.spec.every_min })) : ""}${tm.spec.times ? ` · ${tm.runs}/${tm.spec.times}` : tm.runs ? esc(t("ed.timerRuns", { n: tm.runs })) : ""}</div></div>
            <button type="button" class="btn small ghost danger" data-tdel="${esc(tm.id)}">✕</button></div>`).join("") : `<p class="hint">${esc(t("ed.noTimers"))}</p>`}</div>
        <h3>${esc(t("ed.newTimer"))}</h3>
        ${agentChips(ed.agents, [], "data-ta")}
        <label class="switch"><input type="checkbox" id="tUseChain"> ${esc(t("ed.timerUseChain"))}</label>
        <label class="field"><span>${esc(t("ed.timerMsg"))}</span><textarea id="tText" rows="2" placeholder="${esc(t("ed.timerMsgPh"))}"></textarea></label>
        <div class="seg" id="tWhen"><button type="button" data-w="delay" class="on">${esc(t("ed.timerDelay"))}</button><button type="button" data-w="at">${esc(t("ed.timerAt"))}</button></div>
        <div class="row" style="margin-top:8px"><input type="number" id="tDelay" min="0" value="10" style="width:110px" placeholder="${esc(t("ed.timerMinPh"))}">
          <input type="time" id="tAt" hidden><input type="date" id="tDate" hidden></div>
        <div class="row" style="margin-top:8px"><label class="field" style="margin:0"><span>${esc(t("ed.timerEveryLabel"))}</span><input type="number" id="tEvery" min="0" value="0" style="width:110px"></label>
          <label class="field" style="margin:0"><span>${esc(t("ed.timerTimesLabel"))}</span><input type="number" id="tTimes" min="0" value="0" style="width:110px"></label></div>
        <div class="row" style="margin-top:10px"><button type="button" class="btn primary" id="tAdd">${esc(t("ed.timerSetBtn"))}</button></div>`;
      let when = "delay";
      body.querySelectorAll("#tWhen button").forEach((b) => (b.onclick = () => {
        when = b.dataset.w; body.querySelectorAll("#tWhen button").forEach((x) => x.classList.toggle("on", x === b));
        body.querySelector("#tDelay").hidden = when !== "delay"; body.querySelector("#tAt").hidden = when !== "at"; body.querySelector("#tDate").hidden = when !== "at";
      }));
      body.querySelectorAll("[data-tdel]").forEach((b) => (b.onclick = async () => { await api(`/api/rooms/${r.id}/timers/${b.dataset.tdel}`, { method: "DELETE" }); loadTimers(); }));
      body.querySelector("#tAdd").onclick = async () => {
        const at = body.querySelector("#tAt").value, date = body.querySelector("#tDate").value;
        if (when === "at" && !at) return toast(t("ed.timerNeedTimeToast"));
        const spec = { agents: [...body.querySelectorAll("[data-ta]:checked")].map((i) => i.dataset.ta),
          use_chain: body.querySelector("#tUseChain").checked, text: body.querySelector("#tText").value,
          start: when === "at" ? { at: date ? `${date}T${at}` : at } : { delay_min: +body.querySelector("#tDelay").value || 0 },
          every_min: +body.querySelector("#tEvery").value || 0, times: +body.querySelector("#tTimes").value || 0 };
        try { await api(`/api/rooms/${r.id}/timers`, { body: { spec } }); toast(t("ed.timerSetToast")); loadTimers(); } catch (e) { toast(e.message, 5000); }
      };
    };

    const draw = () => {
      el.querySelectorAll("#edTabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === ed.tab));
      el.querySelector("#edSave").hidden = ed.tab === "timers";
      ({ members: drawMembers, chain: drawChain, timers: drawTimers })[ed.tab]();
    };
    const loadTimers = async () => { try { ed.timers = await api(`/api/rooms/${r.id}/timers`); } catch (e) { toast(e.message); } if (ed.tab === "timers") draw(); };
    const loadTemplates = async () => { try { ed.templates = await api("/api/chains"); } catch (e) { ed.templates = []; } };
    const save = async (closeAfter = true) => {
      harvest();
      const chainUsed = ed.chain.lanes.some((ln) => ln.steps.some((s) => (s.agents || []).length));
      const options = { ...opts, roles: ed.roles, agent_options: ed.agentOpts };
      if (chainUsed) {
        ed.chain.lanes.forEach((ln) => ln.steps.forEach((s) => { s.agents = (s.agents || []).filter((a) => ed.agents.includes(a)); }));
        options.chain = ed.chain;
      }
      const body2 = { agents: ed.agents, options };
      if (ed.chainMode && chainUsed) body2.mode = "chain";
      else if (r.mode === "chain" && !ed.chainMode) body2.mode = "round";
      const out = await api(`/api/rooms/${r.id}/settings`, { body: body2 });
      upsert(S.state.rooms, out); chatHeader();
      if (closeAfter) { close(); toast(t("ed.roomSavedToast")); }
    };
    el.querySelectorAll("#edTabs button").forEach((b) => (b.onclick = () => { harvest(); ed.tab = b.dataset.t; draw(); }));
    el.querySelector("#edCancel").onclick = close;
    el.querySelector("#edSave").onclick = () => save().catch((e) => toast(e.message, 5000));
    S.onTimers = () => { if (document.body.contains(el)) loadTimers(); else S.onTimers = null; };
    draw();
    loadTimers();
    loadTemplates().then(() => { if (ed.tab === "chain") { harvest(); draw(); } });
  });
}

/* ================================================================ ЧАТ: СЕССИЯ ИЛИ КОМНАТА */
async function refreshChatArtCount() {
  const o = S.open;
  const badge = $("#chatArtCount");
  if (!o || !badge) return;
  try {
    const list = await api(`/api/artifacts?scope=${encodeURIComponent(`${o.kind}:${o.id}`)}`);
    S.chatArtCount = list.length;
    badge.hidden = !list.length;
    badge.textContent = String(list.length);
  } catch (e) { badge.hidden = true; }
}

async function openChat(kind, id) {
  S.open = { kind, id };
  S.events.clear();
  S.typing = "";
  $("#log").textContent = "";
  $("#typing").textContent = "";
  $("#toBottom").hidden = true;
  input.value = localStorage.getItem(draftKey()) || ""; fitInput();
  const chat = $("#chat");
  chat.classList.remove("closing");
  chat.hidden = false;
  $("#chatTasks").hidden = true;
  if (native && native.setBackHandler) native.setBackHandler(true);
  stream();
  refreshChatArtCount();
  await loadChat(true);
}

async function loadChat(toEnd) {
  const o = S.open; if (!o || !S.state) return;
  try {
    const d = await api(o.kind === "s" ? `/api/sessions/${o.id}` : `/api/rooms/${o.id}`);
    if (S.open !== o) return;
    if (o.kind === "s") { upsert(S.state.sessions, d.session); trackLive(d.session); } else upsert(S.state.rooms, d.room);
    chatHeader();
    d.events.forEach((ev) => putEvent(ev, false));
    if (o.kind === "r") drawTasks(d.tasks);
    if (toEnd) toBottom();
    tick();
  } catch (e) { toast(e.message); }
}

function toBottom() { const log = $("#log"); log.scrollTop = log.scrollHeight; $("#toBottom").hidden = true; }
function upsert(list, item) { const i = list.findIndex((x) => x.id === item.id); if (i >= 0) list[i] = item; else list.unshift(item); }

function closeChat() {
  const chat = $("#chat");
  S.open = null;
  chat.classList.add("closing");
  setTimeout(() => { chat.hidden = true; chat.classList.remove("closing"); }, 185);
  if (native && native.setBackHandler) native.setBackHandler(false);
  stream(); render(false);
}

window.harnessBack = () => {
  const bg = [...document.querySelectorAll(".sheet-bg")].pop();
  if (bg) { bg.click(); return true; }
  if (!$("#studio").hidden) { closeStudio(); return true; }
  if (!$("#chat").hidden) { closeChat(); return true; }
  return false;
};

function chatHeader() {
  const o = S.open; if (!o) return;
  const tools = $("#chatTools");
  if (o.kind === "s") {
    const s = S.state.sessions.find((x) => x.id === o.id); if (!s) return;
    $("#chatGlyph").innerHTML = glyph(s.adapter);
    $("#chatTitle").textContent = s.title || agentName(s.adapter);
    $("#chatSub").textContent = `${agentName(s.adapter)} · ${statusLabel(s.status)}`;
    const lv = levelOf(s);
    tools.innerHTML = `${s.status === "running" || s.status === "queued" ? `<button class="btn small danger" data-a="stop">${ICO.stop} ${esc(t("chat.stop"))}</button>` : ""}
      <button class="btn small lv-${lv}" data-a="opts">${ICO.shield} ${esc(levelName(lv))}</button>
      <button class="btn small" data-a="viewer">${ICO.monitor} ${esc(t("chat.windowPc"))}</button>
      <button class="btn small" data-a="native">${ICO.terminal} ${esc(t("chat.inClient"))}</button>
      <button class="btn small" data-a="rename">${ICO.edit} ${esc(t("chat.rename"))}</button>
      <button class="btn small ghost danger" data-a="del">${ICO.trash} ${esc(t("common.delete"))}</button>`;
  } else {
    const r = S.state.rooms.find((x) => x.id === o.id); if (!r) return;
    $("#chatGlyph").innerHTML = `<span class="glyphs">${r.agents.map(glyph).join("")}</span>`;
    $("#chatTitle").textContent = r.title;
    $("#chatSub").textContent = `${modeLabel(r.mode)} · ${r.status === "running" ? t("coop.running") : t("chat.roomWaiting")}`;
    tools.innerHTML = `${r.status === "running" ? `<button class="btn small danger" data-a="stop">${ICO.stop} ${esc(t("chat.stopAll"))}</button>` : ""}
      <button class="btn small primary" data-a="editor">${ICO.edit} ${esc(t("chat.editor"))}</button>
      <button class="btn small" data-a="turnnow">${ICO.bolt} ${esc(t("chat.turnNow"))}</button>
      <button class="btn small" data-a="tasks">${ICO.tasks} ${esc(t("chat.tasks"))}</button>
      <button class="btn small" data-a="viewer">${ICO.monitor} ${esc(t("chat.feedPc"))}</button>
      <button class="btn small" data-a="memory">${ICO.download} ${esc(t("chat.memToFiles"))}</button>
      <button class="btn small" data-a="rename">${ICO.edit} ${esc(t("chat.rename"))}</button>
      <button class="btn small ghost danger" data-a="del">${ICO.trash} ${esc(t("common.delete"))}</button>`;
  }
  tools.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => chatAction(b.dataset.a)));
}

function chatArtifactsDrawer() {
  const o = S.open; if (!o) return;
  const scope = `${o.kind}:${o.id}`;
  sheet(`<h2>${esc(t("chat.drawerTitle"))}</h2>
    <div class="row" style="margin-bottom:10px">
      <button class="btn small primary" id="caExtr">${ICO.spark} ${esc(t("chat.drawerExtract"))}</button>
      <button class="btn small" id="caAll">${ICO.layers} ${esc(t("chat.drawerAll"))}</button>
    </div>
    <div id="caList"><p class="hint">${esc(t("common.loading"))}</p></div>`, async (el, close) => {
    const load = async () => {
      try {
        const items = await api(`/api/artifacts?scope=${encodeURIComponent(scope)}`);
        const box = el.querySelector("#caList");
        box.innerHTML = items.length ? `<div class="list">${items.map((a) => `
          <div class="dev">
            ${glyph(a.source_agent)}
            <div class="grow"><div class="t">${esc(a.title)}</div><div class="hint">${esc(kindLabel(a.kind))} · v${a.version} · ${ago(a.updated)}</div></div>
            <button class="btn small" data-ca-open="${esc(a.id)}">${esc(t("common.open"))}</button>
            <button class="btn small primary" data-ca-send="${esc(a.id)}">${esc(t("art.handoff"))}</button>
          </div>`).join("")}</div>`
          : `<div class="empty"><strong>${esc(t("chat.drawerEmptyTitle"))}</strong><p>${esc(t("chat.drawerEmptyDesc"))}</p></div>`;
        box.querySelectorAll("[data-ca-open]").forEach((b) => (b.onclick = () => { close(); openStudio(b.dataset.caOpen); }));
        box.querySelectorAll("[data-ca-send]").forEach((b) => (b.onclick = () => { close(); handoffArtifactSheet(b.dataset.caSend); }));
      } catch (e) { toast(e.message); }
    };
    el.querySelector("#caExtr").onclick = async () => {
      const r = await api("/api/artifacts/extract", { body: { scope } });
      toast(r.count ? t("chat.drawerExtracted", { n: r.count }) : t("chat.drawerNoBlocks"));
      refreshChatArtCount(); load();
    };
    el.querySelector("#caAll").onclick = () => { close(); closeChat(); S.tab = "artifacts"; render(); };
    load();
  });
}

function attachArtifactToComposer() {
  sheet(`<h2>${esc(t("chat.attachTitle"))}</h2>
    <p class="hint">${esc(t("chat.attachHint"))}</p>
    <div id="attList"><p class="hint">${esc(t("common.loading"))}</p></div>`, async (el, close) => {
    try {
      const items = await api("/api/artifacts?limit=50");
      const box = el.querySelector("#attList");
      box.innerHTML = items.length ? `<div class="list">${items.map((a) => `
        <button class="item" data-att="${esc(a.id)}">
          ${glyph(a.source_agent)}
          <div class="grow"><div class="t">${esc(a.title)}</div><div class="s">${esc(agentName(a.source_agent))} · ${esc(kindLabel(a.kind))} · v${a.version}</div></div>
        </button>`).join("")}</div>`
        : `<div class="empty"><strong>${esc(t("art.emptyTitle"))}</strong><p>${esc(t("chat.attachEmptyDesc"))}</p></div>`;
      box.querySelectorAll("[data-att]").forEach((b) => (b.onclick = async () => {
        try {
          const d = await api(`/api/artifacts/${b.dataset.att}`);
          const a = d.artifact;
          const lang = a.language || (a.kind === "markdown" ? "" : a.kind);
          const snippet = a.kind === "image"
            ? t("chat.attachImageRef", { title: a.title, id: a.id, agent: agentName(a.source_agent) })
            : `${t("chat.attachTextRef", { title: a.title, agent: agentName(a.source_agent), v: a.version })}\n\`\`\`${lang}\n${a.content.slice(0, 12000)}\n\`\`\``;
          input.value = (input.value ? input.value + "\n\n" : "") + snippet;
          input.dispatchEvent(new Event("input"));
          close();
          input.focus();
        } catch (e) { toast(e.message); }
      }));
    } catch (e) { toast(e.message); }
  });
}

async function chatAction(a) {
  const o = S.open; const base = o.kind === "s" ? `/api/sessions/${o.id}` : `/api/rooms/${o.id}`;
  try {
    if (a === "viewer") { await api(base + "/open", { body: { how: "viewer" } }); toast(t("chat.viewerOpened")); }
    else if (a === "native") { await api(base + "/open", { body: { how: "native" } }); toast(t("chat.nativeOpened")); }
    else if (a === "stop") { await api(base + "/stop", { body: {} }); }
    else if (a === "del") { if (confirm(t("chat.deleteConfirm"))) { await api(base, { method: "DELETE" }); closeChat(); } }
    else if (a === "tasks") { const tk = $("#chatTasks"); tk.hidden = !tk.hidden; if (!tk.hidden) loadTasks(); }
    else if (a === "memory") { const r = await api(base + "/export-memory", { body: {} }); toast(t("chat.memExported", { n: r.files.length })); }
    else if (a === "opts") sessionOptions();
    else if (a === "editor") roomEditor();
    else if (a === "turnnow") turnNowSheet();
    else if (a === "rename") renameSheet();
  } catch (e) { toast(e.message); }
}

function renameSheet() {
  const o = S.open;
  const item = (o.kind === "s" ? S.state.sessions : S.state.rooms).find((x) => x.id === o.id);
  sheet(`<h2>${esc(t("chat.renameTitle"))}</h2><label class="field"><input type="text" id="nm" value="${esc(item.title || "")}"></label>
    <div class="actions"><button class="btn primary" id="save">${esc(t("common.save"))}</button></div>`, (el, close) => {
    el.querySelector("#save").onclick = async () => {
      const title = el.querySelector("#nm").value.trim(); if (!title) return;
      try { await api(o.kind === "s" ? `/api/sessions/${o.id}/options` : `/api/rooms/${o.id}/settings`, { body: { title } }); close(); refresh(); }
      catch (e) { toast(e.message); }
    };
  });
}

async function allowAndRetry() {
  const o = S.open; if (!o || !confirm(fullWarning())) return;
  const item = (o.kind === "s" ? S.state.sessions : S.state.rooms).find((x) => x.id === o.id);
  const options = { ...item.options, autonomy: "full" };
  try {
    await api(o.kind === "s" ? `/api/sessions/${o.id}/options` : `/api/rooms/${o.id}/settings`, { body: { options } });
    item.options = options; chatHeader();
    await sendText(t("chat.allowPrompt"));
  } catch (e) { toast(e.message); }
}

function retryLast() {
  const last = [...$("#log").querySelectorAll(".msg.user")].pop();
  if (last) sendText(last.dataset.text).catch((e) => toast(e.message));
}

const sendText = (text) => api(`${S.open.kind === "s" ? "/api/sessions/" : "/api/rooms/"}${S.open.id}/send`, { body: { text } });

function sessionOptions() {
  const s = S.state.sessions.find((x) => x.id === S.open.id); const a = adapter(s.adapter);
  sheet(`<h2>${esc(t("chat.sessOptsTitle"))}</h2>${a.autonomy ? levelSelect((s.options || {}).autonomy) : ""}${cwdField(s.cwd)}${optionFields(a, s.options)}
    <label class="switch"><input type="checkbox" id="reset"> ${esc(t("chat.sessReset"))}</label>
    <div class="actions"><button class="btn primary" id="save">${esc(t("common.save"))}</button></div>`, (el, close) => {
    bindCwd(el);
    el.querySelector("#save").onclick = async () => {
      const opts = readOptions(el);
      if ((opts.autonomy === "full" || dangerous(a, opts)) && !confirm(fullWarning())) return;
      try { await api(`/api/sessions/${s.id}/options`, { body: { options: opts, cwd: el.querySelector("#cwd").value, reset: el.querySelector("#reset").checked } }); close(); toast(t("set.savedToast")); }
      catch (e) { toast(e.message); }
    };
  });
}

async function loadTasks() { try { const d = await api(`/api/rooms/${S.open.id}`); drawTasks(d.tasks); } catch (e) { /* молча */ } }
const taskStatusLabel = (s) => (["open", "in_progress", "done", "failed"].includes(s) ? t("task." + s) : s);

function drawTasks(tasks) {
  if (!tasks || !tasks.length) {
    $("#chatTasks").innerHTML = `<p class="hint" style="margin:0">${esc(t("chat.tasksEmpty"))}</p>`;
    return;
  }
  const done = tasks.filter((tk) => tk.status === "done").length;
  const pct = Math.round((done / tasks.length) * 100);
  $("#chatTasks").innerHTML = `
    <div class="tasks-summary">
      <b class="num">${done}/${tasks.length}</b>
      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
      <span class="hint num">${pct}%</span>
    </div>
    ${tasks.map((tk) => `<div class="task ${esc(tk.status)}"><span class="st">${esc(taskStatusLabel(tk.status))}</span>
      <span class="grow">#${tk.id} ${esc(tk.title)}${tk.assignee ? ` <span class="hint">· ${esc(agentName(tk.assignee))}</span>` : ""}</span></div>`).join("")}`;
}

function putEvent(ev, isLive = false) {
  const log = $("#log");
  const stick = log.scrollHeight - log.scrollTop - log.clientHeight < 90;
  let el = S.events.get(ev.id);
  const created = !el;
  if (!el) {
    el = document.createElement("div"); S.events.set(ev.id, el); el.dataset.id = ev.id;
    let next = null;
    for (let n = log.lastElementChild; n && +n.dataset.id > ev.id; n = n.previousElementSibling) next = n;
    log.insertBefore(el, next);
  }
  const open = el.querySelector("details[open]");
  const streaming = Boolean(ev.meta && ev.meta.streaming);
  el.className = `msg ${ev.role}${streaming ? " streaming" : ""}${created && isLive ? " fresh" : ""}`;
  el.style.setProperty("--c", agentColor(ev.agent));
  if (ev.role === "user") {
    el.dataset.text = ev.text;
    el.innerHTML = `${ev.agent && ev.agent !== "user" ? `<div class="who">${esc(t("chat.fromWho", { who: ev.agent === "pc" ? t("common.pc") : agentName(ev.agent) }))}</div>` : ""}${esc(ev.text)}`;
  } else if (ev.role === "assistant") {
    el.innerHTML = `<div class="who"><span>${esc(agentName(ev.agent))}</span><button type="button" class="copy" data-copy="msg">${ICO.copy} ${esc(t("common.copy"))}</button></div>${md(ev.text, { agent: ev.agent })}`;
    el.dataset.text = ev.text;
  } else if (ev.role === "note") {
    el.innerHTML = `<div class="who">${esc(t("chat.noteOf", { agent: agentName(ev.agent) }))}</div>${md(ev.text, { agent: ev.agent })}`;
  } else if (ev.role === "tool") {
    el.innerHTML = `${ICO.wrench} <b>${esc((ev.meta && ev.meta.tool) || t("chat.toolFallback"))}</b> <span>${esc(ev.text)}</span>`;
  } else if (ev.role === "thinking") {
    el.innerHTML = `<details><summary>${esc(t("chat.thinking", { agent: agentName(ev.agent) }))}</summary><div style="margin-top:4px;white-space:pre-wrap">${esc(ev.text)}</div></details>`;
  } else {
    el.textContent = tHub(ev.text);
    const artIds = (ev.meta && ev.meta.artifacts) || (ev.meta && ev.meta.artifact_id ? [ev.meta.artifact_id] : []);
    if (artIds.length) {
      const wrap = document.createElement("div");
      wrap.innerHTML = artIds.map((id, idx) =>
        `<button type="button" class="inline-art-chip" data-open-art="${esc(id)}">${ICO.layers} ${esc(t("chat.artChip"))}${artIds.length > 1 ? ` #${idx + 1}` : ""}</button>`).join(" ");
      el.appendChild(wrap);
    }
  }
  if (open) el.querySelector("details").open = true;
  if (S.open && S.open.kind === "r" && ["user", "assistant", "note"].includes(ev.role) && !streaming) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "msg-edit"; b.dataset.editMsg = ev.id; b.title = t("chat.editOrDelete");
    b.innerHTML = ICO.edit + (ev.meta && ev.meta.edited ? esc(t("chat.edited")) : "");
    el.appendChild(b);
  }
  if (ev.role === "error" || (ev.meta && ev.meta.needs_autonomy)) {
    const bar = document.createElement("div");
    bar.className = "fix";
    bar.innerHTML = (ev.meta && ev.meta.needs_autonomy ? `<button type="button" class="btn small primary" data-fix="allow">${esc(t("chat.allowAndRetry"))}</button>` : "")
      + (ev.role === "error" ? `<button type="button" class="btn small" data-fix="retry">${esc(t("common.retry"))}</button>` : "");
    el.appendChild(bar);
  }
  if (stick) log.scrollTop = log.scrollHeight;
  else $("#toBottom").hidden = false;
}

$("#log").addEventListener("click", async (e) => {
  const artBtn = e.target.closest("[data-open-art]");
  if (artBtn) return openStudio(artBtn.dataset.openArt);

  const blk = e.target.closest("[data-block]");
  if (blk) {
    const box = blk.closest(".code");
    const content = box.querySelector("pre code").textContent;
    const lang = box.dataset.lang || "";
    const kind = box.dataset.kind || "code";
    const title = box.dataset.title || `${kindLabel(kind) || t("common.snippet")}${lang ? ` (${lang})` : ""}`;
    const source_agent = box.dataset.agent || "user";
    const scope = S.open ? `${S.open.kind}:${S.open.id}` : "";
    if (blk.dataset.block === "open") {
      openStudio("", { id: "", title, kind, language: lang, content, source_agent, scope, version: 1, lines: content.split("\n").length, size: content.length });
    } else {
      try {
        const saved = await api("/api/artifacts", { body: { title, kind, language: lang, content, source_agent, scope } });
        toast(t("chat.savedArtToast", { title: saved.title }));
        refreshChatArtCount();
      } catch (err) { toast(err.message); }
    }
    return;
  }

  const me = e.target.closest("[data-edit-msg]");
  if (me) return editMessageSheet(+me.dataset.editMsg);
  const c = e.target.closest("[data-copy]");
  if (c) return copyText(c.dataset.copy === "code" ? c.closest(".code").querySelector("pre code").textContent : c.closest(".msg").dataset.text, c);
  const f = e.target.closest("[data-fix]");
  if (f) (f.dataset.fix === "allow" ? allowAndRetry : retryLast)();
});

$("#log").addEventListener("scroll", () => { const l = $("#log"); $("#toBottom").hidden = l.scrollHeight - l.scrollTop - l.clientHeight < 200; });
$("#toBottom").onclick = toBottom;
$("#chatArtBtn").onclick = chatArtifactsDrawer;
$("#attachArt").onclick = attachArtifactToComposer;

/* ================================================================ ВВОД */
const input = $("#input");
const draftKey = () => (S.open ? `bfh.draft.${S.open.id}` : "");
function fitInput() { input.style.height = "auto"; input.style.height = input.value ? Math.min(input.scrollHeight, 150) + "px" : ""; }
input.addEventListener("input", () => { fitInput(); if (S.open) localStorage.setItem(draftKey(), input.value); });
input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !("ontouchstart" in window)) { e.preventDefault(); $("#composer").requestSubmit(); } });
$("#composer").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || !S.open) return;
  const key = draftKey();
  input.value = ""; fitInput(); localStorage.removeItem(key);
  try { await sendText(text); toBottom(); }
  catch (err) { toast(err.message); input.value = text; fitInput(); localStorage.setItem(key, text); }
});
$("#chatBack").onclick = closeChat;
$("#mic").onclick = () => {
  if (native && native.startVoice) { $("#mic").classList.add("rec"); native.startVoice(); }
  else toast(t("chat.voiceWebOnly"));
};
window.onVoiceResult = (text) => {
  $("#mic").classList.remove("rec");
  if (text) { input.value = (input.value ? input.value + " " : "") + text; input.dispatchEvent(new Event("input")); input.focus(); }
};
window.onOpenChat = (kind, id) => {
  if (S.open && S.open.id === id) return;
  if (!S.state) return void setTimeout(() => window.onOpenChat(kind, id), 500);
  openChat(kind, id);
};
window.onPairing = (url, token, name) => {
  const h = addHub(url, token, name);
  saveHubs();
  switchHub(h.id).then(() => { if (S.tab === "settings") render(); });
  toast(t("hub.connectedToast", { name: hubName(h) }));
};

$("#conn").onclick = () => sheet(`<h2>${esc(t("chat.devicesTitle"))}</h2><div class="devs" id="sdevs"></div>
  <div class="actions"><button class="btn" id="sadd">${esc(t("set.addDevice"))}</button></div>`, (el, close) => {
  drawDevs(el.querySelector("#sdevs"), close);
  el.querySelector("#sadd").onclick = () => { close(); S.tab = "settings"; render(); };
});

document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => {
  if (S.tab === b.dataset.tab) return;
  S.tab = b.dataset.tab;
  render(true);
}));
document.addEventListener("visibilitychange", () => { if (!document.hidden) { stream(); refresh().then(() => loadChat()); } });

if (I) {
  I.onChange(() => {
    setConn(Boolean(S.state));
    render(false);
    if (S.open) { chatHeader(); tick(); }
    if (S.studio) drawStudio();
  });
}

loadConn();
moveTabIndicator();
refresh().then(() => {
  stream();
  if (S.state) api("/api/mcp/status").then((m) => { S.mcp = m; if (S.tab === "agents") render(false); }).catch(() => {});
});
