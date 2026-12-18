"""Real browser, isolated desk, controlled model replies and live record links."""

import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from assistant_timing import Quiet, assistant, run
from playwright.sync_api import expect, sync_playwright


def exercise(page, model, started, release):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6000)
    page.goto(f"http://127.0.0.1:{run.PORT}/")
    page.click('[data-act="lang:1"]')
    page.click('[data-act="assist"]')

    def ask(question):
        if page.locator("#ask [name=continue]").count():
            page.uncheck("#ask [name=continue]")
        page.fill("#ask textarea", question)
        page.click("#ask [type=submit]")

    def fit():
        for width in (320, 390, 1080):
            page.set_viewport_size({"width": width, "height": 950})
            assert page.locator("#drawer").evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"
            )
            assert page.locator(".aiChart").evaluate_all(
                "figures => figures.every(el => el.scrollWidth <= el.clientWidth + 1)"
            )

    def capture(name):
        if output := os.environ.get("RIVE_TEST_OUTPUT"):
            page.locator("#answer > .aiQuestion").last.evaluate(
                "el => el.scrollIntoView({block:'start'})"
            )
            page.locator("#drawer").screenshot(path=str(Path(output) / (name + ".png")))

    page.locator(".aiExamples summary").click()
    expect(page.locator(".aiExamples button")).to_have_count(5)
    page.locator(".aiExamples button").first.click()
    expect(page.locator("#ask textarea")).to_have_value(
        "Last week, chart the top five earners and show daily fleet trips."
    )
    expect(page.locator("#answer")).to_be_empty()
    model.assert_not_called()
    ask("LB-9?")
    assert started.wait(5)
    expect(page.locator("#answer .thinking")).to_be_visible()
    expect(page.locator("#answer .aiReply, #answer .aiSnapshot")).to_have_count(0)
    expect(page.locator("#answer")).not_to_contain_text("FCFA")
    release.set()
    expect(page.locator("#answer")).to_contain_text("What would you like")
    expect(page.locator("#answer")).not_to_contain_text("FCFA")
    if page.locator(".aiMany summary").count():
        page.locator(".aiMany summary").first.click()
    expect(page.locator(".aiTrail [data-act='chat:LBP-09']")).to_be_visible()
    expect(page.locator(".aiTrail [data-act='history:LBP-09']")).to_be_visible()
    expect(page.locator(".aiTrail [data-act='aiTrips:LBP-09']")).to_be_visible()
    fit()
    capture("choice")
    page.locator(".aiTrail [data-act='chat:LBP-09']").click()
    expect(page.locator(".aiBack")).to_be_visible()
    page.locator(".aiBack").click()
    assert model.call_count == 1
    started.clear()
    release.clear()
    ask("When did LBP-09 last message me and when did he pay? What was the gap?")
    assert started.wait(5)
    expect(page.locator(".thinking")).to_be_visible()
    expect(page.locator(".aiSnapshot")).to_have_count(0)
    expect(page.locator("#answer")).not_to_contain_text("85,000")
    release.set()
    expect(page.locator("#answer")).to_contain_text("18:43:57 GMT")
    expect(page.locator("#answer")).to_contain_text("unknown")
    ask("Last week, chart the top five earners and show daily fleet trips.")
    expect(page.locator("#answer > .aiReply .aiChart")).to_have_count(2)
    expect(page.locator(".aiChart").first.locator(".aiBar")).to_have_count(5)
    expect(page.locator(".aiChart").last.locator(".aiBar")).to_have_count(7)
    expect(page.locator(".aiBar").first).to_contain_text("322,600 FCFA")
    fit()
    capture("charts")
    page.locator(".aiBar[data-act='day:2027-02-15']").click()
    expect(page.locator(".aiBack")).to_be_visible()
    page.locator(".aiBack").click()
    expect(page.locator(".aiChart")).to_have_count(2)
    page.locator(".aiBar[data-act='driver:LBP-05']").click()
    expect(page.locator("#drawer")).to_contain_text("LBP-05")
    assert model.call_count == 3
    assert not errors, errors


def main():
    started, release = threading.Event(), threading.Event()

    def analyze(data, tokens, **settings):
        if data["question"] == "LBP-09?":
            assert data["focusedTask"] == "topicUnknown"
            assert "onDemand" not in data and "access" not in settings
        else:
            assert "onDemand" in data
        assert "ledger" not in data and "directEvidence" not in data
        started.set()
        assert release.wait(14)
        if data["question"] == "LBP-09?":
            answer = (
                "What would you like to review for LBP-09? "
                "Chat [chat-LBP-09], payments [history-LBP-09] or trips [trips-LBP-09]?"
            )
        elif "timeline" in data:
            answer = (
                "The gap is unknown because the account has no incoming private messages [chat-LBP-09]."
                "\n\n{{report.lastgap}}"
            )
        else:
            answer = (
                "LBP-05 led the fleet in recorded gross fares [trips-LBP-05]."
                "\n\n{{report.rankfares}}\n\n{{report.dailytrips}}"
            )
        return {
            "answer": answer,
            "links": [],
            "model": settings["model"],
            "reasoning": settings["reasoning"],
        }

    with (
        tempfile.TemporaryDirectory() as home,
        sync_playwright() as pw,
        patch.object(assistant, "generate", side_effect=analyze) as model,
        patch.object(run, "HOME", Path(home)),
        run.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server,
    ):
        run.PORT = server.server_port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel="chrome")
        try:
            exercise(browser.new_page(), model, started, release)
            assert not list(run.HOME.iterdir())
            print("Choice, chat, timeline, charts, sources and narrow layouts passed.")
        finally:
            release.set()
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
