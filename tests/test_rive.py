"""Regression cases from comparing both original implementations."""

import copy
import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app.ledger import RULES, DATA, close
from app.receipts import references

WAVE = "wave_business_transactions.csv"
EXAMPLES = DATA.parent / "examples"
DELTA = (EXAMPLES / WAVE).read_text()
TILL = (EXAMPLES / "cash.csv").read_text()
NOW = RULES["cutoff"]


class Workflows(unittest.TestCase):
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

    def current(self):
        return run.view("/api")

    def balance(self, code="LBP-09"):
        return self.current()["drivers"][code]["balance"]

    def test_every_original_morning(self):
        changes = {4: ("LBP-15", 11000), 10: ("LBP-08", 11000), 11: ("LBP-08", 22000)}
        for day in range(2, 23):
            base = run.view(f"/replay?{day},morning")
            other = run.view(f"/replay?{day},reviewed")
            delta = {
                k: d["balance"] - other["drivers"][k]["balance"]
                for k, d in base["drivers"].items()
                if d["balance"] != other["drivers"][k]["balance"]
            }
            self.assertEqual(delta, dict([changes[day]]) if day in changes else {})
        self.assertTrue(run.view("/replay?3,morning")["cars"]["V-06"]["uncertain"])
        self.assertTrue(run.view("/replay?4,morning")["cars"]["V-15"]["offline"])
        self.assertEqual(self.current()["rev"], 0)

    def test_replay_stays_isolated(self):
        self.send("cash", ref="A1", at=NOW, amount=85000, driver="LBP-09")
        self.assertEqual(
            run.view("/replay?22,morning")["drivers"]["LBP-09"]["balance"], 85000
        )
        self.assertEqual(self.balance(), 0)

    def test_both_damaged_and_multiple_codes_hold(self):
        for text in (
            "LBP–10",
            "LBP/10",
            "LBP-09 et 10",
            "LBP-09 + LBP-11",
            "LBP-099",
            "LPB09",
            "LBP-99",
        ):
            self.send("reset")
            row = DELTA.replace("LBP-09", text)
            self.send("import", appendWave=True, files={WAVE: row}, cutoff=NOW)
            self.assertEqual(self.balance(), 85000, text)
            self.assertFalse(self.current()["payments"][0]["driver"])
        self.assertEqual(references("LBP4"), ({"LBP-04"}, False))

    def test_unknown_phone_and_conflicting_purpose(self):
        for row in (
            DELTA.replace("0181090958", "0000000001"),
            DELTA.replace("LBP-09", "hors caution"),
            DELTA.replace("LBP-09", "dépôt"),
        ):
            self.send("reset")
            self.send("import", appendWave=True, files={WAVE: row}, cutoff=NOW)
            self.assertEqual(self.balance(), 85000)
            self.assertTrue(
                any(q["tx"] == "SIM_IMPORT_01" for q in self.current()["issues"])
            )

    def test_incremental_is_idempotent_and_rejects_discontinuity(self):
        data = dict(appendWave=True, files={WAVE: DELTA}, cutoff=NOW)
        with self.assertRaises(ValueError):
            self.send(
                "preview", **(data | {"files": {WAVE: DELTA.replace("5503200", "1")}})
            )
        self.assertEqual(self.send("preview", **data)["debt"], 320000)
        self.send("import", **data)
        self.send("import", **data)
        self.assertEqual(self.balance(), 84000)
        self.assertEqual(self.current()["wallet"]["count"], 328)
        with self.assertRaises(ValueError):
            self.send(
                "import",
                files={WAVE: DELTA.replace("KOFFI", "WRONG")},
                appendWave=True,
                cutoff=NOW,
            )

    def test_till_counts_existing_and_conflict_stops_whole_batch(self):
        self.send(
            "import",
            files={},
            cutoff="2027-02-23T08:00",
            note="No new statement rows",
            confirmed=True,
        )
        self.send(
            "cash",
            ref="YP-220201",
            at="2027-02-22T17:15",
            driver="LBP-02",
            amount=11000,
        )
        preview = self.send("tillPreview", register=TILL)
        self.assertEqual(
            (preview["added"], preview["repeated"], preview["total"]), (1, 1, 19000)
        )
        before = self.current()
        with self.assertRaises(ValueError):
            self.send("till", register=TILL, counted=8000)
        with self.assertRaises(ValueError):
            self.send("till", register=TILL.replace("11000", "12000"), counted=20000)
        self.assertEqual(before, self.current())
        self.send("till", register=TILL, counted=19000)
        self.assertEqual(self.balance("LBP-05"), 71000)
        self.assertEqual(self.send("tillPreview", register=TILL)["repeated"], 2)
        self.send("void", key="CASH-YP-220202", note="Bad receipt")
        with self.assertRaises(ValueError):
            self.send("till", register=TILL, counted=19000)

    def test_note_does_not_authorize_collection(self):
        for case in ("claim05", "DT-06"):
            self.send("note", key=case, note="Check tomorrow")
            with self.assertRaises(ValueError):
                self.send("review", key=case, note="Check tomorrow")
            self.assertIsNone(
                next(i for i in self.current()["issues"] if i["key"] == case)[
                    "decision"
                ]
            )
        self.send("review", key="DT-06", authorize="yes", note="Dispatch confirms")
        self.assertEqual(self.balance("LBP-18"), 33000)
        with self.assertRaises(ValueError):
            self.send(
                "review", key="claim05", claim="T_DPBC2ZTDETKJLT", note="Different date"
            )

    def test_typed_incident_and_void(self):
        self.send(
            "incident",
            vehicle="V-11",
            date="2027-02-17",
            note="Garage ticket",
            reviewer="Jean",
        )
        self.assertEqual(self.balance("LBP-11"), 66000)
        self.send("review", key="OPS-1", waive=True, note="Full day verified")
        self.assertEqual(self.balance("LBP-11"), 55000)
        self.send("cancelIncident", key="OPS-1", note="Correction")
        self.assertEqual(self.balance("LBP-11"), 66000)
        self.assertFalse(run.load(False)["decisions"])

    def test_scenario_changes_no_stored_balance(self):
        v = self.send("rate", category="Economy", since="2027-02-15", rate="12000")
        self.assertIn(["LBP-01", 0, 6000, 0.5], v["changes"])
        self.assertNotIn("LBP-09", [x[0] for x in v["changes"]])
        self.assertEqual(self.current()["rev"], 0)
        self.assertEqual(self.balance("LBP-01"), 0)

    def test_backup_preview_restore_and_corruption(self):
        self.send("cash", ref="a2", at=NOW, driver="LBP-09", amount=5000)
        data = self.send("backup")
        self.send("reset")
        self.assertEqual(
            self.send("restorePreview", backup=copy.deepcopy(data))["debt"], 316000
        )
        self.assertEqual(self.balance(), 85000)
        with self.assertRaises(ValueError):
            self.send("restore", backup=copy.deepcopy(data))
        self.send("restore", backup=copy.deepcopy(data), confirmed=True)
        self.assertEqual(self.balance(), 80000)
        data["state"]["extra"][0]["amount"] = 3000
        with self.assertRaises(ValueError):
            self.send("restore", backup=data, confirmed=True)
        self.assertEqual(self.balance(), 80000)

    def test_evidence_edit_reopens_on_identity_change(self):
        self.send(
            "adjust",
            key="WA-11",
            purpose="payment",
            driver="LBP-02",
            amount=19000,
            note="New till book",
        )
        f = "drivers.csv"
        data = (DATA / f).read_text().replace("Bamba Seydou", "Bamba Seidou")
        self.assertEqual(
            self.send("preview", files={f: data}, cutoff=NOW)["reopened"], 1
        )

    def test_yango_totals_do_not_enter_ledger(self):
        days = [
            d
            for driver in close()["drivers"].values()
            for d in driver["days"]
            if d["trips"] is not None
        ]
        self.assertEqual(
            (len(days), sum(d["trips"] for d in days), sum(d["gross"] for d in days)),
            (376, 5679, 13066700),
        )

    def test_group_hold_keeps_explicit_codes_and_can_be_reversed(self):
        fields = dict(key="proxy0714248945", note="Unconfirmed family payer")
        check = self.send("holdGroup", estimate=True, **fields)
        self.assertEqual(check["changes"], [["LBP-04", 0, 88000, 0, 0]])
        self.assertEqual(check["debt"], 409000)
        self.assertEqual(self.current()["rev"], 0)
        self.send("holdGroup", **fields)
        self.assertEqual(self.balance("LBP-04"), 88000)
        for k in list(run.load(False)["edits"]):
            self.send("adjust", key=k, purpose="undo", note="Verified independently")
        self.assertEqual(self.balance("LBP-04"), 0)

    def test_updated_receipt_reopens_claim_rejection(self):
        self.send("review", key="claim05", claim="reject", note="No receipt")
        self.send("note", key="claim05", note="Follow up")
        records = list(csv.DictReader((DATA / WAVE).read_text().splitlines()))
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=records[0].keys())
        writer.writeheader()
        for row in records:
            if (
                row["timestamp"].startswith("2027-02-17")
                and row["amount"] == "11000"
                and row["payment_reason"] == "LBP-01"
            ):
                row.update(
                    counterparty_mobile="+2250759482163", payment_reason="LBP-05"
                )
            writer.writerow(row)
        self.send(
            "import",
            files={WAVE: text.getvalue()},
            note="Statement corrected",
            cutoff=NOW,
        )
        self.assertIsNone(
            next(i for i in self.current()["issues"] if i["key"] == "claim05")[
                "decision"
            ]
        )
        self.assertEqual(self.balance("LBP-05"), 57000)

    def test_generated_report_changes_with_rules(self):
        from app.summary import markdown

        changed = close(
            rules=dict(RULES, rates_from={"2027-02-15": {"Economy": 12000}})
        )
        for lang, amount in [("en", "204,000"), ("fr", "204 000")]:
            self.assertIn(amount, markdown(changed, lang))
        for lang in ("en", "fr"):
            self.assertEqual(
                markdown(close(), lang),
                (DATA.parent / f"results/report-{lang}.md").read_text(),
            )
