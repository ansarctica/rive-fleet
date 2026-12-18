"""Ask Rive navigation, follow-ups and disclosure. No live model calls."""

import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run
from app import assistant


def exercise(page):
    errors, submitted, waiting = [], [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(BASE)
    page.wait_for_selector("h1")
    page.evaluate("document.fonts.ready")

    def click(name):
        page.locator(f'[data-act="{name}"]').first.click()

    def preview():
        page.locator(".aiAccess > summary").click()
        with page.expect_response("**/assistant/preview") as result:
            click("previewAI")
        assert result.value.ok
        data = result.value.json()
        expected = 5 if "access" in data else 3
        assert not {"parallel", "compact", "route", "answer"}.intersection(data)
        expect(page.locator("#aiPreview pre")).to_have_count(expected)
        return data

    def check_widths():
        for width in (320, 390, 680, 1280):
            page.set_viewport_size({"width": width, "height": 840})
            assert page.evaluate("""() => [...document.querySelectorAll(
                '#drawer, #ask, #aiPreview, .sources, #answer, .insight'
            )].every(el => el.scrollWidth <= el.clientWidth + 1)"""), width

    def capture(name):
        dest = os.getenv("RIVE_TEST_OUTPUT")
        if dest:
            page.locator("#drawer").screenshot(path=str(Path(dest) / (name + ".png")))

    def mock(route):
        submitted.append(route.request.post_data_json)
        # Allow navigation away during a slow reply.
        if len(submitted) == 1 or submitted[-1]["question"] == "Reconcile the Wave wallet.":
            waiting.append(route)
        elif submitted[-1]["driver"]:
            route.fulfill(json={
                "rev": 0, "model": assistant.MODEL,
                "reasoning": assistant.REASONING, "hypothetical": True,
                "answer": "LBP-09 would owe 65,000 FCFA [1].",
                "links": [{"type": "driver", "id": "LBP-09"}],
            })
        else:
            route.fulfill(
                json={
                    "rev": 0,
                    "model": "gpt-6-luna",
                    "reasoning": "high",
                    "answer": "Check the review. [1] <b>text</b>",
                    "links": [{"type": "issue", "id": "claim05"}],
                }
            )

    page.route("**/assistant", mock)
    click("lang:1")
    click("assist")
    expect(page.locator("#ask .modelLine")).to_contain_text("GPT‑6 Luna")
    expect(page.locator("#drawer [name=ledgerOnly], #drawer [data-act^='quick:']")).to_have_count(0)
    expect(page.locator("#ask [name=model], #ask [name=reasoning], #ask .aiFallbacks")).to_have_count(0)
    check_widths()
    capture("ask-en")
    page.fill("#ask textarea", "Show me Koffi Arsène's partially funded day (LBP-09).")
    page.check("#ask [name=includeText]")
    expect(page.locator(".chatPicker")).to_be_hidden()
    first = preview()
    initial, access = first["payload"], first["access"]
    facts = access["payload"]["close"]
    assert len(facts["whatsapp"]) == 27
    assert len(facts["receipts"]) == 336 and "sourceText" in facts
    assert initial["question"] == access["payload"]["question"]
    assert "LBP-09" in initial["question"] and not submitted
    assert initial["onDemand"]["receipts"] == len(facts["receipts"])
    assert initial["onDemand"]["messagesWithText"] == len(facts["whatsapp"])
    assert not {"receipts", "sourceText", "whatsapp"}.intersection(initial["close"])
    panels = page.locator("#aiPreview details")
    for index, expected in ((0, initial), (2, {k: access[k] for k in ("description", "schema")})):
        panel = panels.nth(index)
        panel.locator("summary").click()
        expect(panel.locator("pre")).not_to_be_empty()
        assert json.loads(panel.locator("pre").text_content()) == expected
        panel.locator("summary").click()
    full = panels.nth(1)
    full.locator("summary").click()
    expect(full.locator("pre")).to_contain_text("sourceText")
    assert json.loads(full.locator("pre").text_content()) == access["payload"]
    check_widths()
    page.uncheck("#ask [name=includeText]")
    expect(page.locator("#aiPreview")).to_be_empty()
    expect(page.locator(".chatPicker")).to_be_visible()
    with page.expect_response("**/assistant/preview") as second:
        click("previewAI")
    brief = second.value.json()
    assert brief["payload"]["onDemand"]["messagesWithText"] == 0
    assert not {"sourceText", "whatsapp"}.intersection(brief["access"]["payload"]["close"])
    settings = brief["profile"]
    assert (settings["model"], settings["reasoning"]) == ("gpt-6-luna", "high")
    page.click("#ask [type=submit]")
    page.wait_for_selector(".thinking")
    assert not {"model","reasoning"}.intersection(submitted[0])
    assert submitted[0]["analyze"] and "ledgerOnly" not in submitted[0]
    expect(page.locator(".aiSnapshot, .aiLedger, .aiReply")).to_have_count(0)
    expect(page.locator("#answer")).not_to_contain_text("FCFA")
    click("close")
    click("assist")
    expect(page.locator("#ask [type=submit]")).to_be_enabled()
    assert not submitted[0]["includeText"] and not submitted[0]["history"]
    waiting.pop().fulfill(
        json={
            "rev": 0,
            "model": "gpt-6-luna",
            "reasoning": "high",
            "serviceTier": "fast",
            "citations": ["charge-LBP-09-2027-02-02", "LBP-09", "view-ready"],
            "answer": "LBP-09 owes 85,000 FCFA [2].\n\nOn 2027-02-02 [1], 3,000 FCFA [1] was covered and 8,000 FCFA [1] remains unpaid.",
            "links": [
                {"type": "charge", "id": "LBP-09|2027-02-02"},
                {"type": "driver", "id": "LBP-09"},
                {"type": "view", "id": "ready"},
            ],
        }
    )
    page.wait_for_selector("#answer .aiCite")
    expect(page.locator("#answer .aiCite")).to_have_count(1)
    expect(page.locator("#answer .aiPin:visible")).to_have_count(0)
    expect(page.locator("#answer .aiAccount")).to_contain_text("Koffi Arsène")
    expect(page.locator("#answer .aiCite")).to_contain_text("2 Feb")
    expect(page.locator("#answer .aiBody")).to_contain_text("2 Feb 2027")
    check_widths()
    expect(page.locator("#answer > .insight .aiOrigin")).to_have_text("GPT‑6 Luna · Fast")
    assert (
        page.locator(".aiCite")
        .first.get_attribute("aria-label")
        .startswith("Source 1 · ")
    )
    capture("ask-reply")
    page.locator(".aiCite").first.click()
    expect(page.locator("#drawer")).to_contain_text("8,000 FCFA")
    page.locator(".aiBack").click()
    expect(page.locator("#answer")).to_contain_text("85,000")
    page.locator("#answer > .sources summary").click()
    expect(page.locator("#answer .aiPin:visible")).to_have_count(4)
    expect(page.locator("#answer > .sources")).to_contain_text("Eligible for a reminder")
    page.locator("#answer .aiExact").last.click()
    expect(page.locator("#drawer")).to_contain_text("8,000 FCFA")
    page.locator(".aiBack").click()
    expect(page.locator("#answer .aiPin:visible")).to_have_count(4)
    page.fill("#ask textarea", "And the payment claim for LBP-05?")
    reply = preview()
    followup = reply.get("access", reply)["payload"]
    assert len(followup["history"]) == 1
    assert "[charge-LBP-09-2027-02-02]" in followup["history"][0]["answer"]
    assert "Koffi" not in followup["history"][0]["question"]
    assert "sourceText" not in followup["close"] and "whatsapp" not in followup["close"]
    page.click("#ask [type=submit]")
    expect(page.locator("#answer > .insight")).to_contain_text("<b>text</b>")
    expect(page.locator("#answer > .insight .aiOrigin")).to_have_text("GPT‑6 Luna")
    expect(page.locator(".insight p b")).to_have_count(0)
    assert len(submitted[1]["history"]) == 1
    assert submitted[1]["history"][0]["answer"].count("[charge-LBP-09-2027-02-02]") == 3
    check_widths()
    page.locator("#answer > .sources summary").click()
    page.locator("#answer > .sources [data-act='issue:claim05']").click()
    expect(page.locator("#review")).to_be_visible()
    page.locator(".aiBack").click()
    page.locator(".pastAI > summary").click()
    page.locator(".pastAI .sources summary").click()
    page.locator("#answer [data-act='jump:home/1']").click()
    expect(page.locator(".focus tbody tr")).to_have_count(7)
    click("driver:LBP-09")
    click("assist:LBP-09")
    expect(page.locator("#answer")).to_be_empty()
    click("close")
    click("assist")
    expect(page.locator("#answer")).to_contain_text("Check the review.")
    page.uncheck("#ask [name=continue]")
    page.fill("#ask textarea", "Reconcile the Wave wallet.")
    page.check("#ask [name=includeText]")
    page.click("#ask [type=submit]")
    expect(page.locator("#answer > .thinking")).to_be_visible()
    expect(page.locator("#answer > .aiSnapshot, #answer > .aiReply")).to_have_count(0)
    expect(page.locator("#answer")).not_to_contain_text("4,252,210 FCFA")
    page.evaluate('document.querySelector("#ask").requestSubmit()')
    check_widths()
    assert len(submitted) == 3 and len(waiting) == 1
    capture("wallet-wait")
    # Independent scopes remain usable while the fleet answer is in progress.
    click("close")
    click("driver:LBP-09")
    click("assist:LBP-09")
    page.fill("#ask textarea", "What if LBP-09 paid 20,000 FCFA?")
    page.click("#ask [type=submit]")
    expect(page.locator(".aiScenario")).to_contain_text("No entry posted")
    expect(page.locator(".aiOrigin")).to_contain_text("GPT‑6 Luna")
    waiting.pop().fulfill(status=429, json={"error": "busy"})
    page.wait_for_function('aiThreads.get("").turns.at(-1).error === "busy"')
    expect(page.locator("#answer")).to_contain_text("65,000 FCFA")
    click("close")
    click("assist")
    expect(page.locator("#answer > .notice")).to_contain_text("attach it again")
    expect(page.locator("#ask textarea")).to_have_value("Reconcile the Wave wallet.")
    expect(page.locator("#askLabel")).to_have_text("New question")
    page.fill("#ask textarea", "What changed?")
    reply = preview()
    retry = reply.get("access", reply)["payload"]
    assert "history" not in retry and "sourceText" not in retry["close"]
    # The failed request is never included as an answered exchange.
    assert not page.evaluate('questionData(document.querySelector("#ask")).history.length')
    click("clearAI")
    expect(page.locator("#answer")).to_be_empty()
    click("close")
    click("lang:0")
    click("assist")
    check_widths()
    capture("ask-fr")
    page.unroute("**/assistant")
    page.fill("#ask textarea", "Quel est le solde de LBP-09 ?")
    prepared = preview()
    assert prepared["payload"]["focusedTask"] == "currentBalance"
    assert not {"access","answer"}.intersection(prepared)
    assert prepared["links"] == ["LBP-09"]
    expect(page.locator("#aiPreview")).to_contain_text("Aucun accès supplémentaire")
    check_widths()
    expect(page.locator("#answer")).to_be_empty()
    page.check("#ask [name=investigate]")
    with page.expect_response("**/assistant/preview") as response:
        click("previewAI")
    request = response.value.request.post_data_json
    assert request["investigate"] and "analyze" not in request and "ledgerOnly" not in request
    full = response.value.json()
    assert "access" not in full and "receipts" in full["payload"]["close"]
    assert "sourceText" not in full["payload"]["close"]
    expect(page.locator("#aiPreview pre")).to_have_count(3)
    expect(page.locator("#answer")).to_be_empty()
    page.uncheck("#ask [name=investigate]")
    page.fill("#ask textarea", "")
    # One statement supports all four lines. A receipt that supports only
    # one line stays attached to that line, even when the pins are hidden.
    page.evaluate("""() => {
        const thread = aiThreads.get("");
        thread.turns = [{
            question: "Rapproche le portefeuille Wave.", model: "gpt-6-luna", reasoning: "high",
            answer: [
                "Clôture de 5 502 210 FCFA [1].",
                "Variation de 4 252 210 FCFA [1].",
                "- Cautions · 200 000 FCFA [2]",
                "- Non affecté · 11 000 FCFA [2][3]",
                "- Autres mouvements · 265 000 FCFA [2]",
                "- Moins les frais · 42 790 FCFA [2]",
            ].join("\\n"),
            links: [
                {type: "view", id: "data"}, {type: "view", id: "wave"},
                {type: "pay", id: unknown()[0].id},
            ],
        }];
        renderThread(document.querySelector("#ask"), thread);
    }""")
    expect(page.locator("#answer .aiCite")).to_have_count(3)
    expect(page.locator("#answer ul + .aiTrail .aiCite")).to_have_attribute("data-act", "jump:payments/1")
    expect(page.locator("#answer li:nth-child(2) .aiCite")).to_have_attribute("data-act", "pay:T_DPBC2ZTDETKJLT")
    capture("wallet-list")
    page.locator("#answer > .sources summary").click()
    expect(page.locator("#answer .aiPin:visible")).to_have_count(7)
    expect(page.locator("#answer .aiExact[data-act='jump:payments/1']:visible")).to_have_count(4)
    expect(page.locator("#answer .numbered .item")).to_have_count(3)
    check_widths()
    # A slow comparison cannot block another independent AI question.
    # Finish in reverse order, switch languages and start a third draft.
    click("clearAI")
    click("close")
    click("lang:1")
    click("assist")
    def slow(route):
        submitted.append(route.request.post_data_json)
        if submitted[-1]["question"] == "Compare Kra and Ehui":
            waiting.append(route)
        else:
            assert submitted[-1]["question"] == "Quel est le solde de LBP-09 ?"
            assert not submitted[-1]["history"] and not submitted[-1]["messages"]
            assert not submitted[-1]["includeText"] and submitted[-1]["lang"] == "fr"
            assert submitted[-1]["analyze"]
            route.fulfill(json={
                "rev": 0, "model": assistant.MODEL, "reasoning": assistant.REASONING,
                "answer": "LBP-09 doit encore 85 000 FCFA [1].",
                "links": [{"type": "driver", "id": "LBP-09"}], "citations": ["LBP-09"],
            })

    page.route("**/assistant", slow)
    page.fill("#ask textarea", "Compare Kra and Ehui")
    page.check("#ask [name=includeText]")
    page.click("#ask [type=submit]")
    expect(page.locator("#ask textarea")).to_have_value("")
    expect(page.locator("#ask [type=submit]")).to_be_enabled()
    page.fill("#ask textarea", "Compare Kra and Ehui")
    page.check("#ask [name=includeText]")
    page.click("#ask [type=submit]")
    expect(page.locator("#drawer .error")).to_contain_text("already in progress")
    assert len(waiting) == 1 and submitted[-1]["lang"] == "en"
    click("close")
    click("lang:0")
    click("assist")
    page.fill("#ask textarea", "Quel est le solde de LBP-09 ?")
    page.click("#ask [type=submit]")
    expect(page.locator("#answer > .aiReply")).to_contain_text("85 000 FCFA")
    expect(page.locator("#answer .aiOrigin")).to_contain_text("GPT‑6 Luna")
    expect(page.locator("#answer .thinking")).to_be_visible()
    capture("parallel-questions")
    page.fill("#ask textarea", "Une autre question")
    page.locator(".chatPicker summary").click()
    page.locator(".chatPicker input").first.check()
    waiting.pop().fulfill(json={
        "rev": 0, "model": "gpt-6-luna", "reasoning": "high",
        "answer": "Check activity for LBP-18 [1] and LBP-21 [2].",
        "links": [{"type": "trips", "id": "LBP-18"}, {"type": "trips", "id": "LBP-21"}],
    })
    expect(page.locator("#answer > .aiReply")).to_have_count(2)
    expect(page.locator("#answer > .aiReply").first).to_contain_text("Yango · LBP-18")
    expect(page.locator("#answer > .aiReply").last).to_contain_text("85 000 FCFA")
    expect(page.locator("#ask textarea")).to_have_value("Une autre question")
    expect(page.locator("#chatCount")).to_have_text("1")
    page.check("#ask [name=continue]")
    history = page.evaluate('questionData(document.querySelector("#ask")).history')
    assert len(history) == 1 and history[0]["question"] == "Quel est le solde de LBP-09 ?"
    page.unroute("**/assistant", slow)
    check_widths()
    click("clearAI")
    # A reconciliation with more than 99 links. Choose two real receipts
    # with the same day, channel and amount, followed by other evidence.
    page.evaluate("""() => {
        const p = P.find(a => P.some(b => a !== b && a.source === b.source &&
            a.amount === b.amount && a.at.slice(0, 10) === b.at.slice(0, 10)));
        const q = P.find(b => p !== b && p.source === b.source &&
            p.amount === b.amount && p.at.slice(0, 10) === b.at.slice(0, 10));
        const rows = [p, q, ...P.filter(a => a !== p && a !== q)];
        const turn = {
            question: "Justificatifs", model: "gpt-6-luna", reasoning: "high",
            answer: "Reçus [1][2][3][1][100].\\nVoir [1] et [2].",
            citations: rows.map((p, i) => "receipt" + (i + 1)),
            links: rows.map(p => ({type: "pay", id: p.id})),
        };
        const thread = aiThreads.get("");
        thread.turns = [turn];
        renderThread(document.querySelector("#ask"), thread);
    }""")
    expect(page.locator(".aiMany summary")).to_contain_text("4 sources")
    page.locator(".aiMany summary").click()
    chips = page.locator("#answer .aiCite")
    expect(chips).to_have_count(4)
    assert "#1" in chips.nth(0).inner_text() and "#2" in chips.nth(1).inner_text()
    assert chips.nth(0).get_attribute("data-act") != chips.nth(1).get_attribute("data-act")
    inline = page.locator("#answer .aiInline")
    assert "#1" in inline.nth(0).inner_text() and "#2" in inline.nth(1).inner_text()
    check_widths()
    page.locator("#answer > .sources summary").click()
    expect(page.locator("#answer .numbered .item")).to_have_count(336)
    expect(page.locator("#answer .aiPin:visible")).to_have_count(7)
    assert "[receipt100]" in page.evaluate('questionData(document.querySelector("#ask")).history[0].answer')
    check_widths()
    # Hundreds of actual dates fit in an answer, but become longer when the
    # corresponding numbered references are restored to their exact codes.
    page.evaluate("""() => {
        const turn = aiThreads.get("").turns[0];
        const rows = D.flatMap(d => d.days.map(c => [d.code, c.date]))
            .filter(([, date]) => date !== "opening").slice(0, 320);
        turn.citations = rows.map(([code, date]) => "charge-" + code + "-" + date);
        turn.answer = rows.map(([, date], i) => date + " [" + (i + 1) + "]").join(" ");
    }""")
    page.fill("#ask textarea", "Et la journée numéro 270 ?")
    reply = preview()
    prior = reply.get("access", reply)["payload"]["history"][0]["answer"]
    assert len(prior) > 12000 and prior.count("[charge-") == 320
    assert not errors, errors
    assert page.evaluate("R.rev") == 0


def access_preview(page):
    """The brief need not have a close. Show it separately from permitted reads."""
    errors, sent = [], []
    page.set_default_timeout(5000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(BASE)
    initial = {"question": "Check the claim", "scope": "fleet", "summary": {"overdue": 9}}
    available = {"scope": "fleet", "close": {"whatsapp": [{"text": "<b>sample</b>"}]}}
    tool = {"description": "Read a receipt", "schema": {"type": "object"}}
    preview = {
        "rev": 0, "payload": initial, "access": dict(tool, payload=available),
        "instructions": "Check the evidence.", "links": ["case1"],
        "profile": {"model": "gpt-6-luna", "reasoning": "high"},
    }
    page.route("**/assistant/preview", lambda route: route.fulfill(json=preview))

    def answer(route):
        sent.append(route.request.post_data_json)
        route.fulfill(json={
            "rev": 0, "answer": "Check the claim [1].", "model": "gpt-6-luna",
            "reasoning": "high", "links": [{"type": "issue", "id": "claim05"}],
            "retrieval": {"batches": 1, "queries": 2, "sections": ["receipts", "reviews"]},
        })

    page.route("**/assistant", answer)
    for lang, note, count in ((0, "sans modifier le registre", "2 consultations supplémentaires"),
                              (1, "look up more records", "2 additional ledger lookups")):
        page.click(f'[data-act="lang:{lang}"]')
        page.click('[data-act="assist"]')
        page.fill("#ask textarea", initial["question"])
        page.click(".aiAccess > summary")
        page.click('[data-act="previewAI"]')
        expect(page.locator("#aiPreview")).to_contain_text(note)
        assert len(sent) == lang
        panels = page.locator("#aiPreview details")
        expect(panels).to_have_count(5)
        for i, expected in enumerate([initial, available, tool, preview["instructions"], "case1"]):
            panel = panels.nth(i)
            panel.locator("summary").click()
            text = panel.locator("pre")
            expect(text).not_to_be_empty()
            actual = text.text_content()
            assert (json.loads(actual) if i < 3 else actual) == expected
        expect(page.locator("#aiPreview pre b")).to_have_count(0)
        page.click("#ask [type=submit]")
        expect(page.locator("#answer .aiReads")).to_be_hidden()
        page.click("#answer > .sources summary")
        expect(page.locator("#answer .aiReads")).to_contain_text(count)
        expect(page.locator("#answer .aiExact:visible")).to_have_count(1)
        page.click('[data-act="clearAI"]')
        page.click('[data-act="close"]')
    assert not errors, errors


def model_preview(page, english):
    """One investigation uses only the previewed model input and allowed reads."""
    errors, calls = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6000)
    page.goto(BASE)
    page.click(f'[data-act="lang:{int(english)}"]')
    page.click('[data-act="assist"]')
    page.set_viewport_size({"width": 320, "height": 840})
    expect(page.locator("#ask .askFooter")).to_contain_text("OpenAI")
    expect(page.locator("#answer")).to_be_empty()
    question = (
        "Which was the largest assigned Wave payment from 8 to 12 February?"
        if english else "Du 8 au 12 février, quel est le plus gros versement Wave affecté ?"
    )
    page.fill("#ask textarea", question)
    page.click(".aiAccess > summary")
    def invoke(payload, instructions, schema, *, model, reasoning, access=None):
        effort = reasoning
        assert access is not None
        assert "sections" not in schema["required"]
        assert "directEvidence" not in payload
        calls.append((payload, instructions, model, effort))
        access.metrics.update(batches=1, queries=2, sections=["receipts", "charges"])
        explanation = (
            "This compares posted transfers by payment date [view-wave]."
            if english else "La comparaison suit la date du versement [view-wave]."
        )
        return {"model": model, "reasoning": effort,
                "answer": explanation + "\n\n{{report.largest}}", "links": []}

    def check_width():
        assert page.evaluate("""() => [...document.querySelectorAll(
            '#drawer, #ask, #aiPreview, #aiPreview pre, #answer, .insight, .sources'
        )].every(el => el.scrollWidth <= el.clientWidth + 1)""")

    with patch.object(assistant, "structured_reply", side_effect=invoke) as cli:
        with page.expect_response("**/assistant/preview") as preview:
            page.click('[data-act="previewAI"]')
        prepared = preview.value.json()
        assert not {"parallel", "compact", "answer"}.intersection(prepared)
        cli.assert_not_called()
        panels = page.locator("#aiPreview details")
        expect(panels).to_have_count(5)
        check_width()
        if dest := os.getenv("RIVE_TEST_OUTPUT"):
            page.locator("#aiPreview").screenshot(path=str(Path(dest) / f"model-{int(english)}.png"))
        for index, key in ((0, "payload"), (3, "instructions")):
            panel = panels.nth(index)
            panel.locator("summary").click()
            expect(panel.locator("pre")).not_to_be_empty()
            actual = panel.locator("pre").text_content()
            assert (json.loads(actual) if key == "payload" else actual) == prepared[key]
            check_width()
            panel.locator("summary").click()
        with page.expect_response("**/assistant") as result:
            page.click("#ask [type=submit]")
        reply = result.value.json()
        assert not {"ledger", "directEvidence", "parallel"}.intersection(reply)
        assert cli.call_count == 1
        assert calls == [(prepared["payload"], prepared["instructions"], assistant.MODEL, assistant.REASONING)]
    expect(page.locator("#answer > .aiReply")).to_have_count(1)
    expect(page.locator("#answer .aiOrigin")).to_contain_text("GPT‑")
    expect(page.locator("#answer .aiBody")).to_contain_text(
        "compares posted transfers" if english else "La comparaison suit"
    )
    expect(page.locator("#answer .aiQuestion")).to_have_count(1)
    expect(page.locator("#answer .aiQuestion")).to_have_text(question)
    page.click("#answer > .sources summary")
    expect(page.locator("#answer .aiReads")).to_contain_text(
        "2 additional ledger lookups" if english else "2 consultations supplémentaires"
    )
    check_width()
    # A follow-up carries source references, not internal route metadata.
    page.fill("#ask textarea", "Show the payment." if english else "Montre le versement.")
    page.click(".aiAccess > summary")
    with page.expect_response("**/assistant/preview") as followup:
        page.click('[data-act="previewAI"]')
    data = followup.value.request.post_data_json
    assert len(data["history"]) == 1 and data["history"][0]["question"] == question
    assert set(data["history"][0]) == {"question", "answer"}
    assert all(f"[{ref}]" in data["history"][0]["answer"] for ref in reply["citations"])
    assert "parallel" not in followup.value.json()
    assert not errors, errors


def one_answer(page, model):
    """Hold a known comparison until the model responds, then test failure handling."""
    errors = []
    page.set_default_timeout(6000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(BASE)
    page.click('[data-act="lang:1"]')
    page.click('[data-act="assist"]')
    page.fill("#ask textarea", "Compare Kra and Ehui")
    page.locator(".aiAccess > summary").click()
    with page.expect_response("**/assistant/preview") as preview:
        page.click('[data-act="previewAI"]')
    prepared = preview.value.json()
    assert "compact" not in prepared and preview.value.request.post_data_json["analyze"]
    assert "onDemand" in prepared["payload"]
    assert "performance" in prepared["payload"]["reports"]
    assert not {"ledger", "directEvidence"}.intersection(prepared["payload"])
    model.assert_not_called()
    entered, release = threading.Event(), threading.Event()

    def delayed(payload, tokens, **settings):
        entered.set()
        assert payload == prepared["payload"]
        assert release.wait(timeout=15)
        return {
            "answer": "Compare the recorded days [trips-LBP-21][trips-LBP-18]."
            "\n\n{{report.performance}}",
            "links": [], "model": settings["model"], "reasoning": settings["reasoning"],
        }

    model.side_effect = delayed
    with page.expect_response("**/assistant") as response:
        page.click("#ask [type=submit]")
        try:
            assert entered.wait(5)
            expect(page.locator("#answer .thinking")).to_be_visible()
            expect(page.locator("#answer .aiReply, #answer .aiLedger, #answer .aiSnapshot")).to_have_count(0)
            expect(page.locator("#answer")).not_to_contain_text("588,100")
            expect(page.locator("#ask [type=submit]")).to_be_enabled()
        finally:
            release.set()
    assert response.value.headers["content-type"].startswith("application/json")
    assert "ledger" not in response.value.json()
    assert response.value.request.post_data_json["analyze"]
    expect(page.locator("#answer .aiReply")).to_have_count(1)
    expect(page.locator("#answer .aiReply")).to_contain_text("Compare the recorded days")
    expect(page.locator("#answer .aiReply")).to_contain_text("588,100")
    expect(page.locator("#answer .aiOrigin")).to_contain_text("GPT‑")
    expect(page.locator("#answer > .sources")).to_have_count(1)
    page.locator("#answer .aiCite[data-act='aiTrips:LBP-18']").first.click()
    expect(page.locator(".aiBack")).to_be_visible()
    page.click(".aiBack")
    history = page.evaluate('questionData(document.querySelector("#ask")).history')
    assert len(history) == 1
    assert "Compare the recorded days [trips-LBP-21][trips-LBP-18]" in history[0]["answer"]
    assert "[1]" not in history[0]["answer"]
    if dest := os.getenv("RIVE_TEST_OUTPUT"):
        page.locator("#drawer").screenshot(path=str(Path(dest) / "comparison-analysis.png"))
    page.click('[data-act="clearAI"]')
    for error, status, notice in [("capacity", 429, "API quota"), ("stale", 409, "ledger changed")]:
        model.side_effect = assistant.Failure(error, status)
        page.fill("#ask textarea", "How much does LBP-09 owe?")
        with page.expect_response("**/assistant") as failure:
            page.click("#ask [type=submit]")
        assert failure.value.status == status, failure.value.status
        assert failure.value.headers["content-type"].startswith("application/json")
        assert failure.value.json() == {"error": error}
        expect(page.locator("#answer > .notice")).to_contain_text(notice)
        expect(page.locator("#answer .aiReply, #answer .aiSnapshot, #answer .aiLedger")).to_have_count(0)
        expect(page.locator("#answer")).not_to_contain_text("85,000")
        expect(page.locator("#ask textarea")).to_have_value("How much does LBP-09 owe?")
    assert model.call_count == 3
    # A stale server returning a local result cannot bypass the AI-only UI.
    page.route("**/assistant", lambda route: route.fulfill(json={
        "rev": 0, "route": "ledger", "answer": "Legacy automatic balance 85,000 FCFA", "links": []
    }))
    with page.expect_response("**/assistant"):
        page.click("#ask [type=submit]")
    expect(page.locator("#answer > .notice")).to_be_visible()
    expect(page.locator("#answer .aiReply")).to_have_count(0)
    expect(page.locator("#answer")).not_to_contain_text("Legacy automatic balance")
    assert not errors, errors


class Quiet(run.Handler):
    def log_message(self, *args):
        pass


with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
    run.HOME = Path(home)
    with run.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server:
        run.PORT = server.server_port
        BASE = f"http://127.0.0.1:{run.PORT}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel="chrome")
        try:
            with patch.object(assistant, "generate", side_effect=AssertionError) as model:
                access_preview(browser.new_page())
                exercise(browser.new_page())
                model.assert_not_called()
                one_answer(browser.new_page(), model)
            for english in (False, True):
                model_preview(browser.new_page(), english)
            assert not list(run.HOME.iterdir())
            print("Assistant browser checks passed")
        finally:
            browser.close()
            server.shutdown()
