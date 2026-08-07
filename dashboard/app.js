const $ = (id) => document.getElementById(id);
let latest = null;

function pct(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return `${Number(v).toFixed(0)}%`;
}
function num(v, unit = "") {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return `${Number(v).toFixed(0)}${unit}`;
}
function severity(sample) {
  const incidents = sample?.active_incidents || [];
  if (incidents.some((i) => i.severity === "critical")) return "critical";
  if (incidents.length) return "warning";
  return "healthy";
}
function setText(id, text) { const el = $(id); if (el) el.textContent = text; }

function render(sample) {
  latest = sample;
  const gpus = sample.gpus || [];
  if (sample.app_name) document.title = `${sample.app_name} Dashboard`;
  if (sample.app_version) $("appVersion").textContent = `Watchdog v${sample.app_version}`;
  const state = severity(sample);
  document.body.dataset.state = state;
  const maxGpu = Math.max(0, ...gpus.map((g) => g.utilization_percent || 0));
  const hottest = Math.max(0, ...gpus.map((g) => g.hotspot_temperature_c || g.temperature_c || 0));
  const maxVram = Math.max(0, ...gpus.map((g) => ((g.vram_used_mib || 0) / Math.max(g.vram_total_mib || 1, 1)) * 100));
  setText("plainSummary", state === "healthy" ? "All monitored hardware looks steady." : state === "critical" ? "Critical hardware event needs attention." : "Watchdog sees a warning worth reviewing.");
  setText("statusText", state.toUpperCase());
  setText("statusDetail", `${gpus.length} GPU record(s), ${sample.profile} profile, collector overhead estimate ${sample.collector?.overhead_cpu_percent_estimate ?? "—"}% CPU.`);
  setText("cpu", pct(sample.cpu_percent));
  setText("ram", pct(sample.memory_percent));
  setText("gpu", pct(maxGpu));
  setText("temp", num(hottest, "°C"));
  setText("vram", pct(maxVram));

  $("gpuCards").innerHTML = gpus.map((g) => {
    const name = g.identity?.name || "GPU";
    const util = g.utilization_percent || 0;
    const vram = ((g.vram_used_mib || 0) / Math.max(g.vram_total_mib || 1, 1)) * 100;
    const caps = Object.entries(g.capabilities || {}).filter(([, c]) => c.status !== "available").map(([k]) => k);
    return `<article class="card gpu-card">
      <span class="label">${g.identity?.vendor || "gpu"} · ${g.role || "unknown"}</span>
      <h2>${name}</h2>
      <div class="bar"><span style="width:${Math.min(util,100)}%"></span></div>
      <p>Util ${pct(util)} · VRAM ${num(g.vram_used_mib, " MiB")} / ${num(g.vram_total_mib, " MiB")} · Power ${num(g.board_power_w, "W")}</p>
      <div class="chips">
        <span class="chip">Core ${num(g.temperature_c, "°C")}</span>
        <span class="chip">Hotspot ${num(g.hotspot_temperature_c, "°C")}</span>
        <span class="chip">Fan ${pct(g.fan_percent)}</span>
        <span class="chip">PCIe ${g.pcie_link_gen || "—"} x${g.pcie_link_width || "—"}</span>
        ${(g.throttle_reasons || []).map((r) => `<span class="chip">Throttle: ${r}</span>`).join("")}
        ${caps.map((c) => `<span class="chip">Missing: ${c}</span>`).join("")}
      </div>
    </article>`;
  }).join("") || `<article class="card"><h2>No supported GPU telemetry yet</h2><p class="muted">The dashboard stays online and reports provider capability status instead of failing.</p></article>`;

  $("roleList").innerHTML = gpus.map((g) => `<div class="row"><strong>${g.role}</strong><br><span class="muted">${g.identity?.stable_id}</span></div>`).join("");
  $("providerList").innerHTML = Object.entries(sample.providers || {}).map(([name, h]) => `<div class="row"><strong>${name}</strong> ${h.available ? "available" : "unavailable"}<br><span class="muted">${h.capabilities?.backend || ""} ${h.last_error || ""}</span></div>`).join("");
  $("incidentList").innerHTML = (sample.active_incidents || []).map((i) => `<div class="event ${i.severity}"><strong>${i.title}</strong><br><span class="muted">${i.details || ""}</span></div>`).join("") || `<p class="muted">No active incidents.</p>`;
  $("driverList").innerHTML = gpus.flatMap((g) => (g.driver_events || []).map((e) => `<div class="event warning"><strong>${e.ProviderName || "Driver event"} ${e.Id || ""}</strong><br><span class="muted">${String(e.Message || "").slice(0, 220)}</span></div>`)).join("") || `<p class="muted">No recent display-driver or WHEA events.</p>`;
  $("crashList").innerHTML = `<div class="row">Rolling pre-crash buffer: ${sample.collector?.buffer_samples || 0} samples</div><div class="row">Missed samples: ${sample.collector?.missed_samples || 0}</div>`;
  $("processList").innerHTML = gpus.flatMap((g) => (g.processes || []).map((p) => `<div class="row"><strong>PID ${p.pid || "—"}</strong> ${p.name || ""}<br><span class="muted">${p.used_vram_mib || "—"} MiB VRAM · ${g.identity?.name}</span></div>`)).join("") || `<p class="muted">No GPU processes reported by providers.</p>`;
  $("settingsText").textContent = `Automatic mode is active. Current profile: ${sample.profile}. The collector changes sampling rate during incidents and keeps normal LLM utilization quiet.`;
  $("rawJson").textContent = JSON.stringify(sample, null, 2);
}

