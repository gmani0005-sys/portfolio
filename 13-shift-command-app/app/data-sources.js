// Data sources for the Shift Command app.
//
// The screen only ever calls source.query(name, params) with one of seven query names. Each
// query exists twice, with the same output columns:
//   queries/dax/<name>.dax          run against the Power BI semantic model (Fabric App)
//   queries/databricks/<name>.sql   run against the Unity Catalog metric views (Databricks App)
// The measures behind both come from one catalogue (semantic_model/measures.yaml).
//
// Pick a source with ?source=snapshot | fabric | databricks. The public demo uses the snapshot:
// the reference results of the same queries, saved for each 10-minute replay point.

export const QUERIES = ["shift_kpis", "hourly_output", "station_status", "downtime_reasons",
                        "buffers", "planned_stops", "shift_history"];

async function text(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.text();
}

/** Saved results of the queries (GitHub Pages demo, offline, tests). */
export class SnapshotSource {
  constructor(url = "snapshot.json") { this.url = url; this.label = "Semantic model snapshot (demo)"; }
  async init() {
    this.snap = JSON.parse(await text(this.url));
    return this.snap;
  }
  async query(name, { asOfMinute }) {
    if (name === "planned_stops") return this.snap.planned_stops;
    const step = this.snap.steps[String(asOfMinute)];
    if (!step) throw new Error(`No snapshot for minute ${asOfMinute}`);
    return step[name];
  }
}

/** Live DAX against a Power BI / Fabric semantic model through the Execute Queries REST API.
 *  In a Fabric App the hosting template signs the user in; pass its token function as getToken.
 *  The caller needs Build and Read permission on the model, as for any Power BI report. */
export class FabricDaxSource {
  constructor({ workspaceId, datasetId, getToken, meta }) {
    Object.assign(this, { workspaceId, datasetId, getToken, meta });
    this.label = "Fabric semantic model (live DAX)";
  }
  async init() { return this.meta; }   // plant, line, shift and replay settings come from the app config
  static daxDateTime(d) {
    return `DATETIME ( ${d.getFullYear()}, ${d.getMonth() + 1}, ${d.getDate()}, ${d.getHours()}, ${d.getMinutes()}, 0 )`;
  }
  async query(name, { shiftId, asOf }) {
    const dax = (await text(`queries/dax/${name}.dax`))
      .replaceAll("{{shiftId}}", shiftId)
      .replaceAll("{{asOf}}", FabricDaxSource.daxDateTime(asOf));
    const url = `https://api.powerbi.com/v1.0/myorg/groups/${this.workspaceId}/datasets/${this.datasetId}/executeQueries`;
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${await this.getToken()}` },
      body: JSON.stringify({ queries: [{ query: dax }], serializerSettings: { includeNulls: true } }),
    });
    if (!r.ok) throw new Error(`${name}: Execute Queries returned HTTP ${r.status}`);
    const rows = (await r.json()).results[0].tables[0].rows;
    return normaliseDaxRows(rows, name);
  }
}

/** Live SQL against the Unity Catalog metric views, through the Databricks App's own API
 *  (databricks/app.py runs the query on a SQL warehouse as the signed-in user). */
export class DatabricksSource {
  constructor({ meta, base = "api" }) { this.meta = meta; this.base = base; this.label = "Databricks metric view (live SQL)"; }
  async init() { return this.meta; }
  async query(name, { shiftId, asOf }) {
    const p = new URLSearchParams({ shift_id: shiftId, as_of: localIso(asOf) });
    const r = await fetch(`${this.base}/query/${name}?${p}`);
    if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
    return r.json();
  }
}

/** Execute Queries returns keys such as "[good_units]" or "dim_station[station]": keep the column name only. */
export function normaliseDaxRows(rows, name) {
  const out = rows.map(row => Object.fromEntries(Object.entries(row).map(([k, v]) => [k.replace(/^.*\[(.+)\]$/, "$1"), v])));
  if (name === "shift_kpis") return out[0];
  return out;
}

function localIso(d) {
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`;
}
