/* Shared dashboard framework: layout, tabs, filters, KPI tiles, chart cards.
   Colour roles follow the validated reference palette (dataviz skill):
   categorical slots in fixed order, one-hue sequential ramp, blue<->red diverging,
   reserved status colours that always ship with an icon + label. */
(function () {
  const PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
  const SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
  const DIV = { neg: "#ec4647", mid: "#efefef", pos: "#257de0" };
  const STATUS = { good: "#0aac23", warning: "#fbb315", serious: "#f18a59", critical: "#dc3c3d" };
  const MUTED = "#c3c8d0";
  const TEXT = "#191919", TEXT2 = "#5f6670", GRID = "#eef0f3", AXIS = "#cfd4db";

  const fmt = {
    num: (v, d = 0) => v == null || isNaN(v) ? "–" : Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }),
    pct: (v, d = 1) => v == null || isNaN(v) ? "–" : (v * 100).toFixed(d) + "%",
    pts: (v, d = 1) => v == null || isNaN(v) ? "–" : (v >= 0 ? "+" : "") + (v * 100).toFixed(d) + " pts",
    compact: (v, prefix = "", d = 1) => {
      if (v == null || isNaN(v)) return "–";
      const a = Math.abs(v), s = v < 0 ? "-" : "";
      if (a >= 1e9) return s + prefix + (a / 1e9).toFixed(d) + "B";
      if (a >= 1e6) return s + prefix + (a / 1e6).toFixed(d) + "M";
      if (a >= 1e3) return s + prefix + (a / 1e3).toFixed(d) + "K";
      return s + prefix + a.toFixed(0);
    },
    usd: v => fmt.compact(v, "$"),
    inr: v => fmt.compact(v, "₹"),
    crore: (v, d = 0) => v == null || isNaN(v) ? "–" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: d }) + " Cr",
  };

  const sum = (rows, f) => rows.reduce((a, r) => a + (typeof f === "function" ? f(r) : (r[f] || 0)), 0);
  const unique = (rows, k) => [...new Set(rows.map(r => r[k]).filter(v => v != null))].sort();
  function groupBy(rows, keyFn, reducers) {
    const m = new Map();
    for (const r of rows) {
      const k = typeof keyFn === "function" ? keyFn(r) : r[keyFn];
      if (!m.has(k)) m.set(k, []);
      m.get(k).push(r);
    }
    return [...m.entries()].map(([key, rs]) => {
      const o = { key };
      for (const [name, fn] of Object.entries(reducers)) o[name] = typeof fn === "function" ? fn(rs) : sum(rs, fn);
      return o;
    });
  }
  const div = (a, b) => (b ? a / b : null);

  // ------------------------------------------------------------------ layout
  let CFG, STATE = {}, CHARTS = [];

  function el(tag, attrs = {}, html) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (html != null) e.innerHTML = html;
    return e;
  }

  function init(cfg) {
    CFG = cfg;
    document.title = cfg.title;
    const top = el("div", { class: "topbar" });
    top.innerHTML = `<div class="row"><div><h1>${cfg.title}</h1><div class="sub">${cfg.subtitle}</div></div>
      <div class="meta">${cfg.asOf ? "Data as at " + cfg.asOf + "<br>" : ""}Synthetic data · <a href="${cfg.repoUrl || "#"}">Power BI kit &amp; source</a></div></div>`;
    const tabs = el("div", { class: "tabs", role: "tablist" });
    cfg.pages.forEach((p, i) => {
      const b = el("button", { class: "tab", role: "tab", "aria-selected": i === 0 ? "true" : "false", "data-page": p.id }, p.name);
      b.onclick = () => showPage(p.id);
      tabs.appendChild(b);
    });
    top.appendChild(tabs);
    document.body.appendChild(top);

    const fbar = el("div", { class: "filters" });
    for (const f of cfg.filters) {
      // noAll: a required choice (e.g. attribution model) that defaults to its first value
      const def = f.noAll ? f.values[0] : "All";
      STATE[f.key] = def;
      const lab = el("label", {}, f.label);
      const sel = el("select", { "data-key": f.key, "aria-label": f.label, "data-default": def });
      (f.noAll ? f.values : ["All", ...f.values]).forEach(v => sel.appendChild(el("option", { value: v }, v === "All" ? "All " + f.plural : v)));
      sel.onchange = () => { STATE[f.key] = sel.value; render(); };
      lab.appendChild(sel);
      fbar.appendChild(lab);
    }
    const reset = el("button", { class: "reset" }, "Reset filters");
    reset.onclick = () => { fbar.querySelectorAll("select").forEach(s => { s.value = s.dataset.default; STATE[s.dataset.key] = s.dataset.default; }); render(); };
    fbar.appendChild(reset);
    fbar.appendChild(el("span", { class: "active-note", id: "active-note" }));
    document.body.appendChild(fbar);
    document.body.appendChild(el("div", { class: "headline", id: "headline" }));
    for (const p of cfg.pages) document.body.appendChild(el("main", { class: "page", id: "page-" + p.id }));
    document.body.appendChild(el("footer", { class: "foot" }, cfg.footer ||
      "Built by Manikandan Gunasekaran. Synthetic data generated for portfolio use. Hover any chart for values; use “Table” for an accessible data view."));

    const initial = (location.hash || "").replace("#", "");
    showPage(cfg.pages.some(p => p.id === initial) ? initial : cfg.pages[0].id, true);
    window.addEventListener("resize", () => CHARTS.forEach(c => c.resize()));
  }

  function showPage(id, skipRender) {
    document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", t.dataset.page === id ? "true" : "false"));
    document.querySelectorAll(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + id));
    history.replaceState(null, "", "#" + id);
    if (!skipRender || !CHARTS.length) render();
    else CHARTS.forEach(c => c.resize());
  }

  function render() {
    CHARTS.forEach(c => c.dispose());
    CHARTS = [];
    document.querySelectorAll(".page").forEach(p => (p.innerHTML = ""));
    const required = new Set(CFG.filters.filter(f => f.noAll).map(f => f.key));
    const active = Object.entries(STATE).filter(([k, v]) => v !== "All" && !required.has(k)).map(([k, v]) => v);
    document.getElementById("active-note").textContent = active.length ? "Filtered: " + active.join(" · ") : "Showing all data";
    const pages = {};
    for (const p of CFG.pages) pages[p.id] = document.getElementById("page-" + p.id);
    const headline = CFG.render({ state: STATE, filter, pages });
    document.getElementById("headline").innerHTML = headline || "";
  }

  function filter(rows, extra = {}) {
    return rows.filter(r => {
      for (const [k, v] of Object.entries(STATE)) if (v !== "All" && k in r && r[k] !== v) return false;
      for (const [k, v] of Object.entries(extra)) if (r[k] !== v) return false;
      return true;
    });
  }

  // ------------------------------------------------------------------ components
  function kpis(page, items) {
    const wrap = el("section", { class: "kpis" });
    for (const k of items) {
      const box = el("div", { class: "kpi" });
      let delta = "";
      if (k.delta) {
        const cls = k.delta.good === true ? "good" : k.delta.good === false ? "bad" : "flat";
        const icon = k.delta.dir === "up" ? "▲" : k.delta.dir === "down" ? "▼" : "■";
        const word = cls === "good" ? "Good" : cls === "bad" ? "Watch" : "";
        delta = `<div class="delta"><span class="chip ${cls}" title="${word}">${icon} ${k.delta.value}</span><span>${k.delta.text || ""}</span></div>`;
      }
      box.innerHTML = `<div class="label">${k.label}</div><div class="value">${k.value}</div>${delta}`;
      if (k.spark && k.spark.length > 1) {
        const s = el("div", { class: "spark", role: "img", "aria-label": k.label + " trend" });
        box.appendChild(s);
        setTimeout(() => {
          const c = echarts.init(s, null, { renderer: "svg" });
          c.setOption({
            animation: false, grid: { left: 0, right: 0, top: 2, bottom: 2 },
            xAxis: { type: "category", show: false, data: k.spark.map((_, i) => i) },
            yAxis: { type: "value", show: false, scale: true },
            tooltip: { show: false },
            series: [{ type: "line", data: k.spark, symbol: "none", lineStyle: { width: 2, color: PALETTE[0] },
                       areaStyle: { color: "rgba(37,125,224,.08)" } }],
          });
          CHARTS.push(c);
        });
      }
      wrap.appendChild(box);
    }
    page.appendChild(wrap);
  }

  function grid(page) {
    const g = el("section", { class: "grid" });
    page.appendChild(g);
    return g;
  }

  function baseOption(opt) {
    const axis = a => Object.assign({
      axisLine: { lineStyle: { color: AXIS } }, axisTick: { show: false },
      axisLabel: { color: TEXT2, fontSize: 11 }, splitLine: { lineStyle: { color: GRID } },
      nameTextStyle: { color: TEXT2, fontSize: 11 },
    }, a);
    const o = Object.assign({
      animation: false,
      color: PALETTE,
      textStyle: { fontFamily: getComputedStyle(document.body).fontFamily, color: TEXT },
      grid: { left: 6, right: 18, top: opt.legend === false ? 18 : 40, bottom: 6, containLabel: true },
      tooltip: { trigger: "axis", confine: true, backgroundColor: "#fff", borderColor: AXIS, textStyle: { color: TEXT, fontSize: 12 },
                 axisPointer: { type: "line", lineStyle: { color: "#9aa3ad" } } },
    }, opt);
    if (o.legend !== false) o.legend = Object.assign({ top: 0, left: 0, icon: "roundRect", itemWidth: 12, itemHeight: 8,
      textStyle: { color: TEXT2, fontSize: 11 } }, o.legend || {});
    else delete o.legend;
    const fix = a => Array.isArray(a) ? a.map(axis) : a ? axis(a) : a;
    o.xAxis = fix(o.xAxis); o.yAxis = fix(o.yAxis);
    (o.series || []).forEach(s => {
      if (s.type === "bar") {
        s.itemStyle = Object.assign({ borderRadius: s.stack ? 0 : (o.yAxis && o.yAxis.type === "category" ? [0, 4, 4, 0] : [4, 4, 0, 0]),
                                      borderColor: "#fff", borderWidth: s.stack ? 1 : 0 }, s.itemStyle || {});
        s.emphasis = s.emphasis || { focus: "series" };
      }
      if (s.type === "line") {
        s.lineStyle = Object.assign({ width: 2 }, s.lineStyle || {});
        s.symbol = s.symbol || "circle"; s.symbolSize = s.symbolSize || 7; s.showSymbol = s.showSymbol ?? false;
        s.emphasis = s.emphasis || { focus: "series" };
      }
    });
    return o;
  }

  function deriveTable(option) {
    const cat = (option.xAxis && option.xAxis.type === "category" ? option.xAxis : option.yAxis) || {};
    if (!cat.data || !option.series) return null;
    const cols = [{ name: cat.name || "" }, ...option.series.map(s => ({ name: s.name || "Value", num: true }))];
    const rows = cat.data.map((c, i) => [c, ...option.series.map(s => {
      const v = s.data[i];
      return v && typeof v === "object" ? v.value : v;
    })]);
    return { cols, rows };
  }

  function tableHTML(t, valueFmt) {
    const f = valueFmt || (v => typeof v === "number" ? fmt.num(v, Math.abs(v) < 10 ? 2 : 0) : v ?? "");
    return `<table class="data"><thead><tr>${t.cols.map(c => `<th class="${c.num ? "num" : ""}">${c.name}</th>`).join("")}</tr></thead>
      <tbody>${t.rows.map(r => `<tr>${r.map((v, i) => `<td class="${t.cols[i] && t.cols[i].num ? "num" : ""}">${t.cols[i] && t.cols[i].fmt ? t.cols[i].fmt(v) : f(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  /** card(grid, {title, note, span, height, option, table, html, valueFmt}) */
  function card(g, c) {
    const box = el("article", { class: "card span-" + (c.span || 6) });
    const hasChart = !!c.option;
    box.innerHTML = `<header><div><h2>${c.title}</h2>${c.note ? `<div class="note">${c.note}</div>` : ""}</div>
      ${hasChart ? `<div class="tools"><button type="button" aria-pressed="false">Table</button></div>` : ""}</header>`;
    if (hasChart) {
      const ch = el("div", { class: "chart", role: "img", "aria-label": c.title });
      ch.style.height = (c.height || 300) + "px";
      box.appendChild(ch);
      const t = c.table || deriveTable(c.option);
      const tw = el("div", { class: "tablewrap" }, t ? tableHTML(t, c.valueFmt) : "");
      box.appendChild(tw);
      const btn = box.querySelector(".tools button");
      btn.onclick = () => {
        const on = box.classList.toggle("show-table");
        btn.textContent = on ? "Chart" : "Table";
        btn.setAttribute("aria-pressed", on ? "true" : "false");
        if (!on) CHARTS.forEach(x => x.resize());
      };
      g.appendChild(box);
      const chart = echarts.init(ch, null, { renderer: "canvas" });
      chart.setOption(baseOption(c.option));
      CHARTS.push(chart);
    } else {
      const body = el("div", { class: "tablewrap", style: "display:block;max-height:" + (c.height || 340) + "px" }, c.html || "");
      box.appendChild(body);
      g.appendChild(box);
    }
    return box;
  }

  function statusBadge(level, text) {
    return `<span class="status ${level}">${text}</span>`;
  }

  /** delta helper: change vs comparison, `higherIsBetter` decides good/bad */
  function delta(curr, prev, { higherIsBetter = true, kind = "pct", text = "vs prior period", tolerance = 1e-9 } = {}) {
    if (curr == null || prev == null) return null;
    const diff = kind === "pts" ? curr - prev : div(curr - prev, Math.abs(prev));
    if (diff == null) return null;
    const dir = diff > tolerance ? "up" : diff < -tolerance ? "down" : "flat";
    const good = dir === "flat" ? null : (dir === "up") === higherIsBetter;
    const value = kind === "pts" ? fmt.pts(diff) : (diff >= 0 ? "+" : "") + (diff * 100).toFixed(1) + "%";
    return { value, dir, good, text };
  }

  window.D = { init, kpis, grid, card, filter, fmt, sum, unique, groupBy, div, delta, statusBadge, tableHTML,
               PALETTE, SEQ, DIV, STATUS, MUTED };
})();
