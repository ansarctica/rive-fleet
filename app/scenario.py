"""Read-only, current-close illustration of a single *new* payment."""

import re

# Match the whole question. A date, another amount, a condition on an existing
# receipt or a different payment purpose must not silently become a new payment.
_CODE = r"(?:LBP-[0-9]{1,6}|D[0-9]+)"
_MONEY = (
    r"(?P<amount>[1-9][0-9]{0,2}(?: [0-9]{3}){1,2}"
    r"|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2}|[1-9][0-9]{0,7})(?: ?(?:F ?CFA|XOF|F))?"
)
_EN = re.compile(
    rf"(?:what )?if (?P<who>{_CODE}|this driver) (?:pays|paid|were to pay) "
    rf"(?:another |an additional )?{_MONEY}(?: right now| now| today)?",
    re.IGNORECASE,
)
_FR = re.compile(
    rf"(?:et )?si (?P<who>{_CODE}|ce chauffeur) (?:verse|paye|paie|versait|payait) "
    rf"(?:encore )?{_MONEY}(?: maintenant| aujourd'hui)?",
    re.IGNORECASE,
)
# A follow-on clause may only ask for the result or allocation of that payment.
_RESULT = re.compile(
    r"(?:what|how much) (?:would|will|does|is) (?:he |she |this driver )?"
    r"(?:still )?(?:owe|remain|(?:be )?left(?: to pay)?|be due|remain due|be outstanding)"
    r"|what (?:would|will) (?:the|his|her) (?:new )?balance be"
    r"|(?:which|what) (?:days |dates )?(?:would|will|does) (?:it|that|this) cover"
    r"|(?:which|what) (?:days|dates) (?:would|will) be (?:covered|paid)"
    r"|combien (?:lui )?(?:reste(?:ra)?(?:-t-il)?|resterait(?:-il)?)(?: à (?:payer|régler))?"
    r"|combien (?:devra-t|devrait|doit)-il(?: encore)?"
    r"|quel (?:sera|serait|est) (?:le|son) (?:nouveau )?(?:solde|reste dû)"
    r"|quels jours (?:seront|seraient|sont) (?:couverts|payés)"
    r"|quelles journées (?:seront|seraient|sont) (?:couvertes|payées)"
    r"|(?:quels jours|quelles journées|que) (?:cela |ça )?"
    r"(?:(?:couvre|couvrira)(?:-t-il)?|couvrirait(?:-il)?)",
    re.IGNORECASE,
)


def project(payload):
    """Return hypothetical XOF and affected charge refs, never a posting."""
    facts = payload["close"]
    if (
        facts["ambiguousNames"]
        or facts.get("suggestedNames")
        or facts["focusReceipts"]
        or facts["focusVehicles"]
        or len(facts["focus"]) != 1
    ):
        return None
    text = " ".join(payload["question"].replace("’", "'").split()).rstrip("?.! ")
    match = _EN.match(text) or _FR.match(text)
    if not match:
        return None
    tail = text[match.end() :]
    if tail:
        if not tail.startswith((" ", ",")):
            return None
        parts = re.split(
            r",? (?:and|et) |\s*\? ", tail.lstrip(", "), flags=re.IGNORECASE
        )
        if not all(_RESULT.fullmatch(part) for part in parts):
            return None
    code = facts["focus"][0]
    if match["who"].casefold() in ("this driver", "ce chauffeur"):
        if payload["scope"] != code or payload.get("history"):
            return None
    elif match["who"].upper() != code or payload["scope"] not in ("fleet", code):
        return None
    # With history, only a self-contained, explicitly named new payment is
    # projected. Never carry an assumed payment over from a previous turn.
    if payload.get("history") and re.search(
        r"\b(another|additional|encore)\b", match[0], re.IGNORECASE
    ):
        return None
    amount = int(match["amount"].replace(" ", "").replace(",", ""))
    if amount >= 100_000_000:  # Same ceiling as a single office receipt.
        return None

    # ledger.allocate has already applied credits, reversals and posted receipts.
    # The remaining charges are oldest first, including any opening debt.
    account = next(a for a in facts["accounts"] if a["code"] == code)
    available = amount
    allocations = []
    for charge in account["charges"]:
        if not available:
            break
        applied = min(available, charge["unpaid"])
        if applied:
            allocations.append(
                {
                    "ref": charge["ref"],
                    "applied": applied,
                    "unpaid": charge["unpaid"] - applied,
                }
            )
            available -= applied
    balance = account["balance"] - amount
    return {
        "code": code,
        "amount": amount,
        "due": max(0, balance),
        "credit": max(0, -balance),
        "allocations": allocations,
    }
