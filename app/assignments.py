"""Build dated charges from the contract, assignment, incident and trip records."""

import json
import re
from datetime import date
from pathlib import Path

from .common import DAY, instant, parse_day, require

REVIEWED = json.loads(
    Path(__file__).with_name("reviewed_downtime.json").read_text(encoding="utf-8")
)


def dates(first, last):
    for offset in range((last - first).days + 1):
        yield first + DAY * offset


def date_ranges(days):
    ranges = []
    for day in sorted(days):
        if ranges and day - ranges[-1][1] == DAY:
            ranges[-1][1] = day
        else:
            ranges.append([day, day])
    return ", ".join(str(a) if a == b else f"{a} → {b}" for a, b in ranges)


def plate_key(plate):
    """Ignore separator and case variations, never a different letter or digit."""
    return "".join(plate.upper().split()).replace("-", "")


def free_days(start, end, rules):
    """One-off closures and make-up workdays override the weekly calendar."""
    weekdays = rules["free_weekdays"]
    require(
        all(type(n) is int and 0 <= n <= 6 for n in weekdays),
        "Jour de repos / Free weekday",
    )
    extra = {parse_day(s) for s in rules.get("free_dates", [])}
    work = {parse_day(s) for s in rules.get("billable_dates", [])}
    require(not extra & work, "Calendrier contradictoire / Conflicting calendar")
    regular = {day for day in dates(start, end) if day.weekday() in weekdays}
    return (regular | extra) - work


def rate_on(car, day, rules):
    """Use the latest effective rate, retaining the original tariff for earlier days."""
    category = car["category"]
    message = category + " · Tarif / Rate"
    original = str(car["daily_rate_xof"])
    require(original.isdecimal() and int(original) > 0, message)
    rate = rules["rate_overrides"].get(category, int(original))
    require(type(rate) is int and rate > 0, message)
    changes = {}
    for since, values in rules.get("rates_from", {}).items():
        if category in values:
            effective, value = parse_day(since), values[category]
            require(
                type(value) is int and value > 0 and effective not in changes,
                message + " · " + since,
            )
            changes[effective] = value
    if applicable := [d for d in changes if d <= day]:
        rate = changes[max(applicable)]
    return rate


def assignments(rows, drivers, cars, start, end, issue, rules):
    contracts = {}
    today = end + DAY
    for code, d in drivers.items():
        first = parse_day(d["since"])
        last = parse_day(d["until"]) if d["until"] else date.max
        if first > today:
            d["status"] = "planned"
        elif last < today:
            d["status"] = "left"
        elif d["status"] in ("planned", "left"):
            d["status"] = "active"
        contracts[code] = first, last

    intervals = []
    for row in rows:
        code, v = row["driver_code"], row["vehicle_code"]
        require(
            code in drivers and v in cars, f"{code} · {v} · Assignment / Affectation"
        )
        since, until = contracts[code]
        first = max(since, parse_day(row["assigned_from"]))
        last = (
            min(until, parse_day(row["assigned_to"])) if row["assigned_to"] else until
        )
        require(first <= last, code + " · Assignment / Affectation")
        intervals.append((first, last, code, v))

    # Check complete intervals, including handovers planned beyond this close.
    assigned, by_driver = {}, {}
    last_car, last_driver = {}, {}
    for first, last, code, v in sorted(intervals):
        require(
            first > last_car.get(v, date.min)
            and first > last_driver.get(code, date.min),
            f"{first} · {v} · {code} · Overlap / Chevauchement",
        )
        last_car[v], last_driver[code] = last, last
        d = drivers[code]
        if first <= today:
            d.update(rate=rate_on(cars[v], min(last, today), rules), vehicle=v)
        elif d["status"] == "planned" and not d["rate"]:
            # A planned rate is available, but this is not today's driver.
            d["rate"] = rate_on(cars[v], first, rules)
        for day in dates(max(start, first), min(today, last)):
            assigned[v, day], by_driver[code, day] = code, v
            if day == today:
                cars[v]["driver"] = code

    # Check the contract independently of activity. A vacant car between
    # contracts is fine. A driver with an uncovered contract day needs review.
    for code, (since, until) in contracts.items():
        no_car_today = since <= today <= until and (code, today) not in by_driver
        if no_car_today:
            drivers[code]["vehicle"] = ""
        gaps = [
            day
            for day in dates(max(start, since), min(end, until))
            if (code, day) not in by_driver
        ]
        if gaps or no_car_today:
            issue(
                "assignment-" + code,
                "assignment",
                code,
                code + " · " + date_ranges(gaps or [today]),
            )["unassignedToday"] = no_car_today
    return assigned, by_driver


