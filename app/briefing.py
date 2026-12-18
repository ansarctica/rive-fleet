"""Project the current close into coded facts and a server-only link index.

All account math and allocation decisions come from the ledger. Exclude raw
evidence, contact details, management notes and message bodies here, including
inside nested references (refunds, reviews, assignments and agreements).
"""

import re
import unicodedata
from collections import defaultdict

from . import performance
from .assignments import dates
from .common import parse_day, phone
from .contact import contact_plan, scope
from .ledger import FILES
from .receipts import payer_number, references

DRIVER_LABEL = re.compile(r"lbp?(?:\s*[-‐‑–]\s*|\s+)?([0-9]{1,6})", re.IGNORECASE)


def _tokens(text):
    # Keep source offsets to replace only matched names and identifiers.
    for m in re.finditer(r"(?:[^\W_]|[\u0300-\u036f])+", text):
        folded = unicodedata.normalize("NFKD", m[0].casefold())
        yield "".join(c for c in folded if not unicodedata.combining(c)), m.span()


def _references(report, question, targets):
    """Resolve exact identifiers, then cautious roster spelling hints locally.

    Prefer the longest name. A shared name is a question for the operator,
    never a reason to choose one account. Never add an out-of-scope target.
    """
    index = {(v["type"], v["id"]): k for k, v in targets.items()}
    aliases = defaultdict(set)
    names = defaultdict(set)
    labels = defaultdict(set)

    def add(value, kind, key):
        words = tuple(word for word, _ in _tokens(value))
        if words:
            aliases[words].add(index.get((kind, key)))
        return words

    # Use only current registered numbers, including the secondary number
    # when supplied by the desk. A past Wave sender is not a roster alias.
    numbers = dict(report.get("_phoneAliases", {}))
    for key, d in report["drivers"].items():
        add(key, "driver", key)
        if re.fullmatch(r"LBP-[0-9]{1,6}", key):
            # Ask-only shorthand. A number can belong to multiple roster
            # codes, including a driver outside the current account view.
            labels[int(key[4:])].add(index.get(("driver", key)))
        number = phone(d["phone"])
        if number:
            numbers[number] = key
        name = add(d["name"], "driver", key)
        for i, word in enumerate(name):
            if len(word) >= 3:
                aliases[(word,)].add(index.get(("driver", key)))
                names[word].add(index.get(("driver", key)))
            if i:
                aliases[name[i - 1 : i + 1]].add(index.get(("driver", key)))
    for number, key in numbers.items():
        pairs = " ".join(number[i : i + 2] for i in range(0, 10, 2))
        for local in (number, pairs):
            for prefix in ("", "225 ", "00225 "):
                add(prefix + local, "driver", key)
        add("225" + number, "driver", key)
        add("00225" + number, "driver", key)
    for key, car in report["cars"].items():
        add(key, "vehicle", key)
        add(car["plate"], "vehicle", key)
    counterparties = defaultdict(set)
    for p in report["payments"]:
        add(p["id"], "pay", p["id"])
        if p["source"] == "Wave" and not p.get("registered"):
            name = tuple(w for w, _ in _tokens(p.get("name") or ""))
            if len(name) >= 2 and name not in aliases:
                counterparties[name].add(index.get(("pay", p["id"])))

    # A third-party sender may share a surname with a driver. Match their
    # complete recorded name first and point to the actual statement rows.
    aliases.update(counterparties)

    found = {"driver": [], "vehicle": [], "pay": [], "ambiguous": []}
    parts = list(_tokens(question))
    words = tuple(word for word, _ in parts)
    sizes = sorted(
        {1, 2} | {len(k) for k in aliases if len(k) <= len(parts)}, reverse=True
    )
    fleet = all(("driver", c) in index for c in report["drivers"])
    result, cursor, i = [], 0, 0
    while i < len(words):
        for n in sizes:
            if i + n > len(words):
                continue
            key = words[i : i + n]
            matches = aliases.get(key)
            start, end = parts[i][1][0], parts[i + n - 1][1][1]
            if n <= 2 and key[0].startswith("lb"):
                label = DRIVER_LABEL.fullmatch(question[start:end])
                if label and not (
                    label[0].upper().startswith("LBP-")
                    and label[0].upper() in report["drivers"]
                ):
                    # Preserve competing IDs, including plates and receipts.
                    matches = labels.get(int(label[1]), set()).union(matches or ())
            if not matches and n == 1 and fleet:
                matches = performance.candidates(words, i, names)
                if len(matches) == 1:
                    code = next(iter(matches))
                    if code not in found.setdefault("suggested", []):
                        found["suggested"].append(code)
            if not matches:
                continue
            if (
                n == 1
                and i
                and words[i - 1] in {"garage", "ets", "societe", "boutique"}
            ):
                continue
            if start and question[start - 1] == "+" and words[i].startswith("225"):
                start -= 1
            if None in matches:
                replacement = "[outside scope]"
            elif key in counterparties and matches == counterparties[key]:
                records = sorted(matches)
                replacement = "[Wave name on " + ", ".join(records) + "]"
                found["pay"].extend(r for r in records if r not in found["pay"])
            elif len(matches) > 1:
                options = sorted(matches)
                found["ambiguous"].append(options)
                replacement = "[ambiguous: " + " / ".join(options) + "]"
            else:
                replacement = next(iter(matches))
                group = found[targets[replacement]["type"]]
                if replacement not in group:
                    group.append(replacement)
            result.extend((question[cursor:start], replacement))
            cursor, i = end, i + n
            break
        else:
            i += 1
    return "".join(result) + question[cursor:], found


