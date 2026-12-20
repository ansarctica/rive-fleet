"""Optional browser acceptance test. Runs in a temporary workspace."""

import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
base = "http://127.0.0.1:8464"
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    server = subprocess.Popen(
        [sys.executable, "run.py"],
        env=dict(os.environ, PORT="8464", RIVE_HOME=tmp),
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        if server.stdout.readline().strip() != "Rive · " + base:
            raise RuntimeError("Cannot start temporary server on " + base)
        b = pw.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": 1376, "height": 936})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(3000)

        def hit(s):
            page.locator(s).first.click()

        def click(s):
            hit('[data-act="' + s + '"]')

        def expect(s):
            page.locator(s).first.wait_for()

        def capture(name):
            folder = os.getenv("RIVE_TEST_OUTPUT")
            if folder:
                path = Path(folder) / name
                if name.endswith(".pdf"):
                    page.pdf(path=path, format="A4", print_background=True)
                else:
                    page.screenshot(path=path, full_page=True)

        def saved():
            page.wait_for_selector("dialog[open]", state="hidden")

        def reset():
            hit('a[href="#data"]')
            click("reset")
            click("confirmReset")
            saved()

        page.goto(base)
        expect("h1")
        page.evaluate("document.fonts.ready")
        capture("dashboard.png")
        click("summary")
        assert "LBP-18" in page.inner_text("#report")
        assert not page.locator(".testmark").count()
        capture("report.pdf")
        click("close")
        expect("h1")
        click("lang:1")
        assert page.locator("h1").inner_text() == "Overview"
        click("driver:LBP-09")
        click("detail:1")
        hit('#drawer tr[data-act^="pay"]')
        click("close")
        click("draft:LBP-05")
        assert "provisoire" in page.locator("#message").input_value()
        click("close")
        click("summary")
        assert "Disputed breakdown" in page.inner_text("#report")
        click("close")
        hit('a[href="#payments"]')
        click("filter:2")
        with page.expect_download() as downloaded:
            click("csv")
        with downloaded.value.path().open(encoding="utf-8-sig", newline="") as stream:
            receipts = list(csv.DictReader(stream))
        assert len(receipts) == 9 and {r["channel"] for r in receipts} == {"Cash"}
        click("pay:WA-11")
        click("adjust:WA-11")
        page.fill("#adjust [name=amount]", "19000")
        page.fill("#adjust [name=note]", "test corrected till")
        hit("#adjust button")
        saved()
        assert page.evaluate("R.drivers['LBP-02'].balance") == 14000
        click("pay:WA-11")
        click("adjust:WA-11")
        page.select_option("#adjust [name=purpose]", "undo")
        page.fill("#adjust [name=note]", "test undo")
        hit("#adjust button")
        saved()
        assert page.evaluate("R.drivers['LBP-02'].balance") == 13000
        hit('a[href="#review"]')
        click("issue:proxy0714248945")
        page.locator("details summary").click()
        click("pay:T_9LU10BX6R6CFTK")
        click("adjust:T_9LU10BX6R6CFTK")
        page.select_option("#adjust [name=purpose]", "hold")
        page.fill("#adjust [name=note]", "unconfirmed sender")
        hit("#adjust button")
        saved()
        hit('a[href="#home"]')
        click("draft:LBP-04")
        assert "11 000" not in page.input_value("#message").replace(chr(8239), " ")
        assert "on hold" in page.inner_text("#drawer")
        click("close")
        reset()
        for p in ["drivers", "payments", "cars", "review", "data"]:
            hit(f'a[href="#{p}"]')
            if p == "data":
                break
            page.fill("#search", "")
            click("filter:1")
            click("filter:0")
            if p == "review":
                click("issue:T_DPBC2ZTDETKJLT")
                page.select_option("[name=driver]", "LBP-11")
                page.fill("[name=note]", "test receipt")
                hit("#review button")
                page.wait_for_selector("dialog[open]", state="hidden")
                assert page.evaluate("R.drivers['LBP-11'].balance") == 55000
                click("filter:1")
                click("issue:T_DPBC2ZTDETKJLT")
                page.fill("[name=note]", "test undo")
                hit("#review button")
                page.wait_for_selector("dialog[open]", state="hidden")
        click("import")
        page.set_input_files(
            "#files", str(root / "fleet_dataset/wave_business_transactions.csv")
        )
        hit("#import summary")
        page.fill("#import [name=opening]", "1250000")
        page.fill("#import [name=closing]", "5502211")
        hit("#import button")
        page.locator("#drawer .error").filter(has_text="Wave").wait_for()
        assert "Wave" in page.inner_text("#drawer .error")
        page.fill("#import [name=closing]", "5502210")
        hit("#import button")
        expect("#preview .notice")
        assert "Balances compared" in page.inner_text("#preview")
        hit("#import button")
        saved()
        assert page.evaluate("R.portalChecked")
        click("import")
        source = root / "fleet_dataset/wave_business_transactions.csv"
        short = b"\n".join(source.read_bytes().splitlines()[:-1])
        page.set_input_files(
            "#files", {"name": source.name, "mimeType": "text/csv", "buffer": short}
        )
        hit("#import button")
        expect("#preview [name=note]")
        assert "T_IMF4NLUSAET5VZ" in page.inner_text("#preview")
        assert "LBP-20" in page.inner_text("#preview")
        capture("preview.png")
        page.fill("#preview [name=note]", "test withdrawal")
        hit("#import button")
        saved()
        hit('a[href="#home"]')
        click("draft:LBP-20")
        assert "Revised close" in page.inner_text("#drawer")
        assert "14" not in page.input_value("#message")
        click("close")
        reset()
        hit('a[href="#home"]')
        click("cash")
        page.select_option("[name=driver]", "LBP-21")
        page.fill("[name=ref]", "abc")
        page.fill("[name=amount]", "3000")
        hit("#cash button")
        page.wait_for_selector("dialog[open]", state="hidden")
        assert page.evaluate("R.drivers['LBP-21'].balance") == 0
        hit('a[href="#payments"]')
        click("pay:CASH-ABC")
        page.fill("#void input", "test undo")
        hit("#void button")
        page.wait_for_selector("dialog[open]", state="hidden")
        page.goto(base + "/sim")
        hit("#simulate button")
        expect("#outcome .green")
        click("retry")
        expect("#outcome .amber")
        click("refund")
        expect("#outcome .green")
        assert page.evaluate("R.drivers['LBP-11'].balance") == 66000
        page.goto(base + "/?demo")
        expect("h1")
        assert page.evaluate("R.events.length") == 2
        click("summary")
        expect("#report .testmark")
        capture("test.pdf")
        click("close")
        click("lang:0")
        click("summary")
        assert "PAIEMENTS SIMULÉS INCLUS" in page.inner_text("#report .testmark")
        # Stress the repeating table header without changing any underlying data.
        page.locator("#report tbody").evaluate(
            "(e) => e.innerHTML = e.innerHTML.repeat(3)"
        )
        capture("multi.pdf")
        click("close")
        click("lang:1")
        page.set_viewport_size({"width": 375, "height": 812})
        for p in ["home", "drivers", "payments", "review", "cars", "data"]:
            page.goto(base + "/#" + p)
            page.wait_for_timeout(220)
            if p == "home":
                capture("phone.png")
            assert page.evaluate("document.documentElement.scrollWidth") <= 375, p
        assert not errors, errors
        print("Browser OK")
        b.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
