"""A recognized driver is a subject. A calculation needs its own request."""

import unittest
from unittest.mock import patch

import run
from app import assistant, briefing, lookups


class LookupIntentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def data(self, question, lang="en", **options):
        return dict(question=question, rev=0, lang=lang, **options)

    def prepare(self, question, **options):
        return assistant.prepare(self.report, self.data(question, **options))[0]

    def local(self, question, **options):
        data = self.data(question, ledgerOnly=True, **options)
        with patch.object(assistant, "generate", side_effect=AssertionError):
            result = assistant.answer(self.report, data)
            self.assertEqual(result, assistant.preview(self.report, data))
        self.assertEqual(result["route"], "ledger")
        return result["answer"], [(r["type"], r["id"]) for r in result["links"]]

    def test_bare_references_ask_without_selecting_a_metric(self):
        for question in (
            "LBP-09",
            "lb9?",
            "LB-9? LB9?",
            "LB 09",
            "LBP9",
            "LB‑9?!",
            "#LBP09",
            "Koffi?",
            "« Koffi Arsène »",
        ):
            with self.subTest(question=question):
                reply, links = self.local(question)
                self.assertIn("What would you like", reply)
                self.assertIn("LBP-09", reply)
                self.assertNotRegex(reply, r"FCFA|owes|balance")
                self.assertEqual(
                    links, [(k, "LBP-09") for k in ("chat", "history", "trips")]
                )
        reply, _ = self.local("LB-9 ?", lang="fr", driver="LBP-09")
        self.assertIn("Que voulez-vous", reply)
        self.assertNotRegex(reply, r"FCFA|doit|solde")
        reply, links = self.local("Yao ?")
        self.assertIn("Which driver", reply)
        self.assertEqual(links, [("driver", "LBP-04"), ("driver", "LBP-10")])

    def test_intent_comes_from_the_entire_question(self):
        for question, lang in (
            ("Show me LB9’s chat history", "en"),
            ("Open the chat with Koffi", "en"),
            ("Historique des messages de LB-9 ?", "fr"),
        ):
            with self.subTest(question=question):
                reply, links = self.local(question, lang=lang)
                self.assertEqual(links, [("chat", "LBP-09")])
                self.assertNotIn("FCFA", reply)
        reply, links = self.local("How much does LB-9 owe?")
        self.assertEqual(links, [("driver", "LBP-09")])
        self.assertIn("85,000 FCFA", reply)
        self.assertIn("77,000 FCFA", self.local("What if LB9 pays 8000?")[0])

        for question in (
            "When did LB9 message and when did he pay? How far apart were they?",
            "Show LB9's chat history, and compare it with the receipts.",
            "LB9's messages from last week",
            "Qu'a écrit LB9 avant son dernier paiement ?",
            "How much does LB9 owe and why?",
            "If LB9 pays 8000, what will he owe and which message confirms it?",
            "If Kofi pays 8000 now?",
            "Top five earners this week and their payment rates",
            "Compare LB9 and LB5 for the last three days",
            "Chart trips and average gross earnings by day",
        ):
            with self.subTest(question=question):
                payload = self.prepare(question)
                self.assertIsNone(lookups.match(payload))
                self.assertNotIn("scenario", payload["close"])
                self.assertNotIn("performance", payload.get("reports", {}))

    def test_ambiguous_short_labels_and_scope(self):
        # Two canonical codes with the same number make a shortened ID unsafe.
        rows = {code: {"name": "", "phone": ""} for code in ("LBP-09", "LBP-009")}
        report = {"drivers": rows, "cars": {}, "payments": []}
        targets = {code: {"type": "driver", "id": code} for code in rows}
        for question in ("LB9", "LB-09", "LBP9", "LBP-9"):
            self.assertEqual(
                briefing.coded_question(report, "", question, targets),
                "[ambiguous: LBP-009 / LBP-09]",
            )
        self.assertEqual(
            briefing.coded_question(
                report, "LBP-09", "LB9", {"LBP-09": targets["LBP-09"]}
            ),
            "[outside scope]",
        )
        for question in ("LB/9", "ALB9", "LB9A", "LB-99", "9"):
            self.assertEqual(self.prepare(question)["close"]["focus"], [])
        reply, links = self.local("LB-99?")
        self.assertIn("Which driver", reply)
        self.assertEqual(links, [("view", "drivers")])
        for question in ("LB9", "How much does LB9 owe?", "Open chat with LB9"):
            payload = self.prepare(question, driver="LBP-05")
            self.assertIn("[outside scope]", payload["question"])
            self.assertIsNone(lookups.match(payload))

    def test_prior_intent_or_attached_evidence_needs_context(self):
        for options in (
            {"history": [{"question": "Which chat?", "answer": "Name a driver."}]},
            {"includeText": True},
        ):
            for question in ("LB9?", "LB9’s chat history"):
                self.assertIsNone(lookups.match(self.prepare(question, **options)))

    def test_analysis_uses_model_for_bare_or_ambiguous_codes_and_navigation(self):
        for question, intent, text, destination in (
            ("LB9?", "topicUnknown", "What information do you need for LBP-09? [LBP-09]", "LBP-09"),
            ("Yao", "driverUnknown", "Which driver do you mean? [view-drivers]", "view-drivers"),
            ("LB99", "driverUnknown", "That code is missing. Which driver do you mean? [view-drivers]", "view-drivers"),
            ("Show me LB9’s chat history", "chatLink", "You can read the private conversation here [chat-LBP-09].", "chat-LBP-09"),
        ):
            raw = {
                "answer": text, "links": [],
                "model": assistant.MODEL, "reasoning": assistant.REASONING,
            }
            with self.subTest(question=question), patch.object(assistant, "generate", return_value=raw) as model:
                data = self.data(question, analyze=True)
                preview = assistant.preview(self.report, data)
                model.assert_not_called()
                self.assertEqual(preview["payload"]["referenceIntent"],intent)
                result = assistant.answer(self.report, data)
                model.assert_called_once()
                self.assertEqual(model.call_args.args[0],preview["payload"])
                self.assertIn(destination,result["citations"])
                self.assertEqual(result["model"],assistant.MODEL)
                self.assertIn(text.split("[",1)[0],result["answer"])
                self.assertNotIn("ledger",result)
                self.assertNotIn("FCFA",result["answer"])

    def test_no_early_arrears_table_for_filtered_or_multi_part_requests(self):
        question = (
            "Rank active drivers earning good fares while consistently falling behind"
        )
        self.assertIn("arrears", self.prepare(question)["reports"])
        for suffix in (
            " this week",
            " after Sunday",
            " excluding breakdowns",
            " by vehicle category",
            " who have never messaged",
            ". Who first? Show their messages and time to payment.",
        ):
            with self.subTest(suffix=suffix):
                payload = self.prepare(question + suffix)
                self.assertNotIn("arrears", payload.get("reports", {}))
