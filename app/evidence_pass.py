"""Prepare optional source-bound calculations and check the analyst’s answer."""

import re
import unicodedata

from . import (
    answers,
    citations,
    dated,
    fleet_window,
    ledger_brief,
    performance,
    period_analysis,
    periods,
    timeline_analysis,
)
from .answers import field, money
from .provenance import after_departure

# Hints decide which additional tables to compute. Only the analyst selects a report.
_PEAK = re.compile(
    r"\b(?:highest|largest|most|best|maximum|max|busiest|biggest|peak|record|"
    r"plus (?:de|gros|grand|élevé|fort)|meilleur|pic)\b",
    re.IGNORECASE,
)


def _extrema(peaks, fr, question, facts):
    """Give each metric and scope a distinct title and field binding."""
    reports = {}
    for group, prefix in (("fleetDay", "fleet"), ("driverDay", "driver")):
        individual = group == "driverDay"
        for key, rows in peaks.get(group, {}).items():
            trips = key == "trips"
            label = (
                ("Record de courses" if fr else "Most trips")
                if trips
                else (
                    "Recettes brutes Yango maximales"
                    if fr
                    else "Highest gross Yango fares"
                )
            )
            if individual:
                label += (
                    " en une journée par chauffeur" if fr else " by one driver in a day"
                )
            else:
                label += (
                    " en une journée pour la flotte"
                    if fr
                    else " in a day across the fleet"
                )
            lines = [label]
            for row in rows:
                ref = row["ref"]
                line = [field(ref, "day")]
                if individual:
                    line.append(row["code"])
                line.extend(
                    [
                        field(ref, "trips") + (" courses" if fr else " trips"),
                        money(ref, "gross" if individual else "grossFares")
                        + (" de recettes brutes" if fr else " gross fares"),
                    ]
                )
                if individual:
                    line.append(
                        money(ref, "unpaid")
                        + (" restant à payer" if fr else " still unpaid")
                    )
                elif row["observedDays"] < row["assignedDays"]:
                    line.append("Données partielles" if fr else "Partial coverage")
                detail = performance._plate(row, facts, fr) if individual else ""
                lines.append("- " + " · ".join(line) + detail)
            reports[prefix + ("trips" if trips else "fares")] = "\n".join(lines)
    if payments := peaks.get("assignedWavePayment"):
        label = (
            "Plus gros versement Wave affecté"
            if fr
            else "Largest assigned Wave payment"
        )
        if len(payments) > 1 and re.search(
            r"\b(?:latest|most recent|plus récent|dernier)\b", question, re.IGNORECASE
        ):
            label += " (le plus récent à égalité)" if fr else " (latest of the ties)"
            payments = [p for p in payments if p["at"] == payments[0]["at"]]
        lines = [label]
        for row in payments:
            ref = row["ref"]
            text = f"- {field(ref, 'at')} · {row['code']} · {money(ref, 'amount')}"
            if row["reversed"]:
                text += (
                    " · "
                    + money(ref, "reversed")
                    + (" remboursés" if fr else " reversed")
                )
            lines.append(text)
        reports["wave"] = "\n".join(lines)
    return reports


def _individual_trips(q):
    return bool(
        re.search(
            r"\b(?:driver(?:.s)? code|code (?:du )?chauffeur|which driver|quel chauffeur|individual|single driver)\b",
            q,
            re.IGNORECASE,
        )
        and re.search(
            r"(?:highest|most|largest|maximum|plus de|record).{0,26}?(?:trip|course)",
            q,
            re.IGNORECASE,
        )
        and re.search(r"\b(?:day|daily|journée|jour)\b", q, re.IGNORECASE)
        and not re.search(r"combined|cumulé|together|ensemble", q, re.IGNORECASE)
    )


def analytics(payload, prompt):
    """Add complete, optional calculations, retaining all other authorized data."""
    facts = payload["close"]
    if facts.get("focusVehicles") or facts.get("focusReceipts") or "scenario" in facts:
        return prompt
    updated = dict(prompt)
    reports = dict(prompt.get("reports", {}))
    bounds = periods.resolve(payload)
    if not bounds:
        if payload.get("history"):
            pair = period_analysis.previous_ranking(payload)
        else:
            pair = period_analysis.compare(payload)
        if not pair:
            return prompt
        updated["periodAnalysis"], candidates = pair
        reports.update(candidates)
    elif period := period_analysis.build(payload, *bounds):
        updated["periodAnalysis"], candidates, plots = period
        reports.update(candidates)
        if plots:
            updated["charts"] = plots
    question = payload["question"]
    rankings = [
        [row["code"] for row in rows]
        for name, rows in updated.get("periodAnalysis", {}).items()
        if name.startswith("rank") and rows
    ]
    ranked = rankings[0] if len(rankings) == 1 else None
    if (
        bounds
        and timeline_analysis.relevant(question)
        and (timeline := timeline_analysis.build(payload, *bounds, ranking=ranked))
    ):
        updated["timeline"], candidates = timeline
        reports.update(candidates)
        if ranked:
            updated["timeline"]["rankedDrivers"] = ranked
    if not ({"periodAnalysis", "timeline"} & updated.keys()):
        return prompt
    updated["reports"] = reports
    return updated if ledger_brief.size(updated) <= 90_000 else prompt


