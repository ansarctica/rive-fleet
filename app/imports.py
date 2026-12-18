"""Review continuity and differences against the last accepted cumulative close."""

import csv
import io

from . import ownership
from .common import instant, parse_day, phone, require
from .ledger import RULES, close, read_files
from .receipts import digest


def report(state, rules=RULES, *, phone_aliases=None):
    result = close(
        state["files"],
        state["cutoff"],
        state["decisions"],
        state["extra"],
        rules,
        history=state.get("history"),
        edits=state.get("edits"),
        links=state.get("links"),
        simulated=state.get("messages", []),
        incidents=state.get("incidents", []),
        phone_aliases=phone_aliases,
    )
    if "ownership" in state:
        ownership.validate(state, result)
    result["localIncidents"] = [r["id"] for r in state.get("incidents", [])]
    result["notes"] = state.get("notes", {})
    for code, plan in state.get("followUps", {}).items():
        require(code in result["drivers"], code + " · Suivi / Follow-up")
        account = result["drivers"][code]
        if account["balance"] > 0:
            status = "waiting" if plan["date"] > result["cutoff"][:10] else "due"
            account["followUp"] = dict(plan, status=status)
    result["portalChecked"] = bool(state.get("portal"))
    keys = {i["key"] for i in result["issues"]}
    for alert in state.get("alerts", []):
        require(alert["key"] not in keys, alert["key"])
        result["issues"].append(
            dict(alert, decision=state["decisions"].get(alert["key"]))
        )
    return result


def evidence(snapshot, decisions=None):
    """Bind an approval to all the underlying receipts, independent of FIFO."""
    payments = {p["id"]: p for p in snapshot["payments"]}
    result = {}
    for case in snapshot["issues"]:
        # A matched report depends on that receipt, including reversals.
        # A later, unrelated payment should not reopen yesterday's match.
        # Rejections still depend on the full set of candidates.
        match = (decisions or {}).get(case["key"], {}).get("matchedReceipt")
        if match:
            if match not in case.get("related", []) or payments[match]["driver"] != case["driver"]:
                continue
            case = dict(case, related=[match], reversed=payments[match].get("reversed", 0))
        ids = case.get("related", []) + ([case["tx"]] if case["tx"] else [])
        transactions = [
            {
                k: v
                for k, v in payments[key].items()
                if k not in ("covers", "reversed", "partial")
            }
            for key in ids
        ]
        codes = set(case.get("affected", [])) | {case["driver"]}
        identities = [snapshot["drivers"][c]["identity"] for c in sorted(codes) if c]
        result[case["key"]] = digest(
            [
                {k: v for k, v in case.items() if k != "decision"},
                transactions,
                identities,
            ]
        )
    return result


def revalidate(s):
    """Discard stale amendments first, then check decisions against the new evidence."""
    clean = report(dict(s, decisions={}))
    edits = s.get("edits", {})
    s["edits"] = {
        p["id"]: edits[p["id"]] for p in clean["payments"] if p.get("adjustment")
    }
    previous = s["decisions"]
    # A beneficiary choice can create or clear a deposit or refund case.
    # Replay those choices before validating reviews of the resulting accounts.
    primary = evidence(clean, previous)
    s["decisions"] = {
        key: choice
        for key, choice in previous.items()
        if choice.get("driver")
        and choice["evidence"] == primary.get(key)
        and choice.get("beneficiary")
        == clean["drivers"].get(choice["driver"], {}).get("identity")
    }
    effective = report(s) if s["decisions"] else clean
    valid = evidence(effective, previous) if effective is not clean else primary
    # A linked return changes the deposit total and can disqualify a claim's
    # receipt. Validate the links against the unrefunded lots, then the reviews
    # against what was actually posted.
    refunds = {q["key"] for q in effective["issues"] if q["kind"] == "refundLink"}
    linked = {
        key: choice
        for key, choice in previous.items()
        if key in refunds
        and choice.get("original")
        and choice["evidence"] == valid[key]
    }
    if linked:
        s["decisions"].update(linked)
        valid = evidence(report(s), previous)
    s["decisions"].update(
        {
            key: choice
            for key, choice in previous.items()
            if key not in refunds
            and not choice.get("driver")
            and choice["evidence"] == valid.get(key)
        }
    )
    return len(previous) - len(s["decisions"]) + len(edits) - len(s["edits"])


def wave(snapshot):
    return {p["id"]: p for p in snapshot["payments"] if p["source"] == "Wave"}


