"""Fleet reports against the fictional management close. No model calls."""

import unittest
from copy import deepcopy

import run
from app import answers, assistant, citations, period_analysis


def day(n):
    return f"2027-02-{n:02d}"


class PeriodAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def setUp(self):
        self.payload, self.targets = assistant.prepare(
            self.report, {"question": "What does the fleet show?", "lang": "en"}
        )
        self.facts = self.payload["close"]

    def build(self, question, first, last):
        self.payload["question"] = question
        return period_analysis.build(self.payload, day(first), day(last))

    def render(self, question, first, last):
        summary, reports, charts = self.build(question, first, last)
        self.assertEqual((summary["from"], summary["to"]), (day(first), day(last)))
        self.assertEqual(set(summary) - {"from", "to"}, reports.keys())
        self.assertLessEqual(charts.keys(), reports.keys())
        self.assertLessEqual(reports.keys(), period_analysis.KEYS)
        templates = "\n\n".join("{{report." + name + "}}" for name in reports)
        text, refs = citations.render(
            {"answer": answers.expand(templates, reports), "links": []},
            self.payload,
            self.targets,
        )
        self.assertNotIn("{{", text)
        for name, chart in charts.items():
            self.assertEqual(
                chart["unit"],
                ("courses" if self.payload["language"] == "fr" else "trips")
                if name.endswith("trips")
                else "FCFA",
            )
            for row in chart["rows"]:
                self.assertIn(row["ref"], refs)
                self.assertIs(type(row["value"]), int)
        return summary, text, set(refs), charts

    def test_rolling_seven_days_includes_cutoff_but_no_invented_earnings(self):
        before = deepcopy(self.facts)
        summary, text, refs, charts = self.render(
            "Who are the top five earners over the last 7 days?", 16, 22
        )
        self.assertEqual(before, self.facts)
        self.assertEqual(set(charts), {"rankfares"})
        expected = [
            ("LBP-05", 275700),
            ("LBP-06", 202200),
            ("LBP-21", 187200),
            ("LBP-01", 187000),
            ("LBP-03", 185100),
        ]
        self.assertEqual(
            [(e["code"], e["grossFares"]) for e in summary["rankfares"]], expected
        )
        self.assertEqual(
            charts["rankfares"]["rows"],
            [{"label": code, "value": value, "ref": code} for code, value in expected],
        )
        self.assertIn(day(16) + " – " + day(21), charts["rankfares"]["title"])
        self.assertIn("Yango records run through " + day(21), text)
        self.assertIn("day-" + day(22), refs)
        self.assertIn("Partial fleet coverage", text)
        self.assertIn("275,700 FCFA", text)
        self.assertEqual(
            {ref for ref in refs if ref.startswith("charge-")},
            {
                c["ref"]
                for a in self.facts["accounts"]
                if a["code"] in dict(expected)
                for c in a["charges"]
                if day(16) <= c["day"] <= day(21) and c.get("trips") is not None
            },
        )

    def test_ties_are_complete_and_second_metric_has_its_own_count(self):
        summary, text, _, charts = self.render(
            "Chart the top 5 drivers by trips and top 2 earners", 8, 14
        )
        self.assertEqual(
            [r["code"] for r in summary["ranktrips"]],
            ["LBP-05", "LBP-07", "LBP-18", "LBP-12", "LBP-19", "LBP-20"],
        )
        self.assertEqual(len(charts["rankfares"]["rows"]), 2)
        self.assertEqual(text.count("100 trips"), 2)
        self.assertIn("Includes ties", text)
        self.assertIn("Missing days", text)

    def test_related_questions_do_not_create_independent_leaderboards(self):
        for question in (
            "Top five earners and when they paid",
            "Top five earners with their trip counts and payments",
            "Top five drivers by their gross fares",
            "Les cinq meilleurs chauffeurs par recettes et leurs versements",
        ):
            with self.subTest(question=question):
                _, reports, _ = self.build(question, 1, 7)
                self.assertEqual(set(reports), {"rankfares"})
        _, reports, _ = self.build(
            "Top five earners this period. Chart trips and net payments by day.", 1, 22
        )
        self.assertEqual(set(reports), {"rankfares", "dailytrips", "dailypayments"})

    def test_payments_follow_posting_dates_and_count_signed_refunds_once(self):
        for first, last, net in [(5, 5, 28000), (5, 6, 28000), (6, 6, 0)]:
            with self.subTest(first=first):
                summary, text, refs, _ = self.render(
                    "Top 20 drivers by net payments", first, last
                )
                totals = {r["code"]: r["netReceived"] for r in summary["rankpayments"]}
                self.assertEqual(totals["LBP-12"], net)
                self.assertIn("less refunds by posting date", text)
                self.assertEqual(
                    {ref for ref in refs if self.targets[ref]["type"] == "pay"},
                    {
                        p["ref"]
                        for p in self.facts["receipts"]
                        if p["code"]
                        and p["kind"] in ("payment", "refund")
                        and not p["unresolved"]
                        and day(first) <= p["at"][:10] <= day(last)
                    },
                )

    def test_french_rank_and_two_day_series_are_independent(self):
        self.payload["language"] = "fr"
        summary, text, refs, charts = self.render(
            "Les cinq meilleurs chauffeurs par recettes brutes et un graphique "
            "quotidien des courses et des versements nets",
            15,
            22,
        )
        self.assertEqual(set(charts), {"rankfares", "dailytrips", "dailypayments"})
        self.assertIn("322 600 FCFA", text)
        self.assertIn("Journée de clôture partielle", text)
        self.assertIn("Données partielles", text)
        self.assertIn("Aucun relevé Yango", text)
        self.assertIsNone(summary["dailytrips"][-1]["trips"])
        self.assertEqual(len(charts["dailytrips"]["rows"]), 7)
        self.assertEqual(
            [r["value"] for r in charts["dailypayments"]["rows"]][-2:], [0, 14000]
        )
        self.assertEqual(
            {ref for ref in refs if ref.startswith("day-")},
            {"day-" + day(i) for i in range(15, 23)},
        )

    def test_empty_activity_and_assigned_postings_are_distinct(self):
        summary, text, _, charts = self.render("Top five earners this week", 22, 22)
        self.assertEqual(summary["rankfares"], [])
        self.assertFalse(charts)
        self.assertIn("No Yango records", text)
        self.assertNotIn("0 FCFA", text)
        summary, text, _, charts = self.render("Top five payers", 21, 21)
        self.assertEqual(summary["rankpayments"], [])
        self.assertFalse(charts)
        self.assertIn("No assigned payments", text)

    def test_zero_recorded_activity_survives_a_missing_day(self):
        self.facts["chargesByDay"][day(2)].update(observedDays=0, grossFares=0)
        self.facts["chargesByDay"][day(3)].update(observedDays=1, grossFares=0)
        summary, text, _, charts = self.render("Plot daily gross fares", 1, 3)
        self.assertEqual(
            [r["grossFares"] for r in summary["dailyfares"]], [665900, None, 0]
        )
        self.assertEqual(
            [r["label"] for r in charts["dailyfares"]["rows"]], [day(1), day(3)]
        )
        self.assertIn("No Yango records", text)
        self.assertEqual(text.count("· 0 FCFA"), 1)

    def test_unsupported_scopes_metrics_and_boundaries_defer(self):
        for q in (
            "LB-9?",
            "What did he say?",
            "Expenses this period",
            "Top 5 days by trips",
            "Bottom 5 drivers by trips",
            "Top five drivers by net earnings",
            "Top 5 payments",
            "Daily Wave payments",
            "Highest daily trip count",
            "Which drivers owe their daily payment rate?",
            "Top five earners each day",
            "Top 4 active drivers by gross fares",
            "Top 3 drivers by gross fares per observed day",
            "Top 21 earners",
            "Chart daily fares for LBP-99",
            "Graphique des recettes par véhicule",
        ):
            with self.subTest(question=q):
                self.assertIsNone(self.build(q, 1, 7))
        self.payload["question"] = "Top 5 earners"
        for first, last in ((None, day(1)), (day(3), day(2)), (day(1), day(23))):
            self.assertIsNone(period_analysis.build(self.payload, first, last))
        for key in (
            "focus",
            "focusVehicles",
            "focusReceipts",
            "scenario",
            "suggestedNames",
            "ambiguousNames",
        ):
            changed = dict(self.payload, close=dict(self.facts, **{key: ["x"]}))
            self.assertIsNone(period_analysis.build(changed, day(1), day(7)))
        self.assertIsNone(
            period_analysis.build(dict(self.payload, scope="LBP-09"), day(1), day(7))
        )
        del self.facts["collectionsByDay"][day(4)]
        self.assertIsNone(self.build("Chart daily collections", 1, 7))

    def test_oversized_tie_is_never_sampled(self):
        self.facts["accounts"] = [
            {"code": f"D{i}", "charges": [{"day": day(2), "trips": 5, "ref": f"r{i}"}]}
            for i in range(21)
        ]
        self.assertIsNone(self.build("Top 5 drivers by trips", 1, 7))