def bind_coverage(prompt, template):
    """Bind echoed coverage pairs only when both numbers and the label match.

    Only the selected, single-day report can supply these references. An
    incomplete pair, a different unit or a different value remains unverified.
    """
    row = prompt.get("periodAnalysis", {}).get("coverage")
    if not row or not re.search(
        r"\{\{report\.coverage\}\}|\[report\.coverage\]", template
    ):
        return template
    ref = "day-" + row["day"]
    start = r"(?<![\w.,/+−-])"
    observed, assigned = row["observedDays"], row["assignedDays"]
    template = re.sub(
        start
        + str(observed)
        + r"( (?:of|sur) )"
        + str(assigned)
        + r"(?= (?:assigned driver[ -]days?|jours[ -]chauffeurs? affectés?|affectations?)\b)",
        lambda m: field(ref, "observedDays") + m[1] + field(ref, "assignedDays"),
        template,
        flags=re.IGNORECASE,
    )
    if observed:
        template = re.sub(
            start + str(row["trips"]) + r"(?= (?:trips?|courses?)\b)",
            field(ref, "trips"),
            template,
            flags=re.IGNORECASE,
        )
        gross = row["grossFares"]
        amounts = "|".join((str(gross), f"{gross:,}".replace(",", r"[, \u202f\xa0]")))
        template = re.sub(
            start
            + "(?:"
            + amounts
            + r")(?= FCFA (?:in gross fares|de recettes brutes)\b)",
            field(ref, "grossFares"),
            template,
            flags=re.IGNORECASE,
        )
    return template


def support_ranking(prompt, template):
    """Attach the recomputed interval if the analyst names the right runner-up.

    The assistant supplies the conclusion. Only Rive knows which daily rows
    support that position. Never substitute for an incorrect identification.
    """
    table = prompt.get("periodAnalysis", {})
    total = table.get("positionTotal")
    if not total:
        return template
    code = total["code"]
    prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]", " ", template)
    if not re.search(r"\b" + re.escape(code) + r"\b", prose):
        raise citations.Unverified(
            "Check position in periodAnalysis.leaders. Name the correct driver in your "
            "conclusion and support it with {{report.previousleaders}}."
        )
    # This follow-up asks only for one position in one earlier interval.
    # A genuine whole-close value or an incomplete sum is still wrong here.
    binding = total["binding"]
    template = template.replace("{{positionTotal}}", binding)
    allowed = {binding, "{{report.previousleaders}}"} | {
        field("day-" + table[key], "day") for key in ("from", "to")
    }
    if set(re.findall(r"\{\{[^{}]+\}\}", template)) - allowed:
        raise citations.Unverified(
            "Use {{positionTotal}} for the requested period total. Do not use "
            "a whole-close total, individual day or another driver's sum."
        )
    if "report.previousleaders" not in template and binding not in template:
        return template + "\n\n{{report.previousleaders}}"
    return template


def show_empty_window(prompt, template):
    """Keep an empty ranking tied to the exact requested interval in prose too."""
    analysis = prompt.get("periodAnalysis", {})
    if not any(k.startswith("rank") and not v for k, v in analysis.items()):
        return template
    days = list(dict.fromkeys((analysis["from"], analysis["to"])))
    if all("day-" + day + ".day" in template for day in days):
        return template
    label = "Période examinée" if prompt["language"] == "fr" else "Period checked"
    dates = " – ".join(field("day-" + day, "day") for day in days)
    return f"{template}\n\n{label} · {dates}"


def show_clocks(payload, template):
    """Expose both original times whenever a duration depends on them."""
    if "elapsed:" not in template:
        return template
    fr = payload["language"] == "fr"
    displayed = {key.strip() for key in re.findall(r"\{\{([^{}]+)\}\}", template)}
    missing = []
    for pair in re.findall(r"\{\{elapsed:([^{}]+)\}\}", template):
        for key in pair.split(","):
            key = key.strip()
            if key in displayed or not re.fullmatch(
                r"(?:message|receipt|cash)\d+\.timestamp", key
            ):
                continue
            displayed.add(key)
            if key.startswith("message"):
                label = "Heure du message" if fr else "Message time"
            else:
                label = "Heure au registre" if fr else "Ledger time"
            missing.append(label + " · {{" + key + "}}")
    return template + ("\n\n" + "\n".join(missing) if missing else "")


def disclose_simulation(payload, tokens, text):
    """Keep provenance visible even when the analyst writes custom prose."""
    if re.search(r"\bsimul\w*", text, re.IGNORECASE):
        return text
    simulated = {
        m["ref"]
        for m in payload["close"]["messageIndex"]
        if m["direct"] and m["simulated"]
    }
    refs = "".join(f"[{i}]" for i, ref in enumerate(tokens, 1) if ref in simulated)
    if not refs:
        return text
    label = (
        "Messages privés simulés"
        if payload["language"] == "fr"
        else "Simulated private messages"
    )
    return f"{text}\n\n{label} {refs}"