def check_wallet(s, before, after, data):
    require(
        after["wallet"],
        "Relevé Wave vide à cette date / Empty Wave statement at cutoff",
    )
    require(
        not after["wallet"]["gaps"],
        "Écart Wave / Check statement · "
        + next((i["evidence"] for i in after["issues"] if i["kind"] == "wallet"), ""),
    )
    # A manual cross-check belongs to a specific file and cutoff, not to the account forever.
    if data.get("opening") not in (None, "") or data.get("closing") not in (None, ""):
        for field in ("opening", "closing"):
            value = str(data.get(field, ""))
            require(
                value.lstrip("-").isdecimal() and int(value) == after["wallet"][field],
                "Vérifier les deux soldes Wave / Check both Wave portal balances",
            )
        s["portal"] = {k: after["wallet"][k] for k in ("opening", "closing")}
    elif (
        s["cutoff"] != before["cutoff"]
        or "wave_business_transactions.csv" in data["files"]
    ):
        s.pop("portal", None)


def revised_accounts(before, after):
    """Compare only dates that were already closed, including opening debt."""

    def schedule(report):
        return {
            (code, day["date"]): (day.get("vehicle"), day["due"])
            for code, d in report["drivers"].items()
            for day in d["days"]
            if day["date"] == "opening" or day["date"] <= before["end"]
        }

    prior, proposed = schedule(before), schedule(after)
    return sorted(
        {
            k[0]
            for k in prior.keys() | proposed.keys()
            if prior.get(k) != proposed.get(k)
        }
    )


def compare(before, after, previous, new):
    """Return the operator preview and the evidence to retain for contact holds."""
    old, current = wave(before), wave(after)
    removed = sorted(old.keys() - current.keys())
    changed = sorted(
        k for k in old.keys() & current.keys() if old[k]["proof"] != current[k]["proof"]
    )
    added = sorted(current.keys() - old.keys())
    missing = set(before["drivers"]) - set(after["drivers"])
    require(
        not missing,
        "Conserver les comptes / Retain accounts " + ", ".join(sorted(missing)),
    )
    identities = [
        c
        for c, d in before["drivers"].items()
        if d["identity"] != after["drivers"][c]["identity"]
    ]
    changed_posts = [
        k
        for k in sorted(old.keys() & current.keys())
        if any(
            old[k][field] != current[k][field]
            for field in ("driver", "amount", "kind", "at", "phone")
        )
    ]
    affected = {
        p[k]["driver"]
        for p in (old, current)
        for k in removed + changed_posts
        if k in p
    }
    affected.discard("")
    affected.update(identities)
    revised = revised_accounts(before, after)
    affected.update(revised)
    advanced = after["cutoff"] > before["cutoff"]
    new_activity = sum(before["cutoff"] + ":00" < p["at"] for p in current.values())
    dropped_chat = set(previous["chat"]) - set(new["chat"])
    lost_claims = [
        q
        for q in before["issues"]
        if q.get("canLink")
        and not q["decision"]
        and q["evidence"] in dropped_chat
        and q["kind"] in ("claim", "cashCheck")
    ]
    affected.update(q["driver"] for q in lost_claims if q["driver"])
    dropped_incidents = {r["id"] for r in previous["downtime_log"]} - {
        r["id"] for r in new["downtime_log"]
    }
    gaps = [
        q["evidence"]
        for q in after["issues"]
        if q["kind"] == "assignment" and not q["decision"]
    ]
    new_gaps = set(gaps) - {
        q["evidence"] for q in before["issues"] if q["kind"] == "assignment"
    }
    needs_note = bool(
        new_gaps
        or identities
        or removed
        or changed_posts
        or revised
        or dropped_chat
        or dropped_incidents
        or (advanced and not new_activity)
    )

    def posting(p):
        return [p["driver"], p["amount"], p["kind"], p["at"]] if p else None

    changes = [
        [key, posting(old.get(key)), posting(current.get(key))]
        for key in removed + changed + sorted(set(changed_posts) - set(changed)) + added
    ]
    totals = [
        [code, before["drivers"].get(code, {}).get("balance"), d["balance"]]
        for code, d in after["drivers"].items()
        if code in affected
        or before["drivers"].get(code, {}).get("balance") != d["balance"]
    ]
    summary = dict(
        counts=after["counts"],
        debt=sum(max(d["balance"], 0) for d in after["drivers"].values()),
        payments=len(after["payments"]),
        removed=removed,
        changed=changed,
        added=added,
        changes=changes,
        balances=totals,
        identities=identities,
        retained={
            code: [
                k
                for k, p in old.items()
                if p["driver"] == code and k in current and current[k]["driver"] == code
            ]
            for code in identities
        },
        revised=revised,
        gaps=gaps,
        tripFeed=[q["evidence"] for q in after["issues"] if q["kind"] == "tripFeed"],
        advanced=advanced,
        newActivity=new_activity,
        lostMessages=len(dropped_chat),
        lostIncidents=sorted(dropped_incidents),
        needsNote=needs_note,
        wallet=after["wallet"],
    )
    hold = None
    if (
        removed
        or changed_posts
        or revised
        or identities
        or dropped_incidents
        or lost_claims
    ):
        hold = dict(
            kind="importChange",
            driver=next(iter(affected)) if len(affected) == 1 else "",
            affected=sorted(affected),
            tx="",
            evidence=" · ".join(
                [
                    after["cutoff"],
                    *removed,
                    *changed_posts,
                    *sorted(dropped_incidents),
                    *(q["evidence"] for q in lost_claims),
                    *sorted(affected),
                ]
            ),
        )
    return summary, hold


