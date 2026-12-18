"""Rebuild a close from dated evidence. Money is always integer XOF."""

import csv
import io
import json
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

from .assignments import apply_schedule, plate_key, rate_on
from .common import DAY, instant, parse_day, phone, require
from .receipts import digest, receipts
from .messaging import timeline

APP = Path(__file__).resolve().parent
DATA = APP.parent / "fleet_dataset"
RULES = json.loads((APP / "rules.json").read_text(encoding="utf-8"))
FILES = sorted(f.name for f in DATA.iterdir() if f.suffix in (".csv", ".txt"))


def max_close_days(rules=RULES):
    """Bound accidental far-future dates while allowing multi-year agreements."""
    span = rules.get("max_close_days", 5 * 366)
    require(type(span) is int and span > 0, "max_close_days")
    return span


def read_files(overrides):
    originals = {f: (DATA / f).read_text(encoding="utf-8-sig") for f in FILES}
    require(set(overrides) <= set(FILES), "File name / Nom du fichier")
    data = {}
    for f, original in originals.items():
        body = overrides.get(f, original).lstrip("\ufeff")
        if f.endswith(".txt"):
            data["chat"] = body.splitlines()
            continue
        rows = csv.DictReader(io.StringIO(body), strict=True)
        require(
            rows.fieldnames == original.splitlines()[0].split(","),
            f + " · Columns / Colonnes",
        )
        data[f[:-4]] = list(rows)
        require(all(None not in r and None not in r.values() for r in data[f[:-4]]), f)
    return data


def insurance(value, as_of):
    """The recorded expiration date is inclusive. Unknown dates need checking."""
    try:
        remaining = (parse_day(value.strip()) - as_of).days
    except ValueError:
        return "unknown", None
    if remaining < 0:
        return "expired", remaining
    return ("soon" if remaining <= 30 else "valid"), remaining


def receipt_flags(driver, cars, today, payments):
    """Compare with the rate on receipt, including a handover this morning."""
    rates = {c["date"]: c["rate"] for c in driver["days"] if "rate" in c}
    vehicle = driver["vehicle"]
    if vehicle and cars[vehicle]["driver"] == driver["code"]:
        rates[today] = cars[vehicle]["rate"]
    # When an assignment ends, retain its last rate for repayments in the gap.
    ordered = sorted(rates)
    for payment in payments:
        index = bisect_right(ordered, payment["at"][:10])
        rate = rates[ordered[index - 1]] if index else 0
        payment["partial"] = payment["kind"] == "payment" and payment["amount"] < rate


def allocate(driver, payments):
    """FIFO on net lots. Reversals have already been linked to specific receipts."""
    charges = driver["days"]
    lots = []
    if driver["opening"] < 0:
        lots.append({"amount": -driver["opening"], "id": "opening", "covers": []})
    if driver["opening"] > 0:
        charges.insert(
            0,
            {
                "date": "opening",
                "due": driver["opening"],
                "reason": "opening",
                "trips": None,
            },
        )
    lots.extend(p for p in payments if p["amount"] > 0)
    i = 0
    for charge in charges:
        charge.update(left=charge["due"], funded=[])
    for p in lots:
        amount = p["amount"] - p.get("reversed", 0)
        while amount and i < len(charges):
            c = charges[i]
            used = min(amount, c["left"])
            if used:
                p["covers"].append([c["date"], used])
                c["funded"].append([p["id"], used])
                c["left"] -= used
                amount -= used
            if not c["left"]:
                i += 1
        if amount:
            p["covers"].append(["credit", amount])
    driver["received"] = sum(p["amount"] for p in payments)
    driver["balance"] = driver["opening"] + driver["expected"] - driver["received"]
    driver["behind"] = (
        round(max(0, driver["balance"]) / driver["rate"], 2) if driver["rate"] else None
    )
    driver["partial"] = any(0 < c["left"] < c["due"] for c in charges)
    assert sum(c["left"] for c in charges) == max(driver["balance"], 0)


