"""Boundary dates, assignment changes and evidence independent of the sample close."""

import unittest
from unittest.mock import patch

import run
from app.imports import evidence, rate_scenario, report, revalidate
from app.ledger import DATA, RULES, close
from app.operations import cash_entry

ASSIGN = "vehicle_assignments.csv"
CARS = "vehicles.csv"
TRIPS = "yango_daily_earnings.csv"
LOG = "downtime_log.csv"
CHAT = "whatsapp_ops_group_export.txt"
PROFILE = "c32b0843fbbb7be8f9f8fb9325670552"


def source(name):
    return (DATA / name).read_text(encoding="utf-8-sig")


def case(snapshot, key):
    return next(q for q in snapshot["issues"] if q["key"] == key)


class CalendarTests(unittest.TestCase):
    def test_multi_year_close_includes_leap_day_and_limits_horizon(self):
        rules = dict(RULES, rates_from={"2028-02-29": {"Economy": 12000}})
        r = close(rules=rules, cutoff="2028-03-01T08:00")
        day = r["drivers"]["LBP-01"]["days"][-1]
        self.assertEqual((day["date"], day["due"]), ("2028-02-29", 12000))
        self.assertEqual(r["drivers"]["LBP-09"]["balance"], 85000)
        self.assertEqual(r["cars"]["V-01"]["insuranceStatus"], "expired")
        self.assertEqual(
            close(rules=dict(RULES, max_close_days=21))["end"], "2027-02-21"
        )
        with self.assertRaisesRegex(ValueError, "Cutoff"):
            close(rules=dict(RULES, max_close_days=20))

    def test_holiday_and_makeup_sunday(self):
        rules = dict(RULES, free_dates=["2027-02-01"], billable_dates=["14/02/2027"])
        r = close(rules=rules)
        days = r["drivers"]["LBP-01"]["days"]
        self.assertEqual((days[0]["reason"], days[0]["due"]), ("free", 0))
        self.assertEqual((days[6]["reason"], days[6]["due"]), ("sunday", 0))
        self.assertEqual((days[13]["reason"], days[13]["due"]), ("unknown", 11000))
        self.assertTrue(case(r, "DT-04")["canWaive"])
        self.assertEqual(r["drivers"]["LBP-01"]["balance"], 0)

    def test_conflicting_rules_fail_before_posting(self):
        for delta in (
            dict(free_weekdays=[7]),
            dict(free_weekdays=[True]),
            dict(free_dates=["2027-02-14"], billable_dates=["14/02/2027"]),
            dict(rate_overrides={"Economy": 12000.5}),
            dict(rates_from={"2027-02-25": {"Economy": -18000}}),
            dict(
                rates_from={
                    "2027-02-19": {"Economy": 13000},
                    "19/02/2027": {"Economy": 11000},
                }
            ),
        ):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                close(rules=dict(RULES, **delta))

    def test_scenario_honors_later_changes_in_calendar_order(self):
        # 15–17 February use 12k in the preview. The 18th onward still uses 13k.
        rules = dict(RULES, rates_from={"18/02/2027": {"Economy": 13000}})
        state = run.fresh()
        before = report(state, rules)
        with patch("app.imports.RULES", rules):
            preview = rate_scenario(
                state, before, dict(category="Economy", since="2027-02-15", rate=12000)
            )
        self.assertIn(["LBP-01", 6000, 9000, 0.69], preview["changes"])
        self.assertEqual(rules["rates_from"], {"18/02/2027": {"Economy": 13000}})

    def test_new_vehicle_this_morning_does_not_reprice_yesterday(self):
        assignments = source(ASSIGN).replace(
            "V-20,LBP-20,2027-01-18,", "V-20,LBP-20,2027-01-18,2027-02-21"
        )
        files = {
            ASSIGN: assignments + "V-22,LBP-20,2027-02-22,\n",
            CARS: source(CARS) + "V-22,0000 AA 01,Car,2026,XL,16000,2029-01-01\n",
        }
        r = close(files)
        driver = r["drivers"]["LBP-20"]
        self.assertEqual((driver["vehicle"], driver["rate"]), ("V-22", 14000))
        self.assertEqual((driver["expected"], driver["balance"]), (252000, 0))
        self.assertEqual(r["cars"]["V-22"]["driver"], "LBP-20")
        self.assertEqual(r["cars"]["V-20"]["driver"], "")
        morning = next(p for p in r["payments"] if p["driver"] == "LBP-20")
        self.assertEqual(morning["amount"], 14000)
        self.assertTrue(morning["partial"])
        tomorrow = close(files, cutoff="2027-02-23T08:00")["drivers"]["LBP-20"]
        self.assertEqual((tomorrow["balance"], tomorrow["behind"]), (16000, 1))

    def test_future_overlaps_and_unassigned_start(self):
        assignments = source(ASSIGN)
        with self.assertRaisesRegex(ValueError, "Overlap"):
            close({ASSIGN: assignments + "V-02,LBP-01,2027-03-01,\n"})
        files = {
            ASSIGN: assignments.replace(
                "V-01,LBP-01,2027-01-18,", "V-01,LBP-01,2027-01-18,2027-02-21"
            )
        }
        r = close(files)
        self.assertTrue(case(r, "assignment-LBP-01")["unassignedToday"])
        self.assertEqual(r["drivers"]["LBP-01"]["balance"], 0)

    def test_todays_duplicate_outage_is_refused_now(self):
        log = source(LOG) + "A,V-01,2027-02-22,,Garage,Ops,\n"
        with self.assertRaisesRegex(ValueError, "Overlap"):
            close({LOG: log + "B,4054 wk-01,2027-02-22,2027-02-22,Repair,Ops,\n"})

    def test_deadlines_are_inclusive_and_never_change_debt(self):
        cars = source(CARS)
        for value, status, days in [
            ("2027-02-21", "expired", -1),
            ("22/02/2027", "soon", 0),
            ("2027-03-24", "soon", 30),
            ("2027-03-25", "valid", 31),
            ("", "unknown", None),
            ("bad", "unknown", None),
        ]:
            with self.subTest(value=value):
                r = close({CARS: cars.replace("2027-12-31", value, 1)})
                car = r["cars"]["V-01"]
                self.assertEqual(
                    (car["insuranceStatus"], car["insuranceDays"]), (status, days)
                )
                self.assertEqual(r["drivers"]["LBP-01"]["balance"], 0)


