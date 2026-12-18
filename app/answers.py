"""Reusable, read-only answers from a single coded close.

The same templates serve exact local questions and optional parts of an online
answer. A model may choose a paragraph or a bounded ledger operation. Only
the current snapshot supplies figures, record destinations and calculation inputs.
"""

import re

from . import citations
from .provenance import after_departure, wave_deposits


def field(ref, key):
    return "{{" + ref + "." + key + "}}"


def money(ref, key):
    return field(ref, key) + " FCFA"


def projection(plan, fr):
    code = plan["code"]
    amount = money(code, "scenario.amount")
    if plan["credit"]:
        credit = money(code, "scenario.credit")
        lead = (
            f"Avec un versement de {amount}, {code} aurait un avoir de {credit}."
            if fr
            else f"If {code} paid {amount}, the account would have {credit} in credit."
        )
    else:
        due = money(code, "scenario.due")
        lead = (
            f"Si {code} versait {amount}, il resterait {due} à payer."
            if fr
            else f"If {code} paid {amount}, the balance due would be {due}."
        )
    rows = []
    for entry in plan["allocations"]:
        ref = entry["ref"]
        day = field(ref, "day")
        if ref.endswith("-opening"):
            day = ("Report" if fr else "Opening debt") + f" [{ref}]"
        line = f"- {day} · " + money(ref, "scenario.applied")
        if entry["unpaid"]:
            left = money(ref, "scenario.unpaid")
            line += f" · reste {left}" if fr else f" · {left} left on this item"
        rows.append(line)
    if not rows:
        return lead
    subtitle = (
        "Affectation prévue, du plus ancien au plus récent"
        if fr
        else "Where the payment would go, oldest first"
    )
    return lead + "\n\n" + subtitle + "\n" + "\n".join(rows)


def partial(account, fr):
    """Link every funder, even if the original receipt funded several days."""
    parts = []
    for charge in account["charges"]:
        if not 0 < charge["covered"] < charge["due"]:
            continue
        ref = charge["ref"]
        day = field(ref, "day")
        if charge["day"] == "opening":
            day = ("Report" if fr else "Opening debt") + f" [{ref}]"
        covered, unpaid = money(ref, "covered"), money(ref, "unpaid")
        row = (
            f"{day} · {covered} couverts, {unpaid} encore dus."
            if fr
            else f"{day} · {covered} covered, {unpaid} still due."
        )
        for receipt, _ in charge["funded"]:
            if receipt == "opening":
                source = "Avoir initial" if fr else "Opening credit"
            else:
                source = ("Reçu du " if fr else "Receipt dated ") + field(receipt, "at")
            if len(charge["funded"]) == 1:
                row += " " + source + "."
            else:
                row += "\n" + source + " · " + money(ref, "funded." + receipt)
        parts.append(row)
    return "\n\n".join(parts)


def split(facts, fr):
    if fr:
        lead = (
            "Sur {{view-overview.owed}} FCFA d’impayés, les relances sont possibles pour "
            "{{view-ready.readyAmount}} FCFA. Elles sont suspendues ou reportées pour "
            "{{view-overview.notReadyAmount}} FCFA."
        )
    else:
        lead = (
            "Of {{view-overview.owed}} FCFA overdue, {{view-ready.readyAmount}} FCFA "
            "is eligible for reminders. The remaining {{view-overview.notReadyAmount}} "
            "FCFA is on hold or deferred."
        )
    reasons = {q["ref"]: q["reason"] for q in facts["reviews"]}
    labels = {
        "claim": "Versement à vérifier" if fr else "Verify reported payment",
        "disputed": "Panne contestée" if fr else "Disputed breakdown",
        "wallet": "Écart Wave" if fr else "Wallet discrepancy",
    }
    rows = []
    for row in facts["reminders"]["blocked"]:
        code = row["code"]
        steps = []
        if row.get("deferUntil"):
            date = field("followUp-" + code, "date")
            steps.append(
                ("Aucun contact avant le " if fr else "No contact before ") + date
            )
        for ref in row["holdCases"]:
            reason = labels.get(reasons[ref], "À vérifier" if fr else "Review required")
            steps.append(reason + f" [{ref}]")
        rows.append(" · ".join([f"- {code}", money(code, "balance"), *steps]))
    return lead + ("\n\n" + "\n".join(rows) if rows else "")


