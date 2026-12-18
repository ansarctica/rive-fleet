"""Calendar-scoped message and posting evidence. No message content or sender data."""

import re
from collections import defaultdict
from datetime import timedelta

from . import proofs
from .answers import field, money

KEYS = frozenset(
    {
        "firstmessage",
        "lastmessage",
        "firstgroup",
        "lastgroup",
        "firstpayment",
        "lastpayment",
        "lastgap",
        "aftermessage",
        "cashgap",
        "rankedcredits",
        "rankedmessages",
        "rankedgap",
    }
)


def relevant(question):
    """Prefetch choices for the analyst. Never select an answer or infer intent."""
    q = question.casefold()
    return bool(
        re.search(
            r"\b(?:messag\w*|texted|texting|chats?|whats\s?app|inbox|sms|dms?|"
            r"wrote|replied|[ée]crit\w*|r[ée]pondu|signalement\w*)\b",
            q,
        )
        or (
            re.search(
                r"\b(?:pa(?:y\w*|id|iement\w*)|post\w*|receipts?|cash|vers(?:ements?|[ée]\w*)|esp[èe]ces|"
                r"caisse|comptabilis\w*)\b",
                q,
            )
            and re.search(
                r"\b(?:when|time|gap|delay|how long|quand|heure\w*|temps|[ée]cart|d[ée]lai|"
                r"(?:first|last|latest) (?:(?:assigned|credited|posted|wave|cash|office) )*(?:pay\w*|paid|receipt\w*)|"
                r"paid (?:first|last|latest)|(?:premi\w*|derni\w*) (?:versements?|paiements?))\b",
                q,
            )
        )
    )


def _stamp(row):
    return field(row["ref"], "timestamp")


def _gap(a, b, fr, *, cash=False):
    """Keep the sign explicit in prose and bind both sides of any duration."""
    delta = proofs.elapsed(a["clock"], b["clock"])
    if not delta:
        return "même heure enregistrée" if fr else "same recorded time"
    if cash:
        before, after = (" plus tôt", " plus tard") if fr else (" earlier", " later")
    elif fr:
        before, after = " avant le message", " après le message"
    else:
        before, after = " before the message", " after the message"
    suffix = after
    if delta < timedelta():
        a, b = b, a
        suffix = before
    return "{{elapsed:" + a["ref"] + ".timestamp," + b["ref"] + ".timestamp}}" + suffix


def _message(row, fr):
    value = _stamp(row)
    if row["simulated"]:
        value += " (simulation)" if fr else " (simulated)"
    return value


def _payment(row, fr):
    ref = row["ref"]
    source = {
        "Cash": "espèces" if fr else "cash",
        "Office": "bureau" if fr else "office",
        "Wave": "Wave",
    }[row["source"]]
    line = f"{_stamp(row)} · {source} · {money(ref, 'amount')}"
    if row["reversed"]:
        line += (" · remboursé " if fr else " · reversed ") + money(ref, "reversed")
        line += "".join(f" [{r}]" for r in row.get("refundRefs", []))
    return line


def _edge(rows, last, start=0):
    """Preserve tied source records, even when clocks differ in precision."""
    if start >= len(rows):
        return []
    edge = rows[-1 if last else start]["clock"]
    tied = []
    indexes = range(len(rows) - 1, -1, -1) if last else range(start, len(rows))
    for i in indexes:
        stamp = rows[i]["clock"]
        if stamp[:16] != edge[:16]:
            break
        if not proofs.elapsed(stamp, edge):
            tied.append(rows[i])
            # A minute-only row can tie a precise record. It cannot make two
            # distinct later second-resolution events tie with one another.
            if not last and len(stamp) > len(edge):
                edge = stamp
    return tied[::-1] if last else tied


def _paired(messages, payments, fr):
    rows = [
        ("Message privé reçu " if fr else "Incoming private message ") + _message(m, fr)
        for m in messages
    ]
    rows.extend(
        ("Versement crédité " if fr else "Payment credited ") + _payment(p, fr)
        for p in payments
    )
    # Distinct tied records are linked separately. Do not choose one silently.
    if len(messages) == len(payments) == 1:
        rows.append(_gap(messages[0], payments[0], fr))
    return " · ".join(rows)


