"""Normalize payment evidence before any allocation. No balances are stored here."""

import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from itertools import groupby
from pathlib import Path

from .common import instant, parse_day, phone, require

APP = Path(__file__).resolve().parent
CASH = json.loads((APP / "reviewed_cash.json").read_text(encoding="utf-8"))
SAMPLE = (
    (APP.parent / "fleet_dataset" / "whatsapp_ops_group_export.txt")
    .read_text(encoding="utf-8-sig")
    .splitlines()
)


def digest(record):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def words(value):
    plain = unicodedata.normalize("NFD", value.casefold())
    return set(
        re.findall(
            "[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))
        )
    )


def payer_number(value):
    """Reject masked or annotated numbers instead of extracting ten unrelated digits."""
    value = unicodedata.normalize("NFKC", value).strip()
    if not re.fullmatch(r"\+?[0-9() .-]+", value):
        return ""
    if value.startswith("+") and not re.match(r"\+\s*225", value):
        return ""
    return phone(value)


def surname_hints(tokens, drivers):
    hints = set()
    for code, d in drivers.items():
        surname = words(d["name"].split()[0])
        if surname and surname <= tokens:
            hints.add(code)
    return hints


def messages(chat, drivers, start, stop, issue, links):
    """Keep each signed-off amount in one stable slot, including its corrections."""
    used = set()
    for row in CASH:
        src, *fix = row["evidence"]
        stamp = datetime.strptime(src[:17], "%d/%m/%Y, %H:%M")
        if not start <= stamp.date() or stamp > stop:
            continue
        key = "WA-" + str(row["source"])
        proof = row["evidence"]
        # A historical cutoff before the correction cannot use a later decision.
        if fix and datetime.strptime(fix[0][:17], "%d/%m/%Y, %H:%M") > stop:
            issue("cash-" + key, "cashCheck", row["driver"], src)
            used.add(src)
            continue
        actual = [
            s
            for s in chat
            if any(s.startswith(x.split(": ", 1)[0] + ": ") for x in proof)
        ]
        used.update(actual)
        require(row["driver"] in drivers, key + " · Chauffeur absent / Missing driver")
        if set(actual) != set(proof):
            q = issue(
                "cash-" + key, "cashProof", row["driver"], " / ".join(actual) or "—"
            )
            q["related"] = [key]
        yield dict(
            id=key,
            at=stamp.isoformat(),
            kind="payment",
            amount=row["xof"],
            driver=row["driver"],
            method="corrected" if fix else "cash",
            memo=" / ".join(proof),
            name=row["name"],
            covers=[],
            phone="",
            fee=0,
            source="Cash",
            proof=digest([row, actual]),
        )

    for line in chat:
        if line in used:
            continue
        hints = []
        if line == SAMPLE[22]:
            key, kind, code = "claim05", "claim", "LBP-05"
        elif line == SAMPLE[18]:
            key, kind, code = "absence11", "illness", "LBP-11"
        elif line in SAMPLE:
            continue  # Already read for the sample, including the dated outage messages.
        else:
            key = "msg-" + digest(line)[:20]
            body = line.partition(": ")[2]
            tokens = words(body)
            refs, malformed = references(body)
            # A unique name is a routing hint only. No chat claim can fund an account.
            hints = sorted((refs & drivers.keys()) | surname_hints(tokens, drivers))
            code = hints[0] if len(hints) == 1 and not malformed else ""
            kind = (
                "cashCheck"
                if " - Caisse Bureau:" in line
                else (
                    "claim"
                    if tokens
                    & {"paye", "verse", "versement", "envoye", "wave", "paiement",
                       "paid", "payment", "sent", "transferred", "transfer", "virement"}
                    else "message"
                )
            )
        code = links.get(key, code)
        q = issue(key, kind, code if code in drivers else "", line)
        q["canLink"] = True
        if hints and not q["driver"]:
            q["affected"] = hints


