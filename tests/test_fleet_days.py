"""Daily evidence is computed on the current snapshot and chosen by the analyst."""

import unittest
from unittest.mock import patch

from analytics_live import CASES, check, fixture

from app import assistant, period_analysis, periods


def query(question, lang="en", **options):
    return dict(question=question, lang=lang, rev=0, analyze=True, **options)


class FleetDayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fixture("leaders")

    def test_analyst_can_choose_daily_evidence_with_matching_sources(self):
        for name, key, conclusion, expected in (
            (
                "rolling",
                "rankfares",
                "LBP-05 leads in recorded fares [LBP-05].",
                (16, 22),
            ),
            (
                "crosscheck_peak",
                "daypeaks",
                "The dates are different [day-2027-02-08].",
                (8, 13),
            ),
            (
                "undercoverage",
                "coverage",
                "No, there are missing observations [day-2027-02-14].",
                (14,),
            ),
        ):
            with self.subTest(name=name):
                data = query(CASES[name].question)
                preview = assistant.preview(self.report, data)
                self.assertIn(key, preview["payload"]["periodAnalysis"])
                self.assertIn("access", preview)
                reply = {
                    "answer": conclusion + "\n\n{{report." + key + "}}",
                    "links": [],
                    "model": assistant.MODEL,
                    "reasoning": assistant.REASONING,
                }
                with patch.object(
                    assistant, "generate", return_value=reply
                ) as generate:
                    result = assistant.answer(self.report, data)
                    generate.assert_called_once()
                    self.assertEqual(generate.call_args.args[0], preview["payload"])
                self.assertEqual(check(name, self.report, result), [])
                for day in expected:
                    self.assertIn(
                        {"type": "day", "id": f"2027-02-{day:02d}"}, result["links"]
                    )

    def test_today_can_confirm_the_rolling_end_but_never_override_a_conflict(self):
        payload, _ = assistant.prepare(self.report, query("What period?"))
        for text in (
            "the past seven days including today",
            "les sept derniers jours, y compris aujourd’hui",
            "les 7 derniers jours, aujourd'hui inclus",
            "les sept derniers jours, en comptant aujourd’hui",
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    periods.resolve(dict(payload, question=text)),
                    ("2027-02-16", "2027-02-22"),
                )
        for text in (
            "last seven days excluding today",
            "last seven days, counting today and yesterday",
            "last seven days before today",
            "les sept derniers jours, sans compter aujourd’hui",
            "les 7 derniers jours, aujourd’hui inclus, sauf vendredi",
            "past 40 days including today",
        ):
            with self.subTest(text=text):
                self.assertIsNone(periods.resolve(dict(payload, question=text)))

    def test_rolling_calendar_words_and_non_calendar_exclusions(self):
        payload, _ = assistant.prepare(self.report, query("Which days?"))
        english = [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
        ]
        french = [
            "un",
            "deux",
            "trois",
            "quatre",
            "cinq",
            "six",
            "sept",
            "huit",
            "neuf",
            "dix",
        ]
        for n, (en, fr) in enumerate(zip(english, french), start=1):
            for text in (
                "last one day" if n == 1 else f"last {en} days",
                "un dernier jour" if n == 1 else f"{fr} derniers jours",
            ):
                with self.subTest(text=text):
                    self.assertEqual(
                        periods.resolve(dict(payload, question=text)),
                        (f"2027-02-{23 - n:02d}", "2027-02-22"),
                    )
                    self.assertTrue(periods.restricted(text))
        for text in (
            "last five working days",
            "last three full days",
            "last three or four days",
            "three days ago",
            "les trois derniers jours ouvrés",
            "les quatre derniers jours de service",
            "les cinq derniers jours complets",
            "les vingt-deux derniers jours",
            "les deux ou trois derniers jours",
        ):
            with self.subTest(text=text):
                self.assertIsNone(periods.resolve(dict(payload, question=text)))
                self.assertTrue(periods.restricted(text))
        for question in (
            "Chart daily trips over the last three days.",
            "Trace les courses par jour sur les trois derniers jours.",
        ):
            with self.subTest(question=question):
                prompt = assistant.preview(self.report, query(question))["payload"]
                series = prompt["periodAnalysis"]["dailytrips"]
                self.assertEqual(
                    [r["day"] for r in series],
                    ["2027-02-20", "2027-02-21", "2027-02-22"],
                )
                self.assertIsNone(series[-1]["trips"])

    def test_french_calculations_are_bounded_and_do_not_use_future_events(self):
        def preview(q):
            return assistant.preview(self.report, query(q, "fr"))["payload"]

        p = preview(
            "Trace le top 5 des chauffeurs par recettes sur les sept derniers jours, y compris aujourd’hui."
        )
        self.assertEqual(p["charts"]["rankfares"]["rows"][0]["value"], 275700)
        self.assertIn("Relevés Yango arrêtés au", p["reports"]["rankfares"])
        p = preview(
            "Compare les pics de recettes brutes et de versements nets par jour pour la flotte du 15 au 21 février."
        )
        self.assertEqual(
            p["periodAnalysis"]["daypeaks"],
            {
                "grossFares": [{"day": "2027-02-15", "grossFares": 719600}],
                "netReceived": [{"day": "2027-02-20", "netReceived": 297000}],
            },
        )
        self.assertNotIn("charts", p)
        p = preview(
            "Le 14 février, combien de courses pour la flotte ? Précise les affectations et les données manquantes."
        )
        self.assertEqual(p["periodAnalysis"]["coverage"]["observedDays"], 5)
        self.assertIn("Activité inconnue", p["reports"]["coverage"])

    def test_every_tie_survives_and_missing_is_distinct_from_observed_zero(self):
        payload, _ = assistant.prepare(
            self.report, query(CASES["crosscheck_peak"].question)
        )
        facts = payload["close"]
        first, last = "2027-02-13", "2027-02-14"
        facts["chargesByDay"][first].update(observedDays=0, trips=0, grossFares=0)
        facts["chargesByDay"][last].update(observedDays=1, trips=0, grossFares=0)
        facts["collectionsByDay"][first]["netReceived"] = 0
        summary, _, _ = period_analysis.build(payload, first, last)
        self.assertEqual(
            summary["daypeaks"]["grossFares"], [{"day": last, "grossFares": 0}]
        )
        self.assertEqual(
            [r["day"] for r in summary["daypeaks"]["netReceived"]], [first, last]
        )
        payload["question"] = CASES["undercoverage"].question
        summary, reports, _ = period_analysis.build(payload, first, first)
        self.assertNotIn("trips", summary["coverage"])
        self.assertIn("No Yango records", reports["coverage"])
        summary, _, _ = period_analysis.build(payload, last, last)
        self.assertEqual(summary["coverage"]["trips"], 0)

    def test_scopes_and_filtered_comparisons_defer_to_the_analyst(self):
        for name in ("undercoverage", "crosscheck_peak", "rolling"):
            question = CASES[name].question
            for data in (
                query(question, driver="LBP-09"),
                query(question + " Only active drivers."),
            ):
                self.assertNotIn(
                    "periodAnalysis", assistant.preview(self.report, data)["payload"]
                )
