"""Hypothetical payments are separate from the posted close."""

import unittest
from copy import deepcopy
from unittest.mock import patch

import run
from app import assistant, citations, operations, scenario


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def prepare(self, question, driver="", report=None, lang="en", **options):
        data = dict(question=question, driver=driver, lang=lang, rev=0, **options)
        return assistant.prepare(report or self.report, data)[0]

    def test_both_languages_and_scopes_with_no_mutation(self):
        for lang, driver, text in (
            (
                "en",
                "",
                (
                    "If Koné paid 20,000 FCFA now, what would remain "
                    "and which days would it cover?"
                ),
            ),
            (
                "fr",
                "LBP-11",
                (
                    "Si LBP-11 verse 20 000 F aujourd’hui, combien restera-t-il "
                    "à payer et quels jours seront couverts ?"
                ),
            ),
            ("fr", "", "Si LBP-11 payait 20 000 F, combien lui resterait-il à payer ?"),
            ("en", "LBP-11", "What if this driver pays 20000 XOF?"),
            ("fr", "LBP-11", "Et si ce chauffeur versait 20 000 FCFA ?"),
        ):
            with self.subTest(question=text):
                payload = self.prepare(text, driver, lang=lang)
                before = deepcopy(payload)
                self.assertEqual(
                    scenario.project(payload),
                    {
                        "code": "LBP-11",
                        "amount": 20000,
                        "due": 46000,
                        "credit": 0,
                        "allocations": [
                            {
                                "ref": "charge-LBP-11-2027-02-15",
                                "applied": 11000,
                                "unpaid": 0,
                            },
                            {
                                "ref": "charge-LBP-11-2027-02-16",
                                "applied": 9000,
                                "unpaid": 2000,
                            },
                        ],
                    },
                )
                self.assertEqual(payload, before)

    @patch.object(assistant, "generate")
    def test_only_this_request_can_cite_projected_values(self, generate):
        data = {
            "question": "What if LBP-11 pays 20000?",
            "rev": 0,
            "lang": "en",
            "investigate": True,
        }
        generate.return_value = {
            "answer": "Payment simulation for LBP-11 [LBP-11]. {{report.projection}}",
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        before = deepcopy(self.report)
        preview = assistant.preview(self.report, data)
        generate.assert_not_called()
        result = assistant.answer(self.report, data)
        generate.assert_called_once()
        self.assertEqual(generate.call_args.args[0], preview["payload"])
        self.assertTrue(result["hypothetical"])
        self.assertIn("20,000 FCFA", result["answer"])
        self.assertIn("11,000 FCFA", result["answer"])
        self.assertIn("46,000 FCFA", result["answer"])
        self.assertIn("9,000 FCFA", result["answer"])
        self.assertIn("2,000 FCFA", result["answer"])
        self.assertIn({"type": "charge", "id": "LBP-11|2027-02-16"}, result["links"])
        current, targets = assistant.prepare(self.report, dict(data, question="Why?"))
        self.assertNotIn("scenario", current["close"])
        stale = dict(
            generate.return_value,
            answer="LBP-11 would owe {{LBP-11.scenario.due}} FCFA.",
        )
        with self.assertRaises(citations.Unverified):
            citations.render(stale, current, targets)
        self.assertEqual(self.report, before)

    def test_partial_charge_and_new_evidence(self):
        question = "If LBP-09 pays 8,000 FCFA now, how much will he still owe?"
        initial = scenario.project(self.prepare(question))
        self.assertEqual(initial["due"], 77000)
        self.assertEqual(
            initial["allocations"],
            [{"ref": "charge-LBP-09-2027-02-02", "applied": 8000, "unpaid": 0}],
        )
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {"driver": "LBP-09", "amount": 8000, "at": state["cutoff"], "ref": "FIRST"},
        )
        report = run.management_report(state)
        changed = scenario.project(self.prepare(question, report=report))
        self.assertEqual(changed["due"], 69000)
        self.assertEqual(
            changed["allocations"],
            [{"ref": "charge-LBP-09-2027-02-03", "applied": 8000, "unpaid": 3000}],
        )

    def test_opening_debt_precedes_days(self):
        state = dict(run.fresh(), cutoff="2027-02-02T08:00")
        report = run.management_report(state)
        result = scenario.project(
            self.prepare("What if LBP-09 pays 35,000?", report=report)
        )
        self.assertEqual(
            result["allocations"],
            [
                {"ref": "charge-LBP-09-opening", "applied": 33000, "unpaid": 0},
                {"ref": "charge-LBP-09-2027-02-01", "applied": 2000, "unpaid": 9000},
            ],
        )

    def test_matches_posting_to_isolated_ledger_including_credits(self):
        state = run.fresh()
        for code in self.report["drivers"]:
            operations.record_cash(
                state,
                self.report,
                {"driver": code, "amount": 12500, "at": state["cutoff"], "ref": code},
            )
        posted = run.report(state)
        for code, driver in posted["drivers"].items():
            with self.subTest(code=code):
                result = scenario.project(
                    self.prepare(f"If {code} pays 12500 now?", code)
                )
                self.assertEqual(result["due"], max(0, driver["balance"]))
                self.assertEqual(result["credit"], max(0, -driver["balance"]))
                self.assertEqual(
                    result["allocations"],
                    [
                        {
                            "ref": f"charge-{code}-{c['date']}",
                            "applied": amount,
                            "unpaid": c["left"],
                        }
                        for c in driver["days"]
                        for ref, amount in c["funded"]
                        if ref == "CASH-" + code
                    ],
                )

    def test_never_guess_a_payment(self):
        for text in (
            "LBP-11 paid 20,000 today.",
            "Did LBP-11 pay 20,000?",
            "If LBP-11 paid 20,000, why was it not posted?",
            "If LBP-11 pays 20,000 tomorrow, what would remain?",
            "If LBP-11 pays 20,000 and 10,000 is refunded?",
            "If LBP-11 pays 20,000, which days would it cover if we waive Monday?",
            "If LBP-11 pays 20,000 or 40,000?",
            "If LBP-11 pays 20,000 for LBP-09?",
            "If LBP-11 pays 20,000 as a deposit?",
            "If LBP-11 pays 20,000 EUR?",
            "If LBP-11 pays 20.5?",
            "If LBP-11 pays 20,00?",
            "If LBP-11 pays -20000?",
            "If LBP-11 pays 0?",
            "If LBP-11 pays 20k?",
            "If LBP-11 pays 20,000 per day?",
            "If this driver pays 20,000?",
            "If Yao pays 20,000?",
            "Si LBP-11 verse 20 000 F de caution ?",
            "Si LBP-11 verse 20 000 F et LBP-09 aussi ?",
            "Si LBP-11 verse 20 000 F le 25 février ?",
        ):
            with self.subTest(question=text):
                self.assertIsNone(scenario.project(self.prepare(text)))
        question = "What if LBP-11 pays 20,000?"
        self.assertIsNone(scenario.project(self.prepare(question, "LBP-09")))
        self.assertIsNone(scenario.project(self.prepare("If LBP-99 pays 1?", "LBP-09")))
        history = [{"question": "Why?", "answer": "LBP-09 owes money."}]
        self.assertEqual(
            self.prepare(question, history=history)["close"]["scenario"]["due"], 46000
        )
        for text in ("If LBP-11 pays another 20000?", "If this driver pays 20000?"):
            self.assertIsNone(
                scenario.project(self.prepare(text, "LBP-11", history=history))
            )
