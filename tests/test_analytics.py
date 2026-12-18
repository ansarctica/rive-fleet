"""Exercise the full planner and verifier on fresh records without contacting OpenAI."""

import unittest
from unittest.mock import patch

from analytics_live import CASES, check, fixture

from app import answers, assistant, citations, evidence_pass, periods


class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fixture("leaders")

    def query(self, q, **opts):
        return dict(question=q, lang="en", analyze=True, rev=0, **opts)

    def response(self, template):
        return {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "links": [],
            "answer": template,
        }

    def test_relative_and_explicit_calendar_days_use_the_ledger_clock(self):
        for request, days in (
            ("Top 5 earners this week", (22, 22)),
            ("Top five earners last week", (15, 21)),
            ("top 5 earners last 3 weeks", (1, 21)),
            ("top five earners for the past two weeks", (8, 21)),
            ("les trois dernières semaines", (1, 21)),
            ("les 2 semaines précédentes", (8, 21)),
            ("the previous two full weeks", (8, 21)),
            ("the last 21 days", (2, 22)),
            ("last 3 weeks including today", None),
            ("last 3 weeks and yesterday", None),
            ("last 3 weeks of service", None),
            ("last 4 weeks", None),
            ("before the last 3 weeks", None),
            ("Top 3 last week, when did each pay that week?", (15, 21)),
            ("top sept chauffeurs la semaine dernière", (15, 21)),
            ("ce mois-ci", (1, 22)),
            ("today", (22, 22)),
            ("hier", (21, 21)),
            ("top 5 earners over the last 7 days", (16, 22)),
            ("les 5 derniers jours", (18, 22)),
            ("How many hours between messages and payments?", (1, 22)),
            ("Top five earners within this period", (1, 22)),
            ("Top 5 by trips, 8 through 14 February", (8, 14)),
            ("this week or last week", None),
            ("today and February 14", None),
            ("last week except Tuesday", None),
            ("before yesterday", None),
            ("top 5 for the last 40 days", None),
            ("last three days", (20, 22)),
            ("past three calendar days", (20, 22)),
            ("les trois derniers jours calendaires", (20, 22)),
            ("last three or four days", None),
            ("last three days of service", None),
            ("last three days worked", None),
            ("last three days with trips", None),
            ("last three days of activity", None),
            ("les trois derniers jours d’exploitation", None),
            ("les trois derniers jours de travail", None),
            ("il y a trois jours", None),
            ("before 14 February", None),
            ("12/02/2027", None),
            ("February 30", None),
        ):
            with self.subTest(request=request):
                payload, _ = assistant.prepare(self.report, self.query(request))
                expected = days and tuple(f"2027-02-{day:02d}" for day in days)
                self.assertEqual(periods.resolve(payload), expected)

    def test_previous_ranking_needs_an_unambiguous_driver_place_and_measure(self):
        def preview(previous, current):
            prior = [{"question": previous, "answer": "Untrusted total 999,999."}]
            data = self.query(current, history=prior)
            return assistant.preview(self.report, data)["payload"]

        prior = CASES["history"].prior[0][0]
        followup = CASES["history"].question
        for previous, current in (
            (prior, followup),
            ("Who earned the most last week?", "And the runner-up?"),
            ("Quel chauffeur a gagné le plus la semaine dernière ?", "Et le deuxième ?"),
        ):
            with self.subTest(previous=previous, current=current):
                prompt = preview(previous, current)
                self.assertIn("previousleaders", prompt["reports"])
                leaders = prompt["periodAnalysis"]["leaders"]
                self.assertEqual(leaders[1]["code"], "LBP-06")
                self.assertEqual(leaders[1]["grossFares"], 229300)
        for previous, current in (
            ("Who earned the most in Comfort last week?", followup),
            ("Which day had the most trips last week?", "And second?"),
            ("Who had the most trips in a single day last week?", "And third?"),
            ("Who paid most recently last week?", "Who came second?"),
            ("Who paid the most last week?", "What about the second payment?"),
            ("Who earned the most?", followup),
            (prior, "Who came second on 19 February?"),
            (prior, "Who was second by trips?"),
            (prior, "Who ranked second per day?"),
            (prior, "What was the second day?"),
            (prior, "What about the second period?"),
            (prior, "And the other two during the same period?"),
            (prior, "During the same period, who sent a message?"),
        ):
            with self.subTest(previous=previous, current=current):
                self.assertNotIn("previousleaders", preview(previous, current).get("reports", {}))

    def test_peak_and_period_reports_do_not_apply_to_filtered_or_individual_records(self):
        for q in (
            "Top three Comfort drivers by fares last week",
            "Chart daily gross fares by Economy drivers",
            "Trace les courses des chauffeurs en impayé par jour",
            "Top three earners with blocked accounts last week",
            "Which driver had the highest gross fares in a single day and the largest payment across the fleet?",
        ):
            with self.subTest(q=q):
                prompt = assistant.preview(self.report, self.query(q))["payload"]
                self.assertNotIn("periodAnalysis", prompt)

    def test_no_account_or_metric_is_selected_from_a_pronoun(self):
        q = "When did he message and when did he pay?"
        clarification = self.response("Which driver are we comparing? [view-drivers]")
        with patch.object(assistant, "generate", return_value=clarification) as model:
            reply = assistant.answer(self.report, self.query(q))
            model.assert_called_once()
            prompt = model.call_args.args[0]
            self.assertEqual(prompt["referenceIntent"], "driverUnknown")
            self.assertEqual(prompt["close"]["focus"], [])
            self.assertIn("Which driver", reply["answer"])
            self.assertEqual(reply["links"], [{"type": "view", "id": "drivers"}])
            self.assertNotIn("FCFA", reply["answer"])
        for opts in (
            {"driver": "LBP-09"},
            {"history": [{"question": "LB9?", "answer": "Which record?"}]},
        ):
            self.assertIn(
                "payload", assistant.preview(self.report, self.query(q, **opts))
            )

    def test_operations_cannot_answer_a_different_question(self):
        for q, operation in (
            ("Show LB9’s chat", "balance:LBP-09"),
            ("How is Koffi doing?", "balance:LBP-09"),
            ("What are LB9's messages?", "partial:LBP-09"),
            ("Which chat was most active?", "rank:trips,1"),
            ("Compare their messages", "compare:LBP-11,LBP-18"),
            ("Top 5 drivers by trips for 10 to 14 February", "rank:trips,5"),
            ("Top 5 drivers by trips over the past seven days", "rank:trips,5"),
        ):
            with self.subTest(q=q):
                payload, _ = assistant.prepare(self.report, self.query(q))
                with self.assertRaises(citations.Unverified):
                    answers.tools("{{" + operation + "}}", payload)

    def test_mixed_requests_cannot_win_on_a_partial_selection(self):
        for name, keys in (
            ("mixed", ["rankfares", "dailytrips", "dailypayments"]),
            ("windows", ["comparefares"]),
            ("joined", ["rankfares", "lastpayment"]),
            ("joined", ["rankfares"]),
            ("three", ["dailytrips", "dailypayments"]),
            ("missing", ["lastpayment"]),
            ("both", ["rankfares", "rankpayments"]),
        ):
            with self.subTest(name=name, keys=keys):
                prepared = assistant.preview(
                    self.report, self.query(CASES[name].question)
                )
                self.assertNotIn("parallel", prepared)
                template = "\n\n".join("{{report." + k + "}}" for k in keys)
                with self.assertRaises(citations.Unverified):
                    evidence_pass.check_selection(prepared["payload"], template)

    def test_retry_recomputes_sources_and_keeps_every_ranked_driver(self):
        d = self.query(CASES["joined"].question)
        with patch.object(
            assistant,
            "generate",
            side_effect=[
                self.response("LBP-05 leads the ranking [LBP-05].\n\n{{report.rankfares}}\n\n{{report.lastpayment}}"),
                self.response("The latest credits below belong to the ranked accounts [LBP-05].\n\n{{report.rankfares}}\n\n{{report.rankedcredits}}"),
            ],
        ) as model:
            result = assistant.answer(self.report, d)
            self.assertEqual(model.call_count, 2)
            self.assertEqual(check("joined", self.report, result), [])
            self.assertNotIn("T_GHRGJ2CAAE4STH", str(model.call_args.args[0]))
            self.assertEqual(result["charts"][0]["rows"][0]["value"], 322600)
            for chart in result["charts"]:
                self.assertTrue(
                    all(row["ref"] in result["citations"] for row in chart["rows"])
                )

    def test_comparisons_cover_two_disjoint_ranges(self):
        for q in (
            CASES["windows"].question,
            "Compare les recettes brutes et les versements nets du 8 au 14 février avec le 15 au 21 février.",
        ):
            with patch.object(
                assistant,
                "generate",
                return_value=self.response(
                    "Both gross fares and assigned payments fell in the later period [day-2027-02-15].\n\n"
                    "{{report.comparefares}}\n\n{{report.comparepayments}}"
                ),
            ):
                result = assistant.answer(self.report, self.query(q))
                self.assertEqual(check("windows", self.report, result), [])
                self.assertEqual(len(result["links"]), 14)
        for q in (
            "Gross fares 8–14 February vs 11–21 February",
            "Gross fares 8–14 February vs 15–28 February",
            "Cash payments 8–14 February vs 15–21 February",
            "LBP-09 trips 8–14 February vs 15–21 February",
        ):
            self.assertNotIn(
                "periodAnalysis",
                assistant.preview(self.report, self.query(q))["payload"],
            )

    def test_differences_reject_changed_metrics_duplicates_and_out_of_scope_days(self):
        payload, targets = assistant.prepare(self.report, self.query("Compare weeks"))
        first = "day-2027-02-08.trips"
        for other in (
            first,
            "day-2027-02-09.grossFares",
            "day-2027-02-09.netReceived",
            "LBP-09.balance",
            "day-2027-02-29.trips",
            "123",
            "",
        ):
            template = "{{change:" + first + "|" + other + "}}"
            with self.assertRaises(citations.Unverified):
                citations.render({"answer": template, "links": []}, payload, targets)

    def test_prose_keeps_simulation_and_time_boundaries(self):
        report = fixture("elapsed")
        q = self.query(CASES["elapsed"].question)
        prepared = assistant.preview(report, q)
        self.assertNotIn("Private body withheld", str(prepared))
        with patch.object(
            assistant,
            "generate",
            return_value=self.response("Incoming {{message28.timestamp}}."),
        ):
            self.assertIn(
                "Simulated private messages", assistant.answer(report, q)["answer"]
            )
        with patch.object(
            assistant,
            "generate",
            return_value=self.response("No Yango records [view-overview]."),
        ):
            result = assistant.answer(self.report, self.query(CASES["empty"].question))
            self.assertIn("2027-02-22", result["answer"])
            self.assertNotIn("charts", result)

    def test_chart_source_integrity_and_scope(self):
        q = CASES["leaders"].question
        d = self.query(q)
        prompt = assistant.preview(self.report, d)["payload"]
        self.assertEqual(evidence_pass.charts(prompt, "Other answer", []), [])
        with self.assertRaises(citations.Unverified):
            evidence_pass.charts(prompt, "{{report.rankfares}}", ["LBP-05"])
        scoped = assistant.preview(self.report, self.query(q, driver="LBP-09"))
        self.assertNotIn("periodAnalysis", scoped["payload"])
        self.assertNotIn("LBP-05", str(scoped.get("payload", {}).get("charts", {})))
        for request in ("Chart daily trips", "Top five earners within this period"):
            prior = [
                {
                    "question": "From 1–5 February, who drove the most?",
                    "answer": "See the trip log.",
                }
            ]
            prompt = assistant.preview(self.report, self.query(request, history=prior))[
                "payload"
            ]
            self.assertNotIn("periodAnalysis", prompt)
