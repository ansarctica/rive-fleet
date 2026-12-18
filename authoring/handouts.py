"""Print the short guides and the assessment snapshots with local fonts in Chrome."""

import csv
from html import escape
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CSS = """
@font-face{font-family:Inter;font-weight:400;src:url(part-a/fonts/Inter-400.woff2)}
@font-face{font-family:Inter;font-weight:600;src:url(part-a/fonts/Inter-600.woff2)}
@font-face{font-family:Inter;font-weight:700;src:url(part-a/fonts/Inter-700.woff2)}
@page{size:A4;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
body{--ink:#122e28;--green:#00664c;--line:#c8dad1;--mild:#536c63;
font:400 14.5px/1.40 Inter,sans-serif;letter-spacing:-.19px;color:var(--ink);
font-variant-numeric:tabular-nums;-webkit-print-color-adjust:exact;print-color-adjust:exact}
article{width:210mm;height:296.8mm;background:#fdfdf9;position:relative;padding:38px 48px}
header,footer,header b{display:flex;align-items:center}
header,footer{justify-content:space-between}
header{border-bottom:1.6px solid var(--ink);padding-bottom:15px}
header b{gap:9px;font-size:24px;letter-spacing:-1.2px}
header small,aside b,th,.strap,h2 em{font-size:11.6px;font-weight:700;letter-spacing:1.1px;text-transform:uppercase;color:var(--green)}
footer{position:absolute;bottom:33px;left:48px;right:48px;border-top:1px solid var(--line);padding-top:11px;font-size:12.5px;color:var(--mild)}
h1{font-size:39px;letter-spacing:-1.6px;line-height:1.1;margin:25px 0 10px}
.lead{font-size:16.5px;line-height:1.42;max-width:683px}
.strip{display:grid;grid-template-columns:repeat(3,1fr);color:white;background:#0a473b;border-radius:8px;margin:18px 0;padding:14px 18px 15px}
.strip div{padding-left:21px;border-left:1px solid #547b70}
.strip div:first-child{padding-left:0;border:0}
.strip b{display:block;letter-spacing:-.9px;font-size:25px;line-height:1.3}
.strip span{color:#def5eb;font-size:13px}
section{padding:12px 0;display:grid;grid-template-columns:49px 1fr;border-top:1px solid var(--line)}
section:first-of-type{border-top:0;padding-top:3px}
h2{font-size:19px;letter-spacing:-.55px;margin-bottom:5px}
.num{color:var(--green);font-size:17px;font-weight:700;padding-top:2px}
p{color:#28423b} strong{color:#123e32;font-weight:600}
aside{background:#e3f2eb;border-radius:7px;padding:14px 18px;font-size:14.3px;line-height:1.45}
aside b{display:block;margin-bottom:5px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{font-size:10.7px;letter-spacing:.4px;font-weight:700}
td,th{padding:3px 6px;text-align:right;white-space:nowrap;border-bottom:1px solid #d8e3da}
td:first-child,th:first-child,td:nth-child(2),th:nth-child(2){text-align:left}
td:first-child{font-size:12px;padding-left:4px;color:var(--mild)}
td:nth-child(6){font-weight:700}
.owing td:nth-child(6){color:#922f19;background:#fbeddf}
.credit td:nth-child(6){color:#00634c;background:#dff1e9}
.sample h1{font-size:34px;margin:22px 0 7px}
.sample .lead{font-size:14.7px}
.sample .strip{margin:15px 0 11px;padding-top:10px;padding-bottom:10px}
.sample aside{margin-top:15px;font-size:13.3px;padding:11px 15px}
.sample .math{font-size:13.4px;margin-top:12px;line-height:1.5}
"""
GUIDE = {
    "fr": (
        "Le point de 8 h à Abidjan",
        "Ouvrez la <strong>Vue d’ensemble</strong>. Repérez qui doit payer et qui a besoin d’une vérification. La date affichée fixe la clôture, même si votre ordinateur indique une autre date.",
        [
            ("321 000", "FCFA dus par 9 chauffeurs"),
            ("220 000", "7 relances possibles"),
            ("101 000", "2 soldes à vérifier"),
        ],
        [
            (
                "Contrôler les fichiers avant de les accepter",
                "Dans <strong>Données → Sauvegarder</strong>, gardez une copie du registre. Choisissez <strong>Actualiser les fichiers</strong>, puis <strong>Prévisualiser</strong>. Vérifiez la période, les lignes retirées et les soldes d’ouverture et de clôture du relevé Wave. En cas d’écart inexpliqué, annulez et demandez le relevé complet.",
            ),
            (
                "Rapprocher Wave et la caisse",
                "Comptez les versements reçus jusqu’à 8 h et les journées dues jusqu’à hier. Cherchez le numéro de reçu dans <strong>Versements</strong> avant de choisir <strong>Saisir un reçu</strong>. Gardez les cautions à part. Une correction remplace le montant initial. Ne saisissez jamais les deux.",
            ),
            (
                "Résoudre les doutes avant de relancer",
                "Dans <strong>À vérifier</strong>, comparez le reçu au relevé. Laissez les 11 000 FCFA de Tanoh en attente sans preuve. Pour une panne, croisez la fiche du garage et les courses Yango. Une journée sans course ne suffit pas pour annuler la charge.",
            ),
            (
                "Lire le compte et préparer le bon message",
                "Ouvrez un solde, puis une date pour retrouver les versements affectés. <strong>Relancer</strong> prépare un brouillon en français. <strong>Vérifier</strong> demande un justificatif. Contrôlez le code, le montant et les derniers reçus avant de copier le texte. Aucun message ne part automatiquement.",
            ),
            (
                "Partager le point du jour",
                "Dans <strong>Rapport du jour</strong>, relevez les encaissements de la veille, les impayés, les plus gros soldes, les véhicules à l’arrêt et les versements en attente. Désignez qui vérifie chaque écart, puis imprimez le rapport et sauvegardez le registre.",
            ),
        ],
        "Exemple du 22 février 2027",
        "Demandez le reçu Wave à Ouattara (LBP-05). Vérifiez la panne de Kra (LBP-18) avec le garage et l’exploitation. Pour Koffi (LBP-09), parti le 10 février, convenez d’un échéancier sur les 85 000 FCFA restants.",
    ),
    "en": (
        "The 08:00 close in Abidjan",
        "Open <strong>Overview</strong> to see who owes money and which accounts need evidence first. The date in the header sets the cutoff, even if your computer shows a different date.",
        [
            ("321,000", "FCFA due from 9 drivers"),
            ("220,000", "7 eligible for a draft"),
            ("101,000", "2 balances to check"),
        ],
        [
            (
                "Check files before accepting them",
                "Choose <strong>Data → Back up</strong>. Select <strong>Update files</strong>, then <strong>Preview</strong>. Check the period, removed rows and both the opening and closing balances against Wave. If you cannot explain a difference, cancel the update and request a complete statement.",
            ),
            (
                "Reconcile Wave and office cash",
                "Include receipts through 08:00 and daily charges through yesterday. Search <strong>Payments</strong> for the receipt number before using <strong>Add receipt</strong>. Keep security deposits separate. A cash correction replaces the original amount. Never post both.",
            ),
            (
                "Resolve doubts before requesting payment",
                "In <strong>Review</strong>, compare the receipt with the statement. Keep Tanoh’s 11,000 FCFA unassigned until there is proof. For a breakdown, compare the garage record with Yango trips. A day without trips alone cannot justify a waiver.",
            ),
            (
                "Trace the balance and choose the right draft",
                "Open an account and select a date to see which payments covered it. <strong>Draft reminder</strong> prepares a French payment request. <strong>Verify</strong> asks for evidence. Check the driver code, amount and latest receipts before copying the draft. Nothing is sent automatically.",
            ),
            (
                "Share the morning report",
                "Open <strong>Daily report</strong>. Read yesterday’s collections, total overdue, largest balances, vehicles off the road and unresolved payments. Assign someone to investigate each exception. Print the report and back up the ledger.",
            ),
        ],
        "Sample close · 22 February 2027",
        "Ask Ouattara (LBP-05) for the Wave receipt. Check Kra’s breakdown (LBP-18) with the garage and dispatch. For Koffi (LBP-09), who left on 10 February, agree a repayment plan for the remaining 85,000 FCFA.",
    ),
}