def wallet(facts, fr):
    """Offer this reconciliation only if both equations actually tie."""
    w, wave = facts["wallet"], facts["bySource"].get("Wave")
    if (
        not wave
        or not w["count"]
        or w["gaps"]
        or w["opening"] + w["net"] != w["closing"]
    ):
        return None
    gross = sum(
        wave[k] for k in ("netReceived", "deposits", "unresolvedIncoming", "other")
    )
    if (
        wave["fees"] != w["fees"]
        or gross - wave["unresolvedRefunds"] - w["fees"] != w["net"]
    ):
        return None
    if fr:
        result = (
            "Solde Wave de {{view-data.closing}} FCFA à la clôture. "
            "Solde initial estimé à {{view-data.opening}} FCFA, variation nette de "
            "{{view-data.net}} FCFA après déduction de {{view-data.fees}} FCFA de frais.\n\n"
            "Les versements Wave nets affectés aux chauffeurs s’élèvent à "
            "{{view-wave.netReceived}} FCFA. Écart entre la variation et les versements "
            "nets de {{diff:view-data.net,view-wave.netReceived}} FCFA."
        )
    else:
        result = (
            "Wave closed at {{view-data.closing}} FCFA. The inferred opening balance was "
            "{{view-data.opening}} FCFA. The net movement of {{view-data.net}} FCFA "
            "already includes the deduction of {{view-data.fees}} FCFA in fees.\n\n"
            "Drivers received credit for {{view-wave.netReceived}} FCFA in net Wave "
            "payments. Wallet movement minus those payments comes to "
            "{{diff:view-data.net,view-wave.netReceived}} FCFA."
        )
    rows = []
    for key, label, french in (
        ("deposits", "Deposits", "Cautions"),
        ("unresolvedIncoming", "Unassigned receipts", "Encaissements non affectés"),
        (
            "unresolvedRefunds",
            "Less unmatched refunds",
            "Moins les remboursements non affectés",
        ),
        ("other", "Other movements, net", "Autres mouvements nets"),
        ("fees", "Less fees", "Moins les frais"),
    ):
        if wave[key]:
            rows.append(
                "- " + (french if fr else label) + " · " + money("view-wave", key)
            )
    if rows:
        result += (
            "\n\n"
            + ("Détail de l’écart" if fr else "Breakdown of the difference")
            + "\n"
            + "\n".join(rows)
        )
    return result


def after_exit(facts, account, fr):
    code, end = account["code"], account["ended"]
    posted = after_departure((r for r in facts["receipts"] if r["code"] == code), end)
    rows = []
    for p in sorted(posted, key=lambda r: r["at"]):
        date, amount = field(p["ref"], "at"), money(p["ref"], "amount")
        label = (
            ("Remboursement" if fr else "Refund")
            if p["kind"] == "refund"
            else ("Versement" if fr else "Payment")
        )
        rows.append(f"- {date} · {label} · {amount}")
    last = field(code, "ended")
    lead = (
        f"Dernier jour de travail de {code} · {last}"
        if fr
        else f"Last working day for {code} · {last}"
    )
    if not rows:
        rows.append(
            (
                "Aucun versement ni remboursement affecté après cette date."
                if fr
                else "No payment or refund was assigned after that date."
            )
            + f" [history-{code}]"
        )
    elif len(rows) > 1:
        keys = ",".join(p["ref"] + ".amount" for p in posted)
        label = "Total net après le départ" if fr else "Net after departure"
        rows.append(label + " · {{sum:" + keys + "}} FCFA")
    return lead + "\n" + "\n".join(rows)


