"""Render Ask Rive templates with figures and links from the current close."""

import re
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from . import proofs
from .provenance import Sources, Unverified

# A literal in a selected chat is evidence of what was said, never a posting.
_NUMBER = re.compile(
    r"(?<![\w+/-])(?:[1-9][0-9]{0,2}(?:[ ,\u202f\xa0][0-9]{3})+|[1-9][0-9]{0,8}|0)(?![\w/-])"
)
_MARKER = re.compile(
    r"\{\{([^{}\n]+)\}\}([ \t\u202f\xa0]*(?:FCFA\b|XOF\b|%|trips?\b|courses?\b|days?\b|"
    r"jours?\b|hours?\b|heures?\b|min(?:ute)?s?\b|secondes?\b|seconds?\b))?|\[([A-Za-z][A-Za-z0-9-]*)\]"
)
_CODE = re.compile(r"\b(?:LBP-|V-|D|car)[0-9]+\b")
# Check explicit balance labels as well as the existence of the field. A real
# receipt amount or the balance of a second driver can be a plausible wrong answer.
_BALANCE = re.compile(
    r"\b(?:(?P<en>LBP-\d+|D\d+)(?:['’]s)? (?:current )?(?:ledger )?balance(?: is| of)?"
    r"|(?:le )?solde (?:actuel )?(?:de )?(?P<fr>LBP-\d+|D\d+)(?: est(?: de)?)?)"
    r"\s*[:=]?\s*\{\{([^{}\n]+)\}\}",
    re.IGNORECASE,
)
_CURRENT = re.compile(
    r"\b(?:(?P<code>LBP-\d+|D\d+)|he|she|il|elle|le chauffeur|the driver) "
    r"(?:(?P<debt>(?:still |currently )?owes(?: us)?"
    r"|(?:nous )?doit(?: encore| toujours)?)"
    r"|(?P<credit>has (?:a )?credit(?: of)?|is in credit(?: by)?"
    r"|(?:a |dispose d['’])un (?:avoir|crédit)(?: de)?))$",
    re.IGNORECASE,
)
# Only direct labels next to the amount. A sentence can discuss both the part
# funded by a receipt and the part still due on the very same day.
_PAID_BEFORE = re.compile(
    r"(?<!not )(?<!non )(?<!pas )\b(?:(?:covered|allocated|paid|applied)(?: is| was)?"
    r"|(?:couvert|affecté|réglé|payé)e?(?: est de)?)$",
    re.IGNORECASE,
)
_PAID_AFTER = re.compile(
    r"^(?:(?:was |were |is |are |has been |have been )?(?:already )?"
    r"(?:covered|paid|allocated|applied)"
    r"|(?:(?:a|ont) (?:déjà )?été |déjà )?(?:couvert|réglé|payé|affecté)e?s?)\b",
    re.IGNORECASE,
)
_DUE_BEFORE = re.compile(
    r"\b(?:(?:still due|outstanding|unpaid)(?: is)?|leaving"
    r"|(?:reste(?: dû| à payer)?|restant dû|impayé)(?: est de)?)$",
    re.IGNORECASE,
)
_DUE_AFTER = re.compile(
    r"^(?:(?:remains? |is |are )?(?:still )?(?:due(?! to\b)|unpaid|outstanding)"
    r"|(?:reste(?:nt)? |encore )?(?:dû|dus|dues|impayés?|à payer|à régler))\b",
    re.IGNORECASE,
)
_READY_LABEL = re.compile(
    r"\b(?:eligible|ready) for (?:active |payment )?reminders?\b|"
    r"\b(?:à relancer|éligible[s]? aux? relances?)\b",
    re.IGNORECASE,
)


def quote(row):
    values = [
        int(re.sub(r"\D", "", m[0]))
        for m in _NUMBER.finditer(row["text"])
        if len(m[0]) <= 11
    ]
    row["quoted"] = [v for v in values if v < 1_000_000_000]
    if re.search(r"\b(?:hier|yesterday)\b", row["text"], re.IGNORECASE):
        row["yesterday"] = (
            date.fromisoformat(row["at"][:10]) - timedelta(days=1)
        ).isoformat()
    return row


def evidence(facts, targets):
    lookup = proofs.build(facts, targets)
    for row in facts["messageIndex"] + facts.get("sourceText", {}).get("auditLog", []):
        if row["ref"] in targets and (day := proofs.iso_day(row["at"])):
            lookup[row["ref"]] = {"at": day}
    for row in facts["messageIndex"] + facts["receipts"]:
        if row["ref"] in lookup and (stamp := proofs.timestamp(row["at"])):
            lookup[row["ref"]]["timestamp"] = stamp
    for row in facts.get("whatsapp", []):
        if row["ref"] in lookup:
            fields = lookup[row["ref"]]
            fields.update({f"quoted.{i}": v for i, v in enumerate(row["quoted"])})
            if "yesterday" in row:
                fields["yesterday"] = row["yesterday"]
    return lookup


# Group only fields with compatible units. An amount is never a trip count
# and a number in a message is never an input to ledger arithmetic.
_MONEY = {
    "accumulated",
    "amount",
    "applied",
    "balance",
    "charged",
    "closing",
    "covered",
    "credit",
    "deferredAmount",
    "deposit",
    "deposits",
    "due",
    "dueInclOpening",
    "exemptAtDayRate",
    "expected",
    "fee",
    "fees",
    "gross",
    "grossFares",
    "grossPerDay",
    "heldAmount",
    "net",
    "netBalance",
    "netCollectedToday",
    "netCollectedYesterday",
    "netReceived",
    "notReadyAmount",
    "opening",
    "other",
    "owed",
    "paid",
    "postedPaymentsAmount",
    "rate",
    "readyAmount",
    "received",
    "refunds",
    "remaining",
    "reversed",
    "target",
    "unpaid",
    "unresolvedIncoming",
    "unresolvedRefunds",
    "waveDepositAmount",
}
_SUFFIX = {
    "FCFA": "money",
    "XOF": "money",
    "%": "percent",
    "trip": "trips",
    "course": "trips",
    "day": "days",
    "jour": "days",
    "hour": "hours",
    "heure": "hours",
    "min": "minutes",
    "minute": "minutes",
    "second": "seconds",
    "seconde": "seconds",
}
_ACCOUNT_COUNTS = {
    "accounts",
    "overdue",
    "settled",
    "inCredit",
    "ready",
    "held",
    "deferred",
}
_COUNT_NOUN = re.compile(
    r"(?:(?:eligible|active|former|overdue|settled|held|deferred|distinct|unique|"
    r"posted|recorded|unmatched|open|unresolved|private|group|direct|credited|"
    r"anciens?|différents?|autres?|nouveaux?|seuls?)\s+){0,3}"
    r"(?:(?P<accounts>accounts?|drivers?(?![- ]days?\b)|people|persons?|"
    r"comptes?|chauffeurs?|conducteurs?|personnes?)|"
    r"(?P<vehicles>vehicles?|cars?|véhicules?|voitures?)|"
    r"(?P<reviews>reviews?|cases?|dossiers?)|"
    r"(?P<messages>messages?)|(?P<conversations>chats?|threads?|conversations?|discussions?)|"
    r"(?P<transactions>transactions?)|"
    r"(?P<payments>receipts?|payments?|deposits?|reçus?|"
    r"paiements?|versements?|dépôts?))\b",
    re.IGNORECASE,
)
_ACCOUNT_STATUS = re.compile(
    r"(?:(?:are|is|sont|est)\s+)?"
    r"(?:(?P<overdue>in debt|overdue|owe money|en dette|débiteurs?|endettés?|en retard)"
    r"|(?P<settled>(?:exactly |fully )?settled|at zero|à zéro|soldés?)"
    r"|(?P<inCredit>in credit|en crédit|créditeurs?))\b",
    re.IGNORECASE,
)
_SERVICE_DAYS = re.compile(
    r"(?P<unpaidDays>unpaid (?:service )?days?|jours? (?:de service )?impayés?|journées? (?:de service )?impayées?)\b"
    r"|(?P<billedDays>billed (?:service )?days?|jours? facturés?|journées? facturées?)\b",
    re.IGNORECASE,
)


