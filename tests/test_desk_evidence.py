"""An authentic figure alone cannot verify a ranking, interval or assignment."""

import unittest
from unittest.mock import patch

import run
from app import assistant, citations, ledger_brief


class DeskEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def data(self, question, **kw):
        return {"rev": 0, "lang": "en", "question": question, "analyze": True, **kw}

    def reply(self, data, template):
        output = {
            "answer": template,
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=output):
            return assistant.answer(self.report, data)

    def reject(self, data, text):
        with self.assertRaises(assistant.Failure) as failure:
            self.reply(data, text)
        self.assertEqual(failure.exception.code, "unverified")

    def test_wrong_position_with_a_real_account_and_correct_average(self):
        query = self.data("Which driver comes second by gross fares per recorded day?")
        prompt = assistant.preview(self.report, query)["payload"]
        leaders = prompt["close"]["wholeCloseLeaders"]["grossPerDay"]
        self.assertEqual(
            leaders[1],
            {"code": "LBP-20", "value": 36639, "field": "trips-LBP-20.grossPerDay"},
        )
        self.reject(query, "LBP-09 ranks second at {{trips-LBP-09.grossPerDay}} FCFA.")
        reply = self.reply(
            query, "LBP-20 ranks second at {{LBP-20.activity.grossPerDay}} FCFA."
        )
        self.assertEqual(reply["citations"], ["trips-LBP-20"])
        self.assertIn("36,639", reply["answer"])

    def test_whole_close_has_distinct_winners_and_does_not_override_dates(self):
        query = self.data(
            "Is our top earner our biggest payer by net credited payments?"
        )
        self.reject(query, "LBP-05 for both [LBP-05].")
        result = self.reply(
            query,
            "LBP-05 leads gross fares [trips-LBP-05]. LBP-07 leads net payments [history-LBP-07].",
        )
        self.assertEqual(result["citations"], ["trips-LBP-05", "history-LBP-07"])
        for q in (
            "Who was our top earner last week?",
            "Top earner among active drivers?",
            "Top earner excluding the former drivers?",
        ):
            with self.subTest(q):
                close = assistant.preview(self.report, self.data(q))["payload"]["close"]
                self.assertNotIn("wholeCloseLeaders", close)

    def test_ties_and_unobserved_accounts(self):
        rows = []
        for i, value in enumerate([90, 80, 70, 70, 30, 200]):
            rows.append(
                {
                    "code": f"D{i}",
                    "received": value,
                    "activity": {
                        "observedDays": int(value != 200),
                        "grossPerDay": value,
                        "grossFares": value,
                        "trips": 1,
                    },
                }
            )
        leaders = ledger_brief._leaders(rows)
        self.assertEqual([r["value"] for r in leaders["grossFares"]], [90, 80, 70, 70])
        self.assertEqual(leaders["received"][0]["code"], "D5")
        for i in range(4):
            rows.append(dict(rows[0], code=f"D{i + 20}"))
        self.assertNotIn("trips", ledger_brief._leaders(rows))

    def test_claimant_and_payment_need_distinct_sources(self):
        query = self.data(
            "Who has an open claim and can the unidentified payment settle it?"
        )
        first = "LBP-05 has the open claim [case7]."
        second = (
            "The unidentified payment is {{view-unassigned.unresolvedIncoming}} FCFA."
        )
        self.reject(query, first)
        self.reject(query, second)
        result = self.reply(
            query, first + " " + second + " It does not establish a match."
        )
        self.assertEqual(result["citations"], ["case7", "view-unassigned"])

    def test_coverage_dates_require_matching_evidence(self):
        query = self.data(
            "What happened on 14 February across the fleet? Give trips, recorded gross fares, driver-days with Yango data and assigned driver-days."
        )
        answer = "On 14 February we saw {{day-2027-02-14.trips}} trips."
        result = self.reply(query, answer)
        self.assertEqual(result["citations"], ["day-2027-02-14"])
        self.assertIn("2027-02-14", result["answer"])
        self.reject(query, answer.replace("02-14", "02-15"))
        self.reject(
            query, "Only one driver had trips [day-2027-02-14].\n{{report.coverage}}"
        )

    def test_followup_recomputes_same_interval_and_rejects_other_position(self):
        query = self.data(
            "And who came second? Give their gross total and keep the same period.",
            history=[
                {
                    "question": "Who earned the most from 15 to 21 February?",
                    "answer": "LBP-20 was first. LBP-01 was second.",
                }
            ],
        )
        self.reject(query, "LBP-01 was second [LBP-01].\n{{report.previousleaders}}")
        result = self.reply(query, "LBP-06 came second [LBP-06].")
        self.assertIn("229,300", result["answer"])
        self.assertIn("charge-LBP-06-2027-02-21", result["citations"])
        result = self.reply(query, "LBP-06 came second with {{positionTotal}} FCFA.")
        self.assertIn("229,300 FCFA", result["answer"])
        self.assertEqual(
            set(result["citations"]),
            {f"charge-LBP-06-2027-02-{day}" for day in range(15, 22)},
        )
        for invalid in (
            "LBP-06 came second with {{trips-LBP-06.grossFares}} FCFA.",
            "LBP-06 came second with {{charge-LBP-06-2027-02-18.gross}} FCFA.",
            "LBP-06 came second with {{positionTotal}} trips.",
            "LBP-01 came second with {{positionTotal}} FCFA.",
        ):
            with self.subTest(invalid):
                self.reject(query, invalid)

    def test_position_total_requires_a_unique_driver(self):
        q = self.data(
            "And the third?",
            history=[
                {
                    "question": "Who recorded the most trips last week?",
                    "answer": "LBP-05.",
                }
            ],
        )
        table = assistant.preview(self.report, q)["payload"]["periodAnalysis"]
        self.assertNotIn("positionTotal", table)
        self.reject(q, "LBP-06 came third with {{positionTotal}} trips.")
        result = self.reply(
            q,
            "LBP-06 and LBP-16 tied for third [view-overview].\n{{report.previousleaders}}",
        )
        self.assertEqual(result["answer"].count("99 trips"), 2)

    def test_unambiguous_future_day_does_not_extend_the_close(self):
        for day in ("28 February 2027", "2027-02-28", "28 février 2027"):
            q = self.data("What did the fleet earn on " + day + "?")
            prompt = assistant.preview(self.report, q)["payload"]
            self.assertTrue(prompt["dateAfterCutoff"])
            self.assertNotIn("dateWindow", prompt["close"])
            self.assertNotIn("periodAnalysis", prompt)
            response = self.reply(
                q,
                "This date is beyond the service records through {{view-overview.chargesThrough}}.",
            )
            self.assertIn("2027-02-21", response["answer"])
        for day in (
            "28 February",
            "2027-02-22",
            "30 February 2027",
            "21 to 28 February 2027",
            "2027-02-28 and 2027-02-18",
        ):
            q = self.data("What did the fleet earn on " + day + "?")
            self.assertNotIn(
                "dateAfterCutoff", assistant.preview(self.report, q)["payload"]
            )

    def test_later_day_cannot_borrow_real_amounts_from_an_earlier_day(self):
        for options in (
            {},
            {"investigate": True, "analyze": False},
            {"driver": "LBP-05"},
        ):
            with self.subTest(options):
                query = self.data(
                    "What did LBP-05 earn on 28 February 2027?", **options
                )
                ref = options.get("driver", "view-overview")
                explanation = (
                    "The requested day is outside service records through {{"
                    + ref
                    + ".chargesThrough}}."
                )
                self.assertIn("2027-02-21", self.reply(query, explanation)["answer"])
                self.reject(query, "No data [" + ref + "].")
                incorrect = "LBP-05 earned {{charge-LBP-05-2027-02-17.gross}} FCFA on the requested day."
                self.reject(query, incorrect)
                self.reject(query, explanation + " " + incorrect)
        query = self.data(
            "Combien a-t-il payé le 28 février 2027 ?", driver="LBP-09", lang="fr"
        )
        result = self.reply(
            query, "La date demandée dépasse la clôture du {{LBP-09.cutoffGMT}}."
        )
        self.assertEqual(result["citations"], ["LBP-09"])
        self.assertIn("2027-02-22", result["answer"])
        self.reject(query, "Il a payé {{LBP-09.received}} FCFA.")

    def test_future_dates_in_plans_do_not_hide_current_evidence(self):
        for q in (
            "What if LBP-09 pays on 28 February 2027?",
            "Who has a payment scheduled for 28 February 2027?",
            "Compare earnings on 28 February 2027 with the last week.",
            "Puis-je relancer LBP-05 pour un paiement le 28 février 2027 ?",
        ):
            with self.subTest(q):
                self.assertNotIn(
                    "dateAfterCutoff",
                    assistant.preview(self.report, self.data(q))["payload"],
                )

    def test_named_ties_must_match_the_selected_chart(self):
        query = self.data(
            "Chart the top three drivers by trips last week, including all ties."
        )
        end = " [view-overview]\n{{report.ranktrips}}"
        self.reject(query, "LBP-01, LBP-06 and LBP-16 tie for the next places." + end)
        self.reject(query, "LBP-01 et LBP-06 sont à égalité." + end)
        for claim in (
            "LBP-01 [LBP-01] and LBP-06 [LBP-06] tied for third.",
            "LBP-01 and LBP-06 are both tied for third.",
            "LBP-01 et LBP-16 sont ex-æquo.",
            "LBP-06 and LBP-16 tied for first.",
            "LBP-06 and LBP-16 share second place.",
            "LBP-06 et LBP-16 sont à égalité en première position.",
        ):
            with self.subTest(claim):
                self.reject(query, claim + end)
        self.reply(
            query, "LBP-06 [LBP-06] et LBP-16 sont ex æquo à la troisième place." + end
        )
        result = self.reply(
            query, "LBP-01 came second. LBP-06 and LBP-16 tied for third." + end
        )
        self.assertEqual(len(result["charts"][0]["rows"]), 4)
        self.assertIn("99 trips", result["answer"])

    def test_peak_dates_compare_the_requested_series_not_the_ranking(self):
        from analytics_live import CASES, check

        query = self.data(CASES["mixed"].question)
        prompt = assistant.preview(self.report, query)["payload"]
        self.assertEqual(
            prompt["periodAnalysis"]["daypeaks"],
            {
                "trips": [{"day": "2027-02-15", "trips": 314}],
                "netReceived": [{"day": "2027-02-20", "netReceived": 297000}],
            },
        )
        reports = " [view-overview]\n{{report.daypeaks}}\n{{report.rankfares}}\n{{report.dailytrips}}\n{{report.dailypayments}}"
        for error in (
            "Recorded trips peaked on the same day as net payments, {{day-2027-02-20.day}}.",
            "Les deux pics ont eu lieu le même jour.",
            "Both peaks coincide.",
        ):
            self.reject(query, error + reports)
        result = self.reply(query, "The peaks occurred on different days." + reports)
        self.assertEqual(check("mixed", self.report, result), [])
        self.assertEqual(result["answer"].count("314 trips"), 2)
        self.reply(query, "The two peaks did not fall on the same day." + reports)

    def test_a_shared_peak_is_not_lost_to_tie_breaking(self):
        from analytics_live import CASES

        from app import evidence_pass, operations

        # An office receipt on the busiest service day first ties the
        # highest net collection, then exceeds it by a single franc.
        query = self.data(CASES["mixed"].question)
        for extra, count in ((82000, 2), (82001, 1)):
            with self.subTest(extra):
                state = run.fresh()
                operations.record_cash(
                    state,
                    run.report(state),
                    {
                        "driver": "LBP-14",
                        "amount": extra,
                        "at": "2027-02-15T07:50",
                        "ref": "PEAK-TEST-900",
                    },
                )
                report = run.management_report(state, for_assistant=True)
                prompt = assistant.preview(report, query)["payload"]
                self.assertEqual(evidence_pass.peak_overlap(prompt), {"2027-02-15"})
                peaks = prompt["periodAnalysis"]["daypeaks"]
                self.assertEqual(len(peaks["netReceived"]), count)
                evidence_pass.check_selection(prompt, "Both peaked on the same day.")
                if count == 1:
                    with self.assertRaises(citations.Unverified):
                        evidence_pass.check_selection(
                            prompt, "They peaked on different days."
                        )
                data, links = assistant.prepare(report, query)
                proofs = citations.evidence(data["close"], links)
                self.assertEqual(
                    proofs["view-collections"]["netReceived"], 3982000 + extra
                )
                self.assertEqual(proofs["view-wave"]["netReceived"], 3819000)
                self.assertEqual(proofs["view-deposits"]["deposits"], 200000)

    def test_coverage_echo_requires_matching_counts_units_and_report(self):
        query = self.data(
            "Show 14 February trips, recorded gross fares, and observed and assigned driver-days across the fleet."
        )
        statement = (
            "On 14 February, Yango recorded 77 trips and 173,900 FCFA in gross fares. "
            "Records cover 5 of 21 assigned driver-days. Other activity is unknown. [view-overview]\n"
            "{{report.coverage}}"
        )
        result = self.reply(query, statement)
        self.assertIn("day-2027-02-14", result["citations"])
        for invalid in (
            statement.replace("77 trips", "78 trips"),
            statement.replace("77 trips", "77 days"),
            statement.replace("5 of 21", "5 of 22"),
            statement.replace("173,900", "173,901"),
            statement.replace("{{report.coverage}}", ""),
        ):
            with self.subTest(invalid):
                self.reject(query, invalid)

    def test_outage_screen_separates_holds_and_excludes_approved_repairs(self):
        from app import performance

        query = self.data(
            "Rank drivers earning gross fares but falling behind, excluding mechanical problems."
        )
        prompt = assistant.preview(self.report, query)["payload"]
        report = prompt["reports"]["outagearrears"]
        self.assertLess(report.index("LBP-14"), report.index("LBP-16"))
        self.assertLess(report.index("LBP-16"), report.index("LBP-02"))
        eligible, held = report.split("Separate checks")
        self.assertNotIn("LBP-05", eligible)
        self.assertNotIn("LBP-18", eligible)
        self.assertNotIn("LBP-09", report)
        self.assertIn("case7", held)
        self.assertIn("case2", held)
        full, _ = assistant.prepare(self.report, query)
        account = next(a for a in full["close"]["accounts"] if a["code"] == "LBP-14")
        account["charges"][-1]["reason"] = "garage"
        changed = performance.arrears(full, check_garage=True)
        self.assertNotIn("LBP-14", changed.split("Excluded for")[0])
        self.assertIn(account["charges"][-1]["ref"], changed.split("Excluded for")[1])
        limited = self.data(query["question"] + " Last week only.")
        self.assertNotIn(
            "outagearrears",
            assistant.preview(self.report, limited)["payload"].get("reports", {}),
        )

    def test_share_of_two_net_sources_needs_both_distinct_channels(self):
        query = self.data("What proportion came from Wave?")
        value = "Wave share {{pct:view-wave.netReceived,sum:view-wave.netReceived,view-cash.netReceived}}%."
        result = self.reply(query, value)
        self.assertEqual(result["citations"], ["view-wave", "view-cash"])
        self.assertIn("95.91%", result["answer"])
        self.reject(query, value.replace("view-cash", "view-wave"))
        self.reject(query, value.replace("%", " FCFA"))
        self.reject(dict(query, driver="LBP-09"), value)
        self.reject(query, value.replace("view-cash.netReceived", "view-overview.owed"))

    def test_deposits_are_separate_and_wave_alone_is_not_fleet_income(self):
        from analytics_live import CASES

        for question in (
            CASES["deposits_vs_income"].question,
            "Quel est le total des encaissements nets de la flotte hors cautions ?",
        ):
            query = self.data(question)
            for subtotal in (
                "view-wave.netReceived",
                "view-cash.netReceived",
                "view-payments.bySource.Wave.netReceived",
            ):
                self.reject(
                    query,
                    "Deposits {{view-wave.deposits}} FCFA. Net collections {{"
                    + subtotal
                    + "}} FCFA.",
                )
            result = self.reply(
                query,
                "Deposits inflated the total by {{view-deposits.deposits}} FCFA. Net assigned receipts were {{view-collections.netReceived}} FCFA.",
            )
            self.assertIn("3,982,000 FCFA", result["answer"])
            self.assertEqual(result["citations"], ["view-deposits", "view-collections"])
            self.reply(
                query,
                "Net receipts were {{sum:view-cash.netReceived,view-wave.netReceived}} FCFA.",
            )
        wave = self.data("What were our net assigned receipts from Wave?")
        result = self.reply(wave, "Wave receipts were {{view-wave.netReceived}} FCFA.")
        self.assertIn("3,819,000 FCFA", result["answer"])

    def test_reason_links_stay_within_scope_even_in_sums(self):
        data = self.data("Compare days off.")
        p, t = assistant.prepare(self.report, data)
        template = "{{sum:view-overview.chargesByReason.garage.exemptAtDayRate,view-downtime.chargesByReason.company.exemptAtDayRate}} FCFA"
        raw = {"answer": template, "links": []}
        answer, tokens = citations.render(raw, p, t)
        self.assertEqual(tokens, ["reason-garage", "reason-company"])
        self.assertIn("55,000", answer)
        p, t = assistant.prepare(self.report, dict(data, driver="LBP-09"))
        self.assertFalse(any(k.startswith("reason-") for k in t))
        with self.assertRaises(citations.Unverified):
            citations.render(raw, p, t)
