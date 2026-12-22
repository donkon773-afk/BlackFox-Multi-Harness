/* BlackFox Приложения — что из программ BlackFox запущено на ПК и кнопка «Открыть».
   Хаб и токен берёт из того же localStorage, что app.js. Пока хаб не умеет приложения
   (старая версия), кнопки в шапке нет и лишних запросов тоже. */
(() => {
  "use strict";
  const I = window.BF_I18N;
  const t = window.t || ((k) => k);
  const tHub = window.tHub || ((s) => s);
  const A = { on: false, checked: "", apps: null, inbox: null, ask: "", busy: "", errors: {}, sig: {}, es: null, timer: 0, back: null };

  // ------------------------------------------------------------ связь с хабом
  function hub() {
    let hubs = [];
    try { hubs = JSON.parse(localStorage.getItem("bfh.hubs") || "[]"); } catch (e) { /* пусто */ }
    const h = hubs.find((x) => x.id === localStorage.getItem("bfh.active")) || hubs[0];
    return h && h.url && h.token ? { url: String(h.url).replace(/\/+$/, ""), token: h.token, name: h.name || "" } : null;
  }

  async function api(path, body) {
    const h = hub();
    if (!h) throw new Error(t("ap.noHub"));
    const r = await fetch(h.url + "/api/apps" + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Harness-Token": h.token, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    }).catch(() => { throw new Error(t("ap.noLink")); });
    const d = await r.json().catch(() => null);
    if (!r.ok) throw new Error((d && d.error && tHub(d.error)) || t("ap.status", { code: r.status }));
    return d;
  }

  /** Умеет ли выбранный хаб приложения. Спрашивает открытый адрес, поэтому старый хаб не ругается. */
  async function check() {
    const h = hub();
    if (!h || document.hidden) return;
    if (A.checked !== h.url) {  // выбрали другой ПК: прежние данные не его
      A.checked = h.url;
      A.on = false; A.apps = null; A.inbox = null; A.sig = {}; A.errors = {}; A.ask = "";
      grid.textContent = "";
    }
    try {
      const d = await (await fetch(h.url + "/api/health")).json();
      A.on = Array.isArray(d.features) && d.features.includes("apps");
      if (A.on) await loadInbox();
    } catch (e) { /* хаб спит: попробуем позже */ }
    btn.hidden = !A.on;
    if (btn.parentElement) btn.parentElement.classList.toggle("ap-fit", A.on);
    if (!A.on && !panel.hidden) close();
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ------------------------------------------------------------ каркас
  const panel = document.createElement("section");
  panel.className = "ap-panel"; panel.id = "appsPanel"; panel.hidden = true;
  panel.setAttribute("role", "dialog"); panel.setAttribute("aria-modal", "true"); panel.setAttribute("aria-labelledby", "apTitle");
  panel.innerHTML = `
    <div class="ap-head"><div>
      <button type="button" class="icon-btn ap-close" data-i18n-aria="ap.close">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
      </button>
      <div class="grow"><h2 class="title" id="apTitle" data-i18n="ap.title"></h2><div class="sub" aria-live="polite">${t("ap.looking")}</div></div>
    </div></div>
    <div class="ap-body"><div class="ap-reqs"></div><div class="ap-grid"></div><div class="ap-more"></div></div>`;
  document.body.appendChild(panel);
  const $ = (sel) => panel.querySelector(sel);
  const grid = $(".ap-grid"), reqs = $(".ap-reqs"), more = $(".ap-more"), sub = $(".sub");

  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "icon-btn ap-open"; btn.dataset.i18nTitle = "ap.title"; btn.hidden = true;
  btn.innerHTML = `<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/><path d="M17.25 14v6.5M14 17.25h6.5"/></svg><em class="ap-badge" hidden>0</em>`;
  btn.onclick = open;
  const brand = document.querySelector(".brand");
  if (brand) brand.appendChild(btn);
  if (I) { I.applyDom(panel); if (brand) I.applyDom(brand); }

  function open() {
    A.back = document.activeElement;
    panel.hidden = false;
    $(".ap-close").focus({ preventScroll: true });
    refresh(); stream();
    A.timer = setInterval(() => { if (!document.hidden) refresh(); }, 5000);
  }
  function close() {
    panel.hidden = true; A.ask = "";
    clearInterval(A.timer);
    if (A.es) { A.es.close(); A.es = null; }
    if (A.back && A.back.focus) A.back.focus({ preventScroll: true });
  }
  $(".ap-close").onclick = close;
  // «Назад» на телефоне и Escape: сначала вопрос на карточке, потом весь экран
  function back() {
    if (panel.hidden) return false;
    if (A.ask) { A.ask = ""; draw(); } else close();
    return true;
  }
  const prev = window.harnessBack;
  window.harnessBack = () => back() || (prev ? prev() : false);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && back()) e.stopPropagation(); }, true);

  function stream() {
    const h = hub();
    if (A.es || !h || !window.EventSource) return;
    A.es = new EventSource(`${h.url}/api/stream?scopes=apps&token=${encodeURIComponent(h.token)}`);
    A.es.onmessage = () => refresh();
  }

  // ------------------------------------------------------------ данные
  async function loadInbox() {
    A.inbox = await api("/requests");
    const n = A.inbox.pending.length, badge = btn.querySelector(".ap-badge");
    badge.hidden = !n; badge.textContent = n;
    btn.setAttribute("aria-label", n ? t("ap.titleN", { n }) : t("ap.title"));
  }

  async function refresh() {
    try {
      const [apps] = await Promise.all([api(""), loadInbox()]);
      A.apps = apps;
      const h = hub(), run = apps.filter((a) => a.state === "running").length;
      sub.textContent = `${h && h.name ? h.name + " · " : ""}${t("ap.count", { n: run, all: apps.length })}`;
    } catch (e) { sub.textContent = e.message; }
    draw();
  }

  async function launch(app, confirm) {
    A.ask = ""; A.busy = app.id; delete A.errors[app.id]; draw();
    try { await api(`/${app.id}/launch`, confirm ? { confirm: true } : {}); }
    catch (e) { A.errors[app.id] = e.message; }
    A.busy = "";
    refresh();
  }

  async function decide(id, approve) {
    reqs.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try {
      const r = await api(`/requests/${id}/decide`, { approve });
      if (r.status === "failed") A.errors[r.app] = tHub(r.error);
    } catch (e) { sub.textContent = e.message; }
    A.sig.reqs = "";
    refresh();
  }

  // ------------------------------------------------------------ отрисовка
  const STATE = {
    running: ["ok", "ap.running"], stopped: ["", "ap.stopped"],
    foreign: ["warn", "ap.foreign"], missing: ["bad", "ap.missing"],
  };

  /** Панель подключена общим токеном: открыть программу хаб ей не даст. Старый хаб про это не сообщает. */
  const guest = () => !!A.inbox && A.inbox.owner === false;

  function foot(a) {
    const err = A.errors[a.id] ? `<p class="ap-err">${esc(A.errors[a.id])}</p>` : "";
    if (A.busy === a.id) return `<button type="button" class="ap-btn primary" disabled>${t("ap.opening")}</button>`;
    if (A.ask === a.id) {
      return `<p>${t("ap.ask")}</p>
        <button type="button" class="ap-btn primary" data-yes>${t("ap.open")}</button><button type="button" class="ap-btn" data-no>${t("ap.cancel")}</button>`;
    }
    if (a.can_launch && guest() && !a.agent) return `${err}<span class="ap-hint">${t("ap.inLink")}</span>`;
    if (a.can_launch) return `${err}<button type="button" class="ap-btn primary" data-open>${t("ap.openPc")}</button>`;
    if (a.state === "running") return err + (a.protected ? `<span class="ap-hint">${t("ap.service")}</span>` : "");
    return `${err}<span class="ap-hint">${esc(tHub(a.reason))}</span>`;
  }

  function card(a, i) {
    let el = grid.querySelector(`[data-app="${a.id}"]`);
    if (!el) {
      el = document.createElement("article");
      el.dataset.app = a.id;
      el.style.setProperty("--i", Math.min(i, 6));
      el.innerHTML = `<div class="ap-top"><span class="ap-glyph" aria-hidden="true"></span><div class="ap-name"><div class="ap-line"></div><div class="ap-state"></div></div></div>
        <div class="ap-about"></div><div class="ap-foot"></div>`;
      grid.appendChild(el);
    }
    // карточка меняется на месте: иначе каждые пять секунд терялся бы фокус и мигал список
    const f = foot(a), sig = JSON.stringify([a.title, a.about, a.color, a.glyph, a.state, a.port, a.health, f, I && I.getLang()]);
    if (A.sig[a.id] === sig) return el;
    A.sig[a.id] = sig;
    const [tone, text] = a.state === "running" && a.health === false ? ["warn", "ap.noAnswer"] : STATE[a.state] || ["", a.state];
    el.className = "ap-card" + (a.state === "running" ? " running" : "");
    if (/^#[0-9a-f]{6}$/i.test(a.color)) el.style.setProperty("--c", a.color);
    el.querySelector(".ap-glyph").textContent = a.glyph || a.title.slice(0, 1);
    el.querySelector(".ap-line").innerHTML = `<b>${esc(a.title)}</b>${a.port ? `<span class="ap-port">:${esc(a.port)}</span>` : ""}`;
    const st = el.querySelector(".ap-state");
    st.className = "ap-state " + tone; st.textContent = t(text);
    el.querySelector(".ap-about").textContent = a.about;
    const old = el.querySelector(".ap-foot");
    if (old.dataset.sig !== f) {
      const had = old.contains(document.activeElement);
      const fresh = document.createElement("div");
      fresh.className = "ap-foot"; fresh.innerHTML = f; fresh.dataset.sig = f;
      old.replaceWith(fresh);
      const on = (sel, fn) => { const b = fresh.querySelector(sel); if (b) b.onclick = fn; };
      on("[data-open]", () => { if (a.policy === "confirm") { A.ask = a.id; draw(); } else launch(a, false); });
      on("[data-yes]", () => launch(a, true));
      on("[data-no]", () => { A.ask = ""; draw(); });
      const first = fresh.querySelector("button:not(:disabled)");
      if (had && first) first.focus({ preventScroll: true });
    }
    return el;
  }

  function drawRequests() {
    const list = (A.inbox && A.inbox.pending) || [], sig = JSON.stringify([list, guest()]);
    if (A.sig.reqs === sig) return;
    A.sig.reqs = sig;
    const note = guest() ? `<p class="ap-hint">${t("ap.guest", { pair: "<code>start_hub.ps1 -Pair</code>", token: "<code>token</code>", print: "<code>python hub\\harness_hub.py --print-pair</code>" })}</p>` : "";
    reqs.innerHTML = note + (list.length ? `<h3 class="ap-h">${t("ap.requests")}</h3>` + list.map((r) => `
      <div class="ap-req"><div>${t("ap.wants", { by: `<b>${esc(r.by)}</b>`, app: `<b>${esc(r.title)}</b>` })}
        <div class="ap-hint">${new Date(r.created * 1000).toLocaleString(I ? I.locale() : undefined)}${r.reason ? ` · ${esc(r.reason)}` : ""}</div></div>
        <div class="ap-acts">${guest() ? "" : `<button type="button" class="ap-btn primary" data-ok="${esc(r.id)}">${t("ap.allow")}</button>`}<button type="button" class="ap-btn" data-rej="${esc(r.id)}">${t("ap.reject")}</button></div></div>`).join("") : "");
    reqs.querySelectorAll("[data-ok]").forEach((b) => { b.onclick = () => decide(b.dataset.ok, true); });
    reqs.querySelectorAll("[data-rej]").forEach((b) => { b.onclick = () => decide(b.dataset.rej, false); });
  }

  const RESULT = { done: "ap.done", rejected: "ap.rejected", failed: "ap.failed" };
  function drawMore() {
    const x = A.inbox || { history: [], bad: [] }, sig = JSON.stringify([x.history, x.bad]);
    if (A.sig.more === sig) return;
    A.sig.more = sig;
    const wasOpen = !!more.querySelector("details[open]");
    more.innerHTML = (x.bad.length ? `<b>${t("ap.bad")}</b><ul>${x.bad.map((b) => `<li>${esc(b.file)}: ${esc(tHub(b.error))}</li>`).join("")}</ul>` : "")
      + (x.history.length ? `<details${wasOpen ? " open" : ""}><summary>${t("ap.history")}</summary><ul>${x.history.map((r) =>
        `<li>${new Date(r.created * 1000).toLocaleString(I ? I.locale() : undefined)} · ${esc(r.by)} → ${esc(r.title)}: ${RESULT[r.status] ? t(RESULT[r.status]) : esc(r.status)}${r.error ? ` (${esc(tHub(r.error))})` : ""}</li>`).join("")}</ul></details>` : "");
  }

  function draw() {
    if (panel.hidden) return;
    drawRequests(); drawMore();
    if (!A.apps) return;
    if (!A.apps.length) {
      A.sig = { reqs: A.sig.reqs, more: A.sig.more };
      grid.innerHTML = `<div class="ap-empty"><h3>${t("ap.empty")}</h3><p class="ap-hint">${t("ap.emptyHint")}</p></div>`;
      return;
    }
    const empty = grid.querySelector(".ap-empty");
    if (empty) empty.remove();
    const keep = new Set(A.apps.map((a) => a.id));
    grid.querySelectorAll("[data-app]").forEach((el) => { if (!keep.has(el.dataset.app)) { delete A.sig[el.dataset.app]; el.remove(); } });
    A.apps.forEach((a, i) => {
      const el = card(a, i);
      if (grid.children[i] !== el) grid.insertBefore(el, grid.children[i] || null);
    });
  }

  if (I) I.onChange(() => {
    A.sig = {}; A.errors = {};
    I.applyDom(panel);
    if (A.inbox) btn.setAttribute("aria-label", A.inbox.pending.length ? t("ap.titleN", { n: A.inbox.pending.length }) : t("ap.title"));
    if (!panel.hidden) refresh();
  });

  check();
  setInterval(() => { if (panel.hidden) check(); }, 60000);
  // выбрали другой хаб во вкладке «Хаб» или вернулись к окну
  document.addEventListener("visibilitychange", () => { if (panel.hidden) check(); });
  document.addEventListener("click", () => setTimeout(() => { const h = hub(); if (h && h.url !== A.checked && panel.hidden) check(); }, 400));
})();