def standings(payload):
    """Reconcile a complete fleet split by balance sign from one snapshot."""
    from . import periods

    facts, q = payload["close"], payload["question"].casefold()
    if (
        payload["scope"] != "fleet"
        or payload.get("history")
        or facts["focus"]
        or facts["focusVehicles"]
        or facts["focusReceipts"]
        or facts["ambiguousNames"]
        or "scenario" in facts
        or not re.search(r"\b(?:how many|count|number|combien|nombre)\b", q)
        or not re.search(
            r"\b(?:debt|owe|overdue|dette|débiteurs?|endettés?|impayés?)\b", q
        )
        or not re.search(r"\b(?:settled|zero|paid up|soldés?|zéro|à jour)\b", q)
        or not re.search(r"\b(?:credit|crédit|créditeurs?|avoir|avoirs)\b", q)
        or _SUBSET.search(q)
        or periods.restricted(q)
        or re.search(
            r"\d|\b(?:active|inactive|only|former|if|where|whose|including only|"
            r"actifs?|anciens?|uniquement|si|dont|avec|ayant)\b",
            q,
        )
    ):
        return None
    fr = payload["language"] == "fr"
    lines = [
        ("Comptes débiteurs" if fr else "Accounts in debt")
        + " · {{view-overdue.overdue}} · {{view-overdue.owed}} FCFA",
        ("Comptes soldés" if fr else "Settled accounts")
        + " · {{view-settled.settled}}",
        ("Comptes créditeurs" if fr else "Accounts in credit")
        + " · {{view-credit.inCredit}} · {{view-credit.credit}} FCFA",
        ("Solde net" if fr else "Net balance") + " · {{view-overview.netBalance}} FCFA",
    ]
    if re.search(r"\b(?:who|identify|holders?|which|qui|identifier|quels?)\b", q):
        holders = [a["code"] for a in facts["accounts"] if a["balance"] < 0]
        if holders and len(holders) <= 20:
            lines[2] += " · " + ", ".join(f"{code} [{code}]" for code in holders)
    return "\n".join(lines)


def _words(text):
    return frozenset(re.findall(r"\w+", text.casefold()))


# Any additional topic (date, status, other payment source, comparison)
# leaves the question with the general analyst.
_DEPOSIT_WORDS = _words(
    """
which who what list show me tell please drivers accounts has have had are there
deposits deposit security wave in on the records statement count number how many
separate transfers transfer for of each driver totals total their amounts amount
and give by per do does those these they pay reduce cover affect daily charges
rent receipts link include to
qui quel quels quelles chauffeurs comptes ont des les la le un une de du dans
au aux sur relevé registre cautions caution dépôts dépôt garantie compte compter
combien nombre chauffeur virements versements distincts séparés pour chaque chacun par
donne donner et montant montants totaux ces réduisent elles ils couvrent
paient charges journalières loyers reçus liens
"""
)


def deposit_breakdown(payload):
    """Recognize a complete Wave deposit list with per-account counts."""
    facts = payload["close"]
    words = _words(payload["question"])
    if (
        "wave" not in words
        or not words.intersection(
            {"deposits", "deposit", "cautions", "caution", "dépôts", "dépôt"}
        )
        or not words.intersection(
            {"count", "many", "number", "combien", "nombre", "compte", "compter"}
        )
        or not words.intersection({"each", "per", "by", "chacun", "chaque", "par"})
        or words - _DEPOSIT_WORDS
        or payload.get("history")
        or any(
            facts.get(k)
            for k in (
                "focus",
                "focusVehicles",
                "focusReceipts",
                "ambiguousNames",
                "suggestedNames",
                "scenario",
                "whatsapp",
                "sourceText",
            )
        )
    ):
        return None
    fr = payload["language"] == "fr"
    rows = []
    for code, receipts in sorted(wave_deposits(facts["receipts"]).items()):
        history = "history-" + code
        label = "virement" if fr else "transfer"
        if len(receipts) > 1:
            label += "s"
        links = " ".join(f"[{r['ref']}]" for r in receipts)
        rows.append(
            f"- {code} · {field(history, 'waveDepositCount')} {label} · "
            f"{money(history, 'waveDepositAmount')} {links}"
        )
    if not rows:
        return None
    return "\n".join(rows)


def available(payload):
    """Offer relevant shortcuts, without filtering any underlying records."""
    facts, fr = payload["close"], payload["language"] == "fr"
    q = payload["question"].casefold()
    reports = {}
    if plan := facts.get("scenario"):
        reports["projection"] = projection(plan, fr)
    if len(facts["focus"]) == 1 and not facts["ambiguousNames"]:
        account = next(a for a in facts["accounts"] if a["code"] == facts["focus"][0])
        if account["ended"] and re.search(
            r"\b(?:left|leaving|exit|depart|départ|parti\b|quitt|last working day|dernier jour de travail)",
            q,
        ):
            reports["later"] = after_exit(facts, account, fr)
        if account.get("partlyFunded") and re.search(
            r"partial|partiel|partie|couvert|covered|unpaid", q
        ):
            reports["partial"] = partial(account, fr)
    if "fleet" in facts:
        if breakdown := deposit_breakdown(payload):
            reports["wavedeposits"] = breakdown
        if split_by_sign := standings(payload):
            reports["standings"] = split_by_sign
        if re.search(r"wallet|portefeuille|rapproche|réconcil", q):
            reports["wallet"] = wallet(facts, fr)
        if (
            not facts["focus"]
            and re.search(r"remind|relanc|bloqu|blocked", q)
            and not re.search(r"\b(?:autres?|others?)\b", q)
        ):
            reports["reminders"] = split(facts, fr)
    # These are conveniences, never a reason to crowd out the original data.
    return {k: v for k, v in reports.items() if v and len(v) <= 3000}


