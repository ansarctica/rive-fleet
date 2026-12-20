from unittest.mock import patch
import tempfile
import time
import unittest
from pathlib import Path

import run
from app import gateway
from app.ledger import DATA, RULES, close


class Accounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = close()
        cls.d = cls.r["drivers"]
        cls.p = {p["id"]: p for p in cls.r["payments"]}

    def test_independent_register(self):
        # Hand counts from assignment days less independent full-day waivers.
        days = [
            18,
            18,
            18,
            18,
            18,
            18,
            18,
            15,
            9,
            18,
            18,
            18,
            18,
            18,
            16,
            18,
            18,
            18,
            18,
            18,
            8,
            12,
        ]
        # In thousands. Includes the corrected cash receipts, payer proxies and refund.
        paid = [
            198,
            163 + 33,
            198,
            77 + 121,
            136,
            198,
            270,
            165,
            58,
            196,
            132,
            252,
            198,
            165,
            176,
            213,
            187,
            165,
            143 + 55,
            266,
            85,
            132,
        ]
        balances = [
            0,
            13,
            0,
            0,
            68,
            0,
            -30,
            0,
            85,
            2,
            66,
            0,
            0,
            33,
            0,
            18,
            0,
            33,
            0,
            0,
            3,
            0,
        ]
        for i in range(22):
            d = self.d[f"LBP-{i + 1:02}"]
            self.assertEqual(
                d["expected"], days[i] * (14000 if i + 1 in (7, 12, 20) else 11000)
            )
            self.assertEqual(d["received"], paid[i] * 1000)
            self.assertEqual(d["balance"], balances[i] * 1000)
            self.assertEqual(
                d["behind"], round(max(balances[i], 0) * 1000 / d["rate"], 2)
            )

    def test_close(self):
        self.assertEqual(sum(max(0, d["balance"]) for d in self.d.values()), 321000)
        self.assertEqual(sum(d["deposit"] for d in self.d.values()), 200000)
        self.assertEqual(sum(d["received"] for d in self.d.values()), 3982000)
        self.assertEqual(
            sum(d["balance"] for d in self.d.values()), 85000 + 4188000 - 3982000
        )
        self.assertEqual(
            len([p for p in self.p.values() if p["source"] == "Wave"]), 327
        )
        self.assertFalse(any(c["offline"] for c in self.r["cars"].values()))

    def test_opening_and_cash(self):
        self.assertEqual(
            self.p["WA-3"]["covers"], [["opening", 11000], ["2027-02-01", 11000]]
        )
        self.assertEqual(
            self.p["WA-11"]["covers"], [["2027-02-09", 11000], ["2027-02-10", 9000]]
        )
        self.assertEqual(
            sum(p["amount"] for p in self.p.values() if p["source"] == "Cash"), 163000
        )
        self.assertEqual(self.d["LBP-17"]["days"][0]["funded"], [["opening", 11000]])

    def test_conservation_and_order(self):
        for p in self.p.values():
            if p["kind"] == "payment" and p["driver"]:
                self.assertEqual(
                    p["amount"], sum(n for dt, n in p["covers"]) + p.get("reversed", 0)
                )
        for d in self.d.values():
            unpaid = False
            for c in d["days"]:
                if unpaid:
                    self.assertEqual(c["left"], c["due"])
                unpaid = unpaid or c["left"] > 0

    def test_refund_and_cutoff(self):
        self.assertEqual(sum(p.get("reversed", 0) for p in self.p.values()), 14000)
        self.assertEqual(
            close(cutoff="2027-02-22T07:41:11")["drivers"]["LBP-20"]["balance"], 14000
        )
        self.assertEqual(
            close(cutoff="2027-02-22T07:41:12")["drivers"]["LBP-20"]["balance"], 0
        )
        self.assertEqual(
            close(cutoff="2027-02-23T08:00")["drivers"]["LBP-09"]["expected"], 99000
        )

    def test_unidentified_and_conflict(self):
        self.assertEqual(self.p["T_CRE6V6FWZLUZ6W"]["driver"], "LBP-13")
        key = "T_DPBC2ZTDETKJLT"
        self.assertFalse(self.p[key]["driver"])
        changed = close(decisions={key: {"driver": "LBP-05"}})
        self.assertEqual(changed["drivers"]["LBP-05"]["balance"], 57000)

    def test_changed_rule(self):
        changed = close(rules=dict(RULES, rate_overrides={"Economy": 12000}))
        self.assertEqual(changed["drivers"]["LBP-01"]["expected"], 216000)
        self.assertEqual(changed["drivers"]["LBP-07"]["expected"], 252000)

    def test_waiver(self):
        f = "downtime_log.csv"
        src = (DATA / f).read_text(
            encoding="utf-8"
        ) + "NEW,V-11,2027-02-17,2027-02-18,Test,Ops,\n"
        self.assertEqual(close({f: src})["drivers"]["LBP-11"]["balance"], 66000)
        self.assertEqual(
            close({f: src}, decisions={"NEW": {"waive": True}})["drivers"]["LBP-11"][
                "balance"
            ],
            44000,
        )
        self.assertEqual(
            close(decisions={"DT-06": {"waive": True}})["drivers"]["LBP-18"]["balance"],
            33000,
        )

    def test_invalid_files(self):
        for f in ["drivers.csv", "wave_business_transactions.csv"]:
            with self.assertRaises(ValueError):
                close({f: "bad headers"})
        f = "vehicle_assignments.csv"
        with self.assertRaises(ValueError):
            close(
                {
                    f: (DATA / f).read_text(encoding="utf-8")
                    + "V-09,LBP-03,2027-02-01,\n"
                }
            )

    def test_wallet(self):
        self.assertEqual(
            self.r["wallet"],
            {
                "opening": 1250000,
                "net": 4252210,
                "closing": 5502210,
                "gaps": 0,
                "fees": 42790,
                "count": 327,
            },
        )
        f = "wave_business_transactions.csv"
        raw = (DATA / f).read_text(encoding="utf-8").replace("5502210", "5502211")
        self.assertEqual(close({f: raw})["wallet"]["gaps"], 1)

    def test_changed_wave_id(self):
        f = "wave_business_transactions.csv"
        raw = (DATA / f).read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            close({f: raw + raw.splitlines()[1].replace("14000", "14001") + "\n"})

    def test_signed_notifications(self):
        body = b"{}"
        now = int(time.time())
        for ago, valid in [(0, True), (361, False)]:
            header = f"t={now - ago},v1=" + gateway.signature(body, now - ago)
            self.assertEqual(gateway.verify(body, header), valid)
            self.assertFalse(gateway.verify(body + b" ", header))

    def test_duplicate_events(self):
        with tempfile.TemporaryDirectory() as home, patch.object(run, "HOME", Path(home)):
            event = gateway.event(self.d["LBP-11"], 11000, "LBP-11", RULES["cutoff"])
            self.assertEqual(run.receive(event)["result"], "posted")
            self.assertEqual(run.receive(event)["result"], "duplicate")
            self.assertEqual(
                run.receive(dict(event, id="different"))["result"], "duplicate"
            )
            self.assertEqual(run.report(run.load(False))["drivers"]["LBP-11"]["balance"], 55000)

    def test_state(self):
        old = run.HOME
        self.addCleanup(setattr, run, "HOME", old)
        with tempfile.TemporaryDirectory() as folder:
            run.HOME = Path(folder)
            payload = {
                "op": "cash",
                "ref": "abc",
                "amount": 1000,
                "driver": "LBP-10",
                "at": RULES["cutoff"],
                "rev": 0,
            }
            run.update(payload, False)
            self.assertEqual(
                run.report(run.load(False))["drivers"]["LBP-10"]["balance"], 1000
            )
            with self.assertRaises(ValueError):
                run.update(dict(payload, rev=1), False)
            run.update(
                {"op": "void", "key": "CASH-ABC", "note": "mistake", "rev": 1}, False
            )
            self.assertEqual(
                run.report(run.load(False))["drivers"]["LBP-10"]["balance"], 2000
            )
            self.assertTrue((run.HOME / "revision-000001.json").exists())

    def test_import_preserves_only_unchanged_reviews(self):
        old = run.HOME
        self.addCleanup(setattr, run, "HOME", old)
        with tempfile.TemporaryDirectory() as folder:
            run.HOME = Path(folder)
            key = "T_DPBC2ZTDETKJLT"
            run.update(
                {
                    "op": "review",
                    "key": key,
                    "note": "test",
                    "driver": "LBP-05",
                    "rev": 0,
                },
                False,
            )
            f = "wave_business_transactions.csv"
            src = (DATA / f).read_text(encoding="utf-8")
            fields = {
                "op": "import",
                "files": {f: src},
                "cutoff": RULES["cutoff"],
                "rev": 1,
            }
            run.update(fields, False)
            self.assertIn(key, run.load(False)["decisions"])
            run.update(
                dict(
                    fields,
                    rev=2,
                    note="Corrected statement from finance",
                    files={f: src.replace("TANOH EMMANUEL", "DIFFERENT")},
                ),
                False,
            )
            self.assertNotIn(key, run.load(False)["decisions"])

    def test_effective_rate_keeps_prior_days_and_exited_drivers(self):
        rules = dict(RULES, rates_from={"2027-02-15": {"Economy": 12000}})
        drivers = close(rules=rules)["drivers"]
        d = drivers["LBP-01"]
        self.assertEqual([row["due"] for row in d["days"][12:15]], [11000, 0, 12000])
        self.assertEqual(
            (d["expected"], d["balance"], d["behind"]), (204000, 6000, 0.5)
        )
        self.assertEqual(drivers["LBP-09"]["balance"], 85000)
        self.assertEqual(drivers["LBP-09"]["rate"], 11000)
        self.assertEqual(drivers["LBP-07"]["balance"], -30000)
