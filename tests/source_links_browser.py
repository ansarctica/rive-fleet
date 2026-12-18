"""Check source links in Chrome against a temporary ledger. No model calls."""

import json
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from app import assistant, messaging


def fixture():
    state = run.fresh()
    report = run.report(state)
    for i in range(12):
        # Identical acknowledgements at one cutoff have different replyTo IDs.
        incoming = "Hello " + str(i) if i != 5 else "<b>Check</b> " + "x" * 460
        messaging.record(
            state,
            report,
            {
                "channel": "direct",
                "kind": "message",
                "text": incoming,
                "driver": "LBP-09",
            },
        )
        report = run.report(state)
        messaging.record(
            state,
            report,
            {
                "channel": "direct",
                "kind": "reply",
                "text": "Acknowledged",
                "driver": "LBP-09",
            },
        )
    state["log"] = [["2026-12-17T14:00:00+00:00", "<b>Duplicate entry</b>"]] * 25
    (run.HOME / "state.json").write_text(json.dumps(state))
    rows = run.report(state)["messages"]
    direct = [m for m in rows if m["direct"]]
    group = next(m for m in rows if m["case"] == "claim05")
    links = [
        {"type": "message", "id": m["id"]}
        for m in (group, direct[3], direct[17], direct[10])
    ]
    links.extend({"type": "audit", "id": i} for i in ("0", "12", "24"))
    links.extend(
        {"type": "charge", "id": key}
        for key in ("LBP-09|2027-02-02", "LBP-09|opening", "LBP-01|2027-02-14")
    )
    return links


def exercise(page, links):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(f"http://127.0.0.1:{run.PORT}")
    page.wait_for_selector("h1")
    assert page.evaluate("""() => [
        ['audit','00'],['audit','-1'],['audit','25'],['audit','0:reset'],
        ['message','0'.repeat(24)],['message','"'],['view','later']
    ].every(([kind,key]) => !assistantLink(kind,key))""")
    _, targets = assistant.prepare(
        run.management_report(run.load(False)),
        {"question": "Show every source.", "lang": "fr", "includeText": True},
    )
    assert len(targets) > 1000
    for lang, width in [(0, 320), (1, 1280)]:
        page.set_viewport_size({"width": width, "height": 660})
        page.click(f'[data-act="lang:{lang}"]')
        missing = page.evaluate(
            """links => links.filter(({type, id}) => {
          const row = document.createElement("div");
          row.innerHTML = assistantLink(type, id);
          const button = row.firstElementChild;
          return !button?.matches("button.item[type=button]") || !button.dataset.act || !button.textContent.trim();
        })""",
            list(targets.values()),
        )
        assert not missing, missing[:5]
        page.click('[data-act="assist"]')
        page.fill("#ask textarea", "Where are the original records?")
        page.check("#ask [name=includeText]")
        page.click("#ask [type=submit]")
        page.wait_for_selector("#answer .aiMany")
        assert not page.locator("#answer .aiCite:visible").count()
        page.locator("#answer .aiMany summary").click()
        assert page.locator("#answer .aiCite:visible").count() == len(links)
        page.locator("#answer .sources summary").click()
        assert page.locator("#answer .aiExact:visible").count() == len(links)
        for i, link in enumerate(links):
            via = ".insight .aiExact" if i % 2 == lang else ".sources .item"
            page.locator("#answer > " + via).nth(i).click()
            if link["type"] == "charge":
                text = page.inner_text("#drawer")
                detail = text.replace("\xa0", "").replace(",", "")
                if link["id"].endswith("02-02"):
                    for amount in ("11000", "3000", "8000", "31600"):
                        assert amount + " FCFA" in detail, detail
                    assert ("7.9" if lang else "7,9") in text
                elif link["id"].endswith("opening"):
                    assert "Yango" not in detail and "44000 FCFA" in detail
                else:
                    assert (
                        "No Yango record" if lang else "Aucune donnée Yango"
                    ) in detail
                page.locator(".aiBack").click()
                continue
            attr = "data-" + link["type"]
            record = page.locator(".aiEvidence")
            page.wait_for_selector(".aiEvidence:focus")
            assert record.count() == 1 and record.get_attribute(attr) == link["id"]
            assert record.evaluate("""el => {
                const r = el.getBoundingClientRect();
                const thread = el.closest('#conversation')?.getBoundingClientRect();
                const top = Math.max(document.querySelector('.dhead').getBoundingClientRect().bottom,
                    thread?.top || 0);
                return r.top >= top && r.top + 40 <= Math.min(innerHeight, thread?.bottom || innerHeight)
                    && document.querySelector('#drawer').scrollWidth <= innerWidth + 1
                    && getComputedStyle(el).outlineStyle !== 'none';
            }""")
            if link["type"] == "message":
                code = page.locator("#conversation").get_attribute("data-driver")
                assert code == ("" if i == 0 else "LBP-09")
                if i == 0:
                    page.route("**/rev", lambda route: route.fulfill(json=1))
                    page.evaluate("checkDesk()")
                    page.unroute("**/rev")
                    assert page.locator("#deskChanged").count() == 1
                    assert record.get_attribute(attr) == link["id"]
            else:
                assert page.locator("#drawer form").count() == 0
            assert not page.locator(".aiEvidence p b").count()
            page.locator(".aiBack").click()
        page.click('[data-act="clearAI"]')
        page.click('[data-act="close"]')
    assert not errors, errors


def main():
    posts = []

    class TestHandler(run.Handler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            posts.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"]))
            assert self.path == "/assistant"
            citations = " ".join(f"[{i + 1}]" for i in range(len(links)))
            self.respond({
                "rev": 0, "model": assistant.MODEL, "reasoning": assistant.REASONING,
                "answer": "These are the original records " + citations, "links": links,
            })

    with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
        run.HOME = Path(home)
        links = fixture()
        with run.ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            run.PORT = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                browser = pw.chromium.launch(channel="chrome")
                exercise(browser.new_page(), links)
                browser.close()
            finally:
                server.shutdown()
        assert posts == ["/assistant", "/assistant"]
        assert run.load(False)["rev"] == 0
        print("Source links passed in French and English")


if __name__ == "__main__":
    main()