def charts(prompt, text, tokens):
    """Only draw server-owned rows of a selected, successfully verified report."""
    chosen = re.findall(r"(?:\{\{|\[)report\.([a-z]+)(?:\}\}|\])", text)
    result = []
    for key in dict.fromkeys(chosen):
        if chart := prompt.get("charts", {}).get(key):
            if any(r["ref"] not in tokens for r in chart["rows"]):
                raise citations.Unverified("Include the source for each chart row.")
            result.append(chart)
    return result


def enrich(payload, prompt):
    """Prefetch facts, never permissions. Drop optional work as a unit if too large."""
    facts, question = payload["close"], payload["question"]
    prompt = analytics(payload, prompt)
    if (
        "periodAnalysis" in prompt
        or payload.get("history")
        or facts.get("suggestedNames")
        or facts["ambiguousNames"]
        or facts["focusVehicles"]
        or facts["focusReceipts"]
        or "scenario" in facts
        or "sourceText" in facts
        or "whatsapp" in facts
        or "arrears" in prompt.get("reports", {})
    ):
        return prompt
    reports = {}
    summary = prompt["close"].copy()
    window = dated.window(payload)
    if window:
        extract = (
            dated.extract(payload)
            if facts["focus"]
            else fleet_window.extract(payload, *window)
        )
        if extract:
            summary["dateWindow"], reports = extract
    elif (screen := performance.arrears(payload, check_garage=True)) and len(
        screen
    ) <= 3600:
        reports["outagearrears"] = screen
    elif (
        not facts["focus"]
        and (
            "wholeCloseLeaders" not in summary
            or re.search(
                r"\b(?:single day|in a day|on one day|peak|single payment|une journée|pic)\b",
                question,
                re.IGNORECASE,
            )
        )
        and _PEAK.search(question)
        and re.search(
            r"\b(?:trips?|fares?|courses?|recettes?|wave)\b", question, re.IGNORECASE
        )
        and not _restricted(question)
        and (peaks := summary.get("periodPeaks"))
    ):
        reports = _extrema(peaks, payload["language"] == "fr", question, facts)
        if (
            _individual_trips(question)
            and "drivertrips" in reports
            and "wave" not in question.casefold()
        ):
            # Remove competing canned choices. All other records remain in scope.
            reports = {"drivertrips": reports["drivertrips"]}
            summary["periodPeaks"] = {
                "driverDay": {"trips": peaks["driverDay"]["trips"]}
            }
    if not reports:
        return prompt
    updated = dict(
        prompt, close=summary, reports={**prompt.get("reports", {}), **reports}
    )
    return updated if ledger_brief.size(updated) <= 90_000 else prompt


def _restricted(question):
    """An unrecognized date, subset or unknown code cannot imply the whole close."""
    text = "".join(
        c
        for c in unicodedata.normalize("NFKD", question.casefold())
        if not unicodedata.combining(c)
    )
    return (
        answers._SUBSET.search(question)
        or re.search(
            r"\d|\b(?:excluding|only active|before|after|today|until|"
            r"weekends?|weekdays?|semaine|week|month|mois|avant|apres|"
            r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
            r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b",
            text,
        )
        or re.search(rf"\b{dated._MONTH}", text)
    )


def _required(question, reports):
    """Independent constraints on the model's choice, never an answer by keyword."""
    q = question.casefold()
    needed = set()
    if "daily" in reports:
        if re.search("yango|fare|trip|course|recette|earn", q):
            needed.add("activity")
        if re.search("payment|receipt|versement|paiement|espèces|cash|reçu|wave", q):
            needed.add("payments")
    elif {"small", "largest", "fares"}.intersection(reports):
        if re.search("below|under|inférieur|en dessous", q):
            needed.add("small")
        if re.search(
            r"(?:biggest|largest|highest|plus gros|plus grand) (?:assigned |affecté )?(?:wave |payment|versement|paiement)",
            q,
        ):
            needed.add("largest")
        if re.search(
            r"(?:earned the most|highest (?:total |combined )?(?:gross |yango )*(?:fares|earnings)|meilleur cumul|plus de recettes)",
            q,
        ):
            needed.add("fares")
    elif set(reports).intersection(_PEAK_KEYS):
        if re.search(
            r"\b(?:biggest|largest|highest|maximum|plus gros|plus grand) "
            r"(?:(?:assigned|posted|payment|versement|paiement|affecté) ){0,3}wave\b",
            q,
        ):
            needed.add("wave")
        if _individual_trips(question):
            needed.add("drivertrips")
        elif re.search(
            r"\b(?:combined|together|ensemble|cumulé\w*|flotte|fleet[- ]wide|fleet)\b",
            q,
        ):
            if re.search(
                r"(?:highest|largest|most|maximum|plus de|record)(?: (?:combined|total|daily|fleet|number|of|de|la|flotte)){0,5} (?:trip|course)",
                q,
            ):
                needed.add("fleettrips")
            if re.search(
                r"(?:highest|largest|maximum|record)(?: (?:combined|daily|fleet|gross|yango|de)){0,5} (?:fare|recette)",
                q,
            ):
                needed.add("fleetfares")
    return needed


_PEAK_KEYS = {"fleettrips", "drivertrips", "fleetfares", "driverfares", "wave"}


