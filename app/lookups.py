"""Exact questions the close can answer without a model.

Use the same coded snapshot, field bindings and destinations as an investigation.
An unmatched word, extra condition or follow-up leaves the question with Luna.
"""

import re

from . import answers, briefing, performance

# @ stands for the one account resolved by briefing, never an arbitrary name.
_BALANCE = (
    r"how much does @ (?:still )?owe(?: us)?(?: right now)?",
    r"what(?: is|'s) @'s (?:current )?balance(?: today)?",
    r"(?:what(?: is|'s) the )?(?:current )?balance (?:for |of )?@(?: today)?",
    r"combien (?:nous )?doit (?:encore )?@",
    r"combien @ (?:nous )?doit(?:-il|-elle)?(?: encore)?",
    r"@ (?:nous )?doit (?:encore )?combien",
    r"(?:quel est le |c'est quoi le )?solde (?:actuel )?(?:de )?@(?: aujourd'hui)?",
)
_EXPLAIN = (
    r"(?:explain|break down|show me) @'s (?:current )?balance",
    r"(?:explain|break down) (?:the )?balance (?:for|of) @",
    r"why does @ (?:still )?owe (?:us |any )?money",
    r"(?:explique(?:-moi)?|détaille|comment expliquer) le solde (?:actuel )?de @",
    r"pourquoi @ (?:nous )?doit(?:-il|-elle)? (?:encore )?de l'argent",
)
_EXPLAIN_THIS = {
    "explain the balance",
    "explain this balance",
    "explain this driver's balance",
    "explique ce solde",
    "explique-moi ce solde",
    "comment expliquer ce solde",
}
_BLOCKED = (
    r"(?:who|which (?:accounts|drivers)) (?:is|are) (?:blocked|on hold)(?: for reminders)?(?: today)?(?: and why)?",
    r"quels (?:chauffeurs|comptes) sont (?:bloqués|en attente)(?: aujourd'hui)?(?: et pourquoi)?",
    r"quelles relances sont (?:suspendues|bloquées)(?: aujourd'hui)?(?: et pourquoi)?",
)
_WALLET = (
    r"(?:reconcile|explain) (?:the |our )?wave wallet(?: balance)?",
    r"wave wallet reconciliation",
    r"(?:explique(?:-moi)?|rapproche|réconcilie) le (?:solde du )?portefeuille wave",
    r"rapprochement (?:du portefeuille )?wave",
)
_THIS_ACCOUNT = {
    "balance",
    "what is the balance",
    "what's the balance",
    "what is this driver's balance",
    "how much does this driver owe",
    "solde",
    "quel est le solde",
    "quel est le solde de ce chauffeur",
    "combien doit ce chauffeur",
}
_TOTAL = {
    "how much do the drivers owe us",
    "how much do drivers owe us",
    "how much are we owed",
    "how much is overdue",
    "what is the total overdue",
    "what is the total driver debt",
    "what is the total debt",
    "total overdue",
    "quel est le total des impayés",
    "quel est le total en retard",
    "combien nous doivent les chauffeurs",
    "total des impayés",
    "total en retard",
}
_DEBTORS = (
    r"who owes us(?: money)?(?: today)?(?:,? and how much)?",
    r"qui nous doit (?:de l'argent|combien)(?: aujourd'hui)?(?:,? et combien)?",
)
_REMINDERS = (
    r"who can (?:i|we) (?:contact|remind|send reminders to)(?: today)?",
    r"qui (?:puis-je |peut-on |est-ce que je peux )?relancer(?: aujourd'hui)?",
)
_COLLECTIONS = (
    r"how much (?:did we collect|have we collected) (today|yesterday|in total)",
    r"combien (?:avons-nous|a-t-on|on a) encaissé (aujourd'hui|hier|au total)",
)
_CHAT = re.compile(
    r"(?:(?:please|can you|could you) )?(?:(?:show(?: me)?|open|go to) (?:the |my )?)?"
    r"(?:@(?:'s)? (?:whatsapp )?(?:chat(?: history)?|conversation)|"
    r"(?:whatsapp )?(?:chat(?: history)?|conversation)(?: (?:with|for|of))? @)"
    r"|(?:(?:ouvre|ouvrir|montre(?:-moi)?|affiche) )?(?:la |l')?"
    r"(?:conversation|discussion|historique (?:des messages|du chat))"
    r"(?: whatsapp)?(?: (?:avec|de|pour))? @"
)


