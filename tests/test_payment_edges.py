"""Synthetic provider and cashier scenarios beyond the supplied close."""

import csv
import io
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import run
from app.ledger import DATA, RULES, close
from app.receipts import receipt_kind, references

WAVE = "wave_business_transactions.csv"
CHAT = "whatsapp_ops_group_export.txt"
BASE = (DATA / WAVE).read_text(encoding="utf-8-sig")
CUTOFF = RULES["cutoff"]


def transfer(key, amount=11000, memo="LBP-09", phone="+2250181090958", **fields):
    return (
        dict(
            transaction_id=key,
            timestamp="2027-02-22T07:56:00Z",
            type="refund" if amount < 0 else "merchant_payment",
            amount=amount,
            fee=0,
            currency="XOF",
            counterparty_name="TEST",
            counterparty_mobile=phone,
            payment_reason=memo,
            status="succeeded",
        )
        | fields
    )


def statement(*rows, newest_first=False):
    # Extend the supplied statement without relying on the app's wallet arithmetic.
    balance = 5502210
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=BASE.splitlines()[0].split(","))
    for row in rows:
        if row["status"] == "succeeded":
            row["net_amount"] = row["amount"] - row["fee"]
            balance += row["net_amount"]
            row["balance_after"] = balance
        writer.writerow(row)
    body = (BASE + out.getvalue()).splitlines()
    if newest_first:
        body[1:] = reversed(body[1:])
    return {WAVE: "\n".join(body) + "\n"}


def entry(snapshot, key):
    return next(p for p in snapshot["payments"] if p["id"] == key)


def case(snapshot, key):
    return next(q for q in snapshot["issues"] if q["key"] == key)