def _comparisons(incoming, payments, focus, no_messages, fr):
    """Compare independent latest events, or find the first later posting."""
    if not incoming and not focus:
        limit = "Délai inconnu." if fr else "The interval is unknown."
        return {"lastgap": f"{no_messages}\n{limit}", "aftermessage": no_messages}

    private, credits = defaultdict(list), defaultdict(list)
    for row in incoming:
        private[row["code"]].append(row)
    for row in payments:
        credits[row["code"]].append(row)
    caution = (
        "La chronologie ne prouve ni la cause ni l’identité du payeur. "
        "Les écarts utilisent la précision commune des horodatages."
        if fr
        else "Timing alone cannot establish a cause or identify the payer. "
        "Gaps use the precision shared by both clocks."
    )
    latest = [
        "Dernier message privé reçu et dernier versement par compte"
        if fr
        else "Latest incoming private message and latest payment by account"
    ]
    after = [
        "Premier versement strictement postérieur à chaque message privé reçu"
        if fr
        else "First payment strictly after each incoming private message"
    ]
    for code in sorted(private.keys() | set(focus)):
        messages, posts = private[code], credits[code]
        line = _paired(_edge(messages, True), _edge(posts, True), fr)
        if not messages:
            line = (
                ("Aucun message privé reçu" if fr else "No incoming private message")
                + f" [chat-{code}] · "
                + line
            )
        if not posts:
            line += (
                " · Aucun versement crédité" if fr else " · No payment credited"
            ) + f" [history-{code}]"
        if not messages or not posts:
            line += " · Délai inconnu." if fr else " · The interval is unknown."
        latest.append(f"- {code} · {line.strip(' ·')}")
        # One receipt can follow several messages. Repeated references remain
        # one posting, not multiple payments and not an inferred match.
        cursor = 0
        for msg in messages:
            while (
                cursor < len(posts) and posts[cursor]["clock"][:16] < msg["clock"][:16]
            ):
                cursor += 1
            i = cursor
            while (
                i < len(posts)
                and proofs.elapsed(msg["clock"], posts[i]["clock"]) <= timedelta()
            ):
                i += 1
            line = _paired([msg], _edge(posts, False, i), fr)
            if i == len(posts):
                line += (
                    " · Aucun versement ultérieur dans la période."
                    if fr
                    else " · No later payment in the period."
                ) + f" [history-{code}]"
            after.append(f"- {code} · {line}")
    if len(incoming) > len(private):
        after.append(
            "Une référence répétée désigne un seul versement."
            if fr
            else "A repeated reference means one payment."
        )
    return {
        "lastgap": "\n".join([*latest, caution] if incoming else latest),
        "aftermessage": "\n".join([*after, caution]) if incoming else no_messages,
    }


def _cash(groups, by_ref, fr):
    links = defaultdict(list)
    for msg in groups:
        ref = msg.get("postedReceipt", {}).get("ref")
        if ref in by_ref and by_ref[ref]["source"] == "Cash":
            links[ref].append(msg)
    if not links:
        return None
    rows = [
        "Les espèces reprennent l’heure du signalement initial. Le délai de traitement est inconnu."
        if fr
        else "Cash entries use the original report time. Processing delay is unknown."
    ]
    for ref, messages in links.items():
        pay = by_ref[ref]
        line = f"- {pay['code']} · {_payment(pay, fr)}"
        for msg in messages:
            gap = _gap(pay, msg, fr, cash=True)
            line += (
                (" · Groupe " if fr else " · Group report ")
                + _message(msg, fr)
                + f" ({gap})"
            )
        rows.append(line)
    return "\n".join(rows)


