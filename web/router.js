/* BlackFox Router — экран управления роутером. Работает внутри приложения (APK и браузер)
   и отдельным окном на ПК (router.html). Хаб и токен берёт из того же localStorage, что app.js. */
(() => {
  "use strict";
  const R = { tab: "overview", ov: null, data: {}, es: null, busy: false, standalone: !!document.getElementById("routerStandalone") };

  // ------------------------------------------------------------ связь с хабом
  function hub() {
    let hubs = [];
    try { hubs = JSON.parse(localStorage.getItem("bfh.hubs") || "[]"); } catch (e) { /* пусто */ }
    const id = localStorage.getItem("bfh.active");
    const h = hubs.find((x) => x.id === id) || hubs[0];
    const qs = new URLSearchParams(location.hash.slice(1));
    if (qs.get("token")) return { url: location.origin, token: qs.get("token") };
    if (h) return { url: String(h.url).replace(/\/+$/, ""), token: h.token };
    return { url: location.protocol.startsWith("http") ? location.origin : "", token: "" };
  }

  async function rapi(path, body) {
    const h = hub();
    if (!h.url) throw new Error("Нет хаба: подключите его во вкладке «Хаб».");
    const r = await fetch(h.url + "/api/router" + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Harness-Token": h.token, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    let d = null;
    try { d = await r.json(); } catch (e) { /* пусто */ }
    if (!r.ok) throw new Error((d && d.error) || `Хаб ответил ${r.status}`);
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
      <button class="icon-btn rt-close" aria-label="Закрыть">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
      </button>
      <div class="grow"><div class="title">Роутер</div><div class="sub rt-sub">—</div></div>
      <button class="icon-btn rt-refresh" aria-label="Обновить" title="Обновить">
        <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>
      </button>
    </div>
    <nav class="rt-tabs">
      <button data-rt="overview">Обзор</button><button data-rt="clients">Устройства</button>
      <button data-rt="cluster">Кластер</button><button data-rt="rules">Правила</button>
      <button data-rt="ai">Запросы ИИ <em class="rt-badge" hidden>0</em></button><button data-rt="settings">Доступ</button>
    </nav>
    <div class="rt-note" hidden></div>
    <div class="rt-body"></div>`;
  document.body.appendChild(panel);

  if (!R.standalone) {
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "icon-btn rt-open"; btn.title = "Роутер"; btn.setAttribute("aria-label", "Роутер");
    btn.innerHTML = `<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="14" width="20" height="7" rx="2"/><path d="M6 17.5h.01M10 17.5h.01M15 14l3-8M9 14 6 6"/><path d="M8.5 4.5a6 6 0 0 1 7 0"/></svg><em class="rt-badge" hidden>0</em>`;
    btn.onclick = open;
    const anchor = document.querySelector(".brand");
    (anchor || document.body).appendChild(btn);
  }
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
        if (ev.change.status === "pending") note(`ИИ (${ev.change.by}) просит: ${ev.change.title}`);
        loadOverview();
      } catch (e) { /* не наше */ }
    };
    R.es.onerror = () => { R.es.close(); R.es = null; setTimeout(() => { if (!panel.hidden) stream(); }, 5000); };
  }

  // ------------------------------------------------------------ данные
  async function loadOverview() {
    try { R.ov = await rapi(""); } catch (e) { note(e.message, true); return; }
    const n = R.ov.pending.length;
    document.querySelectorAll(".rt-badge").forEach((b) => { b.hidden = !n; b.textContent = n; });
    const c = R.ov.config;
    panel.querySelector(".rt-sub").textContent =
      `${c.host.replace(/^https?:\/\//, "")} · ${R.ov.connected ? "сессия открыта" : c.has_password ? "не подключён" : "пароль не задан"}`;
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
    if (confirmText && !confirm(confirmText)) return;
    try {
      const ch = await rapi("/action", { action, params });
      if (ch.status === "failed") note(`Не вышло: ${ch.error}`, true);
      else note("Готово");
    } catch (e) { note(e.message, true); }
    load(true);
  }

  // ------------------------------------------------------------ отрисовка
  const kv = (k, v) => `<div class="rt-kv"><span>${esc(k)}</span><b>${esc(v ?? "—")}</b></div>`;
  const pct = (v) => (v == null ? "—" : `${Math.round(v * (v <= 1 ? 100 : 1))}%`);

  function draw() {
    panel.querySelectorAll("[data-rt]").forEach((b) => b.classList.toggle("on", b.dataset.rt === R.tab));
    const body = panel.querySelector(".rt-body");
    if (!R.ov) { body.innerHTML = `<p class="rt-muted">${R.busy ? "Загрузка…" : "Нет связи с хабом."}</p>`; return; }
    if (!R.ov.config.has_password && R.tab !== "settings" && R.tab !== "ai") {
      body.innerHTML = `<div class="rt-card"><p>Чтобы хаб мог управлять роутером, введите пароль администратора роутера
        во вкладке «Доступ». Он хранится на ПК зашифрованным (Windows DPAPI) и никуда не передаётся.</p>
        <button class="rt-btn primary" data-go="settings">Открыть «Доступ»</button></div>`;
      body.querySelector("[data-go]").onclick = () => { R.tab = "settings"; draw(); };
      return;
    }
    body.innerHTML = (VIEWS[R.tab] || (() => ""))() + (R.busy ? `<p class="rt-muted">Обновляю…</p>` : "");
    (BIND[R.tab] || (() => {}))(body);
  }

  const VIEWS = {
    overview() {
      const s = R.data.status || {}, f = R.data.firmware || {};
      return `<div class="rt-grid">
        <div class="rt-card"><h4>Роутер</h4>${kv("Модель", f.model)}${kv("Прошивка", f.firmware_version)}${kv("Железо", f.hardware_version)}</div>
        <div class="rt-card"><h4>Нагрузка</h4>${kv("ЦП", pct(s.cpu_usage))}${kv("Память", pct(s.mem_usage))}${kv("Клиентов", s.clients_total)}
          ${kv("Wi-Fi / гость", `${s.wifi_clients_total ?? "—"} / ${s.guest_clients_total ?? "—"}`)}</div>
        <div class="rt-card"><h4>Интернет</h4>${kv("WAN IPv4", s.wan_ipv4_addr)}${kv("Шлюз", s.wan_ipv4_gateway)}${kv("LAN", s.lan_ipv4_addr)}
          ${kv("Аптайм WAN", s.wan_ipv4_uptime ? `${Math.round(s.wan_ipv4_uptime / 3600)} ч` : "—")}</div>
        <div class="rt-card"><h4>Опасные действия</h4>
          <button class="rt-btn danger" data-reboot>Перезагрузить роутер</button>
          <p class="rt-muted">Сеть и хаб пропадут примерно на 2,5 минуты.</p></div>
      </div>`;
    },
    clients() {
      const resv = new Set((R.data.reservations || []).map((r) => r.macaddr));
      const nodes = new Set(((R.ov && R.ov.config.nodes) || []).map((n) => n.mac));
      const rows = (R.data.clients || []).slice().sort((a, b) => String(a.ipaddr).localeCompare(String(b.ipaddr), undefined, { numeric: true }));
      if (!rows.length) return `<p class="rt-muted">Нет данных об устройствах.</p>`;
      return `<div class="rt-list">${rows.map((d) => `
        <div class="rt-row">
          <div class="grow"><b>${esc(d.hostname || "без имени")}</b>
            <div class="rt-muted mono">${esc(d.ipaddr)} · ${esc(d.macaddr)} · ${esc(d.type)}${d.signal ? ` · ${esc(d.signal)} dBm` : ""}</div>
            <div class="rt-tags">${resv.has(d.macaddr) ? `<span class="rt-tag ok">IP закреплён</span>` : ""}${nodes.has(d.macaddr) ? `<span class="rt-tag fox">узел кластера</span>` : ""}</div></div>
          <div class="rt-actions">
            ${resv.has(d.macaddr) ? "" : `<button class="rt-btn" data-pin="${esc(d.macaddr)}" data-ip="${esc(d.ipaddr)}" data-name="${esc(d.hostname)}">Закрепить IP</button>`}
            ${nodes.has(d.macaddr) ? "" : `<button class="rt-btn" data-node="${esc(d.macaddr)}" data-ip="${esc(d.ipaddr)}" data-name="${esc(d.hostname)}">В кластер</button>`}
          </div>
        </div>`).join("")}</div>`;
    },
    cluster() {
      const c = R.data.cluster;
      if (!c) return `<p class="rt-muted">Загрузка…</p>`;
      const rows = c.nodes.map((n, i) => `
        <div class="rt-row">
          <span class="rt-dot ${n.online ? "on" : ""}"></span>
          <div class="grow"><b>${esc(n.name || n.mac)}</b> <span class="rt-muted">${esc(n.role)}</span>
            <div class="rt-muted mono">${esc(n.mac)} · сейчас ${esc(n.current_ip || "офлайн")} · закреплён ${esc(n.reserved_ip || "—")} · нужен ${esc(n.ip || "—")}</div>
            ${n.needs ? `<div class="rt-tags"><span class="rt-tag warn">нужно: ${n.needs === "reservation_add" ? "закрепить IP" : "исправить резервирование"}</span></div>` : ""}</div>
          <div class="rt-actions"><button class="rt-btn" data-edit="${i}">Изменить</button><button class="rt-btn" data-del="${i}">Убрать</button></div>
        </div>`).join("");
      return `<div class="rt-card"><p class="rt-muted">Узлы BlackFox (ПК, ноутбук, Mac, телефоны). Для каждого задайте желаемый IP —
          хаб сверит его с резервированиями DHCP роутера. Те же данные ИИ видит через <code>router_cluster</code>.</p>
          ${c.todo.length ? `<button class="rt-btn primary" data-sync>Закрепить IP для ${c.todo.length} узл.</button>` : `<span class="rt-tag ok">резервирования совпадают</span>`}</div>
        <div class="rt-list">${rows || `<p class="rt-muted">Узлов нет. Добавьте их из вкладки «Устройства».</p>`}</div>
        ${c.unknown_clients.length ? `<h4 class="rt-h">Прочие устройства в сети: ${c.unknown_clients.length}</h4>` : ""}`;
    },
    rules() {
      const resv = R.data.reservations || [], pf = R.data.port_forwards || [], bl = R.data.blocked || [];
      return `<h4 class="rt-h">Закреплённые IP (${resv.length})</h4><div class="rt-list">${resv.map((r) => `
          <div class="rt-row"><div class="grow"><b class="mono">${esc(r.ipaddr)}</b> <span class="rt-muted">${esc(r.hostname)}</span>
            <div class="rt-muted mono">${esc(r.macaddr)}${r.enabled === false ? " · выключено" : ""}</div></div>
            <button class="rt-btn" data-unpin="${esc(r.macaddr)}">Удалить</button></div>`).join("") || `<p class="rt-muted">нет</p>`}</div>
        <h4 class="rt-h">Проброс портов (${pf.length})</h4><div class="rt-list">${pf.map((r) => `
          <div class="rt-row"><div class="grow"><b>${esc(r.name)}</b>
            <div class="rt-muted mono">${esc(r.protocol)} ${esc(r.external_port)} → ${esc(r.ipaddr)}:${esc(r.internal_port)}${r.enabled === false ? " · выключено" : ""}</div></div>
            <button class="rt-btn" data-unfwd="${esc(r.name)}">Удалить</button></div>`).join("") || `<p class="rt-muted">нет</p>`}</div>
        <form class="rt-card rt-form" data-fwd><h4>Новый проброс</h4>
          <input name="name" placeholder="имя (blackfox-hub)" required><input name="external_port" placeholder="внешний порт" required>
          <input name="ip" placeholder="IP внутри сети" required><input name="internal_port" placeholder="внутренний порт" required>
          <select name="protocol"><option>TCP</option><option>UDP</option><option>ALL</option></select>
          <button class="rt-btn primary">Добавить</button>
          <p class="rt-muted">Открывает порт из интернета: делайте это только для того, что действительно должно быть доступно снаружи.</p></form>
        <h4 class="rt-h">Заблокированные (${bl.length})</h4><div class="rt-list">${bl.map((r) => `
          <div class="rt-row"><div class="grow mono">${esc(r.macaddr)} <span class="rt-muted">${esc(r.hostname)}</span></div>
            <button class="rt-btn" data-unblock="${esc(r.macaddr)}">Разблокировать</button></div>`).join("") || `<p class="rt-muted">нет</p>`}</div>`;
    },
    ai() {
      const card = (c, pending) => `
        <div class="rt-row rt-change ${esc(c.status)}">
          <div class="grow"><b>${esc(c.title)}</b> <span class="rt-tag ${c.risk === "high" ? "warn" : ""}">${c.risk === "high" ? "высокий риск" : "низкий риск"}</span>
            <div class="rt-muted">от ${esc(c.by)} · ${new Date(c.created * 1000).toLocaleString()}${pending ? "" : ` · ${esc(c.status)}${c.decided_by ? ` (${esc(c.decided_by)})` : ""}`}</div>
            ${c.reason ? `<div class="rt-reason">${esc(c.reason)}</div>` : ""}
            <pre class="rt-pre">${esc(JSON.stringify(c.params, null, 1))}</pre>
            ${c.error ? `<div class="rt-err">${esc(c.error)}</div>` : ""}</div>
          ${pending ? `<div class="rt-actions"><button class="rt-btn primary" data-ok="${esc(c.id)}">Разрешить</button><button class="rt-btn" data-no="${esc(c.id)}">Отклонить</button></div>` : ""}
        </div>`;
      return `<div class="rt-card"><p class="rt-muted">ИИ-агенты (Claude, Codex, Antigravity, Mistral) читают роутер свободно,
          а изменения только предлагают — инструментом <code>router_propose</code>. Здесь вы их разрешаете или отклоняете.</p></div>
        <h4 class="rt-h">Ждут решения (${R.ov.pending.length})</h4><div class="rt-list">${R.ov.pending.map((c) => card(c, true)).join("") || `<p class="rt-muted">ничего</p>`}</div>
        <h4 class="rt-h">Журнал</h4><div class="rt-list">${R.ov.history.map((c) => card(c, false)).join("") || `<p class="rt-muted">пусто</p>`}</div>`;
    },
    settings() {
      const c = R.ov.config;
      return `<form class="rt-card rt-form" data-cfg><h4>Доступ к роутеру</h4>
          <label>Адрес<input name="host" value="${esc(c.host)}"></label>
          <label>Пользователь<input name="username" value="${esc(c.username)}"></label>
          <label>Пароль администратора роутера<input name="password" type="password" autocomplete="off" placeholder="${c.has_password ? "сохранён — введите, чтобы заменить" : "не задан"}"></label>
          <label>Изменения от ИИ<select name="policy">
            <option value="approve_all"${c.policy === "approve_all" ? " selected" : ""}>всегда спрашивать меня</option>
            <option value="auto_low"${c.policy === "auto_low" ? " selected" : ""}>низкий риск — сразу, остальное спрашивать</option></select></label>
          <button class="rt-btn primary">Сохранить</button> <button type="button" class="rt-btn" data-test>Проверить вход</button>
          <p class="rt-muted">Роутер держит одну сессию администратора: пока хаб подключён, веб-интерфейс роутера может попросить войти заново.
            После неудачного входа хаб делает паузу, чтобы роутер не заблокировал вход по числу попыток.</p></form>
        ${R.ov.last_error ? `<div class="rt-err">${esc(R.ov.last_error)}</div>` : ""}
        <div class="rt-card rt-form" data-cloud><h4>Облачные ИИ</h4>
          <p class="rt-muted">ChatGPT, Claude.ai, Mistral и другие облачные ИИ подключаются как MCP-коннектор и видят только
            инструменты роутера. Их изменения <b>всегда</b> ждут вашего решения во вкладке «Запросы ИИ», даже при политике «низкий риск — сразу».</p>
          <label class="rt-check"><input type="checkbox" data-cloud-on${c.cloud.enabled ? " checked" : ""}> вход для облачных ИИ включён</label>
          <div class="rt-muted mono">${c.cloud.url ? esc(c.cloud.url) + "/&lt;токен&gt;" : "адрес Tailscale не найден"}</div>
          <div class="rt-list">${c.cloud.clients.map((n) => `<div class="rt-row"><div class="grow"><b>${esc(n)}</b></div>
            <button type="button" class="rt-btn" data-revoke="${esc(n)}">Отозвать</button></div>`).join("") || `<p class="rt-muted">токенов нет</p>`}</div>
          <div class="rt-inline"><input data-cloud-name placeholder="chatgpt, claude, mistral…"><button type="button" class="rt-btn" data-issue>Выдать токен</button></div>
          <div class="rt-secret"${R.secret ? "" : " hidden"}>${R.secret || ""}</div></div>`;
    },
  };

  const BIND = {
    overview(b) {
      const r = b.querySelector("[data-reboot]");
      if (r) r.onclick = () => act("reboot", {}, "Перезагрузить роутер? Сеть пропадёт примерно на 2,5 минуты.");
    },
    clients(b) {
      b.querySelectorAll("[data-pin]").forEach((x) => {
        x.onclick = () => {
          const ip = prompt(`Закрепить IP за ${x.dataset.name || x.dataset.pin}:`, x.dataset.ip);
          if (ip) act("reservation_add", { mac: x.dataset.pin, ip, comment: x.dataset.name });
        };
      });
      b.querySelectorAll("[data-node]").forEach((x) => {
        x.onclick = async () => {
          const name = prompt("Имя узла (например, pc-3060):", x.dataset.name || "");
          if (name == null) return;
          const role = prompt("Роль (gpu, cpu, mobile, hub…):", "") || "";
          const nodes = (R.ov.config.nodes || []).concat([{ mac: x.dataset.node, name, role, ip: x.dataset.ip }]);
          try { await rapi("/nodes", { nodes }); note("Узел добавлен"); } catch (e) { note(e.message, true); }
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
          const ip = prompt(`Желаемый IP для ${n.name || n.mac}:`, n.ip || "");
          if (ip == null) return;
          n.ip = ip; n.name = prompt("Имя:", n.name) ?? n.name; n.role = prompt("Роль:", n.role) ?? n.role;
          save(l);
        };
      });
      const s = b.querySelector("[data-sync]");
      if (s) s.onclick = async () => {
        for (const t of R.data.cluster.todo) {
          try { const ch = await rapi("/action", t); if (ch.status === "failed") note(ch.error, true); } catch (e) { note(e.message, true); }
        }
        load(true);
      };
    },
    rules(b) {
      b.querySelectorAll("[data-unpin]").forEach((x) => { x.onclick = () => act("reservation_delete", { mac: x.dataset.unpin }, `Удалить резервирование ${x.dataset.unpin}?`); });
      b.querySelectorAll("[data-unfwd]").forEach((x) => { x.onclick = () => act("port_forward_delete", { name: x.dataset.unfwd }, `Удалить проброс «${x.dataset.unfwd}»?`); });
      b.querySelectorAll("[data-unblock]").forEach((x) => { x.onclick = () => act("unblock_device", { mac: x.dataset.unblock }); });
      const f = b.querySelector("[data-fwd]");
      if (f) f.onsubmit = (e) => { e.preventDefault(); act("port_forward_add", Object.fromEntries(new FormData(f)), "Открыть этот порт из интернета?"); };
    },
    ai(b) {
      const decide = async (id, approve) => {
        try {
          const ch = await rapi(`/decide/${id}`, { approve });
          note(ch.status === "done" ? "Выполнено" : ch.status === "failed" ? `Ошибка: ${ch.error}` : "Отклонено", ch.status === "failed");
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
        try { await rapi("/config", d); note("Сохранено"); } catch (err) { note(err.message, true); }
        loadOverview();
      };
      const cloud = async (body) => {
        try { const r = await rapi("/cloud", body); await loadOverview(); return r; } catch (err) { note(err.message, true); return null; }
      };
      b.querySelector("[data-cloud-on]").onchange = (e) => cloud({ enabled: e.target.checked });
      b.querySelectorAll("[data-revoke]").forEach((x) => { x.onclick = () => { if (confirm(`Отозвать токен «${x.dataset.revoke}»?`)) cloud({ revoke: x.dataset.revoke }); }; });
      b.querySelector("[data-issue]").onclick = async () => {
        const name = b.querySelector("[data-cloud-name]").value.trim();
        if (!name) return note("Введите имя клиента, например chatgpt", true);
        const r = await cloud({ issue: name });
        if (!r || !r.token) return;
        const url = r.url ? `${r.url}/${r.token}` : "";
        R.secret = `<b>Токен для «${esc(r.client)}» — показан один раз</b>
          <div class="rt-muted">Адрес коннектора (токен внутри, для Claude.ai и ChatGPT без авторизации):</div><pre class="rt-pre">${esc(url || "—")}</pre>
          <div class="rt-muted">Или адрес <code>${esc(r.url || "")}</code> и заголовок Authorization: Bearer</div><pre class="rt-pre">${esc(r.token)}</pre>`;
        draw();
      };
      b.querySelector("[data-test]").onclick = async () => {
        note("Вхожу в роутер…");
        try { const r = await rapi("/connect", {}); note(`Вход выполнен: ${r.firmware.model || ""} (${r.kind})`); } catch (err) { note(err.message, true); }
        loadOverview();
      };
    },
  };

  if (R.standalone) { panel.classList.add("standalone"); open(); }
  else setInterval(() => { if (panel.hidden) loadOverview(); }, 60000);  // значок с числом запросов ИИ
  if (!R.standalone) loadOverview();
})();
