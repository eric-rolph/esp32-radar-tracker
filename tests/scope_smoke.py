"""Optional browser integration check. Run with Python and Playwright Chromium."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import os

from playwright.sync_api import sync_playwright


def check():
    with sync_playwright() as pw, TemporaryDirectory() as tmp:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"), args=["--disable-gpu"])
        page = browser.new_page(viewport={"width": 1280, "height": 780})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("https://**/*", lambda route: route.abort())
        page.add_init_script("""
          Object.defineProperty(navigator, 'serial', {value: {
            addEventListener() {},
            async requestPort() {
              return {
                async open() {}, async close() {},
                readable: new ReadableStream({start(controller) { window.stream = controller; }})
              };
            }
          }});
        """)
        page.goto((Path(__file__).resolve().parents[1] / "docs/index.html").as_uri())
        page.wait_for_selector("#target-cards .kv")
        if os.getenv("SCOPE_PREVIEW"):
            page.wait_for_function("Number(document.querySelector('#frames').textContent) >= 12")
            page.screenshot(path=os.environ["SCOPE_PREVIEW"], full_page=True)
        page.click("#record")
        page.select_option("#simulation", "range")
        page.wait_for_function("document.querySelector('#sensor').textContent === 'LD2410'")
        assert page.locator("#target-cards .kv").count() == 0
        page.select_option("#simulation", "pin")
        page.wait_for_function("document.querySelector('#sensor').textContent === 'GPIO'")
        page.click("#btn-connect")
        page.wait_for_function("window.stream != null")
        page.evaluate("""() => {
          const send = str => stream.enqueue(new TextEncoder().encode(str));
          send('{"sensor":"LD24');
          send('10S","state":"present","range_cm":125,"entries":7}\\n');
        }""")
        page.wait_for_function("document.querySelector('#entries').textContent === '7'")
        page.wait_for_function("document.querySelector('#entries').textContent === '—'")
        page.click("#btn-disconnect")
        page.select_option("#baud", "256000")
        page.click("#btn-connect")
        page.wait_for_function("document.querySelector('#btn-disconnect').disabled === false")
        page.evaluate("""() => {
          const b = new Uint8Array(30);
          b.set([170,255,3,0,44,1,144,129,10,128]);
          b.set([85,204],28);
          stream.enqueue(b.slice(0, 3));
          stream.enqueue(b.slice(3));
        }""")
        page.wait_for_selector("#target-cards .kv")
        assert "0.50 m" in page.locator("#target-cards").inner_text()
        page.click("#record")
        with page.expect_download() as event:
            page.click("#save")
        target = Path(tmp) / "recording.csv"
        event.value.save_as(target)
        with target.open() as f:
            rows = list(csv.DictReader(f))
        assert any(row["sensor"] == "LD2410S" and row["range_cm"] == "125" for row in rows)
        assert any(row["x_mm"] == "-300" and row["mode"] == "serial" for row in rows)
        page.click("#btn-demo")
        page.set_viewport_size({"width": 360, "height": 740})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        browser.close()
        print("Scope demos, Web Serial, timeout, CSV and mobile layout passed")


if __name__ == "__main__":
    check()
