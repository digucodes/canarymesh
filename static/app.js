"use strict";
const $ = (s) => document.querySelector(s);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const num = (v) => Number(v || 0).toLocaleString();
const label = (v) => String(v || "").replace(/^./, (x) => x.toUpperCase());
const dt = (t) =>
  new Date(t).toISOString().slice(0, 16).replace("T", " ") + "Z";
const tag = (v) =>
  '<span class="tag ' +
  esc(String(v).toLowerCase()) +
  '">' +
  esc(String(v).toUpperCase()) +
  "</span>";
const metric = (title, value, sub = "", cls = "") =>
  '<div class="metric ' +
  esc(cls) +
  '"><span>' +
  esc(title) +
  "</span><strong>" +
  esc(value) +
  "</strong><small>" +
  esc(sub) +
  "</small></div>";
const panel = (title, body, right = "", wrap = true) =>
  '<section class="panel"><div class="panel-head"><h2>' +
  esc(title) +
  "</h2>" +
  right +
  "</div>" +
  (wrap ? '<div class="panel-body">' + body + "</div>" : body) +
  "</section>";
const empty = (msg) => '<div class="empty">' + esc(msg) + "</div>";
const table = (heads, rows) =>
  '<div class="table-wrap"><table><thead><tr>' +
  heads.map((h) => "<th>" + esc(h) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows.join("") +
  "</tbody></table></div>";
let timer;
function toast(message, error = false) {
  const el = $("#toast");
  el.textContent = message;
  el.style.borderColor = error ? "var(--danger)" : "var(--accent)";
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), 5200);
}
async function api(path, data) {
  const r = await fetch(
    path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  const value = await r.json();
  if (!r.ok) throw Error(value.error || "Request failed");
  return value;
}
async function busy(button, fn) {
  if (button) button.disabled = true;
  try {
    await fn();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}
function nav(view) {
  document
    .querySelectorAll(".nav button")
    .forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $("#crumb").textContent =
    {
      overview: "Operations",
      intent: "AI workbench",
      editor: "Policy editor",
      incidents: "Incident queue",
      events: "Event explorer",
      ingest: "Ingestion",
      findings: "Findings",
      exposure: "Exposure graph",
      compare: "Snapshot diff",
      import: "Import",
    }[view] || label(view);
}
function head(title, desc, actions = "") {
  return (
    '<header class="page-head"><div><h1>' +
    esc(title) +
    "</h1><p>" +
    esc(desc) +
    '</p></div><div class="top-actions">' +
    actions +
    "</div></header>"
  );
}
function bind(id, fn) {
  const el = document.getElementById(id);
  if (el) el.addEventListener("click", () => busy(el, fn));
}
const button = (id, text, primary = false) =>
  '<button class="btn ' +
  (primary ? "primary" : "") +
  '" id="' +
  esc(id) +
  '">' +
  esc(text) +
  "</button>";
function jsonBlock(data) {
  return "<pre>" + esc(JSON.stringify(data, null, 2)) + "</pre>";
}
let state = { data: null, view: "overview", caseId: null, filter: "all" };
const serviceIcon = { HTTP: "◉", SSH: "⌁", MYSQL: "▤", FTP: "⇄", RDP: "▣" };
function render() {
  nav(state.view);
  const d = state.data;
  if (!d) {
    $("#content").innerHTML = empty("Loading telemetry");
    return;
  }
  if (state.view === "ingest") {
    renderImport();
    return;
  }
  if (state.view === "events") {
    renderEvents();
    return;
  }
  if (state.view === "incidents") {
    renderCases();
    return;
  }
  const critical = d.incidents.filter(
    (c) => c.severity === "critical" || c.severity === "high",
  ).length;
  const max = Math.max(1, ...d.buckets.map((b) => b.count)),
    top = Math.max(1, ...d.services.map((x) => x.count));
  const bars = d.buckets
    .map(
      (b) =>
        '<div class="bar" title="' +
        esc(dt(b.ts) + " · " + b.count + " events") +
        '" style="height:' +
        Math.max(4, (b.count / max) * 100) +
        '%"></div>',
    )
    .join("");
  const services = d.services
    .map(
      (s) =>
        '<div class="barline"><span>' +
        esc(s.service) +
        '</span><div class="bar-track"><div class="bar-fill" style="width:' +
        (s.count / top) * 100 +
        '%"></div></div><strong>' +
        s.count +
        "</strong></div>",
    )
    .join("");
  const sensors = d.sensors
    .map(
      (s) =>
        '<div class="listrow"><div><strong>⌬ &nbsp;' +
        esc(s.node) +
        '</strong><span class="detail">Last event · ' +
        esc(dt(s.last_seen)) +
        '</span></div><span class="tag neutral">Seen</span></div>',
    )
    .join("");
  $("#content").innerHTML =
    head(
      "Deception operations",
      "Correlate activity across decoy sensors. Inspect evidence, triage incidents and import your own logs.",
      button("seed", "Load lab events", true),
    ) +
    '<div class="metrics">' +
    metric(
      "Events ingested",
      num(d.counts.events),
      "Unique normalized events",
    ) +
    metric("Source addresses", num(d.counts.sources), "Distinct source IPs") +
    metric("Observed sensors", num(d.counts.sensors), "Not a heartbeat check") +
    metric(
      "High / critical",
      critical,
      "Recent incident windows",
      critical ? "hot" : "",
    ) +
    "</div>" +
    '<div class="split">' +
    panel(
      "Event-time activity",
      d.buckets.length
        ? '<div class="chart">' +
            bars +
            '</div><div class="chart-labels"><span>' +
            dt(d.buckets[0].ts) +
            "</span><span>" +
            dt(d.buckets.at(-1).ts) +
            "</span></div>"
        : empty("No events yet"),
      "<small>5-minute active windows · gaps omitted</small>",
    ) +
    panel("Service distribution", services || empty("No service telemetry")) +
    "</div>" +
    '<div class="split">' +
    panel(
      "Prioritized incident queue",
      caseTable(d.incidents.slice(0, 6)),
      button("allcases", "Open queue"),
      false,
    ) +
    panel(
      "Sensor inventory",
      sensors || empty("Import events to discover sensors"),
    ) +
    "</div>" +
    '<div class="audit-note">Data provenance: ' +
    esc(
      d.origins.map((o) => o.origin + " " + o.count).join(" · ") ||
        "No records",
    ) +
    ". Scores are heuristic prioritization, not attacker attribution.</div>";
  bind("seed", async () => {
    const r = await api("/api/demo", {});
    await load();
    toast(r.accepted + " new events · " + r.duplicates + " duplicates");
  });
  bind("allcases", async () => {
    state.view = "incidents";
    render();
  });
  attachCases();
}
function caseTable(cases) {
  return cases.length
    ? table(
        ["Source / window", "Severity", "Score", "Events", "Sensors", "Status"],
        cases.map(
          (c) =>
            '<tr class="clickable" tabindex="0" data-case="' +
            esc(c.id) +
            '"><td class="mono">' +
            esc(c.source) +
            '<div class="smallstat">' +
            dt(c.first_seen) +
            "</div></td><td>" +
            tag(c.severity) +
            '</td><td><div class="case-score"><strong>' +
            c.score +
            '</strong><div class="bar-track"><div class="bar-fill" style="width:' +
            c.score +
            '%"></div></div></div></td><td>' +
            c.count +
            "</td><td>" +
            c.sensor_count +
            "</td><td>" +
            tag(c.status) +
            "</td></tr>",
        ),
      )
    : empty("No correlated incidents");
}
function attachCases() {
  document.querySelectorAll("[data-case]").forEach((e) => {
    const action = () => {
      state.caseId = e.dataset.case;
      state.view = "incidents";
      render();
    };
    e.addEventListener("click", action);
    e.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") action();
    });
  });
}
function renderCases() {
  const d = state.data;
  let incidents =
    state.filter === "all"
      ? d.incidents
      : d.incidents.filter((c) => c.status === state.filter);
  const c = d.incidents.find((c) => c.id === state.caseId) || incidents[0];
  let details = c
    ? '<div class="spaced">' +
      tag(c.severity) +
      tag(c.status) +
      '</div><p class="mono">' +
      esc(c.source) +
      '</p><div class="listrow"><span>Window start</span><strong>' +
      dt(c.bucket * 300000) +
      '</strong></div><div class="listrow"><span>Sensors</span><strong>' +
      esc(c.sensors.join(", ")) +
      '</strong></div><div class="listrow"><span>Services</span><strong>' +
      esc(c.services.join(", ")) +
      '</strong></div><div class="section-title">Score decomposition</div>' +
      Object.entries(c.score_components)
        .map(
          ([k, v]) =>
            '<div class="listrow"><span>' +
            esc(k.replaceAll("_", " ")) +
            "</span><strong>+" +
            v +
            "</strong></div>",
        )
        .join("") +
      '<div class="spaced">' +
      button("ack", "Acknowledge") +
      button("resolve", "Resolve", true) +
      button("reopen", "Reopen") +
      "</div>"
    : empty("Select an incident");
  $("#content").innerHTML =
    head(
      "Incident queue",
      "Fixed five-minute event-time windows; late arrivals update the same incident.",
    ) +
    '<div class="toolbar"><span class="muted">' +
    incidents.length +
    ' incidents</span><select id="case-filter" aria-label="Case status">' +
    ["all", "open", "acknowledged", "resolved"]
      .map(
        (v) =>
          '<option value="' +
          v +
          '" ' +
          (state.filter === v ? "selected" : "") +
          ">" +
          label(v) +
          "</option>",
      )
      .join("") +
    '</select></div><div class="split">' +
    panel("Correlated activity", caseTable(incidents), "", false) +
    panel("Case detail", details) +
    "</div>";
  $("#case-filter").addEventListener("change", (e) => {
    state.filter = e.target.value;
    state.caseId = null;
    renderCases();
  });
  attachCases();
  for (const [id, status] of [
    ["ack", "acknowledged"],
    ["resolve", "resolved"],
    ["reopen", "open"],
  ])
    bind(id, async () => {
      await api("/api/status", { id: c.id, status });
      await load(false);
      toast("Case " + status);
    });
}
function renderEvents() {
  const data = state.data.events;
  $("#content").innerHTML =
    head(
      "Event explorer",
      "Latest 100 canonical events. Credential values and raw payloads are never retained.",
    ) +
    panel(
      "Recent telemetry",
      table(
        [
          "UTC time",
          "Sensor",
          "Source",
          "Destination",
          "Service",
          "Event type",
          "Origin",
        ],
        data.map(
          (e) =>
            '<tr><td class="mono">' +
            dt(e.ts) +
            "</td><td>" +
            esc(e.sensor) +
            '</td><td class="mono">' +
            esc(e.source) +
            '</td><td class="mono">' +
            esc(e.destination) +
            ":" +
            e.port +
            "</td><td>" +
            esc(e.service) +
            "</td><td>" +
            e.logtype +
            "</td><td>" +
            esc(e.origin) +
            "</td></tr>",
        ),
      ),
      "<small>" + data.length + " records</small>",
      false,
    );
}
function renderImport() {
  $("#content").innerHTML =
    head(
      "Ingestion",
      "Import an OpenCanary-compatible JSON array or JSON Lines file. Only canonical metadata is retained.",
    ) +
    panel(
      "Import telemetry",
      '<div class="field"><label for="file">OpenCanary export (.json or .jsonl)</label><input id="file" type="file" accept=".json,.jsonl,.log,text/plain,application/json"></div>' +
        button("import", "Import events", true) +
        '<div class="callout">Duplicate records are ignored. Malformed records are reported without compromising valid rows. For live sensors, use collector.py with an ingest token.</div>',
    ) +
    panel(
      "Live lab workflow",
      '<ol class="detail"><li>Start the workstation with CANARYMESH_INGEST_TOKEN set.</li><li>Run scripts/live_lab.py to produce harmless loopback traffic.</li><li>Tail the JSONL log with collector.py.</li></ol>',
    );
  bind("import", async () => {
    const f = $("#file").files[0];
    if (!f) throw Error("Choose a log file first");
    const text = await f.text();
    let events;
    try {
      events = JSON.parse(text);
    } catch {
      events = text
        .split(/\r?\n/)
        .filter(Boolean)
        .map((v) => {
          try {
            return JSON.parse(v);
          } catch {
            return null;
          }
        });
    }
    const r = await api("/api/import", { events });
    await load(false);
    toast(
      r.accepted +
        " accepted · " +
        r.duplicates +
        " duplicate · " +
        r.rejected +
        " rejected",
    );
  });
}
async function load(reset = false) {
  state.data = await api("/api/dashboard");
  if (reset) state.view = "overview";
  render();
}
document.querySelectorAll(".nav button").forEach((e) =>
  e.addEventListener("click", () => {
    state.view = e.dataset.view;
    render();
  }),
);
bind("refresh", () => load());
busy(null, async () => {
  await load();
  if (!state.data.counts.events) {
    await api("/api/demo", {});
    await load();
  }
});
