"""Recognize complete fleet comparisons and leaderboards before invoking a model.

Name resolution uses the same operand boundaries. Never interpret a loose
substring, a date filter, or a conditional as a request for the whole close.
"""

import re

from .answers import field, money

_CODE = r"(?:LBP-[0-9]{1,6}|D[0-9]+)"
_NAME = rf"(?:{_CODE}|[^\W\d_]+|\[ambiguous: {_CODE}(?: / {_CODE})+\])"
_PREFIX = r"(?:(?:can you|could you|please|peux-tu|pouvez-vous) )?"
_PAIR = re.compile(
    _PREFIX
    + rf"(?:(?:compare|comparez|comparer|compare-moi|comparison between|comparaison entre) )?"
    rf"(?P<first>{_NAME})(?P<join> (?:and|et|avec|to|with|vs\.?|versus) |, ?| & )(?P<second>{_NAME})",
    re.IGNORECASE,
)
_RANK = re.compile(
    _PREFIX + r"(?:(?:who are|show me|list|give me|quels sont|montre-moi|donne-moi) )?"
    r"(?:(?:the|our|my|les|nos|le) )?(?:top )?"
    r"(?P<count>[1-9][0-9]?|one|two|three|four|five|ten|deux|trois|quatre|cinq|dix) "
    r"(?P<metric>(?:(?:top|highest|best|biggest) )?(?:yango )?earners?|"
    r"(?:highest |top )?earning drivers?|drivers (?:by (?:gross |yango )?(?:earnings|fares|revenue|trips)|with the most trips)|"
    r"chauffeurs (?:qui gagnent le plus|par (?:recettes(?: brutes)?|revenus|nombre de courses)|avec le plus de courses))"
    r"(?P<daily> per (?:observed )?day| par jour)?",
    re.IGNORECASE,
)
# The unfiltered arrears table requires a complete request. For a mechanical
# exclusion the analyst can separately select an outage-aware comparison.
_ARREARS = re.compile(
    _PREFIX
    + r"(?:(?:(?:rank|prioriti[sz]e|which) (?:active )?drivers (?:are )?earning "
    r"(?:good fares|enough(?: to (?:cover|pay) (?:the daily charge|us))?) "
    r"(?:while|but) (?:consistently|repeatedly) (?:falling behind|in arrears|overdue)"
    r"|who repeatedly earned at least the daily charge but still owes (?:us|money))"
    r"(?: ?[.?!] (?:who first|who (?:should|can) (?:we|i) contact first|"
    r"rank the drivers i can contact(?: and explain which cases need proof)?))?"
    r"|(?:quels|classe(?:r|z)? les) chauffeurs (?:actifs )?gagnent assez mais "
    r"sont (?:souvent|régulièrement) en retard(?: ?[.?!] classement par priorité)?)",
    re.IGNORECASE,
)
_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "ten": 10,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "dix": 10,
}


def normalize(text):
    return " ".join(text.replace("’", "'").split()).rstrip(" ?!.")


def pair(text):
    match = _PAIR.fullmatch(text)
    if match and (
        match["join"].strip().lower().startswith("v")
        or re.search(r"compar", text[: match.start("first")], re.IGNORECASE)
    ):
        return match
    return None


