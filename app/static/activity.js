// Show the reconciliation for the whole selection and reveal individual entries on demand.
let payView = 0,
  displayLimit = 40,
  fromDate = "",
  toDate = "";
function resetPeriod() {
  payView = 0;
  displayLimit = 40;
  fromDate = toDate = "";
}
function paymentFilters() {
  return `<div class="range">
    <label>${t("Du", "From")}<input type="date" id="fromDate" value="${fromDate}" min="${R.start}" max="${toDate || R.cutoff.slice(0, 10)}"></label>
    <label>${t("Au", "To")}<input type="date" id="toDate" value="${toDate}" min="${fromDate || R.start}" max="${R.cutoff.slice(0, 10)}"></label>
    ${act("clearDates", ic("X"), "icon", t("Effacer les dates", "Clear dates"))}
    ${tabs("payView", [t("Par jour", "By day"), t("Reçus", "Receipts")], payView)}</div>`;
}
function updateResults() {
  $("#results").innerHTML = results();
  if ($("#csvCount"))
    $("#csvCount").textContent = (page === "drivers" ? visibleDrivers() : visiblePayments()).length;
}
function paymentGroups() {
  const rows = visiblePayments();
  if (!rows.length)
    return `<div class="empty">${t("Aucun mouvement pour cette sélection.", "No transactions in this selection.")}</div>`;
  const posted = rows.filter(collected);
  const net = sum(posted, (p) => p.amount);
  const deposits = sum(
    rows.filter((p) => p.driver && p.kind === "deposit"),
    (p) => p.amount,
  );
  const intro = `<div class="selection">${num(rows.length)} ${t("mouvements", "transactions")}<span>${t("Encaissé net", "Net collected")} <b>${money(net)}</b></span>${deposits ? `<span>${L("deposit")} <b>${money(deposits)}</b></span>` : ""}</div>`;
  const more = (n) =>
    n > displayLimit
      ? act(
          "more",
          t("Afficher la suite", "Load more") + " · " + num(n - displayLimit) + ic("ChevronDown"),
          "link more",
        )
      : "";
  if (payView) return intro + payments(rows.slice(0, displayLimit)) + more(rows.length);
  const groups = new Map();
  for (const p of rows) {
    const date = p.at.slice(0, 10);
    if (!groups.has(date)) groups.set(date, []);
    groups.get(date).push(p);
  }
  const unsolved = new Set(unknown());
  return (
    intro +
    Array.from(groups)
      .slice(0, displayLimit)
      .map(([date, items], i) => {
        const gross = items.filter(collected);
        const total = sum(gross, (p) => p.amount);
        const held = items.filter((p) => unsolved.has(p) || p.kind === "processing").length;
        const atTill = gross.filter((p) => ["Cash", "Office"].includes(p.source));
        const counts = items.length + t(" opération", " transaction") + (items.length > 1 ? "s" : "");
        return `<details class="dayGroup" data-date="${date}" ${i === 0 ? "open" : ""}><summary>
      ${ic("ChevronRight")}<b>${day(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" })}</b>
      <small>${counts}${held ? " · " + held + t(" en attente", " pending") : ""}</small>
      <span>${money(total)}</span></summary>
      <div class="entries">${atTill.length ? `<small>${t("Dont espèces", "Including cash")} · ${money(sum(atTill, (p) => p.amount))}</small>` : ""}</div>
    </details>`;
      })
      .join("") +
    more(groups.size)
  );
}
document.addEventListener(
  "toggle",
  (e) => {
    const group = e.target;
    if (!group.matches("details.dayGroup[open]") || group.querySelector("table")) return;
    group
      .querySelector(".entries")
      .insertAdjacentHTML(
        "beforeend",
        payments(visiblePayments().filter((p) => p.at.startsWith(group.dataset.date))),
      );
  },
  true,
);

// A service day belongs to the driver assigned on that date. Opening debt
// has no vehicle, daily rate or observation and never belongs in these totals.
function serviceDays(matches) {
  return D.flatMap(({ code, days }) =>
    days.filter((c) => c.date !== "opening" && matches(c)).map((c) => ({ code, ...c })),
  ).sort((a, b) =>
    b.date.localeCompare(a.date) ||
    Number(a.trips == null) - Number(b.trips == null) ||
    a.code.localeCompare(b.code),
  );
}

