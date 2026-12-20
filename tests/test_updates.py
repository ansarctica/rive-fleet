"""Exercise the local update API with temporary workspaces and synthetic evidence."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app import gateway
from app.ledger import DATA, RULES

WAVE = "wave_business_transactions.csv"
CHAT = "whatsapp_ops_group_export.txt"
CUTOFF = RULES["cutoff"]
PROXY = "proxy0714248945"
BLANK_MEMO = "T_9LU10BX6R6CFTK"
REFUND = "T_GAUEXFMOYWTX80"
ORIGINAL = "T_49IIOJ767BH9VI"
TANOH = "T_DPBC2ZTDETKJLT"


def source(name):
    return (DATA / name).read_text(encoding="utf-8-sig")


def current():
    return run.report(run.load(False))


def post(op, **fields):
    state = run.load(False)
    data = dict(op=op, rev=state["rev"], cutoff=state["cutoff"])
    return run.update({**data, **fields}, False)


def payment(report, key):
    return next(p for p in report["payments"] if p["id"] == key)


def case(report, key):
    return next(q for q in report["issues"] if q["key"] == key)


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(run, "HOME", Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)

    def test_truncated_statement_needs_reason_and_holds_affected_account(self):
        rows = source(WAVE).splitlines()
        for index in (1, -1):
            with (
                self.subTest(row=index),
                patch.object(run, "HOME", run.HOME / str(index)),
            ):
                changed = rows.copy()
                key = changed.pop(index).split(",")[0]
                files = {WAVE: "\n".join(changed)}
                preview = post("preview", files=files)
                self.assertEqual(preview["wallet"]["gaps"], 0)
                self.assertEqual(preview["removed"], [key])
                self.assertIn(["LBP-20", 0, 14000], preview["balances"])
                self.assertTrue(preview["needsNote"])
                with self.assertRaises(ValueError):
                    post("import", files=files)
                self.assertEqual(run.load(False)["rev"], 0)
                post("import", files=files, note="Corrected export from finance")
                alert = next(
                    q for q in current()["issues"] if q["kind"] == "importChange"
                )
                self.assertIn("LBP-20", alert["affected"])
                self.assertIn(key, alert["evidence"])
                self.assertIsNone(alert["decision"])

    def test_quiet_advance_needs_coverage_confirmation_and_reason(self):
        advance = dict(files={}, cutoff="2027-02-23T08:00")
        preview = post("preview", **advance)
        self.assertEqual((preview["newActivity"], preview["debt"]), (0, 547000))
        self.assertTrue(preview["needsNote"])
        for partial in ({"note": "Checked"}, {"confirmed": True}):
            with self.assertRaises(ValueError):
                post("import", **advance, **partial)
        self.assertEqual(current()["cutoff"], CUTOFF)
        post("import", **advance, confirmed=True, note="No new activity confirmed")
        self.assertEqual(current()["cutoff"], advance["cutoff"])

    def test_header_only_statement_rejected_even_with_note(self):
        files = {WAVE: source(WAVE).splitlines()[0] + "\n"}
        for op in ("preview", "import"):
            with self.assertRaises(ValueError):
                post(op, files=files, confirmed=True, note="Empty statement")
        self.assertEqual(current()["wallet"]["count"], 327)

    def test_office_receipt_and_previous_wave_credits_survive_phone_change(self):
        fields = dict(driver="LBP-21", at=CUTOFF, amount=3000, ref="rc1")
        post("cash", **fields)
        self.assertEqual(current()["drivers"]["LBP-21"]["balance"], 0)
        with self.assertRaises(ValueError):
            post("cash", **fields)
        files = {
            "drivers.csv": source("drivers.csv").replace(
                "01 73 02 86 57", "01 73 02 86 58"
            )
        }
        preview = post("preview", files=files)
        self.assertEqual(len(preview["retained"]["LBP-21"]), 9)
        post("import", files=files, note="Confirmed new phone number")
        report = current()
        self.assertEqual(payment(report, "CASH-RC1")["driver"], "LBP-21")
        self.assertEqual(report["drivers"]["LBP-21"]["balance"], 0)
        post("void", key="CASH-RC1", note="Till receipt cancelled")
        self.assertEqual(current()["drivers"]["LBP-21"]["balance"], 3000)
        self.assertEqual(payment(current(), "CASH-RC1")["kind"], "void")
        with self.assertRaises(ValueError):
            post("cash", **fields)

    def test_changed_or_deleted_correction_never_revives_superseded_amount(self):
        chat = source(CHAT)
        correction = chat.splitlines()[11]
        for replacement in (correction + ".", ""):
            files = {CHAT: chat.replace(correction, replacement)}
            post("import", files=files, note="Re-exported cashier messages")
            report = current()
            self.assertEqual(payment(report, "WA-11")["amount"], 20000)
            self.assertEqual(report["drivers"]["LBP-02"]["balance"], 13000)
            self.assertIsNone(case(report, "cash-WA-11")["decision"])
            post("review", key="cash-WA-11", note="Checked this version with cashier")

    def test_cash_correction_replaces_one_receipt_and_can_be_undone(self):
        post(
            "adjust",
            key="WA-11",
            amount=19000,
            driver="LBP-02",
            purpose="payment",
            note="Corrected amount on till stub",
        )
        post("import", files={CHAT: source(CHAT)})
        report = current()
        self.assertEqual(sum(p["source"] == "Cash" for p in report["payments"]), 9)
        self.assertEqual(report["drivers"]["LBP-02"]["balance"], 14000)
        self.assertEqual(payment(report, "WA-11")["covers"][-1], ["2027-02-10", 8000])
        post("adjust", key="WA-11", purpose="undo", note="Original amount confirmed")
        self.assertEqual(current()["drivers"]["LBP-02"]["balance"], 13000)

    def test_claims_with_shared_driver_have_independent_reviews(self):
        extra = (
            "21/02/2027, 11:00 - Ops Yopougon: Ehui dit avoir payé par Wave, à vérifier\n"
            "21/02/2027, 11:01 - Ops Yopougon: Ouattara dit avoir payé hier, à vérifier\n"
        )
        post("import", files={CHAT: source(CHAT) + extra})
        post(
            "review", key="claim05", claim="reject", note="Checked the first claim only"
        )
        report = current()
        claims = [q for q in report["issues"] if q["kind"] == "claim"]
        self.assertEqual(len({q["key"] for q in claims}), 3)
        self.assertCountEqual(
            [q["driver"] for q in claims if not q["decision"]], ["LBP-05", "LBP-21"]
        )
        self.assertEqual(report["drivers"]["LBP-05"]["balance"], 68000)
        self.assertEqual(report["drivers"]["LBP-21"]["balance"], 3000)

    def test_alternate_deposit_wording_and_ambiguous_purpose(self):
        def memo(value):
            return {WAVE: source(WAVE).replace("caution 2/2", value)}

        post("import", files=memo("garantie 2/2"), note="Updated memo")
        report = current()
        self.assertEqual(report["drivers"]["LBP-22"]["deposit"], 100000)
        self.assertEqual(case(report, "depositLBP-22")["kind"], "timing")
        post("import", files=memo("2/2"), note="Unclear purpose")
        key = "T_4A1WD3J54OLAFW"
        report = current()
        self.assertEqual(payment(report, key)["kind"], "pending")
        self.assertEqual(report["drivers"]["LBP-22"]["balance"], 0)
        post(
            "review",
            key=key,
            driver="LBP-22",
            purpose="deposit",
            note="Deposit slip confirmed",
        )
        self.assertEqual(current()["drivers"]["LBP-22"]["deposit"], 100000)

    def test_deposit_case_created_by_allocation_can_be_reviewed(self):
        post(
            "review",
            key=TANOH,
            driver="LBP-21",
            purpose="deposit",
            note="Extra deposit",
        )
        self.assertEqual(current()["drivers"]["LBP-21"]["deposit"], 111000)
        post("review", key="depositLBP-21", note="Checked extra deposit with finance")
        post("import", files={WAVE: source(WAVE)})
        self.assertTrue(case(current(), "depositLBP-21")["decision"])

    def test_undoing_deposit_classification_reopens_dependent_review(self):
        files = {WAVE: source(WAVE).replace("caution 2/2", "2/2")}
        post("import", files=files, note="Ambiguous second instalment")
        key = "T_4A1WD3J54OLAFW"
        post("review", key=key, driver="LBP-22", purpose="deposit", note="Deposit slip")
        self.assertEqual(case(current(), "depositLBP-22")["kind"], "timing")
        post("review", key="depositLBP-22", note="Checked handover time")
        post("review", key=key, undo=True, note="Recheck the second slip")
        report = current()
        self.assertEqual(report["drivers"]["LBP-22"]["deposit"], 50000)
        self.assertEqual(case(report, "depositLBP-22")["kind"], "deposit")
        self.assertIsNone(case(report, "depositLBP-22")["decision"])

    def test_changed_beneficiary_identity_reopens_manual_allocation(self):
        post(
            "review",
            key=TANOH,
            driver="LBP-05",
            purpose="payment",
            note="Receipt supplied",
        )
        self.assertEqual(current()["drivers"]["LBP-05"]["balance"], 57000)
        files = {
            "drivers.csv": source("drivers.csv").replace(
                "Ouattara Ibrahim", "Fofana Jean"
            )
        }
        self.assertEqual(post("preview", files=files)["reopened"], 1)
        post("import", files=files, note="Changed account identity")
        report = current()
        self.assertIsNone(case(report, TANOH)["decision"])
        self.assertFalse(payment(report, TANOH)["driver"])
        self.assertEqual(report["drivers"]["LBP-05"]["balance"], 68000)

    def test_wave_refund_cannot_reverse_intervening_cash(self):
        post("cash", driver="LBP-12", at="2027-02-06T09:00", amount=14000, ref="TILL")
        report = current()
        self.assertEqual(payment(report, REFUND)["covers"], [[ORIGINAL, -14000]])
        self.assertEqual(payment(report, "CASH-TILL").get("reversed", 0), 0)
        files = {
            WAVE: source(WAVE).replace("Remboursement double paiement 05/02", "Retour")
        }
        post("import", files=files, note="Revised refund memo")
        report = current()
        self.assertEqual(payment(report, REFUND)["kind"], "pending")
        self.assertNotIn("CASH-TILL", case(report, "refund" + REFUND)["candidates"])
        post(
            "review",
            key="refund" + REFUND,
            original=ORIGINAL,
            note="Provider confirms original",
        )
        self.assertEqual(payment(current(), REFUND)["covers"], [[ORIGINAL, -14000]])

    def test_simulator_reverses_named_receipt_despite_later_identical_payment(self):
        d = current()["drivers"]["LBP-11"]
        first = gateway.event(d, 11000, d["code"], CUTOFF)
        second = gateway.event(d, 11000, d["code"], CUTOFF)
        target = first["data"]["id"]
        refund = gateway.event(d, 11000, d["code"], CUTOFF, refund=target)
        for event in (first, second, refund):
            self.assertEqual(run.receive(event)["result"], "posted")
        self.assertEqual(run.receive(refund)["result"], "duplicate")
        demo = current()
        self.assertEqual(
            payment(demo, refund["data"]["id"])["covers"], [[target, -11000]]
        )
        self.assertEqual(demo["drivers"]["LBP-11"]["balance"], 55000)
        backup = post("backup")
        post("reset")
        post("restore", backup=backup, confirmed=True)
        self.assertEqual(current()["drivers"]["LBP-11"]["balance"], 55000)
        self.assertEqual(run.receive(first)["result"], "duplicate")
        backup = post("backup")
        backup["state"]["events"].pop()
        backup["checksum"] = run.operations.digest(backup["state"])
        with self.assertRaises(ValueError):
            post("restorePreview", backup=backup)

    def assert_proxy_reopens(self, wave):
        post("review", key=PROXY, note="Verified all eleven receipts")
        files = {WAVE: wave}
        preview = post("preview", files=files)
        self.assertEqual(preview["wallet"]["gaps"], 0)
        self.assertEqual(preview["reopened"], 1)
        self.assertTrue(case(current(), PROXY)["decision"])
        post("import", files=files, note="Replacement statement")
        self.assertIsNone(case(current(), PROXY)["decision"])

    def test_changed_proxy_id_reopens_approval(self):
        self.assert_proxy_reopens(source(WAVE).replace(BLANK_MEMO, "T_DIFFERENT"))

    def test_changed_proxy_amount_reopens_approval_even_if_statement_adds_up(self):
        rows = csv.DictReader(io.StringIO(source(WAVE)))
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=rows.fieldnames)
        writer.writeheader()
        delta = 0
        for row in rows:
            if row["transaction_id"] == BLANK_MEMO:
                row.update(amount="10000", fee="100", net_amount="9900")
                delta = -990
            row["balance_after"] = str(int(row["balance_after"]) + delta)
            writer.writerow(row)
        self.assert_proxy_reopens(out.getvalue())
        self.assertEqual(current()["drivers"]["LBP-04"]["balance"], 11000)
        self.assertFalse(payment(current(), BLANK_MEMO)["driver"])

    def test_holding_one_proxy_receipt_leaves_other_ten_posted(self):
        post("review", key=PROXY, note="Checked this group")
        post(
            "adjust",
            key=BLANK_MEMO,
            purpose="hold",
            note="Sender disputed this transfer",
        )
        report = current()
        self.assertEqual(report["drivers"]["LBP-04"]["balance"], 11000)
        self.assertEqual(payment(report, BLANK_MEMO)["kind"], "pending")
        self.assertEqual(len(case(report, PROXY)["related"]), 10)
        self.assertIsNone(case(report, PROXY)["decision"])
        post("adjust", key=BLANK_MEMO, purpose="undo", note="Payer confirmed by driver")
        self.assertEqual(current()["drivers"]["LBP-04"]["balance"], 0)

    def test_optional_independent_wallet_endpoints(self):
        fields = dict(files={}, opening="1250000", closing="5502210")
        for bad in (dict(opening="1250001"), dict(closing=""), dict(closing="5502209")):
            with self.assertRaises(ValueError):
                post("import", **(fields | bad))
        self.assertFalse(current()["portalChecked"])
        self.assertTrue(post("preview", **fields)["portalChecked"])
        post("import", **fields)
        self.assertTrue(current()["portalChecked"])
        post("import", files={WAVE: source(WAVE)})
        self.assertFalse(current()["portalChecked"])

    def test_missing_claim_needs_supervisor_review(self):
        chat = source(CHAT).splitlines()
        del chat[22]
        post("import", files={CHAT: "\n".join(chat)}, note="New chat snapshot")
        alert = next(q for q in current()["issues"] if q["kind"] == "importChange")
        self.assertEqual(alert["affected"], ["LBP-05"])
        self.assertIn("Ouattara", alert["evidence"])

    def test_manual_deposit_and_already_recorded_cash(self):
        fields = dict(driver="LBP-02", at=CUTOFF, amount=20000)
        with self.assertRaises(ValueError):
            post("cash", ref="WA-11", **fields)
        post("cash", ref="D1", purpose="deposit", **fields)
        self.assertEqual(current()["drivers"]["LBP-02"]["balance"], 13000)
        self.assertEqual(current()["drivers"]["LBP-02"]["deposit"], 20000)
        post("void", key="CASH-D1", note="Deposit returned")
        self.assertEqual(current()["drivers"]["LBP-02"]["deposit"], 0)

    def test_return_to_original_sender_after_manual_beneficiary_decision(self):
        with (
            patch.object(
                gateway, "deliver", side_effect=lambda evt, port: run.receive(evt)
            ),
        ):
            run.simulate(
                dict(mode="pay", driver="LBP-10", amount=11000, reference="LBP-11")
            )
            first = run.load(False)["events"][0]["data"]
            run.update(
                dict(
                    op="review",
                    key=first["id"],
                    driver="LBP-11",
                    note="Proof of third-party transfer",
                    rev=1,
                ),
                False,
            )
            self.assertEqual(
                run.report(run.load(False))["drivers"]["LBP-11"]["balance"], 55000
            )
            run.simulate(dict(mode="refund"))
            refund = run.load(False)["events"][-1]["data"]
            self.assertEqual(refund["sender_mobile"], first["sender_mobile"])
            self.assertEqual(refund["original"], first["id"])
            self.assertEqual(
                run.report(run.load(False))["drivers"]["LBP-11"]["balance"], 66000
            )
