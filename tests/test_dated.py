"""Dated extracts are scoped, complete and renderable without any network."""

import json
import unittest
from copy import deepcopy

import run
from app import answers, assistant, citations, dated


class DatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def prepare(self, question, lang="en", **options):
        return assistant.prepare(
            self.report, {"question": question, "lang": lang, **options}
        )

    def extract(self, question, lang="en", **options):
        payload, targets = self.prepare(question, lang, **options)
        before = assistant._encode(payload)
        evidence, reports = dated.extract(payload)
        self.assertEqual(before, assistant._encode(payload))
        output = {}
        for name in reports:
            self.assertRegex(name, "^[a-z]+$")
            line = "{{report." + name + "}}"
            template = answers.expand(line, reports)
            text, refs = citations.render(
                {"answer": template, "links": []}, payload, targets
            )
            self.assertTrue(refs)
            output[name] = text, {(targets[r]["type"], targets[r]["id"]) for r in refs}
        return evidence, output

    def test_window_accepts_unambiguous_english_french_and_iso(self):
        for question, expected in (
            ("13 through 16 February", (13, 16)),
            ("Du 8 au 12 février", (8, 12)),
            ("entre le 1er et le 10 février", (1, 10)),
            ("Entre le 1er février 2027 et le 10 février 2027", (1, 10)),
            ("February 8th–12th, 2027", (8, 12)),
            ("from 2027-02-03 to 2027-02-14", (3, 14)),
            ("Top 3 drivers between Feb 3 and Feb 14", (3, 14)),
            ("LBP-18 / LBP-05 on Feb. 20, 2027", (20, 20)),
            ("LBP-02 le 16 févr.", (16, 16)),
            ("2027-02-22", (22, 22)),
        ):
            with self.subTest(question=question):
                payload, _ = self.prepare(question)
                self.assertEqual(
                    dated.window(payload), tuple(f"2027-02-{n:02d}" for n in expected)
                )

    def test_window_rejects_open_ended_conflicting_or_ambiguous_dates(self):
        for question in (
            "LBP-05",
            "February",
            "13-15",
            "02/03/2027",
            "2027-02-30",
            "23 February",
            "8 February 2028",
            "12 to 2 February",
            "2027-02-01 and 2027-02-21",
            "du 1er au 2 février ou le 3",
            "15 and 17 February",
            "16 Feb before noon",
            "since 16 February",
            "depuis le 12 février",
            "from February 3",
            "from Tuesday, February 2",
            "through the 14th of February",
            "au 3 février",
            "as of 3 February",
            "by February 3",
            "between 4 and 7 February exclusive",
            "du 4 au 7 février non inclus",
            "on the morning of February 2",
            "le 3 février à midi",
            "February 3 and yesterday",
            "16 February 14:30",
            "February 7th vs 8th",
        ):
            with self.subTest(question=question):
                self.assertIsNone(dated.window(self.prepare(question)[0]))
        payload, _ = self.prepare("February 3")
        payload["close"]["start"] = "2026-01-01"
        self.assertIsNone(dated.window(payload))

    def test_never_expand_an_unresolved_date_filter_to_the_fleet(self):
        for q in (
            "LBP-99 on Feb 5",
            "V-99 on Feb 5",
            "D99 on Feb 5",
            "LBP-05 and V-99 on Feb 5",
        ):
            with self.subTest(question=q):
                self.assertIsNone(dated.window(self.prepare(q)[0]))
        payload, _ = self.prepare("LBP-05 on Feb 5")
        payload["close"]["suggestedNames"] = ["LBP-05"]
        self.assertIsNone(dated.extract(payload))

    def test_single_day_uses_posted_date_and_links_both_evidence_axes(self):
        evidence, rendered = self.extract("On 20 February, compare LBP-05 and LBP-18.")
        self.assertEqual(set(rendered), {"payments", "activity", "daily"})
        self.assertEqual(list(evidence["drivers"]), ["LBP-05", "LBP-18"])
        text, links = rendered["daily"]
        for value in (
            "41,300",
            "29,900",
            "8,000",
            "11,000",
            "2027-02-13",
            "2027-02-17",
        ):
            self.assertIn(value, text)
        self.assertTrue(
            {
                ("charge", "LBP-05|2027-02-20"),
                ("charge", "LBP-18|2027-02-20"),
                ("pay", "T_ZJEMDVIYEBG853"),
                ("pay", "T_SIZ9JZBZNKPDVW"),
                ("charge", "LBP-05|2027-02-13"),
                ("charge", "LBP-18|2027-02-17"),
            }
            <= links
        )
        self.assertTrue(all(kind == "charge" for kind, _ in rendered["activity"][1]))

    def test_cash_splits_and_linked_messages_exclude_text(self):
        evidence, rendered = self.extract(
            "Versement de LBP-02 du 16 février", "fr", includeText=True
        )
        text, links = rendered["payments"]
        for value in (
            "22 000",
            "2 000",
            "11 000",
            "9 000",
            "2027-02-13",
            "2027-02-15",
            "2027-02-16",
        ):
            self.assertIn(value, text)
        self.assertIn(("pay", "WA-21"), links)
        self.assertIn(("message", self.report["messages"][20]["id"]), links)
        self.assertNotIn('"text"', json.dumps(evidence))
        self.assertNotIn('"sender"', json.dumps(evidence))
        self.assertEqual(evidence["messageIndex"][0]["ref"], "message21")
        evidence, rendered = self.extract("LBP-02 le 10 février", "fr")
        (cash,) = evidence["drivers"]["LBP-02"]["postedOn"]
        self.assertEqual(cash["messageRefs"], ["message11", "message12"])
        self.assertEqual(rendered["payments"][0].count("20 000"), 1)

    def test_refunds_count_once_by_posting_date(self):
        day, reports = self.extract("LBP-12 February 6")
        self.assertEqual(day["drivers"]["LBP-12"]["totals"]["netReceived"], 0)
        self.assertIn("Refund", reports["payments"][0])
        self.assertIn("Net receipts · 0 FCFA", reports["payments"][0])
        self.assertIn(("pay", "T_49IIOJ767BH9VI"), reports["payments"][1])
        original, reports = self.extract("LBP-12 on 5 February")
        self.assertEqual(original["drivers"]["LBP-12"]["totals"]["netReceived"], 28000)
        self.assertIn("Refunded", reports["payments"][0])
        both, reports = self.extract("LBP-12 du 5 au 6 février", "fr")
        self.assertEqual(both["drivers"]["LBP-12"]["totals"]["netReceived"], 28000)
        self.assertIn("28 000", reports["period"][0])

    def test_range_only_sums_measured_activity_and_assigned_receipts(self):
        evidence, rendered = self.extract(
            "Compare LBP-05 and LBP-18 from 13 through 16 February."
        )
        self.assertEqual(set(rendered), {"period"})
        self.assertEqual(
            evidence["drivers"]["LBP-05"]["totals"],
            {
                "observedDays": 3,
                "grossFares": 145100,
                "trips": 63,
                "netReceived": 24000,
            },
        )
        self.assertEqual(len(evidence["drivers"]["LBP-05"]["serviceDays"]), 4)
        text, refs = rendered["period"]
        for number in ("145,100", "24,000", "123,900", "33,000"):
            self.assertIn(number, text)
        self.assertEqual(sum(k == "pay" for k, _ in refs), 6)
        self.assertEqual(sum(k == "charge" for k, _ in refs), 7)

    def test_opening_credit_missing_days_and_scoped_message_boundary(self):
        opening, links = self.extract("LBP-09 on 8 February")[1]["payments"]
        self.assertIn("opening debt", opening)
        self.assertIn(("charge", "LBP-09|opening"), links)
        self.assertIn(
            "Held as credit", self.extract("LBP-07 February 20")[1]["payments"][0]
        )
        evidence, reports = self.extract("LBP-09 February 15")
        self.assertIsNone(evidence["drivers"]["LBP-09"]["totals"]["trips"])
        self.assertIn("No Yango data", reports["daily"][0])
        evidence, reports = self.extract("Le 16 février", "fr", driver="LBP-02")
        self.assertEqual(evidence["messageIndex"], [])
        self.assertFalse(any(kind == "message" for kind, _ in reports["payments"][1]))

    def test_cutoff_has_partial_receipts_and_no_yango_day(self):
        _, reports = self.extract("LBP-05 on February 22")
        for text, links in reports.values():
            self.assertIn("Partial cutoff day", text)
            self.assertIn("2027-02-21", text)
            self.assertIn(("day", "2027-02-22"), links)
            self.assertNotIn(("charge", "LBP-05|2027-02-22"), links)
        _, reports = self.extract("du 20 au 22 février", "fr", driver="LBP-20")
        text, links = reports["period"]
        self.assertIn("Journée de clôture partielle", text)
        self.assertIn("28 000", text)
        self.assertIn(("pay", "T_IMF4NLUSAET5VZ"), links)
        self.assertFalse(any(kind in {"day", "view"} for kind, _ in links))

    def test_ambiguous_out_of_scope_and_oversized_inputs_are_deferred(self):
        for question in (
            "Yao and LBP-05 February 20",
            "LBP-05 vs LBP-99 February 20",
            "LBP-01 LBP-02 LBP-03 LBP-04 LBP-05 February 20",
            "February 20",
        ):
            self.assertIsNone(dated.extract(self.prepare(question)[0]))
        self.assertIsNone(
            dated.extract(self.prepare("LBP-05 February 20", driver="LBP-02")[0])
        )
        payload = deepcopy(self.prepare("LBP-02 February 16")[0])
        payload["close"]["receipts"] *= 100
        self.assertIsNone(dated.extract(payload))
