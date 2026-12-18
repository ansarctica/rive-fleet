"""Time the Ask Rive UI and verification pipeline with controlled model replies.

python3 tests/assistant_timing.py
RIVE_LIVE_API=1 python3 tests/assistant_timing.py

The second command adds one English and one French online investigation.
Mock timings measure the desk overhead only, excluding inference and network time.
Output contains timings and counts only. No saved ledger or saved browser profile.
"""

import os
import sys
import tempfile
import threading
from pathlib import Path
from statistics import median
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from app import assistant

LIVE = os.environ.get("RIVE_LIVE_API") == "1"
LOOKUPS = ("Quel est le solde de LBP-09 ?", "How much does LBP-09 owe?")
CALCULATIONS = (
    ("explain", "Explique le solde de LBP-09", "Explain LBP-09's balance", "charge"),
    (
        "projection",
        "Si LBP-11 verse 20 000 FCFA maintenant, combien lui restera-t-il à payer ?",
        "If LBP-11 paid 20,000 FCFA now, what would remain and which days would it cover?",
        "charge",
    ),
    ("typo", "Compare Koni et Ibrahim", "compare koni and ibrahim", "trips"),
    ("compare", "Kra vs Ehui", "compare Kra and Ehui", "issue"),
    ("rank", "Top cinq chauffeurs par recettes", "who are our top 5 earners?", "trips"),
    ("wallet", "Rapproche le portefeuille Wave", "Reconcile the Wave wallet", "view"),
    (
        "blocked",
        "Quelles relances sont suspendues ?",
        "Who is blocked today and why?",
        "issue",
    ),
)
QUESTIONS = (
    (
        "Combien doit LBP-09 et quel versement a couvert une partie du 2 février ? "
        "Distingue la part couverte et le reste dû. Montre le reçu et la journée."
    ),
    (
        "How much does LBP-09 still owe? Show what was covered and what remains due "
        "on the partially covered day and link the exact receipt."
    ),
)


class Quiet(run.Handler):
    def log_message(self, *args):
        pass


def simulated_reply(payload, tokens, **settings):
    """Model adapter fixture only. The real server checks each binding."""
    fr = payload["language"] == "fr"
    reports = payload.get("reports", {})
    assert "ledger" not in payload and "directEvidence" not in payload
    if "projection" in reports:
        answer = (
            "Simulation pour LBP-11 [LBP-11]."
            if fr else "Payment simulation for LBP-11 [LBP-11]."
        ) + " {{report.projection}}"
    elif "performance" in reports:
        answer = (
            "Les recettes brutes ne tiennent pas compte des dépenses [view-overview]."
            if fr else "Gross fares do not account for expenses [view-overview]."
        ) + "\n\n{{report.performance}}"
    elif "wallet" in reports:
        answer = (
            "Les frais sont déjà déduits des mouvements nets [view-data]."
            if fr else "The wallet’s net movement already includes fees [view-data]."
        ) + "\n\n{{report.wallet}}"
    elif "reminders" in reports:
        answer = (
            "Il reste des vérifications à effectuer [view-review]."
            if fr else "Open reviews need to be resolved first [view-review]."
        ) + "\n\n{{report.reminders}}"
    elif payload["question"] in LOOKUPS:
        answer = (
            "LBP-09 doit encore {{LBP-09.balance}} FCFA."
            if fr else "LBP-09 still owes {{LBP-09.balance}} FCFA."
        )
    else:
        answer = (
            "LBP-09 doit encore {{LBP-09.balance}} FCFA. Une journée partiellement "
            "couverte explique une partie de ce solde [charge-LBP-09-2027-02-02]."
            if fr else "LBP-09 still owes {{LBP-09.balance}} FCFA. Part of this "
            "balance comes from a partially funded day [charge-LBP-09-2027-02-02]."
        )
    return {"answer": answer, "links": [], "model": settings["model"], "reasoning": settings["reasoning"]}


