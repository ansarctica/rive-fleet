"""Operator evidence, independent of the HTTP and browser storage adapters."""

import csv
import io
import re
from . import gateway
from .common import DAY, instant, parse_day, require
from .ledger import RULES, max_close_days
from .receipts import digest

TILL = "receipt_id,timestamp,driver_code,amount_xof,purpose".split(",")


def cash_entry(state, drivers, fields):
    code = fields["driver"]
    ref = fields["ref"].strip().upper()
    purpose = fields.get("purpose", "payment")
    require(
        code in drivers
        and re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,63}", ref)
        and not ref.startswith(("CASH-", "WA-"))
        and ref != "EXAMPLE",
        "Receipt / Reçu",
    )
    require(purpose in ("payment", "deposit"), "Affectation / Purpose")
    stamp = instant(fields["at"])
    require(instant(RULES["start"]) <= stamp <= instant(state["cutoff"]), "Date")
    amount = str(fields["amount"])
    require(amount.isdecimal() and 0 < int(amount) < 100000000, "Montant / Amount")
    return dict(
        transaction_id="CASH-" + ref,
        timestamp=stamp.isoformat(),
        status="succeeded",
        type="merchant_payment",
        amount=int(amount),
        fee=0,
        currency="XOF",
        counterparty_name=drivers[code]["name"],
        counterparty_mobile=drivers[code]["phone"],
        payment_reason=code,
        source="Office",
        driver_code=code,
        purpose=purpose,
    )


def record_cash(state, before, data, *, batch=False):
    """Never accept a different amount or a previously voided receipt as a replay."""
    if batch:
        reader = csv.DictReader(
            io.StringIO(data["register"].lstrip("\ufeff")), strict=True
        )
        require(reader.fieldnames == TILL, ", ".join(TILL))
        rows = list(reader)
        require(rows, "Caisse vide / Empty till file")
        fields = []
        for i, r in enumerate(rows, 2):
            require(
                None not in r
                and None not in r.values()
                and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["timestamp"]),
                f"CSV · {i}",
            )
            fields.append(
                dict(
                    ref=r["receipt_id"],
                    amount=r["amount_xof"],
                    driver=r["driver_code"],
                    at=r["timestamp"],
                    purpose=r["purpose"],
                )
            )
    else:
        fields = [data]
    keys = {p["id"].upper() for p in before["payments"]}
    saved = {r["transaction_id"]: r for r in state["extra"]}
    added, repeated, days = [], 0, set()
    for f in fields:
        row = cash_entry(state, before["drivers"], f)
        key = row["transaction_id"]
        days.add(row["timestamp"][:10])
        require(key[5:] not in keys, "Reçu déjà enregistré / Receipt already recorded")
        if key in keys:
            prior = saved.get(key)
            require(
                batch
                and prior
                and all(
                    row[k] == prior[k]
                    for k in (
                        "timestamp",
                        "amount",
                        "purpose",
                        "status",
                        "driver_code",
                        "source",
                    )
                ),
                "Conflit ou doublon / Conflict or duplicate · " + key,
            )
            repeated += 1
            continue
        keys.add(key)
        saved[key] = row
        added.append(row)
    require(len(days) == 1, "Une seule date par caisse / One date per till file")
    date = days.pop()
    existing = sum(
        p["amount"]
        for p in before["payments"]
        if p["source"] in ("Cash", "Office")
        and p["kind"] in ("payment", "deposit")
        and p["at"].startswith(date)
    )
    total = existing + sum(x["amount"] for x in added)
    if batch:
        require(date >= RULES["cutoff"][:10], "Période exemple / Sample dates")
        require(date < state["cutoff"][:10], "Journée incomplète / Incomplete day")
        if data["op"] == "tillPreview":
            return dict(
                date=date,
                added=len(added),
                repeated=repeated,
                existing=existing,
                total=total,
                rows=[
                    [r["transaction_id"], r["driver_code"], r["amount"], r["purpose"]]
                    for r in added
                ],
            )
        require(
            str(data.get("counted", "")).isdecimal() and int(data["counted"]) == total,
            "Écart de caisse / Counted cash differs from receipts",
        )
    state["extra"].extend(added)
    return (
        date
        + " · "
        + (
            " / ".join(
                x["transaction_id"]
                + " "
                + x["driver_code"]
                + " "
                + x["purpose"]
                + " "
                + str(x["amount"])
                for x in added
            )
            or "0"
        )
        + " XOF"
    )


