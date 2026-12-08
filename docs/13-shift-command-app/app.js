import { SnapshotSource, FabricDaxSource, DatabricksSource, QUERIES } from "./data-sources.js";
import { projectShift, alerts } from "./projection.js";

// ---------- choose the data source ----------
// ?source=fabric&workspace=<id>&dataset=<id> in a Fabric App (the host supplies window.fabricGetToken),
// ?source=databricks inside the Databricks App, otherwise the saved snapshot.
const params = new URLSearchParams(location.search);
const META_URL = "snapshot.json";
async function makeSource() {
  const kind = params.get("source") || "snapshot";
  if (kind === "snapshot") return new SnapshotSource(META_URL);
  const meta = await (await fetch(META_URL)).json();    // plant, shift and replay settings
  delete meta.steps;
  if (kind === "fabric") {
    return new FabricDaxSource({ workspaceId: params.get("workspace"), datasetId: params.get("dataset"),
                                 getToken: window.fabricGetToken, meta });
  }
  return new DatabricksSource({ meta });
}

// ---------- helpers ----------
const $ = id => document.getElementById(id);
const C = { ink: "#efefef", ink2: "#9c9c9c", grid: "#303030", axis: "#474747", blue: "#338ced", orange: "#e76624",
            good: "#0aac23", warning: "#fbb315", critical: "#dc3c3d" };
const pct = (v, d = 1) => v == null ? "–" : (v * 100).toFixed(d) + "%";
const n0 = v => v == null ? "–" : Math.round(v).toLocaleString("en-IN");
let META, SOURCE, START_H, SHIFT_MIN;
const clockAt = m => { const t = START_H * 60 + m; return `${String(Math.floor(t / 60) % 24).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`; };
const tsAt = m => { const d = new Date(`${META.shift.date}T00:00:00`); d.setMinutes(START_H * 60 + m); return d; };
const STATE = { Running: ["good", "●", "Running"], Starved: ["warning", "▲", "Starved"], Blocked: ["warning", "▲", "Blocked"],
                Down: ["critical", "■", "Down"], Changeover: ["planned", "◇", "Changeover"], "Planned stop": ["planned", "◇", "Planned stop"] };
const badge = (level, icon, text) => `<span class="badge ${level}"><span aria-hidden="true">${icon}</span>${text}</span>`;
const charts = {};
function chart(id) {
  charts[id] ??= echarts.init($(id), null, { renderer: "svg" });
  return charts[id];
}
const baseAxis = { axisLine: { lineStyle: { color: C.axis } }, axisTick: { show: false }, axisLabel: { color: C.ink2 },
                   splitLine: { lineStyle: { color: C.grid } } };

// ---------- render ----------
let decision = { start: null, minutes: null };
let lastData = null;

async function load(asOf) {
  const p = { asOfMinute: asOf, asOf: tsAt(asOf), shiftId: META.shift.shift_id };
  const entries = await Promise.all(QUERIES.map(async q => [q, await SOURCE.query(q, p)]));
  return Object.fromEntries(entries);
}

async function render(asOf) {
  const d = await load(asOf);
  lastData = { d, asOf };
  $("clock").textContent = clockAt(asOf);
  $("clockSub").textContent = asOf >= SHIFT_MIN ? "Shift complete" : `${SHIFT_MIN - asOf} min left in the shift`;
  renderHero(d, asOf);
  renderFlow(d);
  renderHourly(d);
  renderStops(d);
  renderDecision(d, asOf);
  renderAlerts(d);
}