def strip(values):
    return (
        '<div class="strip">'
        + "".join(f"<div><b>{n}</b><span>{why}</span></div>" for n, why in values)
        + "</div>"
    )


def guide(lang):
    title, intro, figures, steps, label, example = GUIDE[lang]
    return (
        f'<h1>{title}</h1><p class="lead">{intro}</p>'
        + strip(figures)
        + "".join(
            f'<section><div class="num">0{i}</div><div><h2>{h}</h2><p>{p}</p></div></section>'
            for i, (h, p) in enumerate(steps, 1)
        )
        + f"<aside><b>{label}</b>{example}</aside>"
    )


def snapshot(lang):
    fr = lang == "fr"

    def num(n):
        x = f"{int(n):,}".replace("-", "−")
        return x.replace(",", " ") if fr else x

    with (ROOT / "results/balances.csv").open(encoding="utf-8-sig") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: -int(r["balance_xof"]))
    keys = ["opening_xof", "expected_xof", "received_xof", "balance_xof", "deposit_xof"]
    # This is a historical snapshot. Do not print it from a changed tariff or altered population.
    assert len(rows) == 22 and [sum(int(r[k]) for r in rows) for k in keys] == [
        85000,
        4188000,
        3982000,
        291000,
        200000,
    ]
    assert sum(max(0, int(r["balance_xof"])) for r in rows) == 321000
    title = "9 chauffeurs doivent 321 000 FCFA" if fr else "9 drivers owe 321,000 FCFA"
    lead = (
        "Abidjan · 22 février 2027 à 8 h GMT · 0 véhicule à l’arrêt selon le registre"
        if fr
        else "Abidjan · 22 February 2027 at 08:00 GMT · 0 vehicles still off the road per log"
    )
    figures = (
        [
            ("0", "Encaissé hier, dimanche"),
            ("14 000", "Reçus ce matin à 7 h 41"),
            ("11 000", "En attente · Tanoh"),
        ]
        if fr
        else [
            ("0", "Collected yesterday, Sunday"),
            ("14,000", "Received today at 07:41"),
            ("11,000", "Unmatched · Tanoh"),
        ]
    )
    cols = (
        ["Code", "Chauffeur", "Report", "Dû fév.", "Reçu", "Solde", "Jours", "Caution"]
        if fr
        else [
            "Code",
            "Driver",
            "Opening",
            "Charges",
            "Paid",
            "Balance",
            "Days",
            "Deposit",
        ]
    )
    result = [
        f'<h1>{title}</h1><p class="lead">{lead}</p>',
        strip(figures),
        "<table><thead><tr>"
        + "".join(f"<th>{x}</th>" for x in cols)
        + "</tr></thead><tbody>",
    ]
    for r in rows:
        bal = int(r["balance_xof"])
        kind = "owing" if bal > 0 else "credit" if bal < 0 else ""
        days = f"{float(r['days_behind']):.2f}"
        numbers = [num(r[k]) for k in keys]
        numbers.insert(4, days.replace(".", ",") if fr else days)
        result.append(
            f'<tr class="{kind}">'
            + "".join(
                f"<td>{escape(col)}</td>" for col in [r["driver"], r["name"]] + numbers
            )
            + "</tr>"
        )
    result.append("</tbody></table>")
    if fr:
        result.append("""<p class="math"><strong>Solde net</strong> &nbsp; 85 000 de report + 4 188 000 dus − 3 982 000 reçus = 291 000 FCFA.<br>Les 321 000 FCFA à recouvrer et l’avoir de 30 000 FCFA restent distincts. Les cautions sont exclues. Les jours de retard correspondent au solde positif divisé par le tarif journalier.</p>
        <aside><b>Priorités du matin</b>Préparer 7 relances pour 220 000 FCFA, dont un échéancier pour Koffi. Suspendre les demandes de paiement pour Ouattara (reçu Wave à obtenir) et Kra (panne à vérifier). Laisser le versement de Tanoh du 13 février en attente.</aside>""")
    else:
        result.append("""<p class="math"><strong>Net balance</strong> &nbsp; 85,000 opening + 4,188,000 charges − 3,982,000 received = 291,000 FCFA.<br>Keep the 321,000 due and the 30,000 credit separate. Deposits are excluded. Days behind equal the positive balance divided by the daily rate.</p>
        <aside><b>Morning priorities</b>Prepare 7 drafts for 220,000 FCFA, including a repayment plan for Koffi. Hold payment requests for Ouattara (obtain Wave proof) and Kra (check the disputed breakdown). Leave Tanoh’s 13 February transfer unassigned.</aside>""")
    return "".join(result)