def build(payload, start=None, end=None, *, ranking=None):
    """Build complete choices for an inclusive GMT window on this coded snapshot."""
    facts = payload["close"]
    focus = list(facts["focus"])
    scope = payload.get("scope", "fleet")
    if scope != "fleet":
        if focus and focus != [scope]:
            return None
        focus = [scope]
    accounts = {a["code"] for a in facts["accounts"]}
    first, cutoff = facts["start"], facts["cutoffGMT"][:10]
    start = first if start is None else start
    end = cutoff if end is None else end
    if (
        facts.get("ambiguousNames")
        or facts.get("suggestedNames")
        or facts.get("focusVehicles")
        or facts.get("focusReceipts")
        or "[outside scope]" in payload["question"]
        or not set(focus) <= accounts
        or not (proofs.iso_day(start) and proofs.iso_day(end))
        or not first <= start <= end <= cutoff
        or start != start[:10]
        or end != end[:10]
    ):
        return None
    selected = set(focus) or accounts
    fr = payload["language"] == "fr"
    payments, incoming, groups = [], [], []
    for row in facts["receipts"]:
        if (
            row["code"] in selected
            and row["kind"] == "payment"
            and not row["unresolved"]
            and start <= row["at"][:10] <= end
        ):
            payments.append(row)
    by_ref = {r["ref"]: r for r in payments}
    for row in facts["messageIndex"]:
        if not start <= row["at"][:10] <= end:
            continue
        if row["direct"]:
            if row.get("direction") == "incoming" and row.get("code") in selected:
                incoming.append(row)
        elif scope == "fleet" and (
            not focus
            or row.get("code") in selected
            or row.get("postedReceipt", {}).get("ref") in by_ref
        ):
            groups.append(row)
    # Copy only for sorting. Never mutate the snapshot or copy rows to the summary.
    for rows in (payments, incoming, groups):
        for i, row in enumerate(rows):
            if not (clock := proofs.timestamp(row["at"])):
                return None
            rows[i] = dict(row, clock=clock)
        rows.sort(key=lambda row: row["clock"])
    by_ref = {r["ref"]: r for r in payments}
    chat = " ".join(f"[chat-{code}]" for code in focus) or "[view-inbox]"
    history = " ".join(f"[history-{code}]" for code in focus) or "[view-payments]"
    no_messages = (
        (
            "Aucun message privé reçu dans la période."
            if fr
            else "No incoming private message in the period."
        )
        + " "
        + chat
    )
    if not incoming and not focus and groups and (start, end) == (first, cutoff):
        count = field("view-group", "count")
        no_messages += (
            f"\nMessages du groupe interne · {count}. Les métadonnées n’identifient pas les auteurs."
            if fr
            else f"\nInternal group messages · {count}. Their metadata does not identify the authors."
        )
    no_payments = (
        (
            "Aucun versement crédité dans la période."
            if fr
            else "No payment credited in the period."
        )
        + " "
        + history
    )
    reports = _comparisons(incoming, payments, focus, no_messages, fr)
    for last in (False, True):
        key = "last" if last else "first"
        title = (
            ("Dernier" if last else "Premier")
            if fr
            else ("Latest" if last else "First")
        )
        private = _edge(incoming, last)
        posts = _edge(payments, last)
        reports[key + "message"] = (
            title
            + (" message privé reçu" if fr else " incoming private message")
            + "".join(f"\n- {m['code']} · {_message(m, fr)}" for m in private)
            if private
            else no_messages
        )
        reports[key + "payment"] = (
            title
            + (" versement crédité" if fr else " credited payment")
            + "".join(f"\n- {p['code']} · {_payment(p, fr)}" for p in posts)
            + (
                "\nLe compte crédité ne prouve pas l’identité du payeur."
                if fr
                else "\nThe credited account does not identify the payer."
            )
            if posts
            else no_payments
        )
        if groups:
            reports[key + "group"] = (
                title
                + (" message du groupe" if fr else " group message")
                + "".join(f"\n- {_message(m, fr)}" for m in _edge(groups, last))
                + (
                    "\nLes métadonnées ne permettent pas d’identifier l’auteur."
                    if fr
                    else "\nMessage metadata does not identify the author."
                )
            )
    # The fleet's most recent event can belong to someone outside the
    # ranking. Preserve the exact order and all ties of the selected group.
    if ranking and set(ranking) <= selected and scope == "fleet":
        credits = [
            "Dernier versement par chauffeur classé"
            if fr
            else "Latest credit for each ranked driver"
        ]
        messages = [
            "Dernier message privé reçu par chauffeur classé"
            if fr
            else "Latest incoming private message for each ranked driver"
        ]
        for code in ranking:
            latest = _edge([p for p in payments if p["code"] == code], True)
            private = _edge([m for m in incoming if m["code"] == code], True)
            account = f"- {code} · "
            credits.append(
                account
                + (
                    " / ".join(_payment(p, fr) for p in latest)
                    or (
                        ("Aucun versement crédité" if fr else "No credited payment")
                        + f" [history-{code}]"
                    )
                )
            )
            messages.append(
                account
                + (
                    " / ".join(_message(m, fr) for m in private)
                    or (
                        (
                            "Aucun message privé reçu"
                            if fr
                            else "No incoming private message"
                        )
                        + f" [chat-{code}]"
                    )
                )
            )
        credits.append(
            "Le compte crédité ne prouve pas l’identité du payeur."
            if fr
            else "The credited account does not identify the payer."
        )
        reports["rankedcredits"] = "\n".join(credits)
        reports["rankedmessages"] = "\n".join(messages)
        reports["rankedgap"] = _comparisons(
            [m for m in incoming if m["code"] in ranking],
            [p for p in payments if p["code"] in ranking],
            ranking,
            no_messages,
            fr,
        )["lastgap"]
    if cash := _cash(groups, by_ref, fr):
        reports["cashgap"] = cash
    if scope == "fleet" and (start, end) != (first, cutoff):
        days = facts["collectionsByDay"]
        if start not in days or end not in days:
            return None
        window = field("day-" + start, "day")
        if start != end:
            window += " – " + field("day-" + end, "day")
        reports = {key: window + "\n" + text for key, text in reports.items()}
    summary = {
        "from": start,
        "to": end,
        "incomingPrivateMessages": len(incoming),
        "groupMessages": len(groups),
        "creditedPayments": len(payments),
    }
    # Large conversations must go through the ledger reader. Never truncate
    # a ranked tie or present a sample as the complete set of matches.
    reports = {k: v for k, v in reports.items() if len(v) <= 6000}
    return (summary, reports) if reports else None
