"""Resolve exact figures to clickable records in one coded Ask Rive close.

The model can reference these fields, never supply their values. Paths follow
the briefing keys with zero-based list indexes. Only values from the named
structured sections below are eligible, and only for destinations in scope.
"""

import math
import re
from datetime import datetime

from .provenance import wave_deposits


def iso_day(value):
    """Keep a valid ISO calendar date or the date part of a ledger timestamp."""
    if not isinstance(value, str):
        return None
    if "T" in value:
        value = value.removesuffix("+00:00").removesuffix("Z")
    if re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?)?",
        value,
    ):
        try:
            return datetime.fromisoformat(value).date().isoformat()
        except ValueError:
            pass
    return None


def timestamp(value):
    """Retain clock precision only for validated GMT event timestamps."""
    if iso_day(value) and "T" in value:
        stamp = value.removesuffix("+00:00").removesuffix("Z")
        return stamp.replace("T", " ") + " GMT"
    return None


def elapsed(first, last):
    """Difference between verified stamps at the less precise clock's resolution.

    A WhatsApp minute cannot establish which event happened first within
    that minute, even if a Wave receipt also includes seconds.
    """
    start, end = first.removesuffix(" GMT"), last.removesuffix(" GMT")
    precision = min(len(start), len(end))
    return datetime.fromisoformat(end[:precision]) - datetime.fromisoformat(
        start[:precision]
    )


def _fields(row, names):
    return {key: row[key] for key in names.split() if key in row}


def _flatten(result, data, prefix=""):
    """Dates and finite numbers only. A boolean is not an accounting figure."""
    if isinstance(data, dict):
        for field, child in data.items():
            _flatten(result, child, f"{prefix}.{field}" if prefix else field)
    elif isinstance(data, list):
        for index, child in enumerate(data):
            _flatten(result, child, f"{prefix}.{index}")
    elif type(data) is int or (type(data) is float and math.isfinite(data)):
        result[prefix] = data
    elif day := iso_day(data):
        result[prefix] = day


