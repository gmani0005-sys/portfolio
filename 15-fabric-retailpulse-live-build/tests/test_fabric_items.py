"""Static checks on the RetailPulse Fabric export: code parses, pipelines are wired, the model is consistent, no secrets."""
import ast
import json
import re
from pathlib import Path

FABRIC = Path(__file__).resolve().parent.parent / "fabric"


def code_cells(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"# (?:CELL|PARAMETERS CELL|MARKDOWN|METADATA) \*+\n", text)
    markers = re.findall(r"# (CELL|PARAMETERS CELL|MARKDOWN|METADATA) \*+\n", text)
    cells = [body for kind, body in zip(markers, parts[1:]) if kind in ("CELL", "PARAMETERS CELL")]
    # %%configure / %run cells are Fabric magics, not Python
    return [c for c in cells if not c.lstrip().startswith(("# MAGIC", "%"))]


def test_every_notebook_cell_is_valid_python():
    notebooks = sorted(FABRIC.glob("*.Notebook/notebook-content.py"))
    assert len(notebooks) == 10
    for nb in notebooks:
        for i, cell in enumerate(code_cells(nb)):
            ast.parse(cell, filename=f"{nb.parent.name}[cell {i}]")


def test_all_json_definitions_parse():
    files = [p for p in FABRIC.rglob("*.json")] + list(FABRIC.rglob(".platform"))
    assert files
    for p in files:
        json.loads(p.read_text(encoding="utf-8"))


def _activities(acts):
    for a in acts:
        yield a
        tp = a.get("typeProperties", {})
        for key in ("activities", "ifTrueActivities", "ifFalseActivities"):
            yield from _activities(tp.get(key, []))


def test_pipeline_dependencies_point_to_real_activities():
    for p in FABRIC.glob("*.DataPipeline/pipeline-content.json"):
        top = json.loads(p.read_text())["properties"]["activities"]
        names = {a["name"] for a in _activities(top)}
        for a in _activities(top):
            for dep in a.get("dependsOn", []):
                assert dep["activity"] in names, f"{p.parent.name}: {a['name']} depends on missing {dep['activity']}"


def test_process_day_reconciles_after_loading_the_star():
    acts = {a["name"]: a for a in json.loads(
        (FABRIC / "PL_Process_Day.DataPipeline/pipeline-content.json").read_text())["properties"]["activities"]}
    assert acts["SP_Load_Star"]["dependsOn"][0]["activity"] == "NB_Gold"
    assert acts["SC_Reconcile"]["dependsOn"][0]["activity"] == "SP_Load_Star"
    fail = acts["IF_Mismatch"]["typeProperties"]["ifTrueActivities"]
    assert [a["type"] for a in fail] == ["Fail"]


def test_master_pipeline_is_scheduled_daily():
    sched = json.loads((FABRIC / "PL_Master_Daily.DataPipeline/.schedules").read_text())["schedules"][0]
    assert sched["enabled"] and sched["configuration"]["type"] == "Daily"


def test_semantic_model_relationships_point_to_declared_columns():
    defs = FABRIC / "SM_RetailPulse.SemanticModel/definition"
    columns = {}
    for t in (defs / "tables").glob("*.tmdl"):
        columns[t.stem] = set(re.findall(r"^\tcolumn (\S+)", t.read_text(), re.M))
    rels = (defs / "relationships.tmdl").read_text()
    ends = re.findall(r"(?:from|to)Column: (\w+)\.(\w+)", rels)
    assert len(ends) == 8
    for table, col in ends:
        assert col in columns[table], f"{table}.{col} not declared"


def test_published_model_has_no_rls_roles():
    defs = FABRIC / "SM_RetailPulse.SemanticModel/definition"
    assert not (defs / "roles").exists()
    assert "ref role" not in (defs / "model.tmdl").read_text()


SECRET_PATTERNS = [
    r"SharedAccessKey=",
    r"Endpoint=sb://",
    r"AccountKey=",
    r"AKIA[0-9A-Z]{16}",
    r"gh[pousr]_[A-Za-z0-9]{20,}",
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
    r"b64decode\(\"",
    r"onmicrosoft\.com",
]


def test_no_secrets_or_tenant_identities_in_the_export():
    for p in FABRIC.rglob("*"):
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="ignore")
            for pat in SECRET_PATTERNS:
                assert not re.search(pat, text), f"{pat} found in {p.relative_to(FABRIC)}"
