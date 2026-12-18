"""Check the read-only link catalog against the supplied close."""

import json
import unittest
from unittest.mock import patch

from app import assistant, briefing, navigation
from app.ledger import close


class NavigationTests(unittest.TestCase):
    def catalog(self, report, driver=""):
        facts, targets = briefing.context(report, driver, "Show the evidence")
        initial = targets.copy()
        navigation.add_navigation(facts, targets, report, driver)
        guide = facts["navigation"]
        self.assertEqual(set(targets) - set(initial), set(guide))
        self.assertTrue(initial.items() <= targets.items())
        return {token: targets[token] for token in guide}

    def test_fleet_views_and_cutoff_day(self):
        links = self.catalog(close())
        for key in (
            "overview",
            "ready",
            "verify",
            "drivers",
            "payments",
            "unassigned",
            "cars",
            "insurance",
            "inbox",
            "unanswered",
            "group",
            "review",
            "reviewed",
            "data",
            "collections",
            "summary",
        ):
            self.assertEqual(links["view-" + key], {"type": "view", "id": key})
        self.assertNotIn("view-later", links)
        self.assertNotIn("day-2027-01-31", links)
        self.assertNotIn("day-2027-02-23", links)
        for date in ("2027-02-01", "2027-02-21", "2027-02-22"):
            self.assertEqual(links["day-" + date], {"type": "day", "id": date})

    def test_account_links_never_add_fleet_filters_or_other_accounts(self):
        links = self.catalog(close(), "LBP-09")
        self.assertEqual(
            links,
            {
                kind + "-LBP-09": {"type": kind, "id": "LBP-09"}
                for kind in ("statement", "history", "trips", "ownership", "chat")
            },
        )

    def test_paused_follow_up_exposes_no_raw_code_or_private_note(self):
        private_code = "office contact"
        account = {
            "balance": 1,
            "followUp": {"status": "waiting", "note": "Call after lunch"},
        }
        report = {"drivers": {private_code: account}}
        facts = {"accounts": [{"code": "D1"}], "collectionsByDay": {}}
        targets = {"D1": {"type": "driver", "id": private_code}}
        navigation.add_navigation(facts, targets, report, "")
        self.assertIn("view-later", targets)
        self.assertEqual(
            targets["followUp-D1"], {"type": "followUp", "id": private_code}
        )
        self.assertNotIn(private_code, json.dumps(facts))
        self.assertNotIn("Call after lunch", json.dumps(facts))

    @patch.object(assistant, "generate")
    def test_model_can_only_suggest_links_for_this_snapshot(self, generate):
        generate.return_value = {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "answer": "Check trips [trips-LBP-09].",
            "links": [
                "day-2027-02-02",
                "trips-LBP-09",
                "view-cash",
                "trips-LBP-09",
                "day-2027-02-25",
                "history-LBP-11",
                "view-reset",
                "cash:LBP-09",
                "notify",
                "backup",
                "jump:payments/0",
                {"type": "view", "id": "reset"},
            ],
        }
        report = close()
        data = {"rev": 0, "lang": "en", "question": "Show my options"}
        self.assertEqual(
            assistant.answer(report, data)["links"],
            [
                {"type": "trips", "id": "LBP-09"},
                {"type": "day", "id": "2027-02-02"},
                {"type": "view", "id": "cash"},
                {"type": "history", "id": "LBP-11"},
            ],
        )
        self.assertEqual(
            assistant.answer(report, dict(data, driver="LBP-09"))["links"],
            [{"type": "trips", "id": "LBP-09"}],
        )

    @patch.object(assistant, "generate")
    def test_fleet_navigation_cannot_be_cited_in_a_driver_question(self, generate):
        generate.return_value = {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "answer": "Open the fleet worklist [view-overview].",
            "links": ["LBP-09"],
        }
        data = {
            "rev": 0,
            "lang": "en",
            "question": "What's overdue?",
            "driver": "LBP-09",
        }
        with self.assertRaises(assistant.Failure) as raised:
            assistant.answer(close(), data)
        self.assertEqual(
            (raised.exception.status, raised.exception.code), (422, "unverified")
        )
        self.assertEqual(generate.call_count, 2)

    @patch.object(assistant, "generate")
    def test_requested_links_supplement_without_renumbering(self, generate):
        generate.return_value = {
            "model": assistant.MODEL,
            "reasoning": assistant.REASONING,
            "answer": "Check [message2] for LBP-18 [LBP-18].",
            "links": ["view-review"],
        }
        data = {
            "rev": 0,
            "lang": "en",
            "question": "Link both the review and the group. Show the Yango trips.",
        }
        result = assistant.answer(close(), data)
        self.assertEqual(result["answer"], "Check [1] for LBP-18 [2].")
        self.assertEqual(
            result["citations"],
            ["message2", "LBP-18", "view-review", "view-group", "trips-LBP-18"],
        )
        generate.assert_called_once()

    def test_requested_links_stay_in_scope_and_never_guess_a_driver(self):
        _, targets = assistant.prepare(
            close(), {"rev": 0, "lang": "fr", "question": "Vérifier"}
        )
        request = "Montrez les courses Yango. Ouvrez le groupe."
        self.assertEqual(
            navigation.requested_views(request, ["LBP-18", "LBP-09"], targets),
            ["view-group"],
        )
        self.assertEqual(
            navigation.requested_views(
                request, ["LBP-18", "view-group", "trips-LBP-18"], targets
            ),
            [],
        )
        self.assertEqual(
            navigation.requested_views(
                "From the group, who reported this? Link the review.", [], targets
            ),
            [],
        )
        account = self.catalog(close(), "LBP-18")
        self.assertEqual(navigation.requested_views(request, [], account), [])
