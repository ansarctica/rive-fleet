"""Exact numeric and calendar fields for clickable Ask Rive results."""

import json
import math
import unittest
from copy import deepcopy
from datetime import date

import run
from app import assistant, messaging, operations, ownership, proofs


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.state = run.fresh()

    def snapshot(self, code="", include_text=False):
        report = run.management_report(self.state)
        payload, targets = assistant.prepare(
            report,
            {
                "driver": code,
                "lang": "en",
                "rev": self.state["rev"],
                "question": "Check this close.",
                "includeText": include_text,
            },
        )
        return payload["close"], targets

    def test_only_structured_values_and_existing_navigation_targets(self):
        facts, targets = self.snapshot()
        original = deepcopy(facts)
        index = proofs.build(facts, targets)
        self.assertEqual(facts, original)
        self.assertLessEqual(index.keys(), targets.keys())
        self.assertNotIn("draft-LBP-09", index)
        self.assertNotIn("ownership-LBP-09", index)
        self.assertNotIn("partial", index["LBP-09"])
        self.assertNotIn("portalChecked", index["view-data"])
        self.assertNotIn("day", index["charge-LBP-09-opening"])
        self.assertNotIn("trips", index["charge-LBP-09-opening"])
        for fields in index.values():
            for value in fields.values():
                if isinstance(value, str):
                    self.assertEqual(value, date.fromisoformat(value).isoformat())
                else:
                    self.assertIn(type(value), (int, float))
                    self.assertTrue(math.isfinite(value))
        restricted = {"LBP-09": targets["LBP-09"]}
        self.assertEqual(proofs.build(facts, restricted), {"LBP-09": index["LBP-09"]})

    def test_allocation_paths_match_both_sides_of_the_ledger(self):
        facts, targets = self.snapshot()
        index = proofs.build(facts, targets)
        for row in facts["accounts"]:
            account = index[row["code"]]
            self.assertEqual(
                account["opening"] + account["expected"] - account["received"],
                account["balance"],
            )
            for charge in row["charges"]:
                fields = index[charge["ref"]]
                self.assertEqual(fields["due"], fields["covered"] + fields["unpaid"])
                for i, (ref, amount) in enumerate(charge["funded"]):
                    self.assertEqual(fields[f"funded.{i}.1"], amount)
                    self.assertEqual(fields["funded." + ref], amount)
                    if ref != "opening":
                        self.assertEqual(index[ref]["covers." + charge["day"]], amount)
        for receipt in facts["receipts"]:
            fields = index[receipt["ref"]]
            self.assertEqual(fields["amount"], receipt["amount"])
            self.assertEqual(fields["fee"], receipt["fee"])
            self.assertEqual(fields["at"], receipt["at"][:10])
            for i, (day, amount) in enumerate(receipt["covers"]):
                self.assertEqual(fields[f"covers.{i}.1"], amount)
                self.assertEqual(fields["covers." + day], amount)
                if day not in ("opening", "credit"):
                    self.assertEqual(fields[f"covers.{i}.0"], day)
            if receipt["kind"] == "refund":
                self.assertEqual(fields["amount"], -14000)
                self.assertEqual(index[receipt["original"]]["reversed"], 14000)
                self.assertNotIn("covers.0.1", fields)
        self.assertEqual(index["cash11"]["covers.2027-02-09"], 11000)
        self.assertEqual(index["cash11"]["covers.2027-02-10"], 9000)

    def test_fleet_cashflow_dates_and_outages(self):
        index = proofs.build(*self.snapshot())
        overview = index["view-overview"]
        self.assertEqual(overview["owed"], 321000)
        self.assertEqual(overview["readyAmount"], 220000)
        self.assertEqual(overview["heldAmount"], 101000)
        self.assertEqual(overview["chargesByReason.company.exemptAtDayRate"], 22000)
        self.assertEqual(index["view-data"]["fees"], 42790)
        self.assertEqual(index["view-data"]["closing"], 5502210)
        self.assertEqual(
            index["view-data"]["sourceRows.wave_business_transactions"], 328
        )
        self.assertEqual(index["view-wave"]["netReceived"], 3819000)
        self.assertEqual(index["view-cash"]["netReceived"], 163000)
        self.assertEqual(index["view-unassigned"]["unresolvedIncoming"], 11000)
        self.assertEqual(index["view-review"]["reviewCount"], 11)
        self.assertEqual(index["view-group"]["count"], 27)
        self.assertEqual(index["day-2027-02-20"]["bySource.Wave"], 286000)
        self.assertEqual(index["day-2027-02-20"]["netReceived"], 297000)
        self.assertEqual(index["day-2027-02-22"]["netReceived"], 14000)
        self.assertNotIn("due", index["day-2027-02-22"])
        self.assertEqual(index["V-09"]["assignments.1.first"], "2027-02-12")
        self.assertEqual(index["V-18"]["outages.0.activity.trips"], 32)
        self.assertEqual(index["case2"]["activity.trips"], 32)
        self.assertEqual(index["case2"]["first"], "2027-02-17")
        self.assertEqual(index["case2"]["unpaid"], 22000)
        self.assertEqual(index["case2"]["charged"], 33000)

    def test_single_account_preserves_scope_and_uses_local_refs(self):
        index = proofs.build(*self.snapshot("LBP-09"))
        self.assertFalse(any(k.startswith(("view-", "day-")) for k in index))
        self.assertNotIn("LBP-21", json.dumps(index))
        self.assertNotIn("assignments.1.first", index["V-09"])
        self.assertEqual(index["LBP-09"]["balance"], 85000)
        self.assertEqual(index["LBP-09"]["behind"], 7.73)
        self.assertEqual(index["charge-LBP-09-2027-02-02"]["covered"], 3000)
        self.assertEqual(index["receipt1"]["covers.2027-02-02"], 3000)
        self.assertEqual(index["trips-LBP-09"]["trips"], 158)
        history = index["history-LBP-09"]
        self.assertEqual(history["bySource.Wave.netReceived"], 58000)
        self.assertEqual(history["collectionsByDay.2027-02-20.netReceived"], 10000)
        self.assertEqual(history["unresolvedIncoming"], 0)

    def test_local_receipt_rebuilds_proofs_instead_of_reusing_old_totals(self):
        report = run.report(self.state)
        operations.record_cash(
            self.state,
            report,
            {
                "driver": "LBP-09",
                "amount": 8000,
                "at": "2027-02-22T07:50",
                "ref": "LOCAL-TEST-900",
            },
        )
        facts, targets = self.snapshot()
        index = proofs.build(facts, targets)
        self.assertEqual(index["LBP-09"]["balance"], 77000)
        self.assertEqual(index["charge-LBP-09-2027-02-02"]["unpaid"], 0)
        self.assertEqual(index["view-overview"]["owed"], 313000)
        self.assertEqual(index["view-cash"]["bySource.Office.netReceived"], 8000)
        self.assertEqual(index["view-cash"]["bySource.Cash.netReceived"], 163000)
        self.assertEqual(index["view-cash"]["netReceived"], 171000)
        self.assertEqual(index["day-2027-02-22"]["netReceived"], 22000)
        self.assertNotIn("LOCAL-TEST-900", json.dumps(index))

    def test_ownership_follow_up_and_inbox_dates_exclude_private_text(self):
        before = run.report(self.state)
        ownership.record(
            self.state,
            before,
            {
                "driver": "LBP-11",
                "status": "active",
                "date": "2027-02-01",
                "share": 25,
                "target": 1000000,
            },
        )
        operations.follow_up(
            self.state,
            before,
            {
                "op": "followUp",
                "driver": "LBP-11",
                "date": "2027-02-24",
                "note": "2029-11-28",
            },
        )
        messaging.record(
            self.state,
            before,
            {
                "channel": "direct",
                "driver": "LBP-11",
                "kind": "claim",
                "text": "901234567",
            },
        )
        index = proofs.build(*self.snapshot(include_text=True))
        self.assertEqual(index, proofs.build(*self.snapshot()))
        self.assertEqual(index["ownership-LBP-11"]["accumulated"], 33000)
        self.assertEqual(index["ownership-LBP-11"]["terms.0.date"], "2027-02-01")
        self.assertEqual(index["ownership-LBP-11"]["contributions.0.amount"], 2750)
        self.assertEqual(index["followUp-LBP-11"]["date"], "2027-02-24")
        self.assertEqual(index["LBP-11"]["deferUntil"], "2027-02-24")
        self.assertEqual(index["view-later"]["deferredAmount"], 66000)
        self.assertEqual(index["view-unanswered"]["count"], 1)
        self.assertEqual(index["chat-LBP-11"]["lastAt"], "2027-02-22")
        for value in ("901234567", "2029-11-28", "Koné", "0714248945"):
            self.assertNotIn(value, json.dumps(index, ensure_ascii=False))
