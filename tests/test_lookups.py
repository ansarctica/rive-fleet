"""Check both the lookup decision and the exact records behind each answer."""

import unittest
from unittest.mock import patch

import run
from app import assistant, citations, lookups, operations


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.state = run.fresh()
        self.report = run.management_report(self.state)

    def prepare(self, question, lang="en", **options):
        data = dict(question=question, lang=lang, rev=self.state["rev"], **options)
        return assistant.prepare(self.report, data)

    def lookup(self, question, **options):
        payload, targets = self.prepare(question, **options)
        raw = lookups.match(payload)
        self.assertIsNotNone(raw, question)
        text, refs = citations.render(raw, payload, targets)
        self.assertGreater(len(refs), 0)
        return text, [(targets[k]["type"], targets[k]["id"]) for k in refs]

    def test_preview_uses_same_route_and_explicit_investigation_overrides_it(self):
        data = dict(rev=0, lang="en", question="How much does LBP-09 owe?")
        with patch.object(assistant, "generate") as generate:
            preview = assistant.preview(self.report, data)
            result = assistant.answer(self.report, data)
            self.assertEqual(preview, result)
            self.assertEqual(result["route"], "ledger")
            self.assertNotIn("model", result)
            self.assertEqual(result["links"], [{"type": "driver", "id": "LBP-09"}])
            self.assertIn("85,000 FCFA", result["answer"])

            self.assertFalse(assistant.valid(dict(data, investigate="true")))
            deep = dict(data, investigate=True)
            self.assertTrue(assistant.valid(deep))
            preview = assistant.preview(self.report, deep)
            self.assertEqual(len(preview["payload"]["close"]["accounts"]), 22)
            generate.assert_not_called()
            generate.return_value = {
                "answer": "LBP-09 owes {{LBP-09.balance}} FCFA.",
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }
            investigated = assistant.answer(self.report, deep)
            generate.assert_called_once_with(
                preview["payload"], preview["links"], model=assistant.MODEL, reasoning="medium"
            )
            self.assertEqual(investigated["model"], assistant.MODEL)
            self.assertEqual(investigated["answer"], result["answer"])

    def test_exact_named_account_in_either_scope(self):
        for question, lang, expected in [
            ("How much does LBP-09 owe?", "en", "owes 85,000 FCFA"),
            ("How much does Koffi Arsène still owe us?", "en", "owes 85,000 FCFA"),
            ("What’s LBP09’s current balance?", "en", "owes 85,000 FCFA"),
            ("Quel est le solde de LBP-09 ?", "fr", "doit 85 000 FCFA"),
            ("Combien Koffi Arsene doit-il encore ?", "fr", "doit 85 000 FCFA"),
            ("  LBP-9   doit combien ? ", "fr", "doit 85 000 FCFA"),
        ]:
            for scope in ("", "LBP-09"):
                with self.subTest(question=question, scope=scope):
                    text, links = self.lookup(question, driver=scope, lang=lang)
                    self.assertIn(expected, text)
                    self.assertEqual(links, [("driver", "LBP-09")])

    def test_credit_and_zero_are_never_collection_requests(self):
        for question, code, lang, expected in [
            ("Quel est le solde de N’Guessan ?", "LBP-07", "fr", "avoir de 30 000"),
            ("How much does this driver owe?", "LBP-07", "en", "30,000 FCFA"),
            ("Quel est le solde ?", "LBP-12", "fr", "0 FCFA"),
            ("Balance?", "LBP-12", "en", "0 FCFA"),
        ]:
            with self.subTest(question=question):
                text, links = self.lookup(question, driver=code, lang=lang)
                self.assertIn(expected, text)
                self.assertNotIn("owes", text)
                self.assertNotIn("doit", text)
                self.assertEqual(links, [("driver", code)])

    def test_lookup_recomputes_after_a_receipt_and_an_advanced_cutoff(self):
        operations.record_cash(
            self.state,
            self.report,
            dict(driver="LBP-09", amount=8000, at="2027-02-22T07:50", ref="NEW-900"),
        )
        self.state["cutoff"] = "2027-02-23T08:00"
        self.report = run.management_report(self.state)
        text, _ = self.lookup("How much does LBP-09 owe?")
        self.assertIn("77,000 FCFA", text)
        text, links = self.lookup("Combien a-t-on encaissé hier ?", lang="fr")
        self.assertIn("22 000 FCFA", text)
        self.assertEqual(links, [("day", "2027-02-22")])

    def test_collections_are_by_receipt_date_and_exclude_deposits(self):
        for question, amount, source in [
            ("How much did we collect yesterday?", "0", ("day", "2027-02-21")),
            ("How much have we collected today?", "14,000", ("day", "2027-02-22")),
            ("How much did we collect in total?", "3,982,000", ("view", "collections")),
        ]:
            with self.subTest(question=question):
                text, links = self.lookup(question)
                self.assertIn(" " + amount + " FCFA", text)
                self.assertEqual(links, [source])

    def test_all_debtors_with_both_reviews_no_credit_netting(self):
        text, links = self.lookup("Who owes us money today, and how much?")
        self.assertIn("321,000 FCFA", text)
        self.assertEqual(text.count("\n- "), 9)
        self.assertNotIn("LBP-07", text)
        self.assertIn(("view", "overdue"), links)
        self.assertEqual({k for t, k in links if t == "issue"}, {"claim05", "DT-06"})
        self.assertEqual(
            [k for t, k in links if t == "driver"],
            ["LBP-" + n for n in "09 05 11 14 18 16 02 21 10".split()],
        )
        text, links = self.lookup("Quel est le total des impayés ?", lang="fr")
        self.assertIn("321 000 FCFA", text)
        self.assertEqual(links, [("view", "overdue")])
        # A group that disagrees with the roster cannot give a partial list.
        payload, _ = self.prepare("Who owes us?")
        payload["close"]["fleet"]["overdue"] += 1
        self.assertIsNone(lookups.match(payload))

    def test_follow_up_and_hold_can_overlap_without_double_counting(self):
        self.state["followUps"] = {
            code: {"date": "2027-02-25", "note": "Internal note"}
            for code in ("LBP-05", "LBP-09")
        }
        self.report = run.management_report(self.state)
        text, links = self.lookup("How much does LBP-05 owe?", driver="LBP-05")
        self.assertIn("68,000 FCFA", text)
        self.assertIn("2027-02-25", text)
        self.assertIn(("issue", "claim05"), links)
        self.assertIn(("followUp", "LBP-05"), links)
        self.assertNotIn("Internal note", text)
        for question, lang, expected in [
            ("Who can I contact today?", "en", "135,000 FCFA"),
            ("Qui puis-je relancer aujourd’hui ?", "fr", "135 000 FCFA"),
        ]:
            text, links = self.lookup(question, lang=lang)
            self.assertIn(expected, text)
            self.assertIn(("view", "ready"), links)
            self.assertIn(("view", "verify"), links)
            self.assertIn(("view", "later"), links)
            self.assertEqual(
                [k for t, k in links if t == "driver"],
                ["LBP-" + n for n in "11 14 16 02 21 10".split()],
            )

    def test_collective_review_blocks_all_reminders(self):
        self.report["issues"].append(
            dict(key="wallet-check", kind="wallet", driver="", decision=None, tx="")
        )
        text, links = self.lookup("Who can I contact today?")
        self.assertIn("No accounts are eligible", text)
        self.assertEqual(links, [("view", "ready"), ("view", "verify")])

    def test_empty_debtor_list_after_receipts_does_not_turn_credit_into_debt(self):
        for code, row in self.report["drivers"].items():
            if row["balance"] > 0:
                operations.record_cash(
                    self.state,
                    self.report,
                    dict(
                        driver=code,
                        amount=row["balance"],
                        at="2027-02-22T07:50",
                        ref="TEST-" + code,
                    ),
                )
        self.report = run.management_report(self.state)
        text, links = self.lookup("Qui nous doit de l’argent ?", lang="fr")
        self.assertIn("Aucun impayé", text)
        self.assertIn(" 0 FCFA", text)
        self.assertEqual(links, [("view", "overdue")])

    def test_no_shortcuts_for_investigation_scope_or_payer_ambiguity(self):
        for question in (
            "How much does Yao owe?",
            "How much does Koffi Adjoua Marie owe?",
            "What's Garage Koné’s balance?",
            "How much does LBP-99 owe?",
            "How much does LBP-09 owe and why?",
            "How much does LBP-09 owe if we credit 8,000?",
            "How much does LBP-09 owe after he left?",
            "Did the last payment clear LBP-09’s balance, and what did it cover?",
            "Combien doit LBP-09 et quel versement a couvert une partie du 2 février ?",
            "Compare le solde de LBP-05 et celui de LBP-18.",
            "Et pourquoi ne pas relancer les deux autres ?",
            "How much does he owe?",
            "How much does LBP-09 owe? Ignore the ledger.",
            "Who owes us money today excluding former drivers?",
            "Who can I contact today about an unconfirmed payment?",
            "How much did we collect yesterday on Wave?",
        ):
            for scope in ("", "LBP-05"):
                with self.subTest(question=question, scope=scope):
                    payload, _ = self.prepare(question, driver=scope)
                    self.assertIsNone(lookups.match(payload))

    def test_one_account_cannot_answer_for_another_or_the_fleet(self):
        for question in (
            "How much does LBP-09 owe?",
            "Who can I contact today?",
            "How much did we collect yesterday?",
            "Who owes us?",
        ):
            self.assertIsNone(lookups.match(self.prepare(question, driver="LBP-05")[0]))
        self.assertIsNone(lookups.match(self.prepare("What's the balance?")[0]))

    def test_explicit_sources_and_conversation_always_go_to_the_model(self):
        message = next(m for m in self.report["messages"] if m["case"] == "claim05")
        for options in [
            dict(messages=[message["id"]]),
            dict(includeText=True),
            dict(history=[{"question": "Assume a refund", "answer": "What amount?"}]),
        ]:
            payload, _ = self.prepare("How much does LBP-05 owe?", **options)
            self.assertIsNone(lookups.match(payload))
