"""Management reports generated from the same dated results as the CSVs."""

from .contact import contact_plan


def markdown(r, lang):
    fr = lang == "fr"

    def t(f, e):
        return f if fr else e

    def number(n):
        text = f"{n:,.2f}" if isinstance(n, float) else f"{n:,}"
        return text.replace(",", " ").replace(".", ",") if fr else text

    def money(n):
        return number(n) + t(" FCFA", " XOF")

    def table(heading, rows):
        return (
            ["| " + " | ".join(heading) + " |", "|" + "---|" * len(heading)]
            + ["| " + " | ".join(map(str, row)) + " |" for row in rows]
            + [""]
        )

    accounts = list(r["drivers"].values())
    debts = sorted(
        [a for a in accounts if a["balance"] > 0], key=lambda a: -a["balance"]
    )
    credit = sum(max(-a["balance"], 0) for a in accounts)
    total = sum(a["balance"] for a in debts)
    posted = [
        p for p in r["payments"] if p["driver"] and p["kind"] in ("payment", "refund")
    ]
    waiting = [
        p
        for p in r["payments"]
        if p["kind"] == "pending"
        or (not p["driver"] and p["kind"] in ("payment", "refund", "deposit"))
    ]

    def collected(day):
        return sum(p["amount"] for p in posted if p["at"].startswith(day))

    plans = contact_plan(r)
    kinds = {q["key"]: q["kind"] for q in r["issues"]}

    def action(d):
        plan = plans[d["code"]]
        issues = {kinds[key] for key in plan["cases"]}
        if plan["waiting"]:
            return t("Rappeler le ", "Follow up on ") + d["followUp"]["date"]
        if "claim" in issues:
            return t("Demander le reçu Wave", "Request Wave proof")
        if "disputed" in issues:
            return t("Vérifier garage et courses", "Check garage and trips")
        if plan["holds"]:
            return t("Vérifier avant relance", "Verify before contact")
        if d["status"] == "left":
            return t("Négocier un échéancier", "Agree an exit plan")
        if "illness" in issues:
            return t("Discuter de la reprise", "Discuss return to work")
        return t("Préparer la relance", "Prepare reminder")

    def instructions():
        ready = [d for d in debts if plans[d["code"]]["ready"]]
        amount = money(sum(d["balance"] for d in ready))
        checks = [
            d["code"] + " · " + action(d)
            for d in debts
            if not plans[d["code"]]["ready"]
        ]
        line = t(
            f"Relances possibles pour {len(ready)} comptes, soit {amount}. Aucun envoi automatique.",
            f"Reminders available for {len(ready)} accounts totaling {amount}. No messages are sent.",
        )
        return "\n".join([line, "", *("- " + entry for entry in checks)]).rstrip()

    off = [v for v, c in r["cars"].items() if c["offline"]]
    head = t("Point du matin", "Morning close")
    lines = [
        f"# Rive · {head}",
        "",
        f"**Abidjan · {r['cutoff'].replace('T', ' ')} GMT**",
        "",
        t(
            f"**{len(debts)} chauffeurs doivent {money(total)}.** Les avoirs de {money(credit)} restent séparés.",
            f"**{len(debts)} drivers owe {money(total)}.** Keep {money(credit)} in credit separate.",
        ),
        "",
        instructions(),
        "",
    ]
    lines += table(
        [t("Indicateur", "Measure"), t("Résultat", "Result")],
        [
            [
                t("Encaissé hier", "Collected yesterday") + " · " + r["end"],
                money(collected(r["end"])),
            ],
            [t("Depuis minuit", "Since midnight"), money(collected(r["cutoff"][:10]))],
            [
                t("À l’arrêt selon le registre", "Off road per log"),
                ", ".join(off) or "0",
            ],
            [
                t("En attente", "Pending"),
                money(sum(max(0, x["amount"]) for x in waiting)),
            ],
            *(
                [
                    [
                        t("Remboursements à relier", "Unlinked refunds"),
                        money(sum(max(0, -x["amount"]) for x in waiting)),
                    ]
                ]
                if any(x["amount"] < 0 for x in waiting)
                else []
            ),
            [
                t("Report net", "Net opening"),
                money(sum(a["opening"] for a in accounts)),
            ],
            [
                t("Journées dues", "Charges"),
                money(sum(a["expected"] for a in accounts)),
            ],
            [t("Versements nets", "Assigned after refunds"), money(collected(""))],
            [
                t("Cautions séparées", "Separate deposits"),
                money(sum(a["deposit"] for a in accounts)),
            ],
            [t("Solde net", "Net balance"), money(total - credit)],
        ],
    )
    for p in waiting:
        lines += [
            f"- {p['at'][:10]} · {p['name']} · `{p['id']}` · {money(p['amount'])}"
        ]
    lines += ["", "## " + t("Priorités", "Follow-up"), ""]
    lines += table(
        [
            "Code",
            t("Chauffeur", "Driver"),
            t("Solde", "Balance"),
            t("Jours", "Days"),
            "Action",
        ],
        (
            [
                a["code"],
                a["name"],
                number(a["balance"]),
                number(a["behind"]) if a["behind"] is not None else "—",
                action(a),
            ]
            for a in debts
        ),
    )
    lines += [
        "## " + t("Tous les comptes", "All accounts"),
        "",
        t(
            "Le solde est le report plus les charges moins les versements nets. Un solde négatif indique un avoir.",
            "Balance equals opening plus charges less assigned receipts after refunds. Negative balances are credits.",
        ),
        "",
    ]
    lines += table(
        [
            "Code",
            t("Chauffeur", "Driver"),
            t("Report", "Opening"),
            t("Charges", "Charges"),
            t("Reçu", "Received"),
            t("Solde", "Balance"),
            t("Jours", "Days"),
            t("Caution", "Deposit"),
        ],
        (
            [
                a["code"],
                a["name"],
                *[
                    number(a[k]) if a[k] is not None else "—"
                    for k in (
                        "opening",
                        "expected",
                        "received",
                        "balance",
                        "behind",
                        "deposit",
                    )
                ],
            ]
            for a in accounts
        ),
    )
    lines += [
        f"[{t('Hypothèses et litiges', 'Assumptions and disputes')}](../docs/assumptions-{lang}.md) · [{t('Imputations', 'Allocation detail')}](allocations.csv) · [{t('Contrôles', 'Checks')}](exceptions.csv)",
        "",
    ]
    return "\n".join(lines)