def _named_balance(question, subject):
    if "@" in question or subject.casefold() not in question.casefold():
        return False
    coded = question.casefold().replace(subject.casefold(), "@")
    return any(re.fullmatch(p, coded) for p in _BALANCE)


def balance_requested(payload, code):
    """An exact current balance, without a period, comparison or follow-up."""
    facts = payload["close"]
    if (
        payload.get("history")
        or facts["ambiguousNames"]
        or facts["focus"] != [code]
        or facts["focusReceipts"]
        or facts["focusVehicles"]
        or payload["scope"] not in ("fleet", code)
    ):
        return False
    question = performance.normalize(payload["question"])
    return _named_balance(question, code) or (
        payload["scope"] == code and question.casefold() in _THIS_ACCOUNT
    )


def reference_intent(payload, *, analyzing=False):
    """A reference identifies a record. It does not request a calculation."""
    facts = payload["close"]
    if (
        payload.get("history")
        or "sourceText" in facts
        or "whatsapp" in facts
        or facts["focusReceipts"]
        or facts["focusVehicles"]
    ):
        return None
    q = performance.normalize(payload["question"]).strip(' ?!.,…:;#@"“”«»()')
    accounts = {a["code"] for a in facts["accounts"]}
    if (
        payload["scope"] == "fleet"
        and not facts["focus"]
        and not facts["ambiguousNames"]
        and "[outside scope]" not in q
        and re.search(
            r"\b(?:when|quand|messag\w*|text\w*|wrote|say|chat\w*|whatsapp)\b",
            q,
            re.IGNORECASE,
        )
        and re.match(
            r"^(?:(?:when|what) (?:did|has|does) (?:he|she) |"
            r"(?:when|what) was (?:his|her) |quand (?:a-t-(?:il|elle)|(?:il|elle) a) )",
            q,
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:who|which|the one|driver|highest|lowest|top|most|leader|"
            r"chauffeur|qui|premier|meilleur|plus)\b",
            q,
            re.IGNORECASE,
        )
    ):
        return "driverUnknown"
    if options := facts["ambiguousNames"]:
        if (
            len(options) != 1
            or not set(options[0]) <= accounts
            or facts["focus"]
            or not (
                q == (subject := "[ambiguous: " + " / ".join(options[0]) + "]")
                or (analyzing and _named_balance(q, subject))
            )
        ):
            return None
        return "driverUnknown"
    if (
        payload["scope"] == "fleet"
        and not facts["focus"]
        and briefing.DRIVER_LABEL.fullmatch(q)
    ):
        return "driverUnknown"
    if len(facts["focus"]) != 1:
        return None
    code = facts["focus"][0]
    if code not in accounts or payload["scope"] not in ("fleet", code):
        return None
    if "@" in q:
        return None
    coded = q.casefold().replace(code.casefold(), "@")
    if payload["scope"] == code:
        coded = coded.replace("this driver", "@").replace("ce chauffeur", "@")
        if coded in {"chat", "chat history", "conversation", "historique des messages"}:
            coded += " @"
    if re.fullmatch(r"(?:(?:driver|chauffeur) )?@(?:[ ?!.,/]+@)*", coded):
        return "topicUnknown"
    if not facts.get("suggestedNames") and _CHAT.fullmatch(coded):
        return "chatLink"
    return None


