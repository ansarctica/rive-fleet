"""Offline checks for authorized claim evidence and post-departure receipts."""

import json
import unittest

import run
from app import assistant, citations, ledger_brief, messaging


class BriefSourcesTests(unittest.TestCase):
    def setUp(self):
        state = run.fresh()
        state["notes"] = {
            "claim05": ["Awaiting a Wave receipt."],
            "DT-06": ["Unrelated maintenance note."],
        }
        messaging.record(
            state,
            run.management_report(state),
            {
                "driver": "LBP-09",
                "channel": "group",
                "kind": "claim",
                "text": "Unrelated claim from another driver.",
            },
        )
        self.report = run.management_report(state)
        self.data = {
            "rev": 0,
            "lang": "en",
            "analyze": True,
            "question": "Who reported the missing Wave payment for LBP-05? Check the review notes.",
        }

    def test_quoted_claim_and_notes_share_allowlisted_original_links(self):
        data = dict(self.data, includeText=True)
        preview = assistant.preview(self.report, data)
        prompt = preview["payload"]
        sources = prompt["close"]["claimSources"]
        (message,) = sources["messages"]
        self.assertEqual(message["sender"], "Ops Yopougon")
        self.assertEqual(message["code"], "LBP-05")
        case, ref = message["reviewRef"], message["ref"]
        self.assertEqual(
            sources["reviewNotes"], {case: {"notes": ["Awaiting a Wave receipt."]}}
        )
        self.assertNotIn("Unrelated", json.dumps(prompt))
        full, targets = assistant.prepare(self.report, data)
        self.assertIn(message, full["close"]["whatsapp"])
        self.assertEqual(targets[case], {"type": "issue", "id": "claim05"})
        text = (
            "Reported {{" + ref + ".at}} for {{" + ref + ".yesterday}}: "
            "{{" + ref + ".quoted.0}} FCFA. Awaiting proof [" + case + "]."
        )
        reply, tokens = citations.render({"answer": text, "links": []}, full, targets)
        self.assertEqual(tokens, [ref, case])
        self.assertIn("2027-02-18 [1] for 2027-02-17 [1]", reply)
        self.assertIn("11,000 FCFA [1]", reply)

    def test_no_extra_authority_from_focus_attachment_or_account(self):
        claim = next(m for m in self.report["messages"] if m["case"] == "claim05")
        for extra in (
            {},
            {"messages": [claim["id"]]},
            {"driver": "LBP-05", "includeText": True},
        ):
            payload, _ = assistant.prepare(self.report, dict(self.data, **extra))
            prompt = ledger_brief.build(payload)
            self.assertNotIn("claimSources", prompt["close"])
            if "messages" in extra:
                self.assertEqual(prompt["close"]["whatsapp"][0]["text"], claim["text"])
            else:
                self.assertNotIn(claim["text"], json.dumps(prompt))
            if "includeText" not in extra:
                self.assertNotIn("Awaiting a Wave receipt.", json.dumps(payload))

    def test_oversized_notes_remain_available_without_sampling(self):
        self.report["notes"]["claim05"] = ["x" * 500] * 10
        preview = assistant.preview(self.report, dict(self.data, includeText=True))
        sources = preview["payload"]["close"]["claimSources"]
        self.assertNotIn("reviewNotes", sources)
        ref = sources["messages"][0]["reviewRef"]
        full = preview["access"]["payload"]["close"]
        self.assertEqual(len(full["sourceText"]["records"][ref]["notes"]), 10)

    def test_exit_totals_bind_to_whole_postings_not_service_day_splits(self):
        data = dict(
            self.data, question="LBP-09 a-t-il versé après son départ ?", lang="fr"
        )
        prompt = assistant.preview(self.report, data)["payload"]
        full, targets = assistant.prepare(self.report, data)
        later = prompt["close"]["focusLedger"]["LBP-09"]["afterDeparture"]
        self.assertEqual(later["lastWorkingDay"], "2027-02-10")
        self.assertEqual([r["amount"] for r in later["postings"]], [10000, 10000])
        self.assertEqual(later["netReceived"], 20000)
        answer = later["netBinding"] + " FCFA.\n" + prompt["reports"]["later"]
        text, refs = citations.render({"answer": answer, "links": []}, full, targets)
        self.assertEqual(
            {targets[k]["id"] for k in refs},
            {
                "T_BV1WB2EHKEUPAL",
                "T_G2MS5OE6PZ5SU0",
                "LBP-09",
            },
        )
        self.assertIn("20 000 FCFA", text)
        self.assertEqual(text.count("10 000 FCFA"), 2)

    def test_departure_day_and_deposits_excluded_refunds_count_once(self):
        payload, _ = assistant.prepare(self.report, self.data)
        facts = payload["close"]
        row = next(r for r in facts["receipts"] if r["code"] == "LBP-09")
        facts["receipts"] = [
            dict(row, ref="posted", reversed=3000, amount=10000),
            dict(row, ref="refund", kind="refund", amount=-3000, original="posted"),
            dict(row, ref="lastDay", at="2027-02-10T23:59:59"),
            dict(row, ref="deposit", kind="deposit"),
            dict(row, ref="missing", unresolved=True),
        ]
        later = ledger_brief._focused(facts, {"LBP-09"})["LBP-09"]["afterDeparture"]
        self.assertEqual(later["netReceived"], 7000)
        self.assertEqual(later["netBinding"], "{{sum:posted.amount,refund.amount}}")