def _unit(field, value, ref=""):
    if isinstance(value, str):
        return "timestamp" if field == "timestamp" else "date"
    name = field.split(".")[-1]
    if field.startswith("quoted."):
        return "quote"
    if (
        field.startswith(("covers.", "funded."))
        or name in _MONEY
        or field.endswith(("bySource.Office", "bySource.Cash", "bySource.Wave"))
    ):
        return "money"
    if name in ("share", "percent"):
        return "percent"
    if name == "behind" or name.endswith("Days"):
        return "days"
    if name in ("trips", "hours", "year"):
        return name
    if name in _ACCOUNT_COUNTS or name in ("candidateCount", "inferredCount"):
        return "accounts"
    if name == "count":
        if ref.startswith("chat-") or ref == "view-group":
            return "messages"
        if ref in ("view-inbox", "view-inboxReview", "view-unanswered"):
            return "conversations"
        return "transactions"
    if name in ("vehicles", "vehiclesOffRoad", "vehiclesUncertain"):
        return "vehicles"
    if name in ("reviewCount", "resolvedCount"):
        return "reviews"
    if name in (
        "receiptCount",
        "waveDepositCount",
        "paymentRows",
        "postedPayments",
        "unresolvedCount",
    ):
        return "payments"
    return "count"


def _check_quantity(match, keys, unit, require_currency):
    """A valid value can still be the wrong kind of quantity for its label."""
    if unit == "money" and require_currency and not match[2]:
        raise Unverified(
            "Put FCFA after every monetary field. For counts of accounts use "
            "overdue, settled or inCredit. The fields owed and credit are money."
        )
    if unit in ("date", "timestamp"):
        return
    before = match.string[max(0, match.start() - 90) : match.start()]
    after = match.string[match.end() : match.end() + 100]
    after = re.sub(r"^(?:[ \t\u00a0\u202f]|\[[\w-]+\])*", "", after)
    # A French "jours" can already be part of the matched unit.
    label = _SERVICE_DAYS.match(((match[2] or "") + " " + after).strip())
    if label and any(key.rpartition(".")[2] != label.lastgroup for key in keys):
        raise Unverified(
            "Match unpaid service days to unpaidDays and billed days to billedDays."
        )
    noun = _COUNT_NOUN.match(after)
    category = noun.lastgroup if noun else None
    if re.search(
        r"\b(?:(?:number of|nombre de)\s+(?:accounts|drivers|comptes|chauffeurs)"
        r"|(?:account|driver) count)(?:\s+(?:in debt|in credit|is|est de))?\s*[:=·]?\s*$",
        before,
        re.IGNORECASE,
    ):
        category = "accounts"
    if category and unit != category:
        if category == "transactions" and unit == "payments":
            return
        raise Unverified(
            "Use a count of the named entity. Account counts are accounts, "
            "overdue, settled, inCredit, ready, held or deferred. Money is in FCFA."
        )
    if unit == "accounts":
        label = after[noun.end() :].lstrip() if noun else after
        status = _ACCOUNT_STATUS.match(label) or _ACCOUNT_STATUS.match(after)
        if status and (len(keys) != 1 or keys[0].split(".")[-1] != status.lastgroup):
            raise Unverified(
                "For accounts in debt use overdue, for exactly settled use settled, "
                "and for accounts in credit use inCredit."
            )


def _check_money_label(match, keys, sources):
    """A currency match alone doesn't make a fee a payment or Wave cash."""
    before = match.string[max(0, match.start() - 90) : match.start()].casefold()
    after = match.string[match.end() : match.end() + 60].casefold()
    before = re.sub(r"\[[\w-]+\]", "", before).rstrip(" :=·\t")
    after = re.sub(r"^(?:[ \t]|\[[\w-]+\])*", "", after)
    if re.search(
        r"\b(?:take.home (?:pay|profit)|(?:net )?profit|bénéfice(?: net)?)"
        r"(?: was| is| of| de| est de)?$",
        before,
    ) or re.match(r"(?:(?:in|of|de) )?(?:profit|take.home pay|bénéfice)\b", after):
        raise Unverified(
            "Profit cannot be computed from this ledger. Distinguish gross fares "
            "from collections and explain the missing costs."
        )
    labelled = re.search(
        r"\b(wave|cash|espèces)(?: (?:net|nettes?|payments?|receipts?|collections?|"
        r"received|total|totaled|was|were|is|are|de|est|sont)){0,4}$",
        before,
    ) or re.match(r"(?:in |en |via |by )(wave|cash|espèces)\b", after)
    for key in keys:
        ref, _, path = key.partition(".")
        receipt = sources.receipts.get(ref)
        if (
            receipt
            and path in ("fee", "beforeCorrection.amount", "reversed")
            and (
                _PAID_BEFORE.search(before)
                or re.search(
                    r"\b(?:payment|posted|credited|a versé|versement|crédité)(?: was| de)?$",
                    before,
                )
            )
        ):
            raise Unverified(
                "Use the posted amount. Fees, reversals and earlier versions are separate fields."
            )
        if not labelled:
            continue
        channel = None
        if receipt:
            channel = receipt["source"]
        elif ".bySource." in key:
            channel = key.split(".bySource.")[1].split(".")[0]
        elif ref in ("view-wave", "view-cash"):
            channel = ref.removeprefix("view-")
        if channel and (channel.casefold() == "wave") != (labelled[1] == "wave"):
            raise Unverified(
                "Use the channel of the cited records. Wave and cash are separate."
            )