def navigation_only(payload):
    """Local navigation templates for clients that explicitly request local data."""
    intent = reference_intent(payload)
    if not intent:
        return None
    fr = payload["language"] == "fr"
    facts = payload["close"]
    if options := facts["ambiguousNames"]:
        lead = (
            "Quel chauffeur vouliez-vous dire ?" if fr else "Which driver did you mean?"
        )
        answer = lead + " " + " / ".join(f"{c} [{c}]" for c in options[0])
        return {"answer": answer, "links": []}
    if intent == "driverUnknown":
        if briefing.DRIVER_LABEL.fullmatch(
            performance.normalize(payload["question"]).strip(" ?!")
        ):
            answer = (
                "Ce code est absent de la liste des chauffeurs [view-drivers]. "
                "Quel chauffeur vouliez-vous dire ?"
                if fr
                else "I couldn't find that code in the driver list [view-drivers]. "
                "Which driver did you mean?"
            )
            return {"answer": answer, "links": []}
        answer = (
            "De quel chauffeur s’agit-il ? Indiquez son nom ou son code [view-drivers]."
            if fr
            else "Which driver do you mean? Give a name or code [view-drivers]."
        )
        return {"answer": answer, "links": []}
    code = facts["focus"][0]
    if intent == "topicUnknown":
        if fr:
            answer = (
                f"Que voulez-vous consulter pour {code} ? "
                f"Messages [chat-{code}], versements [history-{code}], "
                f"recettes [trips-{code}] ou autre chose ?"
            )
        else:
            answer = (
                f"What would you like to see for {code}? "
                f"Chat history [chat-{code}], payments [history-{code}], "
                f"earnings [trips-{code}], or something else?"
            )
    else:
        answer = (
            f"Ouvrir la conversation avec {code} [chat-{code}]."
            if fr
            else f"Open the chat with {code} [chat-{code}]."
        )
    return {"answer": answer, "links": []}


def _limitations(account, fr):
    notes = []
    if account["holdCases"]:
        cases = "".join("[" + ref + "]" for ref in account["holdCases"])
        notes.append(("Relance suspendue " if fr else "Reminder on hold ") + cases)
    if account.get("deferUntil"):
        date = "{{followUp-" + account["code"] + ".date}}"
        notes.append(("Aucun contact avant le " if fr else "No contact before ") + date)
    return "".join(" · " + note for note in notes)


def _balance(account, fr):
    code = account["code"]
    if account["balance"] < 0:
        credit = "{{abs:" + code + ".balance}} FCFA"
        if fr:
            return f"{code} dispose d’un avoir de {credit}. Rien à payer."
        return f"{code} has a credit of {credit}. Nothing is due."
    amount = "{{" + code + ".balance}} FCFA"
    if account["balance"] == 0:
        return f"{code} · {amount} à payer." if fr else f"{code} · {amount} due."
    debt = f"{code} doit {amount}" if fr else f"{code} owes {amount}"
    return debt + _limitations(account, fr) + "."


def _explain(row, fr):
    code = row["code"]
    lines = [_balance(row, fr)]
    for key, label in (
        ("opening", "Report" if fr else "Opening balance"),
        ("expected", "Charges de la période" if fr else "Charges for the period"),
        ("received", "Versements nets à déduire" if fr else "Less net payments"),
    ):
        lines.append(f"- {label} · " + answers.money(code, key))
    if partial := answers.partial(row, fr):
        lines.append("\n" + partial)
    return "\n".join(lines)


def worklist_task(question):
    """Only unfiltered, whole-fleet requests with no second task."""
    q = performance.normalize(question).casefold()
    if any(re.fullmatch(pattern, q) for pattern in _DEBTORS):
        return "overdueAccounts"
    if any(re.fullmatch(pattern, q) for pattern in _REMINDERS):
        return "eligibleReminders"
    return None