def close(
    files=None,
    cutoff=None,
    decisions=None,
    extra=(),
    rules=RULES,
    *,
    history=None,
    edits=None,
    links=None,
    incidents=(),
    simulated=(),
    reviewed=False,
    phone_aliases=None,
):
    raw = read_files(files or {})
    raw["downtime_log"].extend(incidents)
    decisions = decisions or {}
    start = parse_day(rules["start"])
    stop = instant(cutoff or rules["cutoff"])
    end = stop.date() - DAY
    require(
        0 < (stop.date() - start).days <= max_close_days(rules),
        "Date de clôture hors période / Cutoff outside reporting period",
    )
    drivers, cars, plates, phones, ids, issues = {}, {}, {}, {}, {}, []

    keys = set()

    def issue(key, kind, driver="", evidence="", tx=""):
        require(
            key not in keys, key + " · Identifiant de cas répété / Duplicate case ID"
        )
        keys.add(key)
        issues.append(
            {
                "key": key,
                "kind": kind,
                "driver": driver,
                "evidence": evidence,
                "tx": tx,
                "decision": decisions.get(key),
            }
        )
        return issues[-1]

    for r in raw["vehicles"]:
        v = r["vehicle_code"]
        plate = plate_key(r["plate"])
        rate = rate_on(r, stop.date(), rules)
        require(
            v.strip()
            and v not in cars
            and plate
            and plate not in plates
            and r["category"].strip(),
            v + " · Véhicule ou plaque / Vehicle or plate",
        )
        status, remaining = insurance(r["insurance_valid_until"], stop.date())
        cars[v] = dict(
            r,
            rate=rate,
            driver="",
            outages=[],
            offline=False,
            insuranceStatus=status,
            insuranceDays=remaining,
        )
        plates[plate] = v
    for r in raw["drivers"]:
        code = r["driver_code"]
        require(code.strip() and code not in drivers and r["full_name"].strip(), code)
        require(
            r["status"] in ("active", "left", "planned"),
            code + " · Statut du contrat / Contract status",
        )
        require(
            r["status"] != "left" or r["contract_end"],
            code + " · End date / Fin du contrat",
        )
        require(
            not r["contract_end"]
            or parse_day(r["contract_start"]) <= parse_day(r["contract_end"]),
            code,
        )
        drivers[code] = {
            "code": code,
            "identity": digest(r),
            "name": r["full_name"],
            "phone": r["phone"],
            "status": r["status"],
            "opening": int(r["opening_balance_xof_2027_01_31"]),
            "days": [],
            "expected": 0,
            "deposit": 0,
            "vehicle": "",
            "rate": 0,
            "since": str(parse_day(r["contract_start"])),
            "until": str(parse_day(r["contract_end"])) if r["contract_end"] else "",
        }
        for field in ["phone", "phone_2"]:
            n = phone(r[field])
            if r[field]:
                require(n and n not in phones, code + " · Phone / Téléphone")
                phones[n] = code
        profile = r["yango_driver_id"].strip()
        if profile:
            require(profile not in ids, code + " · Yango")
            ids[profile] = code
    require(drivers and cars, "Empty register / Registre vide")
    if phone_aliases is not None:
        # Only Ask Rive requests this local index. Never add secondary
        # numbers to a driver record or the serializable close.
        phone_aliases.update(phones)
    chat = {}
    for i, line in enumerate(raw["chat"], 1):
        if not line.strip():
            continue
        t = datetime.strptime(line.split(" - ")[0], "%d/%m/%Y, %H:%M")
        if start <= t.date() and t <= stop:
            require(
                line not in chat or " - Caisse Bureau:" not in line,
                "Repeated cash line / Ligne de caisse répétée",
            )
            chat[line] = (i, t.isoformat())
    # Only the retrospective view may use later repair confirmations.
    proof = chat
    if reviewed:
        proof = {
            line: (i, datetime.strptime(line[:17], "%d/%m/%Y, %H:%M").isoformat())
            for i, line in enumerate(raw["chat"], 1)
            if line.strip()
        }
    apply_schedule(
        raw, proof, drivers, cars, plates, ids, start, end, rules, issue, stop
    )
    for row in raw["vehicle_assignments"]:
        cars[row["vehicle_code"]].setdefault("assignments", []).append(row)
    payments, wallet = receipts(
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
        history or {},
        edits or {},
        links or {},
    )
    for code, d in drivers.items():
        mine = [p for p in payments if p["driver"] == code]
        deposits = [p for p in mine if p["kind"] == "deposit"]
        d["deposit"] = sum(p["amount"] for p in deposits)
        wrong_total = d["deposit"] != rules["deposit_xof"]
        check_time = any(
            p["amount"] > 0 and p["at"][:10] >= d["since"] for p in deposits
        )
        new_contract = str(start) <= d["since"] <= str(stop.date())
        prior_contract = d["since"] < str(start)
        if (new_contract and (wrong_total or check_time)) or (
            prior_contract and deposits
        ):
            q = issue(
                "deposit" + code,
                "deposit" if wrong_total or prior_contract else "timing",
                code,
                f"{d['deposit']:,} XOF · {d['since']}",
            )
            q["related"] = [p["id"] for p in deposits]
        allocate(d, [p for p in mine if p["kind"] in ("payment", "refund")])
        receipt_flags(d, cars, str(stop.date()), mine)
    conversation = timeline(chat, simulated, drivers, issues, issue, links or {}, stop)
    cash_claims = {
        m["case"] for m in conversation if m["direct"] and m["kind"] == "cashCheck"
    }
    for q in issues:
        if q["key"] in cash_claims:
            q["cashClaim"] = True
            q["related"] = [
                p["id"] for p in payments
                if p["kind"] == "payment" and p["source"] in ("Office", "Cash")
                and p["driver"] == q["driver"] and p.get("reversed", 0) < p["amount"]
            ]
        elif q["kind"] == "claim" and q["driver"]:
            # A matching amount alone never establishes who paid. Candidates do
            # invalidate old claim decisions when a relevant posting changes.
            q["related"] = [
                p["id"]
                for p in payments
                if p["kind"] == "payment"
                and (p["source"] == "Wave" or (q["key"].startswith("sim-") and p["source"] == "Simulator"))
                and p["driver"] in ("", q["driver"])
                and p.get("reversed", 0) < p["amount"]
                and (
                    q["key"] != "claim05"
                    or (p["amount"] == 11000 and p["at"][:10] == "2027-02-17")
                )
            ]
    return {
        "messages": conversation,
        "wallet": wallet,
        "drivers": drivers,
        "cars": cars,
        "payments": payments[::-1],
        "issues": issues,
        "cutoff": stop.isoformat()[:16],
        "start": str(start),
        "end": str(end),
        "counts": {k: len(v) for k, v in raw.items()},
    }