def accepts(prompt, text):
    """Check coverage when a reply is made entirely of report selections."""
    reports = prompt.get("reports", {})
    selected = set(re.findall(r"(?:\{\{|\[)report\.([a-z]+)(?:\}\}|\])", text))
    if not selected or not selected <= reports.keys():
        return False
    needed = _required(prompt["question"], reports)
    if "daily" in selected:
        selected.update(("payments", "activity"))
    if (
        reports.keys() & _PEAK_KEYS
        and re.search(r"\b(trips?|courses?)\b", prompt["question"], re.IGNORECASE)
        and not selected.intersection(
            {"drivertrips", "fleettrips", "driverfares", "fleetfares"}
        )
    ):
        return False
    return needed <= selected


def check_authored(prompt, template):
    """The model must contribute an answer, even when it chooses a table."""
    prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]|\b(?:LBP-|D|V-)\d+\b", " ", template)
    if not re.search(r"[^\W\d_]{2,}", prose) or re.fullmatch(
        r"\s*(?:defer|here you go|see below|results?|voici|résultats?)\s*[.!:]*\s*",
        prose,
        re.IGNORECASE,
    ):
        raise citations.Unverified(
            "Write a specific conclusion or clarification in your own words. "
            "A calculation alone is insufficient. Cite the supporting record."
        )
    intent = prompt.get("referenceIntent")
    if intent and (
        "{{" in template
        or re.search(
            r"\b(?:FCFA|XOF|owes?|due|debt|dettes?)\b", template, re.IGNORECASE
        )
        or (intent != "chatLink" and "?" not in template)
    ):
        raise citations.Unverified(
            "Ask what the operator wants to see or which driver they mean. "
            "For an explicit chat request link the conversation. Omit amounts."
        )


_DRIVER = r"(?:LBP-|D)\d+"
_POSITIONS = {
    "first": 1,
    "premier": 1,
    "première": 1,
    "second": 2,
    "deuxième": 2,
    "third": 3,
    "troisième": 3,
}
_ORDINAL = r"(?:the |la |le )?(" + "|".join(_POSITIONS) + r")\b"
_TIED_SUBJECTS = re.compile(
    rf"\b({_DRIVER}(?:(?:,\s*|,? (?:and|et|&) ){_DRIVER})+)"
    r",? (?:are |were |sont |ont fini )?(?:both |all )?"
    r"(?:(?:tie(?:d)?\b|à égalité|ex[ -]?(?:æ|ae)quo)"
    rf"(?: (?:for |en |à |pour )?{_ORDINAL})?|(?:share|partagent) {_ORDINAL})",
    re.IGNORECASE,
)


_POSITION_CLAIM = re.compile(
    rf"\b({_DRIVER}) (?:"
    rf"(?:came|finished|ranked|ranks|placed|is|was|est|arrive|a fini) {_ORDINAL}"
    r"|(?:leads?|led|is the leader|was the leader|arrive en tête|est en tête)\b)",
    re.IGNORECASE,
)


def _check_ties(prompt, text, selected):
    """Compare a named tie with the underlying chart, before expanding reports."""
    rankings = [
        {row["ref"]: row["value"] for row in series["rows"]}
        for key, series in prompt.get("charts", {}).items()
        if key.startswith("rank") and (not selected or key in selected)
    ]
    if not rankings:
        return
    prose = " ".join(re.sub(r"\[[^\[\]]+\]|\{\{[^{}]+\}\}", "", text).split())
    if len(rankings) == 1:
        values = rankings[0]
        for match in _POSITION_CLAIM.finditer(prose):
            if re.search(
                r"(?:,|\band|\bet|&) $", prose[: match.start()], re.IGNORECASE
            ):
                continue  # A list can introduce a group of leaders.
            code = match[1].upper()
            place = _POSITIONS.get((match[2] or "").casefold(), 1)
            if code not in values or place != 1 + sum(
                v > values[code] for v in values.values()
            ):
                raise citations.Unverified(
                    "The stated position does not match the ranking for this interval. "
                    "Check the chart and count strictly higher scores, including ties."
                )
    for match in _TIED_SUBJECTS.finditer(prose):
        names = set(re.findall(_DRIVER, match[1].upper()))
        place = _POSITIONS.get((match[2] or match[3] or "").casefold())
        for values in rankings:
            if not names <= values.keys():
                continue
            scores = {values[code] for code in names}
            if len(scores) != 1:
                continue
            score = scores.pop()
            if not place or place == 1 + sum(v > score for v in values.values()):
                break
        else:
            raise citations.Unverified(
                "Check the named tie and position against the selected ranking. "
                "Tied drivers must have the same total. Count higher rows to find their position."
            )


def peak_overlap(prompt):
    """Compare sets of dates so a tied maximum can share one or more days."""
    peaks = prompt.get("periodAnalysis", {}).get("daypeaks", {})
    if len(peaks) != 2:
        return None
    left, right = ({r["day"] for r in rows} for rows in peaks.values())
    return left & right


