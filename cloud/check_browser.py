"""Run against a fresh browser profile and fictional sample. No paid questions."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def check(origin="http://127.0.0.1:8787"):
    errors = []

    def capture(page, name):
        if dest := os.environ.get("RIVE_TEST_OUTPUT"):
            page.screenshot(path=Path(dest) / (name + ".png"))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not page.locator("input[type=password]").count()

    def open_page(width):
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.set_default_timeout(18000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("**/assistant", lambda route: route.abort())
        return page

    def wait_for(page, predicate):
        # Playwright's wait_for_function uses eval, blocked by the site's CSP.
        for _ in range(100):
            if page.evaluate(predicate):
                return
            page.wait_for_timeout(150)
        raise AssertionError((predicate, errors))

    def switch_link(page, path):
        bar = page.locator(".demoBar")
        link = bar.locator("a.demoSwitch")
        link.wait_for(state="visible")
        assert bar.locator("a, button").count() == 1
        english = page.locator("html").get_attribute("lang") == "en"
        if path.startswith("/driver"):
            label = "Driver app" if english else "Chauffeurs"
        else:
            label = "Dashboard" if english else "Tableau de bord"
        assert bar.inner_text().strip() == label
        url = link.get_attribute("href")
        assert url.split("#")[0] == origin + path
        assert re.fullmatch(r"join=[a-f0-9]{32}", urlsplit(url).fragment)
        return url

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        desk, phone, other = open_page(1366), open_page(390), open_page(320)
        desk.goto(origin + "/#ask")
        desk.wait_for_selector("#cloudEstimate:not(:empty)")
        estimate = desk.inner_text("#cloudEstimate")
        assert "$1.00" in estimate and "$4.00" in estimate
        capture(desk, "ask-fr")
        desk.click('[data-act="close"]')
        original = switch_link(desk, "/driver")
        desk.click('[data-act="lang:1"]')
        desk.click('[data-act="assist"]')
        desk.wait_for_selector("#cloudEstimate:not(:empty)")
        assert "$1.00" in desk.inner_text("#cloudEstimate")
        capture(desk, "ask-en")
        desk.fill("#ask textarea", "How much does LBP-09 owe?")
        desk.click(".aiAccess > summary")
        with desk.expect_response("**/assistant/preview") as preview:
            desk.click("[data-act=previewAI]")
        assert preview.value.json()["payload"]["focusedTask"] == "currentBalance"
        desk.click('[data-act="close"]')
        capture(desk, "dashboard")
        assert switch_link(desk, "/driver") == original

        phone.goto(origin + "/driver")
        phone.wait_for_selector("[data-driver]")
        assert phone.locator("[data-driver]").count() == 22
        capture(phone, "picker")
        own = switch_link(phone, "/")
        assert urlsplit(own).fragment != urlsplit(original).fragment
        other.goto(origin + "/?demo")
        other.wait_for_selector(".demoSwitch")
        isolated = switch_link(other, "/driver")
        capture(other, "small")
        desk.goto(origin + "/?demo")
        desk.wait_for_selector(".demoSwitch")
        driver_link = switch_link(desk, "/driver")
        assert isolated != driver_link and driver_link == original
        assert urlsplit(driver_link).fragment == urlsplit(original).fragment
        assert not desk.locator(".testbar").count()
        for code in ("LBP-09", "LBP-11"):
            desk.locator(f'[data-act="driver:{code}"]').first.click()
            assert not desk.locator('#drawer [data-act^="access:"], #drawer a[href^="/driver"]').count()
            reminder = desk.locator(f'#drawer [data-act="followUp:{code}"]')
            assert reminder.inner_text() == "Remind me later"
            capture(desk, "account-" + code)
            reminder.click()
            desk.wait_for_selector("#followUp")
            assert "Remind me later" in desk.inner_text("#drawer")
            desk.click('#drawer [data-act="close"]')
        phone.goto(driver_link)
        phone.click('[data-driver="LBP-11"]')
        phone.wait_for_selector("nav")
        assert phone.url == origin + "/driver"
        desk_link = switch_link(phone, "/")
        assert urlsplit(desk_link).fragment == urlsplit(driver_link).fragment
        capture(phone, "driver")
        assert phone.evaluate("account.balance === 66000")
        print("Dashboard, budgets, app links, driver picker and mobile layout passed.")

        phone.click('[data-action="simulate"]')
        phone.click("#simulate button")
        wait_for(phone, "account.balance === 55000")
        wait_for(desk, "R.rev === 1 && R.drivers['LBP-11'].balance === 55000")
        assert other.evaluate("request('/rev')") == 0
        assert desk.evaluate("request('/rev')") == 1
        assert (
            desk.evaluate("request('/simulate',{mode:'retry',rev:1})")["result"]
            == "duplicate"
        )
        assert (
            desk.evaluate("request('/simulate',{mode:'refund',rev:1})")["result"]
            == "posted"
        )
        wait_for(phone, "account.balance === 66000")
        wait_for(desk, "R.rev === 2")
        phone.click('[data-action="profile"]')
        phone.click('[data-action="logout"]')
        # Let the driver's initial WebSocket refresh finish before resetting.
        # Otherwise a pending HTTP read can hide a broken disconnect handler.
        with phone.expect_response(
            lambda response: response.url == origin + "/driver/account"
            and "x-rive-poll" in response.request.headers
        ) as synced:
            phone.click('[data-driver="LBP-09"]')
        assert synced.value.ok
        phone.wait_for_selector("nav")
        assert phone.evaluate("account.code === 'LBP-09'")
        desk.evaluate("request('/api',{op:'reset',rev:2})")
        phone.wait_for_selector("[data-driver]")
        assert other.evaluate("request('/rev')") == 0
        # Joining a different room can be a fragment-only navigation.
        with other.expect_response("**/api"):
            other.goto(desk_link)
        other.wait_for_selector(".demoSwitch")
        assert switch_link(other, "/driver") == driver_link
        assert other.evaluate("R.rev") == 3
        assert not errors, errors
        print(
            "Live payment, duplicate, refund, isolation, driver switch and reset passed."
        )
        browser.close()


if __name__ == "__main__":
    check()
