const byId = (id) => document.getElementById(id);
const activityItems = new Map();
const agentStates = new Map();
let activeFilter = "all";
let modelNames = new Set();
let simulatorRunning = false;
let toastTimer;

const agentIcons = { pull_forward_planner: "↗", breakdown_classifier: "⌁", recovery_planner: "↺", route_optimizer: "⌖" };
const activityIcons = {
  event_received: "↘", event_generated: "✳", projection_updated: "▦", agent_started: "⌘",
  model_request: "↑", model_response: "↓", proposal_created: "◇", agent_completed: "✓",
  agent_failed: "!", model_fallback: "△", no_agent_match: "·", generator_started: "✳",
  generator_request: "↑", generator_response: "↓", generator_fallback: "△",
  simulator_feedback_queued: "↶", simulator_started: "▶", simulator_stopped: "■", simulator_failed: "!",
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
}

function shortText(value, length = 210) {
  const text = String(value ?? "");
  return text.length > length ? `${text.slice(0, length)}…` : text;
}

function ago(value) {
  const date = new Date(value);
  const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (seconds < 5) return "now";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function labelFor(name) {
  return name ? name.replaceAll("_", " ") : "runtime";
}

function categoryFor(kind) {
  if (kind.includes("feedback")) return "feedback";
  if (kind.includes("model") || kind.includes("generator_request") || kind.includes("generator_response")) return "model";
  if (kind.includes("agent") || kind.includes("generator")) return "agent";
  if (kind.includes("event")) return "signal";
  return "agent";
}

function displayName(entry) {
  const name = entry.capability || entry.metadata?.source_agent;
  return name ? labelFor(name) : "mesh runtime";
}

function activityCard(entry) {
  const kind = entry.kind || "activity";
  const model = entry.metadata?.model;
  const id = Number(entry.activity_id);
  const detail = { event_id: entry.event_id, capability: entry.capability, ...entry.metadata };
  return `<article class="activity-item kind-${escapeHtml(kind)}" data-id="${id}" data-category="${categoryFor(kind)}">
    <span class="activity-symbol">${activityIcons[kind] || "·"}</span>
    <div class="activity-main">
      <div class="activity-topline"><span class="activity-name">${escapeHtml(displayName(entry))}</span>
        <span class="activity-tag agent-tag">${escapeHtml(kind.replaceAll("_", " "))}</span>
        ${model ? `<span class="activity-tag model-tag">${escapeHtml(model)}</span>` : ""}
      </div>
      <div class="activity-message">${escapeHtml(shortText(entry.message))}</div>
      <pre class="activity-details">${escapeHtml(JSON.stringify(detail, null, 2))}</pre>
    </div>
    <time class="activity-time" datetime="${escapeHtml(entry.created_at)}">${ago(entry.created_at)}</time>
  </article>`;
}

function renderActivity() {
  const list = byId("activity-list");
  const entries = [...activityItems.values()].sort((a, b) => Number(b.activity_id) - Number(a.activity_id));
  const filtered = activeFilter === "all" ? entries : entries.filter((entry) => categoryFor(entry.kind) === activeFilter);
  byId("activity-count").textContent = String(entries.length);
  if (!filtered.length) {
    list.innerHTML = `<div class="empty-state"><span class="empty-orbit">◌</span><b>${entries.length ? "No matching activity" : "Waiting for the first signal"}</b><p>${entries.length ? "Choose another filter to see the runtime trace." : "Start the demo or send a signal to watch the runtime work."}</p></div>`;
    return;
  }
  list.innerHTML = filtered.slice(0, 100).map(activityCard).join("");
  list.querySelectorAll(".activity-item").forEach((item) => item.addEventListener("click", () => item.classList.toggle("expanded")));
}

function updateAgentState(entry) {
  const name = entry.capability;
  if (!name) return;
  if (["agent_started", "generator_started", "generator_request"].includes(entry.kind)) {
    agentStates.set(name, { status: "working", model: entry.metadata?.model });
  }
  if (["agent_completed", "agent_failed", "event_generated", "generator_response", "generator_fallback"].includes(entry.kind)) {
    agentStates.set(name, { status: "idle", model: entry.metadata?.model });
  }
}

function handleActivity(entry) {
  if (entry.activity_id == null) return;
  const activityId = Number(entry.activity_id);
  if (activityItems.has(activityId)) return;
  activityItems.set(activityId, entry);
  updateAgentState(entry);
  renderActivity();
  renderAgents();
  if (entry.kind === "projection_updated") addState(entry);
  if (entry.kind === "proposal_created") addProposalFromActivity(entry);
  if (entry.kind === "simulator_feedback_queued") {
    byId("feedback-state").textContent = "FEEDBACK QUEUED · NEXT TURN";
    byId("feedback-state").style.color = "#dba3c1";
  }
  if (entry.kind === "generator_request" && (entry.metadata?.feedback_event_ids || []).length) {
    byId("feedback-state").textContent = "FEEDBACK IN MODEL CONTEXT";
    byId("feedback-state").style.color = "#c0f078";
  }
  if (entry.kind === "simulator_started") setSimulatorState(true);
  if (entry.kind === "simulator_stopped" || entry.kind === "simulator_failed") setSimulatorState(false);
  updateMetricFromActivity(entry);
}

function addState(entry) {
  const stateList = byId("state-list");
  const current = [...stateList.querySelectorAll(".state-item")];
  const keys = entry.metadata?.entity_keys || {};
  const descriptions = Object.entries(keys).map(([kind, id]) => `${kind}: ${id}`).join(" · ");
  stateList.querySelector(".small-empty")?.remove();
  stateList.insertAdjacentHTML("afterbegin", `<div class="state-item"><span class="state-mark">▦</span><span class="state-copy"><b>Projection updated</b><small>${escapeHtml(descriptions || entry.message)}</small></span><time class="state-time">${ago(entry.created_at)}</time></div>`);
  while (stateList.querySelectorAll(".state-item").length > 5) stateList.lastElementChild.remove();
  byId("state-count").textContent = String(Math.min(current.length + 1, 5));
}

function addProposalFromActivity(entry) {
  // Proposal cards are refreshed from the database, while the activity trace updates immediately.
  loadProposals();
}

function updateMetricFromActivity(entry) {
  const current = (id) => Number.parseInt(byId(id).textContent, 10) || 0;
  if (entry.kind === "event_received") byId("metric-events").textContent = String(current("metric-events") + 1);
  if (entry.kind === "agent_started") byId("metric-active").innerHTML = `${Math.max(0, current("metric-active") + 1)}<span class="metric-unit"> / 4</span>`;
  if (entry.kind === "agent_completed" || entry.kind === "agent_failed") byId("metric-active").innerHTML = `${Math.max(0, current("metric-active") - 1)}<span class="metric-unit"> / 4</span>`;
  if (entry.kind === "proposal_created") byId("metric-proposals").textContent = String(current("metric-proposals") + 1);
  byId("nav-proposal-count").textContent = byId("metric-proposals").textContent;
}

function modelIsReady(name) {
  return [...modelNames].some((model) => model === name || model.startsWith(`${name}:`));
}

function renderOneAgent(agent, generator = false) {
  const state = agentStates.get(agent.name) || { status: "idle" };
  const ready = modelIsReady(agent.model);
  const icon = generator ? "✳" : (agentIcons[agent.name] || "⌘");
  return `<article class="agent-card ${state.status === "working" ? "working" : ""}">
    <span class="agent-avatar ${generator ? "generator" : ""}">${icon}</span>
    <div class="agent-info"><div class="agent-name">${escapeHtml(agent.label)}</div>
      <div class="agent-task">${escapeHtml(agent.task)}</div>
      <div class="agent-model"><i class="${ready ? "model-ready" : "model-ready model-missing"}"></i>${escapeHtml(agent.model)} <span>${ready ? "ready" : "pulling"}</span></div>
    </div>
    <span class="agent-state ${state.status === "working" ? "working" : ""}">${state.status === "working" ? "WORKING" : "IDLE"}</span>
  </article>`;
}

let generatorAgents = [];
let capabilityAgents = [];
function renderAgents() {
  byId("generator-list").innerHTML = generatorAgents.map((agent) => renderOneAgent(agent, true)).join("");
  byId("capability-list").innerHTML = capabilityAgents.map((agent) => renderOneAgent(agent)).join("");
}

function renderProposals(proposals) {
  const list = byId("proposal-list");
  if (!proposals.length) {
    list.innerHTML = `<div class="small-empty">No proposals yet. Signals activate capabilities that write here.</div>`;
    return;
  }
  list.innerHTML = proposals.slice(0, 6).map((proposal) => `<article class="proposal-card">
    <div class="proposal-card-top"><b>${escapeHtml(proposal.summary)}</b><span class="proposal-mode">${escapeHtml(proposal.mode || "shadow")}</span></div>
    <p>${escapeHtml(shortText(proposal.rationale, 180))}</p>
    <div class="proposal-card-foot"><span>${escapeHtml(labelFor(proposal.capability))}</span><span>${ago(proposal.created_at)}</span></div>
  </article>`).join("");
}

function setSimulatorState(running) {
  simulatorRunning = running;
  const button = byId("simulator-button");
  button.classList.toggle("running", running);
  button.querySelector(".button-symbol").textContent = running ? "■" : "▶";
  button.querySelector("span:last-child").textContent = running ? "Stop live demo" : "Start live demo";
  byId("generator-status").textContent = running ? "RUNNING" : "OFF";
  byId("generator-status").classList.toggle("on", running);
  byId("source-live").textContent = running ? "LIVE" : "IDLE";
  byId("source-live").style.color = running ? "#c0f078" : "#75816f";
  document.querySelector(".pipeline").classList.toggle("active", running);
}

function toast(message) {
  const node = byId("toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("show"), 3000);
}

async function getJson(path) {
  const response = await fetch(path, { headers: { accept: "application/json" } });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

async function loadProposals() {
  try {
    const proposals = await getJson("/proposals?limit=6");
    renderProposals(proposals);
  } catch (error) { console.warn(error); }
}

async function refreshDashboard() {
  try {
    const [summary, activity, agents, simulator, models, proposals, activations] = await Promise.all([
      getJson("/dashboard"), getJson("/activity?limit=100"), getJson("/agents"),
      getJson("/simulator/status"), getJson("/models"), getJson("/proposals?limit=6"),
      getJson("/activations?limit=100"),
    ]);
    byId("metric-events").textContent = String(summary.events);
    byId("metric-activations").textContent = String(summary.activations);
    byId("metric-active").innerHTML = `${summary.active_agents}<span class="metric-unit"> / 4</span>`;
    byId("metric-proposals").textContent = String(summary.proposals);
    byId("nav-proposal-count").textContent = String(summary.proposals);
    generatorAgents = simulator.generators;
    capabilityAgents = agents;
    modelNames = new Set(models.models || []);
    byId("ollama-state").textContent = models.available ? "ready" : "offline";
    byId("ollama-state").style.color = models.available ? "#afd77c" : "#d2957b";
    for (const activation of activations) {
      if (activation.status === "running") agentStates.set(activation.capability, { status: "working" });
    }
    byId("state-list").innerHTML = "";
    byId("state-count").textContent = "0";
    let feedbackLabel = "AWAITING DEMO";
    for (const entry of [...activity].reverse()) {
      activityItems.set(Number(entry.activity_id), entry);
      updateAgentState(entry);
      if (entry.kind === "projection_updated") addState(entry);
      if (entry.kind === "simulator_feedback_queued") feedbackLabel = "FEEDBACK QUEUED · NEXT TURN";
      if (entry.kind === "generator_request" && (entry.metadata?.feedback_event_ids || []).length) {
        feedbackLabel = "FEEDBACK IN MODEL CONTEXT";
      }
    }
    byId("feedback-state").textContent = feedbackLabel;
    byId("feedback-state").style.color = feedbackLabel.includes("MODEL CONTEXT") ? "#c0f078" : "";
    renderActivity();
    renderAgents();
    renderProposals(proposals);
    setSimulatorState(simulator.running);
  } catch (error) {
    console.error(error);
    toast("Could not load runtime state. Is the API still running?");
  }
}

function connectActivityStream() {
  const source = new EventSource("/stream");
  source.addEventListener("open", () => {
    byId("connection-pill").classList.remove("offline");
    byId("connection-label").textContent = "Live stream";
  });
  source.addEventListener("activity", (event) => {
    try { handleActivity(JSON.parse(event.data)); } catch (error) { console.error("Bad activity frame", error); }
  });
  source.addEventListener("error", () => {
    byId("connection-pill").classList.add("offline");
    byId("connection-label").textContent = "Reconnecting";
  });
}

async function startStopSimulator() {
  try {
    const path = simulatorRunning ? "/simulator/stop" : "/simulator/start";
    const response = await fetch(path, { method: "POST" });
    if (!response.ok) throw new Error(`Simulator request failed (${response.status})`);
    const result = await response.json();
    setSimulatorState(!simulatorRunning);
    toast(result.status === "started" ? "Input agents are starting their first turns." : `Demo ${result.status.replaceAll("_", " ")}.`);
  } catch (error) { toast(error.message); }
}

async function sendManualSignal() {
  const now = new Date().toISOString();
  const examples = [
    { event_type: "order.cancelled", entity_keys: { order_id: `ORD-MAN-${Date.now()}`, technician_id: "TECH-DEMO-01" }, payload: { reason_code: "CUSTOMER_CANCELLED", confirmed_by_source: true } },
    { event_type: "technician.breakdown_reported", entity_keys: { technician_id: "TECH-DEMO-02" }, payload: { breakdown_type: "vehicle_unavailable", affected_order_ids: ["ORD-DEMO-17", "ORD-DEMO-18"] } },
    { event_type: "technician.job_completed", entity_keys: { technician_id: "TECH-DEMO-03", order_id: "ORD-DEMO-22", route_id: "ROUTE-DEMO-03" }, payload: { actual_duration_minutes: 68, completion_status: "completed" } },
  ];
  const event = examples[Math.floor(Math.random() * examples.length)];
  try {
    const response = await fetch("/events", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ ...event, event_version: 1, event_id: crypto.randomUUID(), occurred_at: now }),
    });
    if (!response.ok) throw new Error(`Signal was rejected (${response.status})`);
    const result = await response.json();
    toast(`Signal accepted at ${result.topic} · offset ${result.offset}`);
  } catch (error) { toast(error.message); }
}

byId("simulator-button").addEventListener("click", startStopSimulator);
byId("manual-event-button").addEventListener("click", sendManualSignal);
byId("refresh-button").addEventListener("click", refreshDashboard);
byId("activity-filters").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-filter]");
  if (!button) return;
  activeFilter = button.dataset.filter;
  byId("activity-filters").querySelectorAll("button").forEach((item) => item.classList.toggle("active", item === button));
  renderActivity();
});

refreshDashboard();
connectActivityStream();
setInterval(refreshDashboard, 15000);
