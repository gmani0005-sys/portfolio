"""
Render every dashboard page in headless Chrome and save PNG screenshots
into each project's screenshots/ folder.

    python tools/screenshot_dashboards.py            # all dashboards
    python tools/screenshot_dashboards.py 08         # one project by prefix
"""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "docs"


def dashboards(prefix=""):
    for d in sorted(SITE.iterdir()):
        if d.is_dir() and re.match(r"\d\d-", d.name) and d.name.startswith(prefix):
            pages = json.loads(re.search(r"/\*PAGES\*/(.*?)/\*END\*/", (d / "index.html").read_text(), re.S).group(1))
            project = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith(d.name[:2] + "-"))
            yield d, pages, project


def main(prefix=""):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for site_dir, pages, project in dashboards(prefix):
            out = project / "screenshots"
            out.mkdir(exist_ok=True)
            for i, p in enumerate(pages, start=1):
                page = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.goto((site_dir / "index.html").as_uri() + "#" + p["id"])
                page.wait_for_timeout(1200)
                path = out / f"{i:02d}_{p['id']}.png"
                page.screenshot(path=str(path), full_page=True)
                print(f"{path.relative_to(ROOT)}  errors={errors or 'none'}")
                page.close()
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
