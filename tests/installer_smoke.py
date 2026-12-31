"""Run against staged Pages files with Playwright and desktop Chrome."""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parents[1] / "docs"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def capture(page, name):
    if folder := os.getenv("INSTALLER_PREVIEW"):
        Path(folder).mkdir(exist_ok=True)
        page.screenshot(path=Path(folder) / (name + ".png"), full_page=True)


def check(page, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""
      Object.defineProperty(navigator, 'serial', { value: {
        addEventListener() {},
        async requestPort() {
          window.calls = (window.calls || 0) + 1;
          throw new DOMException('Cancelled', 'NotFoundError');
        }
      }});
    """)
    page.goto(url, wait_until="domcontentloaded")
    page.locator("a.installer").click()
    page.wait_for_selector("#review")
    capture(page, "installer")
    page.click("#review")
    page.click("#cancel")
    assert not page.evaluate("window.calls")
    page.click("#review")
    page.click("#start")
    page.wait_for_selector("#result")
    assert page.evaluate("window.calls") == 1 and page.is_enabled("#review")
    assert page.evaluate("async () => typeof (await import('./assets/esp.js')).flashEsp === 'function'")
    boards = json.loads((DOCS / "install/boards.json").read_text(encoding="utf-8"))
    for width in [1370, 1131, 800, 390, 320]:
        page.set_viewport_size({"width": width, "height": 880})
        for board in boards:
            key = board["id"]
            for field in ["board", "sensor", "display"]:
                page.select_option("#" + field, board[field])
            assert page.url.endswith("=" + key), page.url
            assert page.get_attribute("#sheet", "href") == f"assets/{key}/Install.pdf"
            assert page.get_attribute("#zip", "href").endswith(f"radar-{key}-v3.0.0.zip")
            assert page.locator("tbody tr").count() == sum(len(c["rows"]) for c in board["connections"])
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (key, width)
            if (width, key) in [(390, "feather-m0"), (1131, "esp32-s3-devkitc-1"), (1370, "mega-seeed")]:
                capture(page, f"installer-{width}")
    page.goto(url + "install/?preset=demo")
    page.wait_for_selector("#review")
    assert page.input_value("#sensor") == "Simulated targets"
    page.evaluate("Object.defineProperty(navigator, 'hid', {value: null})")
    page.select_option("#board", "Teensy 4.1")
    assert page.is_visible("#unsupported") and page.is_disabled("#review")
    assert not errors, errors


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(DOCS))) as http:
        with sync_playwright() as pw:
            Thread(target=http.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu", "--renderer-process-limit=1"])
            check(browser.new_page(viewport={"width": 1370, "height": 880}),
                  os.getenv("INSTALLER_URL", f"http://127.0.0.1:{http.server_port}/"))
            browser.close()
            http.shutdown()
    print("Installer browser checks passed for all 13 configurations at five widths.")