def _check_peak_comparison(prompt, text):
    shared = peak_overlap(prompt)
    if shared is None:
        return
    prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]", "", text).casefold()
    same = re.search(
        r"\b(?:same (?:day|date)|coincide[ds]?|même (?:jour|date|journée)|coïncid\w*)\b",
        prose,
    )
    negative = same and re.search(
        r"\b(?:not|never|no|didn['’]t|don['’]t|pas|ne)\b[^.!?\n]{0,42}$",
        prose[: same.start()],
    )
    different = re.search(
        r"\b(?:different (?:days|dates)|(?:peaks|dates) (?:were |are )?different|"
        r"(?:jours|dates|pics) (?:sont )?différents?|aucune date commune)\b",
        prose,
    )
    if not shared and same and not negative:
        raise citations.Unverified(
            "The two daily maxima have no dates in common. Say they occurred on different days and use {{report.daypeaks}}."
        )
    if shared and (negative or different):
        raise citations.Unverified(
            "The daily maxima share at least one day. Include all ties using {{report.daypeaks}}."
        )


def fare_leaders(prompt):
    """Known gross-fare leaders for an unfiltered fleet interval, including ties."""
    reports = prompt.get("reports", {})
    rows = prompt.get("close", {}).get("dateWindow", {}).get("fares", [])
    if not rows or "fares" not in reports:
        return set()
    q = prompt["question"].casefold()
    if _required(q, reports) != {"fares"} or re.search(
        r"\b(?:per|average|daily average|net profit|take.home|among|excluding|except|second|runner.up|"
        r"active|former|only|if|below|above|par jour|moyenne|bénéfice|parmi|sauf|"
        r"hors|actifs?|anciens?|seulement|uniquement|si)\b",
        q,
    ):
        return set()
    return {row["code"] for row in rows}


def needs_postings(prompt):
    """An unrestricted question about money after a single driver's departure."""
    if "later" not in prompt.get("reports", {}) or prompt.get("history"):
        return False
    q = prompt["question"].casefold()
    return bool(
        re.search(r"\b(?:after|since|following|après|depuis)\b", q)
        and re.search(
            r"\b(?:pay\w*|paid|transfer\w*|receipts?|refund\w*|vers[ée]\w*|paiement\w*|rembours\w*)\b",
            q,
        )
        and not re.search(
            r"\b(?:before|if|only|wave|cash|office|first|latest|largest|"
            r"avant|si|uniquement|espèces|bureau|premier\w*|dernier versement)\b",
            q,
        )
        and not periods.restricted(
            re.sub(
                r"\b(?:since|depuis|last working day|dernier jour de travail)\b", "", q
            )
        )
    )


def check_selection(prompt, text, *, payload=None):
    """For a report-only response, require the whole selection on either path."""
    if leaders := fare_leaders(prompt):
        # The selected report supplies both the sums AND the source rows.
        # A list of individual days omits the total. A whole-close amount
        # or an incomplete sum in the lead would contradict the report.
        prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]", "", text)
        if (
            not re.search(r"\{\{report\.fares\}\}|\[report\.fares\]", text)
            or set(re.findall(_DRIVER, prose)) - leaders
            or re.search(
                r"\{\{[^{}]*\.(?:gross|grossFares|received|amount|netReceived)\b", text
            )
        ):
            raise citations.Unverified(
                "Use {{report.fares}} alone on a line. It supplies every winning driver, "
                "the gross total and payments with links for the requested dates. "
                "Do not repeat totals or list individual rows. Check dateWindow.fares."
            )
    if needs_postings(prompt):
        if not re.search(r"\{\{report\.later\}\}|\[report\.later\]", text):
            raise citations.Unverified(
                "Use {{report.later}} on its own line for ALL postings after departure. "
                "Do not retype allocations. Use {{standing:CODE}} separately for a requested balance."
            )
        (code,) = prompt["close"]["focus"]
        facts = (payload or prompt)["close"]
        end = next(
            (a["ended"] for a in facts.get("accounts", []) if a["code"] == code), ""
        )
        posted = after_departure(
            (r for r in facts.get("receipts", []) if r["code"] == code), end
        )
        if any(r["kind"] == "payment" for r in posted) and re.search(
            r"\b(?:no (?:later |further |more )?(?:payments?|receipts?)|paid nothing|"
            r"(?:did not|didn['’]t|never) pay|stopped paying|aucun (?:paiement|versement)|"
            r"(?:plus )?rien (?:versé|payé)|cessé de (?:payer|verser))\b",
            text,
            re.IGNORECASE,
        ):
            raise citations.Unverified(
                "Later payments exist. Use the complete departure report and avoid any denial of payment."
            )
        if re.search(r"\b(?:balance|solde)\b", prompt["question"], re.IGNORECASE) and (
            "{{standing:" + code + "}}" not in text
        ):
            raise citations.Unverified(
                "Also include {{standing:CODE}} on its own line for the requested balance."
            )
    if "standings" in prompt.get("reports", {}) and (
        not re.search(r"\{\{report\.standings\}\}|\[report\.standings\]", text)
        or re.search(
            r"\{\{(?:view-(?:overview|overdue|credit|settled)\."
            r"(?:overdue|settled|inCredit|owed|credit|netBalance)|(?:abs:)?(?:LBP-|D)\d+\.balance)\}\}",
            text,
        )
    ):
        raise citations.Unverified(
            "Explain the difference in words with [view-overview]. Use only "
            "{{report.standings}} on its own line for the account split and totals."
        )
    if "timeline" in prompt or "periodAnalysis" in prompt:
        # Real sources can still answer only one part of a compound request.
        question = prompt["question"].casefold()
        selected = set(re.findall(r"(?:\{\{|\[)report\.([a-z]+)(?:\}\}|\])", text))
        _check_ties(prompt, text, selected)
        _check_peak_comparison(prompt, text)
        prose = re.sub(r"(?:\{\{|\[)report\.[a-z]+(?:\}\}|\])", "", text).strip()
        if not prose and (
            re.search(r"\b(?:why|explain|how come|pourquoi|explique\w*)\b", question)
            or re.search(
                r"\b(?:did|were|are|ont-ils|est-ce que)\b.*\b(?:same|different|m[eê]me\w*)\b",
                question,
            )
            or re.search(
                r"\b(?:both lists|in common|overlap|les deux listes)\b", question
            )
            or (
                "timeline" in prompt
                and not selected.intersection(timeline_analysis.KEYS)
            )
            or (
                "timeline" in prompt
                and re.search(
                    r"\b(?:gap|apart|delay|how long|time difference|[ée]cart|d[ée]lai)\b",
                    question,
                )
                and not selected.intersection(
                    {"lastgap", "aftermessage", "cashgap", "rankedgap"}
                )
            )
        ):
            raise citations.Unverified(
                "Answer the remaining question explicitly with linked evidence. "
                "A table alone does not explain a comparison, cause or time gap."
            )
        if (
            prompt.get("timeline", {}).get("rankedDrivers")
            and "rankedcredits" in prompt["reports"]
            and re.search(
                r"\b(?:each|their|those drivers|chacun\w*|leurs?)\b", question
            )
            and re.search(
                r"\b(?:last|latest|most recent|dernier\w*) (?:payment|credit|receipt|paiement|versement)\w*\b",
                question,
            )
            and not re.search(
                r"\b(?:wave|cash|office|espèces|bureau|before|after|avant|après)\b",
                question,
            )
            and not selected.intersection({"rankedcredits", "rankedgap"})
            and not re.search(r"\{\{(?:receipt|cash)\d+\.timestamp\}\}", text)
        ):
            raise citations.Unverified(
                "Use {{report.rankedcredits}} for the latest payment of each ranked driver. "
                "A fleet maximum does not cover the individual receipts."
            )
        keys = prompt.get("periodAnalysis", {}).keys() & period_analysis.KEYS
        if keys - selected and (keys & selected or not prose):
            raise citations.Unverified(
                "Cover every requested metric. Use each matching periodAnalysis report "
                "on its own line, or explain the different scope with direct evidence."
            )
    if (
        "onDemand" in prompt
        and re.fullmatch(
            r"(?:\s*(?:\{\{report\.[a-z]+\}\}|\[report\.[a-z]+\]))+\s*", text
        )
        and not accepts(prompt, text)
    ):
        raise citations.Unverified(
            "These reports alone do not cover the requested measures. "
            "Include every required section or use the ledger records directly."
        )


