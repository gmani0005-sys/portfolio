# Power BI build spec: Inventory & Supplier Performance

Recreate the [live dashboard](https://gmani0005-sys.github.io/portfolio/11-supply-chain-inventory/) in Power BI Desktop.

## 1. Load and model
1. Load `data/fact_inventory_weekly.csv`, `data/fact_supplier_receipts.csv` and `data/dim_sku.csv`. `dim_sku` already has the ABC and XYZ classes; see `scripts/build.py` for how they're computed.
2. Create `dim_week` from the distinct weeks (mark it as the date table) and `dim_warehouse`.
3. **Relationships:** facts `sku` → `dim_sku`; `week` / `received_week` → `dim_week`; `warehouse` → `dim_warehouse`.
4. Paste [`measures.dax`](measures.dax) and apply the [shared theme](../../shared/powerbi/portfolio_theme.json).

## 2. Pages
**Slicers:** Warehouse, Category. **Headline card:** `[Headline]`.

### Inventory Health
| Visual | Fields | Notes |
|---|---|---|
| 6 cards | Inventory Value, Days of Supply, Fill Rate %, Lost Sales Value, Inventory Turns, Excess Value | Fill rate reference: target 98% |
| Stacked area | week × inventory value, legend category | |
| Line | week × Fill Rate %, legend warehouse | Constant line at 98% |
| Stacked bar | category × count of SKU-locations, legend Stock Status | Status colours: critical red / good green / warning amber, with the status word in the legend |

### ABC-XYZ & Actions
| Visual | Fields | Notes |
|---|---|---|
| Matrix | rows abc, columns xyz, value Inventory Value % of total + SKU count | Background gradient sequential blue |
| Table | Stock Status = "Stockout risk": sku, category, warehouse, abc+xyz, supplier, Weeks of Cover, lost sales (8 weeks) | Sort A-class first, then by lost sales |
| Table | Stock Status = "Excess": top 10 by Excess Value | |

### Supplier Performance
| Visual | Fields | Notes |
|---|---|---|
| Bar | supplier × OTIF % | Constant line 95%; conditional red below 85% |
| Bar | supplier × Avg Weeks Late | |
| Line | month × OTIF %, worst supplier vs all others | Use a calculated group or two measures with `KEEPFILTERS` |