def submit(page, question):
    page.fill("#ask textarea", question)
    # Measure in the browser. Sample the DOM on animation frames, excluding
    # Playwright's click scheduling and the time to fill or clear the form.
    times = page.evaluate("""() => new Promise(resolve => {
        const form = document.querySelector('#ask'), start = performance.now();
        const sample = {};
        form.requestSubmit();
        function frame() {
            const elapsed = performance.now() - start;
            if (document.querySelector('#answer .aiSnapshot, #answer .aiLedger')) {
                sample.error = true;
                return resolve(sample);
            }
            if (document.querySelector('#answer .thinking')) sample.pending ??= elapsed;
            if (elapsed > 500000 || document.querySelector('#answer .notice')) sample.error = true;
            else if (document.querySelector('#answer .aiReply')) {
                sample.done = elapsed;
            } else return requestAnimationFrame(frame);
            resolve(sample);
        }
        requestAnimationFrame(frame);
    })""")
    assert not times.get("error"), page.inner_text("#answer")
    assert page.locator("#answer .aiReply").count() == 1
    return times, page.evaluate(
        "aiThreads.get(document.querySelector('#ask').dataset.code).turns.at(-1)"
    )


def screenshot(page, label):
    if path := os.environ.get("RIVE_TEST_OUTPUT"):
        page.locator("#drawer").screenshot(path=str(Path(path) / (label + ".png")))


def exercise(page, model):
    page.set_default_timeout(6000)
    page.goto(f"http://127.0.0.1:{run.PORT}/#ask/LBP-09/balance")
    page.wait_for_selector("#ask[data-code='LBP-09']")
    page.evaluate("document.fonts.ready")
    assert not page.inner_text("#answer")
    assert not page.locator("#drawer [data-act^='quick:'], #ask [name=ledgerOnly]").count()
    model.assert_not_called()
    page.click('[data-act="close"]')
    for lang, label in enumerate(("fr", "en")):
        model.side_effect = simulated_reply
        page.click(f'[data-act="lang:{lang}"]')
        for driver in ("", "LBP-09"):
            if driver:
                page.locator('[data-act="driver:LBP-09"]').first.click()
            action = "assist" + (":" + driver if driver else "")
            page.locator(f'[data-act="{action}"]').first.click()
            results = []
            for _ in range(12):
                times, reply = submit(page, LOOKUPS[lang])
                assert reply["model"] == assistant.MODEL and "ledger" not in reply
                assert len(reply["links"]) == 1
                assert "85000" in "".join(
                    ch for ch in reply["answer"] if ch.isdecimal()
                )
                results.append(times["done"])
                page.click('[data-act="clearAI"]')
            print(
                label,
                "account" if driver else "fleet",
                "mock desk ms",
                "n",
                len(results),
                "first",
                round(results[0], 1),
                "median",
                round(median(results), 1),
                "max",
                round(max(results), 1),
                flush=True,
            )
            page.click('[data-act="close"]')
        page.click('[data-act="assist"]')
        for name, french, english, kind in CALCULATIONS:
            results = []
            for i in range(6):
                times, reply = submit(page, english if lang else french)
                assert reply["model"] == assistant.MODEL and "ledger" not in reply
                assert any(
                    t["type"] == kind for t in reply["links"]
                )
                assert bool(reply.get("hypothetical")) == (name == "projection")
                if not i:
                    screenshot(page, name + "-" + label)
                results.append(times["done"])
                page.click('[data-act="clearAI"]')
            print(
                label,
                name,
                "mock desk ms",
                "n",
                len(results),
                "first",
                round(results[0], 1),
                "median",
                round(median(results), 1),
                "max",
                round(max(results), 1),
                flush=True,
            )
        page.click('[data-act="close"]')
        if LIVE:
            page.click('[data-act="assist"]')
            model.side_effect = model.real_generate
            times, reply = submit(page, QUESTIONS[lang])
            print(
                label,
                reply["model"],
                reply["reasoning"],
                "ms",
                times,
                "records",
                len(reply["links"]),
                flush=True,
            )
            screenshot(page, "investigation-" + label)
            assert (
                reply["model"] in assistant.MODELS
                and reply["reasoning"] == assistant.REASONING
            )
            assert {("charge", "LBP-09|2027-02-02"), ("pay", "T_G2MS5OE6PZ5SU0")} <= {
                (item["type"], item["id"]) for item in reply["links"]
            }
            assert times["pending"] < times["done"] and "ledger" not in reply
            page.click('[data-act="clearAI"]')
            page.click('[data-act="close"]')


def main():
    with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
        run.HOME = Path(home)
        with run.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server:
            run.PORT = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(channel="chrome")
            try:
                page = browser.new_page(viewport={"width": 1152, "height": 940})
                original = assistant.generate
                with patch.object(assistant, "generate", side_effect=AssertionError) as model:
                    model.real_generate = original
                    exercise(page, model)
                    if not LIVE:
                        assert model.call_count == 132
                assert not list(run.HOME.iterdir())
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    main()
