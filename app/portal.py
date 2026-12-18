"""The driver boundary. All calls run inside the server's existing state lock."""

import re

from . import access, driver, gateway, ownership
from .common import require
from .receipts import digest


class Conflict(ValueError):
    pass


def wallet(report, user):
    return 150000 - sum(
        p["amount"]
        for p in report["payments"]
        if p["source"] == "Simulator"
        and p["phone"] == "+225" + gateway.phone(user["phone"])
    )


def snapshot(state, report, session):
    code = session.code
    user = report["drivers"].get(code)
    if not user or session.identity != user["identity"]:
        raise access.Denied()
    result = driver.account(state, report, code)
    result["ownership"] = ownership.summary(state, report, code)
    result["demo"] = session.demo
    if session.demo:
        result["wallet"] = wallet(report, user)
    # An unrelated driver's activity neither leaks a global revision number nor
    # invalidates a half-written message. The account is recomputed under lock.
    result["version"] = digest(result)
    return result


def submit(state, report, session, data, post_event):
    current = snapshot(state, report, session)
    payment = data.get("kind") == "simulate"
    require(
        set(data) == {"kind", "version", "requestId", "amount" if payment else "text"},
        "fields",
    )
    require(re.fullmatch(r"[a-f0-9]{32}", data["requestId"]), "id")
    # A retry after a lost response is a read, even if a refund or decision
    # has changed the account again since the original request.
    key = digest([session.identity, data["requestId"]])
    signature = digest(data)
    saved = state.get("driverRequests", {}).get(key)
    if saved:
        if saved != signature:
            raise Conflict()
        return None
    if data["version"] != current["version"]:
        raise Conflict()
    if payment:
        amount = data["amount"]
        require(
            session.demo
            and type(amount) is int
            and not current["hold"]
            and 0 < amount <= min(current["wallet"], current["balance"]),
            "payment",
        )
        event = gateway.event(
            report["drivers"][session.code], amount, session.code, state["cutoff"]
        )
        # In-process delivery to the same posting path as /sim, with no caller-
        # controlled payer, reference, transaction ID or financial workspace.
        after = post_event(state, event)
        require(
            after["drivers"][session.code]["balance"] == current["balance"] - amount,
            "match",
        )
        label = event["type"] + " · " + event["id"] + " · " + session.code
    else:
        label = driver.submit(
            state, report, session.code, {"kind": data["kind"], "text": data["text"]}
        )
    state.setdefault("driverRequests", {})[key] = signature
    return label