async function fetchLatest() {
  try {
    const res = await fetch("/api/telemetry/latest");
    render(await res.json());
  } catch {
    setText("statusText", "DISCONNECTED");
    setText("statusDetail", "REST API is not reachable.");
  }
}
function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/telemetry`);
  ws.onmessage = (event) => render(JSON.parse(event.data));
  ws.onclose = () => setTimeout(connectWs, 3000);
}

document.querySelectorAll("[data-view]").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll("[data-view]").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  document.body.dataset.view = btn.dataset.view;
}));
document.querySelectorAll("[data-action]").forEach((btn) => btn.addEventListener("click", async () => {
  const a = btn.dataset.action;
  const path = a === "pause" ? "/api/control/pause?seconds=900" : a === "maintenance" ? "/api/control/maintenance?enabled=true" : a === "test" ? "/api/control/test-alert" : "/api/control/forensic-burst?reason=dashboard";
  await fetch(path, {method: "POST"});
  fetchLatest();
}));
document.querySelectorAll("[data-export]").forEach((btn) => btn.addEventListener("click", () => {
  const fmt = btn.dataset.export;
  window.location.href = `/api/export/raw?format=${encodeURIComponent(fmt)}&limit=500`;
}));
document.querySelectorAll("[data-freeze-frame]").forEach((btn) => btn.addEventListener("click", async () => {
  btn.disabled = true;
  const result = $("freezeFrameResult");
  if (result) result.textContent = "Creating crash freeze frame from Windows events and Watchdog telemetry…";
  try {
    const res = await fetch("/api/crashes/freeze-frame?before_minutes=45&after_minutes=120", {method: "POST"});
    const payload = await res.json();
    if (!res.ok) throw new Error(payload.detail || "Freeze frame failed");
    const frame = payload.frame || {};
    const exports = payload.exports || {};
    if (result) {
      result.innerHTML = `<strong>Freeze frame created:</strong> ${frame.plain_language_summary || frame.event_key}<br><span class="muted">${Object.values(exports).filter(Boolean).join("<br>")}</span>`;
    }
    $("rawJson").textContent = JSON.stringify(frame, null, 2);
  } catch (err) {
    if (result) result.textContent = `Freeze frame failed: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}));

document.body.dataset.view = "standard";
fetchLatest();
connectWs();
setInterval(fetchLatest, 10000);