def downtime(state, before, data):
    """A local incident is evidence. The separate decision uses the normal waiver checks."""
    records = state.setdefault("incidents", [])
    note = data["note"].strip()
    require(3 <= len(note) <= 500, "Note")
    if data["op"] == "cancelIncident":
        row = next(x for x in records if x["id"] == data["key"])
        records.remove(row)
        return row["id"] + " · " + note
    vehicle = data["vehicle"]
    require(vehicle in before["cars"], "Véhicule / Vehicle")
    day = parse_day(data["date"])
    require(parse_day(before["start"]) <= day <= parse_day(before["end"]) + DAY, "Date")
    row = dict(
        id=f"OPS-{state['rev'] + 1}",
        vehicle=vehicle,
        date_debut=str(day),
        date_fin=str(day),
        motif=note,
        signale_par=data["reviewer"].strip(),
        commentaire="",
    )
    require(1 < len(row["signale_par"]) <= 80, "Nom / Name")
    records.append(row)
    return " · ".join([row["id"], vehicle, str(day), note])


def follow_up(state, before, data):
    """A promise to call back affects contact only. It never posts a receipt."""
    code = data["driver"]
    require(code in before["drivers"], "Chauffeur / Driver")
    note = data["note"].strip()
    require(3 <= len(note) <= 500, "Note")
    plans = state.setdefault("followUps", {})
    if data["op"] == "cancelFollowUp":
        require(code in plans, "Suivi / Follow-up")
        plans.pop(code)
        return code + " · " + note
    date = parse_day(data["date"])
    require(before["drivers"][code]["balance"] > 0, "Compte soldé / Already settled")
    require(
        instant(state["cutoff"]).date()
        < date
        <= parse_day(before["start"]) + DAY * max_close_days(),
        "Choisir une date de suivi future / Choose a future follow-up date",
    )
    plans[code] = dict(date=str(date), note=note, since=state["cutoff"])
    return " · ".join([code, str(date), note])


def backup(state):
    return dict(
        format="rive-1", rules=digest(RULES), state=state, checksum=digest(state)
    )


def unpack(payload):
    # A checksum detects corruption, not forgery. Only open trusted local copies.
    s = payload["state"]
    require(
        payload["format"] == "rive-1"
        and payload["rules"] == digest(RULES)
        and digest(s) == payload["checksum"],
        "Sauvegarde incompatible / Incompatible backup",
    )
    require(
        type(s["rev"]) is int
        and isinstance(s["log"], list)
        and isinstance(s["events"], list)
        and [x for x in s["extra"] if x["source"] != "Office"]
        == [gateway.normalize(event) for event in s["events"]]
        and len({event["id"] for event in s["events"]}) == len(s["events"]),
        "Backup",
    )
    require(instant(s["cutoff"]).isoformat(timespec="minutes") == s["cutoff"], "Date")
    for plan in s.get("followUps", {}).values():
        require(
            instant(plan["since"]) <= instant(s["cutoff"])
            and instant(plan["since"]).date()
            < parse_day(plan["date"])
            <= parse_day(RULES["start"]) + DAY * max_close_days()
            and 3 <= len(plan["note"].strip()) <= 500,
            "Suivi / Follow-up",
        )
    for alert in s.get("alerts", []):
        require(alert["kind"] == "importChange" and not alert["tx"], "Backup")
    return s