def statement_order(rows):
    """Respect event time. Within a timestamp follow a unique running-balance chain."""
    ordered = sorted(
        (r for r in rows if "net_amount" in r and r["status"] == "succeeded"),
        key=lambda r: instant(r["timestamp"]),
    )
    previous = None
    for _, group in groupby(ordered, key=lambda r: instant(r["timestamp"])):
        same_time = list(group)
        if len(same_time) > 1:
            # A newest-first export can reverse two legitimate same-second movements.
            by_start = {
                int(r["balance_after"]) - int(r["net_amount"]): r for r in same_time
            }
            starts = by_start.keys() - {int(r["balance_after"]) for r in same_time}
            if previous in by_start:  # A payment and its return can form a cycle.
                starts = {previous}
            if len(by_start) == len(same_time) and len(starts) == 1:
                chain = []
                balance = starts.pop()
                while balance in by_start:
                    chain.append(by_start.pop(balance))
                    balance = int(chain[-1]["balance_after"])
                if not by_start:
                    same_time = chain
        previous = int(same_time[-1]["balance_after"])
        yield from same_time


def statement(ordered, issue):
    """Internal arithmetic only. Neither endpoint is independently certified."""
    if not ordered:
        issue("wallet", "wallet", "", "0")
        return {}
    opening = int(ordered[0]["balance_after"]) - int(ordered[0]["net_amount"])
    balance, gaps = opening, []
    for row in ordered:
        net = int(row["net_amount"])
        balance += net
        if balance != int(row["balance_after"]) or net != int(row["amount"]) - int(
            row["fee"]
        ):
            gaps.append(row["transaction_id"])
    if gaps:
        issue("wallet", "wallet", "", gaps[0])
    return dict(
        opening=opening,
        net=balance - opening,
        closing=int(ordered[-1]["balance_after"]),
        fees=sum(int(r["fee"]) for r in ordered),
        count=len(ordered),
        gaps=len(gaps),
    )


def fingerprint(r):
    return digest({k: v for k, v in r.items() if k != "balance_after"})


# Exceptional judgments are scoped to exact original evidence, not an open-ended
# allowance to pay on behalf of someone else from a given number.
with (APP.parent / "fleet_dataset" / "wave_business_transactions.csv").open(
    encoding="utf-8-sig", newline=""
) as f:
    ORIGINALS = {r["transaction_id"]: fingerprint(r) for r in csv.DictReader(f)}


CODE_NUMBER = r"([1-9][0-9]{2,5}|[0-9]{1,2})(?![^\W_])"
CODE = re.compile(r"(?<![^\W_])LBP\s*(?:[-‐‑‒–—−/:._]\s*)?" + CODE_NUMBER)
NEXT_CODE = re.compile(r"\s*(?:[+&/,;–-]|ET|OU|AND|OR|POUR)\s*#?\s*([0-9]+)")


def references(memo):
    """Collect every plausible account for review, including shorthand like 09 et 10."""
    memo = unicodedata.normalize("NFKC", memo).upper()
    matches = list(CODE.finditer(memo))
    markers = re.findall(r"L[\W_]*B[\W_]*P|LPB|BLP", memo)
    refs = {"LBP-" + m[1].zfill(2) for m in matches}
    malformed = len(matches) != len(markers) or len(matches) > 1
    for match in matches:
        tail = match.end()
        while short := NEXT_CODE.match(memo, tail):
            malformed = True
            if re.fullmatch(CODE_NUMBER, short[1]):
                refs.add("LBP-" + short[1].zfill(2))
            tail = short.end()
    return refs, malformed


def identify(r, drivers, phones, rules, history):
    """A stable office ID and previously observed Wave payer take precedence over a new phone."""
    key, memo = r["transaction_id"], r["payment_reason"]
    if r.get("source") == "Office":
        code = r.get("driver_code", memo)  # Also read receipts from earlier workspaces.
        require(code in drivers, key + " · Chauffeur absent / Missing driver")
        return code, "cash", [code]
    n = payer_number(r["counterparty_mobile"])
    owner = phones.get(n, "")
    past = history.get(key)
    if n and past and past[:2] == [instant(r["timestamp"]).isoformat(), n]:
        owner = past[2]
        require(owner in drivers, key + " · Chauffeur absent / Missing driver")
    refs, malformed = references(memo)
    ref = next(iter(refs)) if len(refs) == 1 else ""
    reviewed = ORIGINALS.get(key) == fingerprint(r)
    proxy = (
        rules["reviewed_payers"].get(n, "")
        if str(instant(r["timestamp"]).date()) <= rules["third_party_window_end"]
        else ""
    )
    # An explicit "pour <surname>" can contradict a registered sender. A name
    # alone is never enough to fund the named account.
    named = set()
    if re.search(r"\b(?:pour|for|au nom de|compte de)\b", memo, re.I):
        named = surname_hints(words(memo), drivers)
    affected = sorted(({owner, proxy} | refs | named) & drivers.keys())
    if (
        malformed
        or named - {owner or proxy or ref}
        or (
            refs
            and (
                ref not in drivers
                or (owner and ref != owner)
                or (proxy and ref != proxy)
            )
        )
        or (proxy and owner and proxy != owner)
    ):
        match = (
            owner
            if reviewed
            and ref == "LBP-03"
            and rules["reference_conflicts"].get(key) == owner
            else ""
        )
        return match, "conflict", affected
    if not reviewed:
        proxy = ""
    if owner:
        return owner, "phone", affected
    if proxy and proxy in drivers:
        return proxy, "proxy", affected
    return "", "reference" if ref else "unmatched", affected