def build():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(offline=True)
        page.emulate_media(media="print")
        for lang in ("en", "fr"):
            for name, content, en, fr in [
                ("quick", guide, "Daily operations", "Fiche pratique"),
                ("sample", snapshot, "Morning report", "Rapport du jour"),
            ]:
                heading = fr if lang == "fr" else en
                note = (
                    "Exemple fictif · 22 février 2027 · Montants en FCFA"
                    if lang == "fr"
                    else "Fictional fleet · 22 February 2027 · All amounts in FCFA"
                )
                html = f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>Rive | {heading}</title>
                <style>{CSS}</style><article class="{name}"><header><b><img alt="" width="25" src="../app/static/mark.svg"> Rive</b><small>Abidjan &nbsp; / &nbsp; {heading}</small></header>
                <main>{content(lang)}</main><footer>{note}<strong>01 &nbsp; / &nbsp; 01</strong></footer></article></html>"""
                path = DOCS / f"{name}-{lang}.html"
                path.write_text(html, encoding="utf-8")
                page.goto(path.as_uri())
                page.evaluate("document.fonts.ready")
                gap = page.evaluate("""() => {
                    if(!document.images[0].naturalWidth || !document.fonts.check('700 15px Inter')) throw Error('Missing asset')
                    if(document.querySelector('main').scrollWidth>document.querySelector('main').clientWidth+1) throw Error('Overflow')
                    return Math.floor(document.querySelector('footer').getBoundingClientRect().top-document.querySelector('main').getBoundingClientRect().bottom)
                }""")
                print(name, lang, "bottom gap", gap, flush=True)
                page.pdf(
                    path=path.with_suffix(".pdf"),
                    prefer_css_page_size=True,
                    print_background=True,
                    tagged=True,
                    outline=True,
                )
                assert gap >= 10
        browser.close()


if __name__ == "__main__":
    build()