# One complete line selects a server-owned calculation. Ordinary field
# bindings, reports and prose still pass through the normal evidence checks.
_TOOL = re.compile(r"\{\{\s*(?:compare|rank|balance|partial)\b", re.IGNORECASE)
_CALL = re.compile(r"\{\{(compare|rank|balance|partial):([\w-]+)(?:,([\w-]+))?\}\}")
# A whole-close table cannot stand in for a subset. These are safeguards for
# explicit restrictions, not a classifier for deciding which question to ask.
_SUBSET = re.compile(
    r"\b(?:excluding|except|without|among|yesterday|(?:last|this) (?:week|month)|"
    r"since|active drivers|(?:active|overdue|debtors) only|what if|assuming|"
    r"hors|sauf|sans|parmi|hier|depuis|cette semaine|semaine dernière|"
    r"ce mois|mois dernier|chauffeurs actifs|et si)\b"
    r"|\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b",
    re.IGNORECASE,
)


def tools(template, payload):
    """Expand at most one ledger operation into ordinary, citable bindings."""
    if not _TOOL.search(template):
        return template
    from . import lookups, performance, periods

    lines = template.splitlines()
    selected = [i for i, line in enumerate(lines) if _TOOL.search(line)]
    if len(selected) != 1 or not (call := _CALL.fullmatch(lines[selected[0]].strip())):
        raise citations.Unverified("Use at most one ledger operation on its own line.")

    facts = payload["close"]
    if (
        payload["scope"] != "fleet"
        or "fleet" not in facts
        or facts["ambiguousNames"]
        or facts["focusVehicles"]
        or facts["focusReceipts"]
        or "scenario" in facts
        or _SUBSET.search(payload["question"])
        or periods.restricted(payload["question"])
    ):
        raise citations.Unverified(
            "Ledger operations cover the unfiltered fleet close. Use ordinary "
            "bindings for subsets or ask for clarification if ambiguous."
        )

    fr = payload["language"] == "fr"
    accounts = {a["code"]: a for a in facts["accounts"]}
    focus = set(facts["focus"])
    # An unknown explicit code is not silently replaced with a known one.
    mentioned = re.findall(r"\b(?:LBP-|D)[0-9]+\b", payload["question"], re.IGNORECASE)
    if any(code.upper() not in accounts for code in mentioned):
        raise citations.Unverified(
            "Ask for clarification about an unknown driver code."
        )
    name, first, second = call.groups()
    question = payload["question"].casefold()
    if (
        name in {"compare", "rank"}
        and re.search(
            r"\b(?:messag\w*|texts?|chats?|whatsapp|conversation\w*|inbox|[ée]crit\w*)\b",
            question,
        )
        and not re.search(
            r"\b(?:earners?|earnings?|fares?|trips?|yango|revenus?|recettes?|courses?)\b",
            question,
        )
    ):
        raise citations.Unverified(
            "A Yango comparison or ranking cannot answer a conversation question."
        )
    if name in {"balance", "partial"} and not re.search(
        r"\b(?:balance\w*|owes?|debt\w*|owing|due|unpaid|part(?:ly|ial\w*)|"
        r"covered|outstanding|solde\w*|doi[ts]|dettes?|impay\w*|couvert\w*|reste)\b",
        question,
    ):
        raise citations.Unverified(
            "Do not infer a balance request from a driver reference. "
            "Answer the requested topic or ask what they want to see."
        )
    result = None
    if name == "rank":
        if (
            not focus
            and first in {"grossFares", "grossPerDay", "trips"}
            and re.fullmatch(r"[1-9][0-9]?", second or "")
        ):
            spec = int(second), first
            requested = performance.ranking(performance.normalize(payload["question"]))
            if requested and requested != spec:
                raise citations.Unverified("Match the requested metric and count.")
            result = performance._rank(accounts.values(), spec, facts, fr)
    elif name == "compare":
        if (
            first != second
            and first in accounts
            and second in accounts
            and (not focus or focus == {first, second})
        ):
            result = performance._compare(
                [accounts[first], accounts[second]], facts, fr
            )
    elif not second and first in accounts and (not focus or first in focus):
        if name == "balance":
            result = lookups._explain(accounts[first], fr)
        else:
            result = partial(accounts[first], fr)
    if not result:
        raise citations.Unverified(
            "Use exact driver codes and available records. Compare two different "
            "drivers. Rank by grossFares, grossPerDay or trips, with a count from 1 to 99."
        )

    lines[selected[0]] = result
    expanded = "\n".join(lines)
    if len(expanded) > 12000:
        raise citations.Unverified("Shorten the answer or request fewer rows.")
    return expanded


