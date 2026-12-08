"""Copy the web app into the Databricks App folder before `databricks bundle deploy`."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
dst = ROOT / "databricks" / "app" / "static"
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(ROOT / "app", dst, ignore=shutil.ignore_patterns("node_modules", "package*.json", "README.md"))
print("copied app/ ->", dst.relative_to(ROOT))
