const $ = (s) => document.querySelector(s);
const sim = location.pathname === "/sim" || location.search === "?sim",
  api = "/api";
if (location.search === "?demo") history.replaceState(null, "", location.pathname + location.hash);
let en = localStorage.lang === "en",
  R,
  D,
  P,
  C,
  Q,
  page,
  search = "",
  filter = 0,
  period = 21,
  toastTime,
  activeDriver,
  preview;
const t = (fr, eng) => (en ? eng : fr);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const ic = (k) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${icons[k] || icons.Info}</svg>`;
const act = (a, x = "", cls = "", title = "") =>
  `<button type="button" data-act="${esc(a)}" class="${cls}" ${title ? `title="${esc(title)}" aria-label="${esc(title)}"` : ""}>${x}</button>`;
const btn = (a, i, x, cls = "") => act(a, ic(i) + x, "btn " + cls);
const tag = (s, c = "") => `<span class="tag ${c}">${esc(s)}</span>`;
const sq = (i, c = "") => `<span class="sq ${c}">${ic(i)}</span>`;
const num = (n) =>
  Number(n)
    .toLocaleString(en ? "en-US" : "fr-FR")
    .replaceAll("\u202f", "\u00a0");
const money = (n) => num(n) + " FCFA";
const day = (s, opt = { day: "numeric", month: "short" }) =>
  s === "opening"
    ? t("Report", "Opening")
    : s === "credit"
      ? t("Avoir", "Credit")
      : s?.includes("-") && /^\d{4}-/.test(s)
        ? new Date(s.slice(0, 10) + "T00:00:00Z").toLocaleDateString(en ? "en-GB" : "fr-FR", {
            timeZone: "UTC",
            ...(R?.start.slice(0, 4) !== R?.end.slice(0, 4) ? { year: "numeric" } : {}),
            ...opt,
          })
        : esc(s);
const line = (a, b) => `<div class="spread listrow"><span>${a}</span><b class="break">${b}</b></div>`;
const panel = (x, cls = "") => `<div class="panel ${cls}">${x}</div>`;
const info = (title, sub = "", extra = "") =>
  `<div class="shead"><div><h2>${title}</h2>${sub ? `<small>${sub}</small>` : ""}</div>${extra}</div>`;
const tabs = (key, labels, selected) =>
  `<div class="tabs">${labels.map((x, i) => `<button type="button" data-act="${key}:${i}" aria-pressed="${i === selected}" class="${i === selected ? "on" : ""}">${x}</button>`).join("")}</div>`;
const lang = () => tabs("lang", ["FR", "EN"], +en);
const brand = () => `<div class="brand"><img src="/mark.svg" alt="">Rive</div>`;
const empty = () => `<div class="empty">${t("Aucun résultat", "No results")}</div>`;
const table = (heads, rows, cls = "") =>
  rows.length
    ? `<div class="scroll"><table class="${cls}"><thead><tr>${heads.map((x) => `<th class="${x.startsWith(">") ? "num" : ""}">${x.replace(/^>/, "")}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`
    : empty();
const tr = (action, cells) =>
  `<tr ${action ? `tabindex="0" data-act="${esc(action)}"` : ""}>${cells.map((v) => `<td class="${String(v).startsWith("~") ? "num" : ""}">${String(v).replace(/^~/, "")}</td>`).join("")}</tr>`;
const name = (d, vehicle = false) =>
  `<div class="cell"><span class="avatar ${["blue", "amber", "purple", "green"][parseInt(d.code.slice(-2)) % 4]}">${esc(
    d.name
      .split(" ")
      .slice(0, 2)
      .map((s) => s[0])
      .join(""),
  )}</span><span><b>${esc(d.name)}</b><small>${esc(d.code)}${vehicle && d.vehicle ? " · " + esc(d.vehicle) : ""}${d.status === "left" ? " · " + t("Parti", "Left") : d.status === "planned" ? " · " + t("À venir", "Upcoming") : ""}</small></span></div>`;
const payment = (id) => P.find((p) => p.id === id);
const debts = () => D.filter((d) => d.balance > 0).sort((a, b) => b.balance - a.balance);
const sum = (items, fn) => items.reduce((a, x) => a + fn(x), 0);
const collected = (p) => p.driver && ["payment", "refund"].includes(p.kind);
const unknown = () =>
  P.filter(
    (p) => p.kind === "pending" || (!p.driver && ["payment", "refund", "deposit"].includes(p.kind)),
  );
const pendingRefunds = () => sum(unknown(), (p) => Math.max(0, -p.amount));
const openQ = () => Q.filter((i) => !i.decision);
const relates = (q, code) => R.contact[code].cases.includes(q.key);
const holds = (code) => Q.filter((q) => R.contact[code].holds.includes(q.key));
const checkLabel = () => t("Vérifier", "Verify");
const behind = (d) => (d.behind == null ? "—" : num(d.behind));
const labels = () => ({
  processing: t("Confirmation Wave en attente", "Awaiting Wave confirmation"),
  assignment: t("Affectation manquante", "Assignment gap"),
  tripFeed: t("Courses non fournies", "Missing trip feed"),
  pending: t("En attente", "On hold"),
  refundLink: t("Remboursement à relier", "Unlinked refund"),
  cashProof: t("Justificatif de caisse modifié", "Changed till evidence"),
  held: t("Reçu suspendu", "Receipt on hold"),
  purpose: t("Motif à préciser", "Check purpose"),
  timing: t("Date de caution à vérifier", "Check deposit timing"),
  dispute: t("Contestation", "Dispute"),
  reply: t("Réponse", "Reply"),
  message: t("Message à trier", "New message"),
  importChange: t("Clôture modifiée", "Revised close"),
  wallet: t("Écart Wave", "Wave discrepancy"),
  approved: t("Exonération approuvée", "Approved waiver"),
  void: t("Annulé", "Void"),
  daily: t("Jour dû", "Chargeable"),
  opening: t("Report", "Opening"),
  free: t("Jour exonéré", "Free weekday"),
  sunday: t("Jour gratuit", "Free day"),
  partial: t("Entretien partiel", "Part day"),
  company: t("Fourrière · exonéré", "Impound · waived"),
  garage: t("Panne · exonéré", "Repair · waived"),
  fault: t("Responsabilité du chauffeur", "Driver at fault"),
  unknown: t("À vérifier", "Check log"),
  disputed: t("Panne contestée", "Disputed breakdown"),
  claim: t("Versement non confirmé", "Unconfirmed payment"),
  unmatched: t("Paiement non identifié", "Unidentified payment"),
  conflict: t("Code contradictoire", "Conflicting driver code"),
  proxy: t("Paiement par un tiers", "Third-party payer"),
  plate: t("Identifiant Yango absent", "Missing Yango ID"),
  refund: t("Remboursement", "Refund"),
  duplicate: t("Doublon écarté", "Duplicate skipped"),
  illness: t("Absence personnelle", "Personal absence"),
  reference: t("Code seul", "Reference only"),
  yango: t("Affectation à vérifier", "Check assignment"),
  cashCheck: t("Reçu à vérifier", "Check receipt"),
  unknownType: t("Autre opération", "Other transaction"),
  phone: t("Téléphone déclaré", "Registered phone"),
  manual: t("Affecté manuellement", "Manual match"),
  cash: t("Caisse", "Office"),
  corrected: t("Caisse · corrigé", "Cash · corrected"),
  excluded: t("Hors versements", "Excluded"),
  payment: t("Versement", "Payment"),
  deposit: t("Caution", "Deposit"),
  failed: t("Échec", "Failed"),
  other: t("Autre", "Other"),
});
const L = (k) => labels()[k] || esc(k);
const priority = [
  "wallet",
  "importChange",
  "assignment",
  "tripFeed",
  "held",
  "cashProof",
  "refundLink",
  "purpose",
  "processing",
  "claim",
  "unmatched",
  "disputed",
  "conflict",
  "cashCheck",
  "unknown",
  "reference",
  "proxy",
  "plate",
  "illness",
  "refund",
  "duplicate",
  "deposit",
  "timing",
  "yango",
  "dispute",
  "message",
  "unknownType",
];
const reason = (k) =>
  ({
    processing: t(
      "N’attribuez rien pour le moment. Actualisez le relevé complet après confirmation de Wave.",
      "No credit yet. Replace the full statement after Wave confirms the status.",
    ),
    assignment: t(
      "Comparer contrat et date de remise. Aucun frais sans affectation. Corriger le registre ou justifier la période.",
      "Check contract and handover dates. No charge without an assignment. Correct the register or document the gap.",
    ),
    tripFeed: t(
      "Aucune ligne Yango pour la flotte à ces dates. Contrôler l’export avant toute exonération.",
      "No fleet activity rows on these dates. Check the export before granting waivers.",
    ),
    importChange: t(
      "Contrôler la clôture précédente et les justificatifs avec le responsable avant toute relance.",
      "Check the previous close and supporting records with the supervisor before contact.",
    ),
    refundLink: t(
      "En attente. Vérifier le reçu initial et le relevé Wave avant de déduire le remboursement.",
      "Pending. Match the original receipt with the statement before deducting the refund.",
    ),
    held: t(
      "Reçu exclu. Ouvrir le mouvement pour rétablir ou réaffecter le montant après vérification.",
      "Excluded. Open the transaction to restore or reassign it after verification.",
    ),
    purpose: t(
      "Montant en attente. Confirmer avec la caisse s’il s’agit d’une caution ou d’un versement.",
      "Funds on hold. Verify with the cashier whether this is a deposit or a daily payment.",
    ),
    cashProof: t(
      "Le dernier reçu vérifié est conservé. Texte actuel ci-dessous. Comparer au livre de caisse et corriger ce même reçu si nécessaire.",
      "Last verified receipt retained. Current text below. Check the till and correct that same receipt if needed.",
    ),
    timing: t(
      "Comparer l’heure du dernier dépôt à la remise du véhicule. Caution comptabilisée séparément.",
      "Check the last deposit against the time of handover. Funds are held separately.",
    ),
    deposit: t(
      "Comparer au montant prévu. Ouvrir le reçu pour rectifier le motif.",
      "Check the expected deposit. Open the receipt to correct its purpose.",
    ),
    message: t(
      "Identifier le chauffeur si nécessaire. Vérifier le contenu avant de classer.",
      "Identify the driver if relevant. Check the message before filing.",
    ),
    yango: t(
      "Comparer le profil, la plaque et l’affectation avec le responsable.",
      "Check the profile, plate and assignment with the dispatcher.",
    ),
    wallet: t(
      "Le solde ou le montant net diffère du relevé. Contrôler cette opération et les éventuelles lignes manquantes.",
      "Statement balance or net amount mismatch. Check this transaction and any missing rows.",
    ),
    unmatched: t(
      "Ne pas affecter sans justificatif. Demander le numéro de transaction au payeur.",
      "Hold outside accounts. Ask the payer for the transaction ID.",
    ),
    dispute: t(
      "Vérifier la journée ou le reçu contesté. Corriger à la source si nécessaire puis répondre au chauffeur. Clôturer seul ne modifie pas le solde.",
      "Check the disputed day or receipt. Correct the source if needed, then reply to the driver. Closing alone does not change the balance.",
    ),
    disputed: t(
      "Courses enregistrées pendant la panne déclarée. Les jours restent dus. Vérifier avec le garage avant toute relance.",
      "Trips overlap the outage. Charges stand. Check with the garage before following up.",
    ),
    conflict: t(
      "Comparer téléphone, nom et code avec le reçu. Confirmer le bénéficiaire avant de modifier le solde.",
      "Check the phone, name and code against the receipt. Confirm the proposed account before changing the balance.",
    ),
    claim: t(
      "Demander la référence du reçu et vérifier le relevé. Cette déclaration seule ne crédite aucun compte.",
      "Request the receipt ID and check the statement. This claim alone gives no credit.",
    ),
    proxy: t(
      "Les références répétées justifient ce rapprochement provisoire. Confirmer le tiers avec le chauffeur.",
      "Repeated references support this provisional match. Confirm the payer with the driver.",
    ),
    plate: t(
      "Rapproché par plaque et affectation datée. Vérifier le profil dans le portail Yango.",
      "Matched by plate and dated assignment. Verify the profile in Yango.",
    ),
    illness: t(
      "Absence personnelle, versement dû. Vérifier les possibilités de règlement avec le chauffeur.",
      "Personal absence remains chargeable. Discuss a repayment plan.",
    ),
    duplicate: t(
      "Même identifiant Wave et mêmes données. Compté une seule fois.",
      "Identical Wave ID and data. Counted once.",
    ),
    refund: t(
      "Déduit des versements. Contrôler le reçu initial et le motif.",
      "Deducted from receipts. Check the original receipt and reason.",
    ),
    reference: t(
      "Numéro inconnu. Vérifier le code avant confirmation.",
      "Unregistered phone. Verify the reference.",
    ),
    cashCheck: t(
      "Vérifier le livre de caisse. Pour une correction, modifier le reçu initial. Ne jamais le saisir deux fois.",
      "Check the till. For a correction, amend the original receipt. Never enter it twice.",
    ),
    unknown: t(
      "Corriger le registre source. Pas d’exonération automatique.",
      "Correct the source log. No automatic waiver.",
    ),
  })[k] || t("Vérifier le document source.", "Verify the source document.");
function issueItem(q, detail = false) {
  let [icon, color] = {
    unmatched: ["Unlink", "amber"],
    disputed: ["Wrench", "red"],
    conflict: ["ArrowLeftRight", "purple"],
    claim: ["MessageSquareText", "blue"],
    proxy: ["Users", "green"],
  }[q.kind] || ["CircleAlert", "amber"];
  let p = payment(q.tx);
  return act(
    "issue:" + q.key,
    sq(icon, color) +
      `<span><b>${L(q.kind)}</b><small class="break">${esc(R.drivers[q.driver]?.name || p?.name || q.key)}${p ? " · " + money(p.amount) : ""}</small>${detail ? `<small>${reason(q.kind)}</small>` : ""}</span>` +
      (q.decision ? tag(t("Traité", "Reviewed"), "green") : "") +
      ic("ChevronRight"),
    "item",
  );
}
function heading(title, sub, buttons = "") {
  return `<div class="title"><div><h1>${title}</h1><p>${sub}</p></div><div class="actions">${buttons}</div></div>`;
}
function shell() {
  const links = [
    ["home", "LayoutDashboard", t("Vue d’ensemble", "Overview")],
    ["drivers", "Users", t("Chauffeurs", "Drivers")],
    ["payments", "ArrowLeftRight", t("Versements", "Payments")],
    ["cars", "Car", t("Véhicules", "Vehicles")],
    ["messages", "MessageSquareText", "Messages", inboxThreads.filter((thread) => thread.needsReply).length],
    ["review", "Inbox", t("À vérifier", "Review"), openQ().length],
    ["data", "CloudUpload", t("Données", "Data")],
  ];
  const nav = ([id, icon, label, count]) =>
    `<a href="#${id}" ${page === id ? 'aria-current="page" class="sel"' : ""}>${ic(icon)}${label}${count ? `<b>${count}</b>` : ""}</a>`;
  return `<header class="top"><div class="mast">
    ${act("menu", ic("Menu"), "mobile", "Menu")}<a href="#home" class="logo" aria-label="Rive">${brand()}</a>
    <nav>${links.map(nav).join("")}${act("mobileGuide", ic("CircleHelp") + t("Guide rapide", "Quick guide"), "mobileGuide")}</nav>
    <div class="utilities">
      ${!portable && !window.RiveHost ? `<a class="find" href="/driver" target="_blank" rel="noopener" aria-label="${t("Espace chauffeur", "Driver app")}" title="${t("Espace chauffeur", "Driver app")}">${ic("Smartphone")}</a>` : ""}
      ${act("find", ic("Search"), "find", t("Rechercher · ⌘ K", "Search · ⌘ K"))}
      ${act("help", ic("CircleHelp"), "guide", t("Guide rapide", "Quick guide"))}
      ${lang()}
      ${assistantButton()}
    </div></div></header>
    <main>
    ${R.replay ? `<div class="spread replay"><span>${t("Exemple en lecture seule", "Read-only sample")} · ${replayLabel()}</span>${btn("live", "ArrowLeft", t("Retour au registre", "Current close"))}</div>` : ""}
    <section class="content"></section></main>`;
}
function stamp() {
  const date = day(R.cutoff, { day: "numeric", month: "long", year: "numeric" });
  return act(
    "calendar",
    ic("CalendarDays") + date + " · " + R.cutoff.slice(11) + " GMT" + ic("ChevronDown"),
    "calendar",
  );
}
function totals() {
  const off = C.filter((c) => c.offline);
  const waiting = sum(unknown(), (p) => Math.max(0, p.amount));
  const yesterday = sum(
    P.filter((p) => collected(p) && p.at.startsWith(R.end)),
    (p) => p.amount,
  );
  const metric = (action, title, value, sub, unit = "FCFA") =>
    act(
      action,
      `<span class="metricName">${title}${ic("ArrowUpRight")}</span>
    <strong>${num(value)} <em>${unit}</em></strong><small>${sub}</small>`,
      "metric",
    );
  const detail = pendingRefunds()
    ? L("refund") + " · " + money(pendingRefunds())
    : unknown().length === 1
      ? t("1 paiement à identifier", "1 payment to identify")
      : unknown().length + t(" opérations en attente", " pending payments");
  const waves = Array.from(
    { length: 26 },
    (_, i) =>
      `<path d="M0 ${145 + i * 3.1} C 177 ${185 - i * 4}, 248 ${-10 + i * 6}, 433 ${49 + i * 4} S 655 ${185 + i * 4}, 881 ${122 + i * 3} S 1050 ${46 + i * 5}, 1240 ${52 + i * 3}"/>`,
  ).join("");
  return `<div class="metrics">
    ${metric("jump:drivers/" + outstandingFilter, t("Total à recouvrer", "Total outstanding"), totalDebt(), debts().length + t(" chauffeurs sur ", " of ") + D.length + t("", " drivers"))}
    ${metric("collections", t("Total encaissé", "Total collected"), totalPaid(), t("Hier", "Yesterday") + " · " + money(yesterday))}
    ${metric("jump:payments/5", t("Non affecté", "Unassigned"), waiting, detail)}
    ${metric("jump:cars/2", t("Véhicules à l’arrêt", "Off the road"), off.length, uncertain().length ? uncertain().length + t(" à confirmer", " unconfirmed") : t("Selon le registre", "From downtime records"), "/ " + C.length)}
    <svg aria-hidden="true" class="waves" preserveAspectRatio="none" viewBox="0 0 1200 158" fill="none" stroke="currentColor">${waves}</svg>
  </div>`;
}
function chart() {
  let days = [];
  for (let i = period - 1; i >= 0; i--) {
    let date = new Date(Date.parse(R.end) - i * 86400000).toISOString().slice(0, 10);
    if (date < R.start) continue;
    let due = sum(D, (d) => d.days.find((c) => c.date === date)?.due || 0);
    let paid = sum(
      P.filter((p) => collected(p) && p.at.startsWith(date)),
      (p) => p.amount,
    );
    days.push({ date, due, paid });
  }
  const upper = Math.max(1, Math.ceil(Math.max(...days.flatMap((d) => [d.due, d.paid])) / 40000)) * 40000;
  const lower = Math.min(0, Math.floor(Math.min(...days.map((d) => d.paid)) / 40000)) * 40000;
  const height = (value) => (100 * value) / (upper - lower);
  const baseline = height(-lower);
  const gap = (upper - lower) / 4;
  let legend = `<div class="legend"><span><i></i>${t("Encaissé", "Collected")}</span>${lower < 0 ? `<span><i class="negative"></i>${t("Net négatif", "Net negative")}</span>` : ""}<span><i class="pale"></i>${t("Attendu", "Expected")}</span></div>`;
  return panel(
    info(
      t("Encaissements", "Collections"),
      "",
      tabs(
        "period",
        [7, 21].map((n) => n + t(" jours", " days")),
        period === 7 ? 0 : 1,
      ),
    ) +
      `<div class="chartBox">${legend}<div class="chart">${[0, 1, 2, 3, 4].map((i) => `<div class="grid" style="bottom:${i * 25}%"><span>${lower + gap * i ? (lower + gap * i) / 1000 + "k" : "0"}</span></div>`).join("")}
 ${days.map(({ date, due, paid }, i) => `<div tabindex="0" class="col" data-act="day:${date}" role="button" aria-label="${day(date)} · ${money(paid)}" data-tip="${day(date)}|${money(paid)}|${money(due)}"><div style="height:${height(Math.abs(paid))}%;bottom:${baseline + height(Math.min(0, paid))}%" class="bar alt ${paid < 0 ? "negative" : ""}"></div><div style="height:${height(due)}%;bottom:${baseline}%" class="bar"></div><small>${period === 7 || i % 2 === 0 ? date.slice(-2) : ""}</small></div>`).join("")}</div><div class="tip"></div><small>${day(days[0].date)} – ${day(R.end)} · FCFA</small></div>`,
  );
}
function driverTable(arr) {
  return table(
    [
      sorter("name", t("Chauffeur", "Driver")),
      sorter("vehicle", t("Véhicule", "Vehicle")),
      ...[
        ["opening", "Report", "Opening"],
        ["expected", "Attendu", "Expected"],
        ["received", "Reçu", "Received"],
        ["balance", "Solde", "Balance"],
        ["behind", "Retard (j)", "Days behind"],
      ].map(([key, f, e]) => ">" + sorter(key, t(f, e))),
      t("Situation", "Status"),
      "",
    ],
    arr.map((d) =>
      tr("driver:" + d.code, [
        name(d),
        esc(d.vehicle),
        "~" + num(d.opening),
        "~" + num(d.expected),
        "~" + num(d.received),
        `~<b class="${d.balance > 0 ? "debt" : d.balance < 0 ? "credit" : ""}">${money(d.balance)}</b>`,
        "~" + behind(d),
        statusCell(d),
        ic("ChevronRight"),
      ]),
    ),
    "drivers",
  );
}

const source = (p) =>
  p.source === "Cash" || p.source === "Office"
    ? t("Espèces", "Cash")
    : p.source === "Simulator"
      ? t("Simulation", "Simulation")
      : p.source;
function payments(arr, mini = false) {
  return table(
    [
      t("Date", "Date"),
      t("Payeur", "Payer"),
      ...(mini ? [] : [t("Chauffeur", "Driver"), t("Type", "Type")]),
      ">" + t("Montant", "Amount"),
      "",
    ],
    arr.map((p) =>
      tr("pay:" + p.id, [
        `${day(p.at)}<br><small>${p.at.slice(11, 16)}</small>`,
        `<b>${esc(p.name)}</b><br><small>${source(p)} · ${esc(p.id)}</small><small class="mobileType">${esc(p.driver)} · ${L(p.kind)}</small>`,
        ...(mini
          ? []
          : [
              esc(p.driver || "—"),
              tag(
                p.partial ? t("Partiel", "Partial") : L(p.kind),
                p.partial ? "amber" : p.kind === "deposit" ? "purple" : collected(p) ? "green" : "",
              ),
            ]),
        `~<b>${num(p.amount)}</b>`,
        ic("ChevronRight"),
      ]),
    ),
    mini ? "receipts mini" : "receipts",
  );
}
function list() {
  const all = t("Tous", "All"),
    options = {
      payments: [
        all,
        "Wave",
        t("Espèces", "Cash"),
        t("Partiels", "Partial"),
        t("Cautions", "Deposits"),
        t("Non affectés", "Unassigned"),
        t("Hier", "Yesterday"),
      ],
      cars: [
        all,
        t("Arrêts signalés", "With downtime"),
        t("À l’arrêt", "Off road"),
        t("Assurance à vérifier", "Check insurance") +
          " · " +
          C.filter((c) => c.insuranceStatus !== "valid").length,
      ],
      review: [t("À vérifier", "Open") + " · " + openQ().length, t("Traités", "Reviewed")],
    };
  const filters = page !== "drivers"
    ? tabs("filter", options[page], filter)
    : filter === outstandingFilter
      ? `<div class="row">${t("Soldes à recouvrer", "Outstanding balances")} · ${debts().length}
          <a href="#drivers" class="link">${t("Tous les comptes", "All accounts")}${ic("ArrowRight")}</a></div>`
      : statusTabs("filter", driverFilters, D, filter);
  let [title, sub] = {
    drivers: [
      t("Chauffeurs", "Drivers"),
      D.length +
        t(" comptes · Un solde négatif indique un avoir.", " accounts · Negative balances are credits."),
    ],
    payments: [
      t("Versements", "Payments"),
      t("Règlements affectés, remboursements déduits", "Matched payments after refunds") +
        " · " +
        money(sum(D, (d) => d.received)),
    ],
    cars: [
      t("Véhicules", "Vehicles"),
      C.length +
        t(
          " véhicules · Cliquez pour voir les arrêts.",
          " vehicles · Select a vehicle for its downtime record.",
        ),
    ],
    review: [
      t("À vérifier", "Review"),
      t(
        "Vérifiez les justificatifs avant de relancer un chauffeur.",
        "Check the evidence before contacting a driver.",
      ),
    ],
  }[page];
  return (
    heading(
      title,
      sub,
      (page === "payments"
        ? btn("cash", "Plus", t("Saisir un reçu", "Add receipt"), "primary")
        : page === "cars"
          ? btn("incident", "Plus", t("Saisir un arrêt", "Log downtime"), "primary")
          : "") +
        (["drivers", "payments"].includes(page)
          ? btn(
              "csv",
              "Download",
              t("Exporter la sélection", "Export view") +
                ` · <span id="csvCount">${(page === "drivers" ? visibleDrivers() : visiblePayments()).length}</span>`,
            )
          : ""),
    ) +
    panel(
      `<div class="toolbar${page === "drivers" ? " driverToolbar" : ""}"><div class="search">${ic("Search")}<input placeholder="${t("Rechercher…", "Search…")}" id="search" type="search" aria-label="${t("Rechercher", "Search")}" value="${esc(search)}"></div>${filters}</div>${page === "payments" ? paymentFilters() : ""}<div id="results">${results()}</div>`,
    )
  );
}
const fold = (s) =>
  String(s)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
const match = (...words) => fold(words.join(" ")).includes(fold(search.trim()));
const visibleDrivers = () =>
  sorted(
    D.filter(
      (d) =>
        match(d.name, d.code, d.phone, d.vehicle) &&
        (!filter || (filter === outstandingFilter ? d.balance > 0 : accountStatus(d) === driverFilters[filter])),
    ),
  );
function visiblePayments() {
  const pending = new Set(unknown());
  return P.filter(
    (p) =>
      match(p.id, p.name, p.phone, p.driver, p.memo, p.amount, R.drivers[p.driver]?.name) &&
      (!fromDate || p.at.slice(0, 10) >= fromDate) &&
      (!toDate || p.at.slice(0, 10) <= toDate) &&
      [
        true,
        p.source === "Wave",
        ["Cash", "Office"].includes(p.source),
        p.partial,
        p.kind === "deposit",
        pending.has(p),
        collected(p) && p.at.startsWith(R.end),
      ][filter],
  );
}
function results() {
  switch (page) {
    case "messages":
      return inboxRows();
    case "drivers":
      return driverTable(visibleDrivers());
    case "payments":
      return paymentGroups();
    case "cars":
      return table(
        [
          t("Véhicule", "Vehicle"),
          t("Immatriculation", "Plate"),
          t("Chauffeur", "Driver"),
          t("Tarif / jour", "Daily rate"),
          t("Arrêts", "Downtime"),
          t("Assurance", "Insurance"),
          "",
        ],
        C.filter(
          (c) =>
            match(c.vehicle_code, c.plate, c.make_model, c.driver, R.drivers[c.driver]?.name) &&
            [true, c.outages.length, c.offline || c.uncertain, c.insuranceStatus !== "valid"][filter],
        ).map((c) =>
          tr("car:" + c.vehicle_code, [
            `<b>${esc(c.vehicle_code)}</b> · ${esc(c.make_model)}<small class="mobileType">${esc(c.plate)}</small>`,
            esc(c.plate),
            esc(R.drivers[c.driver]?.name || "—"),
            money(c.rate),
            tag(
              c.offline
                ? t("À l’arrêt", "Off road")
                : c.uncertain
                  ? t("À confirmer", "Unconfirmed")
                  : c.outages.length,
              c.offline ? "red" : "",
            ),
            insurance(c),
            ic("ChevronRight"),
          ]),
        ),
        "vehicles",
      );
    case "review":
      return `<div style="padding:0 20px">${
        Q.filter(
          (q) =>
            match(q.key, q.evidence, q.driver, R.drivers[q.driver]?.name, L(q.kind)) &&
            !!q.decision === !!filter,
        )
          .map((i) => issueItem(i, true))
          .join("") || empty()
      }</div>`;
  }
}
function walletPanel() {
  let w = R.wallet;
  if (!w.count)
    return panel(
      `<div id="walletCheck" class="notice red">${L("wallet")} · ${t("Aucun mouvement", "No movements")}</div>`,
    );
  return panel(
    info(
      `<span id="walletCheck">${t("Contrôle du relevé Wave", "Wave statement check")}</span>`,
      w.count +
        t(
          " mouvements uniques · Solde initial déduit de la première ligne",
          " unique entries · Opening inferred from first row",
        ),
      tag(
        w.gaps
          ? t("Écart", "Mismatch")
          : R.portalChecked
            ? t("Soldes comparés", "Balances compared")
            : t("Calcul cohérent", "Arithmetic checks out"),
        w.gaps ? "red" : "green",
      ),
    ) +
      table(
        [
          t("Ouverture", "Opening"),
          t("Variation nette", "Net movement"),
          t("Clôture", "Closing"),
          t("Frais inclus", "Fees included"),
        ],
        [tr("", [w.opening, w.net, w.closing, w.fees].map(money))],
      ) +
      `<div class="wallet-note"><small>${R.portalChecked ? t("Les soldes saisis lors de l’import correspondent au relevé. Confirmer aussi les dates et la couverture.", "Both manually entered balances match the statement. Confirm the export dates and coverage too.") : t("Comparer les deux soldes au portail Wave. Le calcul interne ne garantit pas un export complet.", "Check both balances against the Wave portal. Internal arithmetic cannot establish completeness.")}</small></div>`,
  );
}
function dataPage() {
  return (
    heading(
      t("Données", "Data"),
      t("Clôture à l’heure d’Abidjan · GMT", "Close in Abidjan time · GMT"),
      btn("import", "CloudUpload", t("Actualiser les fichiers", "Update files"), "primary") +
        btn("reset", "RotateCcw", t("Réinitialiser", "Reset")),
    ) +
    `<div class="stack">${officeTools()}
 ${panel(
   info(t("Sources", "Sources"), day(R.start) + " – " + day(R.end),
     btn("chat", "MessageSquareText", "WhatsApp")) +
     `<details class="flowHelp"><summary>${t("Comment se calcule le solde ?", "How does the balance work?")}</summary>
     <p>${t("Solde de départ + journées facturées − versements nets. Les tarifs viennent des véhicules attribués. Le dimanche et les arrêts admissibles vérifiés sont gratuits.",
       "Opening balance + daily charges − net payments. The assigned car sets the rate. Sundays and verified qualifying days off the road are free.")}</p>
     <p>${t("Les versements Wave identifiés et les espèces vérifiées couvrent d’abord les dettes les plus anciennes. Les cautions restent à part. Un message seul ne change rien au solde.",
       "Matched Wave receipts and verified cash cover the oldest debt first. Deposits stay separate. A message alone never changes the balance.")}</p>
     <p>${t("Dans WhatsApp, recherchez WA-11. Les deux messages de caisse correspondent à un seul reçu corrigé de 20 000 F.",
       "Try searching WhatsApp for WA-11. Two cashier messages refer to one corrected receipt of 20,000 FCFA.")}</p></details>` +
     table(
       [t("Fichier", "File"), t("Version", "Version"), ">" + t("Lignes", "Rows")],
       R.files.map((f) =>
         tr(f.endsWith("txt") ? "chat" : "", [
           `<b>${sourceMeaning(f)}</b><small class="sourceFile">${esc(f)}</small>`,
           tag(R.imported.includes(f) ? t("Importé", "Imported") : t("Exemple", "Sample")),
           "~" + R.counts[f.endsWith("txt") ? "chat" : f.split(".")[0]],
         ]),
       ),
     ),
 )}
 ${walletPanel()}${panel(info(t("Historique local", "Local history"), t("Horodatage en GMT", "Timestamps in GMT")) + `<div class="pad">${R.log.map(([at, message]) => line(esc(at.slice(0, 16).replace("T", " ")), esc(message))).join("") || empty()}</div>`)}</div>`
  );
}
function show(title, html, back = "") {
  const el = $("#drawer");
  el.innerHTML = `<div class="dhead spread"><div class="row">${back ? act(back, ic("ArrowLeft"), "icon", t("Retour", "Back")) : ""}<h2>${title}</h2></div>${act("close", ic("X"), "icon", t("Fermer", "Close"))}</div><div class="pad stack">${html}<div role="alert" class="error"></div></div>`;
  const editable = el.querySelector("#review, #adjust, #holdGroup, #void, #cash, #note");
  if (editable) {
    const target = editable.querySelector("button[type=submit]");
    target.insertAdjacentHTML(
      "beforebegin",
      `<label>${t("Visa (facultatif)", "Reviewed by (optional)")}<input name="reviewer" maxlength="80"></label><div class="impact" aria-live="polite"></div>`,
    );
  }
  el.setAttribute("aria-label", el.querySelector("h2").textContent);
  if (R.replay)
    el.querySelectorAll(
      "form:not(#replay), [data-act^='adjust:'], [data-act^='incident'],[data-act^='cancelIncident:'], [data-act='copy'],[data-act^='note:'],[data-act^='holdGroup:']",
    ).forEach((x) => x.remove());
  if (!el.open) el.showModal();
  else el.querySelector(".dhead button")?.focus({ preventScroll: true });
  el.scrollTop = 0;
}
function driver(code, idx = 0) {
  activeDriver = code;
  const d = R.drivers[code],
    ps = P.filter((p) => p.driver === code),
    qs = openQ().filter((q) => relates(q, code)),
    rate = R.cars[d.vehicle]?.driver === code ? R.cars[d.vehicle].rate : d.rate;
  show(
    t("Compte chauffeur", "Driver account"),
    `<div class="spread">${name(d)}<span class="muted">${esc(d.phone)}</span></div>
 ${statusCell(d)}
 <div class="box"><div class="spread"><span>${d.balance < 0 ? t("Avoir", "Credit") : t("Reste à payer", "Amount due")}</span><b class="big ${d.balance > 0 ? "debt" : "credit"}">${money(Math.abs(d.balance))}</b></div>
 ${line(t("Report", "Opening"), num(d.opening))}${line(t("Montant attendu", "Expected charges"), num(d.expected))}${line(t("Reçu hors caution", "Paid, excluding deposit"), num(d.received))}${line(t("Retard en jours", "Days behind"), behind(d))}${line(t("Caution reçue sur la période", "Deposit this period"), num(d.deposit))}</div>
 <div class="spread"><span>${d.vehicle ? act("car:" + d.vehicle, esc(d.vehicle), "link") + " · " + money(rate) + " / " + t("jour", "day") : t("Sans véhicule", "No vehicle")}</span>${d.balance > 0 && accountStatus(d) !== "postponed" ? btn("draft:" + code, "MessageSquareText", holds(code).length ? checkLabel() : t("Relance", "Draft"), "primary") : ""}</div>
 ${accountTools(d)}
 ${qs.map((q) => issueItem(q)).join("")}${tabs("detail", [t("Calendrier", "Schedule"), t("Versements", "Payments") + " · " + ps.length, "Yango"], idx)}
 ${
   idx === 2
     ? rides(d)
     : idx
       ? (!R.replay ? btn("cash:" + d.code, "Plus", t("Saisir un reçu", "Add receipt")) : "") +
         payments(ps, true)
       : schedule(d)
 }
 ${idx === 0 ? "<small>" + t("Sélectionnez un jour pour voir les versements affectés. Les dettes les plus anciennes sont couvertes en priorité.", "Select a day to see applied receipts. Oldest charges are covered first.") + "</small>" : ""}`,
  );
}
function charge(date, back) {
  const d = R.drivers[activeDriver],
    c = d.days.find((row) => row.date === date);
  const vehicle = c.vehicle
    ? line(t("Véhicule", "Vehicle"), esc(c.vehicle)) +
      line(t("Tarif journalier", "Daily rate"), money(c.rate))
    : "";
  const receipts = c.funded.map(([id, amount]) =>
    id === "opening"
      ? line(t("Avoir initial", "Opening credit"), money(amount))
      : act("pay:" + id, esc(id) + " · " + money(amount) + ic("ChevronRight"), "item"),
  );
  const activity = c.trips == null
    ? `<small>${t("Aucune donnée Yango pour cette journée.", "No Yango record for this day.")}</small>`
    : line(t("Courses", "Trips"), num(c.trips)) +
      line(t("Heures en ligne", "Online hours"), num(c.hours)) +
      line(t("Recettes brutes", "Gross fares"), money(c.gross)) +
      `<small>${t("Les recettes des courses ne règlent pas les versements.", "Trip earnings do not settle driver charges.")}</small>`;
  show(
    day(date) + " · " + L(c.reason),
    name(d) +
      `<div>${vehicle}
        ${line(t("Montant dû", "Charge"), money(c.due))}
        ${line(t("Montant couvert", "Covered"), money(c.due - c.left))}
        ${line(t("Reste à payer", "Outstanding"), money(c.left))}</div>
      <h3>${t("Versements affectés", "Applied receipts")}</h3><div>${receipts.join("") || "—"}</div>
      ${c.vehicle ? `<div class="box"><h3>${t("Activité Yango", "Yango activity")}</h3>${activity}</div>` : ""}`,
    back || "driver:" + d.code,
  );
}
function car(v) {
  let c = R.cars[v];
  show(
    esc(v) + " · " + esc(c.plate),
    `<h2>${esc(c.make_model)}</h2><div>${line(t("Assurance au", "Insurance until"), esc(c.insurance_valid_until) || "—")}${c.insuranceStatus !== "valid" ? insurance(c) : ""}${line(t("Tarif", "Rate"), money(c.rate))}</div>
 ${btn("incident:" + v, "Plus", t("Saisir un arrêt", "Log downtime"))}
 ${!portable && !R.replay && c.driver ? btn("ownership:" + c.driver, "Car", t("Rachat du véhicule", "Vehicle ownership")) : ""}
 ${(c.assignments || [])
   .map((row) =>
     act(
       "driver:" + row.driver_code,
       name(R.drivers[row.driver_code]) +
         "<small>" +
         day(row.assigned_from) +
         " → " +
         (day(row.assigned_to) || "…") +
         "</small>" +
         ic("ChevronRight"),
       "item",
     ),
   )
   .join("")}<h3>${t("Registre des arrêts", "Downtime log")}</h3>` +
      (c.outages
        .map(
          (x) =>
            `<div class="box stack"><b>${esc(x.id)} · ${day(x.first)} – ${day(x.last) || "…"}</b><p>${esc(x.motif)}<br><small>${esc(x.commentaire)}</small></p><div>${tag(L(x.reason), "amber")}</div>${R.localIncidents?.includes(x.id) ? btn("cancelIncident:" + x.id, "Undo2", t("Annuler la saisie", "Void entry")) : ""}${Q.some((q) => q.key === x.id) ? btn("issue:" + x.id, "Inbox", t("Voir le dossier", "Open review")) : ""}${x.proof ? `<small class="break">WhatsApp · ${esc(x.proof)}</small>` : ""}</div>`,
        )
        .join("") || empty()),
  );
}
function pay(id) {
  let p = payment(id),
    q = Q.find((i) => i.tx === id) || Q.find((i) => i.related?.includes(id));
  show(
    t("Détail du mouvement", "Transaction details"),
    `<div class="spread"><b class="big">${money(p.amount)}</b>${tag(L(p.kind))}</div><div>${line(source(p), esc(id))}${line(t("Date", "Date"), esc(p.at.replace("T", " ")))}${line(t("Payeur", "Sender"), esc(p.name))}${line(t("Téléphone", "Phone"), esc(p.phone || "—"))}${line(t("Frais société", "Company fees"), money(p.fee))}${line(t("Méthode", "Match"), L(p.method))}</div>
 <div class="notice blue">${esc(p.memo || t("Aucune référence", "No reference"))}</div>${p.source === "Cash" ? "<small>" + t("Extraction assistée par IA · Montant vérifié sur le texte original.", "AI-assisted extraction · Amount checked against original text.") + "</small>" : ""}${p.driver ? act("driver:" + p.driver, name(R.drivers[p.driver]) + ic("ChevronRight"), "item") : ""}${q ? issueItem(q) : ""}
 <h3>${t("Affectations", "Allocations")}</h3><div>${p.covers.map(([dt, x]) => allocationLink(p, dt, x)).join("")}${p.reversed ? line(t("Annulé", "Reversed"), money(p.reversed)) : ""}${!p.covers.length && !p.reversed ? "—" : ""}</div>${p.adjustment ? `<div class="notice amber">${t("Écriture initiale", "Original posting")} · ${esc(p.adjustment.previous)} · ${money(p.adjustment.previousAmount)} · ${L(p.adjustment.previousKind)}<br>${esc(p.adjustment.note)}</div>` : ""}${p.editable ? btn("adjust:" + id, "ArrowLeftRight", t("Corriger ou suspendre", "Amend or hold")) : ""}${p.source === "Office" && ["payment", "deposit"].includes(p.kind) ? `<form id="void" class="stack" data-key="${esc(p.id)}"><label>${t("Motif d’annulation", "Reason for voiding")}<input name="note" minlength="3" required></label>${submit(t("Annuler ce reçu", "Void this receipt"))}</form>` : ""}`,
    p.driver ? "history:" + p.driver : "",
  );
}
function draft(code) {
  if (!(R.drivers[code]?.balance > 0)) return driver(code);
  const d = R.drivers[code],
    pending = holds(code);
  // A deferred account can still be investigated, without contacting the driver.
  if (waitingForCall(d)) {
    if (!pending.length) return followUp(code);
    return show(
      t("Vérification du dossier", "Verify account"),
      name(d) + `<div class="notice amber">${followDate(d)} · ${t("Relances suspendues", "Contact postponed")}</div>` +
        pending.map((q) => issueItem(q, true)).join(""),
      "driver:" + code,
    );
  }
  const msg = pending.length
    ? R.proofDrafts[code]
    : `Bonjour ${d.name}, ${d.status === "left" ? "suite à la fin de votre contrat, il reste à régler" : "votre solde à régler est de"} ${d.balance.toLocaleString("fr-FR")} FCFA au ${R.cutoff.slice(0, 10).split("-").reverse().join("/")} à ${R.cutoff.slice(11)} GMT. Merci de régler par Wave avec le code ${code} ou au bureau de Yopougon. Si vous avez déjà payé, merci de nous transmettre le reçu. Équipe LBP`;
  show(
    pending.length
      ? t("Vérification du dossier", "Verify account")
      : t("Brouillon de relance", "Reminder draft"),
    name(d) +
      (pending.length
        ? `<div class="notice amber"><b>${t("Relance suspendue", "Payment request on hold")}</b>${t("Demander uniquement les justificatifs. Ouvrir le dossier pour lever la réserve.", "Request evidence only. Review these cases before asking for payment.")}</div>${pending.map((q) => issueItem(q)).join("")}`
        : `<div class="notice green">${t("Brouillon en français. Aucun envoi automatique.", "French draft only. Nothing is sent automatically.")}</div>`) +
      `<textarea id="message" lang="fr" maxlength="1600" rows="8" ${pending.length ? "readonly" : ""}>${esc(msg)}</textarea>
      ${pending.length ? "" : tabs("tone", [t("Standard", "Standard"), t("Chaleureux", "Friendly"), t("Formel", "Formal")], 0)}
      ${R.replay ? "" : `<form id="notification" class="actions" data-code="${esc(code)}">
        ${submit(ic("Send") + t("Simuler l’envoi WhatsApp", "Simulate WhatsApp send"))}
        ${btn("copy", "Copy", t("Copier le brouillon", "Copy draft"))}
        ${btn("chat:" + code, "History", t("Conversation", "Conversation"))}</form>
        <small>${t("Visible par le chauffeur dans Rive. Aucun envoi via WhatsApp.", "Visible to the driver in Rive. Nothing goes through WhatsApp.")}</small>`}`,
    "driver:" + code,
  );
}
function nextStep(d) {
  const held = holds(d.code);
  if (held.length) return t("Vérifier", "Verify") + " · " + held.map((q) => L(q.kind)).join(", ");
  if (d.followUp) return followDate(d);
  if (d.status === "left") return t("Convenir d’un échéancier de sortie", "Agree an exit payment plan");
  if (openQ().some((q) => q.driver === d.code && q.kind === "illness"))
    return t("Convenir d’un plan de reprise", "Discuss a return and repayment plan");
  return d.partial
    ? t("Relancer pour le reliquat", "Request the remaining amount")
    : t("Préparer la relance", "Prepare reminder");
}
function summary() {
  const y = P.filter((p) => collected(p) && p.at.startsWith(R.end)),
    off = C.filter((c) => c.offline),
    title = t("Rapport du jour", "Daily report"),
    stamp = `LBP · ${day(R.cutoff, { day: "numeric", month: "long", year: "numeric" })} · ${R.cutoff.slice(11)} GMT · ${t("Rév.", "Rev.")} ${R.rev}`;
  const row = (body) => `<tr><td>${body}</td></tr>`;
  const banner = R.events.length
    ? `<div class="testmark">${t("PAIEMENTS SIMULÉS INCLUS", "INCLUDES SIMULATED PAYMENTS")}</div>`
    : R.replay
      ? `<div class="testmark">${replayLabel()}</div>`
      : "";
  const issueRef = (q) => {
    if (q.kind === "duplicate") return q.evidence;
    if (q.kind === "unmatched") return payment(q.tx)?.name || q.tx;
    if (q.kind === "importChange" && q.affected?.length) return q.affected.join(", ");
    if (q.kind === "claim" && q.driver) {
      const message = R.messages?.find(m => m.case === q.key);
      return q.driver + " · " + t("message du ", "message dated ") + (message ? day(message.at) : q.evidence.slice(0, 10));
    }
    return q.driver || q.tx || q.key;
  };
  const available = debts().filter(readyForContact);
  const intro =
    line(t("Encaissé hier", "Collected yesterday") + " · " + day(R.end), money(sum(y, (p) => p.amount))) +
    line(t("Depuis minuit", "Since midnight"), money(currentReceipts())) +
    line(t("Total à recouvrer", "Total outstanding"), money(sum(debts(), (d) => d.balance))) +
    line(
      t("À relancer", "Ready for contact") + " · " + available.length,
      money(sum(available, (d) => d.balance)),
    ) +
    (uncertain().length
      ? line(
          t("À confirmer", "Unconfirmed"),
          esc(
            uncertain()
              .map((c) => c.vehicle_code)
              .join(", "),
          ),
        )
      : "") +
    line(
      t("À l’arrêt selon le registre", "Off road per log"),
      esc(off.map((c) => c.vehicle_code).join(", ") || "0"),
    ) +
    line(
      t("En attente d’affectation", "Pending allocation"),
      money(sum(unknown(), (p) => Math.max(0, p.amount))),
    ) +
    (pendingRefunds() ? line(L("refundLink"), money(pendingRefunds())) : "") +
    line(t("Cas à vérifier", "Open cases"), openQ().length);
  const reconciliation = [
    t("Solde net", "Net balance") + " · " + money(sum(D, (d) => d.balance)),
    t("Avoirs", "Credits") + " · " + money(sum(D, (d) => Math.max(0, -d.balance))),
    t("Cautions", "Deposits") + " · " + money(sum(D, (d) => d.deposit)),
  ].join("   /   ");
  show(
    title,
    `<table id="report"><thead><tr><th>${banner}<strong>${stamp}</strong></th></tr></thead><tbody>
    ${row(intro)}${row(`<h3>${t("Dettes et prochaines actions", "Debts and next actions")}</h3>`)}
    ${debts()
      .map((d) =>
        row(
          `<div class="report-driver"><b>${esc(d.code)} · ${esc(d.name)}</b><strong>${money(d.balance)}</strong><span class="${holds(d.code).length ? "debt" : ""}">${nextStep(d)}</span></div>`,
        ),
      )
      .join("")}
    ${row(`<h3>${t("Contrôles en attente", "Outstanding checks")}</h3>`)}
    ${
      openQ()
        .map((q) =>
          row(
            `<div class="report-issue"><b>${L(q.kind)} · ${esc(issueRef(q))}</b><span>${reason(q.kind)}</span></div>`,
          ),
        )
        .join("") || row("—")
    }
    ${row(`<b>${reconciliation}</b><br><small>${t("Hors cautions. Les avoirs ne réduisent pas la dette des autres chauffeurs.", "Deposits excluded. Credits do not offset other drivers’ debts.")}</small>`)}
    </tbody></table>${btn("print", "Printer", t("Imprimer / PDF", "Print / PDF"), "primary")}`,
  );
}
const options = (selected = "") =>
  `<option value="">${t("Choisir…", "Choose…")}</option>` +
  D.map(
    (d) =>
      `<option value="${esc(d.code)}" ${d.code === selected ? "selected" : ""}>${esc(d.code + " · " + d.name)}</option>`,
  ).join("");
const submit = (x) => `<button type="submit" class="btn primary wide">${x}</button>`;
const noteField = () =>
  `<label>${t("Justificatif ou motif", "Evidence or reason")}<textarea name="note" rows="3" required minlength="3" maxlength="500"></textarea></label>`;
const purposeField = (
  kind,
  extra = "",
) => `<label>${t("Affectation", "Purpose")}<select name="purpose" required>
  ${kind === "pending" ? `<option value="">${t("Choisir…", "Choose…")}</option>` : ""}
  ${["payment", "deposit"].map((k) => `<option value="${k}" ${kind === k ? "selected" : ""}>${L(k)}</option>`).join("")}${extra}</select></label>`;
function adjust(id) {
  const p = payment(id);
  show(
    t("Corriger le reçu", "Amend receipt"),
    `<form id="adjust" class="stack" data-key="${esc(id)}">
      <div class="notice amber"><b>${esc(id)} · ${money(p.amount)}</b>${t("La correction remplace ce mouvement dans les comptes. Le justificatif initial reste disponible.", "This replaces the posting in the accounts. The original evidence remains available.")}</div>
      <label>${t("Chauffeur", "Driver")}<select name="driver" required>${options(p.driver || p.adjustment?.previous)}</select></label>
      ${purposeField(p.kind, `<option value="hold">${t("Suspendre ce reçu", "Hold this receipt")}</option>${p.adjustment ? `<option value="undo">${t("Rétablir l’original", "Restore original")}</option>` : ""}`)}
      ${p.source === "Cash" ? `<label>${t("Montant vérifié", "Verified amount")} · FCFA<input name="amount" type="number" min="1" value="${p.amount}" required></label>` : ""}
      ${noteField()}${submit(t("Appliquer au compte", "Apply to account"))}</form>`,
    "pay:" + id,
  );
}
function reviewFields(q, p) {
  if (q.decision) {
    const decision = q.decision;
    const outcome = decision.waive
      ? L("approved")
      : decision.outcome === "reject"
        ? t("Déclaration rejetée", "Claim rejected")
        : decision.outcome === "yes"
          ? t("Relance autorisée", "Contact authorized")
          : decision.original || decision.driver || decision.outcome;
    return `<p class="break">${esc(decision.note)}<br>${esc(outcome || "")}</p>`;
  }
  if (p)
    return `<label>${t("Confirmer le bénéficiaire", "Confirm beneficiary")}<select name="driver" required>${options(p.driver)}</select></label>${purposeField(p.kind)}<small>${t("Cette décision affecte le paiement au compte sélectionné.", "This allocates the payment to the selected account.")}</small>`;
  if (q.kind === "refundLink")
    return `<label>${t("Reçu initial", "Original receipt")}<select name="original" required><option value="">${t("Choisir…", "Choose…")}</option>${q.candidates
      .map((k) => {
        const p = payment(k);
        return `<option value="${esc(k)}">${day(p.at)} · ${esc(p.driver)} · ${L(p.kind)} · ${money(p.amount - (p.reversed || 0))} · ${esc(k)}</option>`;
      })
      .join("")}</select></label>`;
  if (q.kind === "claim" || q.cashClaim) {
    const matches = (q.related || []).map(payment).filter((x) => x.driver === q.driver);
    return `<label>${t("Décision", "Decision")}<select name="claim" required><option value="">—</option>${matches.map((x) => `<option value="${esc(x.id)}">${day(x.at)} · ${money(x.amount)} · ${esc(x.id)}</option>`).join("")}<option value="reject">${t("Rejeter après vérification", "Reject after verification")}</option></select></label>`;
  }
  if (q.canWaive)
    return `<label>${t("Décision", "Decision")}<select name="waive" required><option value="">—</option><option value="bill">${t("Maintenir les charges", "Keep charges")}</option><option value="yes">${t("Exonérer les journées complètes vérifiées", "Waive verified full days")}</option></select></label>`;
  if (["unknown", "disputed", "importChange", "assignment", "tripFeed"].includes(q.kind))
    return `<label class="agree"><input type="checkbox" name="authorize" value="yes" required>${t("J’ai contrôlé les pièces et j’autorise la reprise des relances pour ce dossier.", "I verified the evidence and authorize contact for this case.")}</label>`;
  return `<small>${t("Clôture du suivi uniquement. Aucun changement comptable.", "Closes the review only. No accounting change.")}</small>`;
}
function issue(key) {
  const original = Q.find((i) => i.key === key);
  const q =
    original.kind === "refundLink"
      ? {
          ...original,
          candidates: original.candidates.filter((id) => {
            const candidate = payment(id);
            return (
              candidate &&
              candidate.amount - (candidate.reversed || 0) >= -payment(original.related[0]).amount
            );
          }),
        }
      : original;
  const p = payment(q.tx);
  const receipt = (id) => {
    const item = payment(id);
    return act(
      "pay:" + id,
      `<span>${day(item.at)} · ${esc(id)}<small>${esc(item.memo || "—")}</small></span><b>${money(item.amount)}</b>` +
        ic("ChevronRight"),
      "item proof",
    );
  };
  const message = R.messages?.find((m) => m.case === key);
  let related = q.related || [];
  const locked =
    ["wallet", "held", "processing"].includes(q.kind) ||
    (q.kind === "refundLink" && !q.decision && !q.candidates.length);
  show(
    L(q.kind),
    `<div class="notice amber">${reason(q.kind)}</div><p class="break">${esc(q.evidence)}</p>${p ? receipt(p.id) : ""}
    ${message ? btn("chat:" + (message.direct ? message.driver : ""), "MessageSquareText", t("Voir la conversation WhatsApp", "View WhatsApp conversation")) : ""}
    ${q.kind === "refundLink" && !q.decision && !q.candidates.length ? `<small>${t("Aucun reçu compatible avec un montant restant suffisant. Vérifiez le relevé complet.", "No matching receipt with sufficient funds remaining. Check the full statement.")}</small>` : ""}
    ${q.driver ? act("driver:" + q.driver, name(R.drivers[q.driver]) + ic("ChevronRight"), "item") : ""}
    ${related.length ? `<details ${related.length <= 3 ? "open" : ""}><summary>${t("Mouvements liés", "Related entries")} · ${related.length}</summary>${related.map(receipt).join("")}</details>` : ""}
    ${q.inferred?.length && !q.decision ? btn("holdGroup:" + key, "Unlink", t("Suspendre les reçus sans code", "Hold receipts without codes") + " · " + q.inferred.length) : ""}
    ${q.canLink && !q.decision && q.key !== "claim05" ? `<form id="link" class="box stack" data-key="${esc(key)}"><label>${t("Chauffeur concerné", "Driver concerned")}<select name="driver" required>${options(q.driver)}</select></label>${submit(t("Rattacher sans clôturer", "Link and keep open"))}</form>` : ""}
    ${(R.notes?.[key] || []).map((n) => '<p class="box break">' + esc(n) + "</p>").join("")}
    ${!q.decision ? btn("note:" + key, "Plus", t("Ajouter une note sans clôturer", "Add note and keep open")) : ""}
    ${locked ? "" : `<form id="review" data-key="${esc(key)}" class="stack">${reviewFields(q, p)}${noteField()}${submit(q.decision ? t("Rouvrir et annuler la décision", "Reopen and undo decision") : t("Confirmer la vérification", "Confirm review"))}</form>`}`,
  );
}
function cash(code = "") {
  show(
    t("Reçu en espèces", "Cash receipt"),
    `<form id="cash" class="stack"><div class="notice amber">${t("Uniquement pour un nouveau reçu absent des fichiers. Vérifier les doublons.", "Only for a new receipt missing from the files. Check for duplicates.")}</div><label>${t("Chauffeur", "Driver")}<select name="driver" required>${options(code)}</select></label>${purposeField("payment")}<label>${t("N° du reçu", "Receipt ID")}<input required maxlength="64" name="ref"></label><label>${t("Montant", "Amount")} · FCFA<input type="number" name="amount" required min="1"></label><label>Date · GMT<input type="datetime-local" name="at" required min="${R.start}T00:00" max="${R.cutoff}" value="${R.cutoff}"></label>${submit(t("Enregistrer", "Record payment"))}</form>`,
  );
}
function previewSummary(check) {
  const w = check.wallet;
  const warning = (message) => `<div class="notice amber">${message}</div>`;
  const posting = (p) =>
    p ? `${esc(p[0] || "—")} · ${money(p[1])} · ${L(p[2])} · ${esc(p[3].replace("T", " "))}` : "—";
  const accounts = check.balances
    .map(([code, was, now]) => line(esc(code), `${was == null ? "—" : num(was)} → ${money(now)}`))
    .join("");
  return `<div class="stack">
    <div class="notice blue"><b>${check.payments} ${t("mouvements", "transactions")} · ${t("En retard", "Overdue")} ${money(check.debt)}</b>
      ${t("Vérifications à reprendre", "Reviews to revisit")} · ${check.reopened}<br>
      Wave · ${w.count} ${t("lignes uniques", "unique entries")} · ${money(w.closing)}${check.portalChecked ? " · " + t("Soldes comparés", "Balances compared") : ""}<br>
      ${t("Ajouts", "Added")} +${check.added.length} · ${t("Modifications", "Changed")} ${check.changed.length} · ${t("Retraits", "Removed")} ${check.removed.length}</div>
    ${check.appendWave ? warning(t("Wave · ajout uniquement", "Wave · append only")) : ""}
    ${check.removed.length ? warning(`<b>${t("Retraits Wave", "Removed Wave entries")}</b>${check.removed.map(esc).join(", ")}`) : ""}
    ${check.revised.length ? warning(L("importChange") + " · " + check.revised.map(esc).join(", ")) : ""}
    ${check.gaps.map((x) => warning(L("assignment") + " · " + esc(x))).join("")}
    ${check.tripFeed.map((x) => warning(L("tripFeed") + " · " + esc(x))).join("")}
    ${check.lostMessages ? warning(t("Messages retirés ou modifiés", "Messages removed or changed") + " · " + check.lostMessages) : ""}
    ${check.lostIncidents.length ? warning(t("Arrêts retirés", "Removed incidents") + " · " + check.lostIncidents.map(esc).join(", ")) : ""}
    ${check.identities.map((code) => `<details><summary>${esc(code)} · ${t("Fiche modifiée", "Register changed")}</summary><small class="break">${t("Affectations Wave conservées", "Wave postings retained")} · ${check.retained[code].map(esc).join(", ") || "—"}</small></details>`).join("")}
    ${accounts ? `<details open><summary>${t("Soldes concernés", "Affected balances")}</summary>${accounts}</details>` : ""}
    ${check.changes.length ? `<details ${check.changes.length <= 3 ? "open" : ""}><summary>${t("Écarts Wave", "Wave changes")} · ${check.changes.length}</summary>${check.changes.map(([id, a, b]) => `<p class="break"><b>${esc(id)}</b><br>${posting(a)}<br>→ ${posting(b)}</p>`).join("")}</details>` : ""}
    ${
      check.advanced
        ? warning(
            `${check.newActivity} ${t("mouvements Wave depuis la dernière clôture. Contrôler aussi la caisse, les courses et les arrêts.", "Wave entries since the last close. Check the till, activity and downtime too.")}`,
          ) +
          `<label class="agree"><input type="checkbox" name="confirmed" required>${t("Sources vérifiées jusqu’à la clôture, y compris les périodes sans activité.", "I checked coverage through the cutoff including quiet periods.")}</label>`
        : ""
    }
    ${check.needsNote ? `<label>${t("Motif des écarts ou de l’absence de mouvement", "Reason for changes or no activity")}<textarea name="note" required minlength="3" maxlength="500"></textarea></label>` : ""}
  </div>`;
}
function imports() {
  preview = null;
  show(
    t("Actualiser les fichiers", "Update files"),
    `<form id="import" class="stack"><p>${t("Remplacer chaque source choisie par son export complet depuis le 1er février 2027. Les autres fichiers restent en place.", "Replace each selected source with its full export from 1 February 2027. Other files stay in place.")}</p><label>${t("Fichiers CSV ou TXT · noms identiques", "CSV or TXT files · same names")}<input type="file" id="files" multiple accept=".csv,.txt"></label>
 <label class="agree"><input name="appendWave" type="checkbox">${t("Wave uniquement · ajouter les nouvelles lignes et conserver l’historique", "Wave only · append new rows and preserve history")}</label>
 <label>${t("Date de clôture", "Close time")} · GMT<input type="datetime-local" required name="cutoff" value="${R.cutoff}" min="${R.cutoff}"></label>
 <details><summary>${t("Comparer les soldes du portail Wave · facultatif", "Compare Wave portal balances · optional")}</summary><small>${t("Reporter les deux soldes du portail pour la même période, en FCFA.", "Enter both balances from the portal for this period, in FCFA.")}</small><div class="split"><label>${t("Ouverture", "Opening")}<input type="number" name="opening"></label><label>${t("Clôture", "Closing")}<input type="number" name="closing"></label></div></details>
 <div class="notice amber">${t("Une modification des preuves rouvre le dossier. Les reçus manuels restent. Historique sauvegardé.", "Changed evidence reopens a case. Manual receipts stay. Previous versions are backed up.")}</div><div id="preview"></div>${submit(t("Prévisualiser", "Preview"))}</form>`,
  );
}

function simulator() {
  let e = R.events.at(-1);
  return `<div class="sim stack"><div class="spread">${brand()}${lang()}</div>
 ${panel(`<div class="pad stack"><div class="spread"><h1>${t("Simulation Wave", "Wave simulation")}</h1>${tag("XOF", "amber")}</div>
 <small>${t("La simulation met à jour les soldes du tableau de bord et des chauffeurs. Aucun transfert réel.", "Simulated payments update the dashboard and driver balances. No real money moves.")}</small>
 <form id="simulate" class="stack"><label>${t("Payeur", "Payer")}<select id="payer" name="driver">${options("LBP-11").replace(t("Choisir…", "Choose…"), t("Inconnu", "Unknown"))}</select></label>
 <div id="wallet"></div><div class="split"><label>${t("Montant", "Amount")} · FCFA<input name="amount" type="number" required min="1" value="11000"></label><label>${t("Référence", "Reference")}<input name="reference" maxlength="80" id="reference" value="LBP-11"></label></div>
 <label>${t("Scénario", "Scenario")}<select name="mode"><option value="pay">${t("Paiement", "Payment")}</option><option value="fail">${t("Échec", "Decline")}</option></select></label>
 ${submit(t("Simuler le versement", "Simulate payment"))}</form>
 <div id="outcome"></div><div class="error"></div>
 ${e ? `<small>${esc(e.type)} · ${esc(e.data.id)}</small><div class="actions">${btn("retry", "RefreshCw", t("Rejouer", "Replay"))}${e.type === "merchant.payment_received" ? btn("refund", "Undo2", t("Rembourser", "Refund")) : ""}</div>` : ""}
 </div>`)}
 <a href="${mainLink()}" class="link">${ic("ArrowLeft")}${t("Retour aux comptes", "Back to accounts")}</a></div>`;
}
function wallet() {
  let user = R.drivers[$("#payer").value];
  let phone = user ? user.phone.replace(/\D/g, "").slice(-10) : "0000000000";
  let amount =
    150000 -
    sum(
      P.filter((p) => p.source === "Simulator" && p.phone === "+225" + phone),
      (p) => p.amount,
    );
  $("#wallet").innerHTML =
    `<div class="notice green">${t("Portefeuille fictif", "Simulated wallet")} · ${money(amount)}${user ? `<b>${t("Solde chauffeur", "Driver balance")} · ${money(user.balance)}</b>` : ""}</div>`;
}
function render() {
  document.documentElement.lang = en ? "en" : "fr";
  $("#root").innerHTML = (window.RiveHost?.bar(false, en) || "") + (sim ? simulator() : shell());
  if (sim) wallet();
  else $(".content").innerHTML = ({ home, data: dataPage, messages: inbox }[page] || list)();
  if (R.replay)
    document
      .querySelectorAll(
        ".content [data-act='cash'],.content [data-act='incident'],.content [data-act='import'],.content [data-act='reset'],.toolbox",
      )
      .forEach((x) => x.remove());
}
async function request(path, params) {
  if (typeof offlineRequest !== "undefined") return offlineRequest(path, params);
  let r = await fetch(
    path,
    params
      ? {
          method: "POST",
          headers: { ...managerHeader(), "Content-Type": "application/json" },
          body: JSON.stringify(params),
        }
      : { headers: managerHeader() },
  );
  if (r.status === 409 && !path.startsWith("/assistant")) {
    throw Error(t("Le registre a changé. Actualisez puis vérifiez avant de réessayer.", "Ledger changed. Refresh and review before trying again."));
  }
  let value = await r.json();
  if (!r.ok) throw Error(value.error || r.status);
  return value;
}
async function refresh() {
  setDesk(await request(replayPath || api));
}
function setDesk(snapshot) {
  if (snapshot.rev !== R?.rev || snapshot.replay || R?.replay) aiThreads.clear();
  R = snapshot;
  D = Object.values(R.drivers);
  C = Object.values(R.cars);
  P = R.payments;
  Q = R.issues.sort((a, b) => priority.indexOf(a.kind) - priority.indexOf(b.kind));
  inboxThreads = conversationIndex();
  render();
}
function toast(x) {
  clearTimeout(toastTime);
  $("#toast").textContent = x;
  toastTime = setTimeout(() => ($("#toast").textContent = ""), 3200);
}
function failure(e) {
  let el = $("#drawer[open] .error") || $(".sim .error");
  if (el) {
    el.textContent = e.message;
    el.scrollIntoView({ block: "nearest" });
  } else toast(e.message);
}
async function save(op, fields = {}) {
  if (R.replay) throw Error(t("Lecture seule", "Read only"));
  await request(api, { op, rev: R.rev, ...fields });
  if (
    op === "cancelFollowUp" && collectionFilters[subset] === "postponed" &&
    !D.some((d) => d.code !== fields.driver && accountStatus(d) === "postponed")
  ) subset = 0;
  await refresh();
  $("#drawer").close();
  toast(t("Enregistré", "Saved"));
}
async function test(fields) {
  let selected = $("#payer").value;
  let res = await request("/simulate", { ...fields, rev: R.rev });
  await refresh();
  $("#payer").value = selected;
  $("#reference").value = selected;
  wallet();
  $("#outcome").innerHTML =
    `<div class="notice ${res.result === "posted" ? "green" : "amber"}">${{ posted: t("Notification traitée", "Notification processed"), duplicate: t("Doublon ignoré", "Duplicate ignored"), stale: t("Registre modifié. Vérifiez avant de réessayer.", "Ledger changed. Check before trying again."), declined: t("Paiement refusé", "Payment declined") }[res.result]}</div>`;
}
function csv() {
  let rows =
    page === "drivers"
      ? [
          [
            "driver",
            "name",
            "vehicle",
            "opening_xof",
            "expected_xof",
            "received_xof",
            "balance_xof",
            "days_behind",
            "deposit_xof",
          ],
          ...visibleDrivers().map((d) => [
            d.code,
            d.name,
            d.vehicle,
            d.opening,
            d.expected,
            d.received,
            d.balance,
            d.behind,
            d.deposit,
          ]),
        ]
      : [
          [
            "id",
            "at",
            "channel",
            "kind",
            "driver",
            "amount_xof",
            "fee_xof",
            "match",
            "covers",
            "reversed_xof",
          ],
          ...visiblePayments().map((p) => [
            p.id,
            p.at,
            p.source,
            p.kind,
            p.driver,
            p.amount,
            p.fee,
            p.method,
            JSON.stringify(p.covers),
            p.reversed || 0,
          ]),
        ];
  let body = rows
    .map((r) =>
      r
        .map(
          (x) =>
            '"' +
            (typeof x === "string" && /^\s*[=+\-@]/.test(x) ? "'" : "") +
            String(x ?? "").replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
  let a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + body], { type: "text/csv" }));
  a.download = `${R.events.length ? "SIM-" : ""}${page}-${R.end}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
async function action(s) {
  let [k, ...args] = s.split(":"),
    x = args.join(":");
  switch (k) {
    case "ownership":
      return agreement(x);
    case "reload":
      await refresh();
      $("#drawer").close();
      return;
    case "chat":
      chat(x);
      break;
    case "chatAsk":
      assistant(x, true);
      break;
    case "incoming":
      incomingGroupMessage();
      break;
    case "aiMessage":
      return assistantMessage(x);
    case "aiAudit":
      return assistantAudit(x);
    case "aiReason":
      return assistantReason(x);
    case "aiCharge":
      return assistantCharge(x);
    case "aiTrips":
      return driver(x, 2);
    case "assist":
      assistant(x);
      break;
    case "clearAI": {
      const form = $("#ask");
      aiThreads.delete(form.dataset.code);
      return assistant(form.dataset.code, form.dataset.chat === "true");
    }
    case "previewAI":
      return previewAI();
    case "followUp":
    case "cancelFollowUp":
      followUp(x, k === "cancelFollowUp");
      break;
    case "applied": {
      const [id, dt] = args;
      activeDriver = payment(id).driver;
      charge(dt, "pay:" + id);
      break;
    }
    case "day":
      paymentsForDate(x);
      break;
    case "payView":
      payView = +x;
      displayLimit = 40;
      render();
      break;
    case "clearDates":
      fromDate = toDate = "";
      displayLimit = 40;
      render();
      break;
    case "more":
      displayLimit += 40;
      updateResults();
      break;
    case "find":
      show(
        t("Recherche", "Search"),
        `<input id="find" type="search" placeholder="${t("Nom, code, plaque, reçu, montant…", "Name, code, plate, receipt, amount…")}"><div id="found">${lookup()}</div>`,
      );
      $("#find").focus();
      break;
    case "rate":
      rateDialog();
      break;
    case "calendar":
      calendar();
      break;
    case "live":
    case "replay": {
      const path = k === "live" ? "" : "/replay?" + x + "," + $("#replay select").value;
      const previous = replayPath;
      replayPath = path;
      try {
        await refresh();
      } catch (e) {
        replayPath = previous;
        throw e;
      }
      resetPeriod();
      render();
      $("#drawer").close();
      break;
    }
    case "jump": {
      const [dest, n] = x.split("/");
      $("#drawer").close();
      if (location.hash === "#" + dest + "-" + n) route();
      else location.hash = dest + "-" + n;
      break;
    }
    case "sort":
      order = sortKey === x ? -order : x === "name" || x === "vehicle" ? 1 : -1;
      sortKey = x;
      render();
      break;
    case "subset":
      subset = +x;
      render();
      break;
    case "statement":
      statement(x);
      break;
    case "holdGroup": {
      const q = Q.find((i) => i.key === x);
      show(
        t("Suspendre les reçus", "Hold receipts"),
        `<form id="holdGroup" class="stack" data-key="${esc(x)}">
        <div class="notice amber"><b>${esc(q.driver)} · ${money(sum(q.inferred, (k) => payment(k).amount))}</b>${t("Les reçus portant un code restent affectés. Rétablir les autres un par un dans Versements.", "Coded payments stay posted. Restore held receipts individually in Payments.")}</div>
        <small class="break">${q.inferred.map(esc).join(", ")}</small>${noteField()}${submit(t("Suspendre le groupe", "Hold group"))}</form>`,
        "issue:" + x,
      );
      break;
    }
    case "map":
      await downloadMap();
      break;
    case "till":
      till();
      break;
    case "incident":
      incident(x);
      break;
    case "cancelIncident":
    case "note":
      show(
        k === "note" ? t("Note de suivi", "Case note") : t("Annuler la saisie", "Void entry"),
        `<form id="${k}" class="stack" data-key="${esc(x)}"><b>${esc(x)}</b>${noteField()}${submit(t("Confirmer", "Confirm"))}</form>`,
      );
      break;
    case "restore":
      restore();
      break;
    case "backup":
      await backup();
      break;
    case "tone": {
      const field = $("#message"),
        signatures = ["Équipe LBP", "Bonne route ! L’équipe LBP", "Cordialement, l’équipe LBP"];
      let text = field.value.trimEnd();
      for (const line of signatures)
        if (text.endsWith(line)) text = text.slice(0, -line.length).trimEnd();
      field.value = text + "\n\n" + signatures[+x];
      document.querySelectorAll('#drawer [data-act^="tone:"]').forEach((el) => {
        el.classList.toggle("on", el.dataset.act === s);
        el.setAttribute("aria-pressed", String(el.dataset.act === s));
      });
      break;
    }
    case "close":
      $("#drawer").close();
      if (!portable) await checkDesk();
      break;
    case "menu":
      document.body.classList.toggle("menu");
      break;
    case "lang":
      en = x === "1";
      localStorage.lang = en ? "en" : "fr";
      render();
      break;
    case "filter":
      filter = +x;
      if (page === "payments") {
        payView = filter ? 1 : 0;
        displayLimit = 40;
      }
      render();
      break;
    case "collections":
      collections();
      break;
    case "allPayments":
      $("#drawer").close();
      location.hash = "payments";
      break;
    case "period":
      period = +x ? 21 : 7;
      collections();
      break;
    case "driver":
      driver(x);
      break;
    case "charge":
      charge(x);
      break;
    case "history":
      driver(x, 1);
      break;
    case "detail":
      driver(activeDriver, +x);
      break;
    case "pay":
      pay(x);
      break;
    case "car":
      car(x);
      break;
    case "adjust":
      adjust(x);
      break;
    case "draft":
      draft(x);
      break;
    case "copy":
      if ((await request("/rev")) !== R.rev) {
        await refresh();
        $("#drawer").close();
        return toast(
          t("Solde actualisé. Relisez le dossier.", "Balances updated. Check the account again."),
        );
      }
      await navigator.clipboard.writeText($("#message").value);
      $("#drawer").close();
      toast(t("Texte copié", "Draft copied"));
      break;
    case "issue":
      issue(x);
      break;
    case "csv":
      csv();
      break;
    case "summary":
      summary();
      break;
    case "print":
      window.print();
      break;
    case "cash":
      cash(x);
      break;
    case "import":
      imports();
      break;
    case "refund":
    case "retry":
      await test({ mode: k });
      break;
    case "reset":
      show(
        t("Réinitialiser", "Reset"),
        `<p>${window.RiveHost ? t("Réinitialiser les données de cette démo pour tous les participants ?", "Reset this demo for everyone using its link?") : t("Revenir aux sept fichiers fournis ? Les changements locaux seront archivés.", "Restore the seven original files? Local changes will be archived.")}</p>${btn("confirmReset", "RotateCcw", t("Confirmer", "Confirm"), "primary")}`,
      );
      break;
    case "confirmReset":
      await save("reset");
      break;
    case "mobileGuide":
    case "help":
      show(
        t("Guide rapide", "Quick guide"),
        `<p>${t("1. Dans Données, importez des fichiers complets et vérifiez la date de clôture. Les charges s’arrêtent la veille, les encaissements à l’heure indiquée.", "1. Under Data, update full files and check the close time. Charges end yesterday. Receipts include the cutoff time.")}</p><p>${t("2. Vérifiez les cas en attente et les reçus de caisse. Ouvrez un compte pour retrouver les jours dus et les paiements associés.", "2. Review exceptions and cash receipts. Open an account to trace charges and payments.")}</p><p>${t("3. Relisez les relances avant de les copier. Imprimez le rapport du jour. Les paiements simulés mettent à jour les soldes des chauffeurs.", "3. Check drafts before copying. Print the daily report. Simulated payments update driver balances.")}</p><p>${t("4. Choisissez « Me le rappeler plus tard » pour suspendre les relances. Vérifiez les chiffres avant toute action.", "4. Choose “Remind me later” on a driver’s account to pause reminders. Check the figures before acting.")}</p>${btn("map", "Download", t("Schéma du système · PDF", "System map · PDF"))}`,
      );
      break;
  }
}
document.addEventListener("click", (e) => {
  if (document.body.classList.contains("menu") && !e.target.closest(".top")) {
    document.body.classList.remove("menu");
    return;
  }
  if (!e.target.closest('[data-act="menu"]')) document.body.classList.remove("menu");
  if (e.target === $("#drawer") && e.clientX < e.target.getBoundingClientRect().left) e.target.close();
  const target = e.target.closest("[data-act]");
  if (target) {
    const source = target.closest("#answer .sources, #answer .aiReply");
    // A grouped charge or fleet day can lead to a second level of evidence.
    // Keep the original return point, including the answer's scroll position.
    const back = target.dataset.act.startsWith("aiCharge:") && $("#drawer .aiBack");
    const ask = source && $("#ask");
    const thread = ask && aiThreads.get(ask.dataset.code);
    // Restore the same passage and citation mode after opening a record,
    // including a record in an older exchange or a long list.
    const restore = thread && {
      turn: thread.turns.at(-1),
      top: $("#drawer").scrollTop,
      open: [...document.querySelectorAll("#answer details")].map((el) => el.open),
      focus: [...document.querySelectorAll("#answer button")].indexOf(target),
    };
    action(target.dataset.act).then(() => {
      if (back && $("#drawer").open && !$("#drawer .aiBack")) {
        $(".dhead").after(back);
      }
      if (thread && thread.turns.length && $("#drawer").open && !$("#ask")) {
        thread.restore = restore;
        $(".dhead").insertAdjacentHTML("afterend",
          act("assist:" + ask.dataset.code, ic("ArrowLeft") + t("Retour à la réponse", "Back to answer"), "link aiBack"));
      }
    }).catch(failure);
  }
});
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && !sim && !$("#drawer").open) {
    e.preventDefault();
    action("find");
  }
  if (e.key === "Escape") document.body.classList.remove("menu");
  if (
    e.key === "Enter" &&
    (e.ctrlKey || e.metaKey) &&
    e.target.matches("#ask textarea") &&
    !e.target.readOnly
  ) {
    e.preventDefault();
    e.target.form.requestSubmit();
  }
  if (["Enter", " "].includes(e.key) && e.target.matches("tr[data-act],.col[data-act]")) {
    e.preventDefault();
    e.target.click();
  }
});
document.addEventListener("input", (e) => {
  if (e.target.closest("#rate")) $("#projection").innerHTML = "";
  scheduleEstimate(e.target.form);
  if (e.target.id === "find") $("#found").innerHTML = lookup(e.target.value);
  if (e.target.matches("#till input[type=file],#restore input[type=file]")) {
    staged = null;
    $("#stage").innerHTML = "";
    e.target.form.querySelector("button").textContent = t("Prévisualiser", "Preview");
  }
  if (e.target.id === "search") {
    search = e.target.value;
    if (page === "payments" && search.trim() && !payView) {
      payView = 1;
      document.querySelectorAll("[data-act^='payView:']").forEach((b) => {
        b.classList.toggle("on", b.dataset.act === "payView:1");
        b.setAttribute("aria-pressed", String(b.dataset.act === "payView:1"));
      });
    }
    displayLimit = 40;
    updateResults();
  }
  if (e.target.matches("#fromDate,#toDate")) {
    fromDate = $("#fromDate").value;
    toDate = $("#toDate").value;
    $("#fromDate").max = toDate || R.cutoff.slice(0, 10);
    $("#toDate").min = fromDate || R.start;
    displayLimit = 40;
    updateResults();
  }
  if (e.target.closest("#import") && !e.target.closest("#preview")) {
    $("#drawer .error").textContent = "";
    $("#import").dataset.changed = "yes";
    preview = null;
    $("#preview").innerHTML = "";
    $("#import button").textContent = t("Prévisualiser", "Preview");
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "payer") {
    $("#reference").value = e.target.value;
    wallet();
  }
});
async function form(f) {
  let fields = Object.fromEntries(new FormData(f));
  if (f.id === "ownership") {
    await save("ownership", {...fields, driver: f.dataset.code});
    return agreement(f.dataset.code);
  }
  if (f.id === "reply")
    return recordMessage({ channel: "direct", driver: f.dataset.code, kind: f.dataset.kind, text: fields.text });
  if (f.id === "notification")
    return recordMessage({channel: "direct", driver: f.dataset.code, text: $("#message").value,
      kind: holds(f.dataset.code).length ? "proof" : "reminder"});
  if (f.id === "incoming") return recordMessage({ ...fields, channel: "group" });
  if (f.id === "ask") return askRive(f);
  if (f.id === "followUp" || f.id === "cancelFollowUp") fields.driver = f.dataset.code;
  if (f.id === "rate") return ratePreview(f, fields);
  if (f.id === "simulate") return test(fields);
  if (["restore", "till"].includes(f.id)) return stageForm(f, fields);
  if (["void", "adjust", "link", "note", "cancelIncident", "holdGroup"].includes(f.id))
    fields.key = f.dataset.key;
  if (f.id === "review") {
    if (fields.waive === "bill") {
      fields.authorize = "yes";
      fields.waive = false;
    }
    fields.key = f.dataset.key;
    fields.undo = !!Q.find((q) => q.key === fields.key).decision;
  }
  if (f.id === "import") {
    if (preview)
      return save("import", {
        ...preview,
        note: fields.note || "",
        confirmed: fields.confirmed === "on",
      });
    delete f.dataset.changed;
    fields.files = {};
    fields.appendWave = fields.appendWave === "on";
    for (let file of $("#files").files) {
      if (!R.files.includes(file.name) || fields.files[file.name])
        throw Error(file.name + " · " + t("Nom invalide ou répété", "Invalid or repeated name"));
      fields.files[file.name] = new TextDecoder("utf-8", {
        fatal: true,
      }).decode(await file.arrayBuffer());
    }
    let check = await request(api, { op: "preview", rev: R.rev, ...fields });
    if (f.dataset.changed || f !== $("#import") || !$("#drawer").open) return;
    $("#preview").innerHTML = previewSummary(check);
    $("#preview").scrollIntoView({ block: "nearest" });
    preview = fields;
    $("#import button").textContent = t("Appliquer", "Apply");
    return;
  }
  return save(f.id, fields);
}
document.addEventListener("submit", (e) => {
  e.preventDefault();
  let btn = e.target.querySelector("[type=submit]");
  if (e.target.id !== "ask") btn.disabled = true;
  form(e.target)
    .catch(failure)
    .finally(() => (btn.disabled = false));
});
function tip(e) {
  let box = $(".tip");
  if (!box) return;
  let bar = e.target.closest(".col");
  if (!bar) {
    box.style.display = "none";
    return;
  }
  let [date, paid, due] = bar.dataset.tip.split("|");
  box.innerHTML = `<b>${date}</b><br>${t("Encaissé", "Collected")} · ${paid}<br>${t("Attendu", "Expected")} · ${due}`;
  box.style.display = "block";
  box.style.left =
    Math.min(bar.offsetLeft + 70, box.parentElement.offsetWidth - box.offsetWidth - 8) + "px";
}
for (let evt of ["pointermove", "focusin", "click"]) document.addEventListener(evt, tip);
function route() {
  const [dest, option] = location.hash.slice(1).split("-");
  const max = { drivers: outstandingFilter, payments: 6, messages: 2, review: 1, cars: 3, data: 0 };
  page = Object.hasOwn(max, dest) ? dest : "home";
  filter = +option >= 0 && +option <= max[page] && Number.isInteger(+option) ? +option : 0;
  subset = page === "home" && ["1", "2", "3"].includes(option) ? +option : 0;
  resetPeriod();
  if (page === "payments" && filter) payView = 1;
  sortKey = "balance";
  order = -1;
  search = "";
  $("#drawer").close();
  window.scrollTo(0, 0);
  if (R) {
    render();
    openAskLink();
  }
}
window.onhashchange = route;
route();
(portable ? refresh() : managerStart()).catch((e) => {
  console.error(e);
  $("#root").textContent =
    t("Impossible d’ouvrir le registre · ", "Unable to open ledger · ") + e.message;
});
async function checkDesk() {
  if (!R || document.hidden) return;
  try {
    const rev = await request("/rev");
    if (R.replay || sim || rev <= R.rev) return;
    if ($("#drawer").open) {
      // Preserve cited evidence, drafts and active searches during refresh.
      const thread = $("#conversation");
      const idle = () => thread === $("#drawer[open] #conversation") &&
        !thread.querySelector(".aiEvidence") &&
        !$("#chatFind")?.value && !$("#reply textarea:not([readonly])")?.value &&
        !document.activeElement.matches("input,select,textarea");
      if (thread && idle()) {
        const snapshot = await request(api);
        if (!idle() || snapshot.rev <= R.rev || R.replay) return;
        const code = thread.dataset.driver;
        setDesk(snapshot);
        if (code && !Object.hasOwn(R.drivers, code)) $("#drawer").close();
        else chat(code);
        return;
      }
      if (!$("#deskChanged")) $(".dhead").insertAdjacentHTML("afterend",
        `<div id="deskChanged" class="notice amber">${t("Le registre a changé.", "The ledger changed.")}
        ${btn("reload","RefreshCw",t("Actualiser et fermer","Refresh and close"))}</div>`);
    } else if (!document.activeElement.matches("input,select,textarea")) await refresh();
  } catch { /* Keep the current view while the server is unavailable. */ }
}
if (!sim) {
  if (!window.RiveHost) setInterval(checkDesk, 3000);
  window.addEventListener("focus", checkDesk);
}
