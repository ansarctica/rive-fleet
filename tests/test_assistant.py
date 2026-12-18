"""Run without a network, API key or access to a real operator workspace."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from app import api_budget, assistant, openai_api

QUESTION = {"question": "What should I check?", "rev": 0, "lang": "en"}
DRAFT = {"answer": "Check LBP-09 [LBP-09].", "links": ["LBP-09", "draft-LBP-09"]}
RUNTIME = {"model": assistant.MODEL, "reasoning": assistant.REASONING}
REPLY = dict(DRAFT, **RUNTIME)


class AssistantTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        storage = patch.object(run, "HOME", Path(home.name))
        storage.start()
        self.addCleanup(storage.stop)
        budget = tempfile.TemporaryDirectory()
        self.addCleanup(budget.cleanup)
        meter = patch.object(api_budget, "PRIVATE", Path(budget.name))
        meter.start()
        self.addCleanup(meter.stop)

    def assert_slots_free(self):
        for _ in range(3):
            self.assertTrue(run.ASK.acquire(blocking=False))
        for _ in range(3):
            run.ASK.release()

    def post(self, data, path="/assistant", **headers):
        """Exercise the real POST path with an in-memory HTTP body."""
        handler = object.__new__(run.Handler)
        host = f"127.0.0.1:{run.PORT}"
        body = json.dumps(data).encode()
        handler.headers = {
            "Host": host,
            "X-Rive-Desk": "1",
            "Origin": f"http://{host}",
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
            **headers,
        }
        handler.path = path
        handler.rfile = io.BytesIO(body)
        responses = []
        handler.respond = lambda body, status=200: responses.append((status, body))
        handler.do_POST()
        self.assertEqual(len(responses), 1)
        return responses[0]

    def test_only_coded_facts_no_names_phones_notes_or_raw_receipt_ids(self):
        report = run.view("/api")
        facts, targets = assistant.context(report, "", QUESTION["question"])
        encoded = json.dumps(facts, ensure_ascii=False)
        for d in report["drivers"].values():
            self.assertNotIn(d["name"], encoded)
        for value in ("0714248945", "KOFFI", "Caisse Bureau", "T_DPBC2ZTDETKJLT"):
            self.assertNotIn(value, encoded)
        self.assertEqual(facts["fleet"]["owed"], 321000)
        self.assertEqual(facts["fleet"]["readyAmount"], 220000)
        self.assertEqual(facts["fleet"]["ready"], 7)
        self.assertEqual(facts["unresolvedIncoming"], 11000)
        self.assertNotIn("draft-LBP-07", targets)
        self.assertIn({"type": "pay", "id": "T_DPBC2ZTDETKJLT"}, targets.values())
        rows = {r["code"]: r for r in facts["accounts"]}
        self.assertTrue(rows["LBP-05"]["hold"])
        self.assertTrue(rows["LBP-18"]["hold"])
        self.assertFalse(rows["LBP-11"]["hold"])

    def test_refund_does_not_expose_original_wave_receipt_id(self):
        report = run.view("/api")
        refund = next(p for p in report["payments"] if p["kind"] == "refund")
        facts, _ = assistant.context(report, refund["driver"], "Explain this refund")
        row = next(p for p in facts["receipts"] if p["kind"] == "refund")
        self.assertEqual(row["amount"], -14000)
        self.assertEqual(row["covers"], [])
        self.assertNotIn(refund["original"], json.dumps(facts))
        self.assertTrue(any(p["covers"] for p in facts["receipts"]))

    @patch.object(assistant, "generate", return_value=REPLY)
    def test_preview_is_local_and_matches_the_eventual_question(self, generate):
        path = "/assistant/preview"
        message = next(
            m for m in run.view("/api")["messages"] if m["case"] == "claim05"
        )
        request = dict(QUESTION, messages=[message["id"]])
        status, preview = self.post(request, path)
        self.assertEqual(status, 200)
        self.assertEqual(assistant.MODEL, "gpt-6-luna")
        self.assertEqual(preview["profile"]["model"], assistant.MODEL)
        self.assertEqual(preview["profile"]["reasoning"], "high")
        self.assertEqual(preview["profile"]["serviceTier"], "fast")
        self.assertFalse(
            {"fallbacks", "models", "efforts"}.intersection(preview["profile"])
        )
        self.assertEqual(
            preview["instructions"], assistant._instructions(preview["payload"])
        )
        facts = preview["payload"]["close"]
        source = facts["whatsapp"][0]["ref"]
        self.assertIn("{{" + source + ".quoted.0}}", preview["instructions"])
        self.assertNotIn(message["text"], preview["instructions"])
        self.assertEqual(len(facts["accounts"]), 22)
        self.assertEqual(len(facts["receipts"]), 336)
        self.assertEqual([m["text"] for m in facts["whatsapp"]], [message["text"]])
        self.assertNotIn("claim05", json.dumps(preview))
        self.assertEqual(self.post(dict(request, driver="LBP-05"), path)[0], 400)
        self.assertEqual(self.post(dict(request, rev=1), path)[0], 409)
        self.assertEqual(
            self.post(request, path, Authorization="Bearer driver")[0], 401
        )
        self.assertEqual(self.post(request, path, **{"X-Rive-Desk": "0"})[0], 401)
        generate.assert_not_called()
        self.assertFalse(list(run.HOME.iterdir()))
        self.assertEqual(self.post(request)[0], 200)
        generate.assert_called_once_with(
            preview["payload"],
            preview["links"],
            model=assistant.MODEL,
            reasoning="high",
        )

    @patch.object(assistant, "generate")
    def test_account_scope_and_a_closed_set_of_navigation_actions(self, generate):
        generate.return_value = {
            **RUNTIME,
            "answer": "Vérifiez le reçu [case1].",
            "links": [
                "case1",
                "LBP-05",
                "case1",
                "draft-LBP-05",
                "reset",
                "LBP-09",
                {},
            ],
        }
        reply = self.post(dict(QUESTION, driver="LBP-05", lang="fr"))
        payload, tokens = generate.call_args.args
        self.assertEqual(payload["language"], "fr")
        self.assertEqual(len(payload["close"]["accounts"]), 1)
        self.assertNotIn("LBP-09", tokens)
        self.assertEqual(
            reply,
            (
                200,
                dict(
                    rev=0,
                    answer="Vérifiez le reçu [1].",
                    citations=["case1", "LBP-05", "draft-LBP-05"],
                    **RUNTIME,
                    links=[
                        {"type": "issue", "id": "claim05"},
                        {"type": "driver", "id": "LBP-05"},
                        {"type": "draft", "id": "LBP-05"},
                    ],
                ),
            ),
        )
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(assistant, "generate", return_value=REPLY)
    def test_scheduled_followup_updates_context_and_suppresses_draft(self, generate):
        run.update(
            {
                "op": "followUp",
                "rev": 0,
                "driver": "LBP-09",
                "date": "2027-02-23",
                "note": "Private instructions",
            },
            False,
        )
        status, result = self.post(dict(QUESTION, rev=1))
        payload, tokens = generate.call_args.args
        self.assertEqual(status, 200)
        self.assertEqual(result["links"], [{"type": "driver", "id": "LBP-09"}])
        self.assertNotIn("draft-LBP-09", tokens)
        self.assertNotIn("Private instructions", json.dumps(payload))
        self.assertEqual(payload["close"]["fleet"]["ready"], 6)
        self.assertEqual(payload["close"]["accounts"][0]["deferUntil"], "2027-02-23")

    @patch.object(assistant, "generate")
    def test_reject_origin_bad_shape_and_stale_revision_before_api(self, generate):
        self.assertEqual(self.post(QUESTION, **{"X-Rive-Desk": "0"})[0], 401)
        self.assertEqual(self.post(QUESTION, Authorization="Bearer driver")[0], 401)
        for headers in [
            {"Origin": "https://example.org"},
            {"Host": "example.org", "Origin": "http://example.org"},
            {"Content-Type": "text/plain"},
        ]:
            self.assertEqual(self.post(QUESTION, **headers)[0], 400)
        for change in [
            {"driver": "LBP-99"},
            {"question": "  "},
            {"question": "a" * (assistant.MAX_QUESTION + 1)},
            {"lang": "x"},
            {"rev": False},
            {"rev": "0"},
            {"op": "reset"},
            {"driver": {}},
            {"balance": 0},
            {"question": None},
            {"model": "gpt-5.6-luna"},
            {"model": "gpt-6.2-sol"},
            {"reasoning": "max"},
            {"reasoning": "medium"},
            {"reasoning": "low"},
            {"reasoning": "auto"},
            {"reasoning": ["max"]},
            {"model": "gpt-6.1-terra"},
            {"citations": ["reset"]},
            {"links": ["view-reset"]},
        ]:
            self.assertEqual(self.post(QUESTION | change)[0], 400)
        self.assertEqual(self.post(dict(QUESTION, rev=1))[0], 409)
        self.assertEqual(self.post(dict(QUESTION, question="a" * 262145))[0], 413)
        generate.assert_not_called()

    @patch.object(assistant, "generate")
    def test_other_requests_continue_and_outdated_replies_are_discarded(self, generate):
        def during_question(payload, tokens, **settings):
            if generate.call_count == 1:
                second = dict(QUESTION, question="Another investigation")
                status, result = self.post(second)
                self.assertEqual(
                    (status, result["model"], result["reasoning"]),
                    (200, assistant.MODEL, "high"),
                )
                run.update(
                    {"op": "note", "rev": 0, "key": "claim05", "note": "Checking"},
                    False,
                )
                return REPLY
            if generate.call_count == 2:
                status, result = self.post(dict(QUESTION, question="Third task"))
                self.assertEqual(status, 200)
                return dict(REPLY, **settings)
            self.assertEqual(
                self.post(dict(QUESTION, question="Fourth task")),
                (429, {"error": "busy"}),
            )
            balance = dict(QUESTION, question="How much does LBP-09 owe?")
            status, local = self.post(balance)
            self.assertEqual((status, local["route"]), (200, "ledger"))
            self.assertEqual(local["links"], [{"type": "driver", "id": "LBP-09"}])
            self.assertEqual(self.post(QUESTION, "/assistant/preview")[0], 200)
            self.assertEqual(self.post(dict(balance, investigate=True))[0], 429)
            self.assertFalse(run.ASK.acquire(blocking=False))
            return dict(REPLY, **settings)

        generate.side_effect = during_question
        self.assertEqual(self.post(QUESTION), (409, {"error": "stale"}))
        self.assertEqual(run.load(False)["rev"], 1)
        self.assert_slots_free()

    @patch.object(assistant, "generate")
    def test_no_leaks_or_mutations_after_failures(self, generate):
        for bad in [
            OSError("Local path /private/secret"),
            ValueError(),
            None,
            [],
            dict(REPLY, answer="Visit https://example.org [LBP-09]."),
            dict(REPLY, answer="Contact LBP-99 [LBP-09]."),
            dict(REPLY, links={}),
            dict(REPLY, op="reset"),
        ]:
            with self.subTest(bad=bad):
                generate.reset_mock()
                generate.side_effect = [bad]
                self.assertEqual(self.post(QUESTION), (503, {"error": "unavailable"}))
                generate.assert_called_once()
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(openai_api, "api_key", return_value="secret")
    @patch.object(openai_api, "exchange")
    def test_provider_failure_releases_slots_and_never_echoes_private_diagnostics(
        self, send, key
    ):
        for status, cause, public, code in (
            (401, "invalid_api_key", 503, "api_key"),
            (429, "insufficient_quota", 429, "capacity"),
            (429, "rate_limit_exceeded", 429, "rate_limit"),
            (404, "model_not_found", 503, "model"),
            (400, "context_length_exceeded", 413, "too_large"),
            (500, "broken", 503, "unavailable"),
            (307, "redirect", 503, "unavailable"),
        ):
            with self.subTest(status=status, cause=cause):
                send.reset_mock()
                send.return_value = (
                    status,
                    {"error": {"message": "secret /private", "code": cause}},
                )
                self.assertEqual(self.post(QUESTION), (public, {"error": code}))
                send.assert_called_once()
                self.assert_slots_free()
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(openai_api, "api_key", return_value="secret")
    @patch.object(openai_api, "exchange", side_effect=assistant.Failure("timeout", 504))
    def test_timeout_never_auto_repeats_a_possibly_billed_request(self, send, key):
        self.assertEqual(self.post(QUESTION), (504, {"error": "timeout"}))
        send.assert_called_once()
        self.assert_slots_free()

    @patch.object(assistant, "generate")
    def test_full_source_text_one_request_and_scoped_private_chat(self, generate):
        for rev, code in enumerate(["LBP-01", "LBP-09"]):
            run.update(
                {
                    "op": "whatsapp",
                    "rev": rev,
                    "driver": code,
                    "channel": "direct",
                    "kind": "office",
                    "text": "PRIVATE " + code,
                },
                False,
            )
        run.update(
            {"op": "note", "rev": 2, "key": "claim05", "note": "SENSITIVE NOTE"}, False
        )
        data = dict(QUESTION, rev=3)
        url = "/assistant/preview"
        all_text = self.post(dict(data, includeText=True), url)[1]["payload"]["close"]
        self.assertEqual(len(all_text["whatsapp"]), 29)
        self.assertIn("SENSITIVE NOTE", json.dumps(all_text["sourceText"]))
        self.assertEqual(len(all_text["sourceText"]["auditLog"]), 3)
        user = self.post(dict(data, includeText=True, driver="LBP-09"), url)[1][
            "payload"
        ]["close"]
        self.assertEqual([m["text"] for m in user["whatsapp"]], ["PRIVATE LBP-09"])
        for other in [
            "PRIVATE LBP-01",
            "SENSITIVE NOTE",
            "auditLog",
            "Ouattara",
            "Caisse Bureau",
        ]:
            self.assertNotIn(other, json.dumps(user))
        default = self.post(data, url)[1]["payload"]["close"]
        self.assertNotIn("PRIVATE", json.dumps(default))
        self.assertNotIn("SENSITIVE NOTE", json.dumps(default))
        self.assertNotIn("sourceText", default)
        self.assertNotIn("whatsapp", default)
        self.assertEqual(len(default["messageIndex"]), 29)
        self.assertFalse(default["privateInbox"]["LBP-09"]["needsReply"])
        generate.assert_not_called()

    def test_local_name_phone_and_reference_matching_does_not_send_identifiers(self):
        report = run.view("/api")
        data = dict(
            QUESTION,
            question="Check +225 01 81 09 09 58 & T_CRE6V6FWZLUZ6W",
            history=[{"question": "Koffi Arsène?", "answer": "LBP-09."}],
        )
        payload, links = assistant.prepare(report, data)
        self.assertEqual(payload["history"][0]["question"], "LBP-09?")
        facts = payload["close"]
        ref = facts["focusReceipts"][0]
        self.assertEqual(payload["question"], "Check LBP-09 & " + ref)
        self.assertEqual(links[ref]["id"], "T_CRE6V6FWZLUZ6W")
        receipt = next(p for p in facts["receipts"] if p["ref"] == ref)
        self.assertEqual(receipt["registered"], "LBP-13")
        self.assertEqual(receipt["memoCodes"], ["LBP-03"])
        self.assertNotIn("T_CRE6V6FWZLUZ6W", json.dumps(payload))

    @patch.object(assistant, "generate")
    def test_citations_only_resolve_to_available_records(self, generate):
        generate.return_value = {
            **RUNTIME,
            "answer": "Check [case1] and [LBP-05].",
            "links": ["reset", "LBP-05", "LBP-05", "case1", "view-overview"],
        }
        status, result = self.post(dict(QUESTION, driver="LBP-05"))
        self.assertEqual(status, 200)
        self.assertEqual(result["answer"], "Check [1] and [2].")
        self.assertEqual(result["citations"], ["case1", "LBP-05"])
        self.assertEqual(
            result["links"],
            [{"type": "issue", "id": "claim05"}, {"type": "driver", "id": "LBP-05"}],
        )
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(assistant, "generate")
    def test_unverified_claims_get_one_retry_and_no_partial_answer(self, generate):
        for text in (
            "No sources attached.",
            "Check [LBP-09].\n\nThis second paragraph has no source.",
            "Check [LBP-09] and [reset].",
            "Check [case99999].",
            "See [1].",
            "LBP-09 owes 999 FCFA [LBP-09].",
            "LBP-09 owes {{LBP-09.notAField}} FCFA.",
        ):
            with self.subTest(text=text):
                generate.reset_mock()
                generate.return_value = dict(REPLY, answer=text)
                self.assertEqual(self.post(QUESTION), (422, {"error": "unverified"}))
                self.assertEqual(generate.call_count, 2)
                self.assert_slots_free()
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(assistant, "generate")
    def test_only_the_corrected_second_answer_reaches_the_browser(self, generate):
        generate.side_effect = [
            dict(REPLY, answer="Unverified claim."),
            dict(REPLY, answer="LBP-09 owes {{LBP-09.balance}} FCFA."),
        ]
        status, result = self.post(QUESTION)
        self.assertEqual(status, 200)
        self.assertEqual(generate.call_count, 2)
        self.assertNotIn("Unverified", result["answer"])
        self.assertIn("85,000", result["answer"])
        self.assertIn("[1]", result["answer"])
        self.assertEqual(result["links"][0], {"type": "driver", "id": "LBP-09"})
        self.assertFalse(list(run.HOME.iterdir()))

    @patch.object(assistant, "generate")
    def test_new_inputs_and_oversize_requests_fail_before_calling_model(self, generate):
        turn = {"question": "why", "answer": "The receipt"}
        for bad in [
            {"includeText": 1},
            {"includeText": "false"},
            {"includeText": True, "messages": ["a" * 24]},
            {"history": None},
            {"history": [turn] * 5},
            {"history": [dict(turn, links=[])]},
            {"history": [{"question": "?", "answer": ""}]},
            {"screen": "reset"},
            {"question": "\ud800"},
        ]:
            self.assertEqual(self.post(QUESTION | bad)[0], 400)
        with patch.object(assistant, "MAX_INPUT_BYTES", 100):
            for url in ["/assistant", "/assistant/preview"]:
                self.assertEqual(
                    self.post(QUESTION, url), (413, {"error": "too_large"})
                )
        self.assert_slots_free()
        generate.assert_not_called()

    @patch.object(assistant, "generate")
    def test_partial_day_reference_matches_the_service_date_in_both_scopes(
        self, generate
    ):
        token = "charge-LBP-09-2027-02-02"
        generate.return_value = dict(RUNTIME, answer="See [" + token + "].", links=[])
        for driver in ("", "LBP-09"):
            status, reply = self.post(dict(QUESTION, driver=driver))
            self.assertEqual(status, 200)
            self.assertEqual(reply["answer"], "See [1].")
            self.assertEqual(
                reply["links"], [{"type": "charge", "id": "LBP-09|2027-02-02"}]
            )
            close = generate.call_args.args[0]["close"]
            row = next(r for r in close["accounts"] if r["code"] == "LBP-09")
            self.assertEqual(row["partlyFunded"], [token])
            funded = [p for p in close["receipts"] if token in p.get("chargeRefs", [])]
            self.assertEqual(len(funded), 1)
            self.assertIn(["2027-02-02", 3000], funded[0]["covers"])
