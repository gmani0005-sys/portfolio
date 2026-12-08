"""
Static checks across the platform definitions: Databricks pipeline, bundle,
Fabric KQL, Power BI semantic model and their shared rules.
"""
import ast
import importlib.util
import re
from pathlib import Path

import yaml

from control_tower.rules import contract_rules, stage_plan

ROOT = Path(__file__).resolve().parent.parent
TRANSFORMATIONS = ROOT / "src" / "transformations"
EVENTHOUSE = ROOT / "fabric" / "eventhouse"
MODEL = ROOT / "powerbi" / "FulfilmentControlTower.SemanticModel" / "definition"

_spec = importlib.util.spec_from_file_location("ct_generate_kql", ROOT / "scripts" / "generate_kql.py")
_gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gen)


# ---------------- Databricks ----------------

def test_pipeline_files_use_modern_api():
    for f in TRANSFORMATIONS.glob("*.py"):
        src = f.read_text()
        ast.parse(src, filename=f.name)
        assert "from pyspark import pipelines as dp" in src, f.name
        assert "import dlt" not in src and "apply_changes" not in src and "LIVE." not in src, f.name


def test_every_dataset_read_is_defined():
    defined, read = set(), set()
    for f in TRANSFORMATIONS.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.keyword) and node.arg == "name" and isinstance(node.value, ast.Constant):
                defined.add(node.value.value)
            if isinstance(node, ast.keyword) and node.arg == "source" and isinstance(node.value, ast.Constant):
                read.add(node.value.value)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "table"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                read.add(node.args[0].value)
    assert read <= defined, read - defined


def test_bundle_targets_and_pipeline():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert set(bundle["targets"]) == {"dev", "prod"} and bundle["targets"]["prod"]["variables"]["continuous"] is True
    p = yaml.safe_load((ROOT / "resources/control_tower.pipeline.yml").read_text())["resources"]["pipelines"]["control_tower"]
    assert p["serverless"] and "target" not in p
    assert "{{secrets/" in p["configuration"]["eventhub_connection_string"], "connection string must come from a secret scope"
    assert (ROOT / "resources" / p["root_path"]).resolve() == (ROOT / "src").resolve()


# ---------------- Fabric Eventhouse (KQL) ----------------

def test_generated_kql_is_up_to_date():
    committed = (EVENTHOUSE / "01_generated_rules.kql").read_text()
    assert committed == _gen.render(), "run: python scripts/generate_kql.py"


def test_kql_sla_plan_matches_python_rules():
    text = (EVENTHOUSE / "01_generated_rules.kql").read_text()
    rows = re.findall(r'"(\w+)", "(\w+)", ([\d.]+), ([\d.]+), ([\d.]+)', text)
    kql = {(s, st): (float(e), float(r), float(a)) for s, st, e, r, a in rows}
    py = {(r["service_level"], r["stage"]): (r["expected_minutes"], r["remaining_after_minutes"], r["scan_lag_allowance_minutes"])
          for r in stage_plan()}
    assert kql == py


def test_kql_contract_checks_match_python_contract():
    text = (EVENTHOUSE / "01_generated_rules.kql").read_text()
    assert set(re.findall(r'"(contract_\w+)"', text)) == set(contract_rules())


def test_kql_references_resolve():
    kql = "\n".join(p.read_text() for p in sorted((ROOT / "fabric").rglob("*.kql")))
    defined = set(re.findall(r"^(?:\.create-or-alter function[^\n]*\n)(\w+)\(", kql, re.M))
    defined |= set(re.findall(r"^\.create-merge table (\w+)", kql, re.M))
    defined |= set(re.findall(r"materialized-view[^\n]*\n(\w+) on table", kql, re.M))
    called = set(re.findall(r"\b([A-Z]\w+)\(\)", kql)) | set(re.findall(r"\b(OpenOrderRisk|ContractViolations|PipelineHealth)\(", kql))
    tables = set(re.findall(r"^\s*(OrderEvents\w*|RejectedOrderEvents|OrdersLatest)\s*$", kql, re.M))
    assert called <= defined, called - defined
    assert tables <= defined, tables - defined


# ---------------- Power BI semantic model ----------------

def _model():
    tables = {}
    for f in (MODEL / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        tables[re.search(r"^table (\w+)", text, re.M).group(1)] = text
    return tables


def test_relationships_and_roles_reference_real_columns():
    tables = _model()
    cols = {t: set(re.findall(r"^\tcolumn (\w+)", x, re.M)) for t, x in tables.items()}
    rels = re.findall(r"(\w+)\.(\w+)", (MODEL / "relationships.tmdl").read_text())
    assert len(rels) == 10
    for t, c in rels:
        assert c in cols[t], f"{t}.{c}"
    for role in (MODEL / "roles").glob("*.tmdl"):
        for t, c in re.findall(r"tablePermission \w+ = (\w+)\[(\w+)\]", role.read_text()):
            assert c in cols[t]


def test_measures_reference_defined_measures_and_columns():
    tables = _model()
    allx = "\n".join(tables.values())
    measures = set(re.findall(r"measure '([^']+)'", allx))
    cols = {t: set(re.findall(r"^\tcolumn (\w+)", x, re.M)) for t, x in tables.items()}
    for t, c in re.findall(r"(gold_\w+)\[(\w+)\]", allx):
        assert c in cols[t], f"{t}[{c}]"
    bare = set(re.findall(r"(?<![\w\]])\[([^\]]+)\]", allx))
    assert bare <= measures, bare - measures
    assert len(measures) == 20
