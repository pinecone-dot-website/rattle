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


def try_goal(page):
    rule, proof = (page.input_value(key) for key in ("#implementation", "#proof"))
    page.get_by_role("button", name="Use ?goal").click()
    expect(page.locator("#proof")).to_have_value("?goal")
    expect(page.locator("#implementation")).to_have_value(rule)
    expect(page.locator("#verdict")).to_be_empty()
    expect(page.locator("#download")).to_be_hidden()
    check(page, "Proof unfinished")
    expect(page.locator("#verdict")).to_contain_text("Restore proof")
    page.get_by_role("button", name="Restore proof").click()
    expect(page.locator("#proof")).to_have_value(proof)
    expect(page.locator("#implementation")).to_have_value(rule)
    expect(page.locator("#verdict")).to_be_empty()


def challenge(page, lab):
    visit(page, lab)
    reference = page.input_value("#implementation")
    page.click("#broken")
    faulty = page.input_value("#implementation")
    check(page, "rejected")
    evidence = page.locator("#counterexample")
    expect(evidence).to_be_visible()
    if lab == "playground":
        expect(page.locator("#actual")).to_have_text("11 free spaces")
        expect(page.locator("#expected")).to_have_text("5 free spaces")
        expect(evidence).to_contain_text("11 + 3 = 14")
    elif lab == "overflow":
        expect(page.locator("#actual")).to_have_text("Card $0.00 · Handed back $0.00")
        expect(page.locator("#expected")).to_have_text("Card $655.00 · Handed back $0.36")
        expect(evidence).to_contain_text("loses $655.36")
    else:
        expect(page.locator("#actual")).to_contain_text("$151.25")
        expect(page.locator("#expected")).to_contain_text("$150.50")
        expect(evidence).to_contain_text("$0.75")
    page.click("#example")
    expect(evidence).to_be_hidden()
    try_goal(page)
    expect(evidence).to_be_hidden()
    for step in range(1, 4):
        page.press("#advance", "Enter")
        expect(page.locator("#stage")).to_contain_text(f"{step} of 3")
        expect(page.locator("#implementation")).to_have_value(reference if step == 1 else faulty)
        assert page.is_visible("#verify") == (step == 3)
    expect(evidence).to_be_visible()
    page.click("#hint summary")
    expect(page.locator("#hint p")).to_be_visible()
    page.fill("#implementation", reference)
    expect(page.locator("#stage")).to_contain_text("3 of 3")
    check(page)
    expect(page.locator("#stage")).to_have_text("Challenge complete")
    expect(evidence).to_be_hidden()


def examples(page):
    visit(page, "playground")
    page.fill("#implementation", "capacity + 1")
    check(page, "rejected")
    expect(page.locator("#case-title")).to_have_text("Counterexample · Your rule")
    expect(page.locator("#actual")).to_have_text("9 free spaces")
    expect(page.locator("#expected")).to_have_text("5 free spaces")
    page.click("#case-hint summary")
    expect(page.locator("#case-advice")).to_be_visible()
    page.click("#edit-rule")
    expect(page.locator("#implementation")).to_be_focused()
    page.click("#example")
    expect(page.locator("#counterexample")).to_be_hidden()
    page.fill("#proof", "refl")
    check(page, "passed all 10")
    expect(page.locator("#counterexample")).to_be_hidden()
    visit(page, "ledger")
    for _ in range(3):
        page.click("#advance")
    page.fill("#implementation", "(sender, receiver, false)")
    check(page, "rejected")
    expect(page.locator("#case-title")).to_have_text("Counterexample · Your rule")
    expect(page.locator("#actual")).to_contain_text("Declined")
    expect(page.locator("#expected")).to_contain_text("Approved")
    expect(page.locator("#promise")).to_contain_text("can cover")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.fill("#implementation", "0")
    expect(page.locator("#case-title")).to_contain_text("Recorded")
    expect(page.locator("#verdict")).to_be_empty()
    # Refusing every deposit keeps the money but breaks the acceptance promise at an exact fill.
    visit(page, "overflow")
    page.fill("#implementation", "(balance, amount)")
    check(page, "rejected")
    expect(page.locator("#case-title")).to_have_text("Counterexample · Your rule")
    expect(page.locator("#case-input")).to_contain_text("receives $0.35")
    expect(page.locator("#actual")).to_have_text("Card $655.00 · Handed back $0.35")
    expect(page.locator("#expected")).to_have_text("Card $655.35 · Handed back $0.00")
    expect(page.locator("#promise")).to_contain_text("must accept")
    expect(page.locator("#promise")).not_to_contain_text("loses")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("PASS custom counterexamples, passing samples and edits", flush=True)


def real(page):
    challenge(page, "playground")
    with page.expect_download(timeout=43000) as event:
        page.click("#download")
    with zipfile.ZipFile(event.value.path()) as archive:
        job = json.loads(archive.read("example/request.json"))
        assert job["implementation"] == page.input_value("#implementation")
        assert job["proof"] == "omega"
    page.fill("#implementation", "capacity")
    expect(page.locator("#stage")).to_contain_text("3 of 3")
    expect(page.locator("#download")).to_be_hidden()
    expect(page.locator("#verdict")).to_be_empty()
    print("PASS fresh check, open, rejection, download, edit", flush=True)
    challenge(page, "ledger")
    print("PASS ledger", flush=True)
    challenge(page, "overflow")
    print("PASS overflow", flush=True)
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
    page.route("**/api/check", lambda r: r.fulfill(body='{"status":"rejected"}\n'))
    visit(page, "playground")
    page.fill("#proof", "refl")
    check(page, "rejected")
    expect(page.locator("#counterexample")).to_be_hidden()
    page.fill("#implementation", "capacity + 1")
    check(page, "rejected")
    expect(page.locator("#counterexample")).to_be_hidden()
    page.unroute("**/api/check")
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
        for lab in ("playground", "ledger", "retry", "factory", "overflow"):
            visit(page, lab)
            check(page, "unavailable")
            if lab in ("playground", "ledger", "overflow"):
                page.fill("#proof", "refl")
                page.click("#goal")
                for _ in range(3):
                    page.click("#advance")
                page.click("#hint summary")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                check(page, "unavailable")
                expect(page.locator("#stage")).to_contain_text("3 of 3")
                page.click("#advance")
                expect(page.locator("#counterexample")).to_be_hidden()
                page.click("#leave")
                expect(page.locator("#proof")).to_have_value("?goal")
                page.click("#goal")
                expect(page.locator("#proof")).to_have_value("refl")
            if lab == "playground":
                page.press("#used", "Home")
                expect(page.locator("#note")).to_contain_text("passes")
            elif lab == "ledger":
                page.click('[data-cents="5525"]')
                expect(page.locator("#reference .tomas")).to_have_text("$0.00")
            elif lab == "overflow":
                page.click('[data-cents="35"]')
                expect(page.locator("#balance")).to_have_text("$655.35")
            else:
                page.click("#next")
                expect(page.locator("#progress")).to_contain_text("Step 1")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        print(f"PASS {width}px offline controls and recordings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", action="store_true", help="Submit real checks to the public beta")
    parser.add_argument("--examples", action="store_true", help="Test only the dynamic counterexamples")
    args = parser.parse_args()
    if args.public:
        BASE = "https://fable-mvp.fyi"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if args.examples:
            examples(page)
        else:
            real(page)
            fallback(page)
        assert not errors, errors
        browser.close()