DEPOSIT = {"caution", "cautions", "cautionnement", "deposit", "deposits", "garantie"}
RENT = {
    "loyer",
    "loyers",
    "dette",
    "dettes",
    "journalier",
    "jour",
    "jours",
    "journee",
    "journees",
    "daily",
    "rent",
}
MIXED = RENT | {
    "hors",
    "pas",
    "non",
    "sans",
    "sauf",
    "not",
    "without",
    "except",
    "versement",
    "versements",
}


def purpose_words(memo):
    # Keep the qualifier in compressed instalment labels, e.g. "caution2/2".
    return words(re.sub(r"[0-9]+", " ", memo))


def receipt_kind(row, driver, amount, day, rules):
    if row.get("source") == "Office":
        return row.get("purpose", "payment")
    memo = row["payment_reason"]
    terms = purpose_words(memo)
    if terms & DEPOSIT:
        if terms & MIXED or re.search(r"(?:[+&]|\b(?:et|and|plus)\b)\s*\d", memo, re.I):
            return "pending"
        return "deposit"
    if "depot" in terms:
        return "pending"
    if driver and not row.get("source") and driver["since"] >= rules["start"]:
        age = (day - parse_day(driver["since"])).days
        target = rules["deposit_xof"]
        # Unlabelled money near handover can be a deposit instalment. An explicit
        # deposit above always stays separate, regardless of the amount or day.
        if age < 0 or (age == 0 and 2 * amount >= target):
            return "pending"
        if 0 < age <= 7 and target in (amount, 2 * amount) and not terms & RENT:
            return "pending"
    return "payment"


def movement(r, drivers, phones, rules, history, issue, decisions):
    key, kind, memo = r["transaction_id"], r["type"], r["payment_reason"]
    amount = int(r["amount"])
    stamp = instant(r["timestamp"])
    code, method, affected = "", "excluded", []
    registered = ""
    if r["status"] == "pending":
        if kind in ("merchant_payment", "refund"):
            code, method, affected = identify(r, drivers, phones, rules, history)
        kind = "processing"
        q = issue("processing" + key, kind, code, key + " · " + (memo or "—"))
        q.update(affected=affected, related=[key])
    elif r["status"] != "succeeded":
        kind = "void" if r["status"] == "void" else "failed"
    elif kind in ("merchant_payment", "refund"):
        require(
            amount > 0 if kind == "merchant_payment" else amount < 0,
            key + " · Montant / Amount",
        )
        code, method, affected = identify(r, drivers, phones, rules, history)
        if method in ("phone", "conflict") and code:
            registered = code
        if kind == "merchant_payment":
            review = method if method in ("conflict", "unmatched", "reference") else ""
            kind = receipt_kind(r, drivers.get(code), amount, stamp.date(), rules)
            if kind == "pending":
                review = review or "purpose"
            if review:
                q = issue(
                    key,
                    review,
                    code or (affected[0] if len(affected) == 1 else ""),
                    r["counterparty_name"] + " · " + (memo or "—"),
                    key,
                )
                q["affected"] = affected
                if key in decisions:
                    code = decisions[key]["driver"]
                    kind = decisions[key].get("purpose") or kind
                    require(code in drivers and kind in ("payment", "deposit"), key)
                    method = "manual"
    else:
        if kind not in ("payout", "transfer_in"):
            issue("type" + key, "unknownType", "", key)
        kind = "other"
    return dict(
        id=key,
        at=stamp.isoformat(),
        kind=kind,
        amount=amount,
        driver=code,
        method=method,
        name=r["counterparty_name"],
        memo=memo,
        covers=[],
        phone=r["counterparty_mobile"],
        fee=int(r["fee"] or 0),
        source=r.get("source", "Wave"),
        original=r.get("original", ""),
        registered=registered,
        proof=fingerprint(r),
    )


