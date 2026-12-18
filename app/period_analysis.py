"""Optional fleet reports from one verified, inclusive calendar window.

The wording suggests evidence to prepare. It never authorizes an answer.
Amounts in the answer remain bound to the same rows that feed each chart.
"""

import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from . import dated, performance
from .answers import field

# Driver source field, fleet day field, English label, French label.
_METRICS = {
    "fares": ("gross", "grossFares", "Gross Yango fares", "Recettes brutes Yango"),
    "trips": ("trips", "trips", "Yango trips", "Courses Yango"),
    "payments": ("amount", "netReceived", "Net payments", "Versements nets"),
}
KEYS = {"coverage", "daypeaks"} | {
    kind + metric for kind in ("rank", "daily", "compare") for metric in _METRICS
}
_MEASURE = re.compile(
    r"\b(?:(?P<fares>earners?|earnings?|earned|fares?|revenues?|recettes?|revenus?|gagn\w*)|"
    r"(?P<trips>trips?|rides?|courses?|trajets?)|"
    r"(?P<payments>payments?|payers?|paid|collections?|receipts?|paiements?|"
    r"versements?|payeurs?|encaissements?|verse|paye))\b"
)
_NUMBERS = {
    **performance._NUMBERS,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
}
_COUNT = r"(?:[1-9][0-9]?|" + "|".join(_NUMBERS) + r")"
_RANK = re.compile(
    rf"\b(?:top[ -]*({_COUNT})|({_COUNT})[ -]+(?=top|highest|best|leading|meilleur|"
    r"premier|drivers? (?:by|with)|chauffeurs? (?:par|qui|avec|ayant)|plus gros))\b"
)
_DAILY = re.compile(
    r"\b(?:daily|day[ -]by[ -]day|(?:by|each|every|per) day|trends?|over time|"
    r"(?:par|chaque) jour|jour par jour|quotidien\w*|journalier\w*|tendances?|evolution)\b"
)
_CHART = re.compile(r"\b(?:plots?|charts?|graphs?|graphiques?|courbes?|trace[rz]?)\b")
# These tables cover the entire fleet and all channels. A differently
# filtered investigation can still use the underlying ledger query tool.
_OTHER = re.compile(
    r"\b(?:only|among|excluding|except|without|active|former|weekends?|weekdays?|"
    r"economy|comfort|economique\w*|confort|categor\w*|subsets?|segments?|"
    r"debtors?|debt\w*|overdue|arrears|owe[sd]?|unpaid|held|blocked|paused|"
    r"debiteurs?|dettes?|impaye\w*|bloque\w*|suspendu\w*|"
    r"billable|chargeable|working days?|jours? (?:ouvres?|facturables?)|"
    r"bottom|worst|lowest|fewest|derniers chauffeurs|moins de|"
    r"wave|cash|office|wallet|unassigned|deposits?|rates?|average|median|per driver|"
    r"(?:with|in) (?:arrears|debt|unpaid|overdue|outstanding)|drivers? who (?:owe|paid)|"
    r"profits?|net (?:earners?|earnings?|revenue|fares?)|gross payments?|"
    r"per (?:recorded|observed) day|per trip|per ride|by (?:source|vehicle)|"
    r"uniquement|parmi|sauf|hors|sans|actifs?|anciens?|especes|bureau|tarifs?|"
    r"en retard|avec des impayes|qui doivent|"
    r"moyenn\w*|median\w*|benefices?|(?:revenus|recettes) net\w*|par (?:course|vehicule|source)|"
    r"lbp[ -]?\d+|d\d+|v[ -]?\d+|outside scope)\b"
)


def _normalize(question):
    text = unicodedata.normalize("NFKD", question.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^\S\n]+", " ", text)


