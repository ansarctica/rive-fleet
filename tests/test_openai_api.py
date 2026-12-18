"""Exercise the paid path without contacting any server or reading a real key."""

import io
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

from app import api_budget as budget
from app import assistant
from app import openai_api as api
from tools import ai_cash

KEY = "sk-" + "x" * 40
TASK = {"focusedTask": "test", "question": "FICTIONAL-QUESTION"}
SCHEMA = {"required": ["answer", "links"]}
USAGE = {"input_tokens": 100, "output_tokens": 12}


def message(reply=None):
    return {
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [
            {
                "type": "output_text",
                "text": json.dumps(
                    {"answer": "test", "links": []} if reply is None else reply
                ),
            }
        ],
    }


def success(*items, **overrides):
    return 200, {
        "status": "completed",
        "model": "gpt-6-luna-2026-12-01",
        "reasoning": {"effort": "high"},
        "service_tier": "fast",
        "usage": USAGE,
        "output": list(items) or [message()],
        **overrides,
    }


def ask(payload=TASK, access=None):
    return api.invoke(payload, "Read only", SCHEMA, time.monotonic() + 30, access)


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for part in (
            patch.object(budget, "PRIVATE", self.root),
            patch.dict(
                os.environ,
                {
                    "OPENAI_API_KEY": KEY,
                    "RIVE_API_BUDGET_USD": "4.50",
                    "RIVE_OPENAI_KEY_FILE": "",
                },
            ),
            patch.object(api.http.client, "HTTPSConnection"),
        ):
            self.https = part.start()
            self.addCleanup(part.stop)

    def test_absolute_private_file_and_rtf_require_one_valid_key(self):
        os.environ.pop("OPENAI_API_KEY")
        pointer = self.root / "key-path"
        source = self.root / "test.rtf"
        pointer.write_text(str(source) + "\n")
        for text in ("", KEY + " " + KEY, r"{\rtf1 " + KEY + " " + KEY + "}"):
            source.write_text(text)
            with self.assertRaisesRegex(api.Failure, "^api_key$"):
                ask()
        for text in (KEY + "\n", r"{\rtf1\ansi " + KEY + "}"):
            source.write_text(text)
            self.assertEqual(api.api_key(), KEY)
        os.environ["RIVE_OPENAI_KEY_FILE"] = "test.rtf"
        with self.assertRaisesRegex(api.Failure, "^api_key$"):
            api.api_key()
        self.https.assert_not_called()

    def test_fixed_transport_header_schema_and_no_sensitive_logs(self):
        client = self.https.return_value
        response = client.getresponse.return_value
        response.status, data = success()
        response.read.return_value = json.dumps(data).encode()
        result = ask()
        self.https.assert_called_once()
        self.assertEqual(self.https.call_args.args, ("api.openai.com",))
        self.assertTrue(0 < self.https.call_args.kwargs["timeout"] <= 30)
        method, path, content = client.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/responses"))
        self.assertEqual(
            client.request.call_args.kwargs["headers"]["Authorization"], "Bearer " + KEY
        )
        self.assertNotIn(KEY.encode(), content)
        body = json.loads(content)
        self.assertEqual(body["model"], "gpt-6-luna")
        self.assertEqual(body["reasoning"], {"effort": "high"})
        self.assertFalse(body["store"])
        self.assertEqual(body["service_tier"], "fast")
        self.assertEqual(body["max_output_tokens"], 1024)
        self.assertTrue(body["text"]["format"]["strict"])
        self.assertNotIn("tools", body)
        self.assertEqual(result["answer"], "test")
        client.close.assert_called_once()
        self.assertEqual(budget.update(0), 32000)
        for file in self.root.iterdir():
            self.assertNotIn(KEY.encode(), file.read_bytes())
            self.assertNotIn(b"FICTIONAL-QUESTION", file.read_bytes())

    def test_redirect_is_never_followed_and_transport_closes(self):
        conn = self.https.return_value
        conn.getresponse.return_value.status = 307
        conn.getresponse.return_value.read.return_value = b"{}"
        with self.assertRaisesRegex(api.Failure, "^unavailable$"):
            ask()
        self.https.assert_called_once()
        conn.request.assert_called_once()
        conn.close.assert_called_once()

    def test_timeout_keeps_reservation_and_has_no_retry(self):
        conn = self.https.return_value
        conn.getresponse.side_effect = TimeoutError("private diagnostics")
        with self.assertRaisesRegex(api.Failure, "^timeout$"):
            ask()
        self.assertGreater(budget.update(0), 16000)
        conn.request.assert_called_once()
        conn.close.assert_called_once()

    def test_refusal_malformed_or_unexpected_runtime_never_produce_a_reply(self):
        refusal = message()
        refusal["content"] = [{"type": "refusal", "refusal": "do not display"}]
        for response, error in (
            (success(refusal), "unverified"),
            (
                success(message({"answer": "a", "links": [], "op": "pay"})),
                "unavailable",
            ),
            (success(status="incomplete"), "incomplete"),
            (success(model="gpt-6.2-sol"), "runtime"),
            (success(reasoning={"effort": "medium"}), "runtime"),
            (success({"type": "web_search_call"}), "runtime"),
        ):
            with (
                self.subTest(error=error),
                patch.object(api, "exchange", return_value=response) as send,
            ):
                with self.assertRaisesRegex(api.Failure, "^" + error + "$"):
                    ask()
                send.assert_called_once()
        self.assertEqual(budget.update(0), 6 * budget.cost(USAGE, tier="fast"))

    def test_rejected_request_releases_reserved_funds(self):
        with (
            patch.object(
                api,
                "exchange",
                return_value=(429, {"error": {"code": "insufficient_quota"}}),
            ),
            self.assertRaisesRegex(api.Failure, "^capacity$"),
        ):
            ask()
        self.assertEqual(budget.update(0), 0)

    def test_only_approved_tool_and_ephemeral_encrypted_context(self):
        access = Mock()
        access.query.return_value = '{"results":[{"code":"LBP-09"}]}'
        reasoning = {"type": "reasoning", "encrypted_content": "temporary"}
        call = {
            "type": "function_call",
            "name": "read_ledger",
            "call_id": "c",
            "arguments": '{"requests":[{"section":"accounts"}]}',
        }
        with patch.object(
            api, "exchange", side_effect=[success(reasoning, call), success()]
        ) as send:
            result = ask({"onDemand": True}, access)
        first, second = [json.loads(c.args[1]) for c in send.call_args_list]
        self.assertEqual([a["name"] for a in first["tools"]], ["read_ledger"])
        self.assertFalse(first["parallel_tool_calls"])
        self.assertEqual(first["include"], ["reasoning.encrypted_content"])
        self.assertEqual(len(first["input"]), 1)
        self.assertEqual(second["input"][1:3], [reasoning, call])
        self.assertEqual(
            second["input"][-1],
            {
                "type": "function_call_output",
                "call_id": "c",
                "output": access.query.return_value,
            },
        )
        access.query.assert_called_once_with(call["arguments"])
        self.assertNotIn("temporary", str(result))
        for calls in ([dict(call, name="pay")], [call, call]):
            with (
                patch.object(api, "exchange", return_value=success(*calls)),
                self.assertRaisesRegex(api.Failure, "^runtime$"),
            ):
                ask({"onDemand": True}, access)
        access.query.assert_called_once()

    def test_no_tools_on_closed_decisions_or_above_three_rounds(self):
        access = Mock()
        access.query.return_value = "{}"
        call = {
            "type": "function_call",
            "name": "read_ledger",
            "call_id": "c",
            "arguments": "{}",
        }
        with patch.object(api, "exchange", return_value=success(call)) as send:
            with self.assertRaisesRegex(api.Failure, "^runtime$"):
                ask({"responseTask": "choice"}, access)
            access.query.assert_not_called()
            send.reset_mock()
            with self.assertRaisesRegex(api.Failure, "^runtime$"):
                ask({"onDemand": True}, access)
            self.assertEqual(send.call_count, 4)
            self.assertEqual(access.query.call_count, 3)
            self.assertEqual(json.loads(send.call_args.args[1])["tool_choice"], "none")

    def test_cash_extraction_uses_same_model_without_ledger_access(self):
        with (
            patch.object(
                api,
                "exchange",
                return_value=success(message({"receipts": []}), service_tier="default"),
            ) as send,
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(ai_cash.suggestions(), [])
            body = json.loads(send.call_args.args[1])
            self.assertNotIn("tools", body)
            self.assertEqual(body["model"], "gpt-6-luna")
            self.assertEqual(body["service_tier"], "default")

    def test_fast_reservation_and_provider_downgrade(self):
        for tier, charge in (("default", 16000), ("priority", 32000), (None, 32000)):

            def send(key, body, timeout):
                self.assertEqual(json.loads(body)["service_tier"], "fast")
                self.assertEqual(
                    budget.update(0) - before,
                    budget.estimate(len(body), 1024, tier="fast"),
                )
                return success(service_tier=tier)

            before = budget.update(0)
            with (
                patch.object(api, "exchange", side_effect=send),
                budget.question() as meter,
            ):
                ask()
                self.assertEqual(meter.spent, charge)
                self.assertEqual(budget.update(0) - before, charge)
                self.assertEqual(meter.tiers == {"fast"}, tier == "priority")

    def test_oversize_fast_reservation_chooses_standard_before_send(self):
        # A fresh question fits Fast above the old 5-cent ceiling. A later
        # call with only 5 cents left must still choose Standard before sending.
        for prior, tier in ((0, "fast"), (50_000_000, "default")):
            with (
                self.subTest(tier=tier),
                budget.question() as meter,
                patch.object(
                    api, "exchange", return_value=success(service_tier=tier)
                ) as send,
            ):
                meter.spent = prior
                ask({"question": "X" * 210000})
                send.assert_called_once()
                self.assertEqual(json.loads(send.call_args.args[1])["service_tier"], tier)
                self.assertEqual(meter.spent, prior + budget.cost(USAGE, tier=tier))

    def test_price_includes_cache_reads_writes_and_output_once(self):
        self.assertEqual(
            budget.cost(
                {
                    **USAGE,
                    "input_tokens_details": {
                        "cached_tokens": 30,
                        "cache_write_tokens": 20,
                        "cache_write_tokens_details": {"ttl_12h_tokens": 4},
                    },
                    "output_tokens_details": {"reasoning_tokens": 9},
                }
            ),
            50 * 100 + 30 * 10 + 16 * 125 + 4 * 250 + 12 * 500,
        )
        self.assertEqual(
            budget.cost(dict(USAGE, input_tokens=272001)), 272001 * 200 + 12 * 750
        )
        for usage in (
            None,
            {},
            dict(USAGE, output_tokens=-1),
            dict(USAGE, input_tokens=True),
            dict(USAGE, input_tokens_details={"cached_tokens": 101}),
        ):
            self.assertIsNone(budget.cost(usage))

    def test_ambiguous_usage_is_charged_conservatively(self):
        with patch.object(api, "exchange", return_value=success(usage=None)):
            ask()
        self.assertGreater(budget.update(0), budget.cost(USAGE))

    def test_limit_across_concurrent_meters(self):
        os.environ["RIVE_API_BUDGET_USD"] = "0.0011"

        def independent(_):
            try:
                return budget.Meter().reserve(100, 1024)
            except budget.Failure as err:
                self.assertEqual(err.code, "budget")
                return 0

        with ThreadPoolExecutor(5) as pool:
            charges = list(pool.map(independent, range(5)))
        self.assertEqual(sum(bool(x) for x in charges), 1)
        self.assertEqual(sum(charges), budget.update(0))
        self.assertLessEqual(budget.update(0), budget.limit())

    def test_paid_calls_stop_on_bad_zero_or_exhausted_local_allowance(self):
        for amount in ("0", "NaN", "-1", "nothing", "0.000001"):
            os.environ["RIVE_API_BUDGET_USD"] = amount
            with self.assertRaisesRegex(api.Failure, "^budget$"):
                ask()
        self.https.assert_not_called()

    def test_question_shares_one_meter_across_retries(self):
        with (
            budget.question() as meter,
            patch.object(api, "exchange", return_value=success()) as send,
        ):
            for _ in range(6):
                ask()
            self.assertEqual(meter.calls, 6)
            with self.assertRaisesRegex(api.Failure, "^question_budget$"):
                ask({"long": "X" * 275000})
            self.assertEqual(send.call_count, 6)
        with budget.question() as fresh:
            self.assertEqual(fresh.calls, 0)
            self.assertEqual(budget.PER_QUESTION, 100_000_000)
            fresh.reserve(240000, 4096, tier="fast")
            with self.assertRaisesRegex(api.Failure, "^question_budget$"):
                fresh.reserve(240000, 4096, tier="fast")

    def test_big_context_is_counted_before_generation(self):
        with patch.object(
            api, "exchange", side_effect=[(200, {"input_tokens": 91000}), success()]
        ) as send:
            ask({"question": "X" * 295000})
        count, generate = send.call_args_list
        self.assertTrue(count.kwargs["count"])
        self.assertEqual(
            set(json.loads(count.args[1])), {"model", "instructions", "input"}
        )
        self.assertNotIn("count", generate.kwargs)
        self.assertEqual(budget.update(0), budget.cost(USAGE, tier="fast"))
        with patch.object(
            api, "exchange", return_value=(200, {"input_tokens": 410000})
        ) as send:
            with self.assertRaisesRegex(api.Failure, "^question_budget$"):
                ask({"question": "X" * 420000})
            send.assert_called_once()

    def test_callers_cannot_override_settings(self):
        for settings in (
            {"model": "gpt-6.2-sol"},
            {"reasoning": "max"},
            {"reasoning": None},
        ):
            with self.assertRaisesRegex(api.Failure, "^invalid$"):
                assistant.structured_reply(TASK, "test", SCHEMA, **settings)
        self.https.assert_not_called()