def coded_question(report, driver, question, targets):
    """Code known references. Free-form questions may still contain personal data."""
    if driver and not any(
        t["id"] == driver and t["type"] == "driver" for t in targets.values()
    ):
        raise ValueError("driver")
    return _references(report, question, targets)[0]


def _waiting(p):
    return p["kind"] == "pending" or (
        not p["driver"] and p["kind"] in ("payment", "refund", "deposit")
    )


def _receipt(p, refs, codes, payers):
    row = {
        "ref": refs[p["id"]],
        "at": p["at"],
        "code": codes.get(p["driver"]),
        "amount": p["amount"],
        "fee": p["fee"],
        "kind": p["kind"],
        "source": p["source"],
        "method": p["method"],
        "unresolved": _waiting(p),
        "reversed": p.get("reversed", 0),
        "covers": [] if p.get("original") else p["covers"],
    }
    # Distinguish repeated payers from credited beneficiaries, without
    # disclosing phone numbers or relying on raw memo text as identity.
    if p["source"] == "Wave":
        number = payer_number(p.get("phone", ""))
        if number:
            row["payer"] = payers.setdefault(number, f"P{len(payers) + 1}")
        if p.get("registered") in codes:
            row["registered"] = codes[p["registered"]]
        mentioned, malformed = references(p.get("memo", ""))
        mentioned = sorted(codes[c] for c in mentioned if c in codes)
        if mentioned:
            row["memoCodes"] = mentioned
        if malformed:
            row["ambiguousMemo"] = True
    if p.get("partial"):
        row["belowDayRate"] = True
    if p.get("original") in refs:
        row["original"] = refs[p["original"]]
    if edit := p.get("adjustment"):
        row["beforeCorrection"] = {
            "code": codes.get(edit["previous"]),
            "amount": edit["previousAmount"],
            "kind": edit["previousKind"],
        }
    return row