def _requests(text):
    # An additional chart can describe a different measure from a ranking.
    # Keep ordinary lists of measures together under their shared heading.
    clauses = re.split(
        r"[;?!\n]|(?:[,.]|\band\b|\bet\b|\bplus\b)\s+(?=(?:also |then |a |the |un |les? )?"
        r"(?:top|plot|chart|graph|show|list|daily|trend|trace|affiche|donne|courbe|evolution|"
        r"who|when|where|what|which|how|why|did |do |qui |quand|combien|comment|pourquoi))",
        text,
    )
    requests = {}
    for clause in clauses:
        ranks = _RANK.findall(clause)
        daily = _DAILY.search(clause)
        if len(ranks) > 1 or (ranks and daily):
            return {}  # e.g. rankings per day or by average daily fares
        if ranks:
            word = ranks[0][0] or ranks[0][1]
            count = int(word) if word.isdecimal() else _NUMBERS[word]
            # A largest transaction, a day or a vehicle is not a driver.
            if count > 20 or not re.search(
                rf"\b(?:drivers?|earners?|payers?|chauffeurs?|payeurs?|{_COUNT} (?:by|par))\b",
                clause,
            ):
                return {}
            # "Top earners with their trips" asks about the same drivers.
            # Never make a separate trip leaderboard mandatory in that case.
            primary = re.split(
                r"\b(?:their|they|for each|leurs?|pour chacun|ils|elles)\b"
                r"|(?<=earners) with |(?<=payers) with ",
                clause,
                maxsplit=1,
            )[0]
            if _MEASURE.search(primary):
                clause = primary
        elif daily or _CHART.search(clause):
            if not _CHART.search(clause) and re.search(
                r"\b(?:record|highest|largest|maximum|lowest|minimum|most|least|"
                r"meilleur\w*|plus (?:de|gros|grand|eleve\w*))\b",
                clause,
            ):
                continue  # A peak may need a single driver rather than a daily total.
            count = None
        else:
            continue
        for match in _MEASURE.finditer(clause):
            key = ("rank" if count else "daily") + match.lastgroup
            if key in requests and requests[key] != count:
                return {}
            requests[key] = count
    return requests


def _days(payload, start, end):
    facts = payload["close"]
    if (
        payload["scope"] != "fleet"
        or "fleet" not in facts
        or any(
            facts.get(k)
            for k in (
                "focus",
                "focusVehicles",
                "focusReceipts",
                "ambiguousNames",
                "suggestedNames",
                "scenario",
            )
        )
        or not isinstance(start, str)
        or not isinstance(end, str)
        or start not in facts["collectionsByDay"]
        or end not in facts["collectionsByDay"]
    ):
        return None
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    length = (last - first).days + 1
    if not 1 <= length <= 31:
        return None
    days = [(first + timedelta(days=i)).isoformat() for i in range(length)]
    return days if all(d in facts["collectionsByDay"] for d in days) else None


