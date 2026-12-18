"""Model-selected operations on the fictional fleet. No network or saved state."""

import unittest

import run
from app import answers, assistant, citations, operations


class LedgerToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def prepare(self, question, lang="en", driver="", report=None):
        return assistant.prepare(
            report or self.report, dict(question=question, lang=lang, rev=0, driver=driver)
        )

    def render(self, question, template, **options):
        payload, targets = self.prepare(question, **options)
        expanded = answers.expand(answers.tools(template, payload), payload.get("reports", {}))
        text, refs = citations.render({"answer": expanded, "links": []}, payload, targets)
        return text, [(targets[r]["type"], targets[r]["id"]) for r in refs]

    def test_pair_preserves_references_and_distinguishes_daily_performance(self):
        text, links = self.render(
            "How do Kra and Ehui stack up on Yango?",
            "Review the breakdown [LBP-18].\n\n{{compare:LBP-18,LBP-21}}",
        )
        self.assertIn("Review the breakdown [1].", text)
        self.assertIn("320,900 FCFA [2][3]", text)
        self.assertIn("LBP-21 earned more per recorded day", text)
        self.assertEqual(links[1:3], [("trips", "LBP-18"), ("trips", "LBP-21")])
        self.assertIn(("issue", "DT-06"), links)
        text, links = self.render(
            "Ibrahim et Koné, lequel a généré le plus de recettes ?",
            "{{compare:LBP-11,LBP-05}}", lang="fr",
        )
        self.assertIn("540 500 FCFA", text)
        self.assertIn(("issue", "claim05"), links)

    def test_rank_has_exact_trip_links_and_provisional_plate_warning(self):
        text, links = self.render(
            "Give me the five standouts by gross recorded fares.",
            "{{rank:grossFares,5}}",
        )
        self.assertEqual(
            [code for kind, code in links if kind == "trips"],
            ["LBP-05", "LBP-07", "LBP-01", "LBP-19", "LBP-13"],
        )
        self.assertIn("678,500 FCFA", text)
        self.assertIn(("issue", "linkLBP-19"), links)
        text, links = self.render("Who made the most trips?", "{{rank:trips,1}}")
        self.assertIn("405 trips", text)
        self.assertIn(("trips", "LBP-05"), links)
        text, links = self.render(
            "Et les trois meilleurs par jour ?", "{{rank:grossPerDay,3}}", lang="fr"
        )
        self.assertIn("47 005 FCFA", text)
        self.assertEqual(
            [code for kind, code in links if kind == "trips"],
            ["LBP-05", "LBP-20", "LBP-09"],
        )

    def test_balance_and_partial_follow_changed_receipts(self):
        state = run.fresh()
        operations.record_cash(
            state, self.report,
            dict(driver="LBP-09", amount=1000, at=state["cutoff"], ref="MORE"),
        )
        report = run.management_report(state)
        for operation in ("balance", "partial"):
            text, links = self.render(
                "Explain Koffi’s balance and partial payments.",
                "{{" + operation + ":LBP-09}}", report=report,
            )
            self.assertIn("4,000 FCFA", text)
            self.assertIn("7,000 FCFA", text)
            self.assertIn(("pay", "CASH-MORE"), links)
            self.assertIn(("pay", "T_G2MS5OE6PZ5SU0"), links)
            if operation == "balance":
                self.assertIn("84,000 FCFA", text)

    def test_rejects_malformed_repeated_or_unavailable_operations(self):
        payload, _ = self.prepare("Investigate the current close.")
        for template in (
            "{{compare:LBP-11,LBP-11}}",
            "{{compare:LBP-11,LBP-99}}",
            "{{compare:LBP-11,LBP-12,LBP-13}}",
            "{{balance:LBP-09,LBP-12}}",
            "{{partial:LBP-07}}",
            "{{balance:V-09}}",
            "{{rank:revenue,5}}",
            "{{rank:trips,0}}",
            "{{rank:trips,-2}}",
            "{{rank:trips,100}}",
            "{{rank:trips," + "9" * 5000 + "}}",
            "{{rank:trips,2}}\n{{rank:trips,2}}",
            "{{balance:LBP-09}}\n{{partial:LBP-09}}",
            "Not true: {{rank:grossFares,5}}",
            "{{balance:LBP-09}} FCFA",
            "{{rank:trips,99}}\n" + "x" * 11000,
        ):
            with self.subTest(template=template[:80]), self.assertRaises(citations.Unverified):
                answers.tools(template, payload)

    def test_rejects_wrong_drivers_ambiguous_names_and_filtered_rankings(self):
        for question, template, driver in (
            ("Who is first?", "{{rank:trips,1}}", "LBP-09"),
            ("Compare current drivers", "{{compare:LBP-09,LBP-21}}", "LBP-09"),
            ("Tell me about Yao", "{{balance:LBP-04}}", ""),
            ("Tell me about LBP-999", "{{balance:LBP-04}}", ""),
            ("Top 5 earners", "{{rank:trips,5}}", ""),
            ("Top 5 earners", "{{rank:grossFares,2}}", ""),
            ("Kra vs Ehui", "{{compare:LBP-18,LBP-05}}", ""),
            ("What about Ibrahim?", "{{balance:LBP-09}}", ""),
            ("Who made most yesterday?", "{{rank:trips,1}}", ""),
            ("How about last week?", "{{rank:grossFares,5}}", ""),
            ("Les meilleurs parmi les chauffeurs actifs ?", "{{rank:trips,3}}", ""),
            ("Top earners excluding LBP-05", "{{rank:grossFares,2}}", ""),
        ):
            with self.subTest(question=question), self.assertRaises(citations.Unverified):
                self.render(question, template, driver=driver)

    def test_additional_prose_still_needs_ordinary_evidence(self):
        for template in (
            "{{balance:LBP-09}}\n\nAn extra 42 FCFA [LBP-09].",
            "{{rank:trips,1}}\n\nCheck the receipt [receipt9999].",
        ):
            with self.assertRaises(citations.Unverified):
                self.render("Explain the figures.", template)
