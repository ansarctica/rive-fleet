"""Grounded answer checks using a fresh fictional ledger. No API calls."""

import unittest
from unittest.mock import patch

import run
from app import assistant, citations, operations


class CitationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.question = {"rev": 0, "question": "Check this close.", "lang": "en"}
        cls.payload, cls.targets = assistant.prepare(cls.report, cls.question)

    def render(self, text, links=(), lang="en"):
        return citations.render(
            {"answer": text, "links": links},
            dict(self.payload, language=lang),
            self.targets,
        )

    def test_repeated_calendar_label_requires_a_cited_row_and_exact_question_date(self):
        def render(question, text):
            return citations.render(
                {"answer": text, "links": []}, dict(self.payload, question=question), self.targets
            )
        en = "On 20 February, gross fares reached {{charge-LBP-05-2027-02-20.gross}} FCFA."
        answer, refs = render("Check 20 February.", en)
        self.assertEqual(answer, "On 2027-02-20 [1], gross fares reached 41,300 FCFA [1].")
        self.assertEqual(refs, ["charge-LBP-05-2027-02-20"])
        fr = "Le versement du 16 février est de {{cash21.amount}} FCFA."
        self.assertEqual(render("Le 16 février ?", fr)[1], ["cash21"])
        for question, template in (
            ("Check 20 February.", en.replace("02-20", "02-18")),
            ("Check 20 February 2026.", en.replace("20 February", "20 February 2026")),
            ("Check the cash.", fr),
            ("16 février", fr.replace("cash21", "cash26")),
            ("16 février", "Le 16 février [LBP-02].\n\nVoir le reçu [cash21]."),
            ("16 février", "Le 16 février, 22 000 FCFA [cash21]."),
        ):
            with self.subTest(template=template), self.assertRaises(citations.Unverified):
                render(question, template)

    def test_actual_balance_allocation_and_exact_receipt(self):
        data = dict(self.question, driver="LBP-09")
        raw = {
            "answer": "LBP-09 owes {{LBP-09.balance}} FCFA. [LBP-09]\n\n"
            "On {{charge-LBP-09-2027-02-02.day}}, {{receipt1.covers.1.1}} FCFA was covered. "
            "{{charge-LBP-09-2027-02-02.unpaid}} FCFA remains.",
            "links": ["receipt1", "view-cash", "history-LBP-09"],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=raw) as generate:
            result = assistant.answer(self.report, data)
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(
            result["answer"],
            "LBP-09 owes 85,000 FCFA [1].\n\nOn 2027-02-02 [2], 3,000 FCFA [3] was covered. 8,000 FCFA [2] remains.",
        )
        self.assertEqual(
            result["citations"],
            ["LBP-09", "charge-LBP-09-2027-02-02", "receipt1", "history-LBP-09"],
        )
        self.assertEqual(result["links"][2], {"type": "pay", "id": "T_G2MS5OE6PZ5SU0"})

    def test_both_operands_are_linked_in_input_order(self):
        text, tokens = self.render(
            "Combined {{sum:LBP-05.balance, LBP-18.balance}} FCFA. "
            "Gap {{diff:view-data.net,view-wave.netReceived}} XOF. "
            "Held {{pct:view-overview.heldAmount,view-overview.owed}}%."
        )
        self.assertEqual(
            text,
            "Combined 101,000 FCFA [1][2]. Gap 433,210 XOF [3][4]. Held 31.46% [5].",
        )
        self.assertEqual(
            tokens, ["LBP-05", "LBP-18", "view-data", "view-wave", "view-overview"]
        )

    def test_numeric_sign_and_language_are_not_chosen_by_the_model(self):
        text, _ = self.render(
            "{{view-wave.refunds}} FCFA. {{abs:view-wave.refunds}} XOF. "
            "{{LBP-09.behind}} jours. {{V-18.outages.0.activity.trips}} courses.",
            lang="fr",
        )
        self.assertEqual(
            text, "-14 000 FCFA [1]. 14 000 XOF [1]. 7,73 jours [2]. 32 courses [3]."
        )

    def test_invalid_math_cannot_produce_a_result(self):
        for expression in (
            "sum:LBP-05.balance, LBP-05.balance",
            "sum:LBP-05.balance,LBP-09.activity.trips",
            "diff:LBP-05.since,LBP-09.since",
            "pct:LBP-09.balance,LBP-12.balance",
            "diff:LBP-09.balance",
            "sum:LBP-09.balance,100",
            "abs:LBP-09.balance,LBP-05.balance",
            "sum:LBP-09.balance,LBP-05.balance+99",
            "eval:LBP-09.balance",
            ":LBP-09.balance",
            "LBP-09.balance.__class__",
            "receipt1.covers.-1.1",
        ):
            with (
                self.subTest(expression=expression),
                self.assertRaises(citations.Unverified),
            ):
                self.render("{{" + expression + "}}")

    def test_wrong_driver_bad_units_missing_sources_and_invented_values(self):
        for text in (
            "LBP-09 owes {{LBP-05.balance}} FCFA.",
            "LBP-09’s current balance is {{receipt1.amount}} FCFA.",
            "Le solde actuel de LBP-09 est de {{LBP-09.received}} FCFA.",
            "LBP-09's balance is {{LBP-05.balance}}. See LBP-05 too.",
            "LBP-[case1]09 [LBP-09]",
            "LBP-05 owes {{abs:LBP-09.balance}} FCFA.",
            "Received {{view-wave.count}} FCFA.",
            "Received {{view-overview.readyAmount}} courses.",
            "Paid {{receipt1.at}} XOF.",
            "Credited {{receipt1.amount}}%.",
            "Paid -{{receipt1.amount}} FCFA.",
            "Paid {{receipt1.amount}}{{receipt1.amount}} FCFA.",
            "Paid {{receipt1.amount}}k FCFA.",
            "Paid {{receipt1.amount}} FCFA and 999 extra.",
            "Paid ٩٩٩ FCFA. [LBP-05]",
            "Paid ① FCFA. [LBP-05]",
            "Posted 2027-02-02 [receipt1]",
            "Paid nothing [LBP-05].\n\nEverything is resolved.",
            "[1] [case1]",
            "[case1] [missing]",
            "[case1",
            "{receipt1.amount} [case1]",
            "V-999 [LBP-05]",
            "{{LBP-05.ready}}",
            "{{view-data.gaps}} FCFA",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)

    def test_explicit_current_debt_or_credit_uses_own_balance_and_correct_sign(self):
        for text in (
            "LBP-09 owes {{receipt1.amount}} FCFA.",
            "LBP-09's balance: {{receipt1.amount}} FCFA.",
            "Solde de LBP-09: {{LBP-09.opening}} FCFA.",
            "Solde LBP-09 : {{LBP-09.received}} FCFA.",
            "LBP-09 nous doit encore {{LBP-09.received}} FCFA.",
            "LBP-09 owes {{LBP-05.balance}} FCFA and LBP-05 owes {{LBP-09.balance}}.",
            "LBP-07 still owes us {{abs:LBP-07.balance}} FCFA.",
            "LBP-07 doit {{LBP-07.balance}} FCFA.",
            "He owes {{abs:LBP-07.balance}} FCFA.",
            "Reste dû : {{abs:LBP-07.balance}} FCFA.",
            "LBP-07 has {{abs:LBP-07.balance}} FCFA outstanding.",
            "LBP-09 has a credit of {{LBP-09.balance}} FCFA.",
            "LBP-09 dispose d’un avoir de {{abs:LBP-09.balance}} FCFA.",
            "LBP-09 a {{LBP-09.balance}} FCFA d’avoir.",
            "Solde créditeur : {{LBP-09.balance}} FCFA.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)

    def test_sign_follows_a_new_receipt_that_turns_debt_into_credit(self):
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {
                "driver": "LBP-09",
                "amount": 90000,
                "at": "2027-02-22T07:50",
                "ref": "OVERPAYMENT",
            },
        )
        request = dict(self.question, driver="LBP-09")
        payload, targets = assistant.prepare(run.management_report(state), request)
        raw = {"answer": "LBP-09 owes {{abs:LBP-09.balance}} FCFA.", "links": []}
        with self.assertRaises(citations.Unverified):
            citations.render(raw, payload, targets)
        raw["answer"] = "LBP-09 has a credit of {{abs:LBP-09.balance}} FCFA."
        self.assertEqual(
            citations.render(raw, payload, targets),
            ("LBP-09 has a credit of 5,000 FCFA [1].", ["LBP-09"]),
        )

    def test_partial_allocation_cannot_swap_paid_and_unpaid(self):
        paid = "{{charge-LBP-09-2027-02-02.covered}} FCFA"
        due = "{{charge-LBP-09-2027-02-02.unpaid}} FCFA"
        for text in (
            f"{due} was covered and {paid} remains due.",
            f"Covered: {due}.",
            f"The receipt covered {due}.",
            f"The amount paid was {due}.",
            f"{due} has been covered.",
            f"{paid} is still outstanding.",
            f"Still due: {paid}.",
            f"{due} ont été couverts.",
            f"Le versement a réglé {due}.",
            f"{paid} restent dus.",
            f"Reste à payer : {paid}.",
            f"Le montant restant dû est de {paid}.",
            "{{charge-LBP-09-2027-02-02.funded.0.1}} FCFA unpaid.",
            "{{cash11.covers.2027-02-09}} FCFA remains due.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)

    def test_current_totals_are_distinct_from_rates_dates_and_hypotheticals(self):
        for text in (
            "LBP-07 has a credit of {{abs:LBP-07.balance}} FCFA.",
            "LBP-07 is in credit by {{abs:LBP-07.balance}} FCFA due to overpayment.",
            "LBP-07 a un avoir de {{abs:LBP-07.balance}} FCFA.",
            "LBP-12 owes {{LBP-12.balance}} FCFA.",
            "LBP-09 doit {{LBP-09.rate}} FCFA par jour.",
            "LBP-09 owes {{charge-LBP-09-2027-02-02.unpaid}} FCFA for that day.",
            "LBP-09 owes {{LBP-09.behind}} days of payments.",
            "If LBP-09 pays {{charge-LBP-09-2027-02-02.unpaid}} FCFA, "
            "that day is covered.",
            "If {{charge-LBP-09-2027-02-02.unpaid}} FCFA were paid tomorrow, "
            "the day would be covered.",
            "Part non couverte : {{charge-LBP-09-2027-02-02.unpaid}} FCFA.",
            "Il resterait {{diff:LBP-09.balance,LBP-09.rate}} FCFA à payer.",
            "Le reçu a couvert {{charge-LBP-09-2027-02-02.covered}} FCFA. "
            "Il reste {{charge-LBP-09-2027-02-02.unpaid}} FCFA à payer.",
        ):
            with self.subTest(text=text):
                self.render(text)

    def test_long_lists_keep_all_inline_and_additional_sources(self):
        names = [t for t, row in self.targets.items() if row["type"] == "pay"]
        self.assertEqual(len(names), 336)
        text, tokens = self.render("See [receipt1]", ["reset", None, {}, *names])
        self.assertEqual(tokens, names)
        self.assertEqual(text, "See [1]")
        text, tokens = self.render(" ".join(f"[{name}]" for name in names), ["receipt2", "view-data"])
        self.assertEqual(tokens, [*names, "view-data"])
        self.assertTrue(text.endswith("[336]"))

    def test_ready_total_includes_former_drivers(self):
        for text in (
            "{{diff:view-overview.readyAmount,LBP-09.balance}} FCFA is eligible for active reminders.",
            "À relancer · {{diff:view-ready.readyAmount,LBP-09.balance}} FCFA.",
            "Ready for reminders: {{view-overview.owed}} FCFA.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)
        self.assertIn("220,000", self.render("Ready for reminders: {{view-ready.readyAmount}} FCFA.")[0])
        subset = dict(self.payload, question="Only count active contracts.")
        text, _ = citations.render(
            {"answer": "Eligible for reminders: {{diff:view-ready.readyAmount,LBP-09.balance}} FCFA.", "links": []},
            subset, self.targets,
        )
        self.assertIn("135,000", text)

    def test_original_message_has_a_date_but_no_claim_without_explicit_selection(self):
        row = next(r for r in self.report["messages"] if r["case"] == "claim05")
        token = next(k for k, v in self.targets.items() if v["id"] == row["id"])
        self.assertEqual(
            self.render("{{" + token + ".at}}"), ("2027-02-18 [1]", [token])
        )
        query = (
            "Reported {{" + token + ".quoted.0}} FCFA on {{" + token + ".yesterday}}."
        )
        with self.assertRaises(citations.Unverified):
            self.render(query)
        payload, targets = assistant.prepare(
            self.report, dict(self.question, messages=[row["id"]])
        )
        text, tokens = citations.render(
            {"answer": query, "links": []}, payload, targets
        )
        self.assertEqual(text, "Reported 11,000 FCFA [1] on 2027-02-17 [1].")
        self.assertEqual(
            [targets[t] for t in tokens], [{"type": "message", "id": row["id"]}]
        )
        with self.assertRaises(citations.Unverified):
            citations.render(
                {
                    "answer": "{{sum:" + token + ".quoted.0,LBP-05.balance}}",
                    "links": [],
                },
                payload,
                targets,
            )
        with self.assertRaises(citations.Unverified):
            citations.render(
                {"answer": "{{message12.quoted.0}}", "links": []}, payload, targets
            )

    def test_quote_excludes_codes_identifiers_and_long_numbers(self):
        row = citations.quote(
            {
                "at": "2027-03-01T11:00",
                "text": "LBP-05 said 21 000 and 15,000 yesterday. T_1005896 2250123456789",
            }
        )
        self.assertEqual(row["quoted"], [21000, 15000])
        self.assertEqual(row["yesterday"], "2027-02-28")

    def test_audit_timestamp_in_utc_is_citable_only_in_fleet_with_text(self):
        report = dict(
            self.report, log=[["2026-12-17T14:00:00+00:00", "Report checked."]]
        )
        for text, driver in [(False, ""), (True, "LBP-09"), (True, "")]:
            payload, targets = assistant.prepare(
                report, dict(self.question, driver=driver, includeText=text)
            )
            if text and not driver:
                self.assertEqual(targets["audit1"], {"type": "audit", "id": "0"})
                self.assertEqual(
                    citations.render(
                        {"answer": "{{audit1.at}}", "links": []}, payload, targets
                    ),
                    ("2026-12-17 [1]", ["audit1"]),
                )
            else:
                self.assertNotIn("audit1", targets)

    def test_all_fleet_fields_can_be_rendered_with_an_in_scope_reference(self):
        index = citations.evidence(self.payload["close"], self.targets)
        fields = [
            (token, field, value)
            for token, row in index.items()
            for field, value in row.items()
        ]
        self.assertGreater(len(fields), 7800)
        # Run every field through the real parser and check its final position.
        batch = 100
        for start in range(0, len(fields), batch):
            group = fields[start : start + batch]
            template = "\n".join(
                "{{" + token + "." + field + "}}" for token, field, _ in group
            )
            text, tokens = self.render(template)
            lines = text.splitlines()
            self.assertEqual(len(lines), len(group))
            for (token, field, expected), line in zip(group, lines):
                value, cite = line.rsplit(" ", 1)
                destination = token
                if field.startswith("activity.") and "trips-" + token in index:
                    destination = "trips-" + token
                    self.assertEqual(index[destination][field.split(".", 1)[1]], expected)
                elif field.startswith("chargesByReason.") and token in ("view-overview","view-downtime"):
                    _, reason, measure = field.split(".", 2)
                    destination = "reason-" + reason
                    self.assertEqual(index[destination][measure], expected)
                self.assertEqual(tokens[int(cite.strip("[]")) - 1], destination)
                self.assertIn(destination, self.targets)
                if isinstance(expected, str):
                    self.assertEqual(value, expected)
                else:
                    self.assertEqual(
                        float(value.replace(",", "")), expected, (token, field)
                    )

    def test_corrected_cash_amount_is_proved_by_receipt_not_message(self):
        pair = [m["id"] for m in self.report["messages"] if m["receipt"] == "WA-11"]
        payload, targets = assistant.prepare(
            self.report, dict(self.question, messages=pair)
        )
        original, correction = payload["close"]["whatsapp"]
        first = "{{" + original["ref"] + ".quoted.0}} FCFA"
        second = "{{" + correction["ref"] + ".quoted.0}} FCFA"

        def render(text):
            return citations.render({"answer": text, "links": []}, payload, targets)

        for text in (
            f"The posted amount was {first}.",
            f"{second} was credited.",
            f"Montant comptabilisé : {first}.",
            f"{second} ont été crédités.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                render(text)
        text, tokens = render(
            f"The cashier corrected {first} to {second}. "
            "The posted amount was {{cash11.amount}} FCFA."
        )
        self.assertEqual(tokens, [original["ref"], correction["ref"], "cash11"])
        self.assertIn("22,000 FCFA [1] to 20,000 FCFA [2]", text)
        self.assertIn("posted amount was 20,000 FCFA [3]", text)

    def test_statement_movements_are_not_payment_rows(self):
        for text in (
            "{{view-wave.count}} Wave payments.",
            "Paiements Wave : {{ view-data.count }}.",
            "{{view-payments.bySource.Wave.count}} paiements.",
            "Payments: {{view-wave.bySource.Wave.count}}.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)
        query = dict(
            self.payload,
            question="Combien de paiements Wave au relevé et combien sont affectés ?",
        )
        raw = {
            "answer": "{{view-wave.count}} entrées, dont "
            "{{view-wave.postedPayments}} paiements affectés.",
            "links": [],
        }
        with self.assertRaisesRegex(citations.Unverified, "paymentRows"):
            citations.render(raw, query, self.targets)
        self.assertIn("327 [1] entrées", self.render(raw["answer"])[0])
        raw["answer"] = (
            "{{view-wave.count}} entrées, {{view-wave.paymentRows}} paiements, "
            "{{view-wave.postedPayments}} affectés."
        )
        self.assertEqual(
            citations.render(raw, query, self.targets),
            ("327 [1] entrées, 320 [1] paiements, 319 [1] affectés.", ["view-wave"]),
        )

    def test_wallet_movement_already_includes_fees(self):
        opening = "{{view-data.opening}} FCFA"
        net = "{{view-data.net}} FCFA"
        fees = "{{view-data.fees}} FCFA"
        closing = "{{view-data.closing}} FCFA"
        for text in (
            f"Opening {opening} plus incoming movement before fees {net}.",
            f"Variation nette {net}, montant avant frais : {net}.",
            "{{ view-data.net }} FCFA avant les frais.",
            f"{opening} + {net} movement after fees + {fees} fees = {closing}.",
            f"{opening} + {net}\n− {fees} = {closing}.",
            f"{opening} plus {net}, less {fees}, gives {closing}.",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                self.render(text)
        for text in (
            f"{opening} + {net} = {closing}. Fees of {fees} already deducted.",
            f"{closing} from {opening}, up {net} after deducting {fees}.",
            "Before fees: {{sum:view-data.net,view-data.fees}} FCFA "
            f"minus {fees} = {net} after fees.",
        ):
            with self.subTest(text=text):
                self.render(text)