class _Table:
    def __init__(self, facts, days, metric, fr):
        self.facts, self.days, self.fr = facts, days, fr
        self.posted = metric == "payments"
        self.source, self.aggregate, en, french = _METRICS[metric]
        self.title = self.say(en, french)
        self.unit = self.say("trips", "courses") if metric == "trips" else "FCFA"
        self.rows, self.lines, self.chart = [], [], []
        self.totals = {}

    def say(self, en, fr):
        return fr if self.fr else en

    def header(self, ranking):
        first, last = self.days[0], self.days[-1]
        period = field("day-" + first, "day")
        if first != last:
            period += " – " + field("day-" + last, "day")
        self.title += (
            self.say(" by driver", " par chauffeur")
            if ranking
            else self.say(" by day", " par jour")
        )
        self.lines.append(self.title + " · " + period)
        through = self.facts["chargesThrough"]
        chart_end = last if self.posted else min(last, through)
        self.title += " · " + first + (" – " + chart_end if first != chart_end else "")
        if self.posted:
            self.lines.append(
                self.say(
                    "Assigned payments less refunds by posting date, all sources.",
                    "Versements affectés moins remboursements par date d’encaissement, toutes sources.",
                )
            )
            if last > through:
                self.title += self.say(" (partial)", " (partiel)")
                self.lines.append(
                    self.say("Partial cutoff day.", "Journée de clôture partielle.")
                )
        else:
            self.lines.append(
                self.say(
                    "Recorded service days only.",
                    "Jours de service renseignés uniquement.",
                )
            )
            if last > through:
                self.lines.append(
                    self.say("Yango records run through ", "Relevés Yango arrêtés au ")
                    + field("view-overview", "chargesThrough")
                    + "."
                )

    def drivers(self):
        first, last = self.days[0], self.days[-1]
        if self.posted:
            groups = defaultdict(list)
            for p in self.facts["receipts"]:
                if p["code"] and dated._assigned(p) and first <= p["at"][:10] <= last:
                    groups[p["code"]].append(p)
            for code, group in groups.items():
                yield code, group, {}
        else:
            for account in self.facts["accounts"]:
                assigned = [r for r in account["charges"] if first <= r["day"] <= last]
                records = [r for r in assigned if r.get("trips") is not None]
                yield (
                    account["code"],
                    records,
                    {"assignedDays": len(assigned), "observedDays": len(records)},
                )

    def rank(self, count):
        self.header(True)
        ranked, incomplete = [], False
        for code, records, coverage in self.drivers():
            if coverage and coverage["assignedDays"] > len(records):
                incomplete = True
            if records:
                value = sum(row[self.source] for row in records)
                ranked.append((value, code, records, coverage))
        if not ranked:
            self.lines.append(
                self.say(
                    "No assigned payments or refunds.",
                    "Aucun versement ni remboursement affecté.",
                )
                if self.posted
                else self.say("No Yango records.", "Aucun relevé Yango.")
            )
            return True
        ranked.sort(key=lambda item: (-item[0], item[1]))
        floor = ranked[min(count, len(ranked)) - 1][0]
        if incomplete:
            self.lines.append(
                self.say(
                    "Partial fleet coverage.", "Données partielles pour la flotte."
                )
            )
        if len(ranked) > count and ranked[count][0] == floor:
            self.lines.append(
                self.say("Includes ties at the cutoff.", "Ex æquo inclus.")
            )
        if len(ranked) < count:
            self.lines.append(
                self.say(
                    "All drivers with records shown.",
                    "Tous les chauffeurs renseignés sont affichés.",
                )
            )
        for value, code, records, coverage in ranked:
            if value < floor:
                break
            if len(self.rows) == 20 or len(records) > 500:
                return False
            self.totals[code] = dated._sum(records, self.source)
            line = f"- {code} [{code}] · {self.totals[code]} {self.unit}"
            if coverage:
                if coverage["assignedDays"] > len(records):
                    line += (
                        self.say(" · Missing days", " · Jours manquants")
                        + f" [trips-{code}]"
                    )
                line += performance._plate({"code": code}, self.facts, self.fr)
            self.lines.append(line)
            self.rows.append({"code": code, self.aggregate: value, **coverage})
            self.chart.append({"label": code, "value": value, "ref": code})
        return True

    def daily(self):
        self.header(False)
        for day in self.days:
            ref = "day-" + day
            line = "- " + field(ref, "day") + " · "
            coverage = {}
            if self.posted:
                value = self.facts["collectionsByDay"][day]["netReceived"]
            else:
                row = self.facts["chargesByDay"].get(day, {})
                coverage = {k: row.get(k, 0) for k in ("observedDays", "assignedDays")}
                value = row[self.aggregate] if coverage["observedDays"] else None
            self.rows.append({"day": day, self.aggregate: value, **coverage})
            if value is None:
                self.lines.append(
                    line + self.say("No Yango records", "Aucun relevé Yango")
                )
                continue
            line += field(ref, self.aggregate) + " " + self.unit
            if coverage and coverage["observedDays"] < coverage["assignedDays"]:
                line += self.say(" · Partial coverage", " · Données partielles")
            self.lines.append(line)
            self.chart.append({"label": day, "value": value, "ref": ref})


def _coverage(facts, day, fr):
    """Activity is unknown on unobserved assignments, even on a free day."""
    row = facts["chargesByDay"].get(day)
    if not row:
        return None
    ref = "day-" + day
    observed, assigned = row["observedDays"], row["assignedDays"]
    data = {"day": day, "observedDays": observed, "assignedDays": assigned}
    lines = [field(ref, "day")]
    if observed:
        data.update(trips=row["trips"], grossFares=row["grossFares"])
        lines.extend(
            [
                field(ref, "trips") + (" courses" if fr else " trips"),
                field(ref, "grossFares")
                + (" FCFA de recettes brutes" if fr else " FCFA gross fares"),
            ]
        )
    else:
        lines.append("Aucun relevé Yango" if fr else "No Yango records")
    observed_count = field(ref, "observedDays")
    assigned_count = field(ref, "assignedDays")
    coverage = (
        f"Affectations avec relevé Yango · {observed_count} sur {assigned_count}."
        if fr
        else f"Yango records for {observed_count} of {assigned_count} assigned driver-days."
    )
    if observed < assigned:
        coverage += (
            " Activité inconnue pour les autres."
            if fr
            else " Activity on the other assignments is unknown."
        )
    return data, " · ".join(lines) + "\n" + coverage


