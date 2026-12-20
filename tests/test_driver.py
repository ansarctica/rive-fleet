"""Driver-facing statement and two-way evidence without network or real postings."""

import json
import unittest
from unittest.mock import patch

import run
from app import driver, messaging
from app.imports import report, revalidate


class DriverStatementTests(unittest.TestCase):
    def setUp(self):
        # The real management update method, isolated to an in-memory workspace.
        self.state = run.fresh()

        def save(state, demo, action):
            run.stamp(state, action)
            self.state.clear()
            self.state.update(state)

        for mock in (patch.object(run, "load", side_effect=lambda _: json.loads(json.dumps(self.state))),
                     patch.object(run, "save", side_effect=save)):
            mock.start()
            self.addCleanup(mock.stop)
        self.close = report(self.state)

    def account(self, code="LBP-11"):
        return driver.account(self.state, report(self.state), code)

    def submit(self, kind, text, code="LBP-11", **kwargs):
        driver.submit(
            self.state, report(self.state), code, dict(kind=kind, text=text, **kwargs)
        )

    def notify(self, kind, text, code="LBP-11", channel="direct"):
        messaging.record(
            self.state,
            report(self.state),
            dict(
                kind=kind,
                text=text,
                channel=channel,
                driver=code,
            ),
        )

    def review(self, key, **fields):
        run.update(
            dict(
                rev=self.state["rev"],
                op="review",
                key=key,
                note="PRIVATE MANAGER NOTE",
                **fields,
            ),
            False,
        )

    def test_statement_reconciles_all_accounts_without_private_data(self):
        r = self.close
        total = 0
        for code, d in r["drivers"].items():
            with self.subTest(code=code):
                account = driver.account(self.state, r, code)
                total += max(account["balance"], 0)
                for field in (
                    "balance",
                    "behind",
                    "received",
                    "deposit",
                    "expected",
                    "opening",
                ):
                    self.assertEqual(account[field], d[field])
                self.assertEqual(
                    sum(c["left"] for c in account["days"]), max(0, account["balance"])
                )
                own = {p["id"] for p in r["payments"] if p["driver"] == code}
                for c in account["days"]:
                    self.assertEqual(
                        sum(x[1] for x in c["funded"]), c["due"] - c["left"]
                    )
                    self.assertTrue(all(x[0] in own | {"opening"} for x in c["funded"]))
                self.assertEqual(
                    sum(
                        p["amount"]
                        for p in account["payments"]
                        if p["kind"] != "deposit"
                    ),
                    account["received"],
                )
                self.assertEqual(
                    sum(
                        p["amount"]
                        for p in account["payments"]
                        if p["kind"] == "deposit"
                    ),
                    account["deposit"],
                )
                text = json.dumps(account, ensure_ascii=False)
                for key in (
                    "phone",
                    "proof",
                    "identity",
                    "adjustment",
                    "notes",
                    "memo",
                    "log",
                    "wallet",
                    "evidence",
                    "decision",
                    "trips",
                    "assignments",
                    "driver",
                ):
                    self.assertNotIn(f'"{key}":', text)
                for other, record in r["drivers"].items():
                    if other != code:
                        self.assertNotIn(other, text)
                        self.assertNotIn(record["name"], text)
                for p in r["payments"]:
                    if p["driver"] != code:
                        self.assertNotIn(f'"{p["id"]}"', text)
                self.assertEqual(account["messages"], [])
        self.assertEqual(total, 321000)
        with self.assertRaises(ValueError):
            driver.account(self.state, r, "UNKNOWN")

    def test_handover_corrections_refunds_and_opening_credit(self):
        former = self.account("LBP-09")
        self.assertEqual(former["behind"], 7.73)
        self.assertFalse(former["car"]["current"])
        new = self.account("LBP-21")
        self.assertTrue(new["car"]["current"])
        self.assertEqual(new["vehicle"], former["vehicle"])
        self.assertEqual(new["deposit"], 100000)
        bamba = self.account("LBP-02")
        corrected = [p for p in bamba["payments"] if p["corrected"]]
        self.assertEqual(
            [(p["id"], p["amount"]) for p in corrected], [("WA-11", 20000)]
        )
        self.assertEqual(
            corrected[0]["covers"], [["2027-02-09", 11000], ["2027-02-10", 9000]]
        )
        receipts = {p["id"]: p for p in self.account("LBP-12")["payments"]}
        refund = next(p for p in receipts.values() if p["kind"] == "refund")
        self.assertEqual(receipts[refund["original"]]["reversed"], -refund["amount"])
        credit = self.account("LBP-07")
        self.assertEqual(credit["balance"], -30000)
        self.assertIn(["opening", 12000], credit["days"][0]["funded"])

    def test_preexisting_checks_have_no_internal_context(self):
        self.assertEqual(
            self.account("LBP-18")["checks"],
            [
                dict(kind="disputed", status="pending", receipt=""),
            ],
        )
        self.assertEqual(
            self.account("LBP-05")["checks"],
            [
                dict(kind="claim", status="pending", receipt=""),
            ],
        )
        self.review("claim05", claim="reject")
        account = self.account("LBP-05")
        self.assertEqual(account["checks"][0]["status"], "rejected")
        self.assertEqual(account["balance"], 68000)
        self.assertFalse(account["hold"])
        self.assertNotIn("PRIVATE", str(account))

    def test_reminder_claim_matching_reopen_and_rejection(self):
        self.notify("reminder", "Bonjour Adama")
        self.notify("message", "PRIVATE INTERNAL", channel="group")
        self.notify("reminder", "PRIVATE OTHER ACCOUNT", code="LBP-09")
        self.submit("claim", "Versement Wave de 11 000 FCFA")
        with self.assertRaises(ValueError):
            self.submit("claim", "Versement Wave de 11 000 FCFA")
        mine = self.account()
        self.assertEqual(mine["balance"], 66000)
        self.assertTrue(mine["hold"])
        self.assertEqual([m["status"] for m in mine["messages"]], ["", "pending"])
        self.assertNotIn("PRIVATE", str(mine))
        self.assertNotIn("Bonjour Adama", str(self.account("LBP-09")))
        key = report(self.state)["messages"][-1]["case"]
        with self.assertRaises(ValueError):
            self.review(key, claim=self.account("LBP-09")["payments"][0]["id"])
        tx = mine["payments"][0]["id"]
        self.review(key, claim=tx)
        after = self.account()
        self.assertFalse(after["hold"])
        self.assertEqual(after["messages"][-1]["receipt"], tx)
        self.assertEqual(after["messages"][-1]["status"], "matched")
        self.assertNotIn("PRIVATE", str(after))
        self.assertEqual(after["balance"], mine["balance"])
        self.review(key, undo=True)
        self.assertEqual(self.account()["messages"][-1]["status"], "pending")
        self.review(key, claim="reject")
        self.assertEqual(self.account()["messages"][-1]["status"], "rejected")
        self.assertEqual(self.account()["balance"], 66000)

    def test_dispute_replies_and_hold_template(self):
        with self.assertRaises(ValueError):
            self.notify("reply", "Bonjour")
        with self.assertRaises(ValueError):
            self.notify("dispute", "Panne", channel="group")
        self.submit("dispute", "Je conteste le 17 février")
        key = report(self.state)["messages"][-1]["case"]
        self.assertTrue(self.account()["hold"])
        with self.assertRaises(ValueError):
            self.notify("reply", "Payez immédiatement")
        self.notify("reply", messaging.REPLY_TEXT)
        with self.assertRaises(ValueError):
            self.notify("reply", messaging.REPLY_TEXT)
        self.submit("message", "Une précision")
        self.notify("reply", messaging.REPLY_TEXT)
        self.review(key)
        self.assertEqual(self.account()["messages"][0]["status"], "closed")
        self.assertFalse(self.account()["hold"])
        self.notify("reply", "Notre vérification est terminée")
        account = self.account()
        self.assertEqual(
            account["messages"][-1]["text"], "Notre vérification est terminée"
        )
        self.assertEqual(account["balance"], 66000)
        self.assertNotIn("PRIVATE", str(account))
        self.assertEqual(revalidate(self.state), 0)

    def test_cash_report_requires_cash_evidence_and_reopens_on_void(self):
        self.submit("cashCheck", "Payé 11 000 au bureau, reçu A04")
        key = report(self.state)["messages"][-1]["case"]
        self.assertEqual(self.account()["balance"], 66000)
        with self.assertRaises(ValueError):
            self.review(key, claim=self.account()["payments"][0]["id"])  # Wave
        run.update(
            dict(
                rev=self.state["rev"],
                op="cash",
                driver="LBP-11",
                ref="A04",
                at=self.state["cutoff"],
                amount=11000,
            ),
            False,
        )
        self.assertEqual(self.account()["balance"], 55000)
        self.assertEqual(self.account()["messages"][-1]["status"], "pending")
        self.review(key, claim="CASH-A04")
        matched = self.account()
        self.assertEqual(matched["messages"][-1]["receipt"], "CASH-A04")
        self.assertEqual(matched["messages"][-1]["status"], "matched")
        self.assertEqual(matched["balance"], 55000)
        run.update(
            dict(
                rev=self.state["rev"],
                op="void",
                key="CASH-A04",
                note="PRIVATE",
            ),
            False,
        )
        reopened = self.account()
        self.assertTrue(reopened["hold"])
        self.assertEqual(reopened["balance"], 66000)
        self.assertEqual(reopened["messages"][-1]["status"], "pending")
        self.assertNotIn("PRIVATE", str(reopened))

    def test_later_unrelated_cash_receipt_does_not_reopen_match(self):
        self.submit("cashCheck", "Espèces, reçu D01")
        key = report(self.state)["messages"][-1]["case"]
        for ref, at in (("D01", "2027-02-22T07:50"), ("D02", "2027-02-22T08:00")):
            run.update(
                dict(
                    op="cash",
                    rev=self.state["rev"],
                    driver="LBP-11",
                    ref=ref,
                    at=at,
                    amount=11000,
                ),
                False,
            )
            if ref == "D01":
                self.review(key, claim="CASH-D01")
        d = self.account()
        self.assertEqual(d["messages"][-1]["status"], "matched")
        self.assertEqual(d["messages"][-1]["receipt"], "CASH-D01")
        self.assertFalse(d["hold"])
        self.assertEqual(d["balance"], 44000)

    def test_private_thread_cannot_be_readdressed(self):
        self.submit("cashCheck", "LBP-09 a payé", code="LBP-11")
        r = report(self.state)
        self.assertEqual(r["drivers"], self.close["drivers"])
        self.assertEqual(r["payments"], self.close["payments"])
        self.assertTrue(self.account()["hold"])
        self.assertFalse(self.account("LBP-09")["hold"])
        self.assertEqual(self.account("LBP-09")["messages"], [])
        key = r["messages"][-1]["case"]
        self.state["links"] = {key: "LBP-09"}
        with self.assertRaises(ValueError):
            report(self.state)

    def test_forbidden_actions_and_invalid_messages(self):
        for kind in (
            "reminder",
            "proof",
            "reply",
            "payment",
            "review",
            "cash",
            [],
            None,
        ):
            with self.assertRaises(ValueError):
                self.submit(kind, "Bonjour")
        for fields in (
            dict(driver="LBP-09"),
            dict(channel="group"),
            dict(direct=False),
        ):
            with self.assertRaises(ValueError):
                self.submit("message", "Bonjour", **fields)
        for text in ("", " ", "Bonjour\nMerci", "a" * 501, 10, "a\x00b"):
            with self.assertRaises(ValueError):
                self.submit("claim", text)
        self.assertNotIn("messages", self.state)
