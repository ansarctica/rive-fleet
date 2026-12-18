"""Independent check of the 22 February sample. Only the repeatability test runs the app."""

import csv
import re
import tempfile
import unittest
from datetime import date, datetime
from operator import itemgetter
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "fleet_dataset"
EXPORTS = ROOT / "results"
REFUNDED = "T_49IIOJ767BH9VI"  # Sanogo's second payment on 5 February


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class Movement(NamedTuple):
    driver: str
    timestamp: str
    channel: str
    kind: str
    amount: int
    fee: int = 0
    reversed: int = 0


def intervals(items):
    """Place each amount end to end on a cumulative XOF axis."""
    start = 0
    for key, amount in items:
        yield key, start, start + amount
        start += amount


class Reconciliation(unittest.TestCase):
    def unique(self, path, *fields):
        records = rows(path)
        key = itemgetter(*fields)
        indexed = {key(r): r for r in records}
        self.assertEqual(
            len(indexed), len(records), f"Duplicate {fields} in {path.name}"
        )
        return indexed

    def check_export(self, name, keys, columns, expected):
        actual = self.unique(EXPORTS / name, *keys.split())
        self.assertSetEqual(set(actual), set(expected), name)
        for key, values in expected.items():
            fields = tuple(actual[key][col] for col in columns.split())
            self.assertEqual(fields, tuple(map(str, values)), f"{name} {key}")

    def movements(self, drivers, chat):
        phones = {}
        for code, driver in drivers.items():
            for field in ("phone", "phone_2"):
                if driver[field]:
                    number = re.sub(r"\D", "", driver[field])[-10:]
                    self.assertNotIn(number, phones)
                    phones[number] = code
        # Direct phone matches include Doumbia despite his LBP-03 memo.
        proxies = {"KOFFI ADJOUA MARIE": "LBP-04", "DIOMANDE YACOUBA": "LBP-19"}
        wave = rows(SOURCE / "wave_business_transactions.csv")
        by_id = {r["transaction_id"]: r for r in wave}
        self.assertEqual((len(wave), len(by_id)), (328, 327))
        for r in wave:
            self.assertEqual(r, by_id[r["transaction_id"]])

        tx = {}
        balance, fees = 1_250_000, 0  # opening implied by the first net movement
        for r in sorted(by_id.values(), key=itemgetter("timestamp")):
            key, stamp = r["transaction_id"], r["timestamp"]
            self.assertTrue("2027-02-01" <= stamp <= "2027-02-22T08:00:00Z")
            self.assertEqual((r["currency"], r["status"]), ("XOF", "succeeded"))
            amount, fee = int(r["amount"]), int(r["fee"])
            fees += fee
            balance += amount - fee
            self.assertEqual(int(r["net_amount"]), amount - fee, key)
            self.assertEqual(int(r["balance_after"]), balance, key)
            owner, kind = "", "other"
            if r["type"] in ("merchant_payment", "refund"):
                owner = phones.get(r["counterparty_mobile"][-10:]) or proxies.get(
                    r["counterparty_name"], ""
                )
                self.assertEqual(not owner, key == "T_DPBC2ZTDETKJLT")
                kind = "deposit" if "caution" in r["payment_reason"] else "payment"
                if amount < 0:
                    self.assertEqual(
                        (key, owner, amount), ("T_GAUEXFMOYWTX80", "LBP-12", -14000)
                    )
                    kind = "refund"
            reversal = 14000 if key == REFUNDED else 0
            tx[key] = Movement(
                owner, stamp.removesuffix("Z"), "Wave", kind, amount, fee, reversal
            )
        self.assertEqual((balance, fees), (5_502_210, 42_790))

        # Hand count of Bamba's till messages. Line 12 replaces the amount on line 11.
        cash = {3: 22, 6: 22, 8: 22, 11: 20, 16: 22, 17: 11, 21: 22, 25: 11, 26: 11}
        self.assertIn("20 000, pas 22 000", chat[11])
        self.assertEqual(sum(cash.values()), 163)
        for n, thousands in cash.items():
            self.assertIn("Caisse Bureau: Bamba", chat[n - 1])
            at = datetime.strptime(chat[n - 1][:17], "%d/%m/%Y, %H:%M")
            tx[f"WA-{n}"] = Movement(
                "LBP-02", at.isoformat(), "Cash", "payment", thousands * 1000
            )
        return tx

    def test_sample_and_fifo(self):
        drivers = self.unique(SOURCE / "drivers.csv", "driver_code")
        cars = self.unique(SOURCE / "vehicles.csv", "vehicle_code")
        assignments = rows(SOURCE / "vehicle_assignments.csv")
        trips = self.unique(
            SOURCE / "yango_daily_earnings.csv", "vehicle_plate", "date"
        )
        chat = (
            (SOURCE / "whatsapp_ops_group_export.txt")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        tx = self.movements(drivers, chat)

        # Only the impound and clutch repair qualify. The garage released V-08
        # on the 11th for a return to service the next morning.
        log = self.unique(SOURCE / "downtime_log.csv", "id")
        self.assertEqual(log["DT-02"]["vehicle"], cars["V-15"]["plate"])
        self.assertEqual(log["DT-03"]["vehicle"], "V-08")
        self.assertTrue(
            chat[13].startswith("11/02/2027") and "reprend demain" in chat[13]
        )
        waived = {("V-15", 3), ("V-15", 4), ("V-08", 9), ("V-08", 10), ("V-08", 11)}

        accounts, charges, allocations = {}, {}, {}
        for code, d in drivers.items():
            car, rate = "", 0
            opening = int(d["opening_balance_xof_2027_01_31"])
            dues = {"opening": opening} if opening > 0 else {}
            observations = {"opening": ("", "")}
            for n in range(1, 22):
                day = date(2027, 2, n)
                iso = str(day)
                if not d["contract_start"] <= iso <= (d["contract_end"] or "9999"):
                    continue
                (car,) = [
                    a["vehicle_code"]
                    for a in assignments
                    if a["driver_code"] == code
                    and a["assigned_from"] <= iso <= (a["assigned_to"] or "9999")
                ]
                rate = {"Economy": 11000, "Comfort": 14000}[cars[car]["category"]]
                self.assertEqual(int(cars[car]["daily_rate_xof"]), rate)
                dues[iso] = 0 if day.isoweekday() == 7 or (car, n) in waived else rate
                row = trips.get((cars[car]["plate"], iso))
                observations[iso] = (car, row["trips"] if row else "")

            self.assertGreater(rate, 0, code)
            mine = sorted(
                (p.timestamp, key, p) for key, p in tx.items() if p.driver == code
            )
            deposit = sum(p.amount for _, _, p in mine if p.kind == "deposit")
            paid = sum(p.amount for _, _, p in mine if p.kind in ("payment", "refund"))
            total = sum(dues.values())
            expected = total - max(0, opening)
            net = opening + expected - paid
            accounts[code] = (
                car,
                rate,
                opening,
                expected,
                paid,
                net,
                round(max(0, net) / rate, 2),
                deposit,
            )

            receipts = [("opening", max(0, -opening))]
            for _, key, p in mine:
                if p.kind == "payment":
                    receipts.append((key, p.amount - p.reversed))
                elif p.kind == "refund":
                    allocations[code, key, REFUNDED] = (p.amount,)

            # FIFO is the overlap between cumulative payment and charge intervals.
            # A final interval beyond total due absorbs any unused credit.
            available = sum(amount for _, amount in receipts)
            self.assertEqual(total - available, net, code)
            for day, lo, hi in intervals(dues.items()):
                left = max(0, hi - max(lo, available))
                charges[code, day] = (*observations[day], hi - lo, left)
            dues["credit"] = max(0, available - total)
            for key, start, end in intervals(receipts):
                for day, lo, hi in intervals(dues.items()):
                    part = min(end, hi) - max(start, lo)
                    if part > 0:
                        allocations[code, key, day] = (part,)

        self.assertEqual(
            (len(accounts), len(tx), len(charges), len(allocations)),
            (22, 336, 438, 413),
        )
        self.assertEqual(
            sum(row[1] == "" for (_, day), row in charges.items() if day != "opening"),
            57,
        )
        self.check_export(
            "balances.csv",
            "driver",
            "vehicle rate_xof opening_xof expected_xof received_xof balance_xof days_behind deposit_xof",
            accounts,
        )
        self.check_export(
            "transactions.csv",
            "id",
            "driver timestamp channel type amount_xof fee_xof reversed_xof",
            tx,
        )
        self.check_export(
            "charges.csv",
            "driver day",
            "vehicle trips charge_xof outstanding_xof",
            charges,
        )
        self.check_export(
            "allocations.csv",
            "driver receipt covered_day_or_reversal_target",
            "amount_xof",
            allocations,
        )

    def test_export_repeatability(self):
        from results import generate

        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            generate(dest)
            for name in (
                "balances",
                "charges",
                "transactions",
                "allocations",
                "exceptions",
            ):
                file = name + ".csv"
                self.assertTrue(
                    (dest / file).read_bytes() == (EXPORTS / file).read_bytes(),
                    f"Regenerated {file} differs from the bundled export",
                )
