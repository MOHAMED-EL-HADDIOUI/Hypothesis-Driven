/* Market Observatory: prices, KPIs, auction replay, agents, live tape. */
// Same-origin by default (nginx proxies /v1 to the API); set window.API_URL
// when serving this file statically from a different origin than the API.
const API = (window.API_URL || "") + "/v1";
const tape = [];
async function jget(p) {
  const r = await fetch(API + p);
  return r.json();
}
async function loadPrices() {
  const prices = await jget("/market/prices");
  document.getElementById("prices").innerHTML = Object.entries(prices)
    .map(([k, v]) => `<div class="card"><h3>${k}</h3><div class="num">${Number(v).toFixed(2)}</div></div>`)
    .join("");
}
async function loadTasks() {
  const { tasks } = await jget("/tasks");
  const sel = document.getElementById("tasksel");
  sel.innerHTML = tasks.map((t) => `<option value="${t.id}">${t.id} · ${t.skill} · ${t.state}</option>`).join("");
  document.getElementById("kpis").innerHTML =
    `<div class="card"><h3>Open tasks</h3><div class="num">${tasks.length}</div></div>` +
    `<div class="card"><h3>Tape events</h3><div class="num">${tape.length}</div></div>`;
  return tasks.map((t) => t.id);
}
async function loadAgents(ids) {
  const el = document.getElementById("agents");
  el.innerHTML = "";
  for (const id of ids.slice(0, 12)) {
    const a = await jget(`/agents/${id}`);
    el.innerHTML += `<div class="card"><h3>${id}</h3><div>balance ${a.balance}</div><div>wins ${a.wins}</div></div>`;
  }
}
function renderAuction(tid) {
  const evs = tape.filter((e) => e.payload && e.payload.task_id === tid);
  document.getElementById("auction").innerHTML =
    evs.map((e) => `<div><b>${e.seq}</b> ${e.type} <span class="up">${JSON.stringify(e.payload)}</span></div>`).join("") || "no events yet";
}
function connect() {
  const ws = new WebSocket(API.replace("http", "ws") + "/stream");
  ws.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.seq) {
      tape.push(e);
      const d = document.getElementById("tape");
      d.innerHTML += `<div><b>${e.seq}</b> ${e.type}</div>`;
    }
  };
}
document.getElementById("replay").onclick = () => renderAuction(document.getElementById("tasksel").value);
(async () => {
  try {
    await loadPrices();
    const ids = await loadTasks();
    const agents = [...new Set(tape.map((e) => e.payload && e.payload.agent_id).filter(Boolean))];
    if (agents.length) await loadAgents(agents);
    else document.getElementById("agents").innerHTML = "<div class='card'>agents appear once bids land</div>";
    void ids;
  } catch (e) { console.warn(e); }
  connect();
})();
