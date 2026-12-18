"""Rive's server-only Responses API adapter. No SDK, browser key or CLI session."""

import http.client
import json
import os
import re
import time
from pathlib import Path

from . import api_budget, ledger_queries
from .api_budget import Failure

MODEL = "gpt-6-luna"
REASONING = "medium"
SERVICE_TIER = "fast"
TIMEOUT = 90
HOST = "api.openai.com"
MAX_RESPONSE = 2_000_000
MAX_TOOL_ROUNDS = 3
MAX_OUTPUT = 4096
_KEY = re.compile(r"sk-[a-zA-Z0-9_-]{30,400}")


def api_key():
    """Read an explicitly configured credential, never search user directories."""
    value = os.getenv("OPENAI_API_KEY")
    if not value and not os.getenv("RIVE_OPENAI_KEY_FILE"):
        value = api_budget.setting("OPENAI_API_KEY")
    if not value:
        try:
            configured = os.getenv("RIVE_OPENAI_KEY_FILE")
            if not configured:
                configured = (
                    (api_budget.PRIVATE / "key-path")
                    .read_text(encoding="utf-8")
                    .strip()
                )
            path = Path(configured).expanduser()
            if (
                not path.is_absolute()
                or not path.is_file()
                or path.stat().st_size > 16384
            ):
                raise ValueError
            value = path.read_text(encoding="utf-8").strip()
            if value.startswith(r"{\rtf"):
                (value,) = _KEY.findall(value)
        except (OSError, ValueError, RuntimeError):
            raise Failure("api_key", 503) from None
    if not _KEY.fullmatch(value.strip()):
        raise Failure("api_key", 503)
    return value.strip()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Access:
    """Permit only the same bounded, coded ledger that the local preview showed."""

    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.metrics = {"batches": 0, "queries": 0, "sections": []}
        self.sums = {}
        self.ledger = None

    def start(self):
        # A second draft must earn its own sum bindings.
        self.sums.clear()
        self.remaining = 100_000
        self.ledger = ledger_queries.Ledger(json.loads(self.snapshot), self.register)

    def register(self, name, fields):
        if len(fields) > self.remaining:
            return None
        self.remaining -= len(fields)
        key = f"total{len(self.sums) + 1}.{name}"
        self.sums[key] = "sum:" + ",".join(fields)
        return "{{" + key + "}}"

    def query(self, arguments):
        if not isinstance(arguments, str) or len(arguments) > 64_000:
            raise Failure("unavailable", 503)
        try:
            parsed = json.loads(arguments)
            if not isinstance(parsed, dict) or set(parsed) != {"requests"}:
                raise ValueError
            requests = parsed["requests"]
            result = self.ledger.query(requests)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return encode(
                {
                    "error": "Invalid batch. Supply requests with 1–8 valid ledger queries."
                }
            )
        sections = {
            r["section"]
            for r in requests
            if isinstance(r, dict)
            and isinstance(r.get("section"), str)
            and r["section"]
            in ledger_queries.SCHEMA["properties"]["requests"]["items"]["properties"][
                "section"
            ]["enum"]
        }
        self.metrics["sections"] = sorted(sections.union(self.metrics["sections"]))
        self.metrics["batches"] += 1
        self.metrics["queries"] += len(requests)
        return encode(result)