def build(facts, targets):
    """Bind proofs to this snapshot's navigation tokens, never to raw record IDs."""
    result = {}

    def put(token, row):
        if token in targets:
            _flatten(result.setdefault(token, {}), row)

    period = _fields(facts, "start chargesThrough cutoffGMT policy")
    unresolved = _fields(facts, "unresolvedCount unresolvedIncoming unresolvedRefunds")
    reviews = _fields(facts, "reviewCount resolvedCount")
    by_source = facts["bySource"]
    daily = facts["collectionsByDay"]
    reasons = facts["chargesByReason"]
    inbox = facts.get("privateInbox", {})
    # Projections are available only when the current question supplied a
    # specific hypothetical payment. Keep them separate from posted values.
    if projection := facts.get("scenario"):
        put(projection["code"], {"scenario": _fields(projection, "amount due credit")})
        for part in projection["allocations"]:
            put(part["ref"], {"scenario": _fields(part, "applied unpaid")})
    grouped = wave_deposits(facts["receipts"])
    for account in facts["accounts"]:
        code = account["code"]
        values = _fields(
            account,
            "opening expected received balance rate deposit behind billedDays unpaidDays unpaidObservedDays unpaidFareDays "
            "since until ended activity ownership followUp deferUntil",
        )
        amounts = _fields(account, "received deposit")
        deposits = grouped.get(code, [])
        amounts.update(
            waveDepositCount=len(deposits),
            waveDepositAmount=sum(row["amount"] for row in deposits),
        )
        if "fleet" not in facts:
            values.update(reviews, chargesByReason=reasons)
            amounts.update(unresolved, bySource=by_source, collectionsByDay=daily)
        put(code, {**period, **values})
        put("history-" + code, amounts)
        put("trips-" + code, account["activity"])
        if "ownership" in account:
            put("ownership-" + code, account["ownership"])
        if "followUp" in account:
            put("followUp-" + code, account["followUp"])
        if code in inbox:
            put("chat-" + code, _fields(inbox[code], "count lastAt"))

        for charge in account["charges"]:
            fields = _fields(
                charge, "day due covered unpaid rate trips hours gross funded"
            )
            for receipt, amount in charge["funded"]:
                if receipt == "opening" or receipt in targets:
                    fields["funded." + receipt] = amount
            put(charge["ref"], fields)

    for receipt in facts["receipts"]:
        fields = _fields(receipt, "at amount fee reversed covers")
        if "beforeCorrection" in receipt:
            fields["beforeCorrection"] = _fields(receipt["beforeCorrection"], "amount")
        # FIFO consumes a service date at most once per receipt. An opening
        # allocation or remaining credit is an amount, never a calendar date.
        for day, amount in receipt["covers"]:
            if iso_day(day) or day in ("opening", "credit"):
                fields["covers." + day] = amount
        put(receipt["ref"], fields)

    for review in facts["reviews"]:
        fields = {"receiptCount": len(review["receiptRefs"])}
        for key, count in (
            ("candidates", "candidateCount"),
            ("inferred", "inferredCount"),
        ):
            if key in review:
                fields[count] = len(review[key])
        put(review["ref"], fields)

    for car in facts["vehicles"]:
        fields = _fields(car, "rate year insuranceDays insuranceUntil")
        fields["assignments"] = [
            _fields(row, "first last") for row in car["assignments"]
        ]
        fields["outages"] = []
        for outage in car["outages"]:
            details = _fields(outage, "first last activity charged unpaid")
            fields["outages"].append(details)
            if outage.get("reviewRef"):
                put(outage["reviewRef"], details)
        put(car["ref"], fields)

    if "fleet" not in facts:
        return result

    fleet = facts["fleet"]
    put("view-overview", {**period, **reviews, **fleet, "chargesByReason": reasons})
    put("view-data", {**facts["wallet"], "sourceRows": facts["sourceRows"], **period})
    put("view-unassigned", unresolved)
    put("view-review", _fields(facts, "reviewCount"))
    put("view-reviewed", _fields(facts, "resolvedCount"))
    put("view-downtime", {"chargesByReason": reasons})
    for key, totals in reasons.items():
        put("reason-" + key, totals)
    put("view-inbox", {"count": len(inbox)})
    put("view-unanswered", {"count": sum(row["needsReply"] for row in inbox.values())})
    put("view-inboxReview", {"count": sum(row["review"] for row in inbox.values())})
    if "messageIndex" in facts:
        put(
            "view-group",
            {"count": sum(not row["direct"] for row in facts["messageIndex"])},
        )
    for view, names in (
        ("ready", "ready readyAmount"),
        ("verify", "held heldAmount"),
        ("later", "deferred deferredAmount"),
        ("drivers", "accounts"),
        ("overdue", "overdue owed"),
        ("settled", "settled"),
        ("credit", "inCredit credit"),
        ("deposits", "deposits"),
        ("yesterday", "netCollectedYesterday"),
        ("cars", "vehicles"),
        ("offRoad", "vehiclesOffRoad vehiclesUncertain"),
        ("collections", "netReceived netCollectedYesterday netCollectedToday"),
    ):
        put("view-" + view, _fields(fleet, names))

    # The desk's cash filter combines imported cash and local office entries.
    for view, sources in (("wave", ("Wave",)), ("cash", ("Cash", "Office"))):
        selected = {key: by_source[key] for key in sources if key in by_source}
        totals = {}
        for row in selected.values():
            for key, value in row.items():
                if type(value) is int:
                    totals[key] = totals.get(key, 0) + value
        if selected:
            put("view-" + view, {**totals, "bySource": selected})
    put("view-payments", {"bySource": by_source, "count": len(facts["receipts"])})
    for day, collections in daily.items():
        # Charges end the previous day. Do not invent a zero on the cutoff date.
        accruals = facts["chargesByDay"].get(day, {})
        put("day-" + day, {"day": day, **collections, **accruals})
    return result
