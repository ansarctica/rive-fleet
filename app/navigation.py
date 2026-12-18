"""Navigation choices for a single read-only Ask Rive snapshot.

The model sees coded references and descriptions. Only the server retains
record keys. Browser actions live in ai-links.js and are never model output.
"""

import re

FLEET_VIEWS = {
    "overview": "Fleet overview and overdue worklist",
    "ready": "Overdue accounts eligible for reminders",
    "verify": "Overdue accounts blocked by evidence checks",
    "later": "Overdue accounts with a scheduled contact pause",
    "drivers": "All driver accounts",
    "overdue": "Drivers with a positive balance",
    "settled": "Drivers with a zero balance",
    "credit": "Drivers with a credit balance",
    "payments": "Payments grouped by date, with date range filters",
    "wave": "Wave statement entries",
    "cash": "Cash and office receipts",
    "partial": "Individual receipts smaller than the applicable daily rate",
    "deposits": "Security deposits",
    "unassigned": "Entries awaiting identification or allocation",
    "yesterday": "Matched payments and refunds from the previous day",
    "cars": "Vehicles, assignments and daily rates",
    "downtime": "Vehicles with reported downtime",
    "offRoad": "Off-road or unconfirmed vehicles",
    "insurance": "Vehicles with expired, expiring or unknown insurance",
    "inbox": "Private conversation inbox",
    "unanswered": "Private conversations needing a reply",
    "inboxReview": "Private conversations with a pending review",
    "group": "Internal operations WhatsApp group",
    "review": "Open review cases",
    "reviewed": "Resolved review cases",
    "data": "Source files, Wave reconciliation, fees and local change log",
    "collections": "Collections chart, today, yesterday and period totals",
    "summary": "Daily management report preview",
    "calendar": "Historical sample replay calendar",
    "search": "Search by driver, plate, amount or receipt",
    "help": "Quick guide",
}

ACCOUNT_VIEWS = {
    "statement": "French driver statement preview",
    "history": "Payment history",
    "trips": "Yango activity, trips, hours and gross fares",
    "ownership": "Illustrative vehicle ownership terms and progress",
    "chat": "Private WhatsApp conversation",
    "followUp": "Existing follow-up date and note",
}

# What only the manager can do, and the button that does it. The labels are the
# ones on screen, so an answer can name a real control. Refs say what to link.
TASKS = {
    "Enter cash or another office receipt missing from the files": (
        "view-payments",
        "Saisir un reçu / Add receipt",
    ),
    "Enter a whole day of the cash register": (
        "view-data",
        "Importer la caisse / Import cash register",
    ),
    "Load new Wave, Yango or fleet files": (
        "view-data",
        "Actualiser les fichiers / Update files",
    ),
    "Log a breakdown, maintenance or other downtime": (
        "view-cars",
        "Saisir un arrêt / Log downtime",
    ),
    "Print or save the daily report": (
        "view-summary",
        "Rapport du jour / Daily report",
    ),
    "Back up the ledger": ("view-data", "Sauvegarder / Back up"),
    "Find a driver's phone number": ("CODE", "shown at the top of the account"),
    "Read, copy or send a reminder": ("draft-CODE", ""),
    "Postpone contact": ("CODE", "Planifier un suivi / Schedule follow-up"),
    "Write to a driver": ("chat-CODE", ""),
    "Give a driver access to the driver app": (
        "CODE",
        "Accès chauffeur / Driver access",
    ),
    "Decide a review or add a note to it": ("the case", ""),
    "Correct, reassign or suspend a payment": (
        "the receipt",
        "Corriger ou suspendre / Amend or hold",
    ),
}


def requested_views(question, tokens, targets):
    """Supplement a cited record with an explicitly requested navigation link.

    Add destinations after the numbered references so the evidence attached
    to each sentence stays exactly where the renderer put it.
    """
    # An unrelated mention of the operations group is not a request to
    # include it. Limit automatic additions to the request itself.
    requests = re.findall(
        r"\b(?:links?|show|open|liens?|montrez?|affichez?|ouvrez?|citez?)\b"
        r"([^.!?;\n]*)",
        question,
        re.IGNORECASE,
    )
    if not requests:
        return []
    wanted = []
    if any(re.search(r"\b(?:group|groupe)\b", req, re.IGNORECASE) for req in requests):
        wanted.append("view-group")
    if any(
        re.search(r"\b(?:Yango|trips|courses)\b", req, re.IGNORECASE)
        for req in requests
    ):
        # A vehicle can have different drivers. Require one cited account.
        accounts = [t for t in tokens if targets[t]["type"] == "driver"]
        if len(accounts) == 1:
            wanted.append("trips-" + accounts[0])
    return [t for t in wanted if t in targets and t not in tokens]


def add_navigation(facts, targets, report, driver):
    """Extend a prepared snapshot without widening its account scope."""
    facts["tasks"] = {
        task: (where + (f" · {label}" if label else ""))
        for task, (where, label) in TASKS.items()
        if not driver or not where.startswith("view-")
    }
    guide = facts["navigation"] = {}
    later = False
    for row in facts["accounts"]:
        code = row["code"]
        key = targets[code]["id"]
        if driver and key != driver:
            continue
        account = report["drivers"][key]
        follow = account.get("followUp")
        if follow and follow["status"] == "waiting" and account["balance"] > 0:
            later = True
        for kind, label in ACCOUNT_VIEWS.items():
            if kind == "followUp" and not follow:
                continue
            token = f"{kind}-{code}"
            guide[token] = f"{code} · {label}"
            targets[token] = {"type": kind, "id": key}

    if driver:
        return
    for key, label in FLEET_VIEWS.items():
        if key == "later" and not later:
            continue
        token = "view-" + key
        guide[token] = label
        targets[token] = {"type": "view", "id": key}

    for reason in facts.get("chargesByReason", {}):
        if re.fullmatch(r"[a-zA-Z]+", reason):
            token = "reason-" + reason
            guide[token] = "All service days grouped under " + reason
            targets[token] = {"type": "reason", "id": reason}

    # A fleet day shows receipts by transaction date, distinct from the
    # allocations funding an individual driver's charge for the same date.
    for day in facts["collectionsByDay"]:
        token = f"day-{day}"
        guide[token] = f"Fleet collections and charges on {day}"
        targets[token] = {"type": "day", "id": day}