def _check_outage(close, text):
    """Reject a specific misreading of the driver's responsibility for an accident."""
    vehicles = close.get("vehicles", close.get("vehiclesWithOutagesOrInFocus", []))
    for vehicle in vehicles:
        if {o["reason"] for o in vehicle["outages"]} != {"driverAtFault"}:
            continue
        subjects = [vehicle["ref"]]
        if len(vehicle["assignments"]) == 1:
            subjects.append(vehicle["assignments"][0]["code"])
        code = r"\b(?:" + "|".join(map(re.escape, subjects)) + r")\b"
        mechanical = (
            r"(?:mechanical (?:fault|failure|breakdown|issue|problem)|panne mécanique)"
        )
        if re.search(
            mechanical
            + r" (?:is |was |est |a été )?(?:recorded |reported |signalée |constatée )?(?:for|on|pour|sur) "
            + code
            + "|"
            + code
            + r" (?:had|has|experienced|a eu|a subi) (?:a|an|une) "
            + mechanical,
            text,
            re.IGNORECASE,
        ):
            raise citations.Unverified(
                "The outage records an accident for which the driver was responsible. Do not describe this as a mechanical breakdown."
            )


def _check_coverage(prompt, text):
    """A top result for a day cannot establish how many people drove."""
    coverage = prompt.get("periodAnalysis", {}).get("coverage", {})
    if coverage.get("observedDays", 0) > 1 and re.search(
        r"\b(?:only (?:one |a single |recorded |observed )*driver(?: result)? "
        r"(?:was|had|drove|recorded|worked|with|has)|only (?:LBP-|D)\d+ (?:drove|worked|had (?:a |an )?(?:record|trip))"
        r"|(?:un seul|le seul) chauffeur (?:a |avec |observé|enregistré|est ))",
        text,
        re.IGNORECASE,
    ):
        raise citations.Unverified(
            "More than one driver has a record. Use the coverage report. "
            "Missing activity does not establish zero trips."
        )