def _compute(expression, lookup, suffix=""):
    # Difference between two sets of fleet days. Re-evaluate both sides
    # from scoped originals. Never accept a subtotal supplied by the model.
    if expression.startswith("change:"):
        groups = expression[7:].split("|")
        keys = [k for group in groups for k in group.split(",")]
        if (
            len(groups) != 2
            or len(keys) > 62
            or len(set(keys)) != len(keys)
            or not all(
                re.fullmatch(
                    r"day-\d{4}-\d\d-\d\d\.(?:grossFares|netReceived|trips)", k
                )
                for k in keys
            )
            or len({k.split(".")[1] for k in keys}) != 1
        ):
            raise Unverified("Use two distinct groups of days for the same measure.")
        (a, first), (b, last) = [
            _compute(("sum:" if "," in part else "") + part, lookup, suffix)
            for part in groups
        ]
        return abs(b - a), first + last
    # A share of net receipts can also be expressed as a part of the sum
    # of the source subtotals. Require distinct channels and include the
    # numerator exactly once. This is not a general nested expression parser.
    if share := re.fullmatch(
        r"pct:(view-(?:wave|cash)\.netReceived),sum:(view-(?:wave|cash)\.netReceived),(view-(?:wave|cash)\.netReceived)",
        expression,
    ):
        part, first, second = share.groups()
        if first == second or part not in (first, second):
            raise Unverified("Count each payment channel once.")
        if suffix and suffix.strip() != "%":
            raise Unverified("Use % for a percentage of collections.")
        numerator, _ = _compute(part, lookup, " FCFA")
        total, refs = _compute("sum:" + first + "," + second, lookup, " FCFA")
        if not total:
            raise Unverified("A percentage requires a nonzero denominator.")
        return round(100 * Decimal(str(numerator)) / total, 2), refs
    op, _, fields = expression.rpartition(":")
    keys = [key.strip() for key in fields.split(",")]
    if not op and ":" in expression or len(set(keys)) != len(keys):
        raise Unverified("Use distinct fields and a supported operation.")
    refs = []
    values = []
    units = set()
    for key in keys:
        token, _, field = key.partition(".")
        if field not in lookup.get(token, {}):
            raise Unverified(
                "Use exact field names from the supplied records. Omit missing fields."
            )
        if token not in refs:
            refs.append(token)
        values.append(lookup[token][field])
        units.add(_unit(field, values[-1], token))
    if len(units) != 1 or (op and "quote" in units):
        raise Unverified(
            "Use only fields with matching units and never calculate from a message."
        )
    if suffix:
        expected = _SUFFIX[suffix.strip().rstrip("s")]
        actual = "percent" if op == "pct" else units.pop()
        if actual != expected and actual != "quote":
            raise Unverified(
                "Match each unit to its field. Counts and dates are not currency."
            )
    if not op and len(values) == 1:
        return values[0], refs
    if op == "elapsed" and units == {"timestamp"} and len(values) == 2:
        duration = proofs.elapsed(*values)
        if duration < timedelta():
            raise Unverified("Put the earlier timestamp first.")
        return duration, refs
    if all(type(v) in (float, int) for v in values):
        nums = [Decimal(str(v)) for v in values]
        if op == "abs" and len(nums) == 1:
            return abs(nums[0]), refs
        if op == "sum" and len(nums) >= 2:
            return sum(nums), refs
        if op == "diff" and len(nums) == 2:
            return nums[0] - nums[1], refs
        if op == "pct" and len(nums) == 2 and nums[1]:
            return round(100 * nums[0] / nums[1], 2), refs
    raise Unverified(
        "Use only supported operations with distinct numeric fields. Prefer supplied totals."
    )


