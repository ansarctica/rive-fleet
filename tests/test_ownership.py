"""Purchase examples are computed from the same net daily allocations as debt."""

import unittest
from copy import deepcopy

from app import gateway, ownership
from app.ledger import DATA, close


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.report = close()

    def save(self, date="2027-02-01", status="active", driver="LBP-11", **changes):
        fields = dict(
            driver=driver, status=status, date=date, share=25, target=1_000_000
        )
        return ownership.record(self.state, self.report, {**fields, **changes})

    def progress(self, code="LBP-11"):
        return ownership.summary(self.state, self.report, code)

    def test_terms_opt_in_only_and_do_not_change_the_close(self):
        original = deepcopy(self.report)
        self.assertIsNone(self.progress())
        self.save(share="25", target="1000000", accumulated=999999)
        self.assertIsNone(self.progress("LBP-02"))
        result = self.progress()
        self.assertIs(result["demo"], True)
        self.assertEqual(result["accumulated"], 33000)
        self.assertEqual(result["remaining"], 967000)
        self.assertEqual(result["percent"], 3.3)
        self.assertEqual(len(result["contributions"]), 12)
        self.assertNotIn("identity", result)
        self.assertEqual(self.report, original)
        self.assertEqual(
            sum(max(0, d["balance"]) for d in self.report["drivers"].values()), 321000
        )

    def test_eligible_funding_excludes_opening_items_deposits_and_credit(self):
        for driver, funded in (
            ("LBP-02", 185000),  # 196k less 11k repaying opening debt
            ("LBP-07", 240000),  # 270k less 30k credit, excludes 12k brought in
            ("LBP-17", 187000),  # first day fully paid by an opening credit
            ("LBP-21", 85000),  # excludes 100k security deposit
            ("LBP-15", 176000),  # excludes waived days
        ):
            with self.subTest(driver=driver):
                self.save(
                    max(self.report["drivers"][driver]["since"], "2027-02-01"),
                    driver=driver,
                )
                rows = self.progress(driver)["contributions"]
                self.assertEqual(sum(row["paid"] for row in rows), funded)
                self.assertEqual(sum(row["amount"] for row in rows), funded // 4)
        self.assertEqual(
            self.progress("LBP-02")["contributions"][-1],
            dict(date="2027-02-19", paid=9000, share=25, amount=2250),
        )

    def test_round_once_per_service_day_and_follow_partial_refunds(self):
        self.save()
        driver = self.report["drivers"]["LBP-11"]

        def row(amount, refund=None):
            return gateway.normalize(
                gateway.event(
                    driver, amount, driver["code"], self.report["cutoff"], refund
                )
            )

        extra = [row(5002), row(5002)]
        self.report = close(extra=extra)
        contribution = self.progress()["contributions"][-1]
        self.assertEqual(contribution["date"], "2027-02-15")
        self.assertEqual(contribution["paid"], 10004)
        self.assertEqual(contribution["amount"], 2501)
        extra.append(row(1002, extra[0]["transaction_id"]))
        self.report = close(extra=extra)
        self.assertEqual(self.progress()["accumulated"], 35250)
        extra.extend(
            row(4000 if i == 0 else 5002, extra[i]["transaction_id"]) for i in range(2)
        )
        self.report = close(extra=extra)
        self.assertEqual(self.progress()["accumulated"], 33000)

    def test_pause_resume_and_end_apply_to_charge_dates(self):
        self.save("2027-02-04")
        self.save("2027-02-05", "paused")
        self.save("2027-02-12", share=50)
        self.save("2027-02-16", "ended")
        self.assertEqual(self.progress()["status"], "ended")
        self.assertEqual(self.progress()["accumulated"], 2750 + 5500 * 2)
        # Late settlement clears Feb 15 and 16. Only Feb 15 was eligible.
        payment = gateway.event(
            self.report["drivers"]["LBP-11"], 22000, "LBP-11", self.report["cutoff"]
        )
        self.report = close(extra=[gateway.normalize(payment)])
        self.assertEqual(self.progress()["accumulated"], 2750 + 5500 * 3)
        with self.assertRaises(ValueError):
            self.save("2027-02-17")

    def test_target_cap_and_dated_increase_leave_past_days_unchanged(self):
        self.save(target=3000)
        before = self.progress()
        self.assertEqual([r["amount"] for r in before["contributions"]], [2750, 250])
        self.assertEqual((before["percent"], before["remaining"]), (100, 0))
        self.save("2027-02-13", target=10000)
        after = self.progress()
        self.assertEqual(after["accumulated"], 5750)
        self.assertEqual(after["contributions"][:2], before["contributions"])
        with self.assertRaises(ValueError):
            self.save("2027-02-14", target=6000)

    def test_vehicle_handover_retains_earned_days_without_transfer(self):
        self.save()
        assignments, cars = "vehicle_assignments.csv", "vehicles.csv"
        original = (DATA / assignments).read_text(encoding="utf-8-sig")
        edited = original.replace(
            "V-11,LBP-11,2027-01-18,", "V-11,LBP-11,2027-01-18,2027-02-06"
        )
        self.report = close(
            files={
                assignments: edited + "V-22,LBP-11,2027-02-07,\n",
                cars: (DATA / cars).read_text(encoding="utf-8-sig")
                + "V-22,0000 AA 01,Car,2026,Economy,11000,2029-01-01\n",
            }
        )
        ownership.validate(self.state, self.report)
        self.assertEqual(self.progress()["vehicle"], "V-11")
        self.assertEqual(self.progress()["status"], "unassigned")
        self.assertEqual(self.progress()["accumulated"], 6 * 2750)
        with self.assertRaises(ValueError):
            self.save("2027-02-09", share=30)
        self.save("2027-02-09", "ended")
        self.assertEqual(self.progress()["accumulated"], 6 * 2750)

    def test_departure_and_next_driver_are_separate(self):
        self.save(driver="LBP-09")
        self.assertEqual(self.progress("LBP-09")["status"], "unassigned")
        self.assertEqual(self.progress("LBP-09")["accumulated"], 3500)
        self.assertIsNone(self.progress("LBP-21"))
        with self.assertRaises(ValueError):
            self.save("2027-02-12", driver="LBP-09", share=50)
        self.save("2027-02-12", driver="LBP-21")
        self.assertEqual(self.progress("LBP-21")["accumulated"], 21250)

    def test_strict_input_and_chronology(self):
        for bad in (
            dict(target=1.1),
            dict(target=True),
            dict(target=0),
            dict(target=10**9),
            dict(share=False),
            dict(share="1.5"),
            dict(share=101),
            dict(share=0),
            dict(date="2027-02-23"),
            dict(date="2027-01-31"),
            dict(date=""),
            dict(status="paused"),
            dict(status="ended"),
            dict(status="unknown"),
            dict(driver="LBP-X"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.save(**bad)
        self.assertEqual(self.state, {})
        self.save("2027-02-22")
        self.assertEqual(self.progress()["accumulated"], 0)
        for date in ("2027-02-21", "2027-02-22"):
            with self.assertRaises(ValueError):
                self.save(date, "paused")
        self.assertEqual(len(self.progress()["terms"]), 1)

    def test_restored_terms_rechecked_and_recycled_codes_rejected(self):
        self.save()
        for changes in (
            dict(target=-1),
            dict(share=True),
            dict(status="paused"),
            dict(date="2027-02-25"),
            dict(note="private"),
        ):
            restored = deepcopy(self.state)
            restored["ownership"]["LBP-11"]["terms"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ownership.validate(restored, self.report)
        self.report["drivers"]["LBP-11"]["name"] = "Another driver"
        with self.assertRaises(ValueError):
            ownership.validate(self.state, self.report)
        with self.assertRaises(ValueError):
            self.progress()


if __name__ == "__main__":
    unittest.main()
