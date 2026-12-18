"""Mobile receipt, hold, handover and sign-out checks on a disposable server."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
PORT = "8495"
BASE = f"http://127.0.0.1:{PORT}"


def management():
    # Keep all management requests outside the mobile browser.
    client = build_opener(ProxyHandler({}))
    headers = {"Origin": BASE, "Content-Type": "application/json", "X-Rive-Desk": "1"}

    def request(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        with client.open(Request(BASE + path, body, headers), timeout=5) as response:
            return json.load(response)

    return request


def exercise(browser, api):
    context = browser.new_context(
        viewport=dict(width=320, height=655),
        is_mobile=True,
        has_touch=True,
        locale="fr-FR",
    )
    errors = []
    page = context.new_page()
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(7000)

    def local_only(route):
        url = route.request.url
        if not url.startswith(BASE + "/") or url.startswith(BASE + "/api"):
            errors.append("Unexpected request " + url.split("?")[0])
            return route.abort()
        route.continue_()

    page.route("**/*", local_only)

    def fits():
        assert page.evaluate("""() => {
            const dialog = document.querySelector('dialog[open]');
            return document.documentElement.scrollWidth <= innerWidth &&
              (!dialog || dialog.scrollWidth <= dialog.clientWidth);
        }"""), "Horizontal overflow"
        assert not errors, errors

    def click(action, scope=""):
        page.locator(f'{scope} [data-action="{action}"]').tap()
        fits()

    def check(selector, *values):
        for value in values:
            expect(page.locator(selector)).to_contain_text(value)

    def sign_in(code, name, amount):
        with page.expect_response(BASE + "/driver/account") as response:
            page.tap(f'[data-driver="{code}"]')
        body = response.value.json()
        assert body["code"] == code
        assert "PRIVATE REVIEW" not in str(body)
        check("main h1", name)
        check(".hero .amount", amount + " FCFA")
        fits()

    def sign_out():
        click("profile")
        with page.expect_response(BASE + "/logout") as response:
            click("logout", "dialog")
        assert response.value.ok
        expect(page.locator("#findDriver")).to_be_visible()
        expect(page.locator(".hero")).to_have_count(0)
        expect(page.locator("dialog")).to_be_empty()
        page.reload()
        expect(page.locator("#findDriver")).to_be_visible()

    page.goto(BASE + "/driver?demo")
    check("#app", "Choisir un chauffeur")
    # A preexisting claim suspends payment in the simulator until reviewed.
    sign_in("LBP-05", "Ouattara", "68 000")
    check(".hero", "Solde en vérification")
    expect(page.locator('[data-action="simulate"]')).to_have_count(0)
    click("messages", ".notice")
    check("main .dim", "Paiement Wave signalé", "En attente de vérification")
    api(
        "/api?demo",
        dict(
            op="review",
            rev=api("/rev?demo"),
            key="claim05",
            claim="reject",
            note="PRIVATE REVIEW · no supporting receipt",
        ),
    )
    click("profile")
    click("refresh", "dialog")
    check("main .dim", "Paiement non confirmé")
    expect(page.locator("body")).not_to_contain_text("PRIVATE REVIEW")
    click("home", "nav")
    check(".hero", "Reste à payer", "68 000 FCFA")
    expect(page.locator('[data-action="simulate"]')).to_be_visible()
    # Reset invalidates the session. No previous account detail should linger.
    click("profile")
    api("/api?demo", dict(op="reset", rev=api("/rev?demo")))
    click("refresh", "dialog")
    check(".gate", "Session terminée")
    expect(page.locator(".hero")).to_have_count(0)
    expect(page.locator("dialog")).to_be_empty()

    sign_in("LBP-02", "Bamba", "13 000")
    click("ledger", "nav")
    correction = '[data-action="receipt:WA-11"]'
    expect(page.locator("main " + correction)).to_have_count(1)
    check("main " + correction, "Corrigé", "20 000 FCFA")
    click("receipt:WA-11", "main")
    check("dialog", "Reçu corrigé", "WA-11")
    for day, amount in (("09", "11 000"), ("10", "9 000")):
        action = "day:2027-02-" + day
        check(f'dialog [data-action="{action}"]', amount + " FCFA")
        click(action, "dialog")
        check("dialog", str(int(day)) + " février 2027")
        check("dialog " + correction, "WA-11", amount + " FCFA")
        click("receipt:WA-11", "dialog")
    click("close", "dialog")
    click("home", "nav")
    click("unpaid", "main")
    click("day:2027-02-19", "main")
    check("dialog", "partiellement réglée", "2 000 FCFA")
    click("close", "dialog")
    sign_out()

    sign_in("LBP-07", "Kouadio", "30 000")
    check(".hero", "Avoir disponible")
    check("main", "Aucun paiement à faire")
    expect(page.locator('[data-action="simulate"]')).to_have_count(0)
    click("balance", ".hero")
    check("main", "Avoir initial", "12 000 FCFA", "30 000 FCFA")
    click("days", "main .dim")
    click("day:2027-02-01", "main")
    check("dialog", "Avoir initial", "12 000 FCFA", "2 000 FCFA")
    click("close", "dialog")
    click("ledger", "nav")
    click("payments", ".tabs")
    click("receipt:T_QFZT98RL4O5MGL", "main")
    check("dialog", "Avoir disponible", "15 000 FCFA")
    click("close", "dialog")
    sign_out()

    sign_in("LBP-09", "Koffi", "85 000")
    check("main", "Contrat terminé le 10 février 2027", "7,73")
    click("vehicle", "nav")
    check("main", "Ancien véhicule", "V-09", "Conditions en attente")
    expect(page.locator("body")).not_to_contain_text("Ehui")
    sign_out()

    page.set_viewport_size(dict(width=390, height=780))
    click("lang", ".gate")
    sign_in("LBP-12", "Sanogo", "0")
    click("ledger", "nav")
    click("receipt:T_GAUEXFMOYWTX80", "main")
    check("dialog", "Refund", "-14,000 FCFA", "Original receipt")
    click("receipt:T_49IIOJ767BH9VI", "dialog")
    check("dialog", "Refunded", "14,000 FCFA")
    click("receipt:T_GAUEXFMOYWTX80", "dialog")
    check("dialog", "Original receipt")
    click("close", "dialog")
    sign_out()

    sign_in("LBP-21", "Ehui", "3,000")
    click("vehicle", "nav")
    check("main", "My vehicle", "V-09", "Terms pending")
    expect(page.locator("body")).not_to_contain_text("Koffi")
    click("home", "nav")
    click("balance", ".hero")
    check("main", "85,000 FCFA", "88,000 FCFA", "100,000 FCFA")
    click("deposits", "main")
    expect(page.locator('main [data-action^="receipt:"]')).to_have_count(1)
    click("receipt:T_TLBJDQ1LU1VESJ", "main")
    check("dialog", "100,000 FCFA", "Deposit kept separate")
    expect(page.locator('dialog [data-action^="day:"]')).to_have_count(0)
    click("close", "dialog")
    sign_out()
    # All drivers are available straight from the regular workspace as well.
    page.goto(BASE + "/driver")
    expect(page.locator("[data-driver]")).to_have_count(22)
    page.fill("#findDriver", "kone")
    expect(page.locator("[data-driver]")).to_have_count(1)
    check("#drivers", "Koné Adama")
    page.fill("#findDriver", "lbp 09")
    expect(page.locator("[data-driver]")).to_have_count(1)
    check("#drivers", "Koffi Arsène")
    page.fill("#findDriver", "")
    for number in range(1, 23):
        code = f"LBP-{number:02}"
        page.tap(f'[data-driver="{code}"]')
        page.wait_for_selector("nav")
        assert page.evaluate("account.code") == code and not page.evaluate("account.demo")
        click("profile")
        click("logout", "dialog")
    expect(page.locator("[data-driver]")).to_have_count(22)
    assert not errors, errors
    assert api("/rev") == 0
    context.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
        server = subprocess.Popen(
            [sys.executable, "run.py"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            text=True,
            stderr=subprocess.DEVNULL,
            env=dict(os.environ, PORT=PORT, RIVE_HOME=home),
        )
        try:
            assert server.stdout.readline().strip() == "Rive · " + BASE
            api = management()
            browser = pw.chromium.launch(channel="chrome")
            try:
                exercise(browser, api)
            finally:
                browser.close()
            print("All 22 driver selections, switching, six detailed statements, review and session reset passed")
        finally:
            server.terminate()
            server.wait(timeout=5)
