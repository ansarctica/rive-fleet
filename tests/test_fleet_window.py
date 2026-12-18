"""Exercise dated fleet calculations against fictional data without a model."""

import unittest
from copy import deepcopy

import run
from app import answers, assistant, citations, fleet_window


def day(number):
    return f"2027-02-{number:02d}"


class FleetWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def setUp(self):
        self.payload, self.targets = assistant.prepare(
            self.report,
            {"question": "Which postings can we verify?", "rev": 0, "lang": "en"},
        )
        self.facts = self.payload["close"]

    def extract(self, start, end):
        return fleet_window.extract(self.payload, day(start), day(end))

    def render(self, name, start, end):
        summary, reports = self.extract(start, end)
        self.assertEqual(set(summary) - {"from", "to"}, set(reports))
        self.assertEqual((summary["from"], summary["to"]), (day(start), day(end)))
        expanded = answers.expand("{{report." + name + "}}", reports)
        text, refs = citations.render(
            {"answer": expanded, "links": []}, self.payload, self.targets
        )
        self.assertNotIn("{{", text)
        links = {(self.targets[k]["type"], self.targets[k]["id"]) for k in refs}
        return summary[name], text, links

    def test_fare_leader_includes_sunday_and_every_receipt(self):
        before = deepcopy(self.payload)
        leaders, text, links = self.render("fares", 13, 16)
        self.assertEqual(self.payload, before)
        self.assertEqual(
            leaders,
            [
                {
                    "code": "LBP-12",
                    "grossFares": 162300,
                    "trips": 70,
                    "observedDays": 4,
                    "wavePayments": 42000,
                    "netReceived": 42000,
                    "reversedByClose": 0,
                }
            ],
        )
        for amount in ("162,300 FCFA", "42,000 FCFA", "70 trips"):
            self.assertIn(amount, text)
        self.assertEqual(
            {key for kind, key in links if kind == "charge"},
            {"LBP-12|" + day(i) for i in range(13, 17)},
        )
        self.assertEqual(
            {key for kind, key in links if kind == "pay"},
            {"T_MV9AFIBI7RQVDQ", "T_FSQ7DXBA0PRH1W", "T_S9ZBVXKK8INCPF"},
        )

    def test_french_allocation_includes_service_days_outside_the_window(self):
        self.payload["language"] = "fr"
        largest, text, links = self.render("largest", 8, 12)
        self.assertEqual([row["code"] for row in largest], ["LBP-02"])
        for phrase in ("22 000 FCFA", "24 700 FCFA", day(9), "Recettes brutes Yango"):
            self.assertIn(phrase, text)
        self.assertEqual(text.count("11 000 FCFA"), 2)
        self.assertIn(("pay", "T_INMKJI2O4M3X1C"), links)
        for n in (6, 8, 9):
            self.assertIn(("charge", "LBP-02|" + day(n)), links)

    def test_below_rate_total_has_every_source_and_both_endpoints(self):
        expected = {
            p["id"]
            for p in self.report["payments"]
            if p["source"] == "Wave"
            and p["kind"] == "payment"
            and p["driver"]
            and p.get("partial")
            and day(1) <= p["at"][:10] <= day(20)
        }
        self.assertEqual(len(expected), 22)
        for lang in ("fr", "en"):
            self.payload["language"] = lang
            small, text, links = self.render("small", 1, 20)
            self.assertEqual(small["amount"], 178000)
            self.assertEqual(small["leaders"], [{"code": "LBP-05", "amount": 136000}])
            self.assertEqual({key for kind, key in links if kind == "pay"}, expected)
            self.assertEqual(self.targets[small["first"]]["id"], "T_UZKVLWL9WIX0HE")
            self.assertEqual(self.targets[small["last"]]["id"], "T_ZJEMDVIYEBG853")
            self.assertIn("178 000" if lang == "fr" else "178,000", text)

    def test_ties_and_credit_preserve_distinct_records(self):
        leaders, _, _ = self.render("fares", 5, 5)
        self.assertEqual([r["code"] for r in leaders], ["LBP-05", "LBP-18"])
        largest, _, links = self.render("largest", 1, 20)
        self.assertEqual([p["at"][:10] for p in largest], [day(20), day(13), day(6)])
        self.assertEqual(len([s for s in links if s[0] == "pay"]), 3)
        self.assertIn("Credit", self.render("largest", 19, 19)[1])
        small = [
            p
            for p in self.facts["receipts"]
            if p.get("belowDayRate") and p["at"][:10] == day(5)
        ]
        for p in small:
            p["amount"] = 5000
        self.assertEqual(
            [r["code"] for r in self.render("small", 5, 5)[0]["leaders"]],
            ["LBP-05", "LBP-09"],
        )

    def test_first_and_last_include_all_receipts_at_a_tied_posting_time(self):
        rows = sorted(
            (
                p
                for p in self.facts["receipts"]
                if p.get("belowDayRate") and p["source"] == "Wave"
            ),
            key=lambda p: p["at"],
        )
        rows[1]["at"] = rows[0]["at"]
        rows[-2]["at"] = rows[-1]["at"]
        small, text, _ = self.render("small", 1, 22)
        for key, label, group in (
            ("first", "First", rows[:2]),
            ("last", "Last", rows[-2:]),
        ):
            self.assertNotIn(key, small)
            self.assertEqual(set(small[key + "Ties"]), {row["ref"] for row in group})
            self.assertEqual(text.count(label + " (tied)"), 2)

    def test_refund_counted_by_posting_instant_and_never_subtracted_twice(self):
        # Make the account with a refund the gross leader on both days.
        account = next(a for a in self.facts["accounts"] if a["code"] == "LBP-12")
        for c in account["charges"]:
            if c["day"] in (day(5), day(6)):
                c["gross"] = 120000
        for first, last, gross, net in (
            (5, 5, 28000, 28000),
            (6, 6, 14000, 0),
            (5, 6, 42000, 28000),
        ):
            leaders, text, links = self.render("fares", first, last)
            self.assertEqual(leaders[0]["wavePayments"], gross)
            self.assertEqual(leaders[0]["netReceived"], net)
            self.assertIn(("pay", "T_GAUEXFMOYWTX80"), links)
            if first == 5:
                self.assertIn("Reversed by close", text)
                self.assertIn(("pay", "T_49IIOJ767BH9VI"), links)

    def test_missing_observation_differs_from_zero_and_cutoff_has_no_charge(self):
        largest, text, _ = self.render("largest", 22, 22)
        self.assertIsNone(largest[0]["sameDay"])
        self.assertIn("No Yango record", text)
        self.assertIn("partial cutoff day", text)
        self.assertIn(day(21), text)
        self.assertNotIn("fares", self.extract(21, 22)[1])
        account = next(a for a in self.facts["accounts"] if a["code"] == "LBP-02")
        activity = next(c for c in account["charges"] if c["day"] == day(9))
        activity.update(trips=0, gross=0)
        self.assertEqual(self.render("largest", 8, 12)[0][0]["sameDay"]["gross"], 0)
        activity.update(trips=None, gross=None)
        self.assertIsNone(self.render("largest", 8, 12)[0][0]["sameDay"])
        self.assertEqual(set(self.extract(21, 21)[1]), {"fares"})

    def test_oversized_or_incomplete_sections_are_never_sampled(self):
        rows = self.facts["receipts"]
        sample = next(
            r for r in rows if r["at"][:10] == day(9) and r["amount"] == 22000
        )
        sample["covers"] = []
        result, reports = self.extract(8, 12)
        self.assertEqual(set(reports), {"fares", "small"})
        self.assertNotIn("largest", result)
        small = next(
            p for p in rows if p.get("belowDayRate") and p["at"][:10] == day(9)
        )
        rows.extend(dict(small, ref=f"extra{i}", code="LBP-03") for i in range(501))
        self.assertEqual(set(self.extract(8, 12)[1]), {"fares"})
        rows.extend(
            dict(sample, ref=f"large{i}", amount=33000, covers=[[day(9), 33000]])
            for i in range(55)
        )
        self.assertEqual(set(self.extract(8, 12)[1]), {"fares"})

    def test_unsuitable_windows_or_focus(self):
        for start, end in (
            (day(4), day(3)),
            ("2027-01-31", day(3)),
            (day(2), day(23)),
            ("invalid", None),
        ):
            self.assertIsNone(fleet_window.extract(self.payload, start, end))
        for key in (
            "focus",
            "focusVehicles",
            "focusReceipts",
            "ambiguousNames",
            "scenario",
        ):
            changed = dict(self.payload, close=dict(self.facts, **{key: ["x"]}))
            self.assertIsNone(fleet_window.extract(changed, day(1), day(2)))
        scoped, _ = assistant.prepare(
            self.report, {"question": "Why?", "driver": "LBP-09", "lang": "en"}
        )
        self.assertIsNone(fleet_window.extract(scoped, day(1), day(2)))
