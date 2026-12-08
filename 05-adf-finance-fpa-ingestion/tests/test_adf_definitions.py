"""
CI checks for the ADF factory definitions: what an ADF reviewer would check by hand.
Every reference resolves, every parameter used is declared, stored-procedure
calls match the SQL signatures, and no secret is stored in the factory.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ADF = ROOT / "adf"


def load(kind):
    return {p.stem: json.loads(p.read_text()) for p in (ADF / kind).glob("*.json")}


LINKED, DATASETS, PIPELINES, TRIGGERS = load("linkedService"), load("dataset"), load("pipeline"), load("trigger")


def walk_activities(activities):
    for a in activities:
        yield a
        tp = a.get("typeProperties", {})
        for key in ("activities", "ifTrueActivities", "ifFalseActivities"):
            yield from walk_activities(tp.get(key, []))


def scopes(activities):
    """Each activity list (top level and nested) is its own dependsOn scope."""
    yield activities
    for a in activities:
        tp = a.get("typeProperties", {})
        for key in ("activities", "ifTrueActivities", "ifFalseActivities"):
            if key in tp:
                yield from scopes(tp[key])


def refs(obj, ref_type):
    if isinstance(obj, dict):
        if obj.get("type") == ref_type and "referenceName" in obj:
            yield obj
        for v in obj.values():
            yield from refs(v, ref_type)
    elif isinstance(obj, list):
        for v in obj:
            yield from refs(v, ref_type)


def test_file_names_match_object_names():
    for kind in (LINKED, DATASETS, PIPELINES, TRIGGERS):
        for stem, obj in kind.items():
            assert obj["name"] == stem


def test_all_references_resolve():
    everything = {**LINKED, **DATASETS, **PIPELINES, **TRIGGERS}
    for name, obj in everything.items():
        for r in refs(obj, "LinkedServiceReference"):
            assert r["referenceName"] in LINKED, f"{name} -> {r['referenceName']}"
        for r in refs(obj, "DatasetReference"):
            assert r["referenceName"] in DATASETS, f"{name} -> {r['referenceName']}"
        for r in refs(obj, "PipelineReference"):
            assert r["referenceName"] in PIPELINES, f"{name} -> {r['referenceName']}"


def test_dataset_parameters_passed_match_declared():
    for pname, pl in PIPELINES.items():
        for r in refs(pl, "DatasetReference"):
            declared = set(DATASETS[r["referenceName"]]["properties"].get("parameters", {}))
            assert set(r.get("parameters", {})) == declared, f"{pname}: {r['referenceName']}"


@pytest.mark.parametrize("name", sorted(PIPELINES))
def test_pipeline_expressions_reference_declared_items(name):
    props = PIPELINES[name]["properties"]
    text = json.dumps(props)
    params = set(props.get("parameters", {}))
    variables = set(props.get("variables", {}))
    activities = {a["name"] for a in walk_activities(props["activities"])}
    assert set(re.findall(r"pipeline\(\)\.parameters\.(\w+)", text)) <= params
    assert set(re.findall(r"variables\('(\w+)'\)", text)) <= variables
    assert set(re.findall(r"activity\('([^']+)'\)", text)) <= activities
    for scope in scopes(props["activities"]):
        names = {a["name"] for a in scope}
        for a in scope:
            for d in a.get("dependsOn", []):
                assert d["activity"] in names, f"{a['name']} depends on {d['activity']} outside its scope"


def test_child_pipeline_parameters_match():
    for pl in PIPELINES.values():
        for a in walk_activities(pl["properties"]["activities"]):
            if a["type"] == "ExecutePipeline":
                child = a["typeProperties"]["pipeline"]["referenceName"]
                declared = set(PIPELINES[child]["properties"]["parameters"])
                passed = set(a["typeProperties"].get("parameters", {}))
                required = {k for k, v in PIPELINES[child]["properties"]["parameters"].items() if "defaultValue" not in v}
                assert required <= passed <= declared, child


def test_foreach_items_match_control_procedure_output():
    sql = (ROOT / "sql/control/01_control_framework.sql").read_text()
    body = sql.split("PROCEDURE control.usp_get_ingestion_list")[1].split("FROM control.ingestion_config")[0]
    # columns returned = c.<column> selections plus AS <alias>
    returned = {x for pair in re.findall(r"c\.(\w+)|AS (\w+)", body) for x in pair if x}
    master = PIPELINES["PL_Master_Finance_Daily"]["properties"]
    used = set(re.findall(r"@item\(\)\.(\w+)", json.dumps(master)))
    assert used <= returned, used - returned


def test_stored_procedure_parameters_match_sql_signatures():
    sql = "\n".join(p.read_text() for p in (ROOT / "sql").rglob("*.sql"))
    signatures = {}
    for proc, params in re.findall(r"PROCEDURE\s+([\w.]+)\s*(.*?)\bAS\b\s*BEGIN", sql, re.S):
        signatures[proc] = set(re.findall(r"@(\w+)", params))
    for pl in PIPELINES.values():
        for a in walk_activities(pl["properties"]["activities"]):
            tp = a.get("typeProperties", {})
            proc = tp.get("storedProcedureName") or tp.get("source", {}).get("sqlReaderStoredProcedureName")
            if proc:
                assert proc in signatures, proc
                passed = set(tp.get("storedProcedureParameters")
                             or tp.get("source", {}).get("storedProcedureParameters") or {})
                assert passed <= signatures[proc], (proc, passed - signatures[proc])


def test_no_secrets_in_factory():
    for path in ADF.rglob("*.json"):
        text = path.read_text().lower()
        assert "password=" not in text and "accountkey=" not in text, path
        obj = json.loads(path.read_text())
        pw = obj.get("properties", {}).get("typeProperties", {}).get("password")
        if pw is not None:
            assert pw["type"] == "AzureKeyVaultSecret", path


def test_failure_paths_are_logged():
    ingest = PIPELINES["PL_Ingest_Table"]["properties"]["activities"]
    log_fail = next(a for a in ingest if a["name"] == "Log failure")
    assert set(log_fail["dependsOn"][0]["dependencyConditions"]) == {"Failed", "Skipped"}