def activity(rows, assigned, by_driver, plates, ids, start, end, issue):
    """Plate observations can disprove a waiver even when the profile conflicts."""
    observations, rides, conflicts = {}, {}, {}
    provisional, seen_profiles = {}, {}
    registered = set(ids.values())
    seen = set()
    for row in rows:
        day = parse_day(row["date"])
        if not start <= day <= end:
            continue
        plate = plate_key(row["vehicle_plate"])
        n = int(row["trips"])
        gross, hours = int(row["gross_fares_xof"]), float(row["online_hours"])
        require(
            plate
            and n >= 0
            and (plate, day) not in seen
            and 0 <= int(row["cash_fares_xof"]) <= gross
            and 0 <= hours <= 24,
            f"{day} · Yango {plate}",
        )
        seen.add((plate, day))
        v = plates.get(plate)
        code = assigned.get((v, day))
        profile = row["yango_driver_id"].strip()
        linked = ids.get(profile)
        if v:
            observations[v, day] = n
            # Online time alone is not a ride. It still contradicts a claim
            # of complete unavailability and needs dispatch verification.
            if not n and hours:
                conflicts.setdefault((v, day), []).append(f"{day} · Yango {hours:g} h")
        mismatch = linked != code and (linked is not None or code in registered)
        if not code or mismatch or (not n and gross):
            detail = (
                f"{day} · {row['vehicle_plate']} · {profile} · {row['driver_name']}"
                f" · {n} courses · {gross} XOF"
            )
            case = issue(
                f"yango-{day}-{plate}",
                "yango",
                code or linked or "",
                detail,
            )
            if linked and code and linked != code:
                case["affected"] = [code, linked]
            # A driver appearing on a different plate may have used a
            # substitute. Check both assignments before waiving either.
            for car in {v, by_driver.get((linked, day))} - {None}:
                conflicts.setdefault((car, day), []).append(detail)
            continue
        rides[v, day] = row
        if not linked:
            provisional.setdefault(code, []).append((v, day))
            if profile:
                seen_profiles.setdefault(profile, set()).add(code)
    for code, records in provisional.items():
        rows_for_code = [rides[key] for key in records]
        profiles = {
            f"{r['vehicle_plate']} · {r['driver_name']} · {r['yango_driver_id']}"
            for r in rows_for_code
        }
        detail = " / ".join(sorted(profiles))
        identifiers = {r["yango_driver_id"].strip() for r in rows_for_code}
        # A missing registered ID is tolerable for a provisional plate match
        # only if the observed profile is consistent and unique to this driver.
        ambiguous = len(identifiers) != 1 or any(
            seen_profiles.get(profile) != {code} for profile in identifiers
        )
        if ambiguous:
            for key in records:
                rides.pop(key)
                conflicts.setdefault(key, []).append(detail)
        issue("link" + code, "yango" if ambiguous else "plate", code, detail)
    return observations, rides, conflicts


def incident(row, vehicle, plate, chat, rules):
    """Only reuse a checked classification with its original log and dated proof."""
    key = row["id"]
    first = parse_day(row["date_debut"])
    last = parse_day(row["date_fin"]) if row["date_fin"] else None
    require(not last or first <= last, key + " · Dates")
    saved = rules["outages"].get(key)
    if saved and saved[:2] != [vehicle, str(first)]:
        saved = None  # A recycled ID cannot supply proof from an older incident.
    reviewed = REVIEWED.get(key, {}) if saved else {}
    alias = reviewed.get("alias")
    # Match the incident and the following morning. A new, unrelated mention
    # of the driver weeks later must not invalidate a checked repair.
    boundary = last or (parse_day(saved[2]) if saved else date.max)
    reviewed_text = {s.partition(" - ")[2] for s in reviewed.get("messages", [])}
    plate_pattern = r"[\s-]*".join(map(re.escape, re.split(r"[\s-]+", plate.strip())))
    aliases = "|".join([plate_pattern, *(re.escape(a) for a in (vehicle, alias) if a)])
    mentioned = re.compile(r"(?<!\w)(?:" + aliases + r")(?!\w)", re.I)
    notes = []
    for line, (_, stamp) in chat.items():
        if line.partition(" - ")[2] in reviewed_text:
            notes.append(line)  # Also catch the same report with a different date.
        elif mentioned.search(line):
            day = parse_day(stamp[:10])
            if first <= day and day - boundary <= DAY:
                notes.append(line)
    notes.sort(key=lambda line: chat[line][1])
    reason = "unknown"
    if (
        saved
        and reviewed
        and dict(reviewed["log"], id=key) == row
        and notes == reviewed["messages"]
    ):
        # DT-03 has an open log. Only its checked repair message supports
        # using the date on which the garage released the car.
        confirmed = last or parse_day(chat[notes[-1]][1][:10])
        if str(confirmed) == saved[2]:
            last, reason = confirmed, saved[3]
    return first, last, reason, " / ".join(notes), saved


