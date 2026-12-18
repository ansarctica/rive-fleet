"""Focused activity and posting evidence for one explicit calendar window."""

import json
import re
import unicodedata
from collections import defaultdict
from datetime import date

from .answers import field, money
from .performance import _plate

_MONTHS = {
    name: number
    for number, aliases in enumerate(
        (
            "january janvier jan janv",
            "february fevrier feb fev fevr",
            "march mars mar",
            "april avril apr avr",
            "may mai",
            "june juin jun",
            "july juillet jul juil juill",
            "august aout aug",
            "september septembre sep sept",
            "october octobre oct",
            "november novembre nov",
            "december decembre dec",
        ),
        1,
    )
    for name in aliases.split()
}
_MONTH = r"(?:" + "|".join(_MONTHS) + r")\b\.?"
# A bare day is accepted only as the other endpoint of a named-month range.
_POINT = re.compile(
    rf"(?<!\w)(?:(?P<iso>[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})|"
    rf"(?:(?P<before>{_MONTH})\s+)?(?P<day>[0-9]{{1,2}})(?:st|nd|rd|th|er)?"
    rf"(?:\s+(?:of\s+)?(?P<after>{_MONTH}))?(?:(?:,\s*|\s+)(?P<year>[0-9]{{4}}))?)(?!\w)"
)
_CODE = re.compile(r"\b(?:lbp-?|d|v-?|car)[0-9]+\b")
_RELATIVE = re.compile(
    r"\b(?:today|yesterday|tomorrow|since|before|after|onwards?|as of|"
    r"last (?:week|month)|hier|demain|depuis|avant|apres|aujourd.hui|a partir|"
    r"exclusi(?:vely|vement|fs?|ves?)|non (?:inclus|compris)|not inclusive|"
    r"morning|afternoon|evening|noon|midnight|matin|midi|minuit|soir)\b"
)


def _resolve(point, shared_month, first, last):
    if point["iso"]:
        value = date.fromisoformat(point["iso"])
        return value if first <= value <= last else None
    month = (point["before"] or point["after"] or shared_month or "").rstrip(".")
    if month not in _MONTHS or point["before"] and point["after"]:
        return None
    years = [int(point["year"])] if point["year"] else range(first.year, last.year + 1)
    candidates = []
    for year in years:
        try:
            value = date(year, _MONTHS[month], int(point["day"]))
        except ValueError:
            continue
        if first <= value <= last:
            candidates.append(value)
    return candidates[0] if len(candidates) == 1 else None


def window(payload, *, after_cutoff=False):
    """Resolve dates in the GMT close, or flag a single explicit later date.

    Never infer a future year. The latter mode is a limit on posted evidence
    and must not be passed to the reporting or query functions as a range.
    """
    facts = payload["close"]
    text = unicodedata.normalize("NFKD", payload["question"].casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    # An unresolved LBP code must never turn into a fleet-wide question.
    # A vehicle or a tentative roster match needs the general investigation.
    if (
        facts.get("suggestedNames")
        or "[outside scope]" in text
        or any(code.upper() not in facts["focus"] for code in _CODE.findall(text))
    ):
        return None
    text = _CODE.sub("driver", text)
    text = re.sub(r"\btop\s+[0-9]+\b", "top", text)
    points = list(_POINT.finditer(text))
    if not 1 <= len(points) <= 2 or _RELATIVE.search(text):
        return None
    # Reject stray numeric dates, times, malformed years and extra months.
    if re.search(rf"[0-9]|\b{_MONTH}", _POINT.sub(" ", text)):
        return None
    start, end = points[0], points[-1]
    prefix = text[: start.start()].rstrip()
    if len(points) == 2:
        join = " ".join(text[start.end() : end.start()].split())
        if join in ("and", "et", "et le"):
            if not re.search(r"\b(?:between|entre(?: le)?)$", prefix):
                return None
        elif join not in (
            "-",
            "–",
            "—",
            "to",
            "to the",
            "through",
            "through the",
            "thru",
            "au",
            "a",
        ):
            return None
    elif re.search(
        r"\b(?:from|to|through|thru|until|by|between|entre|au|jusqu.au)"
        r"(?: the| le)?(?: (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
        r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche),?)?$",
        prefix,
    ):
        return None
    first = date.fromisoformat(facts["start"])
    last = date.fromisoformat(facts["cutoffGMT"][:10])
    if after_cutoff:
        if len(points) != 1 or not (start["iso"] or start["year"]):
            return None
        try:
            day = _resolve(start, None, first, date.max)
        except ValueError:
            return None
        if day and day > last:
            return day.isoformat(), day.isoformat()
        return None
    try:
        a = _resolve(start, end["before"] or end["after"], first, last)
        b = _resolve(end, start["before"] or start["after"], first, last)
    except ValueError:
        return None
    if a and b and a <= b:
        return a.isoformat(), b.isoformat()
    return None