function serviceDayButton(c) {
  const billing = c.due
    ? money(c.due) + t(" dus · ", " charged · ") + money(c.left) + t(" restants", " unpaid")
    : money(c.rate) + t(" exonérés", " waived");
  const activity = c.trips == null
    ? t("Aucun relevé Yango", "No Yango record")
    : num(c.trips) + (c.trips === 1 ? t(" course · ", " trip · ") : t(" courses · ", " trips · ")) + money(c.gross);
  return act(
    "aiCharge:" + c.code + "|" + c.date,
    sq("CalendarDays") +
      `<span class="break"><b>${esc(c.code)} · ${day(c.date)}</b>
        <small>${esc(c.vehicle)} · ${L(c.reason)}</small>
        <small>${billing}</small><small>${activity}</small></span>` + ic("ChevronRight"),
    "item",
  );
}

function showServiceDays(title, rows, totals, extra = "", back = "") {
  const recorded = rows.filter((c) => c.trips != null);
  const coverage = num(recorded.length) + " / " + num(rows.length);
  const activity = recorded.length
    ? line(t("Courses enregistrées", "Recorded trips"), num(sum(recorded, (c) => c.trips))) +
      line(t("Recettes brutes", "Gross fares"), money(sum(recorded, (c) => c.gross)))
    : "";
  const missing = recorded.length < rows.length
    ? `<small>${t("L’activité des chauffeurs sans relevé est inconnue.", "Activity is unknown for assignments without a record.")}</small>`
    : "";
  const evidence = rows.length
    ? `<div class="box dayActivity"><h3>${t("Activité Yango", "Yango activity")}</h3>
        ${line(t("Journées renseignées / affectées", "Recorded / assigned driver-days"), coverage)}
        ${activity}${missing}</div>
      <details class="serviceDays"><summary>${t("Détail des journées", "View service days")} · ${num(rows.length)}</summary></details>`
    : "";
  show(title, `<div class="dayTotals">${totals}</div>` + evidence + extra, back);
  // A common category can include hundreds of rows. Only build them on request.
  const details = $("#drawer .serviceDays");
  if (details) {
    details.ontoggle = () => {
      if (!details.open) return;
      details.ontoggle = null;
      details.insertAdjacentHTML("beforeend", rows.map(serviceDayButton).join(""));
    };
  }
}

function paymentsForDate(date) {
  const entries = P.filter((p) => p.at.startsWith(date));
  const total = sum(entries.filter(collected), (p) => p.amount);
  const rows = serviceDays((c) => c.date === date);
  // The cutoff includes today's receipts, while service data ends yesterday.
  const charges = date > R.end
    ? line(t("Journées arrêtées au", "Service days through"), day(R.end))
    : line(t("Journées dues", "Charges"), money(sum(rows, (c) => c.due)));
  showServiceDays(
    day(date, { weekday: "long", month: "long", day: "numeric", year: "numeric" }),
    rows,
    charges + line(t("Encaissé net", "Net collected"), money(total)),
    entries.length
      ? `<h3>${t("Mouvements", "Transactions")} · ${num(entries.length)}</h3>` + payments(entries, true)
      : `<small>${t("Aucun mouvement à cette date.", "No transactions on this date.")}</small>`,
    "collections",
  );
}

function assistantReason(key) {
  const rows = serviceDays((c) => c.reason === key);
  if (!rows.length) return;
  showServiceDays(
    key === "sunday" ? t("Dimanches exonérés", "Free Sundays") : L(key),
    rows,
    `<small>${day(R.start)} – ${day(R.end)}</small>` +
      line(t("Journées affectées", "Assigned driver-days"), num(rows.length)) +
      line(t("Exonéré au tarif du jour", "Waived at daily rates"), money(sum(rows, (c) => c.rate - c.due))) +
      line(t("Montant dû", "Charges"), money(sum(rows, (c) => c.due))) +
      line(t("Reste à payer", "Outstanding"), money(sum(rows, (c) => c.left))),
  );
}

