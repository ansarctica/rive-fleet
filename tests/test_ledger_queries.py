"""Read only fictional snapshots. No CLI, saved state or network."""

import json
import unittest
from copy import deepcopy

import run
from app import assistant, citations, ledger_queries, operations


class LedgerQueries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.payload, cls.targets = cls.prepare()
        cls.ledger = ledger_queries.Ledger(cls.payload)

    @classmethod
    def prepare(cls, question="Show the figures.", **options):
        return assistant.prepare(
            cls.report, dict(lang="en", question=question, rev=0, **options)
        )

    def read(self, section, ledger=None, **options):
        request = {"section": section, **options}
        (result,) = (ledger or self.ledger).query([request])["results"]
        self.assertNotIn("error", result)
        return result

    def render(self, binding):
        text, _ = citations.render(
            {"answer": binding, "links": []}, self.payload, self.targets
        )
        return text

    def test_fleet_analysis_across_sections_before_paging(self):
        first, charges, reviews, cars = self.ledger.query(
            [
                {
                    "section": "accounts",
                    "where": {"overdue": True},
                    "sort": "-grossFares",
                    "limit": 1,
                },
                {
                    "section": "charges",
                    "where": {"outstanding": True},
                    "groupBy": "code",
                    "sort": "-unpaid",
                },
                {
                    "section": "reviews",
                    "where": {"status": "open", "reason": "disputed"},
                },
                {"section": "vehicles", "codes": ["LBP-18"]},
            ]
        )["results"]
        self.assertEqual((first["total"], first["nextOffset"]), (9, 1))
        self.assertEqual(first["totals"]["owed"], 321000)
        self.assertEqual(first["rows"][0]["code"], "LBP-05")
        self.assertEqual(first["rows"][0]["contact"], "evidenceOnly")
        self.assertEqual(charges["total"], 9)
        self.assertEqual(charges["rows"][0]["code"], "LBP-09")
        self.assertEqual(charges["rows"][0]["totals"]["unpaid"], 85000)
        outage = cars["rows"][0]["outages"][0]
        self.assertEqual(outage["activity"]["trips"], 32)
        (review,) = reviews["rows"]
        self.assertFalse(review["canWaive"])
        self.assertEqual(outage["reviewRef"], review["ref"])
        self.assertEqual(
            self.read("accounts")["totals"],
            {"owed": 321000, "netBalance": 291000, "credit": 30000},
        )

    def test_assigned_payments_and_refunds_are_distinct_from_wallet_movement(self):
        result = self.read("receipts", groupBy="source", sort="-netReceived")
        self.assertEqual((result["matched"], result["total"]), (336, 2))
        self.assertEqual(result["totals"]["netReceived"], 3982000)
        wave, cash = result["rows"]
        self.assertEqual(wave["source"], "Wave")
        self.assertEqual(wave["totals"]["netReceived"], 3819000)
        self.assertEqual(cash["totals"]["netReceived"], 163000)
        self.assertEqual(wave["totals"]["amount"] - wave["totals"]["fees"], 4252210)
        pending = self.read("receipts", where={"unresolved": True})
        self.assertEqual(pending["totals"]["amount"], 11000)
        self.assertEqual(pending["totals"]["netReceived"], 0)
        (refund,) = self.read("receipts", where={"kind": "refund"})["rows"]
        both = self.read("receipts", refs=[refund["ref"], refund["original"]])
        self.assertEqual(both["totals"]["netReceived"], 0)
        self.assertIn("0 FCFA", self.render(both["bindings"]["netReceived"] + " FCFA"))
        self.assertEqual(
            self.read("receipts", codes=["LBP-12"])["totals"]["netReceived"], 252000
        )

    def test_allocation_and_bidirectional_record_links(self):
        (item,) = self.read("charges", where={"partial": True}, codes=["LBP-09"])[
            "rows"
        ]
        self.assertEqual(
            (item["day"], item["covered"], item["unpaid"]), ("2027-02-02", 3000, 8000)
        )
        reverse = self.read(
            "related", refs=[item["ref"]], where={"section": "receipts"}
        )
        (payment,) = reverse["rows"]
        self.assertIn(item["ref"], payment["chargeRefs"])
        self.assertEqual(self.targets[payment["ref"]]["id"], "T_G2MS5OE6PZ5SU0")
        items = self.read("related", refs=["cash11", "message11"])
        refs = [r["ref"] for r in items["rows"]]
        self.assertEqual(len(refs), len(set(refs)))
        self.assertTrue(
            {
                "message11",
                "message12",
                "cash11",
                "charge-LBP-02-2027-02-09",
                "charge-LBP-02-2027-02-10",
                "LBP-02",
            }
            <= set(refs)
        )

    def test_dates_and_missing_activity_do_not_turn_into_zero_days(self):
        period = {"from": "2027-02-01", "to": "2027-02-21"}
        self.assertEqual(self.read("charges", **period)["totals"]["due"], 4188000)
        activity = self.read("activity", groupBy="code", sort="-grossFares", **period)
        self.assertEqual(activity["matched"], 376)
        self.assertEqual(activity["rows"][0]["code"], "LBP-05")
        self.assertEqual(activity["totals"]["grossFares"], 13066700)
        self.assertEqual(activity["totals"]["trips"], 5679)
        (group,) = self.read(
            "activity",
            groupBy="vehicle",
            **{"from": "2027-02-17", "to": "2027-02-19", "codes": ["LBP-18"]},
        )["rows"]
        self.assertEqual(group["count"], 3)
        self.assertIn("32 trips", self.render(group["bindings"]["trips"] + " trips"))
        opening = self.read("charges", where={"reason": "opening"})
        self.assertEqual(opening["totals"]["observedDays"], 0)
        self.assertNotIn("trips", opening["totals"])
        self.assertEqual(opening["totals"]["unpaidDays"], 0)
        payload = deepcopy(self.payload)
        row = payload["close"]["accounts"][0]["charges"][1]
        row.update(trips=0, gross=0, hours=0)
        ledger = ledger_queries.Ledger(payload)
        self.assertEqual(
            self.read("activity", ledger, where={"trips": 0}, refs=[row["ref"]])[
                "total"
            ],
            1,
        )

    def test_changed_data_and_fresh_bindings(self):
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {"driver": "LBP-09", "amount": 1000, "at": state["cutoff"], "ref": "MORE"},
        )
        payload, targets = assistant.prepare(
            run.management_report(state),
            {"question": "Investigate.", "lang": "en", "rev": 0},
        )
        changed = ledger_queries.Ledger(payload)
        (payment,) = self.read("receipts", changed, where={"source": "Office"})["rows"]
        self.assertEqual(targets[payment["ref"]]["id"], "CASH-MORE")
        (changed_charge,) = self.read(
            "charges", changed, codes=["LBP-09"], where={"partial": True}
        )["rows"]
        self.assertEqual(changed_charge["covered"], 4000)
        self.assertEqual(self.read("charges", changed)["totals"]["unpaid"], 320000)
        self.assertEqual(self.read("charges")["totals"]["unpaid"], 321000)

    def test_every_primary_ref_reachable_without_reordering_or_changing_snapshot(self):
        before = assistant._encode(self.payload)
        refs = []
        offset = 0
        while offset is not None:
            page = self.read("records", offset=offset, limit=99)
            refs.extend(r["ref"] for r in page["rows"])
            offset = page["nextOffset"]
        self.assertEqual(len(refs), len(set(refs)))
        self.assertEqual(
            set(refs),
            {
                key
                for key, target in self.targets.items()
                if target["type"]
                in {"driver", "pay", "charge", "vehicle", "message", "issue"}
            },
        )
        self.assertEqual(before, assistant._encode(self.payload))
        self.assertEqual(
            self.read("records", refs=["cash11"])["rows"][0]["ref"], "cash11"
        )

    def test_account_batch_cannot_widen_scope_or_recover_raw_data(self):
        payload, targets = self.prepare(driver="LBP-09")
        ledger = ledger_queries.Ledger(payload)
        for section in (
            "accounts",
            "receipts",
            "records",
            "navigation",
            "reviews",
            "vehicles",
            "messages",
        ):
            page = self.read(section, ledger, limit=100)
            self.assertIsNone(page["nextOffset"])
            self.assertTrue(all(r["ref"] in targets for r in page["rows"]))
            self.assertNotIn("LBP-21", json.dumps(page))
            self.assertNotIn("T_G2MS5OE6PZ5SU0", json.dumps(page))
        results = ledger.query(
            [
                {"section": "wallet"},
                {"section": "fleet"},
                {"section": "reminders"},
                {"section": "sourceText"},
                {"section": "accounts", "codes": ["LBP-21"]},
                {"section": "related", "refs": ["LBP-21"]},
                {"section": "receipts", "where": {"unresolved": True}},
                {"section": "accounts"},
            ]
        )["results"]
        self.assertTrue(all("error" in r for r in results[:6]))
        self.assertEqual(results[-2]["total"], 0)
        self.assertEqual(results[-1]["total"], 1)

    def test_only_authorized_text_is_searchable(self):
        key = self.targets["message11"]["id"]
        payload, _ = self.prepare(messages=[key])
        selected = ledger_queries.Ledger(payload)
        messages = self.read("messages", selected, limit=100)["rows"]
        self.assertEqual([r["ref"] for r in messages if "text" in r], ["message11"])
        first_text = self.report["messages"][0]["text"]
        self.assertEqual(
            self.read("records", selected, search=first_text[:40].upper())["total"], 0
        )
        full, _ = self.prepare(includeText=True)
        with_text = ledger_queries.Ledger(full)
        result = self.read("records", with_text, search=first_text[:40].upper())
        self.assertEqual(result["rows"][0]["ref"], "message1")
        self.assertIn(
            "sourceText", self.read("records", with_text, refs=["case1"])["rows"][0]
        )
        self.assertNotIn("sourceText", self.read("records", refs=["case1"])["rows"][0])

    def test_large_rows_can_be_reassembled_without_silent_truncation(self):
        payload, _ = self.prepare(includeText=True)
        records = payload["close"]["sourceText"]["records"]
        records["case1"]["notes"] = ['à🙂"\\\n' * 5000]
        ledger = ledger_queries.Ledger(payload)
        request = {"section": "sourceText", "refs": ["case1"]}
        chunks = []
        for _ in range(30):
            batch = ledger.query([request] * 8)
            self.assertLessEqual(
                len(assistant._encode(batch)), ledger_queries.MAX_BYTES
            )
            result = batch["results"][0]
            chunks.append(result["rows"][0]["jsonFragment"])
            if result["nextOffset"] is None:
                break
            request.update(
                offset=result["nextOffset"], fragmentOffset=result["nextFragmentOffset"]
            )
        else:
            self.fail("Fragment continuation did not advance.")
        self.assertEqual(
            json.loads("".join(chunks)), dict(ref="case1", **records["case1"])
        )

    def test_malformed_requests_fail_individually(self):
        for requests in (
            [],
            [{"section": "accounts"}] * 9,
            None,
            {"section": "records"},
        ):
            with self.assertRaises(ValueError):
                self.ledger.query(requests)
        bad = [
            None,
            [],
            {},
            {"section": []},
            {"section": "driver_names"},
            {"section": "accounts", "command": "unused"},
            {"section": "related"},
            {"section": "accounts", "limit": True},
            {"section": "accounts", "sort": "activity"},
            {"section": "charges", "sort": "overdue"},
            {"section": "accounts", "groupBy": "code"},
            {"section": "charges", "groupBy": "kind"},
            {"section": "records", "offset": -1},
            {"section": "accounts", "limit": 101},
            {"section": "charges", "from": "2027-02-30"},
            {"section": "receipts", "from": "2027-02-02", "to": "2027-02-01"},
            {"section": "accounts", "to": "2027-02-01"},
            {"section": "messages", "search": "a" * 121},
            {"section": "messages", "refs": ["x"]},
            {"section": "wallet", "codes": ["LBP-09"]},
            {"section": "records", "refs": [""]},
            {"section": "accounts", "where": {"overdue": {}}},
            {"section": "accounts", "where": {"outside": "SECRET"}},
            {"section": "charges", "fragmentOffset": 900000},
        ]
        for request in bad:
            with self.subTest(bad=request):
                error, ok = self.ledger.query([request, {"section": "wallet"}])[
                    "results"
                ]
                self.assertIn("error", error)
                self.assertNotIn("SECRET", error["error"])
                self.assertEqual(ok["rows"][0]["net"], 4252210)

    def test_source_fragment_continues_past_one_million_characters(self):
        payload, _ = self.prepare(includeText=True)
        case = payload["close"]["sourceText"]["records"]["case1"]
        case["notes"] = ["x" * 1_060_000 + "END"]
        ledger = ledger_queries.Ledger(payload)
        options = {"refs": ["case1"], "fragmentOffset": 999_999}
        page = self.read("sourceText", ledger, **options)
        self.assertGreater(page["nextFragmentOffset"], 1_000_000)
        final = self.read(
            "sourceText",
            ledger,
            refs=["case1"],
            offset=page["nextOffset"],
            fragmentOffset=page["nextFragmentOffset"],
        )
        self.assertIsNone(final["nextOffset"])
        self.assertIn("END", final["rows"][0]["jsonFragment"])

    def test_incorrect_filter_types_return_errors_instead_of_empty_results(self):
        for section, where, hint in (
            ("charges", {"unpaid": True}, "outstanding=true"),
            ("charges", {"outstanding": 1}, "true or false"),
            ("accounts", {"ready": "true"}, "true or false"),
            ("accounts", {"ready": None}, "true or false"),
            ("receipts", {"amount": "11000"}, "integer"),
            ("receipts", {"amount": 11000.5}, "integer"),
            ("receipts", {"registered": True}, "string"),
            ("messages", {"direct": 0}, "true or false"),
            ("activity", {"trips": False}, "integer"),
        ):
            with self.subTest(section=section, where=where):
                bad, good = self.ledger.query(
                    [
                        {"section": section, "where": where},
                        {"section": "charges", "where": {"outstanding": True}},
                    ]
                )["results"]
                self.assertIn(hint, bad["error"])
                self.assertGreater(good["total"], 0)

    def test_optional_fields_and_json_whole_numbers(self):
        integer = self.read("receipts", where={"amount": 11000})
        self.assertGreater(integer["total"], 0)
        self.assertEqual(self.read("receipts", where={"amount": 11000.0}), integer)
        no_waiver = self.read("reviews", where={"canWaive": False})
        missing = self.read("reviews", where={"canWaive": None})
        self.assertTrue(no_waiver["rows"] and missing["rows"])
        self.assertTrue(all("canWaive" not in row for row in missing["rows"]))
        self.assertTrue(all(r["canWaive"] is False for r in no_waiver["rows"]))
        payload = deepcopy(self.payload)
        vehicle = payload["close"]["vehicles"][0]
        vehicle["currentDriver"] = None
        unassigned = self.read(
            "vehicles", ledger_queries.Ledger(payload), where={"currentDriver": None}
        )
        self.assertIn(vehicle["ref"], [r["ref"] for r in unassigned["rows"]])

    def test_fleet_and_individual_highs_are_separate_and_ties_are_not_broken(self):
        fleet = self.read("activity", groupBy="day", sort="-trips", limit=1)
        self.assertEqual(fleet["rows"][0]["day"], "2027-02-08")
        single = fleet["singleDriverPeaks"]["trips"]
        self.assertEqual(single["day"], "2027-02-13")
        self.assertEqual(single["trips"], 23)
        self.assertEqual(single["unpaid"], 2000)
        self.assertEqual(single["code"], "LBP-05")
        with_tie = self.read("activity", groupBy="day", where={"trips": 22})
        self.assertNotIn("trips", with_tie.get("singleDriverPeaks", {}))

    def test_calendar_groups_link_only_complete_fleet_days(self):
        peak = self.read("activity", groupBy="day", sort="-trips", limit=1)["rows"][0]
        self.assertEqual(peak["ref"], "day-2027-02-08")
        self.assertIn("329 trips", self.render(peak["bindings"]["trips"] + " trips"))
        self.assertIn("2027-02-08", self.render(peak["bindings"]["day"]))
        filtered = self.read("activity", groupBy="day", codes=["LBP-05"])["rows"]
        self.assertTrue(
            all("ref" not in g and "day-" not in str(g["bindings"]) for g in filtered)
        )
        self.assertIn(
            "23 trips",
            self.render(
                max(filtered, key=lambda v: v["totals"]["trips"])["bindings"]["trips"]
                + " trips"
            ),
        )