def _near(a, b):
    """One insertion, deletion, substitution or adjacent transposition."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    i = next((j for j, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    if len(a) != len(b):
        return a[i:] == b[i + 1 :]
    return (
        a[i + 1 :] == b[i + 1 :]
        or a[i : i + 2] == b[i : i + 2][::-1]
        and a[i + 2 :] == b[i + 2 :]
    )


_BEFORE = frozenset(
    [
        "compare",
        "comparer",
        "comparez",
        "between",
        "entre",
        "versus",
        "vs",
        "and",
        "et",
        "avec",
        "with",
        "than",
        "que",
        "does",
        "did",
        "for",
        "about",
        "from",
        "de",
        "pour",
        "doit",
        "driver",
        "chauffeur",
        "is",
        "has",
        "was",
        "to",
        "of",
        "why",
        "pourquoi",
        "can",
        "owe",
        "like",
        "chez",
        "par",
        "contact",
        "remind",
        "against",
        "or",
        "ou",
    ]
)
_AFTER = frozenset(
    [
        "owes",
        "owe",
        "paid",
        "did",
        "has",
        "was",
        "is",
        "and",
        "et",
        "s",
        "versus",
        "vs",
        "doit",
        "a",
        "est",
        "earned",
        "worked",
        "or",
        "ou",
        "against",
    ]
)
_SKIP = frozenset(
    [
        "code",
        "codes",
        "none",
        "done",
        "gone",
        "come",
        "zone",
        "cost",
        "this",
        "that",
        "them",
        "both",
        "they",
        "leur",
        "tous",
        "vous",
        "money",
        "some",
        "take",
        "more",
        "make",
        "each",
        "mark",
        "does",
    ]
)


def candidates(words, index, names):
    """Allow near names in a subject slot, including inside a longer question."""
    word = words[index]
    if len(word) < 4 or not word.isalpha() or word in names or word in _SKIP:
        return set()
    before = words[index - 1] if index else ""
    after = words[index + 1] if index + 1 < len(words) else ""
    if before in {"garage", "ets", "societe", "boutique"}:
        return set()
    if index and before not in _BEFORE and after not in _AFTER:
        return set()
    # A hard initial c can also be written k. Never autocorrect a code.
    variants = {word, re.sub("^c(?=[aou])", "k", word)}
    return {
        code
        for candidate, codes in names.items()
        if len(candidate) >= 4 and any(_near(v, candidate) for v in variants)
        for code in codes
    }


def ranking(text):
    text = text.casefold()
    if text in (
        "who earned the most",
        "who earns the most",
        "who is our top earner",
        "who's our top earner",
        "qui gagne le plus",
        "qui a gagné le plus",
    ):
        return 1, "grossFares"
    match = _RANK.fullmatch(text)
    if not match:
        return None
    count = match["count"]
    count = int(count) if count.isdecimal() else _NUMBERS[count]
    if match["metric"].endswith(("trips", "courses")):
        return None if match["daily"] else (count, "trips")
    return count, "grossPerDay" if match["daily"] else "grossFares"


def _plate(row, facts, fr):
    for review in facts["reviews"]:
        if (
            review["reason"] == "plate"
            and review["status"] == "open"
            and row["code"] in review["forCodes"]
        ):
            label = (
                "Rapprochement par plaque à vérifier"
                if fr
                else "Plate match under review"
            )
            return f" · {label} [{review['ref']}]"
    return ""


def _activity(row, fr, metric=None):
    if not row["activity"]["observedDays"]:
        return "Activité non renseignée" if fr else "No activity records"
    ref = "trips-" + row["code"]
    gross = money(ref, "grossFares")
    days = field(ref, "observedDays") + (
        " j" if fr else " day" if row["activity"]["observedDays"] == 1 else " days"
    )
    trips = (
        field(ref, "trips")
        + (" course" if fr else " trip")
        + ("" if row["activity"]["trips"] == 1 else "s")
    )
    daily = money(ref, "grossPerDay") + ("/jour" if fr else "/day")
    if metric == "trips":
        return f"{trips} · {gross} · {days}"
    if metric == "grossPerDay":
        return f"{daily} · {gross} · {days}"
    if metric == "grossFares":
        return f"{gross} · {trips} · {days}"
    return f"{gross} · {trips} · {days} · {daily}"


def _standing(row, facts, fr):
    code = row["code"]
    if row["balance"] < 0:
        return (
            ("Avoir de " if fr else "Credit of ") + "{{abs:" + code + ".balance}} FCFA"
        )
    if not row["balance"]:
        return "À jour" if fr else "Nothing due"
    label = money(code, "balance") + (" dus" if fr else " due")
    if row["contact"] == "paymentReminder":
        return label + (" · Relance possible" if fr else " · Reminder allowed")
    if row["contact"] == "paused":
        label += (
            " · Aucun contact avant le " if fr else " · No contact before "
        ) + field("followUp-" + code, "date")
    elif row["contact"] == "evidenceOnly":
        label += " · Justificatif uniquement" if fr else " · Request proof only"
    reasons = {q["ref"]: q["reason"] for q in facts["reviews"]}
    for ref in row["holdCases"]:
        reason = {
            "claim": "Versement à vérifier" if fr else "Unconfirmed payment",
            "disputed": "Panne contestée" if fr else "Disputed breakdown",
        }.get(reasons[ref], "À vérifier" if fr else "Under review")
        label += f" · {reason} [{ref}]"
    return label


def _compare(rows, facts, fr):
    lines = []
    if all(row["activity"]["observedDays"] for row in rows):
        high, low = sorted(rows, key=lambda row: -row["activity"]["grossFares"])
        a, b = high["code"], low["code"]
        if high["activity"]["grossFares"] == low["activity"]["grossFares"]:
            lines.append(
                "Même total brut Yango." if fr else "Recorded gross fares are tied."
            )
        else:
            gap = "{{diff:trips-" + a + ".grossFares,trips-" + b + ".grossFares}} FCFA"
            lines.append(
                f"{a} a généré {gap} de plus que {b}."
                if fr
                else f"{a} generated {gap} more than {b}."
            )
            if high["activity"]["grossPerDay"] < low["activity"]["grossPerDay"]:
                lines.append(
                    f"{b} gagne plus par jour renseigné."
                    if fr
                    else f"{b} earned more per recorded day."
                )
    lines.append(
        (
            "Recettes brutes Yango, jours renseignés"
            if fr
            else "Gross Yango fares, recorded days only"
        )
        + " · "
        + _PERIOD
    )
    lines.append("")
    for row in rows:
        code = row["code"]
        lines.append(
            f"- {code} [{code}] · " + _activity(row, fr) + _plate(row, facts, fr)
        )
        lines.append(_standing(row, facts, fr))
    return "\n".join(lines)


_PERIOD = "{{view-overview.start}} – {{view-overview.chargesThrough}}"


def _rank(accounts, spec, facts, fr):
    count, metric = spec
    rows = [a for a in accounts if a["activity"]["observedDays"]]
    rows.sort(key=lambda a: (-a["activity"][metric], a["code"]))
    if not rows:
        return (
            ("Aucune activité renseignée" if fr else "No Yango records")
            + " · "
            + _PERIOD
        )
    heading = {
        "grossFares": "Recettes brutes Yango" if fr else "Highest gross Yango fares",
        "trips": "Nombre de courses Yango" if fr else "Most Yango trips",
        "grossPerDay": "Recettes brutes Yango par jour renseigné"
        if fr
        else "Highest gross Yango fares per recorded day",
    }[metric]
    lead = [
        heading + " · " + _PERIOD,
        "Jours renseignés uniquement, avant frais."
        if fr
        else "Recorded days only, before expenses.",
    ]
    floor = rows[min(count, len(rows)) - 1]["activity"][metric]
    ranked = [a for a in rows if a["activity"][metric] >= floor]
    if len(ranked) > count:
        lead.append("Ex æquo inclus." if fr else "Includes ties at the cutoff.")
    if len(rows) < count:
        lead.append(
            "Tous les chauffeurs renseignés figurent ici."
            if fr
            else "All drivers with records are shown."
        )
    bullets = [
        f"- {r['code']} [{r['code']}] · "
        + _activity(r, fr, metric)
        + _plate(r, facts, fr)
        for r in ranked
    ]
    return "\n".join(lead + [""] + bullets)


def arrears(payload, *, check_garage=False):
    """An optional screen for repeated unpaid dates with observed gross fares.

    Keep every qualifying hold visible. Ability to pay, intent and past
    delinquency are not observable from a single close.
    """
    facts = payload["close"]
    if (
        payload["scope"] != "fleet"
        or facts["ambiguousNames"]
        or facts["focus"]
        or facts["focusReceipts"]
        or facts["focusVehicles"]
        or "whatsapp" in facts
        or "sourceText" in facts
        or payload.get("history")
    ):
        return None
    question = normalize(payload["question"])
    if check_garage:
        from . import periods

        if (
            periods.restricted(question)
            or not re.search(
                r"\b(?:mechanical|breakdowns?|pannes?|mécanique\w*)\b",
                question,
                re.IGNORECASE,
            )
            or not re.search(
                r"\b(?:behind|arrears|overdue|en retard|impayés?)\b",
                question,
                re.IGNORECASE,
            )
            or not re.search(
                r"\b(?:earn\w*|fares?|gross|gagn\w*|recettes?)\b",
                question,
                re.IGNORECASE,
            )
        ):
            return None
    elif not _ARREARS.fullmatch(question):
        return None
    eligible, holds, excluded = [], [], []
    for row in facts["accounts"]:
        if (
            row["status"] != "active"
            or row["balance"] <= 0
            or row["unpaidFareDays"] < 2
        ):
            continue
        if check_garage and (
            repairs := [
                c for c in row["charges"] if c["reason"] in ("garage", "partial")
            ]
        ):
            excluded.append((row, repairs))
            continue
        (eligible if row["ready"] else holds).append(row)
    if not eligible and not holds and not excluded:
        return None
    fr = payload["language"] == "fr"
    lead = (
        "Chauffeurs actifs avec plusieurs journées encore dues où les recettes "
        "brutes Yango atteignent le versement prévu. Classement par solde dû. "
        "Les frais et la capacité de paiement restent inconnus."
        if fr
        else "Active drivers with multiple unpaid dates when recorded gross fares met "
        "the daily charge, ranked by outstanding balance. Expenses and ability "
        "to pay are unknown."
    )
    parts = [lead + " [view-overdue]"]
    for group, label in (
        (eligible, "Relance autorisée" if fr else "Eligible for payment reminders"),
        (holds, "À vérifier séparément" if fr else "Separate checks before collection"),
    ):
        if not group:
            continue
        rows = [label]
        for row in sorted(group, key=lambda a: (-a["balance"], a["code"])):
            code = row["code"]
            count = field(code, "unpaidFareDays")
            days = "jours concernés" if fr else "qualifying days"
            rows.append(
                f"- {code} · {count} {days} [trips-{code}] · "
                + _standing(row, facts, fr)
                + _plate(row, facts, fr)
            )
        parts.append("\n".join(rows))
    if excluded:
        rows = [
            "Hors classement · garage ou panne partielle"
            if fr
            else "Excluded for garage repairs or partial outages"
        ]
        for account, repairs in excluded:
            dates = ", ".join(field(r["ref"], "day") for r in repairs)
            rows.append(f"- {account['code']} · {dates}")
        parts.append("\n".join(rows))
    return "\n\n".join(parts)


def report(payload):
    facts = payload["close"]
    if (
        payload["scope"] != "fleet"
        or "fleet" not in facts
        or facts["focusReceipts"]
        or facts["focusVehicles"]
        or "sourceText" in facts
        or "whatsapp" in facts
    ):
        return None
    text = normalize(payload["question"])
    fr = payload["language"] == "fr"
    accounts = {a["code"]: a for a in facts["accounts"]}
    if match := pair(text):
        if options := facts["ambiguousNames"]:
            labels = " / ".join(f"{c} [{c}]" for c in options[0])
            return (
                "Quel chauffeur vouliez-vous dire ? "
                if fr
                else "Which driver did you mean? "
            ) + labels
        a, b = match["first"].upper(), match["second"].upper()
        if a != b and {a, b} == set(facts["focus"]) and a in accounts and b in accounts:
            return _compare([accounts[a], accounts[b]], facts, fr)
    if facts["focus"] or facts["ambiguousNames"]:
        return None
    spec = ranking(text)
    # Reuse only the immediately preceding, complete fleet ranking. Recompute
    # from today's close, never from figures in the conversation.
    if payload.get("history") and text.casefold() in {
        "per day",
        "and per day",
        "what about per day",
        "par jour",
        "et par jour",
    }:
        previous = ranking(normalize(payload["history"][-1]["question"]))
        if previous and previous[1] == "grossFares":
            spec = previous[0], "grossPerDay"
    if spec:
        return _rank(accounts.values(), spec, facts, fr)
    return None