def all_source_receipts(prompt) -> bool:
    """Only an unfiltered request for the net amount assigned to drivers."""
    q, facts = prompt["question"].casefold(), prompt["close"]
    return (
        "fleet" in facts
        and not prompt.get("history")
        and not any(
            facts.get(k)
            for k in (
                "focus",
                "focusVehicles",
                "focusReceipts",
                "ambiguousNames",
                "suggestedNames",
            )
        )
        and re.search(
            r"\b(?:net (?:assigned |credited |driver |fleet )?(?:receipts|collections|payments)|"
            r"(?:versements|encaissements|paiements) nets (?:affectés|attribués|de la flotte))\b",
            q,
        )
        is not None
        and not re.search(
            r"\b(?:wave|cash|office|wallet|espèces|caisse|bureau|portefeuille|"
            r"if|si|only|uniquement|active|actifs?|by driver|par chauffeur|top|most|highest|largest)\b",
            q,
        )
        and not periods.restricted(q)
    )


def _check_collection_scope(prompt, text):
    """A channel subtotal is not the fleet's net collections."""
    if ".netReceived" not in text or not all_source_receipts(prompt):
        return
    bindings = {value.strip() for value in re.findall(r"\{\{([^{}]+)\}\}", text)}
    if not bindings.intersection(
        {
            "view-overview.netReceived",
            "view-collections.netReceived",
            "sum:view-wave.netReceived,view-cash.netReceived",
            "sum:view-cash.netReceived,view-wave.netReceived",
        }
    ) and any(
        re.search(r"view-(?:wave|cash|payments)\..*netReceived", key)
        for key in bindings
    ):
        raise citations.Unverified(
            "For net assigned receipts across all channels use {{view-collections.netReceived}}. "
            "Wave alone excludes cash and office receipts. Deposits stay separate."
        )


def _check_claim_pair(prompt, text, tokens):
    """Require distinct evidence for the open claim and the unidentified money."""
    q, close = prompt["question"], prompt["close"]
    if not (
        close.get("fleet")
        and not close.get("focus")
        and re.search(
            r"\b(?:unassigned|unmatched|unidentified|non (?:affecté|identifié)\w*)\b",
            q,
            re.IGNORECASE,
        )
        and re.search(
            r"\b(?:claim|déclaration|réclamation|signalement)\w*\b", q, re.IGNORECASE
        )
        and re.search(r"\b(?:who|which driver|qui|quel chauffeur)\b", q, re.IGNORECASE)
    ):
        return
    cases = [
        r
        for r in close.get("reviews", [])
        if r["reason"] == "claim" and r["status"] == "open"
    ]
    if (
        len(cases) != 1
        or not isinstance(cases[0]["forCodes"], list)
        or len(cases[0]["forCodes"]) != 1
    ):
        return
    case = cases[0]
    unmatched = {
        row["ref"]
        for row in close.get("selectedReceipts", close.get("receipts", []))
        if row["unresolved"] and row["amount"] > 0
    }
    if unmatched and not (unmatched | {"view-unassigned"}).intersection(tokens):
        raise citations.Unverified(
            "Cite the separate unidentified incoming payment or {{view-unassigned.unresolvedIncoming}}."
        )
    if case["ref"] not in tokens or case["forCodes"][0] not in text:
        raise citations.Unverified(
            "Identify the account in the open claim review (reason=claim) and cite that case. "
            "The separate unmatched transaction cannot establish who paid."
        )


def _unique_positions(prompt):
    """Only exact, unfiltered positions with a single winner."""
    leaders = prompt["close"].get("wholeCloseLeaders")
    if not leaders or "periodAnalysis" in prompt:
        return
    q = prompt["question"].casefold()
    if _restricted(q) or re.search(
        r"\b(?:if|active|inactive|former|only|excluding|except|with|where|si|actifs?|uniquement|avec|ayant|selon)\b",
        q,
    ):
        return
    requested = []
    if re.search(r"\b(?:most recorded days|plus de jours renseignés)\b", q):
        requested.append(("observedDays", 0))
    if re.search(
        r"\b(?:seconde?|deuxième)\b.{0,35}\b(?:gross fares per recorded day|recettes brutes par jour renseigné)\b",
        q,
    ):
        requested.append(("grossPerDay", 1))
    if re.search(r"\b(?:top|best) earner\b", q) and not re.search(
        r"per (?:recorded )?day|average|by trips", q
    ):
        requested.append(("grossFares", 0))
        if re.search(r"\brunner.up\b", q):
            requested.append(("grossFares", 1))
    if re.search(r"\b(?:biggest|top) payer\b", q) and "net credited payments" in q:
        requested.append(("received", 0))
    for key, index in requested:
        rows = leaders.get(key, [])
        if len(rows) <= index or (
            index and rows[index - 1]["value"] == rows[index]["value"]
        ):
            continue
        winners = [row for row in rows if row["value"] == rows[index]["value"]]
        if len(winners) != 1:
            continue
        yield key, winners[0]