def append_statement(previous, incoming, cutoff):
    """Merge an incremental provider file without accepting any rewrite or silent deletion."""
    key = "wave_business_transactions.csv"
    require(key in incoming, "Wave CSV")
    rows = previous["wave_business_transactions"]
    known = {r["transaction_id"]: r for r in rows}
    additions = read_files({key: incoming[key]})["wave_business_transactions"]
    require(additions, "Wave CSV")
    for row in additions:
        tx = row["transaction_id"]
        require(
            instant(RULES["start"]) <= instant(row["timestamp"]) <= instant(cutoff),
            tx + " · Date",
        )
        if tx in known:
            require(known[tx] == row, tx + " · Conflit / Conflicting ID")
        else:
            rows.append(row)
            known[tx] = row
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return dict(incoming, **{key: out.getvalue()})


def rate_scenario(s, before, data):
    """A non-posting variation. Recompute all allocations using the actual engine."""
    category, day, amount = data["category"], data["since"], str(data["rate"])
    require(
        category in {c["category"] for c in before["cars"].values()},
        "Catégorie / Category",
    )
    require(
        parse_day(before["start"]) <= parse_day(day) <= parse_day(before["end"]), "Date"
    )
    require(amount.isdecimal() and 0 < int(amount) < 100000000, "Tarif / Rate")
    effective = dict(RULES.get("rates_from", {}))
    key = next(
        (
            key
            for key in effective
            if parse_day(key) == parse_day(day) and category in effective[key]
        ),
        day,
    )
    effective[key] = {**effective.get(key, {}), category: int(amount)}
    after = report(s, dict(RULES, rates_from=effective))
    changes = []
    for code, d in after["drivers"].items():
        old = before["drivers"][code]["balance"]
        if d["balance"] != old:
            changes.append([code, old, d["balance"], d["behind"]])
    return dict(
        changes=changes,
        overdue=sum(max(0, d["balance"]) for d in after["drivers"].values()),
    )


def prepare(s, before, data):
    """Compute the same proposed close for preview and commit. Never trust client totals."""
    old = wave(before)
    previous = read_files(s["files"])
    history = s.setdefault("history", {})
    for key, p in old.items():
        if p.get("registered"):
            history[key] = [p["at"], phone(p["phone"]), p["registered"]]
    incoming = data["files"]
    if data.get("appendWave"):
        require(
            set(incoming) == {"wave_business_transactions.csv"},
            "Wave CSV uniquement / Wave CSV only",
        )
        incoming = append_statement(read_files(s["files"]), incoming, data["cutoff"])
    s["files"].update(incoming)
    s["cutoff"] = instant(data["cutoff"]).isoformat(timespec="minutes")
    require(s["cutoff"] >= before["cutoff"], "Clôture antérieure / Earlier cutoff")
    reopened = revalidate(s)
    after = report(s)
    check_wallet(s, before, after, data)
    summary, hold = compare(before, after, previous, read_files(s["files"]))
    summary.update(
        reopened=reopened,
        portalChecked=bool(s.get("portal")),
        appendWave=bool(data.get("appendWave")),
    )
    advanced = summary["advanced"]
    if data["op"] == "preview":
        return summary
    note = data.get("note", "").strip()
    require(
        not advanced or data.get("confirmed") is True,
        "Confirmer les sources / Confirm coverage",
    )
    require(
        not summary["needsNote"] or 3 <= len(note) <= 500,
        "Justifier les écarts / Explain changes",
    )
    # Acknowledging a replacement is distinct from authorizing collection.
    if hold:
        hold["key"] = f"import-{s['rev'] + 1}"
        if note:
            hold["evidence"] += " · " + note
        s.setdefault("alerts", []).append(hold)
    return " · ".join(
        filter(
            None,
            [
                ("Wave + " if data.get("appendWave") else "")
                + " + ".join(data["files"]),
                s["cutoff"],
                "✓" if advanced else "",
                "Wave ✓" if s.get("portal") else "",
                note,
            ],
        )
    )
