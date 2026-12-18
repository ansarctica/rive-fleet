"""Exercise the same ledger answers locally and in one online turn."""

import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

import run
from app import answers, assistant, citations, operations


class AnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def local(self, question, lang="en", driver="", report=None):
        data = {"question": question, "lang": lang, "driver": driver, "rev": 0}
        report = report or self.report
        with patch.object(assistant, "generate", side_effect=AssertionError):
            result = assistant.answer(report, data)
            self.assertEqual(result["route"], "ledger")
            self.assertEqual(result, assistant.preview(report, data))
        self.assertNotIn("model", result)
        return result["answer"], {(v["type"], v["id"]) for v in result["links"]}

    def test_partial_amounts_and_link_identity_in_both_scopes(self):
        for driver in ("", "LBP-09"):
            text, links = self.local("Explain Koffi Arsène’s balance", driver=driver)
            self.assertIn("85,000 FCFA", text)
            self.assertIn("3,000 FCFA [2] covered, 8,000 FCFA [2] still due", text)
            self.assertEqual(
                links,
                {
                    ("driver", "LBP-09"),
                    ("charge", "LBP-09|2027-02-02"),
                    ("pay", "T_G2MS5OE6PZ5SU0"),
                },
            )
        text, _ = self.local("Explique ce solde", "fr", "LBP-07")
        self.assertIn("avoir de 30 000", text)

    def test_all_funders_and_changed_close(self):
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {"driver": "LBP-09", "amount": 1000, "at": state["cutoff"], "ref": "MORE"},
        )
        text, links = self.local(
            "Explique le solde de LBP-09", "fr", report=run.management_report(state)
        )
        self.assertIn("84 000 FCFA", text)
        self.assertIn("4 000 FCFA [2] couverts, 7 000 FCFA", text)
        self.assertEqual(
            {i for t, i in links if t == "pay"}, {"T_G2MS5OE6PZ5SU0", "CASH-MORE"}
        )

    def test_no_projection_post_or_credit_mislabeled_as_debt(self):
        before = deepcopy(self.report)
        data = {"question": "What if LBP-11 pays 20000?", "lang": "en", "rev": 0}
        result = assistant.answer(self.report, data)
        self.assertTrue(result["hypothetical"])
        self.assertIn("46,000 FCFA", result["answer"])
        self.assertIn("2,000 FCFA", result["answer"])
        self.assertEqual(result["route"], "ledger")
        self.assertEqual(self.report, before)
        text, links = self.local("Si LBP-11 verse 100 000 F ?", "fr")
        self.assertIn("avoir de 34 000", text)
        self.assertEqual(sum(t == "charge" for t, _ in links), 6)
        text, links = self.local("What if LBP-07 pays 1?")
        self.assertIn("30,001 FCFA", text)
        self.assertEqual(links, {("driver", "LBP-07")})
        state = dict(run.fresh(), cutoff="2027-02-02T08:00")
        text, links = self.local(
            "If LBP-09 pays 35000?", report=run.management_report(state)
        )
        self.assertIn("Opening debt", text)
        self.assertIn(("charge", "LBP-09|opening"), links)

    def test_wallet_must_reconcile_before_a_shortcut_is_offered(self):
        text, links = self.local("Reconcile the Wave wallet")
        self.assertEqual(links, {("view", "data"), ("view", "wave")})
        for amount in ("5,502,210", "3,819,000", "433,210", "42,790"):
            self.assertIn(amount, text)
        self.assertIn("433 210", self.local("Rapproche le portefeuille Wave", "fr")[0])
        for key in ("net", "fees", "gaps", "opening"):
            report = deepcopy(self.report)
            report["wallet"][key] += 1
            data = {"question": "Reconcile the Wave wallet", "lang": "en", "rev": 0}
            preview = assistant.preview(report, data)
            self.assertNotIn("wallet", preview["payload"].get("reports", {}))

    def test_blocked_totals_deduplicate_a_held_and_deferred_driver(self):
        state = dict(
            run.fresh(),
            followUps={
                code: {"date": "2027-02-25", "note": "Private"}
                for code in ("LBP-05", "LBP-09")
            },
        )
        text, links = self.local(
            "Who is blocked today and why?", report=run.management_report(state)
        )
        self.assertIn("135,000 FCFA", text)
        self.assertIn("186,000 FCFA", text)
        self.assertEqual(text.count("LBP-05"), 1)
        self.assertNotIn("Private", text)
        self.assertIn(("followUp", "LBP-05"), links)
        self.assertIn(("issue", "claim05"), links)

    def test_no_shortcuts_for_ambiguous_or_dependent_questions(self):
        for question, options in (
            ("Explain Yao's balance", {}),
            ("Explain LBP-09's balance", {"driver": "LBP-11"}),
            ("Explain LBP-09's balance after a refund", {}),
            ("Reconcile the Wave wallet", {"driver": "LBP-05"}),
            ("Reconcile the Wave wallet excluding Monday", {}),
            ("Who is on hold for missing deposits?", {}),
            ("Who is blocked?", {"includeText": True}),
            (
                "What if LBP-11 pays 20000?",
                {"history": [{"question": "Why?", "answer": "Check first."}]},
            ),
            ("What if LBP-11 pays 20000?", {"investigate": True}),
        ):
            data = dict(question=question, rev=0, lang="en", **options)
            self.assertIn("payload", assistant.preview(self.report, data), question)

    def test_model_chooses_report_but_cannot_alter_it(self):
        data = {"question": "Did Koffi pay after leaving?", "lang": "en", "rev": 0}
        preview = assistant.preview(self.report, data)
        self.assertIn("later", preview["payload"]["reports"])
        reply = {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "answer": "Yes [LBP-09].\n\n{{report.later}}",
            "links": [],
        }
        with patch.object(assistant, "generate", return_value=reply) as gen:
            result = assistant.answer(self.report, data)
        self.assertEqual(gen.call_count, 1)
        self.assertEqual(gen.call_args.args[0], preview["payload"])
        self.assertEqual(result["answer"].count("10,000 FCFA"), 2)
        self.assertEqual(
            {v["id"] for v in result["links"] if v["type"] == "pay"},
            {"T_BV1WB2EHKEUPAL", "T_G2MS5OE6PZ5SU0"},
        )
        for invalid in (
            "{{report.wallet}}",
            "-{{report.later}}",
            "{{report.later}} FCFA",
            "{{report.later}}\n{{report.later}}",
        ):
            with self.assertRaises(citations.Unverified):
                answers.expand(invalid, preview["payload"]["reports"])

    def test_deduplication_keeps_every_distinct_binding(self):
        data = {
            "question": "Which charge is partly covered?",
            "driver": "LBP-09",
            "lang": "en",
        }
        payload, targets = assistant.prepare(self.report, data)
        reports = payload["reports"]
        day = "charge-LBP-09-2027-02-02"
        prose = (
            "On {{" + day + ".day}}, {{" + day + ".covered}} FCFA was covered. "
            "{{" + day + ".unpaid}} FCFA remains due."
        )
        request = "\n{{report.partial}}"
        incomplete = answers.expand(prose + request, reports)
        self.assertIn("{{receipt1.at}}", incomplete)
        self.assertEqual(incomplete.count(".covered}}"), 1)
        date_only = "Open the receipt from {{receipt1.at}}."
        distinct = answers.expand(date_only + request, reports)
        self.assertEqual(distinct.count("{{receipt1.at}}"), 1)
        self.assertIn(".unpaid}}", distinct)
        complete = prose + " Receipt dated {{receipt1.at}}."
        expanded = answers.expand(complete + request, reports)
        self.assertEqual(expanded, complete)
        _, refs = citations.render({"answer": expanded, "links": []}, payload, targets)
        self.assertEqual(refs, [day, "receipt1"])

    def test_report_layout_variants_never_authorize_new_values(self):
        payload, targets = assistant.prepare(
            self.report,
            {
                "question": "Did Koffi pay after leaving?",
                "lang": "en",
                "rev": 0,
            },
        )
        reports = payload["reports"]
        for marker in ("{{report.later}}", "[report.later]", "[report.later]."):
            answer = answers.expand("Yes [LBP-09]. " + marker, reports)
            text, refs = citations.render(
                {"answer": answer, "links": []}, payload, targets
            )
            self.assertEqual(text.count("10,000 FCFA"), 2)
            self.assertEqual(len(refs), 3)
        for bad in (
            "[report.wallet]",
            "Minus [report.later]",
            "[report.later] FCFA",
            "Today. [report.later]\n{{report.later}}",
        ):
            with self.assertRaises(citations.Unverified):
                answers.expand(bad, reports)
        altered = answers.expand("Koffi owes 1 FCFA. [report.later]", reports)
        with self.assertRaises(citations.Unverified):
            citations.render({"answer": altered, "links": []}, payload, targets)

    def test_already_named_payments_stay_once_and_the_cutoff_survives(self):
        payload, targets = assistant.prepare(
            self.report,
            {
                "question": "Did Koffi pay after leaving?",
                "lang": "en",
                "rev": 0,
            },
        )
        template = (
            "LBP-09 paid {{receipt17.amount}} FCFA on {{receipt17.at}} "
            "and {{receipt99.amount}} FCFA on {{receipt99.at}}. [report.later]"
        )
        text, refs = citations.render(
            {"answer": answers.expand(template, payload["reports"]), "links": []},
            payload,
            targets,
        )
        self.assertEqual(text.count("10,000 FCFA"), 2)
        self.assertIn("2027-02-10", text)
        self.assertEqual(refs, ["receipt17", "receipt99", "LBP-09"])

    def test_only_include_the_missing_part_of_a_projection(self):
        payload, targets = assistant.prepare(
            self.report,
            {
                "question": "What if LBP-11 pays 20000?",
                "lang": "en",
                "rev": 0,
            },
        )
        template = (
            "If LBP-11 paid {{LBP-11.scenario.amount}} FCFA, "
            "{{LBP-11.scenario.due}} FCFA would remain due. {{report.projection}}"
        )
        text, refs = citations.render(
            {"answer": answers.expand(template, payload["reports"]), "links": []},
            payload,
            targets,
        )
        self.assertEqual(text.count("46,000"), 1)
        self.assertIn("2,000 FCFA", text)
        self.assertEqual(len(refs), 3)

    def test_contact_limits_follow_the_desk_even_when_a_hold_and_a_pause_overlap(self):
        data = {"question": "May I contact LBP-05?", "lang": "en", "rev": 0}
        allowed = "You may ask for proof. Payment reminders are on hold [LBP-05]."
        for paused in (False, True):
            state = run.fresh()
            if paused:
                state["followUps"] = {"LBP-05": {"date": "2027-02-25", "note": "Away"}}
            payload, targets = assistant.prepare(run.management_report(state), data)

            def check(text, payload=payload, targets=targets):
                return citations.render({"answer": text, "links": []}, payload, targets)

            if paused:
                check("No contact until {{followUp-LBP-05.date}}.")
                with self.assertRaises(citations.Unverified):
                    check(allowed)
            else:
                check(allowed)
                for text in (
                    "The payment is under review, so contact is not allowed.",
                    "Aucun contact.",
                    "Tout contact est interdit.",
                ):
                    with self.assertRaises(citations.Unverified):
                        check(text + " [LBP-05]")

    def test_single_day_can_complete_a_date_label_without_losing_validation(self):
        data = {
            "question": "Which charge is partly covered?",
            "driver": "LBP-09",
            "lang": "en",
        }
        payload, targets = assistant.prepare(self.report, data)
        for phrase in ("The partially covered day is ", "On the partly covered day, "):
            template = (
                "LBP-09 still owes {{LBP-09.balance}} FCFA. "
                + phrase
                + "{{report.partial}}"
            )
            raw = {"answer": answers.expand(template, payload["reports"]), "links": []}
            text, refs = citations.render(raw, payload, targets)
            self.assertIn("3,000 FCFA", text)
            self.assertIn("8,000 FCFA", text)
            self.assertEqual(refs, ["LBP-09", "charge-LBP-09-2027-02-02", "receipt1"])
        for bad in (
            "-{{report.partial}}",
            "Day is {{report.partial}} FCFA",
            "Day is {{report.partial}}\n{{report.partial}}",
        ):
            with self.assertRaises(citations.Unverified):
                answers.expand(bad, payload["reports"])
        raw = {
            "answer": answers.expand("Day is {{report.partial}}", payload["reports"]),
            "links": [],
        }
        with self.assertRaises(citations.Unverified):
            citations.render(
                raw, payload, {k: v for k, v in targets.items() if k != "receipt1"}
            )

    def test_join_only_identical_running_investigations_and_forget_completed_jobs(self):
        slots = threading.BoundedSemaphore(1)
        request = {
            "question": "Tell me about this balance",
            "lang": "en",
            "rev": 0,
            "driver": "LBP-09",
        }
        ready, joined, finish = (threading.Event() for _ in range(3))

        class ObservableFuture(Future):
            def result(self, timeout=None):
                joined.set()
                return super().result(timeout=5)

        def generate(*args, **settings):
            ready.set()
            self.assertTrue(finish.wait(5))
            return dict(settings, answer="Check [LBP-09].", links=[])

        def ask(workspace="desk", **changes):
            return assistant.answer(
                self.report, request | changes, slots=slots, workspace=workspace
            )

        with (
            patch.object(assistant, "Future", ObservableFuture),
            patch.object(assistant, "generate", side_effect=generate) as model,
            ThreadPoolExecutor(2) as pool,
        ):
            first = pool.submit(ask)
            try:
                self.assertTrue(ready.wait(5))
                second = pool.submit(ask)
                self.assertTrue(joined.wait(5))
                for change in (
                    {"lang": "fr"},
                    {"workspace": "other"},
                    {"rev": 1},
                    {"driver": ""},
                    {"includeText": True},
                    {"screen": "account"},
                    {"history": [{"question": "Why?", "answer": "Check."}]},
                ):
                    with self.assertRaises(assistant.Failure) as error:
                        ask(**change)
                    self.assertEqual(error.exception.code, "busy")
                self.assertEqual(ask(question="Balance?")["route"], "ledger")
            finally:
                finish.set()
            self.assertEqual(first.result(), second.result())
            self.assertEqual(model.call_count, 1)
            ask()
            self.assertEqual(model.call_count, 2)
