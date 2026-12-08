# ADR 003: Direct Lake on a mirrored Unity Catalog, not Import or a copy

**Status:** Accepted

## Options considered
1. **Import mode** from Databricks SQL: a full copy into the model and scheduled refreshes. Data is stale between refreshes, refresh windows grow with volume, and the data is duplicated.
2. **DirectQuery** to a Databricks SQL warehouse: always fresh, but every visual becomes a warehouse query, with latency and compute cost on every page view.
3. **Mirrored Azure Databricks catalog + Direct Lake** (chosen): Fabric reads the Delta files of the UC gold tables in place, and Direct Lake loads columns on demand.

## Decision
Option 3. The gold tables are liquid-clustered by the columns the report slices on (`order_date`, `warehouse_id`), and the model uses `discourageImplicitMeasures` so only governed measures are used.

## Consequences
- Near-real-time BI without refresh schedules or data duplication.
- Region security is applied twice, deliberately: UC row-filter views for SQL and Genie users, and semantic-model RLS roles for report users. Both use the same group-to-region mapping.
- Direct Lake falls back to DirectQuery for unsupported patterns. Measures avoid calculated columns and many-to-many relationships to stay on the fast path.
