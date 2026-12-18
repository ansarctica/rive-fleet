"""Exercise the coded ledger projection without touching saved data or the API."""

import json
import unittest
from copy import deepcopy

import run
from app import briefing, ownership


class BriefingTests(unittest.TestCase):
    def setUp(self):
        self.state = run.fresh()
        self.report = run.report(self.state)

    def snapshot(self, driver="", question="What should I check?"):
        return briefing.context(self.report, driver, question)

    def test_full_ledger_reconciles_by_day_source_and_account(self):
        before = deepcopy(self.report)
        facts, targets = self.snapshot()
        self.assertEqual(before, self.report)
        self.assertEqual(len(facts["accounts"]), 22)
        self.assertEqual(len(facts["receipts"]), 336)
        self.assertEqual(len(facts["vehicles"]), 21)
        self.assertEqual(len(facts["reviews"]), 11)
        self.assertEqual(facts["fleet"]["activity"]["trips"], 5679)
        self.assertEqual(facts["fleet"]["credit"], 30000)
        self.assertEqual(facts["fleet"]["netBalance"], 291000)
        self.assertEqual(facts["fleet"]["deposits"], 200000)
        self.assertEqual(facts["fleet"]["netReceived"], 3982000)
        self.assertEqual(facts["fleet"]["expected"], 4188000)
        self.assertEqual(facts["collectionsByDay"]["2027-02-20"]["netReceived"], 297000)
        self.assertEqual(facts["collectionsByDay"]["2027-02-21"]["netReceived"], 0)
        for table in ("bySource", "collectionsByDay"):
            self.assertEqual(
                sum(r["netReceived"] for r in facts[table].values()), 3982000
            )
        self.assertEqual(sum(r["due"] for r in facts["chargesByDay"].values()), 4188000)
        wave = facts["bySource"]["Wave"]
        self.assertEqual(wave["paymentRows"], 320)
        self.assertEqual(wave["postedPayments"], 319)
        self.assertEqual(wave["unresolvedIncoming"], 11000)
        self.assertEqual(wave["fees"], 42790)
        self.assertEqual(
            wave["netReceived"]
            + wave["other"]
            + wave["deposits"]
            + wave["unresolvedIncoming"]
            - wave["fees"],
            facts["wallet"]["net"],
        )
        self.assertEqual(
            len(targets), len({(t["type"], t["id"]) for t in targets.values()})
        )

    def test_separate_calendar_exemptions_from_downtime(self):
        facts, _ = self.snapshot()
        groups = facts["chargesByReason"]
        self.assertEqual(groups["sunday"]["exemptAtDayRate"], 709000)
        self.assertEqual(groups["garage"]["exemptAtDayRate"], 33000)
        self.assertEqual(groups["company"]["exemptAtDayRate"], 22000)
        self.assertEqual(groups["disputed"]["exemptAtDayRate"], 0)
        self.assertEqual(groups["disputed"]["trips"], 32)
        self.assertEqual(sum(x["due"] for x in groups.values()), 4188000)

    def test_all_allocations_have_evidence_in_both_directions(self):
        facts, links = self.snapshot()
        receipts = {p["ref"]: p for p in facts["receipts"]}
        for a in facts["accounts"]:
            code = a["code"]
            self.assertEqual(
                len(a["charges"]), len(self.report["drivers"][code]["days"])
            )
            self.assertEqual(
                sum(x["unpaid"] for x in a["charges"]), max(a["balance"], 0)
            )
            for x in a["charges"]:
                self.assertEqual(
                    links[x["ref"]], {"type": "charge", "id": code + "|" + x["day"]}
                )
                self.assertEqual(sum(n for _, n in x["funded"]), x["covered"])
                self.assertEqual(x["unpaid"] + x["covered"], x["due"])
                for ref, amount in x["funded"]:
                    if ref != "opening":
                        self.assertEqual(receipts[ref]["code"], code)
                        self.assertIn([x["day"], amount], receipts[ref]["covers"])
                        self.assertIn(x["ref"], receipts[ref]["chargeRefs"])
                self.assertEqual(x["ref"], "charge-" + code + "-" + x["day"])
        self.assertEqual(links["cash11"], {"type": "pay", "id": "WA-11"})
        self.assertEqual(
            receipts["cash11"]["covers"], [["2027-02-09", 11000], ["2027-02-10", 9000]]
        )
        reversal = next(p for p in receipts.values() if p["kind"] == "refund")
        self.assertEqual(reversal["covers"], [])
        self.assertEqual(
            receipts[reversal["original"]]["reversed"], -reversal["amount"]
        )
        self.assertEqual(links[reversal["original"]]["id"], "T_49IIOJ767BH9VI")

    def test_disputed_outage_includes_activity_and_direct_review_link(self):
        facts, targets = self.snapshot("LBP-18")
        car = facts["vehicles"][0]
        self.assertEqual(targets[car["ref"]], {"type": "vehicle", "id": "V-18"})
        self.assertEqual(car["insuranceUntil"], "2027-12-31")
        self.assertEqual(car["make_model"], "Suzuki Dzire")
        incident = car["outages"][0]
        self.assertEqual(incident["activity"]["trips"], 32)
        self.assertEqual((incident["charged"], incident["unpaid"]), (33000, 22000))
        self.assertEqual(
            targets[incident["reviewRef"]], {"type": "issue", "id": "DT-06"}
        )
        self.assertIn(incident["reviewRef"], facts["accounts"][0]["holdCases"])

    def test_handover_and_misreferenced_receipt_cannot_widen_scope(self):
        for code, other in [
            ("LBP-09", "LBP-21"),
            ("LBP-21", "LBP-09"),
            ("LBP-03", "LBP-13"),
        ]:
            facts, targets = self.snapshot(code, other)
            self.assertNotIn(other, json.dumps(facts))
            self.assertNotIn(other, targets)
            self.assertNotIn("fleet", facts)
            self.assertNotIn("wallet", facts)
            self.assertEqual(facts["focus"], [code])
            self.assertEqual({p["code"] for p in facts["receipts"]}, {code})
            assignments = [
                a["code"] for v in facts["vehicles"] for a in v["assignments"]
            ]
            self.assertEqual(assignments, [code])
            self.assertEqual(
                briefing.coded_question(self.report, code, other, targets),
                "[outside scope]",
            )
        with self.assertRaises(ValueError):
            self.snapshot("LBP-99")

    def test_resolve_accents_plates_codes_and_receipt_locally(self):
        question = "Kone Adama, N’Guessan et LBP-9. Qui conduit 9871 TS 01 ? Reçu T_49IIOJ767BH9VI"
        facts, targets = self.snapshot(question=question)
        self.assertEqual(facts["focus"], ["LBP-11", "LBP-07", "LBP-09"])
        self.assertEqual(facts["focusVehicles"], ["V-09"])
        (ref,) = facts["focusReceipts"]
        self.assertEqual(targets[ref]["id"], "T_49IIOJ767BH9VI")
        self.assertEqual(
            briefing.coded_question(self.report, "", question, targets),
            "LBP-11, LBP-07 et LBP-09. Qui conduit V-09 ? Reçu " + ref,
        )
        plain = "Who paid on 2027-02-19? What about 2,500 FCFA?"
        self.assertEqual(
            briefing.coded_question(self.report, "", plain, targets), plain
        )
        self.assertEqual(self.snapshot(question="Yao Aya")[0]["focus"], ["LBP-10"])
        ambiguous, _ = self.snapshot(question="Yao ?")
        self.assertEqual(ambiguous["focus"], [])
        self.assertEqual(ambiguous["ambiguousNames"], [["LBP-04", "LBP-10"]])

    def test_default_excludes_uncontrolled_strings_and_nested_raw_identifiers(self):
        sensitive = "PRIVATE_SENTINEL"
        car = self.report["cars"]["V-18"]
        car.update(
            year=sensitive, category=sensitive, make_model=sensitive, plate=sensitive
        )
        car["outages"][0].update(
            motif=sensitive, commentaire=sensitive, proof=sensitive
        )
        receipt = self.report["payments"][0]
        receipt.update(memo=sensitive, name=sensitive, phone=sensitive)
        receipt["adjustment"] = {
            "note": sensitive,
            "previous": "LBP-11",
            "previousAmount": 4000,
            "previousKind": "payment",
        }
        self.report.update(notes={"claim05": [sensitive]}, log=[[sensitive, sensitive]])
        facts, _ = self.snapshot()
        encoded = json.dumps(facts, ensure_ascii=False)
        self.assertNotIn(sensitive, encoded)
        for p in self.report["payments"]:
            self.assertNotIn(p["id"], encoded)
        for d in self.report["drivers"].values():
            for key in ("name", "phone", "identity"):
                self.assertNotIn(d[key], encoded)

    def test_non_driver_names_do_not_select_an_unrelated_account(self):
        for name, n in (("Garage Koné", 0), ("Garage Koné et Fils", 1), ("Koffi Adjoua Marie", 11)):
            facts, targets = self.snapshot(question=name)
            self.assertEqual(facts["focus"], [])
            self.assertEqual(len(facts["focusReceipts"]), n)
            self.assertNotIn("LBP-", briefing.coded_question(self.report, "", name, targets))
        facts, targets = self.snapshot("LBP-09", "Koffi Adjoua Marie")
        self.assertFalse(facts["focusReceipts"])
        self.assertEqual(briefing.coded_question(self.report, "LBP-09", "Koffi Adjoua Marie", targets), "[outside scope]")
        self.assertNotIn("reminders", facts)

    def test_ownership_uses_ledger_contributions_and_terms(self):
        ownership.record(
            self.state,
            self.report,
            {
                "driver": "LBP-11",
                "date": "2027-02-01",
                "status": "active",
                "target": 1000000,
                "share": 25,
            },
        )
        agreement = ownership.summary(self.state, self.report, "LBP-11")
        self.report["ownership"] = {"LBP-11": agreement}
        facts, _ = self.snapshot("LBP-11")
        projection = facts["accounts"][0]["ownership"]
        self.assertEqual(projection, agreement)
        self.assertEqual(projection["accumulated"], 33000)
        self.assertNotIn("ownership", self.snapshot("LBP-09")[0]["accounts"][0])

    def test_resolved_review_and_overlapping_contact_holds(self):
        self.state["followUps"] = {
            "LBP-05": {"date": "2027-02-24", "note": "Private callback"}
        }
        self.state["decisions"] = {"absence11": {"note": "Private decision"}}
        self.report = run.report(self.state)
        facts, targets = self.snapshot()
        self.assertEqual(facts["reviewCount"], 10)
        self.assertEqual(facts["resolvedCount"], 1)
        self.assertEqual(targets[facts["reviews"][-1]["ref"]]["id"], "absence11")
        self.assertEqual(facts["fleet"]["heldAmount"], 101000)
        self.assertEqual(facts["fleet"]["deferredAmount"], 68000)
        self.assertEqual(facts["fleet"]["notReadyAmount"], 101000)
        self.assertIn("LBP-09", facts["reminders"]["eligible"])
        self.assertEqual([a["code"] for a in facts["reminders"]["blocked"]], ["LBP-05", "LBP-18"])
        self.assertEqual(facts["reminders"]["blocked"][0]["deferUntil"], "2027-02-24")
        self.assertNotIn("draft-LBP-05", targets)
        self.assertNotIn("Private", json.dumps(facts))

    def test_no_old_account_day_or_review_sampling_limits(self):
        self.state["cutoff"] = "2027-03-11T08:00"
        self.report = run.report(self.state)
        self.report["issues"].extend(
            {
                "key": f"extra-{i}",
                "kind": "message",
                "driver": "LBP-01",
                "evidence": "Private",
                "tx": "",
                "decision": None,
            }
            for i in range(45)
        )
        for i in range(50):
            self.report["drivers"][f"extra-{i}"] = dict(
                self.report["drivers"]["LBP-01"], days=[], vehicle=""
            )
        facts, _ = self.snapshot()
        self.assertEqual(len(facts["accounts"]), 72)
        account = next(a for a in facts["accounts"] if a["code"] == "LBP-01")
        self.assertEqual(len(account["charges"]), 38)
        self.assertEqual(len(facts["reviews"]), len(self.report["issues"]))
        self.assertNotIn("extra-", json.dumps(facts))