def exchange(key, body, timeout, *, count=False):
    # HTTPSConnection verifies the server certificate. It never follows
    # redirects. The key travels only in the header to the fixed API origin.
    conn = http.client.HTTPSConnection(HOST, timeout=timeout)
    try:
        conn.request(
            "POST",
            "/v1/responses/input_tokens" if count else "/v1/responses",
            body,
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise Failure("unavailable", 503)
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = None
        return response.status, data if isinstance(data, dict) else {}
    except TimeoutError:
        raise Failure("timeout", 504) from None
    except (OSError, http.client.HTTPException):
        raise Failure("unavailable", 503) from None
    finally:
        conn.close()


def failure(status, data):
    error = data.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    if status == 401 or code == "invalid_api_key":
        return Failure("api_key", 503)
    if status == 402 or code in (
        "insufficient_quota",
        "billing_hard_limit_reached",
        "billing_not_active",
    ):
        return Failure("capacity", 429)
    if status == 429:
        return Failure("rate_limit", 429)
    if status in (403, 404) or code == "model_not_found":
        return Failure("model", 503)
    if status == 413 or code == "context_length_exceeded":
        return Failure("too_large", 413)
    if status in (408, 504):
        return Failure("timeout", 504)
    if status == 400:
        return Failure("api_request", 503)
    return Failure("unavailable", 503)


def request(body, meter, deadline):
    meter.check_calls()
    send = meter.transport
    if send is None:
        from functools import partial

        send = partial(exchange, api_key())
    content = encode(body).encode("utf-8")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Failure("timeout", 504)
    size = len(content)
    if size > 260_000:
        # Only a deliberate full-context request or a long investigation
        # normally needs this. Avoid pricing JSON bytes as long-context tokens.
        if meter.exhausted():
            raise Failure("budget", 429)
        counted = {
            k: body[k] for k in ("model", "instructions", "input", "tools") if k in body
        }
        status, data = send(encode(counted).encode(), remaining, count=True)
        if status != 200 or data.get("error"):
            raise failure(status, data)
        tokens = data.get("input_tokens")
        if type(tokens) is not int or tokens <= 0:
            raise Failure("unavailable", 503)
        size = tokens + len(encode(body["text"]).encode())
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Failure("timeout", 504)
    tier = body.get("service_tier", "default")
    maximum = body["max_output_tokens"]
    # Keep large investigations usable under the existing per-question cap.
    # Pick the tier before sending. Never resubmit a paid call to change tiers.
    if tier == "fast" and (
        meter.spent + api_budget.estimate(size, maximum, tier=tier)
        > api_budget.PER_QUESTION
    ):
        tier = "default"
        revised = encode(dict(body, service_tier=tier)).encode("utf-8")
        size += len(revised) - len(content)
        content = revised
    estimate = meter.reserve(size, maximum, tier=tier)
    status, data = send(content, remaining)
    # No retry on transport, rejection or quota errors. Keep the reservation
    # for an ambiguous timeout or malformed success with no usage report.
    if 400 <= status < 500 and status != 408 and not data.get("usage"):
        meter.settle(estimate, 0)
    else:
        actual_tier = data.get("service_tier") or tier
        meter.settle(estimate, api_budget.cost(data.get("usage"), tier=actual_tier))
        # Only claim Fast in the UI when the provider confirms it.
        meter.tiers.add(
            "fast" if data.get("service_tier") in ("fast", "priority") else "default"
        )
    if status != 200 or data.get("error"):
        raise failure(status, data)
    if data.get("status") == "incomplete":
        raise Failure("incomplete", 502)
    model = data.get("model")
    reasoning = data.get("reasoning", {})
    if (
        data.get("status") != "completed"
        or not isinstance(reasoning, dict)
        or reasoning.get("effort", REASONING) != REASONING
        or not isinstance(model, str)
        or not re.fullmatch(re.escape(MODEL) + r"(?:-\d{4}-\d\d-\d\d)?", model)
        or not isinstance(data.get("output"), list)
    ):
        raise Failure("runtime", 503)
    return data["output"]


def invoke(payload, instructions, schema, deadline, access=None):
    direct = "focusedTask" in payload or "responseTask" in payload
    body = {
        "model": MODEL,
        "reasoning": {"effort": REASONING},
        "store": False,
        # The standalone cash extraction tool has no interactive question.
        "service_tier": SERVICE_TIER if "question" in payload else "default",
        "instructions": instructions,
        "input": [{"role": "user", "content": encode(payload)}],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "rive_answer",
                "strict": True,
                "schema": schema,
            }
        },
        "max_output_tokens": 1024 if direct else MAX_OUTPUT,
    }
    if access is not None and not direct:
        access.start()
        body.update(
            tools=[
                {
                    "type": "function",
                    "name": "read_ledger",
                    "description": ledger_queries.DESCRIPTION,
                    "parameters": ledger_queries.SCHEMA,
                    "strict": False,
                }
            ],
            parallel_tool_calls=False,
            include=["reasoning.encrypted_content"],
        )
    with api_budget.question() as meter:
        for turn in range(MAX_TOOL_ROUNDS + 1):
            if turn == MAX_TOOL_ROUNDS and "tools" in body:
                body["tool_choice"] = "none"
            items = request(body, meter, deadline)
            if any(
                not isinstance(i, dict)
                or i.get("type") not in ("function_call", "reasoning", "message")
                for i in items
            ):
                raise Failure("runtime", 503)
            calls = [i for i in items if i["type"] == "function_call"]
            if not calls:
                return parse_reply(items, schema)
            if "tools" not in body or turn == MAX_TOOL_ROUNDS or len(calls) != 1:
                raise Failure("runtime", 503)
            call = calls[0]
            if (
                call.get("name") != "read_ledger"
                or not isinstance(call.get("call_id"), str)
                or not call["call_id"]
            ):
                raise Failure("runtime", 503)
            # Pass encrypted reasoning and calls back to the API only. The
            # read-only function has no key, file access or caller-defined URL.
            body["input"].extend(items)
            body["input"].append(
                {
                    "type": "function_call_output",
                    "call_id": call["call_id"],
                    "output": access.query(call.get("arguments")),
                }
            )
    raise Failure("unavailable", 503)


def parse_reply(items, schema):
    messages = [
        i for i in items if i["type"] == "message" and i.get("phase") != "commentary"
    ]
    if (
        len(messages) != 1
        or messages[0].get("role") != "assistant"
        or messages[0].get("status") != "completed"
    ):
        raise Failure("unavailable", 503)
    parts = messages[0].get("content")
    if (
        not isinstance(parts, list)
        or len(parts) != 1
        or not isinstance(parts[0], dict)
        or parts[0].get("type") != "output_text"
    ):
        raise Failure("unverified", 422)
    try:
        reply = json.loads(parts[0].get("text"))
    except (ValueError, TypeError, RecursionError):
        raise Failure("unavailable", 503) from None
    if not isinstance(reply, dict) or set(reply) != set(schema["required"]):
        raise Failure("unavailable", 503)
    return dict(reply, model=MODEL, reasoning=REASONING)