function insurance(c) {
  const n = c.insuranceDays;
  if (c.insuranceStatus === "unknown") return tag(t("Date manquante", "Missing date"), "amber");
  if (c.insuranceStatus === "expired") return tag(t("Expirée", "Expired"), "red");
  if (c.insuranceStatus === "soon")
    return tag(n ? t("Dans ", "In ") + n + t(" j", " d") : t("Aujourd’hui", "Today"), "amber");
  return esc(c.insurance_valid_until);
}
function followUp(code, cancel = false) {
  const d = R.drivers[code];
  const next = new Date(Date.parse(R.cutoff.slice(0, 10)) + 86400000).toISOString().slice(0, 10);
  const current = d.followUp;
  show(
    t("Suivi du chauffeur", "Driver follow-up"),
    name(d) +
      `<form id="${cancel ? "cancelFollowUp" : "followUp"}" class="stack" data-code="${esc(code)}">
      ${current ? `<div class="notice blue"><b>${followDate(d)}</b>${esc(current.note)}</div>` : ""}
      ${
        cancel
          ? t("Renseignez le motif de fin du suivi.", "Record why you are ending this follow-up.")
          : `<p>${t("Les relances sont suspendues jusqu’à la clôture de cette date. Le solde et les vérifications restent inchangés.", "Pause reminders until the close on this date. The balance and evidence checks stay unchanged.")}</p>
        <label>${t("Date de rappel", "Follow-up date")}<input type="date" name="date" required min="${next}" value="${waitingForCall(d) ? current.date : next}"></label>`
      }
      ${noteField()}${submit(cancel ? t("Terminer le suivi", "End follow-up") : t("Enregistrer le suivi", "Save follow-up"))}
    </form>${!cancel && current ? act("cancelFollowUp:" + code, t("Terminer le suivi", "End follow-up"), "link") : ""}`,
    "driver:" + code,
  );
}
function accountTools(d) {
  const code = d.code;
  return `<div class="actions accountTools">
    ${!portable && !R.replay ? btn("access:" + code, "Smartphone", t("Accès chauffeur","Driver access")) : ""}
    ${btn("statement:" + code, "Eye", t("Aperçu", "Preview"))}
    ${d.balance > 0 && !R.replay ? btn("followUp:" + code, "CalendarCheck", d.followUp ? followDate(d) : t("Planifier un suivi", "Schedule follow-up")) : ""}
    ${!R.replay ? btn("chat:" + code, "MessageSquareText", "WhatsApp") : ""}
    ${assistantButton(code)}
    </div>`;
}

function schedule(d) {
  const starting = d.days.find((c) => c.date === "opening");
  const groups = new Map();
  for (const c of d.days) {
    if (c.date === "opening") continue;
    const month = c.date.slice(0, 7);
    if (!groups.has(month)) groups.set(month, []);
    groups.get(month).push(c);
  }
  const keys = [t("Réglé", "Paid"), t("Partiel", "Partial"), t("Impayé", "Unpaid"), t("Non dû", "Free")];
  const state = (c) => (!c.due ? 3 : !c.left ? 0 : c.left < c.due ? 1 : 2);
  const head = `<div class="dayKey">${keys.map((label, i) => `<span class="state${i}">${label}</span>`).join("")}</div>`;
  const months = Array.from(groups)
    .reverse()
    .map(([month, items], i) => {
      const gaps = (new Date(month + "-01T00:00:00Z").getUTCDay() + 6) % 7;
      const days = items
        .map((c) => {
          const n = Number(c.date.slice(-2)),
            type = state(c);
          const title =
            day(c.date) +
            " · " +
            L(c.reason) +
            " · " +
            keys[type] +
            " · " +
            money(c.left) +
            t(" restant", " outstanding");
          return `<button type="button" data-act="charge:${c.date}" title="${esc(title)}" aria-label="${esc(title)}" class="state${type}" style="grid-area:${2 + Math.floor((n - 1 + gaps) / 7)}/${1 + ((n - 1 + gaps) % 7)}">${n}</button>`;
        })
        .join("");
      return `<details class="month" ${i === 0 ? "open" : ""}><summary>${day(month + "-01", { month: "long", year: "numeric" })}</summary>
      <div class="dayGrid">${t("L M M J V S D", "M T W T F S S")
        .split(" ")
        .map((w) => `<small>${w}</small>`)
        .join("")}${days}</div></details>`;
    })
    .join("");
  return `<div>${head}${starting ? act("charge:opening", t("Report restant", "Remaining opening debt") + " · " + money(starting.left) + ic("ChevronRight"), "item") : ""}${months || (starting ? "" : empty())}</div>`;
}
function allocationLink(p, dayKey, value) {
  const reversal = p.original && p.original === dayKey;
  if (dayKey === "credit" || (!p.driver && !reversal)) return line(day(dayKey), money(value));
  const dest = reversal ? "pay:" + dayKey : "applied:" + p.id + ":" + dayKey;
  return act(
    dest,
    "<span>" +
      (reversal ? esc(dayKey) : day(dayKey)) +
      "</span><b>" +
      money(value) +
      ic("ChevronRight") +
      "</b>",
    "spread listrow allocation",
  );
}