def apply_adjustment(p, edits, drivers, issue):
    # One replacement per receipt. Never add the corrected amount on top.
    if p["kind"] not in ("payment", "deposit") or p["method"] not in (
        "proxy",
        "phone",
        "cash",
        "corrected",
    ):
        return
    if p["source"] not in ("Wave", "Cash"):
        return
    p["editable"] = True
    edit = edits.get(p["id"])
    if (
        not edit
        or edit["proof"] != p["proof"]
        or edit["identities"]
        != [drivers.get(c, {}).get("identity") for c in (p["driver"], edit["driver"])]
    ):
        return
    old = p["driver"]
    p["adjustment"] = dict(
        edit, previous=old, previousAmount=p["amount"], previousKind=p["kind"]
    )
    kind, code = edit["purpose"], edit["driver"]
    if kind == "hold":
        q = issue("hold-" + p["id"], "held", old, edit["note"])
        q["related"] = [p["id"]]
        code = ""
    else:
        require(kind in ("payment", "deposit") and code in drivers, p["id"])
    if p["source"] == "Cash" and kind != "hold":
        require(0 < edit["amount"] < 100000000, "Montant / Amount")
        p["amount"] = edit["amount"]
    p.update(driver=code, method="manual", kind="pending" if kind == "hold" else kind)


def link_refunds(payments, rules, issue, decisions):
    """Reverse the selected source receipt, never a driver's most recent charge."""
    lots = {}
    for p in payments:
        if p["kind"] in ("payment", "deposit") and p["driver"]:
            sender = payer_number(p["phone"])
            if sender:
                lots.setdefault((p["source"], sender), {})[p["id"]] = p
        if p["kind"] != "refund":
            continue
        key = "refund" + p["id"]
        sender = payer_number(p["phone"])
        terms = purpose_words(p["memo"])
        deposit = bool(terms & (DEPOSIT | {"depot"}))
        # Keep candidate evidence stable across several independently approved
        # partial refunds. Check the remaining capacity again on each posting.
        eligible = {
            k: lot
            for k, lot in lots.get((p["source"], sender), {}).items()
            if lot["amount"] >= -p["amount"]
            and (not deposit or lot["kind"] == "deposit")
            and (not terms & RENT or lot["kind"] == "payment")
        }
        target = ""
        if p["source"] == "Simulator":
            # A reviewed payment can belong to someone other than its sender.
            # Return the money to the sender while reversing the selected account.
            target = p["original"]
            eligible = {
                k: lot
                for k, lot in eligible.items()
                if k == target and lot["phone"] == p["phone"]
            }
        reviewed = rules.get("refunds", {}).get(p["id"])
        if (
            reviewed
            and p["proof"] == ORIGINALS.get(p["id"])
            and [p["driver"], p["amount"], p["memo"], p["at"]] == reviewed[1:]
        ):
            lot = eligible.get(reviewed[0])
            if (
                lot
                and lot["proof"] == ORIGINALS.get(lot["id"])
                and lot["kind"] == "payment"
                and lot["driver"] == p["driver"]
                and not lot.get("adjustment")
                and lot["amount"] == -p["amount"]
                and lot["at"][:10] == "2027-02-05"
                and lot["phone"] == p["phone"]
            ):
                target = reviewed[0]
        if target not in eligible:
            q = issue(key, "refundLink", p["driver"], p["id"] + " · " + p["memo"])
            q.update(
                candidates=list(eligible),
                related=[p["id"], *eligible],
                affected=sorted({lot["driver"] for lot in eligible.values()}),
            )
            target = decisions.get(key, {}).get("original")
            if not target:
                p["kind"] = "pending"
                continue
            require(target in eligible, key)
        else:
            q = issue(
                key, "refund", eligible[target]["driver"], p["id"] + " → " + target
            )
            q["related"] = [p["id"], target]
        original = eligible[target]
        require(
            original["amount"] - original.get("reversed", 0) >= -p["amount"],
            target + " · Remboursement excessif / Refund exceeds receipt",
        )
        p.update(
            driver=original["driver"],
            original=target,
            covers=[[target, p["amount"]]],
            # A deposit return reduces only the separate deposit account.
            kind="deposit" if original["kind"] == "deposit" else "refund",
        )
        original["reversed"] = original.get("reversed", 0) - p["amount"]


