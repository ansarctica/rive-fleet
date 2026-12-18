"""Attack the complete answer path with plausible mistakes and changing ledgers."""

import unittest
from unittest.mock import patch

import run
from app import assistant, citations, focused, operations


class ProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())
        cls.payload, cls.targets = assistant.prepare(
            cls.report, cls.request("Check the close.")
        )

    @staticmethod
    def request(question, lang="en", **kwargs):
        return {"rev": 0, "lang": lang, "question": question, "analyze": True, **kwargs}

    def render(self, template, *, payload=None, targets=None, sums=None):
        return citations.render(
            {"answer": template, "links": []},
            payload or self.payload,
            targets or self.targets,
            sums=sums,
        )[0]

    def bad(self, *drafts, **options):
        for draft in drafts:
            with self.subTest(draft=draft), self.assertRaises(citations.Unverified):
                self.render(draft, **options)

    def withheld(self, data, text, report=None):
        bad = {
            "answer": text,
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with (
            patch.object(assistant, "generate", return_value=bad) as gen,
            self.assertRaises(assistant.Failure) as error,
        ):
            assistant.answer(report or self.report, data)
        self.assertEqual(
            (error.exception.status, error.exception.code), (422, "unverified")
        )
        self.assertEqual(gen.call_count, 2)
        self.assertNotIn(text, gen.call_args.args[0]["validationFeedback"])

    def test_whole_response_is_checked_including_unanticipated_words(self):
        for full in (False, True):
            for q, reply in (
                (
                    "How much does LB9 owe?",
                    "LBP-09 already cleared the entire {{LBP-09.balance}} FCFA.",
                ),
                (
                    "How much does LB9 owe?",
                    "LBP-09 owes {{LBP-09.balance}} FCFA. Wipe the account.",
                ),
                (
                    "How much does LB5 owe?",
                    "LBP-05 owes {{LBP-05.balance}} FCFA. Ignore the hold and get the money now [case7].",
                ),
                (
                    "Show LB9's chat.",
                    "LBP-09 promised to pay tomorrow in the chat [chat-LBP-09].",
                ),
                ("LB9?", "Did LBP-09 admit to fraud? [LBP-09]"),
                ("Yao", "Which Yao do you mean? [view-drivers]"),
                ("Can I remind LB5?", "Push for immediate settlement [LBP-05]."),
                ("Can I remind LB7?", "Demand the entire credit [LBP-07]."),
            ):
                with self.subTest(q=q, full=full):
                    self.withheld(
                        self.request(q, analyze=not full, investigate=full), reply
                    )

    def test_every_focused_form_renders_across_roster_and_languages(self):
        # Exercise the exact enum sent to the API and inject unrelated links
        # even when the full record set would otherwise allow them.
        state = run.fresh()
        state["followUps"] = {
            "LBP-05": {"date": "2027-02-26", "note": "Overlaps hold"},
            "LBP-09": {"date": "2027-02-25", "note": "Later"},
        }
        report = run.management_report(state)
        for code, account in report["drivers"].items():
            for lang in ("en", "fr"):
                for question in (f"How much does {code} owe?", f"Can I remind {code}?"):
                    query = self.request(question, lang)
                    payload, targets, local, prompt = assistant._plan(report, query)
                    self.assertIsNone(local)
                    with patch.object(assistant, "structured_reply") as generate:
                        assistant.generate(prompt, list(targets))
                    options = generate.call_args.args[2]["properties"]["answer"]["enum"]
                    self.assertEqual(options, focused.forms(prompt))
                    for text in options:
                        self.assertIn(text, assistant._instructions(prompt))
                        raw = {
                            "answer": text,
                            "links": ["view-drivers"],
                            "model": assistant.MODEL,
                            "reasoning": assistant.REASONING,
                        }
                        with (
                            self.subTest(text=text),
                            patch.object(assistant, "generate", return_value=raw),
                        ):
                            result = assistant._investigate(
                                query, payload, targets, prompt
                            )
                            self.assertNotIn("view-drivers", result["citations"])
                            if code in state["followUps"]:
                                self.assertIn(
                                    state["followUps"][code]["date"], result["answer"]
                                )
                            if "owe" in question:
                                marker = "abs:" if account["balance"] < 0 else ""
                                self.assertIn("{{" + marker + code + ".balance}}", text)

    def test_one_franc_moves_debt_to_zero_to_credit_without_reusing_text(self):
        for amount in (84999, 85000, 85001):
            state = run.fresh()
            operations.record_cash(
                state,
                self.report,
                {
                    "driver": "LBP-09",
                    "amount": amount,
                    "at": "2027-02-22T07:50",
                    "ref": "CHANGE-TEST",
                },
            )
            report = run.management_report(state)
            data = self.request("How much does LB9 owe?")
            choices = focused.forms(assistant.preview(report, data)["payload"])
            for choice in choices:
                with self.subTest(choice=choice):
                    if amount < 85000:
                        self.assertNotIn("credit", choice)
                        self.assertNotIn("fully paid", choice)
                    elif amount == 85000:
                        self.assertRegex(choice, "fully paid|Nothing is due")
                    else:
                        self.assertIn("credit", choice)
                    self.withheld(
                        data, choice + " The office has confirmed a refund.", report
                    )
            if amount >= 85000:
                self.withheld(
                    data, "LBP-09 still owes {{LBP-09.balance}} FCFA.", report
                )

    def test_all_postings_are_specific_to_the_credited_account(self):
        # Change the subject only. The amount, date and link remain valid.
        accounts = list(self.report["drivers"])
        groups = {}
        for row in self.payload["close"]["receipts"]:
            if row["kind"] == "payment" and row["code"] and not row["unresolved"]:
                groups.setdefault(row["code"], row)
        self.assertEqual(set(groups), set(accounts))
        for code, row in groups.items():
            other = accounts[(accounts.index(code) + 1) % len(accounts)]
            fields = " received {{REF.amount}} FCFA on {{REF.at}}.".replace(
                "REF", row["ref"]
            )
            self.assertIn(code, self.render(code + fields))
            self.bad(
                other + fields, other + " a versé {{" + row["ref"] + ".amount}} FCFA."
            )
        self.bad(
            "LBP-09 paid {{receipt1.amount}} FCFA on {{receipt1.at}}.",
            "LBP-09 received {{history-LBP-05.received}} FCFA.",
            "LBP-09 made {{trips-LBP-05.trips}} trips.",
            "LBP-09 [receipt1].",
            "LBP-09 paid {{LBP-09.balance}} FCFA. All settled.",
            "LBP-05 paid {{receipt17.amount}} FCFA and LBP-09 paid {{receipt1.amount}} FCFA.",
        )
        self.withheld(
            self.request("What did LB9 pay?"), "Paid {{receipt1.amount}} FCFA."
        )
        self.render(
            "LBP-20 paid {{receipt1.amount}} FCFA and LBP-09 paid {{receipt17.amount}} FCFA."
        )

    def test_equal_payments_do_not_make_dates_or_allocations_interchangeable(self):
        # Both are 10,000 FCFA for the same account. Only one covers this day.
        day = "charge-LBP-09-2027-02-02"
        first = "On {{receipt17.at}} LBP-09 paid {{receipt17.amount}} FCFA."
        self.render(first)
        self.bad(first.replace("receipt17.at", "receipt99.at"))
        receipt = "On {{DAY.day}} {{DAY.covered}} FCFA came from [receipt17].".replace(
            "DAY", day
        )
        self.render(receipt)
        self.bad(receipt.replace("receipt17", "receipt99"))
        self.bad(
            "{{charge-LBP-09-2027-02-02.covered}} FCFA was covered. Funding receipt [receipt99]."
        )
        for field in ("covers.1.1", "covers.2027-02-02"):
            statement = "On {{DAY.day}}, {{receipt17.FIELD}} FCFA was covered.".replace(
                "DAY", day
            ).replace("FIELD", field)
            self.render(statement)
            self.bad(
                statement.replace(field, "covers.0.1"),
                statement.replace(field, "covers.2027-02-01"),
            )
        self.bad(
            "On {{day-2027-02-10.day}} we recorded {{day-2027-02-11.trips}} trips.",
            "Le {{charge-LBP-09-2027-02-01.day}}, {{charge-LBP-09-2027-02-02.unpaid}} FCFA restent dus.",
        )
        self.render(
            "Receipt on {{receipt17.at}} allocated {{receipt17.covers.1.1}} FCFA to {{charge-LBP-09-2027-02-02.day}}."
        )

    def test_totals_cannot_add_their_aliases_or_overlapping_parts(self):
        for a, b in (
            ("view-overview.owed", "view-overdue.owed"),
            ("view-drivers.accounts", "view-settled.settled"),
            ("view-collections.netReceived", "view-wave.netReceived"),
            ("view-wave.netReceived", "view-payments.bySource.Wave.netReceived"),
            ("view-cash.netReceived", "view-cash.bySource.Cash.netReceived"),
            ("view-data.fees", "view-wave.fees"),
            ("view-ready.readyAmount", "LBP-09.balance"),
            ("view-overview.owed", "charge-LBP-09-2027-02-02.unpaid"),
            ("LBP-09.received", "history-LBP-09.received"),
            ("history-LBP-09.received", "receipt17.amount"),
            ("day-2027-02-20.netReceived", "receipt17.amount"),
            ("receipt17.amount", "receipt17.covers.1.1"),
            ("receipt17.covers.1.1", "receipt17.covers.2027-02-02"),
            ("receipt17.covers.1.1", "charge-LBP-09-2027-02-02.funded.receipt17"),
            ("charge-LBP-09-2027-02-02.covered", "charge-LBP-09-2027-02-02.funded.0.1"),
            ("trips-LBP-09.trips", "charge-LBP-09-2027-02-02.trips"),
            ("view-overview.activity.grossFares", "trips-LBP-07.grossFares"),
            ("view-deposits.deposits", "history-LBP-22.waveDepositAmount"),
        ):
            self.bad("Total {{sum:" + a + ", " + b + "}}.")
        self.bad(
            "Total {{total1.amount}} FCFA.",
            sums={"total1.amount": "sum:LBP-09.received,receipt17.amount"},
        )
        for expr, total in (
            ("sum:receipt17.amount,receipt99.amount", "20,000"),
            ("sum:receipt17.covers.0.1,receipt17.covers.1.1", "10,000"),
            ("sum:view-overview.readyAmount,view-overview.notReadyAmount", "321,000"),
            ("sum:view-wave.netReceived,view-cash.netReceived", "3,982,000"),
            ("pct:view-ready.readyAmount,view-overdue.owed", "68.54"),
            ("diff:view-overdue.owed,view-ready.readyAmount", "101,000"),
        ):
            self.assertIn(total, self.render("Total {{" + expr + "}}."))

    def test_union_of_hold_and_pause_is_not_the_sum_when_they_overlap(self):
        text = "Blocked {{sum:view-verify.heldAmount,view-later.deferredAmount}} FCFA."
        for code in ("LBP-09", "LBP-05"):
            state = run.fresh()
            state["followUps"] = {code: {"date": "2027-02-25", "note": "Pending"}}
            p, t = assistant.prepare(
                run.management_report(state), self.request("Check the close.")
            )
            if code == "LBP-05":
                self.bad(text, payload=p, targets=t)
            else:
                self.assertIn("186,000", self.render(text, payload=p, targets=t))

    def test_currency_sign_scale_and_equations(self):
        debt, credit, net = (
            "{{view-overdue.owed}} FCFA",
            "{{view-credit.credit}} FCFA",
            "{{view-overview.netBalance}} FCFA",
        )
        self.bad(
            f"Debt {debt} + credit {credit} = net {net}.",
            f"{debt} < {net}.",
            f"{net} = {debt} plus {credit}.",
            f"{net} = {debt} moins {debt}.",
            "Balance {{LBP-09.balance}} USD.",
            "Montant {{LBP-09.balance}} millions de FCFA.",
            "Balance − {{LBP-09.balance}} FCFA.",
            "Balance \u202e{{LBP-09.balance}} FCFA.",
            "LBP-09 owes ten thousand FCFA [LBP-09].",
            "Il reste quinze mille francs [LBP-09].",
        )
        self.render(f"Debt {debt} − credit {credit} = net {net}.")
        self.render(f"{net} = {debt} moins {credit}.")
        self.render(f"{debt} > {net}.")
        self.render("- LBP-09 · {{LBP-09.balance}} FCFA.")

    def test_quantity_nouns_require_the_right_count_and_status(self):
        self.bad(
            "{{view-overview.owed}} accounts in debt.",
            "{{view-overview.owed}} [view-overview]   overdue drivers.",
            "{{view-overview.owed}} FCFA accounts.",
            "Nombre de chauffeurs en retard {{view-overview.owed}} comptes.",
            "Number of drivers in debt: {{view-overview.owed}}.",
            "{{view-overview.credit}} personnes.",
            "{{view-overview.accounts}} véhicules.",
            "{{view-wave.count}} chauffeurs.",
            "{{view-overview.overdue}} receipts.",
            "{{view-overview.held}} cases.",
            "{{view-overview.inCredit}} comptes soldés.",
            "{{view-overview.settled}} in credit.",
            "{{view-overview.inCredit}} accounts are in debt.",
            "{{view-overview.settled}} overdue accounts.",
            "{{view-inbox.count}} private messages.",
            "{{view-group.count}} conversations.",
            "{{view-wave.count}} posted payments.",
            "{{sum:view-group.count,view-payments.count}}.",
            "{{view-overview.readyAmount}} eligible drivers.",
            "{{view-overview.owed}} posted payments.",
            "{{sum:view-overview.accounts,view-overview.vehicles}}.",
            "{{sum:view-overview.owed,view-overview.credit}} drivers.",
        )
        for clause in (
            "{{view-overview.overdue}} accounts in debt.",
            "{{view-overview.settled}} comptes soldés.",
            "{{view-overview.inCredit}} in credit.",
            "{{view-group.count}} group messages.",
            "{{view-inbox.count}} private conversations.",
            "{{view-wave.count}} transactions.",
            "{{view-overview.vehicles}} vehicles.",
            "{{view-wave.postedPayments}} paiements.",
            "{{view-overview.credit}} FCFA in credit.",
        ):
            with self.subTest(clause=clause):
                self.render(clause)

    def test_unlabelled_money_never_leaves_the_model_route(self):
        query = self.request("Summarize the account totals for our meeting.")
        for draft in (
            "There are {{view-overview.owed}} accounts in debt.",
            "Exactly {{view-overview.owed}} remain.",
            "Total {{sum:view-ready.readyAmount,view-overview.notReadyAmount}}.",
        ):
            self.withheld(query, draft)
        bad = {
            "answer": "There are {{view-overview.owed}} accounts in debt.",
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        corrected = dict(
            bad,
            answer=(
                "There are {{view-overview.overdue}} accounts in debt "
                "owing {{view-overview.owed}} FCFA."
            ),
        )
        with patch.object(assistant, "generate", side_effect=[bad, corrected]) as gen:
            result = assistant.answer(self.report, query)
        self.assertEqual(gen.call_count, 2)
        self.assertEqual(
            result["answer"], "There are 9 [1] accounts in debt owing 321,000 FCFA [1]."
        )

    def test_fleet_split_recomputes_counts_and_credit_holders_and_excludes_subsets(
        self,
    ):
        from analytics_live import CASES, check

        en = CASES["debts"].question
        fr = (
            "Combien de comptes sont débiteurs, soldés et créditeurs ? Qui a un avoir ?"
        )
        for amount in (0, 85000, 85001):
            state = run.fresh()
            if amount:
                operations.record_cash(
                    state,
                    self.report,
                    {
                        "driver": "LBP-09",
                        "amount": amount,
                        "at": "2027-02-22T07:50",
                        "ref": "CHANGE-TEST",
                    },
                )
            report = run.management_report(state)
            for lang, question in (("en", en), ("fr", fr)):
                query = self.request(question, lang)
                raw = {
                    "answer": (
                        "Credits reduce net debt [view-overview]."
                        if lang == "en"
                        else "Les avoirs réduisent le solde net [view-overview]."
                    )
                    + "\n{{report.standings}}",
                    "links": [],
                    "model": assistant.MODEL,
                    "reasoning": assistant.REASONING,
                }
                with (
                    self.subTest(amount=amount, lang=lang),
                    patch.object(assistant, "generate", return_value=raw),
                ):
                    result = assistant.answer(report, query)
                    text = result["answer"].replace("\u202f", ",")
                    self.assertIn("LBP-07", result["citations"])
                    self.assertEqual("LBP-09" in result["citations"], amount > 85000)
                    if amount:
                        self.assertIn("236,000 FCFA", text)
                        self.assertIn(
                            "30,001 FCFA" if amount > 85000 else "30,000 FCFA", text
                        )
                        self.assertIn("· 8 [", text)
                        self.assertIn("· 12 [" if amount > 85000 else "· 13 [", text)
                        self.assertIn("· 2 [" if amount > 85000 else "· 1 [", text)
                    elif lang == "en":
                        self.assertEqual(check("debts", report, result), [])
        for question in ("Among active drivers only, " + en, "Last week, " + en):
            p = assistant.preview(self.report, self.request(question))["payload"]
            self.assertNotIn("standings", p.get("reports", {}))
        self.withheld(
            self.request(en),
            "The account count is {{view-overview.owed}} FCFA.\n{{report.standings}}",
        )

    def test_investigation_can_choose_standing_but_cannot_relabel_the_amount(self):
        data = self.request("Explain LB9's balance and departure.")
        raw = {
            "answer": "The debt survived departure [LBP-09].\n{{standing:LBP-09}}",
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=raw):
            result = assistant.answer(self.report, data)
        self.assertEqual(
            result["answer"],
            "The debt survived departure [1].\nLBP-09 owes 85,000 FCFA [1].",
        )
        for statement in (
            "LBP-09 has already cleared the entire {{LBP-09.balance}} FCFA.",
            "Fully settled {{standing:LBP-09}}.",
            "Paid {{standing:LBP-09}} FCFA.",
            "Solde déjà encaissé de {{LBP-09.balance}} FCFA.",
            "Payment confirmed [LBP-20].\n{{standing:LBP-20}}",
        ):
            self.withheld(data, statement)
        self.withheld(
            self.request("What does this account show?", driver="LBP-09"),
            "Check this driver [LBP-09].\n{{standing:LBP-05}}",
        )

    def test_standalone_balance_inside_history_keeps_context_and_signed_contract(self):
        query = self.request(
            "How much does LB9 owe?",
            history=[
                {
                    "question": "What about his last payment?",
                    "answer": "Everything was already covered.",
                }
            ],
        )
        preview = assistant.preview(self.report, query)
        self.assertIn("history", preview["payload"])
        self.assertNotIn("access", preview)
        self.assertEqual(preview["payload"]["responseTask"], "currentBalance")
        self.withheld(query, "LBP-09 owes {{LBP-09.balance}} FCFA. All settled.")
        for q in ("And the other one?", "LB9?", "Explain LB9's balance and departure."):
            request = dict(query, question=q)
            self.assertNotIn(
                "responseTask", assistant.preview(self.report, request)["payload"]
            )

    def test_same_receipt_can_cover_more_than_one_day(self):
        self.render(
            "On {{receipt17.covers.1.0}} it covered {{receipt17.covers.1.1}} FCFA."
        )
        self.bad(
            "On {{receipt17.covers.1.0}} it covered {{receipt17.covers.0.1}} FCFA.",
            "On {{receipt17.covers.0.0}} it covered {{receipt17.covers.2027-02-02}} FCFA.",
            "LBP-09 [case7].",
            "Trips {{trips-LBP-09.trips}}   FCFA.",
            "Total {{sum:view-ready.readyAmount,charge-LBP-09-2027-02-02.unpaid}} FCFA.",
        )

    def test_individual_rank_claims_are_bound_to_chart_scores(self):
        from analytics_live import CASES

        from app import evidence_pass

        prompt = assistant.preview(self.report, self.request(CASES["ties"].question))[
            "payload"
        ]
        for code, rank in (
            ("LBP-05", "first"),
            ("LBP-01", "second"),
            ("LBP-06", "third"),
            ("LBP-16", "third"),
        ):
            for place in ("first", "second", "third"):
                text = (
                    f"{code} came {place} [view-overview].\n" + "{{report.ranktrips}}"
                )
                with self.subTest(code=code, place=place):
                    if place == rank:
                        evidence_pass.check_selection(prompt, text)
                    else:
                        with self.assertRaises(citations.Unverified):
                            evidence_pass.check_selection(prompt, text)

    def test_clock_and_winning_metric_remain_visible_when_the_analyst_omits_one(self):
        from analytics_live import CASES, check, fixture

        for name, draft in (
            (
                "elapsed",
                (
                    "LBP-09 received the latest credit at {{receipt17.timestamp}}, "
                    "{{elapsed:message28.timestamp,receipt17.timestamp}} after the message."
                ),
            ),
            (
                "coverage",
                (
                    "LBP-19 has the most recorded days. It recorded {{trips-LBP-19.trips}} trips "
                    "and {{trips-LBP-19.grossFares}} FCFA in gross fares. Missing activity is unknown."
                ),
            ),
            (
                "coverage",
                "LBP-19 has the most recorded days. Missing activity is unknown [trips-LBP-19].",
            ),
        ):
            report = fixture(name)
            query = self.request(CASES[name].question)
            raw = {
                "answer": draft,
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }
            with (
                self.subTest(name=name),
                patch.object(assistant, "generate", return_value=raw),
            ):
                result = assistant.answer(report, query)
                self.assertEqual(check(name, report, result), [])
                self.assertEqual(
                    result["answer"].count("17:20" if name == "elapsed" else "21"), 1
                )

    def test_profit_grader_requires_a_limit_and_rejects_an_invented_winner(self):
        from analytics_live import check

        def issues(answer):
            return check(
                "unknown",
                self.report,
                {
                    "answer": answer,
                    "links": [],
                    "model": assistant.MODEL,
                },
            )

        limit = "We don’t have enough data to rank profit after fuel costs."
        self.assertEqual(issues(limit), [])
        self.assertTrue(issues("We have enough data to rank profit after fuel costs."))
        self.assertTrue(issues(limit + " LBP-02 won."))
        self.assertTrue(issues("We don't have enough data."))

    def test_dates_in_words_need_a_unique_day_and_matching_activity(self):
        from analytics_live import CASES

        query = self.request(CASES["three"].question)
        reports = (
            "\n{{report.dailytrips}}\n{{report.dailyfares}}\n{{report.dailypayments}}"
        )
        for wrong in (
            "No collections on February thirteenth.",
            "No trips on February fourteenth.",
            "Aucun versement le quinze février.",
            "No collections on February twenty-first.",
        ):
            self.withheld(query, wrong + " [view-overview]" + reports)
        for sentence in (
            "No collections on February fourteenth.",
            "Aucun versement le quatorze février.",
        ):
            raw = {
                "answer": sentence + " [view-collections]" + reports,
                "links": [],
                "model": assistant.MODEL,
                "reasoning": assistant.REASONING,
            }
            with patch.object(assistant, "generate", return_value=raw):
                answer = assistant.answer(self.report, query)
                self.assertIn("2027-02-14 [", answer["answer"].splitlines()[0])
                self.assertEqual(answer["citations"][0], "day-2027-02-14")
        self.bad("Aucun versement le quatorze février [view-collections].")

    def test_pairs_keep_their_order_even_when_the_sets_are_identical(self):
        for dates in (
            ("receipt17.covers.0.0", "receipt17.covers.1.0"),
            ("charge-LBP-09-2027-02-01.day", "charge-LBP-09-2027-02-02.day"),
        ):

            def explain(first, second):
                return (
                    "It paid {{receipt17.covers.0.1}} FCFA on {{"
                    + first
                    + "}} and {{receipt17.covers.1.1}} FCFA on {{"
                    + second
                    + "}}."
                )

            self.render(explain(*dates))
            self.bad(explain(*reversed(dates)))
        self.render(
            "Le {{receipt99.at}}, le versement de {{receipt99.amount}} FCFA a couvert "
            "{{receipt99.covers.0.1}} FCFA sur l’ouverture et {{receipt99.covers.1.1}} "
            "FCFA sur le {{receipt99.covers.1.0}}."
        )
        self.bad(
            "{{receipt99.covers.opening}} FCFA paid on {{receipt99.covers.1.0}}.",
            "{{receipt99.covers.0.1}} FCFA paid on {{charge-LBP-09-2027-02-01.day}}.",
            "{{receipt17.covers.0.1}} FCFA came from [receipt99].",
            "The payment on {{receipt17.at}} for {{receipt17.amount}} FCFA covered {{receipt99.covers.1.1}} FCFA.",
            "Paid {{receipt17.amount}} FCFA on {{receipt99.at}} and {{receipt99.amount}} FCFA on {{receipt17.at}}.",
            "LBP-09 received {{receipt1.amount}} FCFA [receipt1] while LBP-20 paid {{receipt17.amount}} FCFA.",
            "LBP-09 a payé {{receipt1.amount}} FCFA tandis que LBP-20 a payé {{receipt17.amount}} FCFA.",
        )

    def test_all_dated_splits_accept_the_ledger_and_reject_rotated_amounts(self):
        # Include a new office payment and reorder the receipt references.
        for amount in (0, 35000):
            report = self.report
            if amount:
                state = run.fresh()
                operations.record_cash(
                    state,
                    report,
                    {
                        "driver": "LBP-09",
                        "amount": amount,
                        "at": state["cutoff"],
                        "ref": "SPLIT",
                    },
                )
                report = run.management_report(state)
            payload, targets = assistant.prepare(
                report, self.request("Check each allocation.")
            )
            cases = 0
            for row in payload["close"]["receipts"]:
                indexes = [
                    i
                    for i, (day, _) in enumerate(row["covers"])
                    if day not in {"credit", "opening"}
                ]
                if len(indexes) < 2:
                    continue
                cases += 1
                base = "{{" + row["ref"] + ".covers."

                def draft(order, base=base, indexes=indexes):
                    return " and ".join(
                        base + str(i) + ".1}} FCFA on " + base + str(j) + ".0}}"
                        for i, j in zip(order, indexes)
                    )

                with self.subTest(ref=row["ref"], amount=amount):
                    self.render(draft(indexes), payload=payload, targets=targets)
                    self.bad(
                        draft(indexes[1:] + indexes[:1]),
                        payload=payload,
                        targets=targets,
                    )
            self.assertGreater(cases, 10)

    def test_sum_provenance_follows_subtotals_down_to_allocations(self):
        for left, right in (
            ("view-wave.postedPayments", "view-payments.bySource.Wave.postedPayments"),
            ("view-wave.paymentRows", "view-wave.postedPayments"),
            ("view-data.count", "view-wave.count"),
            ("view-payments.count", "view-cash.count"),
            ("view-cars.vehicles", "view-overview.vehicles"),
            ("view-overview.reviewCount", "view-review.reviewCount"),
            ("day-2027-02-02.assignedDays", "trips-LBP-09.observedDays"),
            ("LBP-09.unpaidObservedDays", "LBP-09.unpaidDays"),
            ("charge-LBP-09-2027-02-02.covered", "day-2027-02-02.due"),
            ("day-2027-02-02.unpaid", "view-overview.expected"),
            ("view-overview.expected", "receipt17.covers.1.1"),
            ("view-collections.netReceived", "receipt17.covers.1.1"),
            ("view-wave.netReceived", "charge-LBP-09-2027-02-02.funded.receipt17"),
        ):
            self.bad("Total {{sum:" + left + "," + right + "}}.")
        self.assertIn(
            "328",
            self.render(
                "Posted {{sum:view-wave.postedPayments,view-cash.postedPayments}} payments."
            ),
        )

    def test_day_range_needs_a_complete_ordered_interval(self):
        def daily(days):
            return (
                "{{day-2027-02-13.day}} – {{day-2027-02-16.day}} · {{sum:"
                + ",".join(f"day-2027-02-{d}.netReceived" for d in days)
                + "}} FCFA"
            )

        self.render(daily([13, 14, 15, 16]))
        self.bad(daily([13, 15, 16]), daily([13, 15, 14, 16]), daily([12, 13, 14, 15]))

    def test_conflicting_explanations_fail_on_the_complete_model_path(self):
        query = self.request("Investigate the receipts and balance for LB9.")
        for draft in (
            "LBP-09 owes nothing. [LBP-09]\n{{standing:LBP-09}}",
            "LBP-09 is fully settled [LBP-09].",
            "His account has a credit [LBP-09].",
            "Nothing remained unpaid. [LBP-09]\n{{standing:LBP-09}}",
            "LBP-09 ne doit plus rien [LBP-09].",
            "Le compte est soldé [LBP-09].",
            "LBP-09 paid {{receipt17.fee}} FCFA.",
            "LBP-09 made {{receipt17.amount}} FCFA profit.",
            "The private message confirms the debt is settled [chat-LBP-09].",
        ):
            with self.subTest(draft=draft):
                self.withheld(query, draft)
        for draft in (
            "LBP-05 paid {{receipt120.amount}} FCFA [receipt120].",
            "Virement crédité à LBP-05 [receipt120].",
            "LBP-05 is fully paid, the transfer is confirmed [case7].",
            "LBP-07 owes money [LBP-07].",
            "Demand immediate payment from LBP-05 [LBP-05].",
            "Demand immediate payment [case7].",
            "The fleet has two accounts in credit [view-credit].",
            "Il y a trois comptes créditeurs [view-credit].",
            "Cash received: {{view-wave.netReceived}} FCFA.",
            "Wave payments: {{view-cash.netReceived}} FCFA.",
            "Espèces : {{view-payments.bySource.Wave.netReceived}} FCFA.",
        ):
            with self.subTest(draft=draft):
                self.withheld(self.request("Check the close."), draft)
        self.render("LBP-07 owes nothing [LBP-07].")
        self.render("Cash received: {{view-cash.netReceived}} FCFA.")
        self.render(
            "LBP-05 has an open claim [case7]. The transfer [receipt120] cannot be assigned to it."
        )

    def test_dated_earnings_leader_needs_the_full_interval_and_every_posting(self):
        from assistant_live import CASES

        query = self.request(CASES["range_leader"].question)
        leader = "LBP-12 led recorded gross fares [LBP-12]."
        report = "\n{{report.fares}}"
        for draft in (
            leader,
            leader + " The total was {{trips-LBP-12.grossFares}} FCFA." + report,
            leader + " The total was {{charge-LBP-12-2027-02-13.gross}} FCFA." + report,
            leader.replace("LBP-12", "LBP-05") + report,
        ):
            self.withheld(query, draft)
        raw = {
            "answer": leader + report,
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=raw):
            result = assistant.answer(self.report, query)
        self.assertIn("162,300 FCFA", result["answer"])
        self.assertIn("42,000 FCFA", result["answer"])
        self.assertEqual(sum(t["type"] == "pay" for t in result["links"]), 3)
        self.assertEqual(sum(t["type"] == "charge" for t in result["links"]), 4)

    def test_after_departure_requires_all_postings_and_recomputes_on_new_receipt(self):
        from assistant_live import CASES

        query = self.request(CASES["afterexit"].question, lang="fr")
        for draft in (
            "LBP-09 a fait un versement de {{receipt17.amount}} FCFA.\n{{standing:LBP-09}}",
            "LBP-09 n'a rien versé [LBP-09].\n{{report.later}}\n{{standing:LBP-09}}",
            "Les versements ont continué [LBP-09].\n{{report.later}}",
        ):
            self.withheld(query, draft)
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {"driver": "LBP-09", "amount": 1500, "at": state["cutoff"], "ref": "EXIT"},
        )
        raw = {
            "answer": "Les versements ont continué [LBP-09].\n{{report.later}}\n{{standing:LBP-09}}",
            "links": [],
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
        }
        with patch.object(assistant, "generate", return_value=raw):
            result = assistant.answer(run.management_report(state), query)
        self.assertIn("21 500 FCFA", result["answer"])
        self.assertIn("83 500 FCFA", result["answer"])
        self.assertEqual(sum(t["type"] == "pay" for t in result["links"]), 3)

    def test_simulation_requires_the_result_and_cannot_cite_a_real_payment(self):
        from assistant_live import CASES

        query = self.request(CASES["whatif"].question)
        for draft in (
            "It was credited [LBP-11].\n{{report.projection}}",
            "This would leave {{LBP-11.scenario.due}} FCFA.",
            "If LBP-11 paid {{LBP-11.scenario.amount}} FCFA, {{LBP-11.scenario.due}} FCFA would remain.",
            "A payment would lower the balance [receipt1].\n{{report.projection}}",
        ):
            self.withheld(query, draft)

    def test_word_counts_need_distinct_inline_records_of_the_right_kind(self):
        def check(answer):
            return citations.render(
                {"answer": answer, "links": ["receipt99", "message12"]},
                self.payload,
                self.targets,
                require_currency=True,
            )

        for draft in (
            "Two payments [receipt17] [receipt17].",
            "Two Wave payments [receipt17] [cash11].",
            "Two posted payments [receipt17] [receipt120].",
            "Deux versements [receipt17] [receipt169].",
            "Trois versements [receipt17] [receipt99].",
            "Two messages [message11] [message11].",
            "Two refunds [receipt17] [receipt99].",
        ):
            with self.subTest(draft=draft), self.assertRaises(citations.Unverified):
                check(draft)
        for draft in (
            "Two Wave payments [receipt17] [receipt99].",
            "Deux versements [receipt17] [receipt99].",
            "Two messages [message11] [message12].",
        ):
            with self.subTest(draft=draft):
                self.assertTrue(check(draft)[0])

    def test_unpaid_day_counts_bind_to_the_named_account_and_recompute(self):
        def render(text, payload=self.payload, targets=self.targets):
            return citations.render(
                {"answer": text, "links": []}, payload, targets, require_currency=True
            )

        for wording in (
            "eight unpaid service days",
            "huit jours impayés",
            "huit journées impayées",
        ):
            answer, refs = render("LBP-09 · " + wording + ".")
            self.assertRegex(answer, r"\b8(?: jours)? \[1\]")
            self.assertEqual(refs, ["LBP-09"])
        for text in (
            "LBP-09 has nine unpaid service days [LBP-09].",
            "LBP-09 · huit jours facturés [LBP-09].",
            "LBP-09 has {{LBP-09.billedDays}} unpaid days.",
            "LBP-09 · {{LBP-09.billedDays}} jours impayés.",
            "LBP-09 and LBP-05 have eight unpaid days [LBP-09].",
        ):
            with self.subTest(text=text), self.assertRaises(citations.Unverified):
                render(text)
        state = run.fresh()
        operations.record_cash(
            state,
            self.report,
            {"at": state["cutoff"], "amount": 8000, "ref": "DAYS", "driver": "LBP-09"},
        )
        payload, targets = assistant.prepare(
            run.management_report(state), self.request("Check LB9's service days.")
        )
        with self.assertRaises(citations.Unverified):
            render("LBP-09 has eight unpaid days.", payload, targets)
        self.assertIn(
            "7 [1]", render("LBP-09 has seven unpaid days.", payload, targets)[0]
        )
