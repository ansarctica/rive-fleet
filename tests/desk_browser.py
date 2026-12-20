"""Exercise the combined desk in an isolated workspace. RIVE_LIVE_API=1 opts in
to a real API question using only the supplied fictional ledger.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8485"
live = os.environ.get("RIVE_LIVE_API") == "1"


def run_checks(page):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(BASE)
    page.wait_for_selector("h1")
    page.evaluate("document.fonts.ready")

    def click(action, where=""):
        page.locator(f'{where} [data-act="{action}"]').first.click()

    def submit(form):
        page.locator(f"#{form} [type=submit]").click()

    def saved():
        page.wait_for_selector("#drawer[open]", state="hidden")

    def nav(name):
        page.locator(f'nav a[href="#{name}"]').click()
        page.wait_for_function("name => page===name", arg=name)

    for lang in (0, 1):
        click("lang:" + str(lang))
        for width in (320, 375, 390, 490, 640, 641, 760, 801, 920, 1024, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
                [...document.querySelectorAll('.debtorPanel .scroll')].every(el=>el.scrollWidth<=el.clientWidth+1)"""), (
                lang,
                width,
            )

        click("driver:LBP-18")
        assert page.locator('#drawer [data-status="verify"] + .check[data-act="draft:LBP-18"]').count() == 1
        assert page.locator('#drawer .box [data-act="car:V-18"]').count() == 1
        for width, rows in [(320, 2), (390, 2), (1440, 1)]:
            page.set_viewport_size({"width": width, "height": 900})
            assert page.locator("#drawer .accountTools").evaluate("""(tools, rows) => {
                const buttons = [...tools.children];
                return buttons.length === 4 && tools.scrollWidth <= tools.clientWidth &&
                    new Set(buttons.map(b => b.offsetTop)).size === rows &&
                    new Set(buttons.map(b => b.offsetHeight)).size === 1;
            }""", rows), (lang, width)
        click("close")

    # The total includes every positive balance. Status filters are disjoint.
    assert page.locator('.focus [data-status="overdue"]').count() == 7
    assert page.locator('.focus [data-status="verify"] small').all_text_contents() == [
        "Unconfirmed payment", "Disputed breakdown"
    ]
    page.locator(".metric").first.click()
    page.wait_for_selector(".drivers")
    assert page.locator(".drivers tbody tr").count() == 9
    page.locator('.toolbar a[href="#drivers"]').click()
    page.wait_for_selector(".driverToolbar [data-act='filter:1']")
    for i, (status, count) in enumerate(
        [("overdue", 7), ("settled", 12), ("credit", 1), ("verify", 2), ("postponed", 0)], 1
    ):
        click(f"filter:{i}")
        assert page.locator(".drivers tbody tr").count() == count
        assert page.locator(f'.drivers [data-status="{status}"]').count() == count
        assert page.inner_text("#csvCount") == str(count)
    click("filter:0")
    assert page.locator(".drivers [data-status]").count() == 22
    nav("home")
    click("collections")
    click("period:0")
    assert page.locator(".col").count() == 7
    click("day:2027-02-20")
    assert "297,000" in page.inner_text("#drawer")
    click("close")

    click("assist")
    assert not page.locator("#drawer [data-act^='quick:'], #ask [name=ledgerOnly]").count()
    assert not page.inner_text("#answer")
    click("close")
    click("subset:2")
    assert page.locator(".focus tbody tr").count() == 2
    click("subset:0")
    click("driver:LBP-09")
    click("charge:2027-02-02")
    assert "8,000 FCFA" in page.inner_text("#drawer")
    click("close")
    click("driver:LBP-09")
    click("assist:LBP-09")
    assert not page.locator("#drawer [data-act^='quick:']").count()
    assert not page.inner_text("#answer")
    page.fill(
        "#ask textarea",
        "Explain the balance and the partially funded day. Show the account link.",
    )
    if not live:

        def mock(route):
            assert route.request.post_data_json["driver"] == "LBP-09"
            data = route.request.post_data_json
            assert not data["history"] and data["analyze"]
            route.fulfill(
                json={
                    "rev": 0,
                    "model": "gpt-6-luna", "reasoning": "high",
                    "answer": "LBP-09 owes 85,000 FCFA [1]. <em>See account</em>",
                    "citations": ["LBP-09"],
                    "links": [{"type": "driver", "id": "LBP-09"}],
                }
            )

        page.route("**/assistant", mock)
    with page.expect_response("**/assistant", timeout=250000) as response:
        submit("ask")
    assert response.value.ok, response.value.text()
    page.locator("#answer > .insight").wait_for()
    text = page.inner_text("#answer > .insight")
    assert "85000" in "".join(ch for ch in text if ch.isdecimal()), text
    assert not page.locator("#answer em").count()
    print("Live OpenAI" if live else "Test reply", text)
    if not live:
        page.locator("#answer > .sources summary").click()
        click("driver:LBP-09", "#answer > .sources")
        click("assist:LBP-09")
        page.unroute("**/assistant")
        page.route(
            "**/assistant",
            lambda route: route.fulfill(status=503, json={"error": "unavailable"}),
        )
        page.fill("#ask textarea", "Test failure")
        submit("ask")
        page.locator("#answer .notice").wait_for()
        assert not page.locator("#answer > .aiReply").count()
        assert not page.locator("#drawer [data-act^='quick:']").count()
    click("close")
    assert page.evaluate("R.rev") == 0
    click("driver:LBP-09")
    click("followUp:LBP-09")
    page.fill("#followUp textarea", "Call next morning")
    submit("followUp")
    saved()
    assert not page.locator('[data-act="draft:LBP-09"]').count()
    click("subset:3")
    assert page.locator(".focus tbody tr").count() == 1
    assert page.locator('.focus [data-status="postponed"]').count() == 1
    click("followUp:LBP-09")
    click("cancelFollowUp:LBP-09")
    page.fill("#cancelFollowUp textarea", "Contact complete")
    submit("cancelFollowUp")
    saved()
    assert page.evaluate("totalDebt()") == 321000
    assert page.locator(".focus tbody tr").count() == 9
    nav("payments")
    assert page.locator(".dayGroup[open]").count() == 1
    one_day = page.locator('[data-date="2027-02-20"]')
    one_day.locator("summary").click()
    one_day.locator("tbody").wait_for()
    assert one_day.locator("tbody tr").count() == 21
    page.fill("#fromDate", "2027-02-20")
    page.fill("#toDate", "2027-02-20")
    assert page.inner_text("#csvCount") == "21"
    assert "297,000" in page.inner_text(".selection")
    click("clearDates")
    page.fill("#search", "WA-11")
    click("pay:WA-11")
    click("applied:WA-11:2027-02-10")
    assert "9,000" in page.inner_text("#drawer")
    click("pay:WA-11", "#drawer")
    click("close")
    page.fill("#search", "")
    click("payView:1")
    assert page.locator("#results tbody tr").count() == 40
    click("more")
    assert page.locator("#results tbody tr").count() == 80
    nav("cars")
    click("filter:3")
    assert page.locator("#results .empty").count()
    nav("home")
    # A verification hold takes priority, but the scheduled pause still
    # prevents an evidence request. Resolving the hold reveals the pause.
    click("driver:LBP-05")
    click("followUp:LBP-05")
    page.fill("#followUp textarea", "Office visit")
    submit("followUp")
    saved()
    row = page.locator('.focus [data-act="driver:LBP-05"]')
    assert row.locator('[data-status="verify"]').count() == 1
    assert page.locator('.focus [data-status="postponed"]').count() == 0
    click("draft:LBP-05")
    assert page.locator("#drawer [data-act='issue:claim05']").count() == 1
    assert not page.locator("#message, #notification").count()
    click("close")
    page.evaluate("""() => save("review", {key:"claim05", claim:"reject", note:"Receipt not found"})""")
    assert row.locator('[data-status="postponed"]').count() == 1
    page.evaluate("""() => save("cash", {driver:"LBP-05", ref:"PAID05",
        at:R.cutoff, amount:68000})""")
    assert row.count() == 0
    nav("drivers")
    assert page.locator('.drivers [data-act="driver:LBP-05"] [data-status="settled"]').count() == 1
    nav("home")
    click("calendar")
    click("replay:11")
    saved()
    assert not page.locator('[data-act="assist"]').count()
    click("driver:LBP-09")
    assert not page.locator('#drawer [data-act^="assist:"]').count()
    assert page.locator("#drawer .box").count()
    click("close")
    page.goto(BASE + "/#ask")
    page.wait_for_function("location.hash === '#ask' && R.replay")
    assert not page.locator("#drawer[open]").count()
    click("live")
    page.wait_for_selector('[data-act="assist"]')
    click("assist")
    assert page.locator("#ask").count() == 1
    assert not errors, errors


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    server = subprocess.Popen(
        [sys.executable, "run.py"],
        env=dict(os.environ, PORT="8485", RIVE_HOME=tmp),
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        assert server.stdout.readline().strip() == "Rive · " + BASE
        browser = pw.chromium.launch(channel="chrome")
        run_checks(browser.new_page())
        browser.close()
        print("Desk checks passed")
    finally:
        server.terminate()
        server.wait(timeout=5)
