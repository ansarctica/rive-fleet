// Operational views shared by the standalone file and the local server.
const portable = typeof offlineRequest !== "undefined";
const simulatorLink = () => (portable ? "?sim" : "/sim");
const mainLink = () => (portable ? "./" + location.pathname.split("/").at(-1) : "/");
let replayPath = "",
  sortKey = "balance",
  order = -1,
  subset = 0,
  staged = null;
const totalDebt = () => sum(debts(), (d) => d.balance);
const totalPaid = () => sum(D, (d) => d.received);
const currentReceipts = () =>
  sum(
    P.filter((p) => collected(p) && p.at.startsWith(R.cutoff.slice(0, 10))),
    (p) => p.amount,
  );
const uncertain = () => C.filter((c) => c.uncertain);
const replayLabel = () =>
  R.replay === "morning"
    ? t("Messages à la date choisie", "Messages through cutoff")
    : t("Réparations confirmées après coup", "Later repair confirmations included");
function calendar() {
  show(
    t("Historique de février 2027", "February 2027 history"),
    `<p>${t("Rejouer les fichiers fournis à 8 h GMT. Vos modifications restent dans le registre actuel.", "Replay the supplied files at 08:00 GMT. Your changes stay in the current workspace.")}</p>
    <form id="replay" class="stack"><label>${t("Preuves de réparation", "Repair evidence")}<select name="mode">
    <option value="morning">${t("Messages disponibles à 8 h", "Messages received by 08:00")}</option>
    <option value="reviewed" ${R.replay === "reviewed" ? "selected" : ""}>${t("Inclure les confirmations ultérieures", "Include later confirmations")}</option></select></label>
    <div class="dates">${Array.from({ length: 21 }, (_, i) => act("replay:" + (i + 2), i + 2, "btn " + (R.cutoff.startsWith("2027-02-") && Number(R.cutoff.slice(8, 10)) === i + 2 ? "primary" : ""))).join("")}</div>
    <small>${t("Les deux modes utilisent le registre fourni. Les 4, 10 et 11 février, les confirmations reçues plus tard modifient les exonérations.", "Both modes use the supplied register. On 4, 10 and 11 February, later messages affect the waivers.")}</small></form>
    ${R.replay ? btn("live", "ArrowLeft", t("Retour au registre", "Current close"), "primary") : btn("import", "CloudUpload", t("Nouvelle clôture", "Update close"))}`,
  );
}
function lookup(text = "") {
  const needle = fold(text.trim());
  if (!needle)
    return `<small>${t("Cherchez un nom, un code chauffeur, une plaque, un montant ou un numéro de reçu.", "Search by name, driver code, plate, amount or receipt ID.")}</small>`;
  const test = (...values) => fold(values.join(" ")).includes(needle);
  const group = (label, rows) =>
    rows.length ? `<h3>${label} · ${rows.length}</h3>${rows.slice(0, 10).join("")}` : "";
  const drivers = D.filter((d) => test(d.name, d.phone, d.code, d.vehicle)).map((d) =>
    act("driver:" + d.code, name(d) + "<b>" + money(d.balance) + "</b>", "item spread"),
  );
  const cars = C.filter((c) => test(c.plate, c.vehicle_code, c.make_model, c.driver)).map((c) =>
    act("car:" + c.vehicle_code, esc(c.vehicle_code + " · " + c.plate + " · " + c.make_model), "item"),
  );
  const receipts = P.filter((p) => test(p.id, p.name, p.driver, p.phone, p.memo, p.amount)).map((p) =>
    act(
      "pay:" + p.id,
      `<span class="break">${esc(p.id)}<small>${esc(p.name)} · ${day(p.at)}</small></span><b>${money(p.amount)}</b>`,
      "item spread",
    ),
  );
  return (
    group(t("Chauffeurs", "Drivers"), drivers) +
      group(t("Véhicules", "Vehicles"), cars) +
      group(t("Versements", "Payments"), receipts) || empty()
  );
}
function sorted(list) {
  return list
    .slice()
    .sort(
      (a, b) =>
        order *
        (typeof a[sortKey] === "string"
          ? a[sortKey].localeCompare(b[sortKey])
          : (a[sortKey] ?? -1) - (b[sortKey] ?? -1)),
    );
}
function sorter(key, label) {
  return act(
    "sort:" + key,
    label + ic(key !== sortKey ? "ChevronsUpDown" : order < 0 ? "ArrowDown" : "ArrowUp"),
    "sort",
  );
}
function reconciliation() {
  const credit = sum(D, (d) => Math.max(-d.balance, 0)),
    net = totalDebt() - credit,
    expected = sum(D, (d) => d.opening + d.expected);
  const pct = expected > 0 ? Math.round((1000 * totalPaid()) / expected) / 10 : null;
  return panel(
    info(
      t("Sur la période", "Period totals"),
      day(R.start) + " – " + day(R.cutoff),
      tag(pct == null ? "—" : num(pct) + " %", "green"),
    ) +
      `<div class="periodBody"><div class="meter"><i style="width:${Math.min(Math.max(pct || 0, 0), 100)}%"></i></div>${
        line(t("Encaissé", "Collected"), money(totalPaid())) +
        line(t("Attendu avec report", "Due incl. opening"), money(expected)) +
        line(t("Avoirs", "Credits"), money(credit)) +
        line(t("Solde net", "Net balance"), money(net))
      }</div>`,
    "periodBox",
  );
}
const waitingForCall = (d) => R.contact[d.code].waiting;
const readyForContact = (d) => R.contact[d.code].ready;
// The balance, collection holds and reminder date are independent facts.
// Give each account one display status without changing its contact policy.
const driverFilters = ["all", "overdue", "settled", "credit", "verify", "postponed"];
// The total opens all positive balances, including postponed and held accounts.
const outstandingFilter = driverFilters.length;
const collectionFilters = ["all", "overdue", "verify", "postponed"];
const statusLabels = () => ({
  all: t("Tous", "All"),
  settled: t("À jour", "Settled"),
  credit: t("Avoir", "Credit"),
  overdue: t("En retard", "Overdue"),
  verify: t("À vérifier", "Needs verification"),
  postponed: t("Reporté", "Postponed"),
});
function accountStatus(d) {
  if (d.balance < 0) return "credit";
  if (d.balance === 0) return "settled";
  if (R.contact[d.code].holds.length) return "verify";
  return waitingForCall(d) ? "postponed" : "overdue";
}
function statusReason(d, status) {
  if (status === "postponed") return day(d.followUp.date);
  if (status !== "verify") return "";
  const reasons = [...new Set(holds(d.code).map((q) => q.kind))];
  return reasons.map((kind) => L(kind)).join(" · ");
}
function statusCell(d) {
  const status = accountStatus(d);
  const detail = statusReason(d, status);
  return `<span class="accountStatus" data-status="${status}"><span>${statusLabels()[status]}</span>${detail ? `<small>${detail}</small>` : ""}</span>`;
}
function draftButton(d, cls = "") {
  const status = accountStatus(d);
  if (status === "verify") return btn("draft:" + d.code, "ClipboardCheck", checkLabel(), "check");
  if (status === "overdue") return btn("draft:" + d.code, "MessageSquareText", t("Relancer", "Draft reminder"), cls);
  return "";
}
function statusTabs(key, keys, drivers, selected) {
  const counts = { all: drivers.length };
  for (const d of drivers) {
    const status = accountStatus(d);
    counts[status] = (counts[status] || 0) + 1;
  }
  const labels = statusLabels();
  return tabs(key, keys.map((k) => labels[k] + "<span>" + (counts[k] || 0) + "</span>"), selected);
}
function followDate(d) {
  return (
    (waitingForCall(d) ? t("Rappeler le ", "Call on ") : t("Suivi du ", "Follow up from ")) +
    day(d.followUp.date, { day: "numeric", month: "short", year: "numeric" })
  );
}
function focusTable() {
  const overdue = debts();
  const selected = collectionFilters[subset];
  const rows = sorted(overdue.filter((d) => !subset || accountStatus(d) === selected));
  const header = info(
    t("Soldes à recouvrer", "Outstanding balances"),
    subset ? money(sum(rows, (d) => d.balance)) : "",
    statusTabs("subset", collectionFilters, overdue, subset),
  );
  const body = table(
    [
      sorter("name", t("Chauffeur", "Driver")),
      ">" + sorter("balance", t("Montant dû", "Amount due")),
      ">" + sorter("behind", t("Jours de retard", "Days behind")),
      t("Dernier versement", "Last payment"),
      t("Situation", "Status"),
      t("Action", "Action"),
      "",
    ],
    rows.map((d) => {
      const last = P.find(
        (p) => p.driver === d.code && p.kind === "payment" && p.amount > (p.reversed || 0),
      );
      const action = accountStatus(d) === "postponed"
        ? btn("followUp:" + d.code, "CalendarCheck", t("Modifier", "Reschedule"), "later")
        : draftButton(d);
      return tr("driver:" + d.code, [
        name(d, true),
        `~<b>${num(d.balance)} <em>F</em></b><small class="miniDays">${behind(d)} ${t("j", "d")}</small>`,
        "~" + tag(behind(d) + t(" j", " d"), d.behind >= 3 ? "red" : "amber"),
        last
          ? act(
              "pay:" + last.id,
              day(last.at),
              "lastPayment",
              t("Ouvrir le reçu", "Open receipt") + " · " + money(last.amount),
            )
          : "—",
        statusCell(d),
        action,
        ic("ChevronRight"),
      ]);
    }),
    "focus compact",
  );
  const blank = `<p class="empty">${overdue.length ? t("Aucun compte dans cette sélection.", "No accounts in this view.") : t("Tous les comptes sont à jour.", "All accounts are up to date.")}</p>`;
  return panel(
    header +
      (rows.length ? body : blank) +
      `<a href="#drivers" class="link foot">${t("Voir les ", "View all ") + D.length + t(" comptes", " accounts")}${ic("ArrowRight")}</a>`,
    "debtorPanel",
  );
}
function collections() {
  const yesterday = sum(
    P.filter((p) => collected(p) && p.at.startsWith(R.end)),
    (p) => p.amount,
  );
  show(
    t("Encaissements", "Collections"),
    `<div class="spread"><b class="big">${money(totalPaid())}</b>${act("allPayments", t("Versements", "Payments") + ic("ArrowRight"), "link")}</div>
    <div>${line(t("Hier", "Yesterday") + " · " + day(R.end), money(yesterday)) + line(t("Depuis minuit", "Since midnight"), money(currentReceipts()))}</div>` +
      chart() +
      reconciliation() +
      `<small>${t("Les barres s’arrêtent à hier. Le total inclut les versements affectés jusqu’à la clôture, remboursements déduits et cautions exclues.", "Bars end yesterday. The total includes matched receipts through the cutoff, less refunds and excluding deposits.")}</small>`,
  );
}
function home() {
  return (
    heading(
      t("Vue d’ensemble", "Overview"),
      `<span class="place">Abidjan</span>${stamp()}`,
      btn("summary", "FileText", t("Rapport du jour", "Daily report")) +
        btn("cash", "Plus", t("Saisir un reçu", "Add receipt"), "primary"),
    ) +
    totals() +
    focusTable()
  );
}
function statement(code) {
  const d = R.drivers[code],
    c = R.cars[d.vehicle],
    last = P.filter((x) => x.driver === code && collected(x)).slice(0, 5);
  show(
    t("Aperçu chauffeur", "Driver preview"),
    `<small>${t("Aperçu interne en français · aucune publication", "Internal French preview · nothing published")}</small>
    <section class="driverPhone" lang="fr"><b>${esc(d.name)} · ${esc(code)}</b><p>${esc(d.vehicle)} · ${esc(c?.plate ?? "—")}</p>
    <small>${esc(R.cutoff.replace("T", " "))} GMT</small>
    <div class="phoneHero"><p>${d.balance < 0 ? "Avoir" : "Reste à payer"}</p><strong>${money(Math.abs(d.balance))}</strong>
    <p>${holds(code).length ? "Solde provisoire · vérification en cours" : d.status === "left" ? "Contrat terminé" : d.status === "planned" ? "Contrat à venir" : d.balance <= 0 ? "Vous êtes à jour" : "Retard · " + String(behind(d)).replace(".", ",") + " j"}</p></div>
    ${line("Report", money(d.opening)) + line("Journées dues", money(d.expected)) + line("Versements nets", money(d.received)) + line("Caution sur la période", money(d.deposit))}
    <h3>Derniers versements</h3>${last.map((x) => line(day(x.at) + " · " + (x.kind === "refund" ? "Remboursement" : x.source === "Wave" ? "Wave" : "Caisse"), money(x.amount))).join("") || "—"}
    ${chatRows(code).filter(outgoing).slice(-1).map(m =>
      `<h3>Notification WhatsApp · simulation</h3><p class="break">${esc(m.text)}</p><small>${esc(m.at.replace("T", " "))} GMT</small>`).join("")}
    <h3>Rachat du véhicule</h3><p>${R.ownership[code] ? "Simulation · " + money(R.ownership[code].accumulated) + " / " + money(R.ownership[code].target) : "En attente des conditions signées."} La caution reste séparée.</p><small>Une erreur ? Présentez le reçu et votre code au bureau de Yopougon.</small></section>`,
    "driver:" + code,
  );
}
function rides(d) {
  const days = d.days.filter((x) => x.trips != null);
  const gross = sum(days, (x) => x.gross);
  const daily = days.length
    ? line(t("Jours renseignés", "Recorded days"), num(days.length)) +
      line(t("Brut par jour renseigné", "Gross per recorded day"), money(Math.round(gross / days.length)))
    : "";
  return (
    `<div class="box">${line(t("Courses", "Trips"), num(sum(days, (x) => x.trips))) + line(t("Recettes brutes", "Gross fares"), money(gross)) + daily + line(t("Heures en ligne", "Online hours"), num(Math.round(sum(days, (x) => x.hours) * 10) / 10))}</div><small>${t("Activité uniquement. Les recettes des courses ne règlent pas les versements.", "Activity only. Trip earnings do not settle driver charges.")}</small>` +
    table(
      [t("Jour", "Day"), t("Courses", "Trips"), ">h", ">FCFA"],
      days.map((x) =>
        tr("charge:" + x.date, [day(x.date), num(x.trips), "~" + num(x.hours), "~" + num(x.gross)]),
      ),
    )
  );
}
function officeTools() {
  const storage = window.RiveHost
    ? t("Démo hébergée · Utilisez uniquement des données fictives. Les personnes qui ont le lien partagent vos modifications.",
        "Hosted demo · Use fictional data only. Anyone with your share link can view and edit this fleet.")
    : portable
      ? t("Fichier autonome · données dans ce navigateur. Sauvegardez avant de déplacer le fichier.", "Standalone file · data in this browser. Back up before moving the file.")
      : t("Données sur cet ordinateur · sauvegardes dans .local", "Local computer · revisions in .local");
  return panel(
    info(t("Opérations", "Operations")) +
      `<div class="actions toolbox"><a class="btn" target="_blank" rel="opener" href="${simulatorLink()}">${ic("FlaskConical")}${t("Simulation Wave", "Wave simulation")}${ic("ArrowUpRight")}</a>${btn("till", "Banknote", t("Importer la caisse", "Import cash register"))}${btn("incident", "Wrench", t("Saisir un arrêt", "Log downtime"))}${btn("rate", "SlidersHorizontal", t("Tester un tarif", "Test a rate"))}${btn("backup", "Download", t("Sauvegarder", "Back up")) + btn("restore", "Upload", t("Restaurer", "Restore"))}</div>
    <p class="toolbox muted">${storage}</p>`,
  );
}
function till() {
  staged = null;
  show(
    t("Caisse journalière", "Daily cash register"),
    `<form id="till" class="stack"><p>${t("Importer une journée terminée à partir du 22 février. Comparer le total des reçus avec la caisse, cautions comprises.", "Import one completed day from 22 February onward. Count receipts including deposits against the till.")}</p><small class="break">receipt_id,timestamp,driver_code,amount_xof,purpose</small><input type="file" name="register" accept=".csv" required><div id="stage"></div>${submit(t("Prévisualiser", "Preview"))}</form>`,
  );
}
function incident(vehicle = "") {
  show(
    t("Saisir un arrêt", "Log downtime"),
    `<form id="incident" class="stack"><p>${t("Une journée par fiche. Les frais restent dus jusqu’à vérification dans À vérifier.", "One day per entry. Charges remain due until a separate decision in Review.")}</p>
    <label>${t("Véhicule", "Vehicle")}<select name="vehicle" required><option value="">—</option>${C.map((c) => `<option ${vehicle === c.vehicle_code ? "selected" : ""} value="${esc(c.vehicle_code)}">${esc(c.vehicle_code + " · " + c.plate)}</option>`).join("")}</select></label>
    <label>Date<input type="date" name="date" value="${R.end}" min="${R.start}" max="${R.cutoff.slice(0, 10)}" required></label>
    <label>${t("Signalé par", "Reported by")}<input name="reviewer" minlength="2" maxlength="80" required></label>${noteField()}${submit(t("Ouvrir le dossier", "Create case"))}</form>`,
  );
}
function restore() {
  staged = null;
  show(
    t("Restaurer", "Restore workspace"),
    `<form id="restore" class="stack"><p>${t("Utiliser uniquement vos propres sauvegardes Rive. Vérifier le total avant de remplacer ce registre.", "Use only trusted Rive backups. Check the total before replacing this workspace.")}</p><input type="file" name="backup" accept=".json" required><div id="stage"></div>${submit(t("Prévisualiser", "Preview"))}</form>`,
  );
}
async function stageForm(f, fields) {
  if (staged)
    return save(f.id, { ...staged, counted: fields.counted, confirmed: fields.confirmed === "on" });
  const file = f.querySelector("input[type=file]").files[0],
    batch = f.id === "till";
  const contents = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  const payload = batch ? { register: contents } : { backup: JSON.parse(contents) };
  const check = await request(api, { op: f.id + "Preview", rev: R.rev, ...payload });
  if (!f.isConnected || f.querySelector("input[type=file]").files[0] !== file) return;
  staged = payload;
  $("#stage").innerHTML = batch
    ? `<b>${day(check.date)} · ${check.added} ${t("ajouts", "new")} · ${check.repeated} ${t("doublons", "repeats")}</b>
    ${table(
      ["ID", t("Compte", "Account"), ">FCFA", t("Motif", "Purpose")],
      check.rows.map(([id, c, a, k]) => tr("", [esc(id), esc(c), "~" + num(a), L(k)])),
    )}
    ${line(t("Déjà enregistré", "Already recorded"), money(check.existing)) + line(t("Total du jour", "Daily total"), money(check.total))}
    <label>${t("Total de caisse vérifié", "Counted cash")} · FCFA<input type="number" required name="counted" min="0"></label>`
    : `<div class="notice amber">${esc(check.cutoff)} GMT · Rev. ${num(check.rev)} · ${money(check.debt)}</div><label class="agree"><input type="checkbox" name="confirmed" required>${t("Remplacer le registre actuel", "Replace current workspace")}</label>`;
  f.querySelector("button[type=submit]").textContent = t("Appliquer", "Apply");
}
async function backup() {
  const body = JSON.stringify(await request(api, { op: "backup", rev: R.rev }));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type: "application/json" }));
  a.download = "Rive-" + R.cutoff.slice(0, 10) + "-r" + R.rev + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function rateDialog() {
  const categories = [...new Set(C.map((c) => c.category))];
  show(
    t("Tester un tarif", "Test a rate"),
    `<form id="rate" class="stack"><p>${t("Simulation sur le registre actuel. Les comptes restent inchangés.", "Scenario using the current ledger. No changes will be saved.")}</p>
  <label>${t("Catégorie", "Category")}<select name="category">${categories.map((k) => "<option>" + esc(k) + "</option>").join("")}</select></label>
  <label>${t("À partir du", "Effective from")}<input type="date" name="since" min="${R.start}" max="${R.end}" required value="${R.start}"></label>
  <label>${t("Tarif par jour", "Daily rate")} · FCFA<input name="rate" type="number" min="1" max="99999999" value="12000" required></label>
  ${submit(t("Comparer les soldes", "Compare balances"))}<div id="projection"></div></form>`,
  );
}
async function ratePreview(f, fields) {
  const res = await request(api, { op: "rate", rev: R.rev, ...fields });
  if (!f.isConnected || JSON.stringify(Object.fromEntries(new FormData(f))) !== JSON.stringify(fields))
    return;
  $("#projection").innerHTML =
    `<div class="notice blue"><b>${t("Retard simulé", "Simulated overdue")}</b>${money(totalDebt())} → ${money(res.overdue)}</div>` +
    table(
      [
        t("Compte", "Account"),
        ">" + t("Avant", "Before"),
        ">" + t("Après", "After"),
        ">" + t("Jours", "Days"),
      ],
      res.changes.map(([code, a, b, d]) =>
        tr("", [esc(code), "~" + num(a), "~" + num(b), "~" + (d == null ? "—" : num(d))]),
      ),
    );
}
let pendingEstimate;
function scheduleEstimate(f) {
  clearTimeout(pendingEstimate);
  if (!f?.querySelector(".impact")) return;
  f.querySelector(".impact").innerHTML = "";
  pendingEstimate = setTimeout(() => estimate(f), 240);
}
async function downloadMap() {
  const lang = en ? "en" : "fr",
    a = document.createElement("a");
  a.download = "Rive-" + lang + ".pdf";
  if (portable) a.href = "data:application/pdf;base64," + systemMaps[lang];
  else {
    const response = await fetch("/system-" + lang + ".pdf", {headers:managerHeader()});
    if (!response.ok) throw Error(t("Plan indisponible", "Unable to download the diagram"));
    a.href = URL.createObjectURL(await response.blob());
  }
  a.click();
  if (!portable) setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
// Use the same transaction code for an impact preview and for saving. The revision
// is checked again on commit. Only show a preview while its input is current.
async function estimate(f) {
  if (f.id === "note" || !f.isConnected || !f.checkValidity()) return;
  const form = () => Object.fromEntries(new FormData(f));
  const input = JSON.stringify(form()),
    data = form();
  if (f.dataset.key) data.key = f.dataset.key;
  if (f.id === "review") {
    data.undo = !!Q.find((q) => q.key === data.key)?.decision;
    if (data.waive === "bill") {
      data.authorize = "yes";
      data.waive = false;
    }
  }
  try {
    const res = await request(api, { op: f.id, rev: R.rev, estimate: true, ...data });
    if (!f.isConnected || JSON.stringify(form()) !== input) return;
    f.querySelector(".impact").innerHTML = res.changes.length
      ? `<div class="notice blue"><b>${t("Après validation", "After approval")}</b>${res.changes
          .map(
            ([code, a, b, c, d]) =>
              (a !== b ? line(esc(code), num(a) + " → " + money(b)) : "") +
              (c !== d ? line(esc(code) + " · " + L("deposit"), num(c) + " → " + money(d)) : ""),
          )
          .join("")}${line(t("Retard total", "Total overdue"), money(res.debt))}</div>`
      : "";
  } catch (e) {
    if (f.isConnected && JSON.stringify(form()) === input)
      f.querySelector(".impact").textContent = e.message;
  }
}