def _day_peaks(facts, days, fr, metrics=("grossFares", "netReceived")):
    """Compare all tied daily maxima on the two different accounting clocks."""
    activity = facts["chargesByDay"]
    posted = facts["collectionsByDay"]
    observed = [d for d in days if activity.get(d, {}).get("observedDays")]
    if not observed:
        return None
    period = field("day-" + days[0], "day") + " – " + field("day-" + days[-1], "day")
    data, lines = {}, [period]
    for source, dates, key, label in (
        (
            activity,
            observed,
            "grossFares",
            "Pic des recettes brutes Yango par date de service"
            if fr
            else "Highest gross Yango fares by service date",
        ),
        (
            activity,
            observed,
            "trips",
            "Pic des courses par date de service"
            if fr
            else "Most trips by service date",
        ),
        (
            posted,
            days,
            "netReceived",
            "Pic des versements nets par date d’encaissement"
            if fr
            else "Highest net payments by posting date",
        ),
    ):
        if key not in metrics:
            continue
        best = max(source[d][key] for d in dates)
        winners = [d for d in dates if source[d][key] == best]
        data[key] = [{"day": d, key: best} for d in winners]
        lines.append(label)
        for d in winners:
            ref = "day-" + d
            unit = (" courses" if fr else " trips") if key == "trips" else " FCFA"
            lines.append("- " + field(ref, "day") + " · " + field(ref, key) + unit)
    if any(
        d not in activity or activity[d]["observedDays"] < activity[d]["assignedDays"]
        for d in days
        if d <= facts["chargesThrough"]
    ):
        lines.append("Données Yango partielles." if fr else "Partial Yango coverage.")
    if days[-1] > facts["chargesThrough"]:
        lines.append("Journée de clôture partielle." if fr else "Partial cutoff day.")
    return data, "\n".join(lines)


def _day_report(text, days):
    """Prefer concise evidence over an unsolicited chart for a dated question."""
    if (
        _CHART.search(text)
        or _RANK.search(text)
        or re.search(
            r"\b(?:by driver|individual|par chauffeur|individuel\w*|series|trends?|tendances?)\b",
            text,
        )
    ):
        return None
    metrics = {m.lastgroup for m in _MEASURE.finditer(text)}
    if (
        len(days) == 1
        and metrics & {"trips", "fares"}
        and re.search(
            r"\b(?:driver[ -]days?|coverage|assignments?|observed|missing|"
            r"couverture|affectations?|renseign\w*|manquant\w*|jours?[ -]chauffeurs?)\b",
            text,
        )
    ):
        return "coverage"
    if (
        len(days) > 1
        and metrics == {"fares", "payments"}
        # A largest individual transfer or earner does not identify a
        # maximum fleet total by posting date.
        and not re.search(
            r"\b(?:drivers?|earners?|payers?|chauffeurs?|payeurs?|payment|receipt|"
            r"versement|paiement|transactions?|transfers?|transferts?)\b",
            text,
        )
        and re.search(r"\b(?:fleet|combined|flotte|cumul\w*)\b", text)
        and re.search(r"\b(?:days?|daily|jours?|journees?|quotidien\w*)\b", text)
        and re.search(
            r"\b(?:highest|biggest|peak\w*|largest|maximum\w*|pics?|plus (?:haut|eleve)\w*)\b",
            text,
        )
    ):
        return "daypeaks"
    return None


