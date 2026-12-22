/* BlackFox Router — экран управления роутером. Работает внутри приложения (APK и браузер)
   и отдельным окном на ПК (router.html). Хаб и токен берёт из того же localStorage, что app.js. */
(() => {
  "use strict";
  const I = window.BF_I18N;
  const t = window.t || ((k) => k);
  const tHub = window.tHub || ((s) => s);
  const R = { tab: "overview", ov: null, data: {}, es: null, busy: false, standalone: !!document.getElementById("routerStandalone") };

  // ------------------------------------------------------------ связь с хабом
  // Отдельное окно получает доступ в адресе (router_app.ps1): #ticket — билет на один вход, #token — общий токен
  // прежней версии хаба. Адрес сразу очищается, а ключ живёт только в памяти окна: на диске его прочитал бы агент.
  let own = "";
  async function enter() {
    const q = new URLSearchParams(location.hash.slice(1));
    history.replaceState(null, "", location.pathname);
    own = q.get("token") || "";
    if (!q.get("ticket")) return;
    const r = await fetch("/api/ticket/use", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ticket: q.get("ticket") }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(tHub(d.error));
    own = d.token;
  }

  /** Панель подключена общим токеном: менять роутер хаб ей не даст. Старый хаб про это не сообщает. */
  const guest = () => !!R.ov && R.ov.owner === false;
  // Функция, а не строка: язык интерфейса можно сменить без перезагрузки.
  const guestText = () => (R.standalone ? `${t("rt.guest")} ${t("rt.reopen")}` : `${t("rt.guest")} ${t("rt.guestPair")}`);

  function hub() {
    let hubs = [];
    try { hubs = JSON.parse(localStorage.getItem("bfh.hubs") || "[]"); } catch (e) { /* пусто */ }
    const id = localStorage.getItem("bfh.active");
    const h = hubs.find((x) => x.id === id) || hubs[0];
    if (own) return { url: location.origin, token: own };
    if (h) return { url: String(h.url).replace(/\/+$/, ""), token: h.token };
    return { url: location.protocol.startsWith("http") ? location.origin : "", token: "" };
  }

  async function rapi(path, body) {
    const h = hub();
    if (!h.url) throw new Error(t("rt.noHub"));
    if (R.standalone && !h.token) throw new Error(`${t("rt.accessLost")} ${t("rt.reopen")}`);
    const r = await fetch(h.url + "/api/router" + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Harness-Token": h.token, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    let d = null;
    try { d = await r.json(); } catch (e) { /* пусто */ }
    if (!r.ok) throw new Error((d && d.error && tHub(d.error)) || t("hub.httpError", { status: r.status }));
    return d;
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $p = (sel) => panel.querySelector(sel);
  function note(text, bad) {
    const n = $p(".rt-note");
    n.textContent = text; n.className = "rt-note" + (bad ? " bad" : ""); n.hidden = !text;
    clearTimeout(note.t); if (text) note.t = setTimeout(() => { n.hidden = true; }, 4500);
  }

  // ------------------------------------------------------------ каркас
  const panel = document.createElement("section");
  panel.className = "rt-panel"; panel.id = "routerPanel"; panel.hidden = true;
  panel.innerHTML = `
    <div class="rt-head">
      <button class="icon-btn rt-close" data-i18n-aria="common.close">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
      </button>
      <div class="grow"><div class="title" data-i18n="rt.title"></div><div class="sub rt-sub">—</div></div>
      <button class="icon-btn rt-refresh" data-i18n-aria="rt.refresh" data-i18n-title="rt.refresh">
        <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>
      </button>
    </div>
    <nav class="rt-tabs">
      <button data-rt="overview" data-i18n="rt.tabOverview"></button><button data-rt="clients" data-i18n="rt.tabClients"></button>
      <button data-rt="cluster" data-i18n="rt.tabCluster"></button><button data-rt="rules" data-i18n="rt.tabRules"></button>
      <button data-rt="ai"><span data-i18n="rt.tabAi"></span> <em class="rt-badge" hidden>0</em></button><button data-rt="settings" data-i18n="rt.tabSettings"></button>
    </nav>
    <div class="rt-note" hidden></div>
    <div class="rt-body"></div>`;
  document.body.appendChild(panel);

  let openBtn = null;
  if (!R.standalone) {
    openBtn = document.createElement("button");
    openBtn.type = "button"; openBtn.className = "icon-btn rt-open";
    openBtn.setAttribute("data-i18n-title", "rt.title");
    openBtn.setAttribute("data-i18n-aria", "rt.title");
    openBtn.innerHTML = `<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="14" width="20" height="7" rx="2"/><path d="M6 17.5h.01M10 17.5h.01M15 14l3-8M9 14 6 6"/><path d="M8.5 4.5a6 6 0 0 1 7 0"/></svg><em class="rt-badge" hidden>0</em>`;
    openBtn.onclick = open;
    const anchor = document.querySelector(".brand");
    (anchor || document.body).appendChild(openBtn);
  }
  if (I) I.applyDom(panel);
  if (I && openBtn) I.applyDom(openBtn.parentNode || document);

  panel.querySelector(".rt-close").onclick = () => { if (R.standalone) window.close(); else close(); };
  panel.querySelector(".rt-refresh").onclick = () => load(true);
  panel.querySelectorAll("[data-rt]").forEach((b) => { b.onclick = () => { R.tab = b.dataset.rt; R.secret = ""; draw(); load(); }; });

  function open() { panel.hidden = false; load(); stream(); }
  function close() { panel.hidden = true; }

  function stream() {
    if (R.es) return;
    const h = hub();
    if (!h.url || !window.EventSource) return;
    R.es = new EventSource(`${h.url}/api/stream?scopes=router&token=${encodeURIComponent(h.token)}`);
    R.es.onmessage = (m) => {
      try {
        const ev = JSON.parse(m.data);
        if (ev.type !== "router_change") return;
        if (ev.change.status === "pending") note(t("rt.aiProposeNote", { by: ev.change.by, title: tHub(ev.change.title) }));
        loadOverview();
      } catch (e) { /* не наше */ }
    };
    R.es.onerror = () => { R.es.close(); R.es = null; setTimeout(() => { if (!panel.hidden) stream(); }, 5000); };
  }

  function updateSub() {
    if (!R.ov) return;
    const c = R.ov.config;
    panel.querySelector(".rt-sub").textContent =
      `${c.host.replace(/^https?:\/\//, "")} · ${R.ov.connected ? t("rt.sessionOpen") : c.has_password ? t("rt.notConnected") : t("rt.noPassword")}`;
  }

  // ------------------------------------------------------------ данные
  async function loadOverview() {
    try { R.ov = await rapi(""); } catch (e) { R.why = e.message; note(e.message, true); return; }
    const n = R.ov.pending.length;
    document.querySelectorAll(".rt-badge").forEach((b) => { b.hidden = !n; b.textContent = n; });
    updateSub();
    if (R.tab === "ai" || R.tab === "settings") draw();
  }

  const NEED = { overview: ["status", "firmware"], clients: ["clients", "reservations"], rules: ["reservations", "port_forwards", "blocked"] };

  async function load(fresh) {
    if (R.busy) return;
    R.busy = true; draw();
    try {
      await loadOverview();
      if (R.ov && R.ov.config.has_password) {
        if (R.tab === "cluster") R.data.cluster = await rapi("/cluster");
        for (const w of NEED[R.tab] || []) R.data[w] = (await rapi(`/read/${w}${fresh ? "?fresh=1" : ""}`)).data;
      }
    } catch (e) { note(e.message, true); }
    R.busy = false; draw();
  }

  async function act(action, params, confirmText) {
    if (guest()) return note(guestText(), true);
    if (confirmText && !confirm(confirmText)) return;
    try {
      const ch = await rapi("/action", { action, params });
      if (ch.status === "failed") note(t("rt.failed", { err: tHub(ch.error) }), true);
      else note(t("common.done"));
    } catch (e) { note(e.message, true); }
    load(true);
  }

  // ------------------------------------------------------------ отрисовка
  const kv = (k, v) => `<div class="rt-kv"><span>${esc(k)}</span><b>${esc(v ?? "—")}</b></div>`;
  const pct = (v) => (v == null ? "—" : `${Math.round(v * (v <= 1 ? 100 : 1))}%`);

  function draw() {
    panel.querySelectorAll("[data-rt]").forEach((b) => b.classList.toggle("on", b.dataset.rt === R.tab));
    const body = panel.querySelector(".rt-body");
    if (!R.ov) { body.innerHTML = `<p class="rt-muted">${esc(R.busy ? t("common.loading") : R.why || t("rt.noHubConn"))}</p>`; return; }
    if (!R.ov.config.has_password && R.tab !== "settings" && R.tab !== "ai") {
      body.innerHTML = `<div class="rt-card"><p>${esc(t("rt.needPassDesc"))}</p>
        <button class="rt-btn primary" data-go="settings">${esc(t("rt.openAccess"))}</button></div>`;
      body.querySelector("[data-go]").onclick = () => { R.tab = "settings"; draw(); };
      return;
    }
    const how = R.standalone ? "" : `<p class="rt-muted">${t("rt.guestHow")}</p>`;
    body.innerHTML = (guest() ? `<div class="rt-card"><p>${esc(guestText())}</p>${how}</div>` : "")
      + (VIEWS[R.tab] || (() => ""))() + (R.busy ? `<p class="rt-muted">${esc(t("rt.updating"))}</p>` : "");
    (BIND[R.tab] || (() => {}))(body);
  }

  const VIEWS = {
    overview() {
      const s = R.data.status || {}, f = R.data.firmware || {};
      return `<div class="rt-grid">
        <div class="rt-card"><h4>${esc(t("rt.cardRouter"))}</h4>${kv(t("rt.model"), f.model)}${kv(t("rt.firmware"), f.firmware_version)}${kv(t("rt.hardware"), f.hardware_version)}</div>
        <div class="rt-card"><h4>${esc(t("rt.cardLoad"))}</h4>${kv(t("rt.cpu"), pct(s.cpu_usage))}${kv(t("rt.mem"), pct(s.mem_usage))}${kv(t("rt.clientsCount"), s.clients_total)}
          ${kv(t("rt.wifiGuest"), `${s.wifi_clients_total ?? "—"} / ${s.guest_clients_total ?? "—"}`)}</div>
        <div class="rt-card"><h4>${esc(t("rt.cardInternet"))}</h4>${kv(t("rt.wanIp"), s.wan_ipv4_addr)}${kv(t("rt.gateway"), s.wan_ipv4_gateway)}${kv(t("rt.lan"), s.lan_ipv4_addr)}
          ${kv(t("rt.wanUptime"), s.wan_ipv4_uptime ? t("rt.hoursShort", { n: Math.round(s.wan_ipv4_uptime / 3600) }) : "—")}</div>
        <div class="rt-card"><h4>${esc(t("rt.cardDanger"))}</h4>
          <button class="rt-btn danger" data-reboot>${esc(t("rt.rebootBtn"))}</button>
          <p class="rt-muted">${esc(t("rt.rebootHint"))}</p></div>
      </div>`;
    },
    clients() {
      const resv = new Set((R.data.reservations || []).map((r) => r.macaddr));
      const nodes = new Set(((R.ov && R.ov.config.nodes) || []).map((n) => n.mac));
      const rows = (R.data.clients || []).slice().sort((a, b) => String(a.ipaddr).localeCompare(String(b.ipaddr), undefined, { numeric: true }));
      if (!rows.length) return `<p class="rt-muted">${esc(t("rt.noClients"))}</p>`;
      return `<div class="rt-list">${rows.map((d) => `
        <div class="rt-row">
          <div class="grow"><b>${esc(d.hostname || t("rt.unnamed"))}</b>
            <div class="rt-muted mono">${esc(d.ipaddr)} · ${esc(d.macaddr)} · ${esc(d.type)}${d.signal ? ` · ${esc(d.signal)} dBm` : ""}</div>
            <div class="rt-tags">${resv.has(d.macaddr) ? `<span class="rt-tag ok">${esc(t("rt.ipPinned"))}</span>` : ""}${nodes.has(d.macaddr) ? `<span class="rt-tag fox">${esc(t("rt.clusterNode"))}</span>` : ""}</div></div>
          <div class="rt-actions">
            ${resv.has(d.macaddr) ? "" : `<button class="rt-btn" data-pin="${esc(d.macaddr)}" data-ip="${esc(d.ipaddr)}" data-name="${esc(d.hostname)}">${esc(t("rt.pinIp"))}</button>`}
            ${nodes.has(d.macaddr) ? "" : `<button class="rt-btn" data-node="${esc(d.macaddr)}" data-ip="${esc(d.ipaddr)}" data-name="${esc(d.hostname)}">${esc(t("rt.toCluster"))}</button>`}
          </div>
        </div>`).join("")}</div>`;
    },
    cluster() {
      const c = R.data.cluster;
      if (!c) return `<p class="rt-muted">${esc(t("common.loading"))}</p>`;
      const rows = c.nodes.map((n, i) => `
        <div class="rt-row">
          <span class="rt-dot ${n.online ? "on" : ""}"></span>
          <div class="grow"><b>${esc(n.name || n.mac)}</b> <span class="rt-muted">${esc(n.role)}</span>
            <div class="rt-muted mono">${esc(n.mac)} · ${esc(t("rt.now"))} ${esc(n.current_ip || t("rt.offline"))} · ${esc(t("rt.reserved"))} ${esc(n.reserved_ip || "—")} · ${esc(t("rt.wanted"))} ${esc(n.ip || "—")}</div>
            ${n.needs ? `<div class="rt-tags"><span class="rt-tag warn">${esc(t("rt.needsPrefix", { what: n.needs === "reservation_add" ? t("rt.needsAdd") : t("rt.needsFix") }))}</span></div>` : ""}</div>
          <div class="rt-actions"><button class="rt-btn" data-edit="${i}">${esc(t("rt.edit"))}</button><button class="rt-btn" data-del="${i}">${esc(t("rt.remove"))}</button></div>
        </div>`).join("");
      return `<div class="rt-card"><p class="rt-muted">${t("rt.clusterDesc")}</p>
          ${c.todo.length ? `<button class="rt-btn primary" data-sync>${esc(t("rt.syncNodes", { n: c.todo.length }))}</button>` : `<span class="rt-tag ok">${esc(t("rt.resvMatch"))}</span>`}</div>
        <div class="rt-list">${rows || `<p class="rt-muted">${esc(t("rt.noNodes"))}</p>`}</div>
        ${c.unknown_clients.length ? `<h4 class="rt-h">${esc(t("rt.otherDevices", { n: c.unknown_clients.length }))}</h4>` : ""}`;
    },
    rules() {
      const resv = R.data.reservations || [], pf = R.data.port_forwards || [], bl = R.data.blocked || [];
      return `<h4 class="rt-h">${esc(t("rt.pinnedIps", { n: resv.length }))}</h4><div class="rt-list">${resv.map((r) => `
          <div class="rt-row"><div class="grow"><b class="mono">${esc(r.ipaddr)}</b> <span class="rt-muted">${esc(r.hostname)}</span>
            <div class="rt-muted mono">${esc(r.macaddr)}${r.enabled === false ? esc(t("rt.disabled")) : ""}</div></div>
            <button class="rt-btn" data-unpin="${esc(r.macaddr)}">${esc(t("common.delete"))}</button></div>`).join("") || `<p class="rt-muted">${esc(t("rt.none"))}</p>`}</div>
        <h4 class="rt-h">${esc(t("rt.portForwards", { n: pf.length }))}</h4><div class="rt-list">${pf.map((r) => `
          <div class="rt-row"><div class="grow"><b>${esc(r.name)}</b>
            <div class="rt-muted mono">${esc(r.protocol)} ${esc(r.external_port)} → ${esc(r.ipaddr)}:${esc(r.internal_port)}${r.enabled === false ? esc(t("rt.disabled")) : ""}</div></div>
            <button class="rt-btn" data-unfwd="${esc(r.name)}">${esc(t("common.delete"))}</button></div>`).join("") || `<p class="rt-muted">${esc(t("rt.none"))}</p>`}</div>
        <form class="rt-card rt-form" data-fwd><h4>${esc(t("rt.newForward"))}</h4>
          <input name="name" placeholder="${esc(t("rt.fwdNamePh"))}" required><input name="external_port" placeholder="${esc(t("rt.fwdExtPh"))}" required>
          <input name="ip" placeholder="${esc(t("rt.fwdIpPh"))}" required><input name="internal_port" placeholder="${esc(t("rt.fwdIntPh"))}" required>
          <select name="protocol"><option>TCP</option><option>UDP</option><option>ALL</option></select>
          <button class="rt-btn primary">${esc(t("rt.add"))}</button>
          <p class="rt-muted">${esc(t("rt.fwdWarn"))}</p></form>
        <h4 class="rt-h">${esc(t("rt.blocked", { n: bl.length }))}</h4><div class="rt-list">${bl.map((r) => `
          <div class="rt-row"><div class="grow mono">${esc(r.macaddr)} <span class="rt-muted">${esc(r.hostname)}</span></div>
            <button class="rt-btn" data-unblock="${esc(r.macaddr)}">${esc(t("rt.unblock"))}</button></div>`).join("") || `<p class="rt-muted">${esc(t("rt.none"))}</p>`}</div>`;
    },
    ai() {
      const loc = I ? I.locale() : undefined;
      const card = (c, pending) => `
        <div class="rt-row rt-change ${esc(c.status)}">
          <div class="grow"><b>${esc(tHub(c.title))}</b> <span class="rt-tag ${c.risk === "high" ? "warn" : ""}">${esc(c.risk === "high" ? t("rt.riskHigh") : t("rt.riskLow"))}</span>
            <div class="rt-muted">${esc(t("rt.byWho", { by: c.by }))} · ${new Date(c.created * 1000).toLocaleString(loc)}${pending ? "" : ` · ${esc(c.status)}${c.decided_by ? ` (${esc(c.decided_by)})` : ""}`}</div>
            ${c.reason ? `<div class="rt-reason">${esc(c.reason)}</div>` : ""}
            <pre class="rt-pre">${esc(JSON.stringify(c.params, null, 1))}</pre>
            ${c.error ? `<div class="rt-err">${esc(tHub(c.error))}</div>` : ""}</div>
          ${pending ? `<div class="rt-actions">${guest() ? "" : `<button class="rt-btn primary" data-ok="${esc(c.id)}">${esc(t("rt.approve"))}</button>`}<button class="rt-btn" data-no="${esc(c.id)}">${esc(t("rt.reject"))}</button></div>` : ""}
        </div>`;
      return `<div class="rt-card"><p class="rt-muted">${t("rt.aiDesc")}</p></div>
        <h4 class="rt-h">${esc(t("rt.pending", { n: R.ov.pending.length }))}</h4><div class="rt-list">${R.ov.pending.map((c) => card(c, true)).join("") || `<p class="rt-muted">${esc(t("rt.nothing"))}</p>`}</div>
        <h4 class="rt-h">${esc(t("rt.history"))}</h4><div class="rt-list">${R.ov.history.map((c) => card(c, false)).join("") || `<p class="rt-muted">${esc(t("common.empty").toLowerCase())}</p>`}</div>`;
    },
    settings() {
      const c = R.ov.config;
      return `<form class="rt-card rt-form" data-cfg><h4>${esc(t("rt.accessTitle"))}</h4>
          <label>${esc(t("rt.host"))}<input name="host" value="${esc(c.host)}"></label>
          <label>${esc(t("rt.user"))}<input name="username" value="${esc(c.username)}"></label>
          <label>${esc(t("rt.pass"))}<input name="password" type="password" autocomplete="off" placeholder="${esc(c.has_password ? t("rt.passSavedPh") : t("rt.passUnsetPh"))}"></label>
          <label>${esc(t("rt.aiPolicy"))}<select name="policy">
            <option value="approve_all"${c.policy === "approve_all" ? " selected" : ""}>${esc(t("rt.policyAll"))}</option>
            <option value="auto_low"${c.policy === "auto_low" ? " selected" : ""}>${esc(t("rt.policyAutoLow"))}</option></select></label>
          <button class="rt-btn primary">${esc(t("common.save"))}</button> <button type="button" class="rt-btn" data-test>${esc(t("rt.testLogin"))}</button>
          <p class="rt-muted">${esc(t("rt.sessionHint"))}</p></form>
        ${R.ov.last_error ? `<div class="rt-err">${esc(tHub(R.ov.last_error))}</div>` : ""}
        <div class="rt-card rt-form" data-cloud><h4>${esc(t("rt.cloudTitle"))}</h4>
          <p class="rt-muted">${t("rt.cloudDesc")}</p>
          <label class="rt-check"><input type="checkbox" data-cloud-on${c.cloud.enabled ? " checked" : ""}> ${esc(t("rt.cloudEnabled"))}</label>
          <div class="rt-muted mono">${c.cloud.url ? esc(c.cloud.url) + "/&lt;token&gt;" : esc(t("rt.noTailscale"))}</div>
          <div class="rt-list">${c.cloud.clients.map((n) => `<div class="rt-row"><div class="grow"><b>${esc(n)}</b></div>
            <button type="button" class="rt-btn" data-revoke="${esc(n)}">${esc(t("rt.revoke"))}</button></div>`).join("") || `<p class="rt-muted">${esc(t("rt.noTokens"))}</p>`}</div>
          <div class="rt-inline"><input data-cloud-name placeholder="${esc(t("rt.cloudNamePh"))}"><button type="button" class="rt-btn" data-issue>${esc(t("rt.issueToken"))}</button></div>
          <div class="rt-secret"${R.secret ? "" : " hidden"}>${R.secret || ""}</div></div>`;
    },
  };

  const BIND = {
    overview(b) {
      const r = b.querySelector("[data-reboot]");
      if (r) r.onclick = () => act("reboot", {}, t("rt.rebootConfirm"));
    },
    clients(b) {
      b.querySelectorAll("[data-pin]").forEach((x) => {
        x.onclick = () => {
          const ip = prompt(t("rt.pinPrompt", { name: x.dataset.name || x.dataset.pin }), x.dataset.ip);
          if (ip) act("reservation_add", { mac: x.dataset.pin, ip, comment: x.dataset.name });
        };
      });
      b.querySelectorAll("[data-node]").forEach((x) => {
        x.onclick = async () => {
          const name = prompt(t("rt.nodeNamePrompt"), x.dataset.name || "");
          if (name == null) return;
          const role = prompt(t("rt.nodeRolePrompt"), "") || "";
          const nodes = (R.ov.config.nodes || []).concat([{ mac: x.dataset.node, name, role, ip: x.dataset.ip }]);
          try { await rapi("/nodes", { nodes }); note(t("rt.nodeAdded")); } catch (e) { note(e.message, true); }
          load();
        };
      });
    },
    cluster(b) {
      const nodes = () => (R.ov.config.nodes || []).slice();
      const save = async (list) => { try { await rapi("/nodes", { nodes: list }); } catch (e) { note(e.message, true); } load(); };
      b.querySelectorAll("[data-del]").forEach((x) => { x.onclick = () => { const l = nodes(); l.splice(+x.dataset.del, 1); save(l); }; });
      b.querySelectorAll("[data-edit]").forEach((x) => {
        x.onclick = () => {
          const l = nodes(), n = l[+x.dataset.edit];
          const ip = prompt(t("rt.targetIpPrompt", { name: n.name || n.mac }), n.ip || "");
          if (ip == null) return;
          n.ip = ip; n.name = prompt(t("rt.namePrompt"), n.name) ?? n.name; n.role = prompt(t("rt.rolePrompt"), n.role) ?? n.role;
          save(l);
        };
      });
      const s = b.querySelector("[data-sync]");
      if (s) s.onclick = async () => {
        if (guest()) return note(guestText(), true);
        for (const t0 of R.data.cluster.todo) {
          try { const ch = await rapi("/action", t0); if (ch.status === "failed") note(tHub(ch.error), true); } catch (e) { note(e.message, true); }
        }
        load(true);
      };
    },
    rules(b) {
      b.querySelectorAll("[data-unpin]").forEach((x) => { x.onclick = () => act("reservation_delete", { mac: x.dataset.unpin }, t("rt.unpinConfirm", { mac: x.dataset.unpin })); });
      b.querySelectorAll("[data-unfwd]").forEach((x) => { x.onclick = () => act("port_forward_delete", { name: x.dataset.unfwd }, t("rt.unfwdConfirm", { name: x.dataset.unfwd })); });
      b.querySelectorAll("[data-unblock]").forEach((x) => { x.onclick = () => act("unblock_device", { mac: x.dataset.unblock }); });
      const f = b.querySelector("[data-fwd]");
      if (f) f.onsubmit = (e) => { e.preventDefault(); act("port_forward_add", Object.fromEntries(new FormData(f)), t("rt.fwdConfirm")); };
    },
    ai(b) {
      const decide = async (id, approve) => {
        try {
          const ch = await rapi(`/decide/${id}`, { approve });
          note(ch.status === "done" ? t("rt.executed") : ch.status === "failed" ? t("rt.errPrefix", { err: tHub(ch.error) }) : t("rt.rejected"), ch.status === "failed");
        } catch (e) { note(e.message, true); }
        load(true);
      };
      b.querySelectorAll("[data-ok]").forEach((x) => { x.onclick = () => decide(x.dataset.ok, true); });
      b.querySelectorAll("[data-no]").forEach((x) => { x.onclick = () => decide(x.dataset.no, false); });
    },
    settings(b) {
      const f = b.querySelector("[data-cfg]");
      f.onsubmit = async (e) => {
        e.preventDefault();
        const d = Object.fromEntries(new FormData(f));
        if (!d.password) delete d.password;
        try { await rapi("/config", d); note(t("set.savedToast")); } catch (err) { note(err.message, true); }
        loadOverview();
      };
      const cloud = async (body) => {
        try { const r = await rapi("/cloud", body); await loadOverview(); return r; } catch (err) { note(err.message, true); return null; }
      };
      b.querySelector("[data-cloud-on]").onchange = (e) => cloud({ enabled: e.target.checked });
      b.querySelectorAll("[data-revoke]").forEach((x) => { x.onclick = () => { if (confirm(t("rt.revokeConfirm", { name: x.dataset.revoke }))) cloud({ revoke: x.dataset.revoke }); }; });
      b.querySelector("[data-issue]").onclick = async () => {
        const name = b.querySelector("[data-cloud-name]").value.trim();
        if (!name) return note(t("rt.needClientName"), true);
        const r = await cloud({ issue: name });
        if (!r || !r.token) return;
        const url = r.url ? `${r.url}/${r.token}` : "";
        R.secret = `<b>${esc(t("rt.tokenOnce", { client: r.client }))}</b>
          <div class="rt-muted">${esc(t("rt.tokenUrlHint"))}</div><pre class="rt-pre">${esc(url || "—")}</pre>
          <div class="rt-muted">${t("rt.tokenBearerHint", { url: esc(r.url || "") })}</div><pre class="rt-pre">${esc(r.token)}</pre>`;
        draw();
      };
      b.querySelector("[data-test]").onclick = async () => {
        note(t("rt.loggingIn"));
        try { const r = await rapi("/connect", {}); note(t("rt.loginOk", { model: r.firmware.model || "", kind: r.kind })); } catch (err) { note(err.message, true); }
        loadOverview();
      };
    },
  };

  if (I) {
    I.onChange(() => {
      I.applyDom(panel);
      if (openBtn) {
        openBtn.title = t("rt.title");
        openBtn.setAttribute("aria-label", t("rt.title"));
      }
      updateSub();
      if (!panel.hidden) draw();
    });
  }

  if (R.standalone) {
    panel.classList.add("standalone");
    enter().catch((e) => { R.why = `${e.message}. ${t("rt.reopen")}`; }).then(() => { if (R.why) { panel.hidden = false; draw(); } else open(); });
  }
  else setInterval(() => { if (panel.hidden) loadOverview(); }, 60000);  // значок с числом запросов ИИ
  if (!R.standalone) loadOverview();
})();