def future_posting(payload):
    """A single request for actual activity or money beyond the recorded close.

    A future date can also describe a contact pause, an assignment or a
    hypothetical payment. Those questions can still need the existing ledger.
    """
    facts = payload["close"]
    if payload.get("history") or any(
        facts.get(key)
        for key in (
            "ambiguousNames",
            "focusVehicles",
            "focusReceipts",
            "scenario",
            "sourceText",
            "whatsapp",
        )
    ):
        return False
    q = payload["question"].casefold()
    if not re.search(
        r"\b(?:earn\w*|fares?|trips?|payments?|paid|pay|collected|receipts?|"
        r"courses?|gagn\w*|recettes?|versements?|paiements?|payé\w*|encaissé\w*)\b",
        q,
    ):
        return False
    if re.search(
        r"\b(?:if|would|could|will|assume|suppose|forecasted|expected|planned|scheduled|"
        r"due|balance|remind\w*|contact\w*|compare\w*|versus|vs|and|also|"
        r"si|prévu\w*|devrait|pourrait|paiera|solde|relanc\w*|échéance|et|aussi)\b",
        q,
    ):
        return False
    return bool(window(payload, after_cutoff=True))


def _sum(rows, key):
    if len(rows) == 1:
        return field(rows[0]["ref"], key)
    return "{{sum:" + ",".join(row["ref"] + "." + key for row in rows) + "}}"


def _activity(code, days, fr):
    if not days:
        label = "Aucune donnée Yango enregistrée" if fr else "No Yango data recorded"
        return label + f" [trips-{code}]."
    gross, trips = _sum(days, "gross"), _sum(days, "trips")
    if fr:
        return (
            f"Recettes brutes Yango de {gross} FCFA pour {trips} courses enregistrées."
        )
    return f"Yango recorded {gross} FCFA in gross fares across {trips} trips."


def _receipt(row, fr):
    ref = row["ref"]
    at, amount = field(ref, "at"), money(ref, "amount")
    if row["kind"] == "refund":
        label = "Remboursement" if fr else "Refund"
        line = f"{label} · {at} · {{{{abs:{ref}.amount}}}} FCFA"
        if original := row.get("original"):
            line += (
                " · Versement initial" if fr else " · Original payment"
            ) + f" [{original}]"
        return line
    source = {
        "Wave": "Wave",
        "Cash": "en espèces" if fr else "cash",
        "Office": "au bureau" if fr else "office",
    }.get(row["source"], "")
    lead = f"Versement {source}" if fr else f"{source.capitalize()} payment"
    line = f"{lead.strip()} · {at} · {amount}"
    if row["reversed"]:
        line += (" · Montant remboursé " if fr else " · Refunded ") + money(
            ref, "reversed"
        )
        line += "".join(f" [{token}]" for token in row["refundRefs"])
    if row["messageRefs"]:
        label = (
            ("Message lié" if fr else "Linked message")
            if len(row["messageRefs"]) == 1
            else ("Messages liés" if fr else "Linked messages")
        )
        line += " · " + label + "".join(f" [{token}]" for token in row["messageRefs"])
    allocations = []
    for i, (day, _) in enumerate(row["covers"]):
        if day == "opening":
            target = (
                "Dette initiale" if fr else "Opening debt"
            ) + f" [charge-{row['code']}-opening]"
        elif day == "credit":
            target = "Avoir" if fr else "Credit"
        else:
            charge = f"charge-{row['code']}-{day}"
            target = (
                field(charge, "day")
                if charge in row.get("chargeRefs", [])
                else field(ref, f"covers.{i}.0")
            )
        if len(row["covers"]) == 1 and not row["reversed"]:
            if day == "credit":
                return line + (" · Conservé en avoir." if fr else " · Held as credit.")
            if day == "opening":
                return (
                    line
                    + (
                        " · Affecté à la dette initiale."
                        if fr
                        else " · Applied to opening debt."
                    )
                    + f" [charge-{row['code']}-opening]"
                )
            return line + (" · Affecté au " if fr else " · Applied to ") + target + "."
        allocations.append(target + " · " + money(ref, f"covers.{i}.1"))
    if allocations:
        line += (
            ("\nAffectation" if fr else "\nAllocation")
            + "\n- "
            + "\n- ".join(allocations)
        )
    return line