class EvidenceTests(unittest.TestCase):
    def test_missing_register_id_and_conflicting_profiles(self):
        feed = source(TRIPS).replace("d680975d9bcf2213388e97eb42e88d51", "other", 1)
        r = close({TRIPS: feed})
        self.assertEqual(case(r, "linkLBP-19")["kind"], "yango")
        driver = r["drivers"]["LBP-19"]
        self.assertTrue(all(c["trips"] is None for c in driver["days"]))
        self.assertEqual(driver["balance"], close()["drivers"]["LBP-19"]["balance"])

    def test_today_uses_the_regular_sunday_calendar(self):
        r = close(cutoff="2027-02-14T08:00")
        self.assertEqual(r["cars"]["V-01"]["outages"][0]["reason"], "sunday")
        self.assertTrue(r["cars"]["V-01"]["uncertain"])

    def test_plate_variations_match_but_collisions_are_rejected(self):
        feed = source(TRIPS).replace("4054 WK 01", " 4054-wK01 ")
        self.assertEqual(
            close({TRIPS: feed})["drivers"]["LBP-01"]["days"],
            close()["drivers"]["LBP-01"]["days"],
        )
        with self.assertRaisesRegex(ValueError, "plate"):
            close({CARS: source(CARS).replace("2333 HX 01", "4054-wK01")})

    def test_conflicting_activity_holds_only_affected_repair_day(self):
        for row in (
            "4512 GU 01,0,4.5,0,0",
            "4512 GU 01,0,0,3000,0",
            "1234 AA 01,3,1.5,7000,2000",
        ):
            with self.subTest(observation=row):
                feed = source(TRIPS) + f"2027-02-10,{PROFILE},Lassina,{row}\n"
                r = close({TRIPS: feed}, decisions={"DT-03": {"waive": True}})
                self.assertFalse(case(r, "DT-03")["canWaive"])
                driver = r["drivers"]["LBP-08"]
                self.assertEqual(
                    [d["due"] for d in driver["days"][8:11]], [0, 11000, 0]
                )
                self.assertEqual(driver["balance"], 11000)

    def test_similar_vehicle_code_is_not_repair_evidence(self):
        chat = source(CHAT) + "10/02/2027, 11:00 - Ops: V-080 disponible\n"
        self.assertEqual(close({CHAT: chat})["drivers"]["LBP-08"]["balance"], 0)

    def test_revised_repair_by_plate_reopens_proof(self):
        chat = source(CHAT) + "10/02/2027, 11:00 - Ops: 4512-gu01 disponible\n"
        r = close({CHAT: chat})
        self.assertFalse(case(r, "DT-03")["canWaive"])
        self.assertIn("4512-gu01", case(r, "DT-03")["evidence"])

    def test_recycled_incident_id_cannot_establish_availability(self):
        log = source(LOG).replace("DT-03,V-08,2027-02-09", "DT-03,V-10,2027-02-22")
        car = close({LOG: log})["cars"]["V-10"]
        self.assertFalse(car["offline"])
        self.assertTrue(car["uncertain"])
        self.assertEqual(car["outages"][0]["proof"], "")

    def test_changed_tariff_reopens_manual_waiver(self):
        state = run.fresh()
        state["files"][LOG] = source(LOG) + "A,V-11,2027-02-17,2027-02-17,Repair,Ops,\n"
        state["decisions"]["A"] = dict(
            waive=True, evidence=evidence(report(state))["A"]
        )
        self.assertEqual(revalidate(state), 0)
        self.assertEqual(report(state)["drivers"]["LBP-11"]["balance"], 55000)
        state["files"][CARS] = source(CARS).replace(
            "8722 ZB 01,Toyota Yaris,2023,Economy,11000",
            "8722 ZB 01,Toyota Yaris,2023,Economy,12000",
        )
        self.assertEqual(revalidate(state), 1)
        self.assertIsNone(case(report(state), "A")["decision"])

    def test_prior_contract_deposit_needs_its_historical_record(self):
        state = run.fresh()
        row = cash_entry(
            state,
            report(state)["drivers"],
            dict(
                driver="LBP-01",
                ref="D1",
                purpose="deposit",
                amount=100000,
                at=state["cutoff"],
            ),
        )
        state["extra"].append(row)
        r = report(state)
        self.assertEqual(case(r, "depositLBP-01")["related"], ["CASH-D1"])
        self.assertEqual(r["drivers"]["LBP-01"]["balance"], 0)


if __name__ == "__main__":
    unittest.main()
