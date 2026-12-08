# Shared Power BI theme

`portfolio_theme.json` is the Power BI version of the web dashboards' design system. Apply it with **View → Themes → Browse for themes**.

| Role | Colours |
|---|---|
| Categorical series (fixed order) | blue `#257de0`, orange `#f47230`, aqua `#00b894`, yellow `#f2a600`, magenta `#ee7fac`, green `#008a17`, violet `#6a4ce2`, red `#ec4647` |
| Sequential (heatmaps) | `#cce3fd` → `#0e3d7e` (one blue hue, light to dark) |
| Diverging (variance) | red `#ec4647` ← grey `#efefef` → blue `#257de0` |
| Status (reserved) | good `#0aac23`, warning `#fbb315`, serious `#f18a59`, critical `#dc3c3d`. Always pair with an icon or label |
| Page / card / border | `#f3f5f8` / `#ffffff` / `#e3e7ee` |

The palette was validated for colour-vision deficiency, and the categorical order is part of that validation. Keep the order: series 1 is always blue, series 2 always orange.
