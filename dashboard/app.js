/* Market Observatory: tabs, resilient WS, auction replay, experiments.
 * Same-origin by default (nginx proxies /v1 to the API); set window.API_URL
 * when serving this file statically from a different origin than the API. */
(function () {
  "use strict";
  const API = (window.API_URL || "") + "/v1";
  const tape = [];
  const seenSeq = new Set();
  let ws = null;
  let backoffMs = 1000;
  let everConnected = false;

  function esc(v) {
    return String(v).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function setStatus(state, detail) {
    const dot = document.getElementById("conn-dot");
    const text = document.getElementById("conn-text");
    const extra = document.getElementById("conn-detail");
    dot.classList.toggle("on", state === "connected");
    text.textContent = state;
    extra.textContent = detail || "";
  }

  function showEmpty(el, what) {
    el.innerHTML = '<p class="muted">No ' + esc(what) + ' yet — ' +
      'post tasks and register agents to populate this view.</p>';
  }

  function showError(el, what, err) {
    el.innerHTML = '<p class="bad">Could not load ' + esc(what) + ': ' +
      esc(err && err.message ? err.message : err) + '. Retrying…</p>';
  }

  async function jget(p) {
    const r = await fetch(API + p);
    if (!r.ok) throw new Error("HTTP " + r.status + " on " + p);
    return r.json();
  }

  async function loadPrices() {
    const el = document.getElementById("prices");
    try {
      const prices = await jget("/market/prices");
      const keys = Object.keys(prices);
      if (!keys.length) { showEmpty(el, "prices"); return; }
      el.innerHTML = keys.map((k) =>
        '<div class="card"><h3>' + esc(k) + '</h3><div class="num">' +
        Number(prices[k]).toFixed(2) + "</div></div>").join("");
      document.getElementById("pricetable").innerHTML =
        "<table><thead><tr><th>Skill</th><th>Price</th></tr></thead><tbody>" +
        keys.map((k) => "<tr><td>" + esc(k) + "</td><td class='mono'>" +
          Number(prices[k]).toFixed(4) + "</td></tr>").join("") + "</tbody></table>";
    } catch (e) { showError(el, "prices", e); }
  }

  async function loadTasks() {
    const sel = document.getElementById("tasksel");
    try {
      const data = await jget("/tasks");
      const tasks = data.tasks || [];
      sel.innerHTML = tasks.length ? tasks.map((t) =>
        '<option value="' + esc(t.id) + '">' + esc(t.id) + " · " + esc(t.skill) +
        " · " + esc(t.state) + "</option>").join("")
        : '<option value="">(no tasks)</option>';
      const settled = tasks.filter((t) => t.state === "settled").length;
      document.getElementById("kpis").innerHTML =
        '<div class="card"><h3>Tasks tracked</h3><div class="num">' + tasks.length + "</div></div>" +
        '<div class="card"><h3>Settled</h3><div class="num">' + settled + "</div></div>" +
        '<div class="card"><h3>Tape events</h3><div class="num">' + tape.length + "</div></div>";
      const byState = {};
      tasks.forEach((t) => { byState[t.state] = (byState[t.state] || 0) + 1; });
      document.getElementById("expcompare").innerHTML = Object.keys(byState).length
        ? "<table><thead><tr><th>State</th><th>Count</th></tr></thead><tbody>" +
          Object.keys(byState).map((s) => "<tr><td>" + esc(s) + "</td><td class='mono'>" +
            byState[s] + "</td></tr>").join("") + "</tbody></table>"
        : "<p class='muted'>No tasks yet.</p>";
    } catch (e) { showError(document.getElementById("kpis"), "tasks", e); }
  }

  async function loadAgents() {
    const el = document.getElementById("agents");
    try {
      const ids = [...new Set(tape.map((e) => e.payload && e.payload.agent_id).filter(Boolean))];
      if (!ids.length) { showEmpty(el, "agents"); return; }
      let html = "";
      for (const id of ids.slice(0, 24)) {
        try {
          const a = await jget("/agents/" + encodeURIComponent(id));
          html += '<div class="card"><h3>' + esc(id) + "</h3><div>balance <span class='mono'>" +
            esc(a.balance) + "</span></div><div>wins <span class='mono'>" + esc(a.wins) +
            "</span></div><div>status " + esc(a.status) + "</div></div>";
        } catch (e) { html += '<div class="card"><h3>' + esc(id) + "</h3><p class='bad'>unavailable</p></div>"; }
      }
      el.innerHTML = html;
    } catch (e) { showError(el, "agents", e); }
  }

  function renderAuction(tid) {
    const el = document.getElementById("auction");
    if (!tid) { showEmpty(el, "selected task"); return; }
    const evs = tape.filter((e) => e.payload && e.payload.task_id === tid)
      .sort((a, b) => a.seq - b.seq);
    el.innerHTML = evs.length ? evs.map((e) =>
      "<div class='mono'><b>#" + e.seq + "</b> " + esc(e.type) + " <span class='up'>" +
      esc(JSON.stringify(e.payload)) + "</span></div>").join("")
      : "<p class='muted'>No events for this task yet — replay updates live.</p>";
  }

  function pushEvent(e) {
    if (!e || typeof e.seq !== "number" || seenSeq.has(e.seq)) return; // dedupe
    seenSeq.add(e.seq);
    let i = tape.length;
    while (i > 0 && tape[i - 1].seq > e.seq) i--; // ordered insert
    tape.splice(i, 0, e);
    const d = document.getElementById("tape");
    const div = document.createElement("div");
    div.className = "mono";
    div.textContent = "#" + e.seq + " " + e.type;
    d.appendChild(div);
  }

  function connect() {
    setStatus(everConnected ? "reconnecting" : "connecting", "");
    try {
      ws = new WebSocket(API.replace("http", "ws") + "/stream");
    } catch (e) { scheduleRetry(); return; }
    ws.onopen = () => { everConnected = true; backoffMs = 1000; setStatus("connected", "live"); };
    ws.onmessage = (m) => {
      try { pushEvent(JSON.parse(m.data)); } catch (e) { /* ignore malformed frames */ }
      const sel = document.getElementById("tasksel");
      if (sel && sel.value) renderAuction(sel.value);
    };
    ws.onclose = () => { setStatus("disconnected", "retrying…"); scheduleRetry(); };
    ws.onerror = () => { try { ws.close(); } catch (e) { /* noop */ } };
  }

  function scheduleRetry() {
    const wait = Math.min(backoffMs, 30000);
    setStatus("reconnecting", "retry in " + Math.round(wait / 1000) + "s");
    setTimeout(connect, wait);
    backoffMs = Math.min(backoffMs * 2, 30000);
  }

  // Tabs with roving tabindex (keyboard: arrows move, standard tab pattern).
  function initTabs() {
    const tabs = [...document.querySelectorAll('[role="tab"]')];
    function select(tab) {
      tabs.forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      });
    }
    tabs.forEach((t, i) => {
      t.addEventListener("click", () => { select(t); refresh(); });
      t.addEventListener("keydown", (e) => {
        let j = null;
        if (e.key === "ArrowRight") j = (i + 1) % tabs.length;
        if (e.key === "ArrowLeft") j = (i - 1 + tabs.length) % tabs.length;
        if (j !== null) { e.preventDefault(); tabs[j].focus(); select(tabs[j]); refresh(); }
      });
    });
  }

  async function refresh() {
    await loadPrices();
    await loadTasks();
    await loadAgents();
  }

  document.getElementById("replay").addEventListener("click", () => {
    renderAuction(document.getElementById("tasksel").value);
  });
  initTabs();
  refresh().catch(() => {}).finally(() => connect());
})();
