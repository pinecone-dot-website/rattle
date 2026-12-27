"""Browser checks for the local fallback or a specified site. Add --live for the beta."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def check(page, base, screenshots=None):
    def capture(name):
        if screenshots:
            page.screenshot(path=str(screenshots / f"{name}-{page.viewport_size['width']}.png"), full_page=True)

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url

    def visit(key):
        response = page.goto(f"{base}/experiments/{key}/")
        assert response.status == 200
        assert page.is_visible("#lab"), key
        assert "Recorded example" in page.inner_text("#lab")
        fits()
        page.locator(".proofs > summary").click()
        for summary in page.locator(".model > summary").all():
            summary.click()
            fits()
            block = page.locator(".model[open] pre")
            assert block.is_visible()
            assert block.evaluate("e => e.scrollWidth <= e.clientWidth"), key
            assert block.locator(".annotation").first.is_visible()
            toggle = page.get_by_label("Show walkthrough comments")
            toggle.uncheck()
            assert block.locator(".annotation").first.is_hidden()
            toggle.check()
            summary.click()
        page.locator(".proofs > summary").click()

    def finish(case, steps):
        page.select_option("#scenario", case)
        assert page.is_disabled("#previous")
        for _ in range(steps):
            page.click("#next")
        assert page.inner_text("#next") == "Start over"
        fits()

    def predict(case, choice, correct):
        page.select_option("#scenario", case)
        assert page.is_hidden("#prediction")
        page.click("#next")
        fits()
        page.locator("#prediction").get_by_role("button", name=choice, exact=True).click()
        assert page.is_hidden("#prediction")
        assert page.inner_text("#note").startswith("Correct." if correct else "The answer is")
        assert page.inner_text("#next") == "Start over"
        page.click("#previous")
        assert page.is_visible("#prediction")
        assert "Correct." not in page.inner_text("#note")
        fits()

    assert page.goto(f"{base}/").status == 200
    fits()
    # Keep spaces in the minified heading even where CSS breaks the line.
    assert page.text_content(".hero h1") == "Can we prove that AI-written code works?"
    assert page.is_visible(".hero figcaption")
    assert page.get_attribute(".hero .button", "href") == "/experiments/playground/"
    for listing in (False, True):
        if listing:
            page.click('nav a[href="/experiments/"]')
            fits()
        entries = page.locator(".catalog .entry")
        assert [item.get_attribute("href") for item in entries.all()] == [
            f"/experiments/{key}/" for key in ("playground", "ledger", "retry", "factory", "overflow")
        ]
        assert entries.locator("h3 span").all_text_contents() == ["→"] * 5
        assert "quarter" in entries.nth(3).inner_text()
        assert "poor" in entries.last.inner_text()

    page.click('nav a[href="/how-it-works/"]')
    fits()
    assert page.inner_text("article h1") == "How it works"
    assert "proof" in page.inner_text("article .intro")
    page.click('.prose a[href="/experiments/ledger/"]')
    page.click('[data-cents="5525"]')
    assert page.locator(".subtotal b").all_text_contents() == ["$150.50"] * 2
    page.click('[data-cents="5526"]')
    assert page.locator(".subtotal b").all_text_contents() == ["$150.50", "$150.51"]

    visit("retry")
    assert "retry_same" in page.text_content(".proofs")
    page.focus("#next")
    page.keyboard.press("Enter")
    assert page.inner_text("#reference .ines") == "$95.25"
    page.keyboard.press("Enter")
    assert page.inner_text("#control .ines") == "$70.00"
    assert page.inner_text("#reference .ines") == "$95.25"
    assert page.locator(".subtotal b").all_text_contents() == ["$150.50"] * 2
    capture("retry")
    page.click("#previous")
    assert page.inner_text("#control .ines") == "$95.25"
    finish("late", 3)
    assert page.inner_text("#reference .tomas") == "$55.25"
    assert page.inner_text("#control .tomas") == "$5.25"
    finish("conflict", 2)
    assert page.inner_text("#reference .outcome") == "ID conflict"
    finish("fresh", 2)
    assert page.locator(".ines").all_text_contents() == ["$70.00"] * 2
    page.click("#next")
    assert page.is_disabled("#previous")
    predict("duplicate", "$70.00", False)
    predict("fresh", "$70.00", True)

    visit("ledger")
    assert "$0.75" in page.inner_text("#note")
    page.click('[data-cents="5525"]')
    assert page.inner_text("#reference .tomas") == "$0.00"
    page.press("#amount", "ArrowRight")
    assert page.inner_text("#reference .tomas") == "$55.25"
    assert "$0.01" in page.inner_text("#note")
    capture("ledger")

    visit("playground")
    assert "11" in page.inner_text("#formula")
    page.press("#used", "Home")
    assert "passes" in page.inner_text("#note")
    page.press("#used", "End")
    page.click('[data-mode="checked"]')
    assert page.inner_text("#formula-label") == "1. Ordinary subtraction"
    assert page.inner_text("#free-label") == "2. Parking rule"
    assert page.inner_text("#formula") == "8 − 12 = −4"
    assert page.inner_text("#free") == "0 free spaces"
    assert "stops at zero" in page.inner_text("#note")
    fits()
    capture("playground")
    for used in (11, 10, 9):
        page.press("#used", "ArrowLeft")
        assert page.inner_text("#formula") == f"8 − {used} = −{used - 8}"
        assert page.inner_text("#free") == "0 free spaces"
    page.press("#used", "ArrowLeft")
    assert page.inner_text("#formula") == "8 − 8 = 0"
    assert page.inner_text("#formula-label") == "Program result"
    assert page.inner_text("#free") == "0"
    page.press("#used", "End")
    page.click('[data-mode="comparison"]')
    assert page.inner_text("#formula") == "8 + 12 = 20"
    assert page.inner_text("#free-label") == "Actual free spaces"
    assert "Counterexample" in page.inner_text("#note")

    visit("factory")
    for key, count, credit, returned in [
        ("short", 2, "$0.25", "$0.00"), ("refund", 2, "$0.00", "$0.25"),
        ("change", 2, "$0.00", "$0.25"), ("cancel", 3, "$0.00", "$1.25"),
        ("jam", 2, "$0.00", "$1.00"), ("empty", 6, "$0.00", "$1.25"),
    ]:
        finish(key, count)
        assert page.inner_text("#credit") == credit and page.inner_text("#returned") == returned
    assert page.inner_text("#tea-count") == "Sold out"
    capture("factory")
    predict("short", "Keep the credit", True)
    predict("refund", "Keep the credit", False)

    visit("overflow")
    # 65,500 + 36 cents is exactly 2^16, so the wrapped card reads zero.
    assert page.inner_text("#balance") == "$0.00" and page.inner_text("#refund") == "$0.00"
    assert page.locator("#bits span").count() == 17
    assert page.locator("#bits .dropped").count() == 1
    assert "Counterexample" in page.inner_text("#note") and "$655.36" in page.inner_text("#note")
    capture("overflow")
    page.click('[data-mode="saturating"]')
    assert page.inner_text("#balance") == "$655.35" and "$0.01" in page.inner_text("#note")
    assert page.locator("#bits .dropped").count() == 0
    page.click('[data-mode="checked"]')
    assert page.inner_text("#balance") == "$655.00" and page.inner_text("#refund") == "$0.36"
    assert page.inner_text("#note").startswith("Declined")
    page.click('[data-cents="35"]')
    assert page.inner_text("#balance") == "$655.35" and page.inner_text("#refund") == "$0.00"
    assert "accepted" in page.inner_text("#note")
    assert "fits in 16 bits" in page.inner_text("#sum")
    page.press("#amount", "ArrowRight")
    assert page.inner_text("#refund") == "$0.36" and "17 bits" in page.inner_text("#sum")
    page.click('[data-cents="100"]')
    page.click('[data-mode="wrapping"]')
    assert page.inner_text("#balance") == "$0.64"
    fits()


def check_static(browser, base, live=False):
    """The source must survive HTML escaping and minification exactly."""
    records = json.loads((Path(__file__).parent / "data/recordings.json").read_text())
    page = browser.new_page(java_script_enabled=False)
    for key, recording in records.items():
        assert page.goto(f"{base}/experiments/{key}/").status == 200
        assert page.locator("#live").count() == int(live)
        assert page.is_hidden("#lab")
        assert "What the proof covers" in page.inner_text(".prose")
        assert json.loads(page.get_attribute("#lab", "data-recording")) == recording["data"]
        blocks = page.locator(".model pre code")
        assert blocks.count() == len(recording["proofs"])
        for i, proof in enumerate(recording["proofs"]):
            block = blocks.nth(i)
            notes = block.locator(".annotation").all_text_contents()
            assert notes and all(line.startswith("-- ") for note in notes for line in note.splitlines())
            assert bool(block.locator(".annotation.fault").count()) == ("count" not in proof)
            source = block.evaluate("""code => {
                const copy = code.cloneNode(true);
                copy.querySelectorAll('.annotation').forEach(note => note.remove());
                return copy.textContent;
            }""")
            assert source == proof["source"], (key, proof["title"])
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?")
    parser.add_argument("--live", action="store_true", help="Expect the live editor in the HTML")
    args = parser.parse_args()
    if args.url:
        base = args.url.rstrip("/")
        captures = None
    else:
        directory = Path(__file__).parent / "public"
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=directory))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        captures = directory.parent / "screenshots"
        captures.mkdir(exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        check_static(browser, base, args.live)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda req: errors.append(req.url) if "/api/" in req.url else None)
        for width in [1280, 390, 320]:
            page.set_viewport_size(dict(width=width, height=900))
            check(page, base, captures)
            assert not errors, errors
            print(f"{width}px passed", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