function renderHero(d, asOf) {
  const k = d.shift_kpis;
  const gap = k.good_units - k.plan_units_to_now;
  const proj = projectShift(k, d.planned_stops, asOf);
  const short = proj.units - k.plan_units_shift;
  const hist = d.shift_history.map(h => h.good_units_by_now).sort((a, b) => a - b);
  const rank = hist.filter(v => v > k.good_units).length + 1;
  const med = hist.length ? hist[Math.floor(hist.length / 2)] : null;
  const gapBadge = Math.abs(gap) < 3 ? badge("good", "●", "On plan")
    : gap > 0 ? badge("good", "▲", `${n0(gap)} ahead of plan`) : badge(gap < -15 ? "critical" : "warning", "▼", `${n0(-gap)} behind plan`);
  const projBadge = asOf >= SHIFT_MIN ? (short >= 0 ? badge("good", "●", "Plan met") : badge("critical", "▼", `${n0(-short)} short`))
    : short >= 0 ? badge("good", "▲", "Plan reachable") : badge(short < -20 ? "critical" : "warning", "▼", `${n0(-short)} short at this pace`);
  const bar = (lbl, v) => `<span>${lbl}</span><span class="bar"><i style="width:${Math.min(100, (v ?? 0) * 100)}%"></i></span><b>${pct(v)}</b>`;
  $("hero").innerHTML = `
    <div class="tile"><div class="label">Good units</div>
      <div class="big">${n0(k.good_units)} <small>/ ${n0(k.plan_units_to_now)} planned by now</small></div>
      ${gapBadge}<div class="sub">Shift plan ${n0(k.plan_units_shift)} · ${n0(k.good_units_per_hour_last_60)} packed in the last hour</div></div>
    <div class="tile"><div class="label">${asOf >= SHIFT_MIN ? "End of shift" : "Projected end of shift"}</div>
      <div class="big">${n0(asOf >= SHIFT_MIN ? k.good_units : proj.units)} <small>/ ${n0(k.plan_units_shift)}</small></div>
      ${projBadge}<div class="sub">${asOf >= SHIFT_MIN ? "Final count" : `Weld pace ${proj.pace.toFixed(0)}/h after rework, ${proj.minutes} productive min left`}</div></div>
    <div class="tile"><div class="label">Line OEE (shift to date)</div>
      <div class="big">${pct(k.oee)}</div>
      <div class="apq">${bar("Availability", k.availability)}${bar("Performance", k.performance)}${bar("Quality", k.quality)}</div></div>
    <div class="tile"><div class="label">Same time, last ${hist.length} late shifts</div>
      <div class="big">${hist.length ? `${n0(hist[0])}–${n0(hist[hist.length - 1])}` : "–"}</div>
      ${rank > hist.length ? badge("warning", "▼", `Today ${n0(k.good_units)}: lowest of ${hist.length + 1}`) : badge("good", "●", `Today ${n0(k.good_units)}: #${rank} of ${hist.length + 1}`)}
      <div class="sub">Median ${n0(med)} good units by ${clockAt(asOf)}</div></div>`;
}

function renderFlow(d) {
  const byFrom = Object.fromEntries(d.buffers.map(b => [b.from_station, b]));
  $("flow").innerHTML = d.station_status.map(s => {
    const [lvl, icon, txt] = STATE[s.state] ?? ["planned", "◇", s.state];
    const b = byFrom[s.station];
    const buf = b ? `<div class="buffer" title="${b.buffer_id}: ${b.from_station} → ${b.to_station}">
        <div class="arrow" aria-hidden="true">→</div>
        <div class="tank" role="img" aria-label="${b.units} of ${b.capacity} units"><i style="height:${(b.units / b.capacity) * 100}%"></i></div>
        <b>${b.units}/${b.capacity}</b>${b.minutes_of_cover == null ? "" : `${b.minutes_of_cover.toFixed(0)} min cover`}</div>` : "";
    return `<div class="cell"><div class="station ${s.is_bottleneck ? "bottleneck" : ""}">
        <h3>${s.station}${s.is_bottleneck ? '<span class="tag">Bottleneck</span>' : ""}</h3>
        ${badge(lvl, icon, txt)}
        <div class="meta">${s.reason ? s.reason + " · " : ""}for ${s.minutes_in_state} min</div>
        <div class="nums"><div><b>${n0(s.units_last_60)}</b>units, last hour</div><div><b>${pct(s.availability, 0)}</b>availability</div>
          <div><b>${n0(s.down_minutes)}</b>min down</div><div><b>${pct(s.performance, 0)}</b>performance</div></div>
      </div>${buf}</div>`;
  }).join("");
}

function renderHourly(d) {
  const h = d.hourly_output;
  chart("hourly").setOption({
    animation: false, grid: { left: 40, right: 12, top: 34, bottom: 26 },
    legend: { top: 0, left: 0, textStyle: { color: C.ink2 }, itemWidth: 12, itemHeight: 8 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, backgroundColor: "#222", borderColor: "#333", textStyle: { color: C.ink } },
    xAxis: { type: "category", data: h.map(r => r.hour), ...baseAxis, splitLine: { show: false } },
    yAxis: { type: "value", ...baseAxis, axisLine: { show: false } },
    series: [
      { name: "Good units", type: "bar", barMaxWidth: 34, itemStyle: { color: C.blue, borderRadius: [4, 4, 0, 0] },
        data: h.map(r => ({ value: r.good_units, itemStyle: lastData && clockAt(lastData.asOf).slice(0, 2) === r.hour.slice(0, 2) && lastData.asOf < SHIFT_MIN ? { color: "rgba(51,140,237,.45)" } : undefined })), label: { show: true, position: "top", color: C.ink, fontSize: 11 } },
      { name: "Plan", type: "line", step: "middle", symbol: "none", lineStyle: { color: C.ink2, width: 2, type: "dashed" }, data: h.map(r => r.plan_units) },
    ],
  }, true);
}

function renderStops(d) {
  const r = d.downtime_reasons.slice(0, 7).reverse();
  chart("stops").setOption({
    animation: false, grid: { left: 8, right: 34, top: 30, bottom: 8, containLabel: true },
    legend: { top: 0, left: 0, textStyle: { color: C.ink2 }, itemWidth: 12, itemHeight: 8, data: ["Unplanned", "Planned"] },
    tooltip: { trigger: "item", backgroundColor: "#222", borderColor: "#333", textStyle: { color: C.ink }, formatter: p => `${p.name}: <b>${p.value} min</b> (${p.seriesName.toLowerCase()})` },
    xAxis: { type: "value", ...baseAxis, axisLabel: { color: C.ink2, formatter: "{value}m" } },
    yAxis: { type: "category", data: r.map(x => `${x.station} · ${x.reason}`), ...baseAxis, splitLine: { show: false }, axisLabel: { color: C.ink, fontSize: 11 } },
    series: ["Unplanned", "Planned"].map(kind => ({
      name: kind, type: "bar", stack: "s", barMaxWidth: 16, itemStyle: { color: kind === "Planned" ? C.blue : C.orange, borderRadius: [0, 4, 4, 0] },
      data: r.map(x => x.kind === kind ? x.minutes : null),
      label: { show: true, position: "right", color: C.ink, fontSize: 11, formatter: p => p.value ? p.value + "m" : "" },
    })),
  }, true);
}

function renderDecision(d, asOf) {
  const k = d.shift_kpis;
  const co = d.planned_stops.find(s => s.type === "Changeover");
  const brk = d.planned_stops.find(s => s.type === "Break");
  const box = $("decide");
  if (!co) { box.innerHTML = `<p class="note">No changeover planned this shift.</p>`; return; }
  const dur0 = co.end_minute - co.start_minute;
  if (asOf > co.start_minute || asOf >= SHIFT_MIN) {
    const done = asOf >= co.end_minute;
    const outside = brk ? dur0 - Math.max(0, Math.min(co.end_minute, brk.end_minute) - Math.max(co.start_minute, brk.start_minute)) : dur0;
    const pace = (k.bottleneck_units_per_run_hour_last_60 / 60) * (k.first_pass_yield_last_60 ?? 1);
    box.innerHTML = `<div class="decide-grid"><div class="result">
        <div class="note">${done ? "Done" : "Under way"}: ${co.reason}</div>
        <div class="big">${clockAt(co.start_minute)}–${clockAt(co.end_minute)}</div>
        <div class="note">${outside ? `${outside} of its ${dur0} minutes fell outside the meal break, roughly <b style="color:var(--ink)">${n0(outside * pace)} good units</b> of Weld time at the current pace.` : "It ran inside the meal break, so it cost no output."}</div></div>
      <div class="result"><div class="note">For the next shift</div>
        <div class="delta up">${outside && brk ? `Schedule it at ${clockAt(brk.start_minute)}, inside the meal break` : "Keep it inside the break"}</div>
        <div class="note">Replay to before ${clockAt(co.start_minute)} to test other start times and durations.</div></div></div>`;
    return;
  }
  const start = decision.start ?? co.start_minute;
  const minutes = decision.minutes ?? dur0;
  const base = projectShift(k, d.planned_stops, asOf);
  const alt = projectShift(k, d.planned_stops, asOf, { changeoverStart: start, changeoverMinutes: minutes });
  const diff = alt.units - base.units;
  const opts = [];
  for (let m = Math.ceil(asOf / 10) * 10; m + minutes <= SHIFT_MIN; m += 10) opts.push(m);
  const t0 = Math.floor(asOf / 60) * 60, span = SHIFT_MIN - t0;
  const pos = m => `${(Math.max(0, m - t0) / span) * 100}%`, wid = (a, b) => `${((b - a) / span) * 100}%`;
  const overlap = brk ? Math.max(0, Math.min(start + minutes, brk.end_minute) - Math.max(start, brk.start_minute)) : 0;
  box.innerHTML = `<div class="decide-grid">
    <div class="ctl">
      <div class="row">
        <div><label for="coStart">Start at</label><select id="coStart">${opts.map(m => `<option value="${m}" ${m === start ? "selected" : ""}>${clockAt(m)}${m === co.start_minute ? " (planned)" : ""}${brk && m === brk.start_minute ? " (meal break)" : ""}</option>`).join("")}</select></div>
        <div><label for="coMin">Duration (min)</label><input id="coMin" type="number" min="10" max="60" step="5" value="${minutes}"></div>
      </div>
      <div class="quick">
        <button type="button" data-start="${co.start_minute}" data-min="${dur0}" class="${start === co.start_minute && minutes === dur0 ? "on" : ""}">As planned: ${clockAt(co.start_minute)}</button>
        ${brk ? `<button type="button" data-start="${brk.start_minute}" data-min="${minutes}" class="${start === brk.start_minute ? "on" : ""}">During the meal break: ${clockAt(brk.start_minute)}</button>` : ""}
        <button type="button" data-start="${start}" data-min="15" class="${minutes === 15 ? "on" : ""}">Quick change kit: 15 min</button>
      </div>
      <div>
        <div class="timeline" role="img" aria-label="Rest of the shift: meal break ${brk ? clockAt(brk.start_minute) : ""}, changeover ${clockAt(start)} for ${minutes} minutes">
          <div class="past" style="width:${pos(asOf)}"></div>
          ${brk ? `<span class="brk" style="left:${pos(brk.start_minute)};width:${wid(brk.start_minute, brk.end_minute)}"></span>` : ""}
          <span class="co" style="left:${pos(start)};width:${wid(start, start + minutes)}"></span>
        </div>
        <div class="timeline-axis">${Array.from({ length: span / 60 + 1 }, (_, i) => `<span>${clockAt(t0 + i * 60)}</span>`).join("")}</div>\n        <div class="legend-row"><span><i class="sw co"></i>Tip change</span><span><i class="sw brk"></i>Meal break</span><span><i class="sw now"></i>Now</span></div>
      </div>
    </div>
    <div class="result">
      <div class="note">Projected end of shift</div>
      <div class="big">${n0(alt.units)} <small style="font-size:16px;color:var(--ink-2)">/ ${n0(k.plan_units_shift)} plan</small></div>
      <div class="delta ${diff > 0.5 ? "up" : diff < -0.5 ? "down" : ""}">${Math.abs(diff) < 0.5 ? "Same as the current plan" : `${diff > 0 ? "▲ +" : "▼ "}${n0(diff)} units vs the planned ${clockAt(co.start_minute)} start`}</div>
      <div class="note">${overlap ? `${overlap} of the ${minutes} minutes overlap the meal break, when Weld is stopped anyway.` : `Weld stops for ${minutes} extra minutes at ${alt.pace.toFixed(0)} good units an hour.`}
        Assumes the last hour's pace holds and no new breakdowns.</div>
    </div></div>`;
  box.querySelector("#coStart").onchange = e => { decision.start = +e.target.value; renderDecision(d, asOf); };
  box.querySelector("#coMin").onchange = e => { decision.minutes = Math.max(10, Math.min(60, +e.target.value)); renderDecision(d, asOf); };
  box.querySelectorAll(".quick button").forEach(b => b.onclick = () => { decision = { start: +b.dataset.start, minutes: +b.dataset.min }; renderDecision(d, asOf); });
}

function renderAlerts(d) {
  const a = alerts(d.shift_kpis, d.station_status, d.buffers, META.bottleneck);
  const icon = { critical: "■", serious: "◆", warning: "▲" };
  const word = { critical: "Act now", serious: "Investigate", warning: "Watch" };
  $("alerts").innerHTML = a.length ? a.map(x => `<li>${badge(x.level, icon[x.level], word[x.level])}<b>${x.title}</b><span class="detail">${x.detail}</span></li>`).join("")
    : `<li>${badge("good", "●", "All clear")}<span class="detail">No rule is triggered at ${clockAt(lastData.asOf)}.</span></li>`;
}

// ---------- queries dialog ----------
async function showQueries(names, lang = "dax") {
  const dlg = $("queryDialog");
  dlg.dataset.names = names.join(",");
  dlg.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.lang === lang)));
  const ext = lang === "dax" ? "dax" : "sql";
  const parts = await Promise.all(names.map(async n => {
    const t = await (await fetch(`queries/${lang}/${n}.${ext}`)).text();
    return `<h3>${n}.${ext}</h3><pre>${t.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]))}</pre>`;
  }));
  $("qdBody").innerHTML = parts.join("");
  if (!dlg.open) dlg.showModal();
}

// ---------- start ----------
async function main() {
  SOURCE = await makeSource();
  META = await SOURCE.init();
  START_H = META.shift.start_hour; SHIFT_MIN = META.shift.minutes;
  $("plant").textContent = `${META.plant} · ${META.line}`;
  const date = new Date(`${META.shift.date}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  $("shiftName").textContent = `${META.shift.name} ${META.shift.start}–${META.shift.end} · ${date}`;
  $("source").textContent = SOURCE.label;
  const slider = $("asOf");
  slider.min = META.replay[0]; slider.max = META.replay[META.replay.length - 1];
  const startAt = +(params.get("t") ?? META.defaultAsOf);
  slider.value = startAt;
  $("now").textContent = `Back to ${clockAt(META.defaultAsOf)}`;
  slider.oninput = () => render(+slider.value);
  $("now").onclick = () => { stop(); slider.value = META.defaultAsOf; render(META.defaultAsOf); };
  let timer = null;
  const stop = () => { clearInterval(timer); timer = null; $("play").textContent = "▶ Play"; };
  $("play").onclick = () => {
    if (timer) return stop();
    if (+slider.value >= +slider.max) slider.value = slider.min;
    $("play").textContent = "❚❚ Pause";
    timer = setInterval(() => {
      const v = +slider.value + 10;
      if (v > +slider.max) return stop();
      slider.value = v; render(v);
    }, 700);
  };
  document.querySelectorAll("button.q").forEach(b => b.onclick = () => showQueries(b.dataset.q.split(",")));
  $("showQueries").onclick = () => showQueries(QUERIES);
  $("queryDialog").querySelectorAll(".tabs button").forEach(b => b.onclick = () => showQueries($("queryDialog").dataset.names.split(","), b.dataset.lang));
  $("qdClose").onclick = () => $("queryDialog").close();
  window.addEventListener("resize", () => Object.values(charts).forEach(c => c.resize()));
  await render(startAt);
  document.body.dataset.ready = "1";
}
main().catch(e => { document.body.insertAdjacentHTML("afterbegin", `<p style="color:#ff7b7b;padding:12px">Could not load data: ${e.message}</p>`); console.error(e); });
