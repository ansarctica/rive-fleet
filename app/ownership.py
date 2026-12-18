"""Illustrative purchase agreements, independent of charges and receivables.

One vehicle per agreement. Terms apply from the stated service day inclusive.
Late payments, corrections and refunds change funding of the original days via
the ledger's FIFO calculation. A pause/end excludes new service days without
discarding earlier contributions. Reaching a target conveys no legal title.
"""

from bisect import bisect_right

from .assignments import plate_key
from .common import parse_day, require
from .receipts import digest


def _identity(driver, car):
    # A handover or a phone update must not invalidate prior contributions.
    # A recycled driver or vehicle code must not inherit an earlier agreement.
    return digest([driver["name"], driver["since"], plate_key(car["plate"])])


def _validate(report, code, agreement):
    driver = report["drivers"].get(code)
    car = report["cars"].get(agreement.get("vehicle"))
    require(
        driver and car and agreement.get("identity") == _identity(driver, car),
        "Rachat · Vérifier le chauffeur et le véhicule / Check driver and vehicle",
    )
    terms = agreement.get("terms")
    require(isinstance(terms, list) and terms, "Rachat / Ownership")
    previous = None
    for term in terms:
        require(
            isinstance(term, dict)
            and set(term) == {"date", "status", "share", "target"},
            "Conditions / Terms",
        )
        date, status = term["date"], term["status"]
        target, share = term["target"], term["share"]
        require(
            isinstance(date, str)
            and str(parse_day(date)) == date
            and max(report["start"], driver["since"]) <= date <= report["cutoff"][:10]
            and (not previous or previous["date"] < date),
            "Date d’effet invalide ou antérieure / Invalid or out-of-order date",
        )
        require(
            type(target) is int
            and 0 < target < 1_000_000_000
            and type(share) is int
            and 1 <= share <= 100,
            "Objectif et pourcentage / Target and percentage",
        )
        require(
            status in ("active", "paused", "ended")
            and (previous or status == "active")
            and (not previous or previous["status"] != "ended"),
            "Statut du rachat / Agreement status",
        )
        if previous:
            same = (target, share) == (previous["target"], previous["share"])
            require(
                target >= previous["target"] and (status == "active" or same),
                "Objectif non réductible / Target cannot decrease",
            )
            require(
                not same or status != previous["status"],
                "Conditions inchangées / Unchanged terms",
            )
        previous = term


def validate(state, report):
    """Recheck imported terms, including identity, without using today's assignment."""
    agreements = state.get("ownership", {})
    require(isinstance(agreements, dict), "Rachat / Ownership")
    for code, agreement in agreements.items():
        require(isinstance(agreement, dict), "Rachat / Ownership")
        _validate(report, code, agreement)


def _whole(value):
    raw = str(value)
    require(
        0 < len(raw) <= 9 and raw.isascii() and raw.isdecimal(),
        "Nombre entier / Whole number",
    )
    return int(raw)


def record(state, report, data):
    """Append one effective-dated amendment. Never accept computed progress."""
    code, date, status = data["driver"], data["date"], data["status"]
    driver = report["drivers"].get(code)
    require(driver, "Chauffeur / Driver")
    prior = state.get("ownership", {}).get(code)
    terms = prior["terms"] if prior else []
    vehicle = prior["vehicle"] if prior else driver["vehicle"]
    car = report["cars"].get(vehicle)
    require(car, "Véhicule / Vehicle")
    if status == "active":
        # Only accept a new agreement, resumption or amendment while assigned.
        # A subsequent handover cannot move this agreement to the next car.
        require(
            (date == report["cutoff"][:10] and car["driver"] == code)
            or any(
                day["date"] == date and day.get("vehicle") == vehicle
                for day in driver["days"]
            ),
            "Véhicule non affecté à cette date / Vehicle not assigned on this day",
        )
        target, share = _whole(data.get("target")), _whole(data.get("share"))
    else:
        require(terms, "Accord manquant / Missing agreement")
        target, share = terms[-1]["target"], terms[-1]["share"]
    term = dict(date=date, status=status, target=target, share=share)
    entry = dict(
        vehicle=vehicle,
        identity=prior["identity"] if prior else _identity(driver, car),
        terms=[*terms, term],
    )
    _validate(report, code, entry)
    state.setdefault("ownership", {})[code] = entry
    return f"TEST · {code} · {vehicle} · {date} · {status} · {target} XOF · {share}%"


def summary(state, report, code):
    """Return only the selected driver's illustrative terms and funded days."""
    agreement = state.get("ownership", {}).get(code)
    if not agreement:
        return None
    _validate(report, code, agreement)
    vehicle, terms = agreement["vehicle"], agreement["terms"]
    starts = [t["date"] for t in terms]
    accumulated, contributions = 0, []
    for day in report["drivers"][code]["days"]:
        if day.get("vehicle") != vehicle or day["date"] < starts[0]:
            continue  # Also excludes opening debt.
        term = terms[bisect_right(starts, day["date"]) - 1]
        if term["status"] != "active":
            continue
        # Deposits and unallocated credit never enter daily funding. A credit
        # carried in has no verifiable purchase history, so exclude it too.
        paid = sum(amount for ref, amount in day["funded"] if ref != "opening")
        share = term["share"]
        # Round down once per day after combining split receipts. Later target
        # increases do not retroactively lift an earlier cap.
        amount = min(paid * share // 100, term["target"] - accumulated)
        if amount:
            contributions.append(
                dict(date=day["date"], paid=paid, share=share, amount=amount)
            )
            accumulated += amount
    latest = terms[-1]
    target, status = latest["target"], latest["status"]
    if status == "active" and report["cars"][vehicle]["driver"] != code:
        status = "unassigned"
    return dict(
        demo=True,
        vehicle=vehicle,
        status=status,
        target=target,
        share=latest["share"],
        accumulated=accumulated,
        remaining=target - accumulated,
        percent=accumulated * 10_000 // target / 100,
        terms=[dict(t) for t in terms],
        contributions=contributions,
    )
