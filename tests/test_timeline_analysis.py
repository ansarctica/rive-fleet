"""Time comparisons must cite both events without reading conversation text."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import run
from app import answers, assistant, citations
from app import timeline_analysis as timeline


class TimelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def snapshot(self, question="Who messaged then paid?", **settings):
        return assistant.prepare(
            self.report,
            {"rev": 0, "question": question, "lang": "en", **settings},
        )

    def synthetic(self, **settings):
        """Use a separate coded fixture with known private message directions."""
        payload, targets = self.snapshot(**settings)
        facts = payload["close"]
        # Deliberately shuffled with outgoing and group records last by time.
        facts["messageIndex"] = [
            {
                "ref": f"message{i}",
                "code": code,
                "at": f"2027-02-{instant}",
                "direct": direction != "group",
                "direction": direction,
                "kind": "message",
                "simulated": True,
                "text": "DO NOT INCLUDE BODY",
                "sender": "DO NOT INCLUDE SENDER",
            }
            for i, (code, instant, direction) in enumerate(
                [
                    ("LBP-09", "12T10:27", "incoming"),
                    ("LBP-02", "10T09:00", "incoming"),
                    ("LBP-09", "10T10:15", "incoming"),
                    ("LBP-09", "12T11:20", "outgoing"),
                    ("LBP-02", "14T11:21", "group"),
                ],
                1,
            )
        ]
        facts["receipts"] = [
            {
                "ref": f"receipt{i}",
                "code": code,
                "at": f"2027-02-{instant}",
                "kind": kind,
                "source": "Wave",
                "amount": 777,
                "reversed": 0,
                "unresolved": kind == "pending",
                "covers": [],
            }
            for i, (code, instant, kind) in enumerate(
                [
                    ("LBP-09", "10T10:15:58", "payment"),
                    ("LBP-02", "10T10:00:00", "payment"),
                    ("LBP-09", "11T11:35:29", "payment"),
                    ("LBP-09", "10T10:20:00", "refund"),
                    ("LBP-09", "10T10:30:00", "deposit"),
                    ("LBP-09", "13T08:00:00", "pending"),
                ],
                1,
            )
        ]
        return payload, targets

    def render(self, snapshot, key, *dates):
        payload, targets = snapshot
        _, reports = timeline.build(payload, *dates)
        self.assertLessEqual(reports.keys(), timeline.KEYS)
        result = answers.expand("{{report." + key + "}}", reports)
        return citations.render({"answer": result, "links": []}, payload, targets)

    def test_no_private_history_is_not_evidence_of_group_authorship(self):
        snapshot = self.snapshot()
        text, refs = self.render(snapshot, "lastmessage")
        self.assertIn("No incoming private message", text)
        self.assertIn("Internal group messages · 27", text)
        self.assertEqual(refs, ["view-inbox", "view-group"])
        text, refs = self.render(snapshot, "lastgroup")
        self.assertIn("2027-02-20 18:05 GMT", text)
        self.assertIn("does not identify the author", text)
        self.assertEqual(refs, ["message27"])

    def test_scope_is_never_widened_to_related_group_or_other_accounts(self):
        snapshot = self.snapshot("When did he last message and pay?", driver="LBP-09")
        summary, reports = timeline.build(snapshot[0], None, None)
        self.assertFalse({"lastgroup", "cashgap"}.intersection(reports))
        self.assertEqual(summary["groupMessages"], 0)
        text, refs = self.render(snapshot, "lastgap")
        self.assertIn("The interval is unknown", text)
        self.assertIn("2027-02-20 18:43:57 GMT", text)
        self.assertEqual(refs, ["chat-LBP-09", "receipt1"])

    def test_two_cash_reports_one_posting_and_no_processing_delay_claim(self):
        snapshot = self.snapshot(
            "How long between a cash report and posting for LBP-02?"
        )
        text, refs = self.render(snapshot, "cashgap", "2027-02-10", "2027-02-10")
        self.assertEqual(text.count("20,000 FCFA"), 1)
        self.assertIn("Processing delay is unknown", text)
        self.assertIn("23 min [2][4] later", text)
        self.assertEqual(refs, ["day-2027-02-10", "cash11", "message11", "message12"])

    def test_first_later_credit_matches_account_and_excludes_same_minute(self):
        snapshot = self.synthetic()
        original = deepcopy(snapshot)
        summary, reports = timeline.build(snapshot[0])
        text, refs = self.render(snapshot, "aftermessage")
        self.assertEqual(summary["incomingPrivateMessages"], 3)
        self.assertEqual(summary["creditedPayments"], 3)
        self.assertEqual(
            refs,
            [
                "message2",
                "receipt2",
                "message3",
                "receipt3",
                "message1",
                "history-LBP-09",
            ],
        )
        self.assertIn("No later payment", text)
        self.assertIn("1 d 1 h 20 min [3][4] after the message", text)
        self.assertIn("(simulated)", text)
        self.assertNotIn("DO NOT INCLUDE", json.dumps((summary, reports)))
        self.assertEqual(original, snapshot)

    def test_latest_comparison_discloses_payment_before_message(self):
        snapshot = self.synthetic(question="Quand LBP-09 a écrit et payé ?", lang="fr")
        text, refs = self.render(snapshot, "lastgap")
        self.assertEqual(refs, ["message1", "receipt3"])
        self.assertIn("22 h 52 min [2][1] avant le message", text)
        self.assertIn("simulation", text)
        self.assertNotIn("LBP-02", text)

    def test_window_includes_endpoints_and_closes_all_matches(self):
        snapshot = self.synthetic()
        period = ("2027-02-12", "2027-02-13")
        text, refs = self.render(snapshot, "aftermessage", *period)
        self.assertIn("No later payment", text)
        boundaries = ["day-2027-02-12", "day-2027-02-13"]
        self.assertEqual(refs, [*boundaries, "message1", "history-LBP-09"])
        self.assertEqual(
            self.render(snapshot, "lastpayment", *period)[1],
            [*boundaries, "view-payments"],
        )
        self.assertIsNone(timeline.build(snapshot[0], *reversed(period)))
        self.assertIsNone(timeline.build(snapshot[0], None, "2027-02-23"))

    def test_all_ties_and_refunds_disclosed(self):
        snapshot = self.synthetic()
        facts = snapshot[0]["close"]
        messages = facts["messageIndex"]
        messages[1]["at"] = messages[0]["at"]
        self.assertEqual(
            self.render(snapshot, "lastmessage")[1], ["message1", "message2"]
        )
        payments = facts["receipts"]
        payments[2].update(reversed=777, refundRefs=["receipt4"])
        text, refs = self.render(snapshot, "lastpayment")
        self.assertIn("reversed 777 FCFA", text)
        self.assertEqual(refs, ["receipt3", "receipt4"])

    def test_ambiguous_or_tentative_targets_abstain(self):
        payload, _ = self.snapshot()
        for field in (
            "ambiguousNames",
            "suggestedNames",
            "focusVehicles",
            "focusReceipts",
        ):
            data = dict(payload, close={**payload["close"], field: ["LBP-09"]})
            self.assertIsNone(timeline.build(data))
        self.assertIsNone(timeline.build(dict(payload, question="[outside scope]")))

    def test_clock_arithmetic_is_typed_and_bound_to_available_sources(self):
        p, t = self.synthetic()

        def render(template):
            return citations.render({"answer": template, "links": []}, p, t)

        self.assertEqual(render("{{message1.at}}")[0], "2027-02-12 [1]")
        text, refs = render("{{elapsed:receipt2.timestamp,receipt1.timestamp}}")
        self.assertEqual(text, "15 min 58 s [1][2]")
        self.assertEqual(refs, ["receipt2", "receipt1"])
        for invalid in (
            "{{elapsed:receipt1.timestamp,receipt2.timestamp}}",
            "{{elapsed:message1.timestamp,message1.timestamp}}",
            "{{elapsed:message1.at,receipt2.at}}",
            "{{elapsed:receipt1.timestamp,receipt2.amount}}",
            "{{elapsed:receipt2.timestamp,receipt1.timestamp}} FCFA",
            "{{elapsed:receipt2.timestamp,receipt1.timestamp}} min",
            "{{receipt2.amount}} seconds",
            "{{sum:receipt1.timestamp,receipt2.timestamp}}",
            "{{message1.timestamp}} trips",
            "{{message1.timestamp}} + 10 min",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(citations.Unverified):
                render(invalid)
        t.pop("receipt2")
        with self.assertRaises(citations.Unverified):
            render("{{elapsed:receipt2.timestamp,receipt1.timestamp}}")
        for invalid in ("2027-02-10", "2027-02-10T25:19", "2027-02-10T10:17+02:00"):
            p["close"]["messageIndex"][0]["at"] = invalid
            with self.assertRaises(citations.Unverified):
                render("{{message1.timestamp}}")

    def test_bilingual_evidence_hints(self):
        for question in (
            "Qui a écrit en dernier ?",
            "Quand a-t-il payé ?",
            "How long from cash report to posting?",
            "Who messaged then paid?",
        ):
            self.assertTrue(timeline.relevant(question))
        self.assertFalse(timeline.relevant("LBP-09"))
        self.assertFalse(
            timeline.relevant("Largest Wave payment. Take the latest tie.")
        )

    def test_rank_and_timing_can_be_selected_together(self):
        data = {
            "rev": 0,
            "lang": "en",
            "analyze": True,
            "question": "Who were the top five earners last week and who messaged last?",
        }
        settings = assistant.profile(data)
        selection = {
            "answer": "LBP-05 earned the highest recorded fares [LBP-05].\n\n"
            "{{report.rankfares}}\n{{report.lastmessage}}",
            "links": [],
            "model": settings["model"],
            "reasoning": settings["reasoning"],
        }
        with patch.object(assistant, "generate", return_value=selection) as model:
            result = assistant.answer(self.report, data)
        self.assertEqual(model.call_count, 1)
        self.assertIn("322,600 FCFA", result["answer"])
        self.assertIn("No incoming private message", result["answer"])
        self.assertIn("view-inbox", result["citations"])
        self.assertEqual(result["citations"].count("day-2027-02-15"), 1)


if __name__ == "__main__":
    unittest.main()
