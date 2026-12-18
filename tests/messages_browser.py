"""Local-only conversation workflow. Set RIVE_LIVE_API=1 to ask about one fictional claim."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8487"


def exercise(page, backup, offline=False):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)

    def click(key):
        page.locator('[data-act="' + key + '"]').first.click()

    def submit(name):
        page.locator("#" + name + " [type=submit]").click()

    def inbox():
        page.locator('nav a[href="#messages"]').click()
        page.wait_for_selector("#search")
        expect(page.locator("#managerLogin")).to_have_count(0)

    def check_widths():
        for width in (320, 390, 768, 1021, 1024, 1111, 1191, 1280):
            page.set_viewport_size(dict(width=width, height=800))
            assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
                [...document.querySelectorAll('.mast, #results, #results button[data-act^="chat:"]')]
                  .every(node => node.scrollWidth <= node.clientWidth + 1)"""), width

    page.goto((ROOT / "Rive.html").as_uri() if offline else BASE)
    page.wait_for_selector("nav")
    expect(page.locator("#managerLogin")).to_have_count(0)
    click("lang:1")
    click("draft:LBP-09")
    page.fill("#message", "Bonjour. Test de notification.")
    submit("notification")
    page.locator(".bubble.out").wait_for()
    assert "notification" in page.inner_text(".bubble.out")
    expect(page.locator('#drawer [data-act^="incoming"]')).to_have_count(0)
    click("close")
    click("driver:LBP-09")
    click("statement:LBP-09")
    assert "Test de notification" in page.inner_text(".driverPhone")
    expect(page.locator('#drawer [data-act^="incoming"]')).to_have_count(0)
    click("close")
    if not offline:
        # Only the driver's own page can send a private payment report.
        phone = page.context.new_page()
        phone.on("pageerror", lambda e: errors.append(str(e)))
        phone.set_viewport_size(dict(width=390, height=844))
        phone.goto(BASE + "/driver#driver=LBP-09")
        phone.click('nav [data-action="messages"]')
        expect(phone.locator(".message")).to_contain_text("Test de notification")
        phone.click('[data-action="claim"]')
        phone.fill("#compose [name=amount]", "11000")
        phone.fill("#compose [name=date]", "2027-02-21")
        phone.fill("#compose [name=text]", "Reference Zee123")
        phone.click("#compose [type=submit]")
        expect(phone.locator(".message.mine")).to_contain_text("Zee123")
        phone.close()
        page.reload()

    # The standalone desk can review existing conversations restored from a
    # server backup, even though it has no separate driver app.
    page.locator('nav a[href="#data"]').click()
    if offline:
        click("restore")
        page.set_input_files("#restore input[type=file]", backup)
        submit("restore")
        page.check("#restore [name=confirmed]")
        submit("restore")
        page.wait_for_selector("#drawer[open]", state="hidden")
    else:
        with page.expect_download() as download:
            click("backup")
        download.value.save_as(backup)
    inbox()
    click("chat:LBP-09")
    page.locator(".bubble .link").wait_for()
    expect(page.locator('#drawer [data-act^="incoming"]')).to_have_count(0)
    expect(page.locator(".bubble:last-child")).to_contain_text("Zee123")
    assert page.evaluate("R.drivers['LBP-09'].balance===85000 && !R.contact['LBP-09'].ready")
    assert page.locator(".bubble").count() == 2
    if not offline:
        click("chatAsk:LBP-09")
        assert page.locator(".quotes input").count() == 2
        page.locator(".quotes input").first.check()
        page.locator(".aiAccess > summary").click()
        with page.expect_response("**/assistant/preview") as preview:
            click("previewAI")
        prepared = preview.value.json()
        assert "answer" not in prepared
        payload = prepared.get("access", prepared)["payload"]["close"]
        assert len(payload["accounts"]) == len(payload["whatsapp"]) == 1
        assert "Zee123" in payload["whatsapp"][0]["text"]
        expect(page.locator("#aiPreview")).to_contain_text("Nothing sent to OpenAI")
        page.locator("#aiPreview details").first.locator("summary").click()
        for width in (320, 390, 1280):
            page.set_viewport_size(dict(width=width, height=800))
            assert page.evaluate("""() => [...document.querySelectorAll('#drawer, #ask, #aiPreview')]
                .every(el => el.scrollWidth <= el.clientWidth + 1)"""), width
        page.locator(".quotes input").first.uncheck()
        expect(page.locator("#aiPreview")).to_be_empty()
        page.locator(".quotes input").first.check()
        live = os.getenv("RIVE_LIVE_API") == "1"
        if not live:
            page.route("**/assistant", lambda r: r.fulfill(
                json={"answer": "Check the receipt.", "rev": 2, "links": [],
                      "model": "gpt-6-luna",
                      "reasoning": "medium"}))
        with page.expect_response("**/assistant", timeout=250000) as answer:
            submit("ask")
        assert answer.value.ok, answer.value.text()
        data = answer.value.request.post_data_json
        assert data["driver"] == "LBP-09" and len(data["messages"]) == 1
        assert data["analyze"] and not data["includeText"]
        page.wait_for_selector("#answer .insight")
        print("OpenAI" if live else "Mock", page.inner_text("#answer"))
        assert page.inner_text("#chatCount") == "0"
    else:
        assert not page.locator('[data-act^="chatAsk"]').count()
    click("close")
    page.reload()
    inbox()
    pending = page.locator('nav a[href="#messages"] b')
    expect(pending).to_have_text("1")
    thread = page.locator('#results button[data-act="chat:LBP-09"]')
    expect(thread).to_contain_text("Koffi")
    expect(thread).to_contain_text("Zee123")
    for query, count in (("koffi", 1), ("no-such-thread", 0), ("zee123", 1), ("", 1)):
        page.fill("#search", query)
        expect(thread).to_have_count(count)
    click("filter:1")
    expect(thread).to_be_visible()
    check_widths()
    click("filter:2")
    expect(thread).to_be_visible()
    thread.click()
    expect(page.locator(".bubble")).to_have_count(2)
    expect(page.locator("#reply textarea")).not_to_be_editable()
    submit("reply")
    expect(page.locator(".bubble")).to_have_count(3)
    expect(page.locator(".bubble:last-child")).to_contain_text("Aucun règlement")
    click("close")

    # An acknowledgement ends the need to reply. The payment still needs proof.
    page.reload()
    page.wait_for_selector("#search")
    expect(page.locator("#managerLogin")).to_have_count(0)
    expect(pending).to_have_count(0)
    click("filter:1")
    expect(thread).to_have_count(0)
    click("filter:2")
    expect(thread).to_be_visible()
    assert page.evaluate("R.drivers['LBP-09'].balance===85000 && !R.contact['LBP-09'].ready")
    thread.click()
    expect(page.locator(".bubble")).to_have_count(3)
    expect(page.locator(".bubble .link")).to_contain_text("Review")
    click("draft:LBP-09")
    assert page.locator("#message").get_attribute("readonly") is not None
    submit("notification")
    page.wait_for_selector(".bubble:nth-child(4)")
    assert "Aucun règlement" in page.inner_text(".bubble:last-child")
    click("close")
    page.locator('nav a[href="#data"]').click()
    click("chat")
    assert "Zee123" not in page.inner_text("#conversation")
    page.fill("#chatFind", "WA-11")
    assert page.locator(".bubble").count() == 2
    click("pay:WA-11")
    assert "20,000" in page.inner_text("#drawer")
    click("close")
    click("chat")
    click("incoming:")
    page.select_option("#incoming select[name=driver]", "LBP-11")
    page.select_option("#incoming select[name=kind]", "cashCheck")
    page.fill("#incoming input[name=text]", "Reçu 9 000 <em>test</em>")
    submit("incoming")
    page.wait_for_selector(".bubble:nth-child(28)")
    assert not page.locator(".bubble em").count()
    assert page.evaluate("R.drivers['LBP-11'].balance===66000 && !R.contact['LBP-11'].ready")
    for width in (320, 390, 1280):
        page.set_viewport_size(dict(width=width, height=800))
        assert page.evaluate("document.querySelector('#drawer').scrollWidth <= innerWidth")
    page.locator(".bubble:last-child .link").click()
    assert "Check the till" in page.inner_text("#drawer")
    click("close")
    # An operations group cash report belongs in Review, outside private threads.
    inbox()
    expect(pending).to_have_count(0)
    page.fill("#search", "Reçu 9 000")
    expect(page.locator('#results button[data-act^="chat:LBP-"]')).to_have_count(0)
    page.fill("#search", "")
    click("filter:2")
    expect(thread).to_be_visible()
    expect(page.locator('#results button[data-act="chat:LBP-11"]')).to_have_count(0)
    thread.click()
    expect(page.locator(".bubble")).to_have_count(4)
    expect(page.locator("#conversation")).not_to_contain_text("Reçu 9 000")
    click("close")
    # A first office message does not require an existing chat or overdue balance.
    click("filter:0")
    page.fill("#search", "LBP-01")
    click("chat:LBP-01")
    expect(page.locator("#reply textarea")).to_be_editable()
    page.fill("#reply textarea", "Bonjour, le bureau ouvre à huit heures.")
    submit("reply")
    expect(page.locator(".bubble.out")).to_have_count(1)
    click("close")
    page.reload()
    expect(page.locator(".threadRow").first).to_contain_text("LBP-01")
    expect(page.locator(".threadRow").first).not_to_contain_text("Review")
    expect(pending).to_have_count(0)
    click("lang:0")
    check_widths()
    assert not errors, errors


with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
    server = subprocess.Popen(
        [sys.executable, "run.py"], cwd=ROOT, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True,
        env=dict(os.environ, PORT="8487", RIVE_HOME=home),
    )
    try:
        assert server.stdout.readline().strip() == "Rive · " + BASE
        browser = pw.chromium.launch(channel="chrome")
        backup = Path(home) / "conversation.json"
        exercise(browser.new_context().new_page(), backup)
        exercise(browser.new_context(offline=True).new_page(), backup, offline=True)
        browser.close()
        print("Server and offline chat checks passed")
    finally:
        server.terminate()
        server.wait(timeout=5)