class PaymentEdges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(run, "HOME", Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)

    def update(self, op, **fields):
        data = dict(op=op, rev=run.load(False)["rev"], cutoff=CUTOFF)
        return run.update(data | fields, False)

    def current(self):
        return run.view("/api")

    def test_shorthand_lists_hold_every_affected_driver(self):
        self.assertEqual(references("LBP-109"), ({"LBP-109"}, False))
        self.assertTrue(references("LBP-099")[1])
        report = close(statement(transfer("NEW", memo="LBP9 et 10 / 11")))
        self.assertEqual(
            case(report, "NEW")["affected"], ["LBP-09", "LBP-10", "LBP-11"]
        )
        self.assertEqual(entry(report, "NEW")["driver"], "")
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)

    def test_chat_routing_uses_whole_codes_only(self):
        report = close(
            {
                CHAT: (DATA / CHAT).read_text()
                + "21/02/2027, 20:45 - Ops: paiement LBP-109\n"
                + "21/02/2027, 20:46 - Ops: paiement LBP-9 et 10\n"
            }
        )
        first, second = [q for q in report["issues"] if q["key"].startswith("msg-")]
        self.assertEqual(first["driver"], "")
        self.assertEqual(second["affected"], ["LBP-09", "LBP-10"])
        self.assertEqual(second["driver"], "")

    def test_masked_phone_never_matches_by_stripping_text(self):
        report = close(
            statement(
                transfer("MASK", phone="+2250181***090958"),
                transfer("OK", phone="00225 (01) 81 09 09 58"),
            )
        )
        self.assertEqual(entry(report, "MASK")["driver"], "")
        self.assertEqual(case(report, "MASK")["kind"], "reference")
        self.assertEqual(entry(report, "OK")["driver"], "LBP-09")

    def test_sender_and_named_recipient_must_agree(self):
        report = close(statement(transfer("FOR", memo="Pour Ouattara")))
        self.assertEqual(case(report, "FOR")["affected"], ["LBP-05", "LBP-09"])
        self.assertEqual(entry(report, "FOR")["driver"], "")
        self.assertEqual(report["drivers"]["LBP-05"]["balance"], 68000)
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)

    def test_newest_first_same_second_rebuilds_fifo_from_wallet(self):
        files = statement(transfer("A", 30000), transfer("B", 60000), newest_first=True)
        report = close(files)
        self.assertEqual(report["wallet"]["gaps"], 0)
        self.assertEqual(entry(report, "B")["covers"][-1], ["credit", 5000])
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], -5000)

    def test_same_second_round_trip_uses_previous_wallet_balance(self):
        files = statement(transfer("A"), transfer("B", -11000), newest_first=True)
        report = close(files)
        self.assertEqual(report["wallet"]["gaps"], 0)
        self.assertEqual(report["wallet"]["closing"], 5502210)
        self.assertIn("A", case(report, "refundB")["candidates"])

    def test_provider_pending_is_neither_cash_in_hand_nor_a_failure(self):
        self.update(
            "import",
            files=statement(
                transfer("INCOMING", status="pending", fee=""),
                transfer("CANCELLED", status="cancelled", fee=""),
            ),
        )
        report = self.current()
        self.assertEqual(report["wallet"]["count"], 327)
        self.assertEqual(entry(report, "INCOMING")["kind"], "processing")
        self.assertEqual(case(report, "processingINCOMING")["affected"], ["LBP-09"])
        self.assertEqual(entry(report, "CANCELLED")["kind"], "failed")
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)
        with self.assertRaises(ValueError):
            self.update("review", key="processingINCOMING", note="Not a confirmation")
        self.update(
            "import", files=statement(transfer("INCOMING")), note="Final statement"
        )
        report = self.current()
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 74000)
        self.assertFalse(any(q["kind"] == "processing" for q in report["issues"]))

    def test_ambiguous_deposits_wait_for_receipt(self):
        report = close(
            statement(
                transfer("A", memo="caution + 1 journée"),
                transfer("B", memo="not a deposit"),
                transfer("C", memo="caution2/2"),
            )
        )
        self.assertEqual(
            [entry(report, k)["kind"] for k in "ABC"], ["pending", "pending", "deposit"]
        )
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)

    def test_late_unlabelled_half_deposit_at_handover(self):
        driver = {"since": "2027-02-08"}
        day = date(2027, 2, 9)
        for memo, expected in (
            ("2/2", "pending"),
            ("Caution 2/2", "deposit"),
            ("Loyer", "payment"),
        ):
            row = {"payment_reason": memo}
            self.assertEqual(receipt_kind(row, driver, 50000, day, RULES), expected)

    def test_deposit_return_never_debits_daily_account(self):
        files = statement(transfer("RETURN", -9000, "Retour caution", "+2250173028657"))
        self.update("import", files=files)
        report = self.current()
        self.assertEqual(entry(report, "RETURN")["kind"], "pending")
        (original,) = case(report, "refundRETURN")["candidates"]
        self.assertEqual(entry(report, original)["kind"], "deposit")
        self.update(
            "review", key="refundRETURN", original=original, note="Verified return"
        )
        report = self.current()
        self.assertEqual(entry(report, "RETURN")["kind"], "deposit")
        self.assertEqual(entry(report, original)["reversed"], 9000)
        self.assertEqual(report["drivers"]["LBP-21"]["deposit"], 91000)
        self.assertEqual(report["drivers"]["LBP-21"]["balance"], 3000)
        self.update("review", key="depositLBP-21", note="Return confirmed by finance")
        self.update("import", files=files)
        self.assertTrue(case(self.current(), "depositLBP-21")["decision"])
        self.update("review", key="refundRETURN", undo=True, note="Correction")
        self.assertEqual(self.current()["drivers"]["LBP-21"]["deposit"], 100000)
        self.assertNotIn("depositLBP-21", run.load(False)["decisions"])

    def test_changed_return_reopens_link_and_dependent_deposit_case(self):
        def files(**changes):
            refund = transfer("BACK", -5000, "Retour caution", "+2250173028657")
            return statement(refund | changes)

        self.update("import", files=files())
        (original,) = case(self.current(), "refundBACK")["candidates"]
        self.update(
            "review", key="refundBACK", original=original, note="Original verified"
        )
        self.update("review", key="depositLBP-21", note="Finance confirmed the return")
        self.assertEqual(self.update("preview", files=files())["reopened"], 0)
        for change in (
            {"status": "pending"},
            {"timestamp": "2027-02-22T07:57:01Z"},
            {"amount": -4000},
        ):
            with self.subTest(change=change):
                preview = self.update("preview", files=files(**change))
                self.assertEqual(preview["reopened"], 2)
        self.update("import", files=files(amount=-4000), note="Corrected by provider")
        report = self.current()
        self.assertFalse(case(report, "refundBACK")["decision"])
        self.assertEqual(report["drivers"]["LBP-21"]["deposit"], 100000)
        self.assertEqual(report["drivers"]["LBP-21"]["balance"], 3000)

    def test_partial_refunds_survive_reimport_and_cannot_exceed_payment(self):
        files = statement(
            transfer("ORIGINAL", 11000),
            transfer("FIRST", -4000),
            transfer("SECOND", -7000),
            transfer("OVER", -1),
        )
        self.update("import", files=files)
        for key in ("FIRST", "SECOND"):
            self.update(
                "review", key="refund" + key, original="ORIGINAL", note="Verified"
            )
        self.update("import", files=files)
        report = self.current()
        self.assertEqual(entry(report, "ORIGINAL")["reversed"], 11000)
        self.assertEqual(entry(report, "ORIGINAL")["covers"], [])
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)
        with self.assertRaises(ValueError):
            self.update(
                "review", key="refundOVER", original="ORIGINAL", note="Too much"
            )
        self.assertEqual(self.current(), report)

    def test_third_party_refund_follows_reviewed_beneficiary(self):
        files = statement(transfer("PROXY", memo="LBP-11"), transfer("BACK", -11000))
        self.update("import", files=files)
        self.update("review", key="PROXY", driver="LBP-11", note="Verified beneficiary")
        report = self.current()
        self.assertEqual(report["drivers"]["LBP-11"]["balance"], 55000)
        self.assertIn("LBP-11", case(report, "refundBACK")["affected"])
        self.update(
            "review", key="refundBACK", original="PROXY", note="Returned to payer"
        )
        report = self.current()
        self.assertEqual(entry(report, "BACK")["driver"], "LBP-11")
        self.assertEqual(report["drivers"]["LBP-11"]["balance"], 66000)
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)

    def test_till_receipt_copy_with_new_id_needs_a_stub_check(self):
        self.update(
            "cash", ref="NEW", at="2027-02-10T17:12", amount=20000, driver="LBP-02"
        )
        report = self.current()
        (q,) = [q for q in report["issues"] if q["key"].startswith("cashPair-")]
        self.assertCountEqual(q["related"], ["WA-11", "CASH-NEW"])
        self.update("void", key="CASH-NEW", note="Same till stub")
        report = self.current()
        self.assertEqual(report["drivers"]["LBP-02"]["balance"], 13000)
        self.assertFalse(any(x["key"] == q["key"] for x in report["issues"]))

    def test_reserved_ids_and_wrong_wallet_directions_rejected(self):
        for row in (
            transfer("wa-11"),
            transfer("opening"),
            transfer("credit"),
            transfer("IN", -100, type="transfer_in"),
            transfer("OUT", 100, type="payout"),
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.update("preview", files=statement(row))
