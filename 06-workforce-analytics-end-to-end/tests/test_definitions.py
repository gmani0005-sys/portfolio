"""Static checks: notebooks compile, ADF references resolve, DAX measures reference defined measures."""
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_notebooks_compile():
    for nb in (ROOT / "databricks/notebooks").glob("*.py"):
        assert nb.read_text().startswith("# Databricks notebook source")
        ast.parse(nb.read_text(), filename=str(nb))


def test_adf_references_resolve():
    objs = {p.stem: json.loads(p.read_text()) for p in (ROOT / "adf").rglob("*.json")}
    text = {k: json.dumps(v) for k, v in objs.items()}
    for name, t in text.items():
        for kind in ("LinkedServiceReference", "DatasetReference", "PipelineReference"):
            for ref in re.findall(r'"referenceName": "(\w+)", "type": "%s"' % kind, t):
                assert ref in objs, f"{name} -> {ref}"
    pl = objs["PL_HR_Monthly"]["properties"]
    used = set(re.findall(r"pipeline\(\)\.parameters\.(\w+)", text["PL_HR_Monthly"]))
    assert used <= set(pl["parameters"])
    names = {a["name"] for a in pl["activities"]}
    for a in pl["activities"]:
        assert all(d["activity"] in names for d in a["dependsOn"])


def test_notebook_widgets_match_adf_parameters():
    pl = json.loads((ROOT / "adf/pipeline/PL_HR_Monthly.json").read_text())["properties"]
    for a in pl["activities"]:
        if a["type"] == "DatabricksNotebook":
            nb = ROOT / "databricks/notebooks" / (a["typeProperties"]["notebookPath"].rsplit("/", 1)[1] + ".py")
            widgets = set(re.findall(r'dbutils\.widgets\.text\("(\w+)"', nb.read_text()))
            assert set(a["typeProperties"]["baseParameters"]) == widgets, nb.name


def test_dax_measures_reference_defined_measures():
    dax = (ROOT / "powerbi/measures.dax").read_text()
    defined = set(re.findall(r"^([A-Z][\w %()\-]+?) =", dax, re.M))
    used = set(re.findall(r"(?<![\w\]])\[([^\]]+)\]", dax))
    columns = set(re.findall(r"\w+\[(\w+)\]", dax))
    assert used - columns <= defined, (used - columns) - defined
    assert "Attrition Rate 12M" in defined and len(defined) >= 15
