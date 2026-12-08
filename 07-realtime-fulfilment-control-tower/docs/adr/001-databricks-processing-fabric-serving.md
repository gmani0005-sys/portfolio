# ADR 001: Databricks for processing, Fabric for real-time and BI serving

**Status:** Accepted

## Context
The business needs (a) reliable, governed processing of a high-volume event stream with history and replay, (b) sub-minute operational alerts and a live wall, and (c) executive reporting in Power BI, which every business user already has. The organisation runs Azure Databricks for data engineering and is adopting Microsoft Fabric for BI.

## Decision
- **Databricks (Lakeflow Declarative Pipelines + Unity Catalog)** owns ingestion, quality, CDC state and gold data products. Unity Catalog is the system of record for governance.
- **Fabric** owns consumption:
  - **Eventhouse + Activator** for the real-time hot path.
  - **Mirrored Azure Databricks catalog + Direct Lake** for Power BI.
- Both read the **same Event Hubs topic** through separate consumer groups. Neither path depends on the other being up.

## Consequences
- Each tool does what it is strongest at: Spark streaming and CDC in Databricks; KQL, alerting and Power BI in Fabric.
- No copy jobs between platforms. Mirroring reads Unity Catalog tables in place and keeps UC permissions authoritative.
- **Cost of the choice:** two platforms to operate, and the risk rules exist in two engines. This is mitigated by generating the KQL from one YAML file, with a CI test that fails on drift (ADR 002).