def _review(q, ref, codes, receipts):
    everyone, affected = scope(q)
    decision = q["decision"]
    related = [q["tx"], *q.get("related", [])]
    row = {
        "ref": ref,
        "reason": "personalAbsence" if q["kind"] == "illness" else q["kind"],
        "forCodes": "all"
        if everyone
        else sorted(codes[c] for c in affected if c in codes),
        "status": "resolved" if decision else "open",
        "receiptRefs": [receipts[k] for k in dict.fromkeys(related) if k in receipts],
    }
    for key in ("inferred", "candidates"):
        if key in q:
            row[key] = [receipts[k] for k in q[key] if k in receipts]
    for key in ("canWaive", "cashClaim", "unassignedToday"):
        if key in q:
            row[key] = bool(q[key])
    if decision:
        result = {"waived": bool(decision.get("waive"))}
        if decision.get("outcome") in ("reject", "yes"):
            result["outcome"] = decision["outcome"]
        if decision.get("purpose") in ("payment", "deposit"):
            result["purpose"] = decision["purpose"]
        if decision.get("driver") in codes:
            result["code"] = codes[decision["driver"]]
        for key in ("original", "matchedReceipt"):
            if decision.get(key) in receipts:
                result[key] = receipts[decision[key]]
        row["decision"] = result
    return row


def _vehicle(car, ref, driver, codes, cases, local, service):
    # Imported make/category fields are free text. Only reproduce known values.
    row = {
        "ref": ref,
        "rate": car["rate"],
        "insuranceStatus": car["insuranceStatus"],
        "insuranceDays": car["insuranceDays"],
        "assignments": [],
        "outages": [],
    }
    if car["insuranceStatus"] != "unknown":
        row["insuranceUntil"] = str(parse_day(car["insurance_valid_until"].strip()))
    if car["make_model"] in {"Toyota Yaris", "Toyota Corolla", "Suzuki Dzire"}:
        row["make_model"] = car["make_model"]
    if car["category"] in {"Economy", "Comfort"}:
        row["category"] = car["category"]
    if re.fullmatch(r"[12][0-9]{3}", car["year"]):
        row["year"] = int(car["year"])
    if not driver or car["driver"] == driver:
        row.update(
            currentDriver=codes.get(car["driver"]),
            offline=car["offline"],
            uncertain=bool(car.get("uncertain")),
        )
    for a in car.get("assignments", []):
        if a["driver_code"] in codes:
            row["assignments"].append(
                {
                    "code": codes[a["driver_code"]],
                    "first": str(parse_day(a["assigned_from"])),
                    "last": str(parse_day(a["assigned_to"]))
                    if a["assigned_to"]
                    else "",
                }
            )
    for outage in car["outages"]:
        if driver and not any(
            (not a["last"] or a["last"] >= outage["first"])
            and (not outage["last"] or outage["last"] >= a["first"])
            for a in row["assignments"]
        ):
            continue
        active = [
            day
            for day in service
            if day["date"] >= outage["first"]
            and (not outage["last"] or day["date"] <= outage["last"])
        ]
        row["outages"].append(
            {
                "first": outage["first"],
                "last": outage["last"],
                # "fault" denotes driver responsibility in the desk rules.
                # Do not leave the reader to guess whether a car was faulty.
                "reason": "driverAtFault"
                if outage["reason"] == "fault"
                else outage["reason"],
                "activity": _activity(active),
                "charged": sum(day["due"] for day in active),
                "unpaid": sum(day["left"] for day in active),
                "local": outage["id"] in local,
                "reviewRef": cases.get(outage["id"]),
            }
        )
    return row