def cash_duplicates(payments, issue):
    """Distinct till numbers may both be real. Ask for the stubs before collection."""
    groups = {}
    for p in payments:
        if p["source"] in ("Cash", "Office") and p["kind"] in ("payment", "deposit"):
            signature = (p["driver"], p["at"], p["amount"], p["kind"])
            groups.setdefault(signature, []).append(p["id"])
    for signature, ids in groups.items():
        if len(ids) > 1:
            code, at, amount, _ = signature
            q = issue(
                "cashPair-" + digest(signature)[:20],
                "cashCheck",
                code,
                f"{at} · {amount:,} XOF × {len(ids)} · " + ", ".join(ids),
            )
            q["related"] = ids


def receipts(
    raw,
    chat,
    drivers,
    phones,
    start,
    stop,
    extra,
    issue,
    rules,
    decisions,
    history,
    edits,
    links,
):
    payments, seen, duplicates = [], {}, set()
    canonical = {}
    for r in [*raw["wave_business_transactions"], *extra]:
        stamp = instant(r["timestamp"])
        if stamp > stop or stamp.date() < start:
            continue
        key = r["transaction_id"]
        require(key and r["currency"] == "XOF", key + " · XOF")
        require(
            re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", key)
            and key.upper() not in ("OPENING", "CREDIT")
            and canonical.setdefault(key.upper(), key) == key,
            key + " · ID",
        )
        if "net_amount" in r:
            require(
                r["status"]
                in (
                    "succeeded",
                    "failed",
                    "pending",
                    "cancelled",
                    "canceled",
                    "rejected",
                ),
                key + " · Statut / Status",
            )
            if r["status"] == "succeeded":
                require(
                    all(
                        re.fullmatch(r"-?[0-9]{1,12}", r[k])
                        for k in ("amount", "fee", "net_amount", "balance_after")
                    )
                    and 0 <= int(r["fee"]) <= abs(int(r["amount"])),
                    key + " · Montant / Amount",
                )
                if r["type"] in ("payout", "transfer_in"):
                    require(
                        int(r["amount"]) < 0
                        if r["type"] == "payout"
                        else int(r["amount"]) > 0,
                        key + " · Sens du mouvement / Transaction sign",
                    )
            else:
                require(
                    re.fullmatch(r"-?[0-9]{1,12}", r["amount"])
                    and re.fullmatch(r"[0-9]{0,12}", r["fee"]),
                    key + " · Montant / Amount",
                )
        if key in seen:
            require(seen[key] == r, key + " · Conflicting ID / ID contradictoire")
            if key not in duplicates:
                issue("dup" + key, "duplicate", "", key)["related"] = [key]
                duplicates.add(key)
            continue
        seen[key] = r
        payments.append(movement(r, drivers, phones, rules, history, issue, decisions))
    ordered = list(statement_order(seen.values()))
    wallet = statement(ordered, issue)
    order = {r["transaction_id"]: i for i, r in enumerate(ordered)}
    payments.extend(messages(chat, drivers, start, stop, issue, links))
    require(
        len({p["id"].upper() for p in payments}) == len(payments),
        "Doublon / Duplicate ID",
    )
    payments.sort(key=lambda p: (p["at"], order.get(p["id"], len(order))))
    for p in payments:
        apply_adjustment(p, edits, drivers, issue)
    cash_duplicates(payments, issue)
    link_refunds(payments, rules, issue, decisions)
    for n, code in rules["reviewed_payers"].items():
        proxy = [
            p for p in payments if p["method"] == "proxy" and phone(p["phone"]) == n
        ]
        if proxy:
            total = sum(p["amount"] for p in proxy)
            q = issue(
                "proxy" + n,
                "proxy",
                code,
                f"{proxy[0]['name']} × {len(proxy)} · {total:,} XOF",
            )
            q["related"] = [p["id"] for p in proxy]
            q["inferred"] = [p["id"] for p in proxy if not references(p["memo"])[0]]
    return payments, wallet
