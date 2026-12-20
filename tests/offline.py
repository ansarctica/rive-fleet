"""Playwright exercises the delivered HTML with the network disabled."""

from pathlib import Path
import tempfile
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
base = (root / "Rive.html").as_uri()
with sync_playwright() as pw, tempfile.TemporaryDirectory() as temp:
    browser = pw.chromium.launch(channel="chrome")
    ctx = browser.new_context(
        offline=True, viewport={"width": 1366, "height": 880}, locale="fr-FR"
    )
    page = ctx.new_page()
    errors = []
    page.set_default_timeout(9000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )

    def click(key):
        page.locator('[data-act="' + key + '"]').first.click()

    def saved():
        page.wait_for_selector("#drawer[open]", state="hidden")

    def balance(code):
        return page.evaluate("c=>R.drivers[c].balance", code)

    def check():
        page.wait_for_selector("main")
        assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
        assert not errors, errors

    def nav(dest):
        if page.viewport_size["width"] <= 1020:
            click("menu")
        page.locator('nav a[href="#' + dest + '"]').click()
        page.wait_for_function("target=>page===target", arg=dest)
        check()

    try:
        page.goto(base)
        check()
        assert not page.locator('[data-act="assist"]').count()
        assert page.evaluate("totalDebt()") == 321000
        for width in [320, 375, 390, 760, 905, 1024, 1150, 1280, 1440]:
            page.set_viewport_size(dict(width=width, height=850))
            check()
            assert page.evaluate(
                "document.querySelector('.debtorPanel .scroll').scrollWidth <= document.querySelector('.debtorPanel .scroll').clientWidth+1"
            ), width
        click("help")
        with page.expect_download() as map_download:
            click("map")
        assert map_download.value.path().read_bytes().startswith(b"%PDF")
        click("close")
        click("subset:2")
        assert page.locator(".focus tbody tr").count() == 2
        click("draft:LBP-18")
        assert "provisoire" in page.input_value("#message")
        click("close")
        click("subset:0")
        click("draft:LBP-09")
        page.fill("#message", "Bonjour. Texte relu.")
        click("tone:1")
        assert "Texte relu." in page.input_value("#message")
        click("close")
        click("find")
        page.fill("#find", "LBP-05")
        page.locator('#found [data-act="driver:LBP-05"]').click()
        assert not page.locator('#drawer [data-act^="assist:"]').count()
        click("detail:2")
        assert "405" in page.inner_text("#drawer")
        click("statement:LBP-05")
        assert "conditions signées" in page.inner_text(".driverPhone")
        click("close")
        click("calendar")
        click("replay:11")
        saved()
        assert balance("LBP-08") == 22000
        assert page.locator('[data-act="cash"]').count() == 0
        click("calendar")
        page.select_option("#replay select", "reviewed")
        click("replay:11")
        saved()
        assert balance("LBP-08") == 0
        click("live")
        page.wait_for_function("!R.replay")
        click("lang:1")
        assert not page.locator('[data-act="assist"]').count()
        page.goto(base + "#ask/LBP-09/balance")
        page.wait_for_function("location.hash === '#ask/LBP-09/balance' && !!R")
        assert not page.locator("#drawer[open]").count()
        nav("review")
        click("issue:proxy0714248945")
        click("holdGroup:proxy0714248945")
        page.fill("#holdGroup textarea", "Third party verification pending")
        page.locator(".impact").filter(has_text="409,000").wait_for()
        click("close")
        assert balance("LBP-04") == 0
        click("issue:claim05")
        click("note:claim05")
        page.fill("#note textarea", "Follow up on receipt")
        page.click("#note button")
        saved()
        click("issue:claim05")
        assert "Follow up" in page.inner_text("#drawer")
        page.select_option("select[name=claim]", "reject")
        page.fill("#review textarea", "Synthetic resolution")
        page.click("#review button")
        saved()
        nav("data")
        click("rate")
        page.fill("[name=since]", "2027-02-15")
        page.click("#rate button")
        page.wait_for_selector("#projection .notice")
        assert "6,000" in page.inner_text("#projection")
        click("close")
        click("import")
        page.set_input_files("#files", root / "examples/wave_business_transactions.csv")
        page.check("[name=appendWave]")
        page.click("#import button")
        page.wait_for_selector("#preview .notice")
        assert "320,000" in page.inner_text("#preview")
        page.click("#import button")
        saved()
        assert balance("LBP-09") == 84000
        with page.expect_download() as item:
            click("backup")
        target = Path(temp) / "snapshot.json"
        item.value.save_as(target)
        click("import")
        page.fill("[name=cutoff]", "2027-02-23T08:00")
        page.click("#import button")
        page.check("[name=confirmed]")
        page.fill("#preview textarea", "No additional wallet entries")
        page.click("#import button")
        saved()
        click("till")
        page.set_input_files("#till input", root / "examples/cash.csv")
        page.click("#till button")
        page.fill("[name=counted]", "18000")
        page.click("#till button")
        page.wait_for_selector("#drawer .error")
        assert "Counted cash" in page.inner_text("#drawer .error")
        page.fill("[name=counted]", "19000")
        page.click("#till button")
        saved()
        assert balance("LBP-05") == 71000
        page.reload()
        check()
        assert balance("LBP-05") == 71000
        click("restore")
        page.set_input_files("#restore input", target)
        page.click("#restore button")
        page.check("#restore [name=confirmed]")
        page.click("#restore button")
        saved()
        assert balance("LBP-05") == 68000 and balance("LBP-09") == 84000
        page.set_viewport_size(dict(width=390, height=844))
        nav("cars")
        click("incident")
        page.select_option("#incident [name=vehicle]", "V-11")
        page.fill("#incident [name=date]", "2027-02-17")
        page.fill("#incident [name=reviewer]", "Ops")
        page.fill("#incident textarea", "Test outage")
        page.click("#incident button")
        saved()
        click("car:V-11")
        page.locator('#drawer [data-act^="issue:OPS-"]').click()
        page.select_option("#review select", "yes")
        page.fill("#review textarea", "Approved test")
        page.click("#review button")
        saved()
        assert balance("LBP-11") == 55000
        click("car:V-11")
        page.locator('#drawer [data-act^="cancelIncident:"]').click()
        page.fill("#cancelIncident textarea", "Cancel test")
        page.click("#cancelIncident button")
        saved()
        assert balance("LBP-11") == 66000
        for dest in ["drivers", "payments", "review", "data", "home"]:
            nav(dest)
        page.goto(base + "?sim")
        page.click("#simulate button")
        page.wait_for_selector("#outcome .green")
        assert balance("LBP-11") == 55000
        click("retry")
        page.wait_for_selector("#outcome .amber")
        click("refund")
        page.wait_for_selector("#outcome .green")
        assert balance("LBP-11") == 66000
        page.goto(base + "?demo")
        check()
        assert page.evaluate("R.events.length") == 2
        page.goto(base)
        check()
        assert balance("LBP-09") == 84000
        print(
            "Offline checks passed · French and English · 320–1440 px · simulated events shared"
        )
    except Exception:
        print(page.inner_text("body")[-650:], errors)
        raise
    finally:
        browser.close()