def _format(value, lang):
    if isinstance(value, str):
        return value  # validated ISO day or GMT timestamp
    if isinstance(value, timedelta):
        hours, seconds = divmod(value.seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        seconds += Decimal(value.microseconds) / 1_000_000
        parts = (
            (value.days, "j" if lang == "fr" else "d"),
            (hours, "h"),
            (minutes, "min"),
            (seconds, "s"),
        )
        return " ".join(f"{_format(n, lang)} {unit}" for n, unit in parts if n) or (
            "même heure enregistrée" if lang == "fr" else "same recorded time"
        )
    number = format(Decimal(str(value)), ",f")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    if lang == "fr":
        return number.replace(",", "\u202f").replace(".", ",")
    return number


def _check_claim(match, lookup):
    """Reject direct contradictions, without inferring a whole sentence's intent."""
    expression = match[1].strip().removeprefix("abs:").strip()
    if ":" in expression:
        return  # Calculations can describe projections rather than current facts.
    token, _, field = expression.partition(".")
    if field.startswith("scenario."):
        return
    before = match.string[max(0, match.start() - 100) : match.start()].rpartition("\n")[
        2
    ]
    after = match.string[match.end() : match.end() + 80].partition("\n")[0].strip()
    before = before.rstrip().rstrip(":=").rstrip()
    if re.search(r"\b(?:if|si|assuming|suppose)\b[^.,;!?]*$", before, re.IGNORECASE):
        return
    if field == "day" and token.startswith("day-"):
        day = lookup[token]
        zero = re.search(
            r"\b(?:(?:no|zero) (?P<net>net )?(?:payments|collections|receipts)|"
            r"(?:payments|collections|receipts) (?:were|are) zero|"
            r"aucun (?:paiement|versement|encaissement)) (?:on|le)$",
            before,
            re.IGNORECASE,
        )
        if zero and (
            day.get("netReceived") != 0 or (day.get("refunds") and not zero["net"])
        ):
            raise Unverified(
                "Check collections on the cited day. Distinguish a zero net amount after "
                "refunds from no payments."
            )
        if re.search(
            r"\b(?:(?:no|zero) trips on|aucune course le)$", before, re.IGNORECASE
        ) and (
            day.get("trips") != 0 or day.get("observedDays") != day.get("assignedDays")
        ):
            raise Unverified("Check trips and missing activity on the cited day.")
    if field.startswith("quoted.") and (
        re.search(
            r"\b(?:posted|credited|posted amount|montant (?:comptabilisé|crédité))"
            r"(?: was| is| de| est de| of)?$",
            before,
            re.IGNORECASE,
        )
        or re.match(
            r"^(?:(?:was |were |is )?(?:posted|credited)"
            r"|(?:(?:a|ont) été )?(?:comptabilisé|crédité)s?)\b",
            after,
            re.IGNORECASE,
        )
    ):
        raise Unverified(
            "A quoted figure only proves what was reported. For a posting use "
            "the exact postedReceipt ref and its amount, e.g. {{cashN.amount}}."
        )
    claim = _CURRENT.search(before)
    # A rate per day or a particular instalment can differ from the total.
    if (
        claim
        and claim["code"]
        and expression != claim["code"] + ".balance"
        and field not in ("behind", "rate", "unpaid", "due")
        and not re.match(
            r"(?:for|on|per|a day|pour|par|sur|if|si)\b", after, re.IGNORECASE
        )
    ):
        raise Unverified(
            "Use the named account's balance for its current debt or credit."
        )
    if field == "balance":
        if _PAID_BEFORE.search(before) or _PAID_AFTER.match(after):
            raise Unverified(
                "A current balance is not a payment. Use a posted receipt or net receipts."
            )
        signed = lookup[token][field]
        if signed < 0 and (
            (claim and claim["debt"])
            or re.search(
                r"\b(?:still due|reste dû|reste à payer)$", before, re.IGNORECASE
            )
            or _DUE_AFTER.match(after)
        ):
            raise Unverified("A negative balance is credit. Never call it debt.")
        if signed > 0 and (
            (claim and claim["credit"])
            or re.search(
                r"\b(?:credit of|avoir de|solde créditeur)$", before, re.IGNORECASE
            )
            or re.match(r"(?:in credit|of credit|d['’]avoir)\b", after, re.IGNORECASE)
        ):
            raise Unverified("A positive balance is debt. Never call it credit.")
    if field == "unpaid" and (_PAID_BEFORE.search(before) or _PAID_AFTER.match(after)):
        raise Unverified("Use covered for the amount paid. Unpaid is the remainder.")
    if (
        (field == "covered" or field.startswith(("funded.", "covers.")))
        and not isinstance(lookup[token][field], str)
        and (
            (claim and claim["debt"])
            or _DUE_BEFORE.search(before)
            or _DUE_AFTER.match(after)
            or re.match(r"remains?(?=[.,;]|$)", after, re.IGNORECASE)
        )
    ):
        raise Unverified("Use unpaid for the remainder. Covered is already paid.")


def _check_reminder_total(match, value, payload):
    """Catch a recomputed fleet total that silently excludes eligible debt."""
    facts = payload["close"]
    if (
        "fleet" not in facts
        or match[2] is None
        or match[2].strip() not in {"FCFA", "XOF"}
        or value == facts["fleet"]["readyAmount"]
        or facts["focus"]
        or facts["focusVehicles"]
        or payload.get("history")
    ):
        return
    # A deliberate subset or a what-if can differ from today's full worklist.
    if re.search(
        r"\b(if|assuming|only|excluding|except|active|former|current drivers|without|"
        r"si|sauf|uniquement|seuls?|hors|sans|actifs?|anciens?)\b",
        payload["question"],
        re.IGNORECASE,
    ):
        return
    before = match.string[max(0, match.start() - 64) : match.start()].rstrip(" :=·")
    after = match.string[match.end() : match.end() + 64].strip()
    if (
        any(m.end() == len(before) for m in _READY_LABEL.finditer(before))
        or _READY_LABEL.match(
            re.sub(r"^(?:is|are|est|sont) ", "", after, flags=re.IGNORECASE)
        )
    ) and (".readyAmount" in match[1] or ".owed" in match[1]):
        raise Unverified(
            "Use {{view-ready.readyAmount}} for eligible reminders. The desk already "
            "includes eligible former drivers. Do not subtract their balances."
        )


# Match explicit, affirmative directions, not every mention of collection.
# In particular, "do not request payment" and "demandez une preuve" are
# appropriate advice on a held account. Use the desk's contact decision.
_ADVICE = (
    r"(?:^\s*(?:[-•] )?|[,·:–—]\s*|"
    r"\b(?:you|we) (?:can|may|should|must) (?:still |now )?|"
    r"\b(?:vous (?:pouvez|devez)|on peut|il faut) (?:encore |le |la |les |lui |leur )?)"
)
_PAYMENT_ADVICE = re.compile(
    _ADVICE + r"(?:(?:send|issue) (?:(?:him|her|them|LBP-\d+|D\d+) )?(?:a |the )?"
    r"(?:(?:payment )?reminders?|demand for payment)|"
    r"remind (?:him|her|them|this driver|LBP-\d+|D\d+)|"
    r"(?:request|demand|ask for|collect|pursue|seek) (?:the |a )?"
    r"(?:(?:full|immediate|outstanding|overdue|remaining) )*(?:payment|money|debt|balance|settlement)|"
    r"(?:contact|ask) [^,;]{1,35} (?:for payment|to pay)|"
    r"(?:envoyez|envoyer) (?:une |la )?relance|"
    r"relance[rz](?:-le|-la|-les)?|"
    r"(?:demande[rz]|réclame[rz]|exige[rz])(?:-lui|-leur)? "
    r"(?:(?:le |un )?(?:paiement|versement|règlement|remboursement)|de payer))\b"
    r"|\b(?:payment )?reminders? (?:is |are )?(?:allowed|authorized|permitted)\b"
    r"|\brelances? (?:de paiement )?(?:est |sont )?(?:autorisées?|possibles?)\b"
    r"|\b(?:is|are) (?:eligible|ready) for (?:a )?(?:payment )?reminders?\b"
    r"|\b(?:can|may|should) be reminded\b"
    r"|\b(?:est|sont) (?:à relancer|éligibles? (?:aux?|à une) relances?)\b"
    r"|\b(?:peut|peuvent) être relancé\w*\b",
    re.IGNORECASE,
)
_PROOF_ADVICE = re.compile(
    _ADVICE + r"(?:contact(?! is\b)|ask (?:only )?for (?:proof|evidence)|contacte[rz]|"
    r"demande[rz] (?:uniquement )?(?:un justificatif|une preuve))\b"
    r"|\bcontact is allowed\b",
    re.IGNORECASE,
)


def _check_advice(template, sources):
    facts = sources.facts
    contacts = {row["code"]: row.get("contact") for row in facts["accounts"]}

    # Preserve the subject in a link or a balance binding but not the field
    # separator, which would look like the end of a sentence.
    def subject(match):
        if match[3]:
            return sources.owner(match[3]) or ""
        return " ".join(_CODE.findall(match[0]))

    prose = _MARKER.sub(subject, template)
    focus = set(facts["focus"])
    named = set(_CODE.findall(prose)).intersection(contacts)
    single = len(focus) == 1 and named <= focus
    for clause in re.split(
        r"[.!?;\n]|\b(?:but|except|excluding|mais|sauf|hors)\b|"
        r",\s*(?=you |we |vous |on peut |do not |ne )",
        prose,
        flags=re.IGNORECASE,
    ):
        codes = set(_CODE.findall(clause)).intersection(contacts)
        if not codes and single:
            codes = focus
        if not codes:
            continue
        states = {contacts[c] for c in codes}
        if "paused" in states and _PROOF_ADVICE.search(clause):
            raise Unverified(
                "Contact is paused until the follow-up date, even for proof."
            )
        if states <= {"paymentReminder"} or not _PAYMENT_ADVICE.search(clause):
            continue
        # A held driver's checked draft can be used to request evidence.
        if (
            "paused" not in states
            and re.search(
                r"\b(?:proof only|evidence only|only for (?:proof|evidence)|"
                r"uniquement pour (?:obtenir )?(?:un justificatif|une preuve))\b",
                clause,
                re.IGNORECASE,
            )
            and not re.search(
                r"\b(?:pay|payment|payer|paiement|versement|règlement)\b",
                clause,
                re.IGNORECASE,
            )
        ):
            continue
        raise Unverified(
            "This driver is not eligible for payment reminders. Follow the "
            "account's contact field. Only evidenceOnly permits a proof request "
            "on a held account. A pause blocks all contact."
        )


def _check_contact(template, sources):
    """A hold on a payment demand does not necessarily block a proof request."""
    facts = sources.facts
    _check_advice(template, sources)
    if len(facts["focus"]) != 1:
        return
    code = facts["focus"][0]
    if any(k != code for k in re.findall(r"\b(?:LBP-|D)\d+\b", template)):
        return
    row = next(a for a in facts["accounts"] if a["code"] == code)
    if row.get("contact") == "evidenceOnly" and re.search(
        r"\b(?:(?:all )?(?:contact|outreach) is (?:not (?:allowed|permitted)|blocked|forbidden)"
        r"|(?:no contact|do not contact|cannot contact|can['’]t contact)\b(?! (?:for|about) payment)"
        r"|(?:tout )?contact (?:est )?(?:interdit|suspendu)|aucun contact"
        r"|ne (?:le |la )?contactez pas)\b",
        template,
        re.IGNORECASE,
    ):
        raise Unverified(
            "This account permits evidence requests. Only payment reminders are on hold."
        )


def _check_wave(template, question):
    """Reject direct contradictions of the statement and wallet reconciliation."""
    if "view-" not in template:
        return
    # The same statement totals are citable through several views. Normalize
    # only for these checks. The original tokens still identify every source.
    canonical = re.sub(
        r"\{\{\s*(view-(?:data|wave|payments)\.[\w.]+)\s*\}\}",
        r"{{\1}}",
        template,
    )
    canonical = re.sub(
        r"\{\{view-(?:wave|payments)\.bySource\.Wave\.",
        "{{view-wave.",
        canonical,
    )
    count = r"\{\{view-(?:wave|data)\.count\}\}"
    payments = r"(?<!non-)\b(?:Wave )?(?:payments|paiements)(?: Wave)?\b"
    if re.search(count, canonical) and (
        re.search(count + r"\s*" + payments, canonical, re.IGNORECASE)
        or re.search(payments + r"\s*[:=·]\s*" + count, canonical, re.IGNORECASE)
        or (
            "{{view-wave.postedPayments}}" in canonical
            and "{{view-wave.paymentRows}}" not in canonical
            and re.search(r"\b(?:statement|relevé)\b", question, re.IGNORECASE)
            and re.search(
                r"\b(?:how many (?:Wave )?payments|combien de paiements Wave)\b",
                question,
                re.IGNORECASE,
            )
            and re.search(
                r"\b(?:how many (?:are |were )?(?:assigned|posted)"
                r"|combien (?:sont )?affectés)\b",
                question,
                re.IGNORECASE,
            )
        )
    ):
        raise Unverified(
            "Use {{view-wave.paymentRows}} for payment rows on the statement and "
            "{{view-wave.postedPayments}} for assigned payments. count includes non-payments."
        )

    # Check each net figure independently, including a second mention on the
    # same line. A gross-to-net breakdown legitimately subtracts fees.
    net = r"\{\{view-data\.net\}\}"
    before_fees = r"(?:before fees|avant (?:les )?frais|pre-fee(?: movement)?)"
    for match in re.finditer(net, canonical):
        prior = canonical[max(0, match.start() - 80) : match.start()]
        following = canonical[match.end() : match.end() + 80]
        if re.search(before_fees + r"\s*[:=]?\s*$", prior, re.IGNORECASE) or re.match(
            r"\s*(?:FCFA|XOF)?\s*(?:(?:movement|mouvement) )?" + before_fees + r"\b",
            following,
            re.IGNORECASE,
        ):
            raise Unverified(
                "view-data.net is AFTER fees. Use opening + net = closing. Give fees separately."
            )
    if (
        "{{view-data.opening}}" in canonical
        and "{{view-data.closing}}" in canonical
        # A fee term added to or subtracted from an already net movement.
        # Do not confuse 'after deducting fees' with a second deduction.
        and re.search(
            net + r"[^.!?;{}]{0,70}?(?:[+−-]|\b(?:plus|minus|less|moins))\s*"
            r"\{\{view-(?:data|wave)\.fees\}\}",
            canonical,
            re.IGNORECASE,
        )
    ):
        raise Unverified(
            "Use opening + net = closing. Do not add or subtract fees again."
        )


_MONTHS = {
    name: i
    for calendar in (
        "january february march april may june july august september october november december",
        "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    )
    for i, name in enumerate(calendar.split(), 1)
}
_NAMED_DAY = re.compile(
    r"(?<![\w./-])([0-9]{1,2}) (" + "|".join(_MONTHS) + r")\b(?:,? ([0-9]{4})\b)?",
    re.IGNORECASE,
)
_WORD_DAYS = {
    name: day
    for calendar in (
        (
            "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
            "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth "
            "twenty-first twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth "
            "twenty-seventh twenty-eighth twenty-ninth thirtieth thirty-first"
        ),
        (
            "premier deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze "
            "quinze seize dix-sept dix-huit dix-neuf vingt vingt-et-un vingt-deux vingt-trois "
            "vingt-quatre vingt-cinq vingt-six vingt-sept vingt-huit vingt-neuf trente trente-et-un"
        ),
    )
    for day, name in enumerate(calendar.split(), 1)
}
_WORD_DAY = "|".join(sorted(_WORD_DAYS, key=len, reverse=True)).replace("-", "[- ]")
_MONTH = "|".join(_MONTHS)
_SPELLED_DAY = re.compile(
    rf"\b(?:({_MONTH}) (?:the )?({_WORD_DAY})|({_WORD_DAY}) (?:of )?({_MONTH}))\b",
    re.IGNORECASE,
)


def _bind_report_days(template, lookup):
    """A date in words needs the same day proof as a date in digits."""
    if not _SPELLED_DAY.search(template):
        return template
    # Require a unique, already linked day. Never infer a year or introduce
    # a date outside the displayed evidence, even when the ledger has it.
    days = {
        lookup[ref]["day"]: ref
        for ref in re.findall(r"\{\{(day-\d{4}-\d\d-\d\d)\.day\}\}", template)
        if "day" in lookup.get(ref, {})
    }

    def replace(match):
        month = _MONTHS[(match[1] or match[4]).casefold()]
        day = _WORD_DAYS[(match[2] or match[3]).casefold().replace(" ", "-")]
        refs = [
            ref for iso, ref in days.items() if iso.endswith(f"-{month:02d}-{day:02d}")
        ]
        if len(refs) != 1:
            raise Unverified(
                "Use the linked day field. Do not type a date in words or assume its year."
            )
        return "{{" + refs[0] + ".day}}"

    return _SPELLED_DAY.sub(replace, template)


def _bind_echoed_day(template, question, lookup):
    """A repeated date from the question still requires a cited row on that day.

    Only replace a complete day and month when an existing day, charge or posting
    in the same paragraph proves it. Leave unmatched digits to normal rejection.
    """
    asked = {m[0].casefold() for m in _NAMED_DAY.finditer(question)}
    if not asked:
        return template

    def normalize(block):
        def replace(match):
            if match[0].casefold() not in asked:
                return match[0]
            suffix = f"-{_MONTHS[match[2].casefold()]:02d}-{int(match[1]):02d}"
            found = {}
            for marker in _MARKER.finditer(block):
                ref = marker[3] or marker[1].partition(".")[0]
                key = "day" if ref.startswith(("charge-", "day-")) else "at"
                if not ref.startswith(("charge-", "day-", "receipt", "cash")):
                    continue
                day = lookup.get(ref, {}).get(key)
                if (
                    day
                    and day.endswith(suffix)
                    and (not match[3] or day[:4] == match[3])
                ):
                    found.setdefault(day, "{{" + ref + "." + key + "}}")
            return next(iter(found.values())) if len(found) == 1 else match[0]

        return _NAMED_DAY.sub(replace, block)

    return "\n\n".join(normalize(block) for block in template.split("\n\n"))


# Each placeholder below represents one validated binding. A raw answer
# cannot create these separators. They preserve sentence boundaries without
# treating dots in paths, commas in expressions or codes in refs as prose.
_SLOT = re.compile(r"\x00(\d+)\x00")
_RELATION = re.compile(r"!=|<=|>=|[=<>≠≤≥]")
_SIGN = re.compile(r"[+−-]|\b(?:plus|minus|less|moins)\b", re.IGNORECASE)
_WRONG_UNIT = re.compile(
    r"[$€£¥]|\b(?:USD|EUR|GBP|XAF|NGN|dollars?|euros?|kFCFA|MFCFA)\b|"
    r"\b(?:million|billion|milliard|thousand|millier)s?\s+(?:of |de )?(?:FCFA|XOF)\b",
    re.IGNORECASE,
)
_SPELLED_AMOUNT = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|thousands?|"
    r"zéro|un|deux|trois|quatre|cinq|sept|huit|neuf|dix|onze|douze|treize|quatorze|"
    r"quinze|seize|vingts?|trente|quarante|cinquante|soixante|cents?|mille|milliers?|"
    r"millions?|billions?|milliards?)\s+(?:(?:de|of)\s+)?(?:FCFA|XOF|francs?|CFA)\b",
    re.IGNORECASE,
)
_UNBOUND_COUNT = re.compile(
    r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|"
    r"twenty|thirty|forty|fifty|hundred|deux|trois|quatre|cinq|sept|huit|neuf|"
    r"dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cent)"
    r"\s+(?:(?:overdue|settled|eligible|held|deferred|active|former)\s+)?"
    r"(?:accounts?|comptes?|drivers?|chauffeurs?|vehicles?|véhicules?|trips?|courses?)\b",
    re.IGNORECASE,
)

# Repeating a receipt link or attaching an extra destination in the navigation
# list cannot supply a second posting. The same rule applies to quoted messages.
_CARDINALS = {
    word: count
    for words in (
        "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty",
        "deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt",
    )
    for count, word in enumerate(words.split(), 2)
}
_DAY_WORDS = {"zero": 0, "zéro": 0, "one": 1, "un": 1, "une": 1, **_CARDINALS}
_DAY_COUNT = re.compile(
    r"\b(" + "|".join(_DAY_WORDS) + r")\s+(?=" + _SERVICE_DAYS.pattern + ")",
    re.IGNORECASE,
)


def _bind_day_counts(template, sources):
    """Only bind a matching word count for a single, identifiable account."""
    if not _DAY_COUNT.search(template):
        return template
    codes = set(sources.facts["focus"]) | (
        set(_CODE.findall(template)) & sources.accounts.keys()
    )

    def replace(match):
        key = match.lastgroup
        if len(codes) == 1:
            code = next(iter(codes))
            if sources.accounts[code].get(key) == _DAY_WORDS[match[1].casefold()]:
                return "{{" + code + "." + key + "}} "
        raise Unverified(
            "Use the matching driver's unpaidDays or billedDays field. Do not type a count in words."
        )

    return _DAY_COUNT.sub(replace, template)


_RECORD_COUNT = re.compile(
    r"\b(" + "|".join(_CARDINALS) + r")\s+"
    r"(?:(?:separate|distinct|different|posted|credited|assigned|later|cash|wave|group|private)\s+)*"
    r"(payments|paiements|versements|refunds|remboursements|receipts|reçus|"
    r"transfers|virements|messages|deposits|cautions|dépôts)\b",
    re.IGNORECASE,
)


def _check_record_counts(template, sources, inline):
    for match in _RECORD_COUNT.finditer(template.casefold()):
        count, noun = match.groups()
        words = set(match[0].split())
        if noun == "messages":
            actual = sum(
                m["ref"] in inline
                and ("private" not in words or m["direct"])
                and ("group" not in words or not m["direct"])
                for m in sources.facts["messageIndex"]
            )
        else:
            kind = {
                "payments": "payment",
                "paiements": "payment",
                "versements": "payment",
                "refunds": "refund",
                "remboursements": "refund",
                "deposits": "deposit",
                "dépôts": "deposit",
                "cautions": "deposit",
            }.get(noun)
            actual = sum(
                ref in inline
                and (not kind or row["kind"] == kind)
                and (kind != "payment" or not row["unresolved"])
                and ("wave" not in words or row["source"] == "Wave")
                and ("cash" not in words or row["source"] == "Cash")
                for ref, row in sources.receipts.items()
            )
        if actual != _CARDINALS[count]:
            raise Unverified(
                "A count in words needs that many distinct matching inline records. "
                "Omit the count or use a ledger count field."
            )


# A sentence can contradict a correctly inserted balance without ever
# mentioning a figure. Check even sentences with no value marker of their own.
_CLEAR = re.compile(
    r"\b(?:owes? (?:nothing|no money)|nothing (?:is |remains? |remained )?(?:due|unpaid|outstanding)|"
    r"(?:is|has|are|have) (?:now |already )?(?:fully (?:settled|paid)|paid (?:up|in full)|debt.free)|"
    r"(?:account|debt|balance) (?:is|has been) (?:now |already |fully )?(?:settled|cleared|paid)|"
    r"no (?:outstanding |remaining )?(?:debt|balance) (?:left|remains?)|"
    r"ne doi(?:t|vent) (?:plus )?rien|n['’]a plus de dette|a (?:déjà )?tout (?:réglé|payé)|"
    r"(?:compte|solde) (?:est )?(?:désormais |entièrement )?soldé|rien (?:à payer|ne reste dû))\b"
)
_IN_CREDIT = re.compile(
    r"\b(?:has (?:a )?credit(?! (?:entry|posting|on|for|from|dated|at)\b)|"
    r"(?:is|remains) in credit|(?:a |dispose d['’])un avoir|(?:solde|compte) (?:est )?créditeur)\b"
)
_IN_DEBT = re.compile(
    r"\b(?:owes? (?:us )?money|still owes(?! nothing)|is (?:still )?in debt|"
    r"has (?:an? )?(?:outstanding|unpaid|overdue) (?:debt|balance)|"
    r"doit encore|est (?:encore )?endetté|reste débiteur)\b"
)
_ATTRIBUTION = re.compile(
    r"\b(?:paid|credited to|assigned to|received from|belongs? to|settle[ds]?|cleared|"
    r"a (?:payé|versé)|crédité\w* (?:à|sur)|affecté\w* à|provient de|a soldé)\b"
)


def _check_statement(sources, clause, named, groups, inline):
    references = inline | {k.partition(".")[0] for group in groups for k in group}
    owners = {who for ref in references if (who := sources.owner(ref))}
    subjects = named or owners
    if not subjects and len(sources.facts["focus"]) == 1:
        subjects = set(sources.facts["focus"])
    prose = " ".join(_SLOT.sub(" ", clause).casefold().split())
    if not prose:
        return
    if (
        any(
            sources.receipts[ref]["unresolved"]
            for ref in references & sources.receipts.keys()
        )
        and _ATTRIBUTION.search(prose)
        and not re.search(r"\b(?:cannot|not|can['’]t|ne|pas|aucun|sans)\b", prose)
    ):
        raise Unverified(
            "An unresolved receipt cannot prove a payment by a driver. "
            "Describe it separately from any claim or named account."
        )
    if re.search(
        r"\b(?:if|would|si|serait|aurait|reported|claims?|déclare|affirme)\b", prose
    ):
        return
    if len(subjects) == 1 and subjects <= sources.accounts.keys():
        balance = sources.accounts[next(iter(subjects))]["balance"]
        if (
            (balance > 0 and _CLEAR.search(prose))
            or (balance >= 0 and _IN_CREDIT.search(prose))
            or (balance <= 0 and _IN_DEBT.search(prose))
        ):
            raise Unverified(
                "A statement about payment status contradicts the current ledger. "
                "Use {{standing:CODE}} alone for the balance and omit other status claims."
            )
    if re.search(
        r"\b(?:private (?:chat|message)|message privé|conversation privée) "
        r"(?:confirms?|proves?|shows?|confirme|prouve|montre)\b",
        prose,
    ) and not any(ref in sources.authorized_messages for ref in references):
        raise Unverified(
            "Message metadata does not establish content. Cite the original text or explain that it is missing."
        )


def _equation(line, slots, bindings):
    """Check additive equalities and inequalities written around real fields."""
    numeric = [
        (slot, bindings[int(slot[1])])
        for slot in slots
        if isinstance(bindings[int(slot[1])][1], (int, float, Decimal))
    ]
    if len(numeric) < 2 or not _RELATION.search(line):
        return
    operators = []
    for (left, _), (right, _) in pairwise(numeric):
        between = line[left.end() : right.start()]
        relation = _RELATION.findall(between)
        signs = _SIGN.findall(_CODE.sub("", between))
        if not relation and not signs:
            operators.append(None)
        elif len(relation) + len(signs) == 1:
            operators.append((relation or signs)[0].casefold())
        else:
            raise Unverified(
                "Use a single clear ledger equation or a calculated binding."
            )
    relations = [i for i, op in enumerate(operators) if op and _RELATION.fullmatch(op)]
    if not relations:
        return
    if len(relations) > 1:
        raise Unverified("Put separate equations in separate sentences.")
    split = relations[0]
    first, last = split, split + 1
    while first and operators[first - 1]:
        first -= 1
    while last < len(operators) and operators[last]:
        last += 1
    if len({b[2] for _, b in numeric[first : last + 1]}) != 1:
        raise Unverified("Use the same units on both sides of an equation.")

    def total(begin, end):
        result = Decimal(str(numeric[begin][1][1]))
        for i in range(begin, end):
            term = Decimal(str(numeric[i + 1][1][1]))
            result += term if operators[i] in ("+", "plus") else -term
        return result

    a, b = total(first, split), total(split + 1, last)
    if not {
        "=": a == b,
        "!=": a != b,
        "≠": a != b,
        ">": a > b,
        "<": a < b,
        "<=": a <= b,
        "≤": a <= b,
        ">=": a >= b,
        "≥": a >= b,
    }[operators[split]]:
        raise Unverified(
            "The equation does not reconcile. Recheck the operation, signs and fields."
        )


def _relationships(template, sources, bindings):
    order = iter(range(len(bindings)))
    tagged = _MARKER.sub(lambda _: f"\x00{next(order)}\x00", template)
    owners = {
        owner
        for keys, value, _ in bindings
        if value is not None
        for key in keys
        if (owner := sources.owner(key.partition(".")[0]))
    }
    facts = sources.facts
    if (
        len(facts["focus"]) == 1
        and not facts["focusReceipts"]
        and not facts["focusVehicles"]
        and owners
        and owners.isdisjoint(facts["focus"])
    ):
        raise Unverified(
            "All account figures belong to other drivers. Check the requested account "
            "or cite its figures as well when comparing."
        )
    if ".covered" in template:
        for block in re.split(r"\n\s*\n", tagged):
            keys = {
                key for index in _SLOT.findall(block) for key in bindings[int(index)][0]
            }
            sources.check_funding(keys)
    for sentence in re.split(r"[.!?;\n]", tagged):
        slots = list(_SLOT.finditer(sentence))
        for slot in slots:
            prefix = sentence[: slot.start()].rstrip()
            if prefix.endswith(("+", "−", "-")) and not (
                prefix[:-1].rstrip().endswith("\x00") or prefix.strip() == "-"
            ):
                raise Unverified("Do not change the sign of a supplied field.")
        _equation(sentence, slots, bindings)
        # A conjunction introduces a second subject only after a value.
        # "A and B together" remains a single comparison or combined sum.
        clauses = [sentence]
        if len(set(_CODE.findall(sentence)) & sources.accounts.keys()) > 1:
            clauses = re.split(
                r"(?<=\x00)[ ,]+(?:(?:and|et|but|mais|while|whereas|contre|versus|vs|tandis que|alors que) )?(?=(?:LBP-|D)\d+\b)",
                sentence,
                flags=re.IGNORECASE,
            )
        for clause in clauses:
            groups, inline = [], set()
            for index in _SLOT.findall(clause):
                keys, value, _ = bindings[int(index)]
                if value is None:
                    inline.update(keys)
                else:
                    groups.append(keys)
            named = set(_CODE.findall(clause)) & sources.accounts.keys()
            _check_statement(sources, clause, named, groups, inline)
            if not groups and not inline:
                continue
            sources.check_records(named, groups, inline)


def render(raw, payload, targets, *, sums=None, require_currency=False):
    lookup = evidence(payload["close"], targets)
    sources = Sources(payload["close"])
    bindings = []
    # The snapshot allowlist bounds the number of destinations. Keep every
    # distinct valid one, including extra links after a long reconciliation.
    numbers = {}

    def cite(ref):
        if ref not in targets:
            raise Unverified("Use only exact references in this scope.")
        number = numbers.setdefault(ref, len(numbers) + 1)
        return f"[{number}]"

    sum_sources = 0

    # Fleet category aliases have the same totals. Point to the underlying
    # set of charges even for sums involving more than one category.
    def specific_group(m):
        token = "reason-" + m[1]
        return token + "." if token in lookup else m[0]

    def insert(match):
        nonlocal sum_sources
        if match[3]:
            bindings.append(([match[3]], None, None))
            return cite(match[3])
        expression = re.sub(
            r"(?<![\w.-])view-(?:overview|downtime)\.chargesByReason\.([a-zA-Z]+)\.",
            specific_group,
            match[1],
        )
        # An account's activity and its trips view use the same aggregate.
        # Open the day-by-day proof directly when the operator follows a figure.
        expression = re.sub(
            r"(?<![\w.-])((?:LBP-|D)\d+)\.activity\.",
            lambda m: "trips-" + m[1] + "." if "trips-" + m[1] in lookup else m[0],
            expression,
        )
        if sums and expression in sums:
            expression = sums[expression]
            sum_sources += expression.count(",") + 1
            if sum_sources > 2000:
                raise Unverified("Use available ledger subtotals or fewer source rows.")
        value, refs = _compute(expression, lookup, match[2])
        keys = [key.rpartition(":")[2].strip() for key in re.split(r"[,|]", expression)]
        if expression.startswith("sum:"):
            sources.check_sum(keys)
        unit = (
            "percent"
            if expression.startswith("pct:")
            else _unit(keys[0].partition(".")[2], value, keys[0].partition(".")[0])
        )
        _check_quantity(match, keys, unit, require_currency)
        if unit == "money":
            _check_money_label(match, keys, sources)
        bindings.append((keys, value, unit))
        if not (sums and match[1] in sums):
            _check_claim(match, lookup)
        _check_reminder_total(match, value, payload)
        return (
            _format(value, payload["language"])
            + (match[2] or "")
            + " "
            + "".join(map(cite, refs))
        )

    template = _bind_echoed_day(raw["answer"].strip(), payload["question"], lookup)
    template = _bind_report_days(template, lookup)
    if require_currency:
        template = _bind_day_counts(template, sources)
    # A model can put the vehicle immediately before its outage path rather
    # than inside the binding. Only an explicit subject with a reporting
    # verb can supply the prefix. Ordinary scope, index and unit checks follow.
    template = re.sub(
        r"\b((V-[0-9]+) (?:recorded|logged|had|a enregistré|a effectué) )\{\{(outages\.[0-9]+\.[a-zA-Z.]+)\}\}",
        r"\1{{\2.\3}}",
        template,
    )
    if re.search(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\u202a-\u202e\u2060-\u206f]", template
    ):
        raise Unverified("Use plain visible text only.")
    if _SPELLED_AMOUNT.search(template):
        raise Unverified(
            "Use a ledger field for each amount. Do not spell out money in words."
        )
    if require_currency and _UNBOUND_COUNT.search(template):
        raise Unverified(
            "Use ledger fields for counts too. Do not spell counts in words. "
            "For a ranking, omit the count and rely on the listed codes."
        )
    if _WRONG_UNIT.search(template) or re.search(
        r"\}\}\s*(?:[kKmM]\b|millions?\b|billions?\b|milliards?\b|thousands?\b|milliers?\b)",
        template,
    ):
        raise Unverified(
            "Use unscaled FCFA and the ledger's sign for every monetary amount."
        )
    _check_contact(template, sources)
    _check_wave(template, payload["question"])
    if re.search(r"[+−-]\{\{|\}\}\{\{|\}\}[kKmM]\b", template):
        raise Unverified("Do not change the sign, scale or digits of a supplied value.")
    for label in _BALANCE.finditer(template):
        code = label["en"] or label["fr"]
        if label[3].strip() not in (code + ".balance", "abs:" + code + ".balance"):
            raise Unverified(
                "Use the named account's own balance field for its ledger balance."
            )
    for block in re.split(r"\n\s*\n", template):
        if not _MARKER.search(block):
            raise Unverified(
                "Cite a relevant [ref] in each paragraph, including refusals and limits."
            )
        literal = _MARKER.sub(" ", block)
        if any(
            targets.get(code, {}).get("type") not in ("driver", "vehicle")
            for code in _CODE.findall(literal)
        ):
            raise Unverified("Use only supplied codes.")
        remaining = _CODE.sub("", literal)
        if any(ch.isnumeric() or ch in "{}[]" for ch in remaining):
            raise Unverified(
                "Remove ALL literal figures, dates, list numbers and invalid brackets. Use {{ref.field}}."
            )
        for line in block.splitlines():
            named = {
                code
                for code in _CODE.findall(_MARKER.sub(" ", line))
                if targets.get(code, {}).get("type") == "driver"
            }
            if len(named) == 1:
                for code in re.findall(
                    r"\{\{\s*(?:abs:)?((?:LBP-|D)\d+)\.balance\s*\}\}", line
                ):
                    if code not in named:
                        raise Unverified(
                            "A balance must match the account named on that line."
                        )
    text = _MARKER.sub(insert, template)
    _relationships(template, sources, bindings)
    if require_currency:
        _check_record_counts(template, sources, numbers)
    # A value followed by an explicit reference to the same record needs only one button.
    text = re.sub(r"(\[\d+\])([.,]?)\s*\1(?!\d)", r"\1\2", text)
    for token in raw["links"]:
        if isinstance(token, str) and token in targets:
            cite(token)
    return text, list(numbers)
