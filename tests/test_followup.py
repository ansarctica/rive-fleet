"""Follow-ups only affect contact timing. The financial ledger stays unchanged."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app.ledger import RULES


class FollowUps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(run, "HOME", Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)

    def send(self, op, **data):
        return run.update(
            dict({"rev": run.load(False)["rev"], "op": op}, **data), False
        )

    def plan(self, driver="LBP-05", day="2027-02-23"):
        self.send("followUp", driver=driver, date=day, note="Follow up by phone")

    def account(self, code="LBP-05"):
        return run.view("/api")["drivers"][code]

    def test_dates_replay_and_review(self):
        self.plan()
        d = self.account()
        self.assertEqual(d["followUp"]["status"], "waiting")
        self.assertEqual(d["balance"], 68000)
        self.assertNotIn(
            "followUp", run.view("/replay?22,morning")["drivers"]["LBP-05"]
        )
        self.send(
            "import",
            files={},
            cutoff="2027-02-23T08:00",
            confirmed=True,
            note="No activity",
        )
        self.assertEqual(self.account()["followUp"]["status"], "due")
        self.assertFalse(run.load(False)["decisions"])
        self.send("cancelFollowUp", driver="LBP-05", note="Contact completed")
        self.assertNotIn("followUp", self.account())

    def test_only_unsettled_accounts_and_future_dates(self):
        with self.assertRaises(ValueError):
            self.plan("LBP-01")
        for date in ["2027-02-22", "2027-02-21", "2039-01-01"]:
            with self.assertRaises(ValueError):
                self.plan(day=date)
        self.assertEqual(run.load(False)["rev"], 0)

    def test_partial_retains_pause_and_payment_clears_it(self):
        self.plan()
        backup = self.send("backup")
        for ref, amount, waiting in [("A", 18000, True), ("B", 50000, False)]:
            self.send(
                "cash", ref=ref, at=RULES["cutoff"], amount=amount, driver="LBP-05"
            )
            self.assertEqual("followUp" in self.account(), waiting)
        self.send("void", key="CASH-B", note="Test void")
        self.assertNotIn("followUp", self.account())
        self.send("restore", backup=backup, confirmed=True)
        self.assertEqual(self.account()["followUp"]["date"], "2027-02-23")
