"""Local WhatsApp rehearsal. No network, delivery receipts or posting rights."""

from .common import instant, require
from .contact import contact_plan
from .receipts import CASH, digest, references, surname_hints, words

OUT = {"reminder", "proof", "reply", "office"}
IN = {"claim", "cashCheck", "message", "dispute"}
REPLY_TEXT = (
    "Merci pour votre message. Notre équipe vérifie votre dossier. "
    "Aucun règlement n’est demandé."
)


def evidence_text(driver, plan, report):
    claim = any(
        q["kind"] == "claim" and q["key"] in plan["holds"] for q in report["issues"]
    )
    request = (
        "la référence du versement déclaré et une copie du reçu"
        if claim
        else "tout justificatif utile"
    )
    return (
        f"Bonjour {driver['name']}, votre dossier est en cours de vérification et le solde "
        f"reste provisoire. Pourriez-vous nous transmettre {request} ? "
        "Aucun règlement n’est demandé dans ce message. Merci. Équipe LBP"
    )


def record(state, report, data):
    code = data.get("driver", "")
    d = report["drivers"].get(code)
    private = data["channel"] == "direct"
    require(private or data["channel"] == "group", "Canal / Channel")
    require(d or (not private and not code), "Chauffeur / Driver")
    kind = data["kind"]
    text = data["text"].strip()
    require(private or kind != "dispute", "Privé / Private")
    if kind in OUT:
        require(private, "Privé / Private")
        plan = contact_plan(report)[code]
        if kind == "proof":
            require(
                d["balance"] > 0
                and plan["holds"]
                and not plan["waiting"]
                and text == evidence_text(d, plan, report),
                "Justificatifs uniquement / Evidence only",
            )
        elif kind == "office":
            # Ordinary updates can start a thread even on a settled account.
            require(
                not plan["holds"] and not plan["waiting"],
                "Contact suspendu / Contact on hold",
            )
        elif kind == "reply":
            incoming = next(
                (
                    m
                    for m in reversed(report["messages"])
                    if m["direct"] and m["driver"] == code and m["kind"] in IN
                ),
                None,
            )
            require(incoming, "Aucun message reçu / No incoming message")
            if plan["holds"] or plan["waiting"]:
                require(
                    text == REPLY_TEXT,
                    "Accusé de réception uniquement / Acknowledgement only",
                )
        else:
            require(plan["ready"], "Relance suspendue / Reminder on hold")
    else:
        require(kind in IN, "Type")
        require(len(text.splitlines()) == 1, "Une seule ligne / One line only")
    require(0 < len(text) <= (1600 if kind in OUT else 500), "Message")
    row = dict(
        at=report["cutoff"],
        kind=kind,
        direct=private,
        driver=code,
        text=text,
        identity=digest(d["name"]) if d else "",
    )
    if kind == "reply":
        # Multiple acknowledgements can have identical text at the same close.
        row["replyTo"] = incoming["id"]
    history = state.setdefault("messages", [])
    require(
        row not in history, "Simulation déjà enregistrée / Simulation already saved"
    )
    history.append(row)
    return f"WhatsApp · {kind} · {code or 'Ops'}"


def timeline(chat, simulated, drivers, issues, issue, links, stop):
    """Attach context after receipt processing so simulated text cannot fund anything."""
    cases = {q["evidence"]: q for q in issues if q.get("canLink")}
    receipts = {
        proof: "WA-" + str(row["source"]) for row in CASH for proof in row["evidence"]
    }
    result = []
    for line, (_, stamp) in chat.items():
        sender, sep, body = line.partition(" - ")[2].partition(": ")
        q = cases.get(line, {})
        result.append(
            dict(
                id=digest(line)[:24],
                at=stamp[:16],
                sender=sender if sep else "",
                text=body if sep else sender,
                direct=False,
                simulated=False,
                case=q.get("key", ""),
                receipt=receipts.get(line, ""),
                driver=q.get("driver", ""),
                kind=q.get("kind", "group"),
            )
        )
    seen, incoming = set(), {}
    for row in simulated:
        key = digest(row)[:24]
        code, kind, private = row["driver"], row["kind"], row["direct"]
        require(
            key not in seen
            and kind in IN | OUT
            and type(private) is bool
            and (private or kind not in OUT | {"dispute"})
            and (not private or code)
            and (
                kind != "reply" or code in incoming and row["replyTo"] == incoming[code]
            )
            and 0 < len(row["text"].strip()) <= (1600 if kind in OUT else 500)
            and (kind in OUT or len(row["text"].splitlines()) == 1)
            and instant(row["at"]) <= stop,
            "WhatsApp",
        )
        seen.add(key)
        if code:
            require(
                code in drivers and digest(drivers[code]["name"]) == row["identity"],
                f"WhatsApp · {code} · Vérifier le profil / Check driver identity",
            )
        sender = (
            ("LBP" if kind in OUT else code)
            if private
            else ("Caisse Bureau" if kind == "cashCheck" else "Ops Yopougon")
        )
        case = ""
        owner = code
        if kind in IN:
            case = "sim-" + key
            body = row["text"]
            if private:
                # Only the ops group uses name hints and manual case routing.
                # Neither a reference in the text nor a link can reroute a private reply.
                incoming[code] = key
                require(case not in links, "Privé / Private")
            else:
                refs, malformed = references(body)
                hints = sorted(
                    (refs & drivers.keys()) | surname_hints(words(body), drivers)
                )
                owner = code or (hints[0] if len(hints) == 1 and not malformed else "")
                owner = links.get(case, owner)
            proof = (
                f"Simulation · {row['at'].replace('T', ' ')} GMT · {sender} · {body}"
            )
            q = issue(case, kind, owner if owner in drivers else "", proof)
            q["canLink"] = not private
            if not private and hints and not q["driver"]:
                q["affected"] = hints
        result.append(
            dict(
                id=key,
                at=row["at"],
                sender=sender,
                text=row["text"],
                direct=private,
                driver=owner if owner in drivers else "",
                simulated=True,
                kind=kind,
                case=case,
                receipt="",
            )
        )
    return sorted(result, key=lambda m: m["at"])