def _reports(evidence, facts, fr):
    single = evidence["from"] == evidence["to"]
    reports = defaultdict(list)
    cutoff = evidence["to"] > facts["chargesThrough"]
    if cutoff:
        note = (
            (
                "Journée de clôture partielle. L’activité Yango s’arrête au "
                if fr
                else "Partial cutoff day. Yango records run through "
            )
            + field(
                "view-overview" if "fleet" in facts else facts["focus"][0],
                "chargesThrough",
            )
            + "."
        )
        for name in ("activity", "payments", "daily") if single else ("period",):
            reports[name].append(note)
    if not single and "fleet" in facts:
        bounds = [field("day-" + evidence[key], "day") for key in ("from", "to")]
        reports["period"].append(" – ".join(bounds))
    for code, rows in evidence["drivers"].items():
        recorded = [row for row in rows["serviceDays"] if row.get("trips") is not None]
        postings = [r for r in rows["postedOn"] if _assigned(r)]
        activity = _activity(code, recorded, fr)
        if recorded:
            if len(recorded) < len(rows["serviceDays"]):
                activity += (
                    " Données Yango partielles."
                    if fr
                    else " Yango records are incomplete."
                )
            activity += _plate({"code": code}, facts, fr)
        if single and rows["serviceDays"]:
            activity = field(rows["serviceDays"][0]["ref"], "day") + " · " + activity
        elif single and "fleet" in facts:
            activity = field("day-" + evidence["from"], "day") + " · " + activity
        if not postings:
            label = (
                "Aucun versement ni remboursement affecté"
                if fr
                else "No assigned payment or refund"
            )
            payments = label + f" [history-{code}]."
            if single and "fleet" in facts:
                payments = field("day-" + evidence["from"], "day") + " · " + payments
        elif single:
            payments = "\n".join(_receipt(row, fr) for row in postings)
            if len(postings) > 1:
                label = "Total net encaissé" if fr else "Net receipts"
                payments += "\n" + label + " · " + _sum(postings, "amount") + " FCFA."
        else:
            label = (
                "Versements nets par date d’encaissement"
                if fr
                else "Net payments by posting date"
            )
            payments = label + " · " + _sum(postings, "amount") + " FCFA."
        if single:
            reports["activity"].append(f"{code} · {activity}")
            reports["payments"].append(f"{code} · {payments}")
        reports["daily" if single else "period"].append(
            f"{code} · {activity}\n{payments}"
        )
    return {name: "\n\n".join(parts) for name, parts in reports.items()}


def _assigned(row):
    return row["kind"] in ("payment", "refund") and not row["unresolved"]


def extract(payload):
    """Retain complete dated rows for each unambiguous account, never source text."""
    facts = payload["close"]
    focus = facts["focus"]
    if (
        not 1 <= len(focus) <= 4
        or facts["ambiguousNames"]
        or facts.get("scenario")
        or facts["focusVehicles"]
        or facts["focusReceipts"]
    ):
        return None
    bounds = window(payload)
    if not bounds:
        return None
    start, end = bounds
    accounts = {a["code"]: a for a in facts["accounts"]}
    drivers = {}
    messages, links, refunds = [], defaultdict(list), defaultdict(list)
    refs = {
        p["ref"]
        for p in facts["receipts"]
        if p["code"] in focus and start <= p["at"][:10] <= end
    }
    for msg in facts["messageIndex"]:
        ref = msg.get("postedReceipt", {}).get("ref")
        if ref in refs:
            links[ref].append(msg["ref"])
            messages.append(
                {
                    k: msg[k]
                    for k in (
                        "ref",
                        "at",
                        "kind",
                        "simulated",
                        "direct",
                        "code",
                        "direction",
                        "postedReceipt",
                        "reviewRef",
                    )
                    if k in msg
                }
            )
    for p in facts["receipts"]:
        if p.get("original") in refs and p["kind"] == "refund":
            refunds[p["original"]].append(p["ref"])
    for code in focus:
        if code not in accounts:
            return None
        days = [r for r in accounts[code]["charges"] if start <= r["day"] <= end]
        observed = [r for r in days if r.get("trips") is not None]
        posted = [
            dict(p, messageRefs=links[p["ref"]], refundRefs=refunds[p["ref"]])
            for p in facts["receipts"]
            if p["code"] == code and p["ref"] in refs
        ]
        if any(
            sum(amount for _, amount in p["covers"]) != p["amount"] - p["reversed"]
            for p in posted
            if p["kind"] == "payment" and not p["unresolved"]
        ):
            return None
        drivers[code] = {
            "serviceDays": days,
            "postedOn": posted,
            "totals": {
                "observedDays": len(observed),
                "grossFares": sum(r["gross"] for r in observed) if observed else None,
                "trips": sum(r["trips"] for r in observed) if observed else None,
                "netReceived": sum(r["amount"] for r in posted if _assigned(r)),
            },
        }
    evidence = {"from": start, "to": end, "drivers": drivers, "messageIndex": messages}
    if (
        len(json.dumps(evidence, ensure_ascii=False, separators=(",", ":")).encode())
        > 30_000
    ):
        return None
    reports = _reports(evidence, facts, payload["language"] == "fr")
    if max(map(len, reports.values())) > 8000:
        return None
    return evidence, reports
