"""Complete fleet extrema for an inclusive interval in one coded close.

Service dates determine Yango activity. Posting dates determine cash flows.
Only issue a report if all tied winners and all operands fit in the answer.
"""

import json
from collections import defaultdict

from .answers import field, money
from .performance import _plate


class _Incomplete(Exception):
    """Leave this calculation to the general ledger query path."""


def _total(rows, key="amount"):
    return sum(row[key] for row in rows)


def _binding(rows, key="amount", unit="FCFA"):
    if not 1 <= len(rows) <= 500:
        raise _Incomplete
    parts = [row["ref"] + "." + key for row in rows]
    op = "sum:" if len(parts) > 1 else ""
    return "{{" + op + ",".join(parts) + "}} " + unit


def _leaders(groups, key="amount"):
    totals = {code: _total(rows, key) for code, rows in groups.items()}
    best = max(totals.values(), default=None)
    return sorted(code for code, total in totals.items() if total == best)


class _Window:
    def __init__(self, payload, start, end):
        self.facts = payload["close"]
        self.fr = payload["language"] == "fr"
        self.period = field("day-" + start, "day")
        if end != start:
            self.period += " – " + field("day-" + end, "day")
        if end > self.facts["chargesThrough"]:
            self.period += self.say(
                " (partial cutoff day)", " (journée de clôture partielle)"
            )
        self.observed = defaultdict(list)
        self.posted = defaultdict(list)
        self.wave = []
        self.refunds = defaultdict(list)
        for account in self.facts["accounts"]:
            for charge in account["charges"]:
                if start <= charge["day"] <= end and charge.get("trips") is not None:
                    self.observed[account["code"]].append(charge)
        for p in self.facts["receipts"]:
            if (
                not p["code"]
                or p["unresolved"]
                or p["kind"] not in ("payment", "refund")
            ):
                continue
            if p.get("original"):
                self.refunds[p["original"]].append(p)
            if start <= p["at"][:10] <= end:
                self.posted[p["code"]].append(p)
                if p["source"] == "Wave" and p["kind"] == "payment":
                    self.wave.append(p)
        self.wave.sort(key=lambda p: p["at"])

    def say(self, en, fr):
        return fr if self.fr else en

    def reversals(self, rows):
        # Face values stay unchanged. A refund can fall outside this interval.
        reversed_rows = [p for p in rows if p["reversed"]]
        if not reversed_rows:
            return ""
        refunds = [r for p in reversed_rows for r in self.refunds[p["ref"]]]
        links = "".join(f" [{r['ref']}]" for r in refunds)
        return (
            self.say(" · Reversed by close ", " · Remboursé à la clôture ")
            + _binding(reversed_rows, "reversed")
            + links
        )

    def fares(self):
        title = self.say(
            "Highest total gross Yango fares, recorded days only",
            "Meilleur cumul de recettes brutes Yango, jours renseignés uniquement",
        )
        lines, evidence = [title + " · " + self.period], []
        for code in _leaders(self.observed, "gross"):
            days, posted = self.observed[code], self.posted[code]
            wave = [
                p for p in posted if p["source"] == "Wave" and p["kind"] == "payment"
            ]
            line = f"- {code} [{code}] · " + _binding(days, "gross")
            line += " · " + _binding(days, "trips", self.say("trips", "courses"))
            line += _plate({"code": code}, self.facts, self.fr)
            if wave:
                line += self.say("\nWave payments ", "\nVersements Wave ") + _binding(
                    wave
                )
            elif posted:
                line += (
                    self.say("\nNo Wave payment", "\nAucun versement Wave")
                    + f" [history-{code}]"
                )
            if len(posted) != len(wave):
                line += self.say(
                    " · Net across all sources ", " · Net toutes sources "
                ) + _binding(posted)
            elif posted:
                line += self.say(
                    " · Net for the period, all sources",
                    " · Net de la période, toutes sources",
                )
            else:
                line += (
                    self.say(
                        "\nNo assigned payment or refund",
                        "\nAucun versement ni remboursement affecté",
                    )
                    + f" [history-{code}]"
                )
            lines.append(line + self.reversals(wave))
            evidence.append(
                {
                    "code": code,
                    "grossFares": _total(days, "gross"),
                    "trips": _total(days, "trips"),
                    "observedDays": len(days),
                    "wavePayments": _total(wave),
                    "reversedByClose": _total(wave, "reversed"),
                    "netReceived": _total(posted),
                }
            )
        return evidence, "\n".join(lines)

    def largest(self):
        title = self.say(
            "Largest assigned Wave payment", "Plus gros versement Wave affecté"
        )
        lines, evidence = [title + " · " + self.period], []
        best = max((p["amount"] for p in self.wave), default=None)
        for p in reversed(self.wave):
            if p["amount"] != best:
                continue
            code, ref, day = p["code"], p["ref"], p["at"][:10]
            line = (
                f"- {code} [{code}] · "
                + field(ref, "at")
                + " · "
                + money(ref, "amount")
            )
            lines.append(line + self.reversals([p]))
            if sum(amount for _, amount in p["covers"]) != p["amount"] - p["reversed"]:
                raise _Incomplete
            info = {
                k: p[k] for k in ("ref", "code", "at", "amount", "reversed", "covers")
            }
            for i, (service, _) in enumerate(p["covers"]):
                if service == "opening":
                    label = (
                        self.say("Opening debt", "Report initial")
                        + f" [charge-{code}-opening]"
                    )
                elif service == "credit":
                    label = self.say("Credit", "Avoir")
                else:
                    label = field(f"charge-{code}-{service}", "day")
                lines.append(label + " · " + money(ref, f"covers.{i}.1"))
            activity = next((r for r in self.observed[code] if r["day"] == day), None)
            if activity:
                info["sameDay"] = {k: activity[k] for k in ("ref", "gross", "trips")}
                lines.append(
                    self.say(
                        "Gross Yango fares on the payment date ",
                        "Recettes brutes Yango le jour du versement ",
                    )
                    + money(activity["ref"], "gross")
                    + _plate({"code": code}, self.facts, self.fr)
                )
            elif day > self.facts["chargesThrough"]:
                info["sameDay"] = None
                lines.append(
                    self.say(
                        "No Yango record yet. Activity runs through ",
                        "Aucun relevé Yango à ce jour. Activité arrêtée au ",
                    )
                    + field(code, "chargesThrough")
                )
            else:
                info["sameDay"] = None
                lines.append(
                    self.say(
                        "No Yango record that day", "Aucun relevé Yango ce jour-là"
                    )
                    + f" [trips-{code}]"
                )
            evidence.append(info)
        return evidence, "\n".join(lines)

    def small(self):
        # The ledger compares against the applicable rate on the posting date,
        # including assignment changes and payments made after departure.
        rows = [p for p in self.wave if p.get("belowDayRate")]
        groups = defaultdict(list)
        for p in rows:
            groups[p["code"]].append(p)
        title = self.say(
            "Assigned Wave payments below the daily rate",
            "Versements Wave affectés inférieurs au tarif journalier",
        )
        lines = [title + " · " + self.period, _binding(rows) + self.reversals(rows)]
        leaders = []
        for code in _leaders(groups):
            label = self.say("Highest total", "Cumul le plus élevé")
            lines.append(f"- {label} · {code} [{code}] · " + _binding(groups[code]))
            leaders.append({"code": code, "amount": _total(groups[code])})
        result = {
            "amount": _total(rows),
            "leaders": leaders,
            "reversedByClose": _total(rows, "reversed"),
        }
        # Statement order can distinguish transactions at one timestamp.
        # A request ordered by posting time alone cannot break that tie.
        for key, label, stamp in (
            ("first", self.say("First", "Premier"), rows[0]["at"]),
            ("last", self.say("Last", "Dernier"), rows[-1]["at"]),
        ):
            tied = [row for row in rows if row["at"] == stamp]
            if len(tied) > 1:
                result[key + "Ties"] = [row["ref"] for row in tied]
                label += self.say(" (tied)", " (ex æquo)")
            else:
                result[key] = tied[0]["ref"]
            if key == "last" and stamp == rows[0]["at"]:
                continue
            for row in tied:
                ref = row["ref"]
                lines.append(
                    f"{label} · {row['code']} · "
                    + field(ref, "at")
                    + " · "
                    + money(ref, "amount")
                )
        return result, "\n".join(lines)


def extract(payload, start, end):
    """Return summary and verified-template pairs, or None for an unsuitable scope."""
    facts = payload["close"]
    if (
        payload["scope"] != "fleet"
        or "fleet" not in facts
        or any(
            facts.get(k)
            for k in (
                "focus",
                "focusReceipts",
                "focusVehicles",
                "ambiguousNames",
                "scenario",
            )
        )
        or not isinstance(start, str)
        or not isinstance(end, str)
        or start not in facts["collectionsByDay"]
        or end not in facts["collectionsByDay"]
        or start > end
    ):
        return None
    window = _Window(payload, start, end)
    evidence, reports = {"from": start, "to": end}, {}
    generators = {
        "fares": window.fares,
        "largest": window.largest,
        "small": window.small,
    }
    for name, build in generators.items():
        if name == "fares" and end > facts["chargesThrough"]:
            continue
        try:
            data, template = build()
        except _Incomplete:
            continue
        if data and len(template) <= 3000 and len(json.dumps(data)) <= 5000:
            evidence[name] = data
            reports[name] = template
    return (evidence, reports) if reports else None
