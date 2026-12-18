"""Measure API usage and verification retries without logging ledger data.

RIVE_LIVE_API=1 python3 tools/assistant_profile.py --analytics balance
RIVE_LIVE_API=1 python3 tools/assistant_profile.py --desk two_records
"""

import argparse
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from app import api_budget, assistant, openai_api


def profile(live, name, desk, *, analytics=False):
    result = {
        "case": name,
        "model": assistant.MODEL,
        "reasoning": assistant.REASONING,
        "attempts": [],
        "lookups": 0,
    }
    answer, invoke, exchange = assistant.answer, openai_api.invoke, openai_api.exchange
    start = time.monotonic()

    def offset():
        return round(1000 * (time.monotonic() - start), 2)

    def measured_call(key, content, timeout, *, count=False):
        row = {"bytes": len(content), "count_only": count, "start_ms": offset()}
        result["attempts"][-1]["requests"].append(row)
        try:
            status, response = exchange(key, content, timeout, count=count)
            row["status"] = status
            usage = response.get("usage")
            tier = response.get("service_tier") or json.loads(content).get(
                "service_tier", "default"
            )
            row["service_tier"] = response.get("service_tier")
            cost = api_budget.cost(usage, tier=tier)
            if cost is not None:
                row.update(
                    input_tokens=usage["input_tokens"],
                    output_tokens=usage["output_tokens"],
                    estimated_usd=cost / api_budget.DOLLAR,
                )
            return status, response
        finally:
            row["exit_ms"] = offset()

    def measured_attempt(payload, instructions, schema, deadline, access=None):
        row = {
            "validation_retry": bool(payload.get("validationFeedback")),
            "input_bytes": len(assistant._encode(payload)),
            "start_ms": offset(),
            "requests": [],
        }
        result["attempts"].append(row)
        try:
            return invoke(payload, instructions, schema, deadline, access)
        finally:
            row["exit_ms"] = offset()

    def measured_answer(*args, **kwargs):
        nonlocal start
        start = time.monotonic()
        try:
            reply = answer(*args, **kwargs)
            result["lookups"] = reply.get("retrieval", {}).get("queries", 0)
            return reply
        except assistant.Failure as exc:
            result["status"] = exc.code
            raise
        finally:
            result["total_ms"] = offset()

    with (
        tempfile.TemporaryDirectory() as home,
        patch.object(live.run, "HOME", Path(home)),
        patch.object(live, "print", lambda *a, **kw: None, create=True),
        patch.object(assistant, "answer", measured_answer),
        patch.object(openai_api, "invoke", measured_attempt),
        patch.object(openai_api, "exchange", measured_call),
    ):
        try:
            if analytics:
                failures, _, _ = live.evaluate(
                    name, assistant.REASONING, threading.BoundedSemaphore(3)
                )
            else:
                failures = live.evaluate(name, desk=desk)
            result.setdefault("status", "failed_checks" if failures else "pass")
        except assistant.Failure as exc:
            result["status"] = exc.code
    return result


def main():
    import analytics_live
    import assistant_live

    parser = argparse.ArgumentParser(description=__doc__)
    types = parser.add_mutually_exclusive_group()
    types.add_argument("--analytics", action="store_true")
    types.add_argument("--desk", action="store_true")
    parser.add_argument("cases", nargs="+")
    args = parser.parse_args()
    suite = analytics_live if args.analytics else assistant_live
    if set(args.cases) - set(suite.CASES):
        parser.error("Unknown case")
    if os.getenv("RIVE_LIVE_API") != "1":
        print(
            "Skipped. Set RIVE_LIVE_API=1 to send fictional data to the paid OpenAI API."
        )
        return 0
    for case in args.cases:
        row = profile(suite, case, args.desk, analytics=args.analytics)
        print(json.dumps(row), flush=True)
        if row["status"] != "pass":
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