def build(payload, start, end):
    """Return complete report candidates with corresponding coded chart data."""
    days = _days(payload, start, end)
    text = _normalize(payload["question"])
    if not days or _OTHER.search(text):
        return None
    summary, reports, charts = {"from": start, "to": end}, {}, {}
    if name := _day_report(text, days):
        facts, fr = payload["close"], payload["language"] == "fr"
        result = (
            _coverage(facts, start, fr)
            if name == "coverage"
            else _day_peaks(facts, days, fr)
        )
        if not result:
            return None
        summary[name], reports[name] = result
        return summary, reports, charts
    for name, count in _requests(text).items():
        metric = name.removeprefix("rank").removeprefix("daily")
        table = _Table(payload["close"], days, metric, payload["language"] == "fr")
        if count:
            if not table.rank(count):
                return None
        else:
            table.daily()
        summary[name] = table.rows
        reports[name] = "\n".join(table.lines)
        if table.chart:
            if not table.posted and any(
                not (day := payload["close"]["chargesByDay"].get(d))
                or day["observedDays"] < day["assignedDays"]
                for d in days
                if d <= payload["close"]["chargesThrough"]
            ):
                table.title += table.say(" · Partial coverage", " · Données partielles")
            charts[name] = {
                "title": table.title,
                "unit": table.unit,
                "rows": table.chart,
            }
    # A ranking and a pair of daily series can be requested together.
    # Compare only the daily series, never the driver ranking.
    daily = [
        _METRICS[name.removeprefix("daily")][1]
        for name in charts
        if name.startswith("daily")
    ]
    if len(daily) == 2 and re.search(
        r"\b(?:peaks?|peaked|pics?|maxima|maximums?)\b", text
    ):
        peaks = _day_peaks(payload["close"], days, payload["language"] == "fr", daily)
        if peaks:
            summary["daypeaks"], reports["daypeaks"] = peaks
    if not reports or sum(map(len, reports.values())) > 24000:
        return None
    return summary, reports, charts


def compare(payload):
    """Offer like-for-like changes for two distinct, explicitly bounded ranges."""
    from . import periods

    text = periods._clean(payload["question"])
    if _OTHER.search(text) or re.search(
        r"\b(?:before|after|since|excluding|prior to|until|avant|apres|depuis|"
        r"exclus\w*|per driver|top|rank\w*|classe\w*)\b",
        text,
    ):
        return None
    spans = list(dated._POINT.finditer(text))
    if len(spans) != 4:
        return None
    if not re.fullmatch(
        r"\s*(?:with|and|to|versus|vs\.?|against|et|avec|a|,|/)(?:\s+(?:le|du|the))?\s*",
        text[spans[1].end() : spans[2].start()],
    ):
        return None
    rest = text[: spans[0].start()] + " " + text[spans[-1].end() :]
    if periods.restricted(
        re.sub(r"\b(?:each week|each month|chaque semaine|chaque mois)\b", "", rest)
    ):
        return None
    ranges = []
    for a, b in (spans[:2], spans[2:]):
        bounds = dated.window(dict(payload, question=text[a.start() : b.end()]))
        if not bounds or not (days := _days(payload, *bounds)):
            return None
        ranges.append(days)
    if set(ranges[0]).intersection(ranges[1]):
        return None
    facts = payload["close"]
    fr = payload["language"] == "fr"
    reports, summary = {}, {}
    for metric in dict.fromkeys(m.lastgroup for m in _MEASURE.finditer(text)):
        _, field_name, en, french = _METRICS[metric]
        unit = ("courses" if fr else "trips") if metric == "trips" else "FCFA"
        posted = metric == "payments"
        data = facts["collectionsByDay"] if posted else facts["chargesByDay"]
        lines = [french if fr else en]
        if posted:
            lines.append(
                "Versements affectés moins remboursements, par date de versement."
                if fr
                else "Assigned payments less refunds by posting date."
            )
        keys, values = [], []
        partial = False
        for days in ranges:
            if any(
                day not in data or (not posted and not data[day]["observedDays"])
                for day in days
            ):
                break  # Do not convert a missing observation to zero.
            partial |= not posted and any(
                data[day]["observedDays"] < data[day]["assignedDays"] for day in days
            )
            first, last = days[0], days[-1]
            label = field("day-" + first, "day") + " – " + field("day-" + last, "day")
            fields = ",".join("day-" + day + "." + field_name for day in days)
            keys.append(fields)
            amount = sum(data[day][field_name] for day in days)
            values.append({"from": first, "to": last, field_name: amount})
            total = "{{" + ("sum:" if len(days) > 1 else "") + fields + "}}"
            lines.append(f"- {label} · {total} {unit}")
        if len(keys) != 2:
            continue
        delta = values[1][field_name] - values[0][field_name]
        label = (
            ("Hausse" if fr else "Increase")
            if delta >= 0
            else ("Baisse" if fr else "Decrease")
        )
        if not delta:
            label = "Aucune variation" if fr else "No change"
        lines.append(label + " · {{change:" + "|".join(keys) + "}} " + unit)
        if partial:
            lines.append(
                "Données partielles."
                if fr
                else "Partial coverage. Recorded service days only."
            )
        if posted and any(days[-1] > facts["chargesThrough"] for days in ranges):
            lines.append(
                "Journée de clôture partielle." if fr else "Partial cutoff day."
            )
        key = "compare" + metric
        reports[key] = "\n".join(lines)
        summary[key] = {"periods": values, "signedChange": delta}
    return (summary, reports) if reports else None


