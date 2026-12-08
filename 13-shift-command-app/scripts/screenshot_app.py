"""Screenshot the published app at a few replay points (headless Chrome, served over HTTP)."""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT.parent / "docs"
SHOTS = [("01_shift_1910", "t=310", None), ("02_queries", "t=310", "queries"), ("03_decision_break", "t=310", "break"),
         ("04_end_of_shift", "t=480", None)]


def main():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(DOCS))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/13-shift-command-app/"
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, q, action in SHOTS:
            pg = b.new_page(viewport={"width": 1600, "height": 1000})
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(base + "?" + q)
            pg.wait_for_selector("body[data-ready='1']", timeout=15000)
            if action == "break":
                pg.click("text=During the meal break")
            if action == "queries":
                pg.click("button.q >> nth=0")
                pg.wait_for_timeout(400)
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(ROOT / "screenshots" / f"{name}.png"), full_page=action != "queries")
            print(name)
        b.close()
    srv.shutdown()
    print("errors:", errors or "none")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
