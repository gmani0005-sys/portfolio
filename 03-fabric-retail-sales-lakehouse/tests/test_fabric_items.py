"""Static checks on the Fabric items: notebooks compile, the pipeline wiring is valid, and the model is consistent."""
import ast
import json
import re
from pathlib import Path

FABRIC = Path(__file__).resolve().parent.parent / "fabric"


def code_cells(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"# (?:CELL|PARAMETERS CELL|MARKDOWN|METADATA) \*+\n", text)
    markers = re.findall(r"# (CELL|PARAMETERS CELL|MARKDOWN|METADATA) \*+\n", text)
    return [body for kind, body in zip(markers, parts[1:]) if kind in ("CELL", "PARAMETERS CELL")]


def test_every_notebook_cell_is_valid_python():
    notebooks = sorted(FABRIC.glob("*.Notebook/notebook-content.py"))
    assert len(notebooks) == 3
    for nb in notebooks:
        cells = code_cells(nb)
        assert cells, f"{nb} has no code cells"
        for i, cell in enumerate(cells):
            ast.parse(cell, filename=f"{nb.parent.name}[cell {i}]")


def test_pipeline_runs_notebooks_in_medallion_order():
    pipeline = json.loads((FABRIC / "pl_retail_daily_load.DataPipeline/pipeline-content.json").read_text())
    acts = {a["name"]: a for a in pipeline["properties"]["activities"]}
    for a in acts.values():
        for dep in a.get("dependsOn", []):
            assert dep["activity"] in acts, f"{a['name']} depends on missing {dep['activity']}"
    assert acts["Silver transform"]["dependsOn"][0]["activity"] == "Bronze ingest"
    assert acts["Gold star schema"]["dependsOn"][0]["activity"] == "Silver transform"
    fail = acts["Fail on error"]["dependsOn"]
    assert len(fail) == 1 and set(fail[0]["dependencyConditions"]) == {"Failed", "Skipped"}


def test_semantic_model_relationships_point_to_declared_columns():
    defs = FABRIC / "RetailSales.SemanticModel/definition"
    columns = {}
    for f in (defs / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        table = re.search(r"^table (\w+)", text, re.M).group(1)
        columns[table] = set(re.findall(r"^\tcolumn (\w+)", text, re.M))
    rels = (defs / "relationships.tmdl").read_text(encoding="utf-8")
    pairs = re.findall(r"fromColumn: (\w+)\.(\w+)\n\ttoColumn: (\w+)\.(\w+)", rels)
    assert len(pairs) == 4
    for ft, fc, tt, tc in pairs:
        assert fc in columns[ft] and tc in columns[tt]


def test_measures_only_reference_existing_measures():
    text = (FABRIC / "RetailSales.SemanticModel/definition/tables/fact_sales.tmdl").read_text(encoding="utf-8")
    defined = set(re.findall(r"measure '([^']+)'", text))
    used = set(re.findall(r"(?<![\w\]])\[([A-Za-z][^\]]*)\]", text)) - {"@orders"}
    columns = set(re.findall(r"^\tcolumn (\w+)", text, re.M))
    # bare [x] references must be measures (columns are always table-qualified in this model)
    assert used <= defined, used - defined
    assert len(defined) >= 15 and columns
