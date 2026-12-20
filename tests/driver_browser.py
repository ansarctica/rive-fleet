"""Run the two interfaces against one isolated server. No external services."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8493"


def exercise(browser):
    errors = []
    manager = browser.new_page(viewport={"width": 1280, "height": 850})
    manager.set_default_timeout(5000)
    manager.on("pageerror", lambda error: errors.append(str(error)))
    manager.goto(BASE)
    manager.wait_for_selector("nav")

    def manage(act):
        manager.locator(f'[data-act="{act}"]').first.click()

    def snap(name, page):
        if os.environ.get("RIVE_TEST_OUTPUT"):
            page.screenshot(
                path=Path(os.environ["RIVE_TEST_OUTPUT"]) / (name + ".png"),
                full_page=True,
            )

    manage("driver:LBP-11")
    assert not manager.locator('#drawer [data-act^="access:"], #drawer a[href^="/driver"]').count()
    assert manager.inner_text('[data-act="followUp:LBP-11"]') == "Me le rappeler plus tard"
    manage("car:V-11")
    manage("ownership:LBP-11")
    manager.fill("#ownership [name=target]", "1000000")
    manager.fill("#ownership [name=share]", "25")
    manager.click("#ownership [type=submit]")
    manager.wait_for_selector("#drawer details")
    assert manager.evaluate("R.ownership['LBP-11'].accumulated") == 33000
    manage("close")
    with manager.context.expect_page() as opened:
        manager.click('header a[href="/driver"]')
    phone = opened.value
    phone.set_viewport_size(dict(width=390, height=844))
    phone.on("pageerror", lambda error: errors.append(str(error)))
    phone.set_default_timeout(5000)
    phone.click('[data-driver="LBP-11"]')
    phone.wait_for_selector("nav")
    assert phone.evaluate("!window.opener")

    def act(action):
        phone.locator(f'[data-action="{action}"]').first.click()

    def balance(value):
        phone.wait_for_function("v => account && account.balance === v", arg=value)

    def size():
        assert phone.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
          [...document.querySelectorAll('dialog[open],main,nav')].every(x=>x.scrollWidth <= x.clientWidth+1)"""), (
            phone.viewport_size,
            phone.inner_text("body")[:120],
        )

    assert phone.evaluate("account.code === 'LBP-11'")
    balance(66000)
    assert "LBP-09" not in phone.evaluate("JSON.stringify(account)")
    snap("driver-home", phone)
    for lang in ("fr", "en"):
        if lang == "en":
            act("profile")
            act("lang")
            act("close")
        for width in (320, 375, 390, 540, 1024):
            phone.set_viewport_size(dict(width=width, height=812))
            for view in (
                "home",
                "balance",
                "unpaid",
                "payments",
                "vehicle",
                "messages",
            ):
                act(view)
                size()
                if width == 320 and lang == "fr":
                    snap("driver-" + view + "-small", phone)
            act("claim")
            size()
            act("close")
    phone.set_viewport_size(dict(width=390, height=844))
    act("home")
    act("unpaid")
    act("day:2027-02-15")
    assert "11,000 FCFA" in phone.inner_text("dialog")
    act("close")
    act("home")
    act("simulate")
    assert phone.input_value("#simulate input") == "11000"
    phone.click("#simulate button")
    balance(55000)
    assert phone.evaluate("account.ownership.accumulated") == 35750
    sim_id = phone.evaluate("account.payments[0].id")
    act("receipt:" + sim_id)
    assert "15 February" in phone.inner_text("dialog")
    act("close")
    act("vehicle")
    snap("driver-vehicle", phone)

    def sync_manager():
        manager.bring_to_front()
        manager.reload()
        manager.wait_for_selector("nav")
        if manager.locator("dialog[open]").count():
            manage("close")

    sync_manager()
    assert manager.evaluate("R.drivers['LBP-11'].balance") == 55000
    manage("draft:LBP-11")
    manager.click("#notification [type=submit]")
    manager.wait_for_selector(".bubble.out")
    manage("close")
    phone.bring_to_front()
    act("profile")
    act("refresh")
    phone.wait_for_function("() => account.messages.length===1")
    act("messages")
    assert "55" in phone.inner_text(".message")
    act("claim")
    phone.fill("#compose [name=amount]", "11000")
    phone.fill("#compose [name=date]", "2027-02-22")
    phone.fill("#compose [name=text]", sim_id)
    phone.click("#compose button")
    phone.wait_for_function("() => account.hold")
    balance(55000)
    snap("driver-messages", phone)
    act("home")
    assert not phone.locator('[data-action="simulate"]').count()
    sync_manager()
    assert not manager.evaluate("R.contact['LBP-11'].ready")
    manage("driver:LBP-11")
    manage("chat:LBP-11")
    assert manager.locator("#reply textarea").is_editable() is False
    manager.click("#reply button")
    manager.wait_for_selector(".bubble:nth-child(3)")
    manager.click(".bubble .link")
    manager.select_option("#review [name=claim]", sim_id)
    manager.fill("#review [name=note]", "PRIVATE VALIDATION")
    manager.click("#review [type=submit]")
    manager.wait_for_selector("dialog[open]", state="hidden")
    phone.bring_to_front()
    act("profile")
    act("refresh")
    phone.wait_for_function("() => account.messages.length===3 && !account.hold")
    act("messages")
    assert "Receipt matched" in phone.inner_text("main")
    assert "PRIVATE VALIDATION" not in phone.evaluate("JSON.stringify(account)")
    balance(55000)
    # Lost connection: keep the draft and retry once, without posting twice.
    act("message")
    phone.fill("textarea", "Merci <em>test</em>")
    phone.context.set_offline(True)
    phone.click("#compose button")
    phone.wait_for_selector("#compose .error:not(:empty)")
    phone.context.set_offline(False)
    phone.click("#compose button")
    phone.wait_for_function("() => account.messages.length===4")
    assert not phone.locator(".message em").count()
    # Reject stale submissions without destroying the driver's draft.
    act("dispute")
    phone.fill("textarea", "Je conteste cette journée")
    sync_manager()
    manage("draft:LBP-11")
    manager.fill("#message", "Merci pour les précisions.")
    manager.click("#notification [type=submit]")
    manager.wait_for_selector(".bubble:nth-child(5)")
    phone.bring_to_front()
    phone.click("#compose button")
    phone.wait_for_function("() => account.messages.length===5")
    assert phone.input_value("#compose textarea") == "Je conteste cette journée"
    phone.click("#compose button")
    phone.wait_for_function("() => account.hold && account.messages.length===6")
    act("profile")
    act("logout")
    phone.wait_for_selector("#findDriver")
    assert not phone.evaluate("sessionStorage.getItem('rive.driver')")
    sync_manager()
    manager.goto(BASE)
    manager.wait_for_selector("nav")
    assert manager.evaluate(
        "R.rev>0 && R.ownership['LBP-11'] && R.drivers['LBP-11'].balance===55000"
    )
    # The office can start a conversation and see the reply in the open thread.
    manager.locator('nav a[href="#messages"]').click()
    manager.click(".directory summary")
    manage("chat:LBP-01")
    manager.fill("#reply textarea", "Bonjour, le bureau ouvre à huit heures.")
    manager.click("#reply button")
    manager.wait_for_selector(".bubble.out")
    phone.click('[data-driver="LBP-01"]')
    act("messages")
    assert "huit heures" in phone.inner_text(".message")
    act("message")
    phone.fill("textarea", "Merci pour cette information.")
    phone.click("#compose button")
    phone.wait_for_function("() => account.messages.length === 2")
    manager.bring_to_front()
    manager.wait_for_selector(".bubble:nth-child(2)", timeout=10000)
    assert "Merci pour cette information" in manager.inner_text(".bubble:last-child")
    assert manager.inner_text('nav a[href="#messages"] b') == "2"
    assert manager.evaluate("R.drivers['LBP-01'].balance === 0")
    assert not errors, errors


with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
    server = subprocess.Popen(
        [sys.executable, "run.py"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=dict(os.environ, PORT="8493", RIVE_HOME=home),
    )
    try:
        assert server.stdout.readline().strip() == "Rive · " + BASE
        browser = pw.chromium.launch(channel="chrome")
        exercise(browser)
        browser.close()
        print("Driver and manager workflow passed · FR + EN · 320 to 1024px")
    finally:
        server.terminate()
        server.wait(timeout=5)