def _worklist(facts, fr, *, reminders=False, total_only=False):
    fleet = facts["fleet"]
    notes = []
    if reminders:
        count = fleet["ready"]
        header = (
            "Relances possibles pour {{view-ready.ready}} chauffeur%s, "
            "soit {{view-ready.readyAmount}} FCFA."
            if fr
            else "You can remind {{view-ready.ready}} driver%s about "
            "{{view-ready.readyAmount}} FCFA in total."
        )
        rows = [a for a in facts["accounts"] if a["ready"]]
        if fleet["held"]:
            notes.append(
                "Pour les comptes à vérifier, demandez seulement un justificatif [view-verify]."
                if fr
                else "For held balances, request evidence only [view-verify]."
            )
        if fleet["deferred"]:
            notes.append(
                "Aucun contact pendant un report, même pour un justificatif [view-later]."
                if fr
                else "Contact pauses also block requests for evidence [view-later]."
            )
    else:
        count = fleet["overdue"]
        header = (
            "{{view-overdue.owed}} FCFA dus par {{view-overdue.overdue}} chauffeur%s."
            if fr
            else "{{view-overdue.owed}} FCFA outstanding across {{view-overdue.overdue}} driver%s."
        )
        rows = [a for a in facts["accounts"] if a["balance"] > 0]
    answer = header % ("" if count == 1 else "s")
    if reminders and count == 0:
        answer = (
            "Aucune relance de paiement possible [view-ready]."
            if fr
            else "No accounts are eligible for payment reminders [view-ready]."
        )
    elif count == 0:
        answer = (
            "Aucun impayé. Total en retard de {{view-overdue.owed}} FCFA."
            if fr
            else "No overdue accounts. Total outstanding is {{view-overdue.owed}} FCFA."
        )
    if total_only:
        return answer
    # Never silently shorten a list or omit evidence to make it fit.
    if count != len(rows):
        return None
    bullets = []
    for row in rows:
        code = row["code"]
        amount = "{{" + code + ".balance}} FCFA"
        bullets.append(f"- {code} · {amount}" + _limitations(row, fr))
    if bullets:
        answer += "\n\n" + "\n".join(bullets)
    if notes:
        answer += "\n\n" + " ".join(notes)
    return answer


def _collections(facts, period, fr):
    if period in ("in total", "au total"):
        total = "{{view-collections.netReceived}} FCFA"
        if fr:
            return f"Sur la période, les versements nets des chauffeurs totalisent {total}."
        return f"Net driver payments for the period total {total}."
    today = period in ("today", "aujourd'hui")
    day = facts["cutoffGMT"][:10] if today else facts["chargesThrough"]
    ref = "{{day-" + day
    date, amount = ref + ".day}}", ref + ".netReceived}} FCFA"
    if fr:
        answer = f"Les versements nets des chauffeurs du {date} s’élèvent à {amount}"
        return answer + (" à la clôture." if today else ".")
    answer = f"Net driver payments on {date} totaled {amount}"
    return answer + (" through the cutoff." if today else ".")


def match(payload):
    """Return a verifiable local template, or None for a full investigation."""
    if choice := navigation_only(payload):
        return choice
    facts = payload["close"]
    if (
        "sourceText" in facts
        or "whatsapp" in facts
        or facts["focusReceipts"]
        or facts["focusVehicles"]
    ):
        return None
    summary = payload.get("reports", {}).get("performance") or performance.report(
        payload
    )
    if summary:
        return {"answer": summary, "links": []}
    if facts["ambiguousNames"] or payload.get("history"):
        return None
    q = performance.normalize(payload["question"]).casefold()
    fr = payload["language"] == "fr"
    answer = None
    if plan := facts.get("scenario"):
        # project() already matched the entire question and the one account.
        answer = answers.projection(plan, fr)
    elif len(facts["focus"]) == 1:
        code = facts["focus"][0]
        if payload["scope"] not in ("fleet", code):
            return None
        coded = q.replace(code.lower(), "@")
        row = next((a for a in facts["accounts"] if a["code"] == code), None)
        if not row:
            return None
        if balance_requested(payload, code):
            answer = _balance(row, fr)
        elif (coded != q and any(re.fullmatch(p, coded) for p in _EXPLAIN)) or (
            payload["scope"] == code and q in _EXPLAIN_THIS
        ):
            answer = _explain(row, fr)
    elif not facts["focus"] and payload["scope"] == "fleet" and "fleet" in facts:
        if q in _TOTAL:
            answer = _worklist(facts, fr, total_only=True)
        elif any(re.fullmatch(p, q) for p in _BLOCKED):
            answer = answers.split(facts, fr)
        elif any(re.fullmatch(p, q) for p in _WALLET):
            answer = answers.wallet(facts, fr)
        elif task := worklist_task(q):
            answer = _worklist(facts, fr, reminders=task == "eligibleReminders")
        else:
            for pattern in _COLLECTIONS:
                if found := re.fullmatch(pattern, q):
                    answer = _collections(facts, found[1], fr)
                    break
    return {"answer": answer, "links": []} if answer else None
