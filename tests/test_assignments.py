"""Schedule and evidence controls. No test touches the operator's workspace."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app.ledger import DATA, RULES, close

ASSIGN = "vehicle_assignments.csv"
DRIVERS = "drivers.csv"
CARS = "vehicles.csv"
TRIPS = "yango_daily_earnings.csv"
CHAT = "whatsapp_ops_group_export.txt"
LOG = "downtime_log.csv"


def source(name):
    return (DATA / name).read_text(encoding="utf-8-sig")


def case(report, key):
    return next(q for q in report["issues"] if q["key"] == key)


class Schedule(unittest.TestCase):
    def test_uncovered_contract_versus_vacant_car(self):
        rows = source(ASSIGN).replace(
            "V-11,LBP-11,2027-01-18,", "V-11,LBP-11,2027-01-18,2027-02-13"
        )
        report = close({ASSIGN: rows})
        gaps = [q for q in report["issues"] if q["kind"] == "assignment"]
        self.assertEqual([q["driver"] for q in gaps], ["LBP-11"])
        self.assertEqual(gaps[0]["evidence"], "LBP-11 · 2027-02-14 → 2027-02-21")
        self.assertEqual(report["drivers"]["LBP-11"]["vehicle"], "")
        # No invented charges for the vacant V-09 between two contracts.
        for code in ("LBP-09", "LBP-21"):
            days = report["drivers"][code]["days"]
            self.assertNotIn("2027-02-11", [c["date"] for c in days])

    def test_future_assignment_has_no_current_charges(self):
        report = close(
            {
                DRIVERS: source(DRIVERS)
                + "LBP-23,New Driver,0100000001,,,V-22,2027-02-23,,active,0,\n",
                CARS: source(CARS)
                + "V-22,0000 AB 01,Car,2023,Economy,11000,2028-12-31\n",
                ASSIGN: source(ASSIGN) + "V-22,LBP-23,2027-02-23,\n",
            }
        )
        d = report["drivers"]["LBP-23"]
        self.assertEqual((d["expected"], d["days"], d["balance"]), (0, [], 0))
        self.assertEqual(d["status"], "planned")
        self.assertFalse(report["cars"]["V-22"]["driver"])
        self.assertFalse(any(q["driver"] == d["code"] for q in report["issues"]))

    def test_future_driver_without_vehicle(self):
        data = (
            source(DRIVERS) + "LBP-23,New Driver,0100000001,,,,2027-02-23,,active,0,\n"
        )
        report = close({DRIVERS: data})
        d = report["drivers"]["LBP-23"]
        self.assertEqual((d["status"], d["balance"], d["behind"]), ("planned", 0, None))
        self.assertFalse(any(q["driver"] == d["code"] for q in report["issues"]))
        later = close({DRIVERS: data}, cutoff="2027-02-24T08:00")
        self.assertEqual(case(later, "assignment-LBP-23")["driver"], "LBP-23")

    def test_configurable_free_weekdays_and_sunday_incident(self):
        report = close(rules=dict(RULES, free_weekdays=[0]))
        days = report["drivers"]["LBP-01"]["days"]
        self.assertEqual((days[0]["reason"], days[0]["due"]), ("free", 0))
        self.assertEqual((days[6]["reason"], days[6]["due"]), ("daily", 11000))
        self.assertEqual((days[13]["reason"], days[13]["due"]), ("unknown", 11000))
        self.assertTrue(case(report, "DT-04")["canWaive"])

    def test_waiver_reopens_when_trip_evidence_changes(self):
        log = source(LOG) + "NEW,V-11,2027-02-17,2027-02-18,Garage,Ops,\n"
        row = "2027-02-17,c94c9b0b692ec20dce39650c24ecb2ea,Driver,8722 ZB 01,8,4,10000,0\n"

        def post(op, **fields):
            req = dict(
                op=op, cutoff=RULES["cutoff"], rev=run.load(False)["rev"], **fields
            )
            return run.update(req, False)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(run, "HOME", Path(folder)),
        ):
            post("import", files={LOG: log})
            post(
                "review", key="NEW", waive=True, note="Both days checked at the garage"
            )
            post("import", files={LOG: log})
            self.assertEqual(
                run.report(run.load(False))["drivers"]["LBP-11"]["balance"], 44000
            )
            files = {TRIPS: source(TRIPS) + row}
            self.assertEqual(post("preview", files=files)["reopened"], 1)
            post(
                "import",
                files=files,
                note="New trip record conflicts with prior waiver",
            )
            report = run.report(run.load(False))
            self.assertIsNone(case(report, "NEW")["decision"])
            self.assertEqual(report["drivers"]["LBP-11"]["balance"], 66000)

    def test_observed_zero_is_distinct_from_missing(self):
        row = "2027-02-09,c32b0843fbbb7be8f9f8fb9325670552,Lassina C.,4512 GU 01,0,0,0,0\n"
        days = close({TRIPS: source(TRIPS) + row})["drivers"]["LBP-08"]["days"]
        self.assertEqual(days[8]["trips"], 0)
        self.assertIsNone(days[9]["trips"])
        self.assertEqual([c["due"] for c in days[8:11]], [0, 0, 0])
        with self.assertRaises(ValueError):
            close({TRIPS: source(TRIPS) + row + row})

    def test_changed_or_missing_dated_proof_reopens_repair(self):
        original = source(CHAT)
        proof = original.splitlines()[13]
        revised = proof.replace("11/02/2027", "12/02/2027")
        for chat in (
            original.replace(proof, revised),
            original.replace(proof, ""),
            original + revised + "\n",
        ):
            with self.subTest(message=chat.splitlines()[13]):
                report = close({CHAT: chat})
                info = report["cars"]["V-08"]["outages"][0]
                self.assertFalse(case(report, "DT-03")["canWaive"])
                self.assertEqual(info["last"], "")
                self.assertEqual(revised in info["proof"], revised in chat)
                self.assertEqual(proof in info["proof"], proof in chat)
                self.assertEqual(report["drivers"]["LBP-08"]["balance"], 33000)

    def test_later_unrelated_message_preserves_verified_repair(self):
        chat = (
            source(CHAT) + "21/02/2027, 11:00 - Ops: Coulibaly confirme un paiement\n"
        )
        report = close({CHAT: chat})
        self.assertEqual(report["cars"]["V-08"]["outages"][0]["last"], "2027-02-11")
        self.assertEqual(report["drivers"]["LBP-08"]["balance"], 0)

    def test_empty_or_partial_feed_cannot_prove_an_outage(self):
        log = source(LOG) + "NEW,V-11,2027-02-17,2027-02-18,Test,Ops,\n"
        rows = source(TRIPS).splitlines()
        for feed in (rows[:1], [r for r in rows if not r.startswith("2027-02-18,")]):
            with self.subTest(rows=len(feed)):
                report = close(
                    {LOG: log, TRIPS: "\n".join(feed)},
                    decisions={"NEW": {"waive": True}},
                )
                self.assertIn("LBP-11", case(report, "tripFeed")["affected"])
                self.assertFalse(case(report, "NEW")["canWaive"])
                self.assertEqual(report["drivers"]["LBP-11"]["balance"], 66000)

    def test_conflicting_profile_blocks_waiver_for_the_plate(self):
        row = "2027-02-09,c94c9b0b692ec20dce39650c24ecb2ea,Driver,4512 GU 01,8,4,10000,0\n"
        report = close({TRIPS: source(TRIPS) + row})
        mismatch = next(q for q in report["issues"] if q["kind"] == "yango")
        self.assertCountEqual(mismatch["affected"], ["LBP-01", "LBP-08"])
        self.assertIn("2027-02-09 · 8", case(report, "DT-03")["evidence"])
        driver = report["drivers"]["LBP-08"]
        self.assertEqual(driver["days"][8]["reason"], "disputed")
        self.assertEqual(driver["balance"], 11000)
        # The conflicting row cannot be counted as this driver's own trips.
        self.assertIsNone(driver["days"][8]["trips"])

    def test_new_outage_across_handover_flags_both_drivers(self):
        log = source(LOG) + "HANDOVER,V-09,2027-02-10,2027-02-12,Test,Ops,\n"
        report = close({LOG: log}, decisions={"HANDOVER": {"waive": True}})
        q = case(report, "HANDOVER")
        self.assertCountEqual(q["affected"], ["LBP-09", "LBP-21"])
        self.assertFalse(q["canWaive"])
        self.assertEqual(report["drivers"]["LBP-09"]["balance"], 85000)
        self.assertEqual(report["drivers"]["LBP-21"]["balance"], 3000)
