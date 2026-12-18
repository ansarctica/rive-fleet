"""Use the same contact decision everywhere, and reject contradictory evidence."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app import gateway
from app.contact import contact_plan
from app.summary import markdown


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(run, "HOME", Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)

    def test_do_not_charge_on_advice_or_non_boolean_authorization(self):
        run.update(
            dict(
                op="incident",
                rev=0,
                vehicle="V-11",
                date="2027-02-17",
                reviewer="Ops",
                note="Garage case",
            ),
            False,
        )
        for choice in [dict(waive="false"), dict(waive=True, authorize="yes")]:
            with self.assertRaises(ValueError):
                run.update(
                    dict(op="review", rev=1, key="OPS-1", note="Ambiguous", **choice),
                    False,
                )
        self.assertEqual(run.load(False)["rev"], 1)
        self.assertEqual(run.view("/api")["drivers"]["LBP-11"]["balance"], 66000)

    def test_fractional_cash_adjustment_is_rejected(self):
        with self.assertRaises(ValueError):
            run.update(
                dict(
                    op="adjust",
                    rev=0,
                    key="WA-11",
                    driver="LBP-02",
                    purpose="payment",
                    amount=19000.99,
                    note="Invalid amount",
                ),
                False,
            )
        self.assertEqual(run.load(False)["rev"], 0)

    def test_simulator_rejects_a_conflicting_replay(self):
        with patch.object(run, "DEMO", {}):
            r = run.view("/api?demo")
            event = gateway.event(r["drivers"]["LBP-09"], 11000, "LBP-09", r["cutoff"])
            run.receive(event)
            for fields in [dict(id="changed"), dict(amount="1000")]:
                with self.assertRaises(ValueError):
                    run.receive(dict(event, data=dict(event["data"], **fields)))
            self.assertEqual(
                run.view("/api?demo")["drivers"]["LBP-09"]["balance"], 74000
            )

    def test_scheduled_reminder_and_hold_remain_independent(self):
        run.update(
            dict(
                op="followUp",
                rev=0,
                driver="LBP-05",
                date="2027-02-23",
                note="Office visit",
            ),
            False,
        )
        current = run.view("/api")
        policy = current["contact"]["LBP-05"]
        self.assertTrue(policy["waiting"])
        self.assertIn("claim05", policy["holds"])
        self.assertFalse(policy["ready"])
        report = markdown(current, "en")
        self.assertIn("Follow up on 2027-02-23", report)
        self.assertNotIn("Request Wave proof", report)
        run.update(
            dict(op="cancelFollowUp", rev=1, driver="LBP-05", note="Rescheduled"), False
        )
        plans = run.view("/api")["contact"]
        self.assertFalse(plans["LBP-05"]["waiting"])
        self.assertFalse(plans["LBP-05"]["ready"])

    def test_an_unattributed_wallet_gap_blocks_the_entire_close(self):
        r = run.view("/api")
        self.assertIn("220,000 XOF", markdown(r, "en"))
        r["issues"].append(dict(key="gap", kind="wallet", driver="", decision=None))
        self.assertFalse(any(d["ready"] for d in contact_plan(r).values()))
        self.assertIn("0 accounts", markdown(r, "en"))
