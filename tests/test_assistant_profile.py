"""Exercise real API profiling and verification with an offline transport."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import analytics_live
import assistant_live

from app import api_budget, assistant, openai_api
from tools import assistant_profile


def fake_transport(key, content, timeout, *, count=False):
    request = json.loads(content)
    inputs = request["input"]
    prompt = json.loads(inputs[0]["content"])
    if "tools" in request and len(inputs) == 1:
        item = {
            "type": "function_call",
            "name": "read_ledger",
            "call_id": "internal",
            "arguments": json.dumps(
                {"requests": [{"section": "accounts", "limit": 1}]}
            ),
        }
    else:
        if "validationFeedback" not in prompt:
            reply = "PRIVATE-REJECTED 999 FCFA [LBP-09]"
        elif prompt["language"] == "fr":
            reply = "Quels chauffeurs désignez-vous ? [view-drivers]"
        else:
            reply = "LBP-09 owes {{LBP-09.balance}} FCFA."
        item = {
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [
                {
                    "type": "output_text",
                    "text": json.dumps({"answer": reply, "links": []}),
                }
            ],
        }
    return 200, {
        "status": "completed",
        "model": assistant.MODEL,
        "service_tier": request["service_tier"],
        "output": [item],
        "usage": {"input_tokens": 314, "output_tokens": 100},
    }


class AssistantProfilerTests(unittest.TestCase):
    def test_records_verified_and_rejected_attempts_without_private_content(self):
        for suite, case, analytics in (
            (analytics_live, "balance", True),
            (assistant_live, "unclear", False),
        ):
            with (
                self.subTest(case=case),
                tempfile.TemporaryDirectory() as tmp,
                patch.object(api_budget, "PRIVATE", Path(tmp)),
                patch.dict(os.environ, {"RIVE_API_BUDGET_USD": "0.05"}),
                patch.object(openai_api, "api_key", return_value="PRIVATE-KEY"),
                patch.object(openai_api, "exchange", side_effect=fake_transport),
                redirect_stdout(io.StringIO()) as console,
            ):
                row = assistant_profile.profile(suite, case, True, analytics=analytics)
                self.assertEqual(row["status"], "pass")
                self.assertEqual(row["model"], assistant.MODEL)
                self.assertEqual(row["reasoning"], assistant.REASONING)
                first, retry = row["attempts"]
                self.assertFalse(first["validation_retry"])
                self.assertTrue(retry["validation_retry"])
                self.assertLess(first["input_bytes"], retry["input_bytes"])
                self.assertLessEqual(first["exit_ms"], retry["start_ms"])
                self.assertLessEqual(retry["exit_ms"], row["total_ms"])
                for attempt in row["attempts"]:
                    self.assertEqual(len(attempt["requests"]), 1 if analytics else 2)
                    for req in attempt["requests"]:
                        self.assertLessEqual(req["start_ms"], req["exit_ms"])
                        self.assertEqual(req["service_tier"], "fast")
                        self.assertEqual(req["estimated_usd"], 0.0001628)
                self.assertEqual(row["lookups"], 0 if analytics else 2)
                self.assertFalse(console.getvalue())
                log = json.dumps(row)
                self.assertNotIn(suite.CASES[case].question, log)
                self.assertNotRegex(log, r"PRIVATE|LBP-|FCFA|/snapshot")
