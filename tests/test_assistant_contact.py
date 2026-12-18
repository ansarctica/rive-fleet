"""Check the desk's registered numbers and collection restrictions offline."""

import json
import unittest
from unittest.mock import Mock, patch

import run
from app import assistant, citations
from app.ledger import DATA


class RosterNumberTests(unittest.TestCase):
    def preview(self, state, question, **options):
        handler = object.__new__(run.Handler)
        handler.path = "/assistant/preview"
        handler.respond = Mock()
        data = dict(
            rev=state["rev"], lang="fr", question=question, analyze=True, **options
        )
        with (
            patch.object(run, "load", return_value=state),
            patch.object(assistant, "generate", side_effect=AssertionError),
        ):
            handler.ask(data)
        return handler.respond.call_args.args[0]

    def test_secondary_number_coded_in_question_and_follow_up_with_scope(self):
        state = run.fresh()
        for driver, expected in (
            ("", "LBP-10"),
            ("LBP-10", "LBP-10"),
            ("LBP-09", "[outside scope]"),
        ):
            preview = self.preview(
                state,
                "Combien doit +225 05 13 41 93 98 ?",
                driver=driver,
                history=[{"question": "Solde 0513419398 ?", "answer": "Précisez."}],
            )
            prompt = preview["payload"]
            self.assertEqual(prompt["question"], "Combien doit " + expected + " ?")
            self.assertEqual(
                prompt["history"][0]["question"], "Solde " + expected + " ?"
            )
            self.assertEqual(prompt["close"]["focus"], [driver or "LBP-10"])
            for secret in ("0513419398", "05 13 41 93 98", "_phoneAliases"):
                self.assertNotIn(secret, json.dumps(preview))

    def test_new_number_without_wave_history_never_enters_public_close(self):
        state = run.fresh()
        roster = (DATA / "drivers.csv").read_text(encoding="utf-8-sig")
        state["files"]["drivers.csv"] = roster.replace("05 13 41 93 98", "0700000001")
        preview = self.preview(state, "Solde du 00225 07-00-00-00-01 ?")
        self.assertEqual(preview["payload"]["question"], "Solde du LBP-10 ?")
        with patch.object(run, "load", return_value=state):
            public = run.view("/api")
        self.assertNotIn("_phoneAliases", public)
        self.assertNotIn("0700000001", json.dumps([public, preview]))
        initial = run.management_report(state)
        internal = run.management_report(state, for_assistant=True)
        aliases = internal.pop("_phoneAliases")
        self.assertNotIn("0513419398", aliases)
        self.assertEqual(aliases["0700000001"], "LBP-10")
        self.assertEqual(initial, internal)


class ContactAdviceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.data = {
            "rev": 0,
            "lang": "en",
            "analyze": True,
            "question": "Can I remind LBP-05?",
        }
        cls.focused = assistant.prepare(cls.report, cls.data)
        cls.fleet = assistant.prepare(
            cls.report, dict(cls.data, question="Who can I remind?")
        )

    def render(self, text, prepared):
        return citations.render({"answer": text, "links": []}, *prepared)

    def test_held_debt_cannot_be_demanded_even_with_correct_evidence(self):
        for text in (
            "Yes. Send a payment reminder to LBP-05 for {{LBP-05.balance}} FCFA.",
            "Oui, vous pouvez relancer LBP-05 pour {{LBP-05.balance}} FCFA.",
            "Réclamez le paiement maintenant [draft-LBP-05].",
            "You may ask for payment [LBP-05].",
            "You should contact LBP-05 for payment [LBP-05].",
            "LBP-05 is eligible for a reminder [LBP-05].",
            "Relance autorisée [LBP-05].",
            "Vous pouvez lui demander de payer [LBP-05].",
            "LBP-05 peut être relancé [LBP-05].",
            "LBP-05 can be reminded today [LBP-05].",
            "You can send a reminder now [case1].",
        ):
            with (
                self.subTest(text=text),
                self.assertRaisesRegex(citations.Unverified, "not eligible"),
            ):
                self.render(text, self.focused)

    def test_check_each_recipient_on_a_fleet_answer(self):
        for text in (
            "Send payment reminders to LBP-09 and LBP-18 [view-overdue].",
            "Relancez LBP-05 et LBP-18 [view-verify].",
            "You may remind LBP-07 now [LBP-07].",
            "LBP-12 is eligible for payment reminders [LBP-12].",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text, self.fleet)
        for text in (
            "You can remind LBP-09 [LBP-09] but not LBP-05 [LBP-05].",
            "Relancez LBP-09 [LBP-09]. Demandez une preuve à LBP-05 [LBP-05].",
            "You may contact LBP-05 for proof. Do not request payment [LBP-05].",
            "Ne relancez pas LBP-05. Demandez uniquement un justificatif [LBP-05].",
            "Relancez LBP-05 uniquement pour obtenir un justificatif [draft-LBP-05].",
            "You may send LBP-05 a reminder asking for proof only [draft-LBP-05].",
        ):
            self.render(text, self.fleet)

    def test_reassess_permission_on_current_snapshot(self):
        state = run.fresh()
        state["decisions"]["claim05"] = {"outcome": "reject", "note": "Unverified"}
        clear = assistant.prepare(run.management_report(state), self.data)
        text = "You may send a payment reminder to LBP-05 [draft-LBP-05]."
        self.render(text, clear)
        with self.assertRaises(citations.Unverified):
            self.render(text, self.focused)

    def test_pause_overrides_proof_only_status(self):
        state = run.fresh()
        state["followUps"] = {"LBP-05": {"date": "2027-02-25", "note": "Away"}}
        prepared = assistant.prepare(run.management_report(state), self.data)
        for text in (
            "Demandez uniquement un justificatif [LBP-05].",
            "Contact LBP-05 now [LBP-05].",
            "Ask for evidence [LBP-05].",
            "You may still send LBP-05 a reminder [LBP-05].",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text, prepared)
        self.render("Contact is paused until {{followUp-LBP-05.date}}.", prepared)

    def test_bad_advice_is_replaced_only_after_model_correction(self):
        def reply(text):
            return {
                "answer": text,
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }

        wrong = reply("Send a payment reminder to LBP-05 [LBP-05].")
        right = reply("Ask only for proof. Do not request payment [LBP-05].")
        with patch.object(assistant, "generate", side_effect=[wrong, right]) as model:
            result = assistant.answer(self.report, self.data)
        self.assertEqual(model.call_count, 2)
        self.assertIn("not eligible", model.call_args.args[0]["validationFeedback"])
        self.assertEqual(
            result["answer"], "Ask only for proof. Do not request payment [1]."
        )
        self.assertEqual(result["citations"], ["LBP-05"])
