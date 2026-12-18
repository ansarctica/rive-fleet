"""Check precomputed extrema against an isolated fictional close and its proofs."""

import unittest
from copy import deepcopy

import run
from app import assistant, citations, ledger_brief


class PeakBriefTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.question = "Which day had the highest trip count and the largest assigned Wave payment?"
        cls.payload, cls.targets = assistant.prepare(
            cls.report, {"question": cls.question, "lang": "en", "rev": 0}
        )

    def test_unfiltered_peaks_preserve_different_day_axes_and_proofs(self):
        before = assistant._encode(self.payload)
        peaks = ledger_brief.build(self.payload)["close"]["periodPeaks"]
        self.assertLess(ledger_brief.size(peaks), 1200)
        self.assertEqual(before, assistant._encode(self.payload))
        (fleet,) = peaks["fleetDay"]["trips"]
        (driver,) = peaks["driverDay"]["trips"]
        (fare,) = peaks["driverDay"]["gross"]
        self.assertEqual((fleet["day"], fleet["trips"]), ("2027-02-08", 329))
        self.assertEqual(
            self.targets[fleet["ref"]], {"type": "day", "id": fleet["day"]}
        )
        self.assertEqual(
            (driver["code"], driver["day"], driver["trips"]),
            ("LBP-05", "2027-02-13", 23),
        )
        self.assertEqual((driver["gross"], driver["unpaid"]), (52600, 2000))
        self.assertEqual(
            self.targets[driver["ref"]], {"type": "charge", "id": "LBP-05|2027-02-13"}
        )
        self.assertEqual((fare["day"], fare["gross"]), ("2027-02-03", 53300))
        wave = peaks["assignedWavePayment"]
        self.assertEqual([p["amount"] for p in wave], [66000] * 3)
        self.assertEqual(
            [p["at"][:10] for p in wave], ["2027-02-20", "2027-02-13", "2027-02-06"]
        )
        self.assertEqual(
            self.targets[wave[0]["ref"]], {"type": "pay", "id": "T_GHRGJ2CAAE4STH"}
        )
        evidence = citations.evidence(self.payload["close"], self.targets)
        for group in (*peaks["fleetDay"].values(), *peaks["driverDay"].values(), wave):
            for item in group:
                for key, value in item.items():
                    if key not in {"code", "ref"}:
                        expected = value[:10] if key == "at" else value
                        self.assertEqual(evidence[item["ref"]][key], expected)

    def test_account_scope_is_local_even_when_the_question_mentions_fleet(self):
        payload, targets = assistant.prepare(
            self.report, {"question": self.question, "lang": "en", "driver": "LBP-09"}
        )
        peaks = ledger_brief.build(payload)["close"]["periodPeaks"]
        self.assertNotIn("fleetDay", peaks)
        self.assertEqual(len(peaks["driverDay"]["trips"]), 3)
        self.assertEqual(peaks["assignedWavePayment"][0]["amount"], 11000)
        for group in (*peaks["driverDay"].values(), peaks["assignedWavePayment"]):
            for row in group:
                self.assertEqual(row["code"], "LBP-09")
                self.assertIn(row["ref"], targets)

    def test_original_face_amount_reversal_exclusions_and_distinct_postings(self):
        facts = deepcopy(self.payload["close"])
        refunded = next(r for r in facts["receipts"] if r["kind"] == "refund")
        original = next(
            r for r in facts["receipts"] if r["ref"] == refunded["original"]
        )
        self.assertEqual(original["amount"], original["reversed"])
        # A second posting with the same time and amount is still a separate
        # record. Repeating the first ref is not another payment.
        peer = dict(original, ref="other", reversed=0)
        facts["receipts"] = [refunded, original, peer, original]
        for n, overrides in enumerate(
            (
                {"source": "Cash"},
                {"kind": "deposit"},
                {"kind": "failed"},
                {"kind": "processing"},
                {"unresolved": True},
                {"code": None},
            )
        ):
            facts["receipts"].append(
                dict(original, ref=f"excluded{n}", amount=999999, **overrides)
            )
        wave = ledger_brief._period_peaks(facts)["assignedWavePayment"]
        self.assertEqual(
            {r["ref"]: r["reversed"] for r in wave},
            {original["ref"]: 14000, "other": 0},
        )
        self.assertEqual([r["amount"] for r in wave], [14000, 14000])

    def test_missing_observations_are_not_tied_with_recorded_zero(self):
        facts = deepcopy(self.payload["close"])
        facts["receipts"] = []
        row = next(
            d for d in facts["accounts"][0]["charges"] if d.get("trips") is not None
        )
        facts["accounts"] = [
            {"code": "LBP-09", "charges": [dict(row, trips=None, gross=None)]}
        ]
        daily = facts["chargesByDay"][row["day"]]
        daily.update(observedDays=0, trips=0, grossFares=0)
        facts["chargesByDay"] = {row["day"]: daily}
        self.assertFalse(ledger_brief._period_peaks(facts))
        facts["accounts"][0]["charges"][0].update(trips=0, gross=0)
        daily.update(observedDays=1)
        peaks = ledger_brief._period_peaks(facts)
        self.assertEqual(peaks["driverDay"]["trips"][0]["trips"], 0)
        self.assertEqual(peaks["fleetDay"]["grossFares"][0]["grossFares"], 0)
        self.assertNotIn("assignedWavePayment", peaks)

    def test_ties_are_returned_in_full_or_deferred_to_the_tool(self):
        facts = deepcopy(self.payload["close"])
        payment = next(
            p
            for p in facts["receipts"]
            if p["kind"] == "payment" and p["source"] == "Wave" and p["code"]
        )
        ties = [
            dict(payment, ref=f"receipt{i}", at=f"2027-02-{i:02d}T08:00", amount=10000)
            for i in range(1, 7)
        ]
        facts["receipts"] = ties[:5]
        wave = ledger_brief._period_peaks(facts)["assignedWavePayment"]
        self.assertEqual(
            [p["ref"] for p in wave], [p["ref"] for p in reversed(ties[:5])]
        )
        facts["receipts"] = ties
        self.assertNotIn("assignedWavePayment", ledger_brief._period_peaks(facts))
        facts["receipts"].append(dict(payment, ref="new", amount=12000))
        (winner,) = ledger_brief._period_peaks(facts)["assignedWavePayment"]
        self.assertEqual(winner["ref"], "new")