def _collections(payments, report):
    """Payment dates and service dates are independent, including on cutoff day."""
    daily = {
        str(day): {"netReceived": 0, "bySource": {}, "refunds": 0}
        for day in dates(parse_day(report["start"]), parse_day(report["cutoff"][:10]))
    }
    sources = {}
    for p in payments:
        kind, source, amount = p["kind"], p["source"], p["amount"]
        totals = sources.setdefault(
            source,
            {
                "count": 0,
                "paymentRows": 0,
                "postedPayments": 0,
                "postedPaymentsAmount": 0,
                "refunds": 0,
                "netReceived": 0,
                "deposits": 0,
                "unresolvedIncoming": 0,
                "unresolvedRefunds": 0,
                "other": 0,
                "fees": 0,
            },
        )
        totals["count"] += 1
        totals["paymentRows"] += int(kind == "payment")
        if kind in ("processing", "failed", "void"):
            totals[kind] = totals.get(kind, 0) + 1
            continue
        totals["fees"] += p["fee"]
        if _waiting(p):
            totals["unresolvedIncoming"] += max(0, amount)
            totals["unresolvedRefunds"] += max(0, -amount)
        elif kind == "deposit":
            totals["deposits"] += amount
        elif kind in ("payment", "refund"):
            day = daily[p["at"][:10]]
            day["netReceived"] += amount
            day["bySource"][source] = day["bySource"].get(source, 0) + amount
            totals["netReceived"] += amount
            if kind == "refund":
                day["refunds"] += amount
                totals["refunds"] += amount
            else:
                totals["postedPayments"] += 1
                totals["postedPaymentsAmount"] += amount
        else:
            totals["other"] += amount
    return daily, sources


