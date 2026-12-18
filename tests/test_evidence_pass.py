"""A single analyst can use the complete snapshot and optional verified reports."""

import unittest
from unittest.mock import patch

import run
from app import assistant, citations, evidence_pass


class EvidencePass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.data = {
            "rev": 0,
            "analyze": True,
            "lang": "en",
            "question": "Find the highest combined fleet trips in a day and the largest assigned Wave payment. Take the latest tie.",
        }

    def preview(self, **overrides):
        return assistant.preview(self.report, dict(self.data, **overrides))

    def test_single_analyst_gets_previewed_model_effort_and_scope(self):
        data = dict(self.data, reasoning=assistant.REASONING, model=assistant.MODEL)
        preview = assistant.preview(self.report, data)
        self.assertNotIn("parallel", preview)

        def invoke(prompt, instructions, schema, *, model, reasoning, access):
            self.assertEqual(prompt, preview["payload"])
            self.assertEqual(instructions, preview["instructions"])
            self.assertEqual(model, data["model"])
            self.assertEqual(reasoning, data["reasoning"])
            self.assertIsNotNone(access)
            self.assertNotIn("sections", schema["properties"])
            self.assertNotIn("directEvidence", prompt)
            return {
                "model": model,
                "reasoning": reasoning,
                "answer": "The latest tied payment went to LBP-06 [receipt11].\n\n"
                "{{report.fleettrips}}\n\n{{report.wave}}",
                "links": [],
            }

        with patch.object(assistant, "structured_reply", side_effect=invoke) as request:
            reply = assistant.answer(self.report, data)
        request.assert_called_once()
        self.assertNotIn("parallel", reply)
        self.assertNotIn("directEvidence", reply)
        self.assertNotIn("ledger", reply)
        self.assertIn("The latest tied payment went to LBP-06", reply["answer"])
        self.assertIn("329 trips", reply["answer"])
        self.assertIn("66,000 FCFA", reply["answer"])
        self.assertIn({"type": "pay", "id": "T_GHRGJ2CAAE4STH"}, reply["links"])
        self.assertIn({"type": "day", "id": "2027-02-08"}, reply["links"])
        self.assertNotIn("{{", reply["answer"])

    def test_unknown_duplicate_partial_or_uncited_answers_require_correction(self):
        both = "{{report.fleettrips}}\n\n{{report.wave}}"
        claim = "The latest tied payment went to LBP-06 [receipt11]."
        valid = claim + "\n\n" + both
        for text in (
            both,  # Even correct tables need an actual model answer.
            "Bogus 999 FCFA [receipt11].\n\n" + both,
            claim + "\n\n{{report.forged}}",
            claim + "\n\n{{report.wave}}",
            valid + "\n\n{{report.wave}}",
            "DEFER",
        ):
            with self.subTest(text=text):
                raw = {
                    "model": assistant.MODEL,
                    "reasoning": assistant.REASONING,
                    "links": [],
                }
                with patch.object(
                    assistant, "generate",
                    side_effect=[dict(raw, answer=text), dict(raw, answer=valid)],
                ) as model:
                    result = assistant.answer(self.report, self.data)
                self.assertEqual(model.call_count, 2)
                first, second = model.call_args_list
                self.assertNotIn("validationFeedback", first.args[0])
                self.assertTrue(second.args[0]["validationFeedback"])
                self.assertIn("retrieval", result)
                self.assertNotIn("directEvidence", result)
                self.assertIn("LBP-06", result["answer"])
                self.assertNotIn("Bogus", result["answer"])

    def test_combined_day_cannot_substitute_for_an_individual_record(self):
        q = "Which individual recorded the most trips in a single day? Give the driver code."
        prompt = self.preview(question=q)["payload"]
        self.assertIn("drivertrips", prompt["reports"])
        with self.assertRaises(citations.Unverified):
            evidence_pass.verify(prompt, "Combined", ["day-2027-02-08"])
        evidence_pass.verify(prompt, "LBP-05", ["charge-LBP-05-2027-02-13"])

    def test_no_second_submission_on_local_full_history_or_unavailable_text(self):
        for data in (
            {"question": "Compare Kra and Ehui"},
            {"analyze": False, "investigate": True},
            {"question": "Who owes us?", "analyze": False, "ledgerOnly": True},
            {"history": [{"question": "Hello", "answer": "Which account?"}]},
            {"includeText": True},
            {"driver": "LBP-09"},
            {"question": "Who is the next driver with a deposit?"},
        ):
            self.assertNotIn("parallel", self.preview(**data))

    def test_compound_question_has_both_measures_and_the_right_focus(self):
        question = "Compare LBP-18 and LBP-05 on 20 February. Include gross Yango fares and both payment receipts."
        p = self.preview(question=question)["payload"]
        self.assertEqual(evidence_pass._required(question, p["reports"]), {"activity","payments"})
        self.assertTrue({"activity","payments","daily"} <= p["reports"].keys())
        for key in ("activity","payments"):
            with self.assertRaises(citations.Unverified):
                evidence_pass.check_selection(p,"{{report." + key + "}}")
        self.assertEqual(set(p["close"]["focusLedger"]), {"LBP-05","LBP-18"})
        self.assertEqual(len(p["close"]["accounts"]),22)
        self.assertNotIn("whatsapp", p["close"])
        self.assertNotIn("sourceText", p["close"])

    def test_peak_metrics_are_not_interchangeable_with_matching_sources(self):
        prompt = self.preview()["payload"]
        reports = prompt["reports"]
        self.assertEqual(evidence_pass._required(prompt["question"], reports), {"fleettrips", "wave"})
        self.assertIn("{{day-2027-02-08.trips}}", reports["fleettrips"])
        self.assertNotIn("T_GHRGJ2CAAE4STH", str(prompt))
        for wrong in ("drivertrips", "driverfares", "fleetfares"):
            candidate = "{{report." + wrong + "}}\n\n{{report.wave}}"
            with self.assertRaises(citations.Unverified):
                evidence_pass.check_selection(prompt, candidate)
        with self.assertRaises(citations.Unverified):
            evidence_pass.verify(
                prompt, "LBP-06", ["receipt11", "charge-LBP-05-2027-02-13"]
            )
        with self.assertRaises(citations.Unverified):
            evidence_pass.verify(prompt, "LBP-06", ["receipt126", "day-2027-02-08"])

    def test_dates_with_different_requested_measures_need_the_matching_table(self):
        for question, expected in (
            (
                "From 10 to 16 February, who earned the most in total gross fares?",
                "fares",
            ),
            (
                "Du 10 au 16 février, quel est le plus gros versement Wave affecté ?",
                "largest",
            ),
            (
                "From 10 to 16 February, total assigned Wave receipts below the daily rate?",
                "small",
            ),
        ):
            p = self.preview(question=question)["payload"]
            self.assertIn(expected, p["reports"])
            self.assertEqual(evidence_pass._required(question,p["reports"]), {expected})
            for key in p["reports"].keys() - {expected}:
                with self.assertRaises(citations.Unverified):
                    evidence_pass.check_selection(p,"{{report." + key + "}}")

    def test_no_whole_period_peak_for_an_unresolved_date_or_unknown_reference(self):
        for suffix in (
            "before Feb 5",
            "on 2027-03-01",
            "on Monday",
            "for LBP-99",
            "en février",
            "depuis lundi",
        ):
            p = self.preview(
                question="Which driver made the most trips in a day " + suffix + "?"
            )
            self.assertNotIn("drivertrips", p["payload"].get("reports", {}))
            self.assertNotIn("parallel", p)

    def test_ranking_exposes_full_screen_and_holds_to_the_model(self):
        p = self.preview(
            question="Rank drivers earning good fares while consistently falling behind. Who first?"
        )
        prompt = p["payload"]
        self.assertIn("arrears",prompt["reports"])
        self.assertNotIn("displayedArrears",prompt)
        details = prompt["close"]
        self.assertEqual(len(details["accounts"]),prompt["onDemand"]["accounts"])
        self.assertEqual(len(details["reviews"]),prompt["onDemand"]["reviews"])
        self.assertEqual(len(details["vehiclesWithOutagesOrInFocus"]),prompt["onDemand"]["vehiclesWithOutages"])
        accounts = {a["code"]: a for a in details["accounts"]}
        self.assertEqual(accounts["LBP-14"]["contact"], "paymentReminder")
        self.assertTrue(accounts["LBP-14"]["ready"])
        self.assertFalse(accounts["LBP-05"]["ready"])
        self.assertTrue(accounts["LBP-05"]["holdCases"])

    def test_model_only_returning_verified_reports_still_fails_closed(self):
        answer = {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "links": [],
            "answer": "{{report.fleettrips}}\n\n{{report.wave}}",
        }
        with patch.object(assistant,"generate",return_value=answer) as model, self.assertRaises(assistant.Failure) as error:
            assistant.answer(self.report,self.data)
        self.assertEqual(error.exception.code, "unverified")
        self.assertEqual(model.call_count, 2)

    def test_date_does_not_hide_an_additional_contact_decision(self):
        p = self.preview(
            question="Compare LBP-05 and LBP-18 on 20 February. Show gross fares, payments, current balances and both blocking reviews."
        )
        self.assertNotIn("parallel", p)
        self.assertIn("daily", p["payload"]["reports"])
        self.assertIn("access", p)

    def test_driver_responsibility_is_not_a_mechanical_issue(self):
        prompt = self.preview(
            question="Rank drivers earning good fares while consistently falling behind. Who first?"
        )["payload"]
        car = next(
            v
            for v in prompt["close"]["vehiclesWithOutagesOrInFocus"]
            if v["ref"] == "V-14"
        )
        self.assertEqual(car["outages"][0]["reason"], "driverAtFault")
        for claim in (
            "A mechanical fault is recorded for LBP-14 [V-14].",
            "V-14 a subi une panne mécanique [V-14].",
        ):
            with self.assertRaises(citations.Unverified):
                evidence_pass.verify(prompt, claim, ["V-14"])
        evidence_pass.verify(
            prompt, "The driver was responsible for the accident [V-14].", ["V-14"]
        )
