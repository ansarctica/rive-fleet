"""One authenticated driver's statement, derived from the shared ledger close.

The session supplies the code. Never serialize a complete driver, vehicle, review,
payment, or message record here. Even a correctly matched receipt can contain
another person's phone, a cashier conversation or a previous beneficiary.
"""

from . import messaging
from .common import require
from .contact import contact_plan


def submit(state, report, code, data):
    """A driver can report evidence in their own thread, never post a receipt."""
    require(
        code in report["drivers"]
        and isinstance(data, dict)
        and set(data) == {"kind", "text"}
        and data.get("kind") in ("claim", "cashCheck", "message", "dispute")
        and isinstance(data.get("text"), str),
        "Message",
    )
    text = data["text"].strip()
    require(
        0 < len(text) <= 500
        and all(c.isprintable() or c in "\u00a0\u202f" for c in text),
        "Message",
    )
    return messaging.record(
        state,
        report,
        dict(
            driver=code,
            channel="direct",
            kind=data["kind"],
            text=text,
        ),
    )


def _status(case, receipts):
    decision = case["decision"]
    if not decision:
        return dict(status="pending", receipt="")
    if case["kind"] in ("claim", "cashCheck"):
        outcome = decision.get("outcome", "")
        if outcome == "reject":
            return dict(status="rejected", receipt="")
        # A manager's free-text notes and identifiers for unassigned receipts
        # must never appear in the statement, even as a review result.
        if outcome in case.get("related", []) and outcome in receipts:
            return dict(status="matched", receipt=outcome)
    return dict(status="closed", receipt="")


def _conversation(report, code, receipts):
    cases = {q["key"]: q for q in report["issues"] if q["driver"] == code}
    messages = []
    for m in report["messages"]:
        if not m["direct"] or m["driver"] != code:
            continue
        status = dict(status="", receipt="")
        if m["case"]:
            status = _status(cases.pop(m["case"]), receipts)
        messages.append(
            dict(
                id=m["id"],
                at=m["at"],
                kind=m["kind"],
                text=m["text"],
                **status,
            )
        )

    # Summarize already reported payment / garage checks without publishing the
    # operations group, internal notes, case keys or other affected accounts.
    checks = [
        dict(kind=q["kind"], **_status(q, receipts))
        for q in cases.values()
        if q["kind"] in ("claim", "disputed", "unknown")
    ]
    return messages, checks


def account(state, report, code):
    """Return only the driver's posted movements, daily allocations and notices."""
    require(code in report["drivers"], "Compte / Account")
    d = report["drivers"][code]
    result = {
        k: d[k]
        for k in (
            "code",
            "name",
            "status",
            "since",
            "until",
            "vehicle",
            "opening",
            "expected",
            "received",
            "balance",
            "rate",
            "behind",
            "deposit",
            "partial",
        )
    }
    result.update(
        start=report["start"],
        end=report["end"],
        cutoff=report["cutoff"],
        hold=bool(contact_plan(report)[code]["holds"]),
        car=None,
    )
    if d["vehicle"]:
        car = report["cars"][d["vehicle"]]
        current = car["driver"] == code
        result["car"] = dict(
            plate=car["plate"],
            make_model=car["make_model"],
            year=car["year"],
            category=car["category"],
            current=current,
            rate=car["rate"] if current else d["rate"],
        )

    posted = {
        p["id"]: p
        for p in report["payments"]
        if p["driver"] == code and p["kind"] in ("payment", "refund", "deposit")
    }
    result["days"] = [
        dict(
            date=c["date"],
            reason=c["reason"],
            vehicle=c.get("vehicle", ""),
            rate=c.get("rate", 0),
            due=c["due"],
            left=c["left"],
            funded=[
                [key, amount]
                for key, amount in c["funded"]
                if key == "opening" or key in posted
            ],
        )
        for c in d["days"]
    ]
    dates = {c["date"] for c in result["days"]} | {"credit"}
    result["payments"] = [
        dict(
            id=key,
            at=p["at"],
            kind=p["kind"],
            source=p["source"],
            amount=p["amount"],
            partial=p["partial"],
            reversed=p.get("reversed", 0),
            corrected=p["method"] == "corrected" or bool(p.get("adjustment")),
            original=p.get("original") if p.get("original") in posted else "",
            covers=[
                [target, amount]
                for target, amount in p["covers"]
                if target in dates or target in posted
            ],
        )
        for key, p in posted.items()
    ]
    result["messages"], result["checks"] = _conversation(report, code, posted)
    return result
