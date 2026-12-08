"""Static checks: pipeline files compile, use the modern `pyspark.pipelines` API, and the bundle is wired correctly."""
import ast
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TRANSFORMATIONS = ROOT / "src" / "transformations"


def test_pipeline_files_compile_and_use_modern_api():
    files = sorted(TRANSFORMATIONS.glob("*.py"))
    assert len(files) == 6
    for f in files:
        src = f.read_text()
        ast.parse(src, filename=str(f))
        assert "from pyspark import pipelines as dp" in src, f.name
        assert "import dlt" not in src and "LIVE." not in src, f.name


def test_every_table_read_is_defined_in_the_pipeline():
    defined, read = set(), set()
    for f in TRANSFORMATIONS.glob("*.py"):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "name" and isinstance(node.value, ast.Constant):
                defined.add(node.value.value)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "table"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                read.add(node.args[0].value)
    assert read <= defined, read - defined


def test_bundle_pipeline_points_at_source():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert set(bundle["targets"]) == {"dev", "prod"}
    pipe = yaml.safe_load((ROOT / "resources/manufacturing_oee.pipeline.yml").read_text())
    p = pipe["resources"]["pipelines"]["manufacturing_oee"]
    assert p["serverless"] is True and "target" not in p  # `schema`, not the legacy `target`
    assert (ROOT / "resources" / p["root_path"]).resolve() == (ROOT / "src").resolve()
    job = yaml.safe_load((ROOT / "resources/oee_daily.job.yml").read_text())
    sql_path = job["resources"]["jobs"]["oee_daily"]["tasks"][1]["sql_task"]["file"]["path"]
    assert (ROOT / "resources" / sql_path).resolve().exists()
