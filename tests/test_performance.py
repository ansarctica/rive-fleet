"""The real desk questions, a held analysis and the evidence boundary."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import run
from app import assistant, citations

QUESTIONS = (
    "compare koni and ibrahim",
    "compare Kra and Ehui",
    "who are our top 5 earners?",
)


class PerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def data(self, q, **changes):
        return {"lang": "en", "rev": 0, "question": q, **changes}

    def ledger(self, q, **changes):
        with patch.object(assistant, "generate", side_effect=AssertionError):
            return assistant.answer(
                self.report, self.data(q, ledgerOnly=True, **changes)
            )

    def test_same_thread_keeps_calculations_internal_until_model_replies(self):
        history = []
        for q, required, lead in zip(
            QUESTIONS,
            [
                ("540,500", "399,600", "940,100", "Closest name match"),
                ("320,900", "33,400", "30,953", "Disputed breakdown"),
                ("940,100", "716,000", "692,100", "678,500", "663,100"),
            ],
            [
                "LBP-05 recorded more gross fares [trips-LBP-05].",
                "LBP-21 earned more per recorded day [trips-LBP-21].",
                "LBP-05 led the fleet in gross fares [trips-LBP-05].",
            ],
            strict=True,
        ):
            data = self.data(q, analyze=True, history=history)
            self.assertTrue(assistant.valid(data))
            preview = assistant.preview(self.report, data)
            self.assertNotIn("compact", preview)
            self.assertNotIn("parallel", preview)
            prompt = preview["payload"]
            self.assertIn("performance", prompt["reports"])
            self.assertIn("read_ledger", preview["instructions"])
            self.assertNotIn("ledger", prompt)
            self.assertNotIn("koni", str(prompt).lower())
            self.assertNotIn("Ibrahim", str(prompt))
            self.assertNotIn("receipts", prompt["close"])
            self.assertEqual(len(preview["access"]["payload"]["close"]["receipts"]),336)
            sent = []

            raw = {
                "answer": lead + "\n\n{{report.performance}}", "links": [],
                "model": assistant.MODEL, "reasoning": assistant.REASONING,
            }
            with patch.object(assistant, "generate", return_value=raw) as generate:
                result = assistant.answer(self.report, data, on_ledger=sent.append)
            generate.assert_called_once()
            self.assertEqual(generate.call_args.args,(prompt,preview["links"]))
            settings = generate.call_args.kwargs
            self.assertEqual(settings["model"], assistant.MODEL)
            self.assertEqual(json.loads(settings["access"].snapshot)["close"],preview["access"]["payload"]["close"])
            self.assertEqual(sent, [])
            self.assertNotIn("ledger", result)
            self.assertIn(lead.split("[",1)[0], result["answer"])
            self.assertTrue(all(x in result["answer"] for x in required))
            self.assertIn("trips",{r["type"] for r in result["links"]})
            history.append({"question": q, "answer": result["answer"]})

    def test_correct_pair_names_typos_and_contact_rules(self):
        for phrase in (QUESTIONS[0], "compare coni with Ibraihm", "Kone vs. Ibrahim"):
            reply = self.ledger(phrase)
            self.assertIn("66,000", reply["answer"])
            self.assertIn("68,000", reply["answer"])
            self.assertIn("Request proof only", reply["answer"])
            self.assertIn({"type": "issue", "id": "claim05"}, reply["links"])
            self.assertEqual(
                "Closest name match" in reply["answer"], "Kone" not in phrase
            )
        reply = self.ledger("Compare Kra et Ehui", lang="fr")
        self.assertIn("320 900", reply["answer"])
        self.assertIn("Justificatif uniquement", reply["answer"])
        self.assertIn({"type": "issue", "id": "DT-06"}, reply["links"])
        self.assertIn({"type": "trips", "id": "LBP-21"}, reply["links"])

    def test_natural_question_and_autocorrection_never_select_a_shared_name(self):
        q = "Between Koni and Ibraihm, who would you chase first and why?"
        data = self.data(q, analyze=True)
        preview = assistant.preview(self.report, data)
        self.assertNotIn("compact", preview)
        facts = preview["payload"]["close"]
        self.assertEqual(facts["suggestedNames"], ["LBP-11", "LBP-05"])
        self.assertNotIn("Ibraihm", json.dumps(preview["payload"]))
        reply = self.ledger("Compare Yao and Kra")
        self.assertIn("Which driver", reply["answer"])
        self.assertNotIn("FCFA", reply["answer"])
        report = deepcopy(self.report)
        report["drivers"]["LBP-02"]["name"] = "Konu Jean"
        result = assistant.preview(report, self.data(QUESTIONS[0], ledgerOnly=True))
        self.assertIn("Which driver", result["answer"])
        self.assertEqual({t["id"] for t in result["links"]}, {"LBP-02", "LBP-11"})

    def test_earnings_order_provisional_plate_ties_and_absent_data(self):
        reply = self.ledger(QUESTIONS[2])
        self.assertEqual(
            [t["id"] for t in reply["links"] if t["type"] == "trips"],
            ["LBP-05", "LBP-07", "LBP-01", "LBP-19", "LBP-13"],
        )
        self.assertIn({"type": "issue", "id": "linkLBP-19"}, reply["links"])
        self.assertNotIn("659,500", reply["answer"])
        report = deepcopy(self.report)
        for d in report["drivers"].values():
            for day in d["days"]:
                if day["trips"] is not None:
                    day["gross"] = 0
        for day in report["drivers"]["LBP-05"]["days"]:
            day["trips"] = None
        answer = assistant.preview(report, self.data("Top 3 earners"))
        self.assertIn("Includes ties", answer["answer"])
        self.assertNotIn("LBP-05", answer["answer"])
        self.assertEqual(answer["answer"].count("\n- "), 21)

    def test_rerank_uses_previous_question_and_new_snapshot_not_prior_amounts(self):
        result = self.ledger(
            "per day?",
            history=[{"question": QUESTIONS[2], "answer": "LBP-05 earned 1111111"}],
        )
        self.assertIn("47,005", result["answer"])
        self.assertNotIn("1111111", result["answer"])
        self.assertEqual(len([r for r in result["links"] if r["type"] == "trips"]), 5)
        self.assertIn(
            "Most Yango trips", self.ledger("top three drivers by trips")["answer"]
        )

    def test_no_implicit_widening_and_no_ledger_only_network_fallback(self):
        for question, opts in (
            (QUESTIONS[0], {"driver": "LBP-05"}),
            (QUESTIONS[1], {"includeText": True}),
            (QUESTIONS[2], {"driver": "LBP-11"}),
            ("compare Kra and Ehui last Monday", {}),
            ("top five earners after expenses", {}),
            ("compare Garage Koni and Ibrahim", {}),
            ("who has the highest profit?", {}),
            ("per day?", {}),
        ):
            with (
                self.subTest(question=question),
                self.assertRaises(assistant.Failure) as failure,
            ):
                self.ledger(question, **opts)
            self.assertEqual(failure.exception.code, "no_lookup")
        for flags in (
            dict(analyze="yes"),
            dict(analyze=True, ledgerOnly=True),
            dict(investigate=True, ledgerOnly=True),
        ):
            self.assertFalse(assistant.valid(self.data(QUESTIONS[1], **flags)))

    def test_outage_shorthand_requires_explicit_vehicle_and_valid_index(self):
        payload, targets = assistant.prepare(self.report, self.data(QUESTIONS[1]))

        def render(prefix, index=0):
            return citations.render(
                dict(
                    answer=prefix
                    + " recorded {{outages."
                    + str(index)
                    + ".activity.trips}} trips.",
                    links=[],
                ),
                payload,
                targets,
            )

        self.assertEqual(render("V-18"), ("V-18 recorded 32 trips [1].", ["V-18"]))
        for prefix, index in (("LBP-18", 0), ("V-18", 8), ("V-99", 0), ("The car", 0)):
            with self.assertRaises(citations.Unverified):
                render(prefix, index)

    def test_scope_and_retry_never_fall_back_to_a_balance(self):
        data = self.data("How much does LBP-09 owe?", driver="LBP-09", analyze=True)

        def generate(payload, tokens, **settings):
            self.assertNotIn("LBP-05", str(payload))
            self.assertNotIn("view-overview", tokens)
            self.assertNotIn("ledger", payload)
            self.assertEqual(payload["scope"],"LBP-09")
            self.assertEqual(len(payload["close"]["accounts"]),1)
            return {
                "answer": "Check the missing record [case999].", "links": [],
                "model": settings["model"], "reasoning": settings["reasoning"],
            }

        sent = []
        with (
            patch.object(assistant, "generate", side_effect=generate) as model,
            self.assertRaises(assistant.Failure) as exc,
        ):
            assistant.answer(self.report, data, on_ledger=sent.append)
        self.assertEqual(exc.exception.code, "unverified")
        self.assertEqual(model.call_count, 2)
        self.assertEqual(sent, [])