def _activity(days):
    rides = [x for x in days if x["trips"] is not None]
    gross = sum(x["gross"] for x in rides)
    return {
        "observedDays": len(rides),
        "trips": sum(x["trips"] for x in rides),
        "grossFares": gross,
        **({"grossPerDay": (gross + len(rides) // 2) // len(rides)} if rides else {}),
        "hours": round(sum(x["hours"] for x in rides), 2),
    }


def _charge_totals(days):
    """Use effective daily rates, so Sundays and approved waivers stay distinct."""
    return {
        "assignedDays": len(days),
        "due": sum(x["due"] for x in days),
        "unpaid": sum(x["left"] for x in days),
        "exemptAtDayRate": sum(x["rate"] - x["due"] for x in days),
        **_activity(days),
    }


def _fleet(report, plans, daily, charges):
    accounts = report["drivers"]
    cars = report["cars"].values()
    debt = {c: d["balance"] for c, d in accounts.items() if d["balance"] > 0}
    opening = sum(d["opening"] for d in accounts.values())
    expected = sum(d["expected"] for d in accounts.values())
    received = sum(d["received"] for d in accounts.values())
    fleet = {
        "accounts": len(accounts),
        "overdue": len(debt),
        "settled": sum(d["balance"] == 0 for d in accounts.values()),
        "inCredit": sum(d["balance"] < 0 for d in accounts.values()),
        "owed": sum(debt.values()),
        "credit": sum(max(0, -d["balance"]) for d in accounts.values()),
        "opening": opening,
        "expected": expected,
        "dueInclOpening": opening + expected,
        "deposits": sum(d["deposit"] for d in accounts.values()),
        "netReceived": received,
        "netBalance": opening + expected - received,
        "netCollectedYesterday": daily[report["end"]]["netReceived"],
        "netCollectedToday": daily[report["cutoff"][:10]]["netReceived"],
        "vehicles": len(cars),
        "vehiclesOffRoad": sum(bool(v["offline"]) for v in cars),
        "vehiclesUncertain": sum(bool(v.get("uncertain")) for v in cars),
        "activity": _activity([x for days in charges.values() for x in days]),
    }
    # A scheduled callback may overlap an evidence hold. Do not add the two.
    for group, flag in (("ready", "ready"), ("held", "holds"), ("deferred", "waiting")):
        balances = [amount for c, amount in debt.items() if plans[c][flag]]
        fleet[group] = len(balances)
        fleet[group + "Amount"] = sum(balances)
    fleet["notReadyAmount"] = fleet["owed"] - fleet["readyAmount"]
    return fleet


def context(report, driver, question):
    """Return the complete in-scope projection plus locally resolvable link tokens."""
    accounts = report["drivers"]
    if driver and driver not in accounts:
        raise ValueError("driver")
    targets = {}

    def link(token, kind, key):
        targets[token] = {"type": kind, "id": key}
        return token

    codes = {
        c: link(c if re.fullmatch(r"LBP-[0-9]{1,6}", c) else f"D{i}", "driver", c)
        for i, c in enumerate(accounts, 1)
        if not driver or driver == c
    }
    payments = [p for p in report["payments"] if not driver or driver == p["driver"]]
    receipts = {}
    for i, p in enumerate(payments, 1):
        ref = f"receipt{i}"
        if p["source"] == "Cash" and re.fullmatch(r"WA-[0-9]+", p["id"]):
            ref = "cash" + p["id"][3:]
        receipts[p["id"]] = link(ref, "pay", p["id"])
    reviews = []
    for q in report["issues"]:
        everyone, affected = scope(q)
        if (
            not driver
            or everyone
            or driver in affected
            or (q["decision"] or {}).get("driver") == driver
            or q["tx"] in receipts
            or any(k in receipts for k in q.get("related", []))
        ):
            reviews.append(q)
    reviews.sort(key=lambda q: bool(q["decision"]))
    cases = {
        q["key"]: link(f"case{i}", "issue", q["key"]) for i, q in enumerate(reviews, 1)
    }
    ownership = report.get("ownership", {})
    vehicles = {
        v: link(v if re.fullmatch(r"V-[0-9]{1,6}", v) else f"car{i}", "vehicle", v)
        for i, (v, car) in enumerate(report["cars"].items(), 1)
        if not driver
        or any(a["driver_code"] == driver for a in car.get("assignments", []))
        or v == ownership.get(driver, {}).get("vehicle")
    }
    _, focus = _references(report, question, targets)
    daily, sources = _collections(payments, report)
    payers = {}
    facts = {
        "start": report["start"],
        "cutoffGMT": report["cutoff"],
        "chargesThrough": report["end"],
        "focus": [codes[driver]] if driver else focus["driver"],
        "focusReceipts": focus["pay"],
        "focusVehicles": focus["vehicle"],
        "ambiguousNames": focus["ambiguous"],
        "accounts": [],
        "reviewCount": sum(not q["decision"] for q in reviews),
        "resolvedCount": sum(bool(q["decision"]) for q in reviews),
        "reviews": [_review(q, cases[q["key"]], codes, receipts) for q in reviews],
        "unresolvedCount": sum(_waiting(p) for p in payments),
        "unresolvedIncoming": sum(max(0, p["amount"]) for p in payments if _waiting(p)),
        "unresolvedRefunds": sum(max(0, -p["amount"]) for p in payments if _waiting(p)),
        "bySource": sources,
        "collectionsByDay": daily,
        "receipts": [_receipt(p, receipts, codes, payers) for p in payments],
    }
    if focus.get("suggested"):
        facts["suggestedNames"] = focus["suggested"]
    plans = contact_plan(report)
    charges = defaultdict(list)
    service = defaultdict(list)
    by_reason = defaultdict(list)
    receipt_rows = {r["ref"]: r for r in facts["receipts"]}
    for c in sorted(codes, key=lambda c: -accounts[c]["balance"]):
        d, plan = accounts[c], plans[c]
        row = {
            k: d[k]
            for k in (
                "status",
                "since",
                "until",
                "rate",
                "opening",
                "expected",
                "received",
                "balance",
                "behind",
                "deposit",
                "partial",
            )
        }
        row.update(
            code=codes[c],
            ended=d["until"] if d["status"] == "left" else "",
            lastVehicle=vehicles.get(d["vehicle"]),
            billedDays=sum(x["date"] != "opening" and x["due"] > 0 for x in d["days"]),
            unpaidDays=sum(x["date"] != "opening" and x["left"] > 0 for x in d["days"]),
            # A screen for follow-up, never a conclusion about disposable income.
            unpaidObservedDays=sum(
                x["date"] != "opening" and x["left"] > 0 and x["trips"] is not None
                for x in d["days"]
            ),
            unpaidFareDays=sum(
                x["date"] != "opening"
                and x["left"] > 0
                and x["trips"] is not None
                and x["gross"] >= x["due"]
                for x in d["days"]
            ),
            activity=_activity(d["days"]),
            ready=plan["ready"],
            contact=(
                "paused"
                if plan["waiting"]
                else "paymentReminder"
                if plan["ready"]
                else "evidenceOnly"
                if d["balance"] > 0 and plan["holds"]
                else "nothingDue"
            ),
            hold=bool(plan["holds"]),
            holdCases=[cases[k] for k in plan["holds"]],
            openCases=[cases[k] for k in plan["cases"]],
            charges=[],
        )
        if "followUp" in d:
            row["followUp"] = {k: d["followUp"][k] for k in ("date", "status")}
        if plan["waiting"]:
            row["deferUntil"] = d["followUp"]["date"]
        elif d["balance"] > 0:
            row["draft"] = link("draft-" + codes[c], "draft", c)
        if agreement := ownership.get(c):
            # ownership.summary only contains validated terms and computed figures.
            row["ownership"] = dict(agreement, vehicle=vehicles[agreement["vehicle"]])
        for x in d["days"]:
            # An ordinal can be mistaken for the day of the month and shifts
            # when balances are re-sorted. Put account and date in the ref.
            token = f"charge-{codes[c]}-{x['date']}"
            charge = {
                "ref": link(token, "charge", c + "|" + x["date"]),
                "day": x["date"],
                "reason": "driverAtFault" if x["reason"] == "fault" else x["reason"],
                "due": x["due"],
                "covered": x["due"] - x["left"],
                "unpaid": x["left"],
                "funded": [
                    ["opening" if k == "opening" else receipts[k], n]
                    for k, n in x["funded"]
                ],
            }
            if x["date"] != "opening":
                charge.update(
                    vehicle=vehicles[x["vehicle"]],
                    rate=x["rate"],
                    trips=x["trips"],
                    gross=x["gross"],
                    hours=x["hours"],
                )
                charges[x["date"]].append(x)
                service[x["vehicle"]].append(x)
                by_reason[x["reason"]].append(x)
            if 0 < x["left"] < x["due"]:
                row.setdefault("partlyFunded", []).append(token)
            for ref, _ in charge["funded"]:
                if ref != "opening":
                    receipt_rows[ref].setdefault("chargeRefs", []).append(token)
            row["charges"].append(charge)
        facts["accounts"].append(row)
    facts["chargesByReason"] = {
        reason: _charge_totals(rows) for reason, rows in by_reason.items()
    }
    facts["vehicles"] = [
        _vehicle(
            report["cars"][v],
            ref,
            driver,
            codes,
            cases,
            report.get("localIncidents", []),
            service[v],
        )
        for v, ref in vehicles.items()
    ]
    if not driver:
        # Reuse the desk decision as a disjoint worklist. A former driver
        # can be ready and a held driver can also have a future contact date.
        overdue = [a for a in facts["accounts"] if a["balance"] > 0]
        facts["reminders"] = {
            "eligible": [a["code"] for a in overdue if a["ready"]],
            "blocked": [
                {k: a[k] for k in ("code", "holdCases", "deferUntil") if k in a}
                for a in overdue
                if not a["ready"]
            ],
        }
        facts.update(
            fleet=_fleet(report, plans, daily, charges),
            wallet=dict(
                report["wallet"], portalChecked=bool(report.get("portalChecked"))
            ),
            sourceRows=report["counts"],
            imported=[f for f in report.get("imported", []) if f in FILES],
            chargesByDay={
                day: _charge_totals(rows) for day, rows in sorted(charges.items())
            },
        )
    return facts, targets