def expand(template, reports):
    """Resolve supplied reports at sentence boundaries or as a dated day entry."""
    if "{{report." not in template and "[report." not in template:
        return template
    # The structured reply can place a report like a citation after a sentence.
    # Normalize layout only. Below, require a supplied key on its own line
    # before expanding and applying the ordinary field and citation checks.
    template = re.sub(r"\[report\.([a-z]+)\]", r"{{report.\1}}", template)
    template = re.sub(r"(?<=[.!?:])[ \t]+(?=\{\{report\.)", "\n", template)
    template = re.sub(r"(\{\{report\.[a-z]+\}\})\.(?=\s|$)", r"\1\n", template)
    # A model sometimes writes the complete calculation and then asks for
    # the same report. Never drop a distinct binding, citation or code.
    markers = re.compile(
        r"\{\{[^{}]+\}\}|\[[A-Za-z][A-Za-z0-9-]*\]|\b(?:LBP-|D|V-)\d+\b"
    )
    present = set(markers.findall(template))
    lines, used = [], set()
    for line in template.splitlines():
        if "{{report." in line:
            # A single day entry starts with a real service date, so it can
            # also complete a day label. Keep the prefix for normal checks.
            day_entry = reports.get("partial", "")
            if (
                day_entry.startswith("{{charge-")
                and "\n" not in day_entry
                and re.search(
                    r"\b(?:day|date|jour|journée)(?: is| was| est|,)? +\{\{report\.partial\}\}\s*$",
                    line,
                    re.IGNORECASE,
                )
                and line.count("{{report.") == 1
            ):
                if "partial" in used:
                    raise citations.Unverified("Use each supplied report only once.")
                used.add("partial")
                lines.append(line.replace("{{report.partial}}", day_entry))
                continue
            match = re.fullmatch(r"\{\{report\.([a-z]+)\}\}", line.strip())
            if not match or match[1] not in reports or match[1] in used:
                raise citations.Unverified(
                    "Use each supplied report once on its own line."
                )
            used.add(match[1])
            line = reports[match[1]]
            # The charge and its funding receipt are independently citable.
            # Split only our own fixed sentences, never the model's prose.
            separator = "\n\n"
            if match[1] == "partial":
                parts = re.split(r"(?<=\.) ", line)
                separator = " "
            elif match[1] == "later":
                parts = line.splitlines()
                separator = "\n"
            elif match[1] == "projection":
                parts = line.split(separator)
            else:
                parts = [line]
            keep = []
            for part in parts:
                required = set(markers.findall(part))
                if not required or not required <= present:
                    keep.append(part)
            if not keep:
                continue
            line = separator.join(keep)
        lines.append(line)
    return "\n".join(lines)


def contact_guidance(template, payload):
    """Supply a missing proof-only next step for a single focused claim."""
    facts = payload["close"]
    if len(facts["focus"]) != 1 or facts["ambiguousNames"] or not facts.get("whatsapp"):
        return template
    code = facts["focus"][0]
    account = next(a for a in facts["accounts"] if a["code"] == code)
    if account["contact"] != "evidenceOnly":
        return template
    claim = next(
        (
            m
            for m in facts["whatsapp"]
            if m.get("code") == code
            and m.get("reviewRef") in account["holdCases"]
            and m["kind"] == "claim"
        ),
        None,
    )
    if not claim or not re.search(
        r"remind|relanc|réclam|contact|demand|collect",
        payload["question"],
        re.IGNORECASE,
    ):
        return template
    if re.search(r"proof|evidence|justificatif|preuve", template, re.IGNORECASE):
        return template
    note = (
        "Demandez uniquement un justificatif, sans réclamer de paiement."
        if payload["language"] == "fr"
        else "Ask only for proof. Do not request payment."
    )
    return template + f"\n\n{note} [{claim['reviewRef']}]"
