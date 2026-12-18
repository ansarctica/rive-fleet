"""Focused questions use the selected analyst with a bounded, previewable input."""

import unittest
from copy import deepcopy
from unittest.mock import patch

import run
from app import assistant, focused


class FocusedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def data(self, question, lang="en", **options):
        return dict(rev=0, lang=lang, question=question, analyze=True, **options)

    def reply(self, data, text, *, rejected=None, report=None):
        report = report or self.report
        settings = assistant.profile(data)
        replies = [
            {
                "model": settings["model"],
                "reasoning": settings["reasoning"],
                "answer": a,
                "links": [],
            }
            for a in (rejected, text)
            if a
        ]
        with patch.object(assistant, "generate", side_effect=replies) as generate:
            preview = assistant.preview(report, data)
            generate.assert_not_called()
            answer = assistant.answer(report, data)
        self.assertEqual(generate.call_count, len(replies))
        first = generate.call_args_list[0]
        self.assertEqual(first.args, (preview["payload"], preview["links"]))
        self.assertEqual(first.kwargs["model"], settings["model"])
        self.assertEqual(first.kwargs["reasoning"], settings["reasoning"])
        if rejected:
            retry = generate.call_args.args[0].copy()
            self.assertTrue(retry.pop("validationFeedback"))
            self.assertEqual(retry, preview["payload"])
        if "focusedTask" in preview["payload"]:
            self.assertEqual(
                preview["instructions"], focused.instructions(preview["payload"])
            )
            self.assertEqual(preview["payload"]["destinations"], preview["links"])
            self.assertNotIn("access", preview)
            self.assertTrue(
                all(
                    call.kwargs.get("access") is None
                    for call in generate.call_args_list
                )
            )
        self.assertEqual(answer["model"], settings["model"])
        self.assertNotIn("ledger", answer)
        return preview["payload"], answer

    def test_weekly_rankings_send_only_the_computed_rows_and_keep_every_source(self):
        for question, lang in (
            ("top 5 earners last 3 weeks", "en"),
            ("Show me the top 5 earners in the last 3 weeks", "en"),
            ("Who were the top five earners over the past three weeks?", "en"),
            ("Top 5 des chauffeurs par recettes sur les 3 dernières semaines", "fr"),
        ):
            with self.subTest(question=question):
                data = self.data(question, lang)
                prompt = assistant.preview(self.report, data)["payload"]
                self.assertEqual(prompt["focusedTask"], "periodRanking")
                self.assertNotIn("reports", prompt)
                self.assertLess(len(assistant._encode(prompt)), 1300)
                for template in focused.forms(prompt):
                    _, result = self.reply(data, template)
                    (chart,) = result["charts"]
                    self.assertEqual(
                        [(row["ref"], row["value"]) for row in chart["rows"]],
                        [
                            ("LBP-05", 940100),
                            ("LBP-07", 716000),
                            ("LBP-01", 692100),
                            ("LBP-19", 678500),
                            ("LBP-13", 663100),
                        ],
                    )
                    self.assertIn("2027-02-01", result["answer"])
                    self.assertIn("2027-02-21", result["answer"])
                    self.assertIn(
                        "Jours manquants" if lang == "fr" else "Missing days",
                        result["answer"],
                    )
                    self.assertEqual(
                        {s for s in result["citations"] if s.startswith("charge-")},
                        {
                            f"charge-{code}-{day['date']}"
                            for code in prompt["destinations"]
                            for day in self.report["drivers"][code]["days"]
                            if day["trips"] is not None
                            and "2027-02-01" <= day["date"] <= "2027-02-21"
                        },
                    )

    def test_weekly_ranking_rechecks_changes_and_all_first_place_ties(self):
        data = self.data("Top 1 earner last three weeks")
        original = assistant.preview(self.report, data)["payload"]
        stale = focused.forms(original)[0]
        changed = deepcopy(self.report)
        day = next(
            row for row in changed["drivers"]["LBP-07"]["days"] if row.get("gross")
        )
        day["gross"] += 940100 - 716000
        tied = assistant.preview(changed, data)["payload"]
        self.assertEqual(tied["destinations"], ["LBP-05", "LBP-07"])
        for template in focused.forms(tied):
            _, result = self.reply(data, template, report=changed, rejected=stale)
            self.assertEqual(len(result["charts"][0]["rows"]), 2)
            self.assertIn("Includes ties", result["answer"])

    def test_weekly_ranking_preserves_other_requests_and_permissions(self):
        simple = "Top 5 earners last 3 weeks"
        for q, options in (
            (simple + " and their latest payments", {}),
            (simple + " by vehicle", {}),
            (simple + " after expenses", {}),
            (simple + " among active drivers", {}),
            (simple + " and why", {}),
            (simple, {"driver": "LBP-09"}),
            (simple, {"includeText": True}),
            (simple, {"history": [{"question": "Only active?", "answer": "Yes."}]}),
        ):
            with self.subTest(q=q, opts=options):
                prompt = assistant.preview(self.report, self.data(q, **options))[
                    "payload"
                ]
                self.assertNotEqual(prompt.get("focusedTask"), "periodRanking")

    def test_exact_balance_in_either_language_and_scope(self):
        for question, lang, driver in (
            ("How much does LB9 still owe?", "en", ""),
            ("Combien doit Koffi Arsène ?", "fr", ""),
            ("What is this driver's balance?", "en", "LBP-09"),
            ("Quel est le solde ?", "fr", "LBP-09"),
        ):
            with self.subTest(question=question):
                data = self.data(
                    question,
                    lang,
                    driver=driver,
                )
                text = (
                    "LBP-09 "
                    + ("doit" if lang == "fr" else "owes")
                    + " {{LBP-09.balance}} FCFA."
                )
                prompt, result = self.reply(data, text)
                self.assertEqual(prompt["focusedTask"], "currentBalance")
                self.assertEqual(prompt["scope"], driver or "fleet")
                self.assertEqual(prompt["language"], lang)
                self.assertEqual(prompt["destinations"], ["LBP-09"])
                self.assertLess(len(assistant._encode(prompt)), 1000)
                self.assertNotIn("Koffi", str(prompt))
                self.assertEqual(
                    set(prompt["close"]), {"accounts", "focus", "cutoffGMT"}
                )
                self.assertEqual(
                    prompt["close"]["accounts"],
                    [
                        {
                            "code": "LBP-09",
                            "balance": 85000,
                            "contact": "paymentReminder",
                            "holdCases": [],
                        }
                    ],
                )
                self.assertIn(
                    "85\u202f000" if lang == "fr" else "85,000", result["answer"]
                )
                self.assertEqual(result["links"], [{"type": "driver", "id": "LBP-09"}])

    def test_ambiguous_driver_cannot_be_chosen_even_for_a_balance(self):
        for question in ("Yao", "How much does Yao owe?", "LB99"):
            with self.subTest(question=question):
                prompt, answer = self.reply(
                    self.data(question),
                    "Which driver do you mean? [view-drivers]",
                    rejected="Is it LBP-04? [view-drivers]",
                )
                self.assertEqual(prompt["focusedTask"], "driverUnknown")
                self.assertEqual(prompt["destinations"], ["view-drivers"])
                self.assertNotIn("accounts", prompt["close"])
                self.assertNotIn("LBP-", str(prompt))
                self.assertEqual(prompt["close"]["ambiguous"], "Yao" in question)
                self.assertNotIn("LBP-", answer["answer"])

    def test_label_and_chat_never_receive_balance_or_message_contents(self):
        prompt, answer = self.reply(
            self.data("LB-9?"),
            "What would you like to see for LBP-09? Chat [chat-LBP-09], payments [history-LBP-09] or trips [trips-LBP-09]?",
            rejected="LBP-09 owes {{LBP-09.balance}} FCFA.",
        )
        self.assertEqual(prompt["focusedTask"], "topicUnknown")
        self.assertEqual(prompt["close"], {"focus": ["LBP-09"]})
        self.assertEqual(
            answer["citations"], ["chat-LBP-09", "history-LBP-09", "trips-LBP-09"]
        )
        for bad in (
            "Open [chat-LBP-09].",
            "Open the conversation [LBP-09].",
            "No messages were found in this conversation [chat-LBP-09].",
            "La conversation est vide [chat-LBP-09].",
        ):
            with self.subTest(bad=bad):
                prompt, answer = self.reply(
                    self.data("Ouvre la conversation avec LB9", "fr"),
                    "Ouvrez la conversation privée [chat-LBP-09].",
                    rejected=bad,
                )
                self.assertEqual(prompt["focusedTask"], "chatLink")
                self.assertEqual(prompt["close"], {"focus": ["LBP-09"]})
                self.assertEqual(answer["links"], [{"type": "chat", "id": "LBP-09"}])

    def test_complex_or_attached_questions_keep_full_access_within_scope(self):
        q = "How much does LB9 owe?"
        message = next(m["id"] for m in self.report["messages"] if not m["direct"])
        for data in (
            self.data(q, history=[{"question": "Why?", "answer": "Which driver?"}]),
            self.data(q, messages=[message]),
            self.data(q, includeText=True),
            self.data("How much does Kofi owe?"),
            self.data(
                "How much does LB9 owe and which receipt paid part of 2 February?"
            ),
            self.data("If LB9 pays 8000 now, what will remain?"),
            self.data("Compare LB9 and LB5"),
            self.data("Show LB9's chat and when he paid."),
        ):
            with self.subTest(data=data):
                preview = assistant.preview(self.report, data)
                self.assertNotIn("focusedTask", preview["payload"])
                if "responseTask" in preview["payload"]:
                    self.assertNotIn("access", preview)
                    self.assertTrue(focused.forms(preview["payload"]))
                else:
                    self.assertEqual(
                        len(preview["access"]["payload"]["close"]["accounts"]), 22
                    )
        outside = assistant.preview(self.report, self.data(q, driver="LBP-05"))
        self.assertNotIn("focusedTask", outside["payload"])
        self.assertNotIn("LBP-09", str(outside["payload"]))
        self.assertNotIn("LBP-09", outside["links"])

    def test_wrong_account_or_field_fails_even_if_both_are_available(self):
        for full in (False, True):
            for bad in (
                "LBP-11 owes {{LBP-11.balance}} FCFA.",
                "Receipts total {{LBP-09.received}} FCFA.",
            ):
                with self.subTest(full=full, bad=bad):
                    data = self.data("How much does LB9 owe?", investigate=full)
                    data["analyze"] = not full
                    prompt, answer = self.reply(
                        data, "LBP-09 owes {{LBP-09.balance}} FCFA.", rejected=bad
                    )
                    self.assertEqual("focusedTask" in prompt, not full)
                    if full:
                        self.assertIn(
                            "LBP-11", [a["code"] for a in prompt["close"]["accounts"]]
                        )
                    self.assertEqual(answer["citations"], ["LBP-09"])

    def test_debt_cannot_be_described_as_settled(self):
        for bad in (
            "LBP-09 is fully paid. Balance {{LBP-09.balance}} FCFA.",
            "LBP-09 ne doit plus rien. Solde {{LBP-09.balance}} FCFA.",
        ):
            self.reply(
                self.data("What is LB9's balance?"),
                "LBP-09 still owes {{LBP-09.balance}} FCFA.",
                rejected=bad,
            )
        self.reply(
            self.data("How much does LB12 owe?"),
            "LBP-12 is fully paid. Balance {{LBP-12.balance}} FCFA.",
        )

    def test_hold_and_credit_need_their_own_evidence(self):
        held = self.data("How much does LB5 owe?")
        _payload, targets = assistant.prepare(self.report, held)
        case = next(
            k for k, t in targets.items() if t == {"type": "issue", "id": "claim05"}
        )
        text = "LBP-05 owes {{LBP-05.balance}} FCFA."
        prompt, answer = self.reply(
            held, text + f" Reminders are on hold [{case}].", rejected=text
        )
        self.assertEqual(prompt["destinations"], ["LBP-05", case])
        self.assertIn({"type": "issue", "id": "claim05"}, answer["links"])
        self.reply(
            self.data("Combien doit LB5 ?", "fr"),
            "LBP-05 doit {{LBP-05.balance}} FCFA." + f" Relance suspendue [{case}].",
            rejected=text + f" Relance suspendue [{case}].",
        )
        _, answer = self.reply(
            self.data("Quel est le solde de LB7 ?", "fr"),
            "LBP-07 a un avoir de {{abs:LBP-07.balance}} FCFA.",
            rejected="LBP-07 doit {{abs:LBP-07.balance}} FCFA.",
        )
        self.assertIn("avoir de 30\u202f000 FCFA", answer["answer"])

    def test_pause_date_without_private_followup_note(self):
        report = run.management_report(run.fresh())
        report["drivers"]["LBP-09"]["followUp"] = {
            "date": "2027-02-25",
            "status": "waiting",
            "note": "PRIVATE",
        }
        text = "LBP-09 owes {{LBP-09.balance}} FCFA."
        prompt, answer = self.reply(
            self.data("How much does LB9 owe?"),
            text + " No contact before {{followUp-LBP-09.date}}.",
            rejected=text,
            report=report,
        )
        self.assertNotIn("PRIVATE", str(prompt))
        self.assertIn("2027-02-25", answer["answer"])
        self.assertIn("followUp-LBP-09", answer["citations"])

    def test_complete_worklists_both_languages_and_scopes(self):
        state = run.fresh()
        state["followUps"] = {
            code: {"date": "2027-02-25", "note": "INTERNAL"}
            for code in ("LBP-05", "LBP-09")
        }
        report = run.management_report(state)
        for question, lang, ready in (
            ("Who owes us?", "en", False),
            ("Who can I remind today?", "en", True),
            ("Qui nous doit de l’argent ?", "fr", False),
            ("Qui puis-je relancer aujourd’hui ?", "fr", True),
        ):
            for full in (False, True):
                data = self.data(question, lang, investigate=full)
                data["analyze"] = not full
                prompt = assistant.preview(report, data)["payload"]
                task = "eligibleReminders" if ready else "overdueAccounts"
                self.assertEqual(
                    prompt["responseTask" if full else "focusedTask"], task
                )
                self.assertNotIn("INTERNAL", str(prompt))
                if not full:
                    self.assertEqual(prompt["close"]["count"], 6 if ready else 9)
                    self.assertNotIn("accounts", prompt["close"])
                for form in focused.forms(prompt):
                    with self.subTest(question=question, full=full, form=form):
                        _, result = self.reply(
                            data,
                            form,
                            report=report,
                            rejected=form
                            + "\nGo collect immediately from LBP-05 [LBP-05].",
                        )
                        total = "135,000" if ready else "321,000"
                        self.assertIn(
                            total if lang == "en" else total.replace(",", "\u202f"),
                            result["answer"],
                        )
                        ids = [
                            link["id"]
                            for link in result["links"]
                            if link["type"] == "driver"
                        ]
                        expected = (
                            [11, 14, 16, 2, 21, 10]
                            if ready
                            else [9, 5, 11, 14, 18, 16, 2, 21, 10]
                        )
                        self.assertEqual(ids, [f"LBP-{i:02d}" for i in expected])
                        if ready:
                            self.assertIn("view-later", result["citations"])
                            self.assertIn("view-verify", result["citations"])
                        else:
                            self.assertIn("followUp-LBP-05", result["citations"])
                            self.assertIn("case7", result["citations"])

    def test_fleet_wide_hold_leaves_no_reminder_destinations(self):
        report = run.management_report(run.fresh())
        report["issues"].append(
            {
                "key": "wallet-check",
                "kind": "wallet",
                "driver": "",
                "decision": None,
                "tx": "",
            }
        )
        data = self.data("Who can we remind?")
        prompt = assistant.preview(report, data)["payload"]
        self.assertEqual(prompt["close"]["count"], 0)
        self.assertEqual(set(prompt["destinations"]), {"view-ready", "view-verify"})
        _, result = self.reply(data, focused.forms(prompt)[0], report=report)
        self.assertIn("No accounts are eligible", result["answer"])

    def test_worklist_does_not_take_over_a_different_scope(self):
        for request in (
            self.data("Who owes us money today excluding former drivers?"),
            self.data("Who can I contact today about an unconfirmed payment?"),
            self.data("Who can I remind?", driver="LBP-05"),
            self.data("Who owes us?", includeText=True),
            self.data(
                "Who owes us?",
                history=[{"question": "Only former drivers?", "answer": "Yes."}],
            ),
        ):
            with self.subTest(question=request):
                prompt = assistant.preview(self.report, request)["payload"]
                self.assertFalse(focused.forms(prompt))
                self.assertNotIn("worklist", prompt.get("reports", {}))

    def test_complete_choices_are_valid_single_line_schema_literals(self):
        from analytics_live import CASES

        prior = [{"question": q, "answer": a} for q, a in CASES["history"].prior]
        for lang in ("en", "fr"):
            for q, options in (
                ("Who owes us?", {}),
                ("Who can I remind today?", {}),
                ("How much does LB7 owe?", {}),
                ("Can I remind LB5?", {}),
                ("LBP-09", {}),
                ("Open LB9's chat", {}),
                (CASES["history"].question, {"history": prior}),
                (CASES["deposit"].question, {}),
                ("What if LBP-11 pays 20000?", {}),
            ):
                with self.subTest(question=q, lang=lang):
                    preview = assistant.preview(
                        self.report, self.data(q, lang, **options)
                    )
                    prompt = preview["payload"]
                    with patch.object(assistant, "structured_reply") as cli:
                        assistant.generate(prompt, preview["links"])
                    _, instructions, schema = cli.call_args.args
                    options_sent = schema["properties"]["answer"]["enum"]
                    self.assertEqual(instructions, preview["instructions"])
                    self.assertEqual(options_sent, focused.forms(prompt))
                    self.assertGreaterEqual(len(options_sent), 2)
                    for option in options_sent:
                        self.assertNotRegex(option, r'["\r\n]')
                        self.assertIn(option, instructions)

    def test_deposits_count_distinct_receipts_even_when_values_match(self):
        for q, lang in (
            (
                "How many Wave deposit transfers for each driver and what are their totals?",
                "en",
            ),
            (
                "Donne le nombre de virements Wave et le montant des cautions par chauffeur.",
                "fr",
            ),
        ):
            for full in (True, False):
                data = self.data(q, lang, investigate=full)
                data["analyze"] = not full
                p = assistant.preview(self.report, data)["payload"]
                self.assertEqual(p["responseTask"], "waveDeposits")
                for form in focused.forms(p):
                    _, result = self.reply(
                        data,
                        form,
                        rejected="Deposits pay the daily charges [view-deposits]. {{report.wavedeposits}}",
                    )
                    text = result["answer"].replace("\u202f", ",")
                    self.assertEqual(text.count("100,000 FCFA"), 2)
                    self.assertRegex(
                        text, r"LBP-21 · 1 \[\d+\] (?:transfer|virement) ·"
                    )
                    self.assertRegex(
                        text, r"LBP-22 · 2 \[\d+\] (?:transfers|virements) ·"
                    )
                    self.assertEqual(
                        {t["id"] for t in result["links"] if t["type"] == "pay"},
                        {
                            r["id"]
                            for r in self.report["payments"]
                            if r["kind"] == "deposit"
                        },
                    )
        for suffix in (
            "last week",
            "for active drivers",
            "and compare payments",
            "on the earliest day",
        ):
            p = assistant.preview(
                self.report, self.data("Count Wave deposits by driver " + suffix)
            )["payload"]
            self.assertFalse(focused.forms(p))

    def test_projection_cannot_change_the_outcome_or_become_a_posting(self):
        for amount, expected in (
            (65999, "1 FCFA"),
            (66000, "0 FCFA"),
            (66001, "1 FCFA"),
        ):
            q = self.data(f"What if LBP-11 pays {amount}?")
            p = assistant.preview(self.report, q)["payload"]
            self.assertEqual(p["responseTask"], "paymentProjection")
            for form in focused.forms(p):
                _, result = self.reply(
                    q,
                    form,
                    rejected="I have recorded this payment [LBP-11]. {{report.projection}}",
                )
                self.assertTrue(result["hypothetical"])
                self.assertIn(expected, result["answer"])
                self.assertEqual("in credit" in result["answer"], amount > 66000)
                self.assertFalse(any(t["type"] == "pay" for t in result["links"]))
