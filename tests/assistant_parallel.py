"""Check three concurrent, independent AI answers through the actual desk API.

By default no network calls are allowed. RIVE_LIVE_API=1 sends three
questions on a clean fictional workspace and logs only timings and attempt counts.
"""

import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from assistant_timing import LIVE, Quiet, assistant, run, simulated_reply
from playwright.sync_api import sync_playwright

QUESTIONS = (
    "compare koni and ibrahim",
    "compare Kra and Ehui",
    "who are our top 5 earners?",
)


def exercise(page):
    page.set_default_timeout(6000)
    page.goto(f"http://127.0.0.1:{run.PORT}/")
    page.click('[data-act="lang:1"]')
    page.click('[data-act="assist"]')
    page.evaluate("document.fonts.ready")
    # The questions all start before the first model answer is released.
    page.evaluate("""() => {
        window.samples = [];
        function tick() {
            const turns = aiThreads.get("").turns;
            const now = performance.now();
            turns.forEach((turn, i) => {
                const sample = window.samples[i];
                if (turn.pending) sample.pending ??= now - sample.started;
                if (turn.ledger || (turn.pending && turn.answer)) sample.premature = true;
                if (!turn.pending) sample.analysis ??= now - sample.started;
            });
            if (turns.length < 3 || turns.some(t => t.pending)) requestAnimationFrame(tick);
        }
        requestAnimationFrame(tick);
    }""")
    for index, question in enumerate(QUESTIONS, 1):
        page.fill("#ask textarea", question)
        page.evaluate("""() => {
            window.samples.push({started: performance.now()});
            document.querySelector('#ask').requestSubmit();
        }""")
        page.wait_for_function("i => window.samples[i-1].pending != null", arg=index)
        assert page.locator("#ask [type=submit]").is_enabled()
        assert not page.locator("#answer .aiLedger, #answer .aiSnapshot").count()
        if not LIVE:
            assert page.locator("#answer > .thinking").count() == index
            assert not page.locator("#answer .aiReply").count()
    page.wait_for_function(
        "() => window.samples.every(s => s.analysis)", timeout=500000 if LIVE else 10000
    )
    turns = page.evaluate('aiThreads.get("").turns')
    assert [t["question"] for t in turns] == list(QUESTIONS)
    for i, (sample, turn) in enumerate(zip(page.evaluate("window.samples"), turns), 1):
        print(
            i,
            "pending ms",
            round(sample["pending"], 1),
            "analysis ms",
            round(sample["analysis"], 1),
            turn.get("model"),
            turn.get("error"),
            flush=True,
        )
        assert not sample.get("premature")
        assert turn["model"] in assistant.MODELS and turn["links"]
        assert not {"ledger", "directEvidence", "parallel", "analysisError"}.intersection(turn)
        assert sample["pending"] < sample["analysis"]
    assert page.locator("#answer > .aiReply").count() == 3
    assert page.locator("#answer > .sources").count() == 3
    if not LIVE:
        panels = page.locator("#answer > .aiReply")
        assert "Koné Adama" in panels.nth(0).inner_text()
        assert "Ehui Patrick" in panels.nth(1).inner_text()
        assert "678,500" in panels.nth(2).inner_text()
        assert "Plate match under review" in panels.nth(2).inner_text()
    if folder := os.environ.get("RIVE_TEST_OUTPUT"):
        for i in range(3):
            page.locator("#answer > .aiQuestion").nth(i).evaluate(
                "el=>el.scrollIntoView({block:'start'})"
            )
            page.locator("#drawer").screenshot(
                path=str(Path(folder) / f"overlap-{i}.png")
            )


def main():
    barrier = threading.Barrier(3, timeout=8)
    original = assistant.generate

    def analyze(data, tokens, **settings):
        assert not {"ledger", "history", "directEvidence"}.intersection(data)
        assert "onDemand" in data
        if LIVE:
            return original(data, tokens, **settings)
        barrier.wait()
        # Finish in reverse order.
        focus = data["close"]["focus"]
        if "LBP-11" in focus:
            time.sleep(0.6)
        elif "LBP-18" in focus:
            time.sleep(0.4)
        else:
            time.sleep(0.2)
        return simulated_reply(data, tokens, **settings)

    with (
        tempfile.TemporaryDirectory() as home,
        sync_playwright() as pw,
        patch.object(assistant, "generate", side_effect=analyze) as model,
    ):
        run.HOME = Path(home)
        with run.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server:
            run.PORT = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(channel="chrome")
            try:
                exercise(browser.new_page(viewport={"width": 1160, "height": 1060}))
                print("model attempts", model.call_count)
                assert not list(run.HOME.iterdir())
                if not LIVE:
                    assert model.call_count == 3
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    main()