def show_leader_values(prompt, template):
    """Show the winning measure and any requested activity for a sole winner."""
    labels = {
        "trips": ("Trips", "Courses"),
        "observedDays": ("Recorded days", "Jours renseignés"),
        "grossFares": ("Gross fares", "Recettes brutes"),
        "grossPerDay": (
            "Gross fares per recorded day",
            "Recettes brutes par jour renseigné",
        ),
        "received": ("Net payments", "Versements nets"),
    }
    prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]", "", template)
    positions = list(_unique_positions(prompt))
    for key, row in positions:
        code = row["code"]
        if not re.search(r"\b" + re.escape(code) + r"\b", prose):
            continue
        metrics = {key: row["field"]}
        # A ranked activity row guarantees at least one observed day. A
        # payment leader need not have activity. Avoid guessing which driver
        # a follow-up metric refers to when there are multiple winners.
        if len(positions) == 1 and key != "received":
            q = prompt["question"].casefold()
            for measure, pattern in (
                ("trips", r"\b(?:trips?|courses?)\b"),
                ("grossFares", r"\b(?:gross (?:yango )?fares|recettes brutes)\b"),
                (
                    "observedDays",
                    r"\b(?:recorded days?|observed days?|jours? renseignés?)\b",
                ),
            ):
                if re.search(pattern, q):
                    metrics[measure] = "trips-" + code + "." + measure
        details = []
        for measure, path in metrics.items():
            alternate = (
                code + ("." if measure == "received" else ".activity.") + measure
            )
            if any(
                re.search(r"\{\{\s*" + re.escape(field) + r"\s*\}\}", template)
                for field in (path, alternate)
            ):
                continue
            label = labels[measure][int(prompt["language"] == "fr")]
            unit = "" if measure in ("observedDays", "trips") else " FCFA"
            details.append(label + " · {{" + path + "}}" + unit)
        if details:
            template += "\n\n" + code + " · " + " · ".join(details)
    return template


def _check_leaders(prompt, text, tokens):
    prose = re.sub(r"\{\{[^{}]+\}\}|\[[^\[\]]+\]", "", text)
    for key, row in _unique_positions(prompt):
        if not re.search(r"\b" + re.escape(row["code"]) + r"\b", prose) or not {
            row["field"].split(".")[0],
            row["code"],
        }.intersection(tokens):
            raise citations.Unverified(
                "Check the requested position in wholeCloseLeaders."
                + key
                + " (descending). Identify the account and cite its field directly."
            )


def check_projection(payload, expanded):
    """A simulated payment may not be backed by a historical receipt."""
    plan = payload["close"].get("scenario")
    if not plan:
        return
    fields = {m.strip() for m in re.findall(r"\{\{([^{}]+)\}\}", expanded)}
    code = plan["code"]
    outcome = "credit" if plan["credit"] else "due"
    required = {code + ".scenario.amount", code + ".scenario." + outcome}
    if re.search(
        r"\b(?:cover\w*|days?|dates?|couv\w*|jour\w*)\b",
        payload["question"],
        re.IGNORECASE,
    ):
        for item in plan["allocations"]:
            required.add(item["ref"] + ".scenario.applied")
            if not item["ref"].endswith("-opening"):
                required.add(item["ref"] + ".day")
    if (
        not required <= fields
        or re.search(r"\b(?:receipt|cash)\d+\b", expanded)
        or not re.search(
            r"\b(?:if|would|hypothetical|si|aurait|resterait|versait)\b",
            expanded,
            re.IGNORECASE,
        )
        or re.search(
            r"\b(?:has been (?:posted|credited)|was (?:posted|credited)|a été (?:crédité|enregistré|comptabilisé))\b",
            expanded,
            re.IGNORECASE,
        )
    ):
        raise citations.Unverified(
            "This is hypothetical. Include the proposed amount, the correct resulting "
            "debt or credit and all requested allocations. Use {{report.projection}} "
            "if available. No receipt was posted."
        )


def verify(prompt, expanded, tokens):
    """A fleet total and an individual record can both be valid but not interchangeable."""
    if prompt.get("dateAfterCutoff"):
        ref = "view-overview" if prompt["scope"] == "fleet" else prompt["scope"]
        fields = {m.strip() for m in re.findall(r"\{\{([^{}]+)\}\}", expanded)}
        if not fields or fields - {ref + ".chargesThrough", ref + ".cutoffGMT"}:
            raise citations.Unverified(
                "The requested day is outside the ledger. Cite only the supplied "
                "chargesThrough or cutoffGMT boundary. Do not give an amount or count."
            )
    if "close" in prompt:
        _check_outage(prompt["close"], expanded)
        _check_coverage(prompt, expanded)
        _check_leaders(prompt, expanded, tokens)
        _check_claim_pair(prompt, expanded, tokens)
        _check_collection_scope(prompt, expanded)
    reports = prompt.get("reports", {})
    if not reports.keys() & _PEAK_KEYS:
        return
    peaks = prompt["close"]["periodPeaks"]
    records = {
        "drivertrips": peaks.get("driverDay", {}).get("trips", []),
        "fleettrips": peaks.get("fleetDay", {}).get("trips", []),
        "fleetfares": peaks.get("fleetDay", {}).get("grossFares", []),
        "wave": peaks.get("assignedWavePayment", []),
    }
    for key in _required(prompt["question"], reports) & reports.keys():
        for row in records[key]:
            # For a tie, the supplied report can itself request just the latest.
            if key == "wave" and not re.search(
                r"\b" + re.escape(row["ref"]) + r"\b", reports[key]
            ):
                continue
            if row["ref"] not in tokens or (
                row.get("code") and row["code"] not in expanded
            ):
                raise citations.Unverified(
                    "Check the requested metric and scope. Use {{report."
                    + key
                    + "}} with the exact record and driver code where applicable."
                )