_PLACE = re.compile(r"\b(?:runner[ -]up|second|third|deuxieme|troisieme)\b")
# Follow-ups with a different subject, metric or unclear antecedent must
# stay with the general reader. A shared period alone is not a ranking.
_RANK_WORDS = re.compile(
    r"\b(?:and|who|what|about|which|the|a|driver|was|is|came|comes|finished|"
    r"ranked|ranks|in|place|position|give|show|me|their|his|her|total|gross|"
    r"keep|for|during|over|by|with|best|"
    r"et|qui|quel|quelle|le|la|chauffeur|est|a|fini|arrive|arrivee|en|"
    r"position|donne|montre|moi|son|sa|ses|leur|leurs|brut\w*|garde|"
    r"pour|sur|pendant|avec|par)\b"
)


def previous_ranking(payload):
    """Recompute the earlier question's interval, never the earlier answer's figures.

    Offer a short leaderboard only for one clear measure and one explicit
    window. The general reader remains available for further questions.
    """
    from . import periods

    if not payload.get("history"):
        return None
    current = _normalize(payload["question"])
    if len(_PLACE.findall(current)) != 1:
        return None
    previous = _normalize(payload["history"][-1]["question"])
    if _OTHER.search(previous) or _OTHER.search(current) or _DAILY.search(previous):
        return None
    if not re.search(
        r"\b(?:who|drivers?|earners?|payers?|qui|chauffeurs?|payeurs?)\b", previous
    ) or re.search(
        r"\b(?:most recent\w*|recently|single|one day|in a day|which day|what day|"
        r"quel jour|quelle journee|en une journee|le plus recemment|"
        r"outside scope|ambiguous|receipt\d+|cash\d+)\b",
        previous,
    ):
        return None
    if not re.search(
        r"\b(?:most|highest|top|best|leading|plus de|le plus|meilleur\w*|premier\w*)\b",
        previous,
    ):
        return None
    # With history present, resolve() requires an explicit interval. Reject
    # conflicting dates or a new metric, even if the follow-up says 'same'.
    rest = re.sub(r"\b(?:same week|meme semaine)\b", "", current)
    if re.search(
        r"\b(?:second|third|deuxieme|troisieme) (?:payment|receipt|paiement|versement|trip|course)\b",
        current,
    ):
        return None
    tail = re.sub(r"\b(?:same (?:period|window|dates)|meme periode)\b", "", rest)
    words = _RANK_WORDS.sub("", _MEASURE.sub("", _PLACE.sub("", tail)))
    if periods.restricted(rest) or re.search(r"\w", words):
        return None
    metrics = {m.lastgroup for m in _MEASURE.finditer(previous)}
    if len(metrics) != 1 or {m.lastgroup for m in _MEASURE.finditer(current)} - metrics:
        return None
    bounds = periods.resolve(dict(payload, question=previous))
    if not bounds or not (days := _days(payload, *bounds)):
        return None
    metric = metrics.pop()
    if metric != "fares" and re.search(r"\b(?:gross|brut\w*)\b", current):
        return None
    if rest != current and (
        len(days) > 7 or date.fromisoformat(days[0]).weekday() != 0
    ):
        return None
    table = _Table(payload["close"], days, metric, payload["language"] == "fr")
    if not table.rank(3) or not table.rows:
        return None
    report = "\n".join(table.lines)
    if len(report) > 8000:
        return None
    place = 3 if re.search(r"\b(?:third|troisieme)\b", current) else 2
    analysis = {
        "from": days[0],
        "to": days[-1],
        "measure": table.aggregate,
        "position": place,
        "leaders": table.rows,
    }
    if len(table.rows) >= place:
        row = table.rows[place - 1]
        score = row[table.aggregate]
        if sum(r[table.aggregate] == score for r in table.rows) == 1:
            # Reuse the exact operands of the report, including refunds and
            # days with observed zeroes. Never assign one code to a tie.
            analysis["positionTotal"] = {
                "code": row["code"],
                "unit": table.unit,
                "binding": table.totals[row["code"]],
            }
    return analysis, {"previousleaders": report}
