"""Workers fetch transport for the same verified Responses API loop as the desk."""

import json

import js
from pyodide.ffi import run_sync, to_js

from app import api_budget, openai_api


def exchange(key, body, timeout, *, count=False):
    if not isinstance(key, str) or not openai_api._KEY.fullmatch(key):
        raise api_budget.Failure("api_key", 503)

    async def send():
        endpoint = "https://api.openai.com/v1/responses" + (
            "/input_tokens" if count else ""
        )
        options = to_js(
            {
                "method": "POST",
                "headers": {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + key,
                },
                "body": body.decode(),
                "redirect": "manual",
                "signal": js.AbortSignal.timeout(max(1, int(timeout * 1000))),
            },
            dict_converter=js.Object.fromEntries,
        )
        response = await js.fetch(endpoint, options)
        raw = await response.text()
        if len(raw.encode()) > openai_api.MAX_RESPONSE:
            raise api_budget.Failure("unavailable", 503)
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = {}
        return response.status, data if isinstance(data, dict) else {}

    try:
        return run_sync(send())
    except api_budget.Failure:
        raise
    except Exception as exc:
        # Never serialize request details or a provider error into the page.
        if "timeout" in str(exc).lower() or "abort" in str(exc).lower():
            raise api_budget.Failure("timeout", 504) from None
        raise api_budget.Failure("unavailable", 503) from None
