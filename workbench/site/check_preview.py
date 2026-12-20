"""Exercise the local preview or explicitly request the public beta with --public."""

import argparse
import json
import zipfile
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:18765"


def visit(page, lab):
    assert page.goto(f"{BASE}/experiments/{lab}/").status == 200
    expect(page.locator("#live")).to_be_visible()
    expect(page.locator("#download")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check(page, expected="Verified by AnTT"):
    page.focus("#verify")
    page.keyboard.press("Enter")
    expect(page.locator("#verdict")).to_contain_text(expected, timeout=43000)
    if expected.startswith("Verified"):
        expect(page.locator("#download")).to_be_visible()
    else:
        expect(page.locator("#download")).to_be_hidden()


def real(page):
    visit(page, "playground")
    page.click("#broken")
    check(page, "rejected")
    page.click("#example")
    page.fill("#proof", "?goal")
    check(page, "unfinished")
    page.fill("#proof", "omega")
    check(page)
    with page.expect_download(timeout=43000) as event:
        page.click("#download")
    with zipfile.ZipFile(event.value.path()) as archive:
        job = json.loads(archive.read("example/request.json"))
        assert job["implementation"] == page.input_value("#implementation")
        assert job["proof"] == "omega"
    page.fill("#proof", "refl")
    expect(page.locator("#download")).to_be_hidden()
    expect(page.locator("#verdict")).to_be_empty()
    print("PASS fresh check, open, rejection, download, edit", flush=True)
    visit(page, "ledger")
    page.click("#broken")
    check(page, "rejected")
    page.click("#example")
    check(page)
    print("PASS ledger", flush=True)
    visit(page, "retry")
    page.click("#repeat")
    page.locator(".delivery").last.locator("input").last.fill("2526")
    check(page)
    expect(page.locator("#trace")).to_contain_text("ID conflict")
    assert page.locator("#trace p").count() == 3
    print("PASS retry conflict", flush=True)
    visit(page, "factory")
    page.click("#verify")
    expect(page.locator("#verdict")).to_contain_text("Still waiting", timeout=9000)
    page.click("#abort")
    expect(page.locator("#verdict")).to_contain_text("Stopped")
    page.select_option("#short", "refund")
    check(page)
    expect(page.locator("#trace")).to_contain_text("Returned $0.25")
    page.click("#clear")
    expect(page.locator("#download")).to_be_hidden()
    print("PASS vending, stream progress, disconnect", flush=True)


def fallback(page):
    page.route("**/api/session", lambda r: r.fulfill(json={"token": "test-only"}))
    page.route("**/api/check", lambda r: r.fulfill(status=503, json={"status": "busy"}))
    visit(page, "playground")
    check(page, "busy")
    page.unroute("**/api/check")
    page.route("**/api/check", lambda r: r.fulfill(status=401, json={"status": "expired"}))
    check(page, "session ended")
    page.unroute("**/api/check")
    page.route("**/api/check", lambda r: r.abort())
    recordings(page)


def recordings(page):
    for width in (1280, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for lab in ("playground", "ledger", "retry", "factory"):
            visit(page, lab)
            check(page, "unavailable")
            if lab == "playground":
                page.press("#used", "Home")
                expect(page.locator("#note")).to_contain_text("passes")
            elif lab == "ledger":
                page.click('[data-cents="5525"]')
                expect(page.locator("#reference .tomas")).to_have_text("$0.00")
            else:
                page.click("#next")
                expect(page.locator("#progress")).to_contain_text("Step 1")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        print(f"PASS {width}px offline controls and recordings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", action="store_true", help="Submit real checks to the public beta")
    if parser.parse_args().public:
        BASE = "https://fable-mvp.fyi"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        real(page)
        fallback(page)
        assert not errors, errors
        browser.close()