def apply_schedule(
    raw, chat, drivers, cars, plates, ids, start, end, rules, issue, stop
):
    free = free_days(start, stop.date(), rules)
    assigned, by_driver = assignments(
        raw["vehicle_assignments"], drivers, cars, start, end, issue, rules
    )
    observed, rides, concerns = activity(
        raw["yango_daily_earnings"], assigned, by_driver, plates, ids, start, end, issue
    )
    # No observations anywhere in the fleet on a billable day means the
    # feed needs checking. A single missing car row is never a measured zero.
    expected = {day for _, day in assigned if day <= end and day not in free}
    missing = expected - {day for _, day in rides}
    if missing:
        case = issue("tripFeed", "tripFeed", "", date_ranges(missing))
        case["affected"] = sorted(
            {code for (v, day), code in assigned.items() if day in missing}
        )

    outages, keys = {}, set()
    for row in raw["downtime_log"]:
        key = row["id"]
        require(key and key not in keys, key + " · Duplicate case / Cas répété")
        keys.add(key)
        v = row["vehicle"].strip()
        if v not in cars:
            v = plates.get(plate_key(v))
        require(v in cars, key + " · Vehicle / Véhicule")
        first, last, reason, proof, saved = incident(
            row, v, cars[v]["plate"], chat, rules
        )
        if first > end + DAY or (last and last < start):
            continue
        if not last or last > end:
            today = end + DAY
            require((v, today) not in outages, key + " · Overlap / Chevauchement")
            outages[v, today] = (reason, False)
            # A dated log alone does not establish availability at the exact morning hour.
            observed_by = saved and any(
                instant(chat[line][1]) <= stop
                for line in REVIEWED.get(key, {}).get("messages", [])
                if line in chat
            )
            if key == "DT-01" and reason == "partial" and stop.hour >= 11:
                pass
            elif (saved and saved[3] == "disputed") or (
                first == today and not observed_by
            ):
                cars[v]["uncertain"] = True
            else:
                cars[v]["offline"] = True
        days = list(dates(max(first, start), min(last or end, end)))
        active = {day for day in days if observed.get((v, day))}
        conflicts = {day for day in days if (v, day) in concerns}
        unavailable = missing.intersection(days)
        # A Sunday maintenance entry needs its own full-day evidence if the
        # operator makes Sunday billable. A dispute requires observed activity.
        if (reason == "sunday" and first not in free) or (
            reason == "disputed" and not active
        ):
            reason = "unknown"
        approved = False
        exempt = reason in ("company", "garage")
        status = reason
        if exempt and active:
            status = "disputed"
        elif exempt and (unavailable or conflicts):
            status = "unknown"
        if status in ("unknown", "disputed"):
            owners = sorted(
                {
                    assigned[v, d]
                    for d in dates(max(first, start), min(last or end + DAY, end + DAY))
                    if (v, d) in assigned
                }
            )
            evidence = [
                f"{v} · {first} → {last or '…'}",
                row["motif"],
                row["signale_par"],
                row["commentaire"],
                proof,
                " / ".join(f"{d} · {observed.get((v, d), '—')}" for d in days),
                *sorted({text for d in conflicts for text in concerns[v, d]}),
            ]
            case = issue(
                key,
                status,
                owners[0] if owners else "",
                " · ".join(filter(None, evidence)),
            )
            case.update(
                affected=owners,
                canWaive=bool(
                    any((v, d) in assigned and d not in free for d in days)
                    and status == "unknown"
                    and last
                    and last <= end
                    and not (active or conflicts or unavailable)
                ),
                assignments=[[str(d), assigned.get((v, d), "")] for d in days],
                plate=cars[v]["plate"],
                rates=[
                    rate_on(cars[v], d, rules) if d not in free else 0 for d in days
                ],
                missingFeed=date_ranges(unavailable),
            )
            approved = case["canWaive"] and (case["decision"] or {}).get("waive", False)
        if approved:
            status = "approved"
        cars[v]["outages"].append(
            dict(
                row, first=str(first), last=str(last or ""), reason=status, proof=proof
            )
        )
        for day in days:
            require((v, day) not in outages, key + " · Overlap / Chevauchement")
            if exempt and day in active:
                outages[v, day] = ("disputed", False)
            elif exempt and (day in unavailable or day in conflicts):
                outages[v, day] = ("unknown", False)
            elif approved:
                outages[v, day] = ("approved", True)
            else:
                outages[v, day] = (reason, exempt)

    for (code, day), v in sorted(by_driver.items()):
        if day > end:
            continue
        reason, waive = outages.get((v, day), ("daily", False))
        if day in free:
            reason, waive = ("sunday" if day.weekday() == 6 else "free"), True
        rate = rate_on(cars[v], day, rules)
        drivers[code]["rate"] = rate
        amt = 0 if waive else rate
        ride = rides.get((v, day))
        drivers[code]["days"].append(
            {
                "date": str(day),
                "vehicle": v,
                "due": amt,
                "rate": rate,
                "reason": reason,
                "trips": observed[v, day] if ride else None,
                "gross": int(ride["gross_fares_xof"]) if ride else None,
                "hours": float(ride["online_hours"]) if ride else None,
            }
        )
        drivers[code]["expected"] += amt
