"""Verify assistant citations down to service rows on a fresh, isolated desk."""

import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from assistant_timing import Quiet, assistant, run
from playwright.sync_api import expect, sync_playwright


def reply(prompt, tokens, **settings):
    # Exercise both the alias and direct bindings through the real renderer.
    return {
        "answer": (
            "Sunday exemptions total {{view-overview.chargesByReason.sunday.exemptAtDayRate}} FCFA. "
            "The disputed charges still have {{reason-disputed.unpaid}} FCFA outstanding. "
            "The fleet recorded {{day-2027-02-14.trips}} trips on {{day-2027-02-14.day}}. "
            "At cutoff the net was {{day-2027-02-22.netReceived}} FCFA."
        ),
        "links": [
            "reason-garage",
            "reason-company",
            "reason-fault",
            "reason-partial",
            "reason-daily",
        ],
        "model": settings["model"],
        "reasoning": settings["reasoning"],
    }


def values(page, selector):
    return [
        text.replace(",", "").replace("\xa0", "").replace(" FCFA", "")
        for text in page.locator(selector + " .listrow b").all_inner_texts()
    ]


def exercise(page, en):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(f"http://127.0.0.1:{run.PORT}/")
    page.click(f'[data-act="lang:{int(en)}"]')
    page.click('[data-act="assist"]')
    page.fill("#ask textarea", "Show me the underlying days.")
    page.click("#ask [type=submit]")
    page.locator("#answer .sources summary").click()
    assert page.evaluate("""() => ["opening", "invalid", "sunday:reset"].every(key =>
        !assistantLink("reason", key))""")
    # The source sample contains missing rows but no measured zero. Verify
    # a separate rendering fixture retains an observed zero as a number.
    assert page.evaluate("""() => serviceDayButton({
        code: 'D1', date:'2027-02-14', reason:'sunday', rate:11000, due:0,
        left:0, trips:0, gross:0, vehicle:'V-01'
    }).includes('0 ' + t('courses','trips'))""")

    def open_link(action):
        page.locator(f'#answer .sources [data-act="{action}"]').click()
        expect(page.locator(".aiBack")).to_be_visible()
        expect(page.locator("#drawer form")).to_have_count(0)

    def width():
        assert page.evaluate("""() => [...document.querySelectorAll(
            '#drawer, .dayActivity, .dayTotals, .serviceDays, .serviceDays .item'
        )].every(el => el.scrollWidth <= el.clientWidth + 1)""")

    def capture(name):
        if folder := os.getenv("RIVE_TEST_OUTPUT"):
            suffix = "-en" if en else "-fr"
            page.locator("#drawer").screenshot(
                path=str(Path(folder) / (name + suffix + ".png"))
            )

    def expand(count):
        buttons = page.locator(".serviceDays .item")
        expect(buttons).to_have_count(0)
        page.locator(".serviceDays summary").click()
        expect(buttons).to_have_count(count)
        assert (
            len(set(buttons.evaluate_all("els => els.map(el => el.dataset.act)")))
            == count
        )
        width()

    open_link("day:2027-02-14")
    assert values(page, ".dayTotals") == ["0", "0"]
    assert values(page, ".dayActivity") == ["5 / 21", "77", "173900"]
    assert ("unknown" if en else "inconnue") in page.locator(
        ".dayActivity"
    ).inner_text()
    expand(21)
    expect(page.locator(".serviceDays .item").first).to_have_attribute(
        "data-act", "aiCharge:LBP-07|2027-02-14"
    )
    capture("day")
    page.locator('[data-act="aiCharge:LBP-07|2027-02-14"]').click()
    expect(page.locator("#drawer")).to_contain_text("LBP-07")
    assert "34300" in values(page, "#drawer")
    page.locator(".aiBack").click()

    open_link("day:2027-02-22")
    assert values(page, ".dayTotals")[-1] == "14000"
    expect(page.locator(".dayActivity, .serviceDays")).to_have_count(0)
    expect(page.locator('[data-act="pay:T_IMF4NLUSAET5VZ"]')).to_be_visible()
    width()
    page.locator(".aiBack").click()

    for key, totals, activity in (
        ("sunday", [62, 709000, 0, 0], ["19 / 62", "299", "684600"]),
        ("garage", [3, 33000, 0, 0], ["0 / 3"]),
        ("company", [2, 22000, 0, 0], ["0 / 2"]),
        ("fault", [3, 0, 33000, 11000], ["0 / 3"]),
        ("partial", [1, 0, 11000, 0], ["1 / 1", "9", "19800"]),
        ("daily", [359, 0, 4111000, 288000], ["353 / 359", "5339", "12290700"]),
        ("disputed", [3, 0, 33000, 22000], ["3 / 3", "32", "71600"]),
    ):
        open_link("aiReason:" + key)
        assert values(page, ".dayTotals") == list(map(str, totals)), key
        assert values(page, ".dayActivity") == activity, key
        expand(totals[0])
        if key == "disputed":
            capture("dispute")
            page.locator('[data-act="aiCharge:LBP-18|2027-02-18"]').click()
            expect(page.locator("#drawer")).to_contain_text("LBP-18")
            assert values(page, "#drawer")[-3::2] == ["10", "21900"]
        page.locator(".aiBack").click()
    assert not errors, errors


def main():
    with (
        tempfile.TemporaryDirectory() as home,
        sync_playwright() as pw,
        patch.object(assistant, "generate", side_effect=reply) as model,
        patch.object(run, "HOME", Path(home)),
        run.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server,
    ):
        run.PORT = server.server_port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel="chrome")
        try:
            for en, width in ((False, 320), (True, 1220)):
                exercise(browser.new_page(viewport={"width": width, "height": 840}), en)
            assert model.call_count == 2
            assert not list(run.HOME.iterdir())
            print("Day and category evidence passed in French and English.")
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
