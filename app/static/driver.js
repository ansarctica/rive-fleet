// The local picker lists names and IDs only. Amounts, funded days,
// review outcomes and purchase progress all come from the server's ledger.
"use strict";
const $ = (selector) => document.querySelector(selector);
const root = $("#app"),
  sheet = $("dialog"),
  demo = location.search === "?demo",
  key = (demo ? "rive.driver.demo" : "rive.driver") + (window.RiveHost?.suffix || "");
let en = localStorage.driverLang === "en",
  account,
  page = "home",
  part = "payments";
let toastTimer,
  lastSeen,
  pending = false,
  busy = false,
  generation = 0,
  touched = false;
const t = (fr, eng) => (en ? eng : fr);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const num = (n) =>
  Number(n)
    .toLocaleString(en ? "en-US" : "fr-FR")
    .replaceAll("\u202f", "\u00a0");
const money = (n) => num(n) + " FCFA";
function date(value, full = false) {
  if (value === "credit") return t("Avoir disponible", "Available credit");
  if (value === "opening") return t("Report initial", "Opening balance");
  return new Date(value.slice(0, 10) + "T00:00:00Z").toLocaleDateString(en ? "en-GB" : "fr-FR", {
    day: "numeric",
    month: full ? "long" : "short",
    year: full || account.start.slice(0, 4) !== account.end.slice(0, 4) ? "numeric" : undefined,
    timeZone: "UTC",
  });
}
const time = (value) => date(value) + " · " + esc(value.slice(11, 16)) + " GMT";
icons.Home = '<path d="m3 10 9-7 9 7v10H3z"/><path d="M9 20v-7h6v7"/>';
const icon = (k) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true">${icons[k]}</svg>`;
const btn = (action, text, symbol, cls = "outline") =>
  `<button type="button" data-action="${esc(action)}" class="${cls}">${symbol ? icon(symbol) : ""}${text}</button>`;
const circle = (action, symbol, label) =>
  `<button class="circle" aria-label="${label}" type="button" data-action="${action}">${icon(symbol)}</button>`;
const brand = '<div class="brand"><img src="/mark.svg" alt="">Rive</div>';
const line = (label, value) => `<div class="line"><span>${label}</span><b>${value}</b></div>`;
const entry = (act, label, hint = "", amount = "", symbol = "") =>
  `<button type="button" data-action="${esc(act)}" class="entry">${symbol ? '<span class="tile">' + icon(symbol) + "</span>" : ""}
   <span class="copy">${label}${hint ? "<small>" + hint + "</small>" : ""}</span>
   ${amount ? "<strong>" + amount + "</strong>" : ""}${icon("ChevronRight")}</button>`;
const submit = (text) =>
  `<div role="alert" class="error"></div><button type="submit" class="primary">${text}</button>`;
const list = (items) =>
  `<div class="list">${items.join("") || "<small>" + t("Aucune opération sur la période.", "No entries for this period.") + "</small>"}</div>`;
const locale = () => btn("lang", t("EN", "FR"), "Globe", "link");
const demoLabel = () =>
  demo ? '<span class="tag">' + icon("FlaskConical") + t("ESSAI", "TEST") + "</span>" : "";
const stateText = () =>
  account.hold
    ? account.balance < 0
      ? t("Avoir en vérification", "Credit under review")
      : t("Solde en vérification", "Balance under review")
    : account.balance < 0
      ? t("Avoir disponible", "Available credit")
      : account.balance === 0
        ? t("Vous êtes à jour", "Up to date")
        : t("Reste à payer", "Amount due");
const rateText = () => (account.car?.rate ? money(account.car.rate) + t(" / jour", " / day") : "—");
const lastPayment = () => account.payments.find((p) => p.kind === "payment" && p.reversed < p.amount);
const receipt = (id) => account.payments.find((p) => p.id === id);
const lookupDay = (value) => account.days.find((d) => d.date === value);
const balanceLine = () =>
  line(
    account.balance < 0 ? t("Avoir", "Credit") : t("Reste dû", "Amount due"),
    money(Math.abs(account.balance)),
  );
const canSimulate = () => account.demo && !account.hold && account.balance > 0 && account.wallet > 0;
const reportButton = (cls = "outline") =>
  btn("claim", t("Paiement manquant ?", "Missing payment?"), "ReceiptText", cls);
const scene = `<svg class="scene" viewBox="0 0 440 195" fill="none" aria-hidden="true">
  <circle cx="380" cy="84" r="34" fill="#ffcd87"/>
  <path fill="#58bc98" d="M0 147h110v-12h24v-6h24v4h26v-16h8v-9h14v27h23v-12h16V90h11v-8h9v42h11V96h16v29h6v-19h14v29h13v-5h15v-10h11v-12h14v8h9V98h10V87h8v38h16V70h22v45h20v44H0z"/>
  <path d="M0 153h440v42H0z" fill="#29997d"/>
  <g stroke="#95e5ba" stroke-width="1.2"><path d="M357 164h38m-47 4h52m-36 5h24m-51 9h27m-110-13h32m115 13h39m-245-8h20m154 13h23"/></g>
  <path d="M0 133Q170 149 266 145T440 132" stroke="#045347" stroke-width="8"/>
  <g stroke="#075b4b" stroke-width="5"><path d="M218 147v14m49-14v14m50-19v18m56-22v20m45-23v23"/></g>
  <g stroke="#a9ebc1" stroke-width="1.1" opacity=".85">
  <path d="M217 142 313 55l86 78M234 143l79-80 71 71M249 143l64-71 56 64M265 141l48-60 41 56M281 141l32-51 26 49M296 141l17-42 14 41"/>
  <path stroke-width="2" d="M0 128Q170 144 266 140T440 127"/></g>
  <path d="M308 153 311 46h5l6 107h-5l-4-68-1 68z" fill="#d5f4d7"/>
  <path d="M314 46h2l6 107h-3z" fill="#08594e"/>
  <path fill="#074d42" d="M410 195c14-15 8-15 30-21v21zM429 187q-1-47-12-72c9 11 16 44 19 72z"/>
  <path fill="#074d42" d="M418 117q-11-16-29 3 17-7 29 0-7-4-14 15 9-12 15-14 8 2 14 11-1-10-12-13 8-11 19-10-13-7-21 6 1-17-12-18 11 9 11 20"/>
  <path d="M341 53q4-3 8 1 2-5 7-4m-6-10q4-2 7 1 1-4 6-4" stroke="#a3e8c3" stroke-width="1.5" stroke-linecap="round"/>
</svg>`;
const carArt = `<svg viewBox="0 0 282 107" aria-hidden="true">
  <ellipse fill="#b1dbcc" cx="143" cy="95" rx="132" ry="7"/>
  <path d="M12 58q4-12 19-14l28-6L97 14q11-8 47-7l36 2q15 1 28 12l24 19 31 7q10 2 10 14v21H9z" fill="#fafffd" stroke="#176452" stroke-width="3"/>
  <path d="M72 38l31-20q12-7 42-5l-2 25zm80-25 29 1q11 1 22 10l17 14h-68z" fill="#196253"/>
  <path d="M22 71h242v12H22z" fill="#74b69d"/>
  <g stroke="#14493f" stroke-width="11" fill="#d7e9e2"><circle cx="56" cy="78" r="16"/><circle cx="225" cy="78" r="16"/></g>
  <path d="M13 56h23l-9 7H12m247-11h13v9h-8z" fill="#ffbe70"/>
  <path d="M145 44v28m-18-21h9m57 0h9" stroke="#21715c" stroke-width="3" stroke-linecap="round"/>
</svg>`;

const searchable = (value) =>
  value
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[\s'’.-]/g, "");
const initials = (name) =>
  esc(
    name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0])
      .join(""),
  );

async function gate(error = "") {
  document.documentElement.lang = en ? "en" : "fr";
  const search = t("Rechercher un chauffeur", "Search drivers");
  root.innerHTML = (window.RiveHost?.bar(true, demo, en) || "") + `<main class="gate stack">
    <div class="landscape">${brand}${scene}</div>
    <div class="between"><div><h1>${t("Choisir un chauffeur", "Choose a driver")}</h1>${demoLabel()}</div>${locale()}</div>
    <div class="searchDriver">${icon("Search")}<input type="search" id="findDriver" placeholder="${search}" aria-label="${search}" autocomplete="off"></div>
    <div role="alert" class="error">${esc(error)}</div>
    <div id="drivers" class="list"><small>${t("Chargement…", "Loading…")}</small></div></main>`;
  window.scrollTo(0, 0);
  const results = $("#drivers"),
    input = $("#findDriver");
  try {
    const drivers = await request("/driver/list" + (demo ? "?demo" : ""));
    if (!results.isConnected) return;
    const filter = () => {
      const query = searchable(input.value);
      const visible = drivers.filter(
        (d) => searchable(d.name).includes(query) || searchable(d.code).includes(query),
      );
      results.innerHTML =
        visible
          .map(
            (d) =>
              `<button type="button" class="entry" data-driver="${esc(d.code)}">
          <span class="avatar">${initials(d.name)}</span>
          <span class="copy">${esc(d.name)}<small>${esc(d.code)}</small></span>${icon("ChevronRight")}
        </button>`,
          )
          .join("") || `<small>${t("Aucun chauffeur trouvé.", "No drivers found.")}</small>`;
    };
    input.addEventListener("input", filter);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && results.childElementCount === 1) results.querySelector("button")?.click();
    });
    filter();
  } catch {
    results.innerHTML = btn("retryList", t("Réessayer", "Retry"), "RefreshCw");
  }
}
async function openDriver(driver) {
  if (busy) return;
  busy = true;
  try {
    const result = await request("/login", { role: "driver", driver, demo });
    sessionStorage.setItem(key, result.token);
    window.scrollTo(0, 0);
  } catch {
    return gate(
      t(
        "Impossible d’ouvrir ce compte. Sélectionnez un chauffeur.",
        "Unable to open this account. Select a driver.",
      ),
    );
  } finally {
    busy = false;
  }
  await sync(true);
}
function home() {
  const d = account,
    recent = lastPayment(),
    latest = d.messages.at(-1);
  const next = d.hold
    ? `<div class="notice"><b>${t("Vérification en cours", "Review in progress")}</b>
      ${t("Attendez le retour du bureau avant de payer. Vous pouvez joindre une référence par message.", "Wait for the office to reply before paying. You can send a reference by message.")}
      ${btn("messages", t("Voir le suivi", "View status"), "MessageSquareText", "link")}</div>`
    : d.balance > 0
      ? `<div class="stack tight">
      ${canSimulate() ? btn("simulate", t("Simuler un paiement Wave", "Simulate Wave payment"), "FlaskConical", "primary") : ""}
      <small>${demo ? t("Simulation uniquement. Aucun transfert réel.", "Simulation only. No money moves.") :
        t(`Sur Wave, indiquez ${esc(d.code)}. En espèces, payez à la caisse de Yopougon. Le bureau enregistre le paiement.`,
          `Include ${esc(d.code)} on Wave or pay cash at the Yopougon office. The office records the payment.`)}</small>
      ${reportButton("link")}</div>`
      : `<p class="good">${icon("CircleCheck")} ${t("Aucun paiement à faire.", "No payment needed.")}</p>`;
  return `<div><h1>${t("Bonjour, ", "Hello, ")}${esc(d.name)}</h1><small>${date(d.cutoff, true)} · ${esc(d.cutoff.slice(11))} GMT</small></div>
    <div class="hero">${scene}
      <span class="kicker">${stateText()}</span>
      <strong class="amount ${Math.abs(d.balance) > 999999 ? "long" : ""}">${num(Math.abs(d.balance))} <span>FCFA</span></strong>
      <button data-action="balance">${t("Détail du solde", "Balance details")}${icon("ChevronRight")}</button>
    </div>
    ${d.status === "left" ? "<small>" + t("Contrat terminé le ", "Contract ended on ") + date(d.until, true) + ".</small>" : ""}
    ${next}
    <div class="list">
    ${
      latest?.status && ["matched", "rejected", "closed"].includes(latest.status)
        ? entry(
            "messages",
            t("Retour du bureau", "Office update"),
            kindLabel(latest.kind),
            outcomeText(latest),
            "CheckCheck",
          )
        : ""
    }
    ${latest && !latest.status ? entry("messages", t("Message du bureau", "Office message"), esc(latest.text.slice(0, 74)) + (latest.text.length > 74 ? "…" : ""), "", "MessageSquareText") : ""}
    ${d.balance > 0 ? entry("unpaid", t("Journées à régler", "Unpaid days"), d.behind == null ? "" : t("Équivalent de ", "Equivalent to ") + num(d.behind) + t(" j", " days"), "", "CalendarDays") : ""}
    ${
      recent
        ? entry(
            "receipt:" + recent.id,
            t("Dernier paiement", "Last payment"),
            source(recent) + " · " + date(recent.at),
            money(recent.amount),
            "Receipt",
          )
        : entry(
            "payments",
            t("Mes paiements", "My payments"),
            t("Aucun versement confirmé", "No confirmed payment"),
            "",
            "Receipt",
          )
    }
    ${entry("vehicle", d.car?.current ? t("Mon véhicule", "My vehicle") : t("Mon contrat", "My contract"), esc(d.car?.make_model || d.code), rateText(), "Car")}
    </div>`;
}
function details() {
  const d = account;
  return `<div><h2>${t("Calcul du solde", "Balance calculation")}</h2>
    <small>${date(d.start)} – ${date(d.end, true)} · ${t("Paiements au ", "Payments through ")}${time(d.cutoff)}</small></div>
    <div class="dim">${line(d.opening < 0 ? t("Avoir initial", "Opening credit") : t("Report initial", "Opening balance"), money(d.opening))}
      ${entry("days", t("Journées facturées", "Daily charges"), "", "+ " + money(d.expected))}
      ${entry("payments", t("Versements nets", "Net payments"), t("Remboursements déduits", "After refunds"), (d.received < 0 ? "+ " : "− ") + money(Math.abs(d.received)))}
      ${balanceLine()}</div>
    <p>${t("Les paiements couvrent d’abord les dettes les plus anciennes. Un excédent reste en avoir.", "Payments cover the oldest debt first. Any extra remains as credit.")}</p>
    ${
      d.balance > 0 && d.behind != null
        ? entry(
            "unpaid",
            num(d.behind) + t(" jours de retard", " days behind"),
            money(d.balance) +
              " ÷ " +
              money(d.rate) +
              t(
                " par jour. Ce chiffre peut inclure une fraction de journée.",
                " per day. This can include part of a day.",
              ),
            "",
            "Calendar",
          )
        : ""
    }
    ${entry("deposits", t("Caution sur la période", "Deposit this period"), t("Séparée du solde quotidien", "Separate from daily charges"), money(d.deposit), "ShieldCheck")}
    ${reportButton()}`;
}
const source = (p) =>
  p.source === "Wave"
    ? "Wave"
    : p.source === "Simulator"
      ? t("Wave · essai", "Wave · test")
      : t("Espèces", "Cash");
function paymentEntry(p) {
  const label =
    p.kind === "refund"
      ? t("Remboursement", "Refund")
      : p.kind === "deposit"
        ? t("Caution", "Deposit")
        : source(p);
  const flags = [
    date(p.at),
    p.corrected ? t("Corrigé", "Corrected") : "",
    p.partial ? t("Partiel", "Partial") : "",
    p.reversed ? t("Remboursé", "Refunded") : "",
  ]
    .filter(Boolean)
    .join(" · ");
  return entry(
    "receipt:" + p.id,
    label,
    flags,
    money(p.amount),
    p.kind === "refund" ? "Undo2" : p.kind === "deposit" ? "ShieldCheck" : "Receipt",
  );
}
function paymentDetail(p) {
  const description =
    p.kind === "deposit"
      ? t("Caution séparée des journées.", "Deposit kept separate from daily charges.")
      : p.kind === "refund"
        ? t(
            "Ce montant a été rendu. Le reçu d’origine est ajusté.",
            "This amount was returned. The original receipt is adjusted.",
          )
        : t("Journées couvertes, de la plus ancienne à la plus récente.", "Days covered, oldest first.");
  return `<div><h1>${money(p.amount)}</h1><small>${source(p)} · ${time(p.at)}</small></div>
    <div>${line(t("Référence", "Reference"), esc(p.id))}
    ${p.corrected ? '<b class="good">' + t("Reçu corrigé", "Corrected receipt") + "</b>" : ""}
    ${p.partial ? "<small>" + t("Paiement inférieur au tarif journalier.", "Payment below the daily rate.") + "</small>" : ""}
    ${p.reversed ? line(t("Montant remboursé", "Refunded"), money(p.reversed)) : ""}</div>
    <p>${description}</p>
    <div class="list">${p.covers
      .map(([dest, n]) =>
        dest === "credit"
          ? line(date(dest), money(n))
          : receipt(dest)
            ? entry("receipt:" + dest, t("Reçu initial", "Original receipt"), esc(dest), money(n))
            : entry("day:" + dest, date(dest, true), "", money(n)),
      )
      .join("")}
      ${account.payments
        .filter((x) => x.original === p.id)
        .map(paymentEntry)
        .join("")}</div>
    ${btn("dispute:" + p.id, t("Signaler une erreur", "Flag a problem"), "CircleAlert")}`;
}
function reason(d) {
  return (
    {
      opening: t("Dette antérieure à la période", "Debt from before this period"),
      daily: t("Tarif prévu au contrat", "Contract rate"),
      sunday: t("Dimanche gratuit", "Free Sunday"),
      free: t("Jour non facturé", "Free day"),
      company: t("Fourrière, journée exonérée", "Impound, day waived"),
      approved: t("Exonération approuvée", "Approved waiver"),
      garage: t("Réparation, journée exonérée", "Repair, day waived"),
      disputed: t("Arrêt contesté, journée facturée", "Disputed downtime, charged"),
      fault: t("Accident à la charge du chauffeur", "Driver responsibility"),
      partial: t("Arrêt partiel, journée facturée", "Partial downtime, charged"),
      unknown: t("Arrêt à vérifier", "Downtime under review"),
      assignment: t("Affectation à vérifier", "Assignment under review"),
    }[d.reason] || (d.due ? t("Journée facturée", "Charged day") : t("Journée non facturée", "Free day"))
  );
}
function dayDetail(d) {
  return `<div><h2>${date(d.date, true)}</h2><small>${esc(d.vehicle)} ${reason(d)}</small></div>
    <div>${line(t("Montant initial", "Original charge"), money(d.due))}
    ${d.funded
      .map(([id, n]) =>
        id === "opening"
          ? line(t("Avoir initial", "Opening credit"), money(n))
          : entry(
              "receipt:" + id,
              source(receipt(id)) + " · " + date(receipt(id).at),
              esc(id),
              money(n),
            ),
      )
      .join("")}
    ${line(t("Reste dû", "Still due"), money(d.left))}</div>
    ${d.left && d.left < d.due ? "<p>" + t("Cette journée est partiellement réglée.", "This day is partly paid.") + "</p>" : ""}
    ${btn("dispute:" + d.date, t("Contester cette ligne", "Dispute this entry"), "CircleAlert")}`;
}
function ledger() {
  const tabs = [
    ["payments", t("Reçus", "Receipts")],
    ["days", t("Journées", "Days")],
    ["balance", t("Calcul", "Calculation")],
  ];
  const days = part === "unpaid" || part === "days";
  let content;
  if (part === "balance") content = details();
  else if (days) {
    content =
      `<div class="between"><h2>${part === "unpaid" ? t("Reste à régler", "Still due") : t("Toutes les journées", "All days")}</h2>
        ${part === "unpaid" ? btn("days", t("Tout voir", "View all"), null, "link") : btn("unpaid", t("Impayés", "Unpaid"), null, "link")}</div>` +
      list(
        account.days
          .filter((d) => part === "days" || d.left > 0)
          .map((d) => {
            const label = !d.due
              ? reason(d)
              : !d.left
                ? t("Réglé", "Paid")
                : d.left < d.due
                  ? t("Partiel · reste dû", "Partial · still due")
                  : t("Impayé", "Unpaid");
            return entry(
              "day:" + d.date,
              date(d.date),
              label,
              `<span class="${d.left ? "residual" : "good"}">${money(d.left || d.due)}</span>`,
              "CalendarDays",
            );
          }),
      );
  } else {
    const deposits = part === "deposits";
    content =
      (deposits
        ? btn("payments", t("Voir tous les reçus", "Show all receipts"), "ArrowLeft", "link")
        : reportButton()) +
      list(account.payments.filter((p) => !deposits || p.kind === "deposit").map(paymentEntry));
  }
  return (
    `<h1>${t("Mon compte", "My account")}</h1><div class="tabs">${tabs
      .map(
        ([id, label]) =>
          `<button data-action="${id}" aria-pressed="${(days ? "days" : part === "deposits" ? "payments" : part) === id}">${label}</button>`,
      )
      .join("")}</div>` + content
  );
}

function ownership() {
  const o = account.ownership;
  if (!o)
    return `<div class="dim stack tight"><h3>${t("Conditions en attente", "Terms pending")}</h3>
    <p>${t("Le bureau doit confirmer l’objectif et la part de chaque versement. Votre caution reste séparée.", "The office needs to confirm the target and the share of each payment. Your deposit stays separate.")}</p></div>`;
  const labels = {
    active: t("En cours", "Active"),
    paused: t("Suspendu", "Paused"),
    ended: t("Terminé", "Ended"),
    unassigned: t("Véhicule réaffecté", "No longer assigned"),
  };
  return `<div class="dim stack tight">
    <div class="tag">${t("Exemple fictif", "Illustrative only")} · ${esc(o.vehicle)}</div>
    <div class="between"><h2>${money(o.accumulated)}</h2><b>${num(o.percent)} %</b></div>
    <progress value="${o.accumulated}" max="${o.target}" aria-label="${t("Progression", "Progress")}"></progress>
    <div>${line(t("Objectif", "Target"), money(o.target))}${line(t("Reste", "Remaining"), money(o.remaining))}
      ${line(t("Accord", "Agreement"), labels[o.status])}</div>
    <small>${t("Simulation sans transfert de propriété. Les jours financés sur ce véhicule comptent à hauteur de la part convenue, après remboursement. Caution et avoir initial exclus.", "Illustration only. No title transfer. The agreed share of funded days on this vehicle counts after refunds. Deposits and opening credit are excluded.")}</small>
    </div>
    <details><summary>${t("Conditions par date", "Terms by date")}</summary>
      ${o.terms.map((x) => line(date(x.date, true), labels[x.status] + " · " + x.share + " % · " + money(x.target))).join("")}</details>
    <details><summary>${t("Contributions par jour", "Daily contributions")} · ${o.contributions.length}</summary>
    ${list(o.contributions.map((x) => entry("day:" + x.date, date(x.date), money(x.paid) + " × " + x.share + " %", money(x.amount))))}</details>`;
}
function vehicle() {
  const d = account,
    c = d.car;
  return `<h1>${c?.current ? t("Mon véhicule", "My vehicle") : t("Mon contrat", "My contract")}</h1>
    ${
      c
        ? `<div class="vehicleArt"><h2>${esc(c.make_model)}</h2><small>${esc(c.plate)} · ${esc(d.vehicle)} · ${esc(c.year)}</small>
      ${carArt}${!c.current ? "<b>" + t("Ancien véhicule", "Former vehicle") + "</b>" : ""}</div>`
        : ""
    }
    <div>${line(t("Début du contrat", "Contract start"), date(d.since, true))}
    ${d.until ? line(t("Fin du contrat", "Contract end"), date(d.until, true)) : ""}
    ${c ? line(c.current ? t("Tarif", "Rate") : t("Dernier tarif", "Last rate"), rateText()) : ""}</div>
    <h2>${t("Rachat du véhicule", "Vehicle ownership")}</h2>${ownership()}
    ${btn("message", t("Contacter le bureau", "Contact the office"), "MessageSquareText")}`;
}
function kindLabel(kind) {
  return {
    claim: t("Paiement Wave signalé", "Reported Wave payment"),
    cashCheck: t("Espèces signalées", "Reported cash payment"),
    disputed: t("Arrêt du véhicule", "Vehicle downtime"),
    unknown: t("Arrêt du véhicule", "Vehicle downtime"),
    dispute: t("Contestation", "Dispute"),
    message: t("Mon message", "My message"),
    office: t("Bureau", "Office"),
    reminder: t("Bureau · relance", "Office · reminder"),
    proof: t("Bureau · justificatif", "Office · evidence request"),
    reply: t("Bureau", "Office"),
  }[kind];
}
function outcomeText(m) {
  const status = {
    pending: t("En attente de vérification", "Awaiting review"),
    closed: t("Dossier clôturé", "Review closed"),
    matched: t("Confirmé sur reçu", "Receipt matched"),
    rejected: t("Paiement non confirmé", "Payment unconfirmed"),
  };
  return status[m.status];
}
function outcome(m) {
  if (!m.status) return "";
  return `<span class="tag ${["matched", "closed"].includes(m.status) ? "ok" : ""}">${outcomeText(m)}</span>
    ${m.receipt ? btn("receipt:" + m.receipt, esc(m.receipt), "Receipt", "link") : ""}
    ${m.status === "rejected" ? "<small>" + t("Vérifiez la référence ou demandez de l’aide au bureau.", "Check your reference or contact the office.") + "</small>" : ""}`;
}
const signature = () =>
  [...account.messages, ...account.checks].map((m) => [m.id, m.status, m.receipt].join("/")).join("|");
function messages() {
  lastSeen = signature();
  return `<div><h1>Messages</h1><small>${t("Échanges privés avec le bureau dans Rive. Aucun envoi WhatsApp.", "Private messages with the office in Rive. Nothing is sent via WhatsApp.")}</small></div>
    ${account.checks.map((m) => `<div class="dim"><b>${kindLabel(m.kind)}</b>${outcome(m)}</div>`).join("")}
    ${
      account.messages.length
        ? `<div class="stack tight">${account.messages
            .map(
              (m) =>
                `<article class="message ${m.status ? "mine" : ""}"><b>${kindLabel(m.kind)}</b><p>${esc(m.text)}</p><time>${time(m.at)}</time>${outcome(m)}</article>`,
            )
            .join("")}</div>`
        : "<small>" + t("Aucun message privé pour le moment.", "No private messages yet.") + "</small>"
    }
    <div class="stack tight">
      ${btn("message", t("Écrire au bureau", "Write to the office"), "Send", "primary")}
      ${reportButton()}
      ${btn("dispute", t("Contester un montant", "Dispute a charge"), "CircleHelp", "link")}</div>`;
}
function render() {
  if (!account) return gate();
  document.documentElement.lang = en ? "en" : "fr";
  const content = { home, ledger, vehicle, messages }[page]();
  const nav = [
    ["home", "Home", t("Accueil", "Home")],
    ["ledger", "Wallet", t("Compte", "Account")],
    ["vehicle", "Car", t("Véhicule", "Vehicle")],
    ["messages", "MessageSquareText", "Messages"],
  ];
  root.innerHTML = (window.RiveHost?.bar(true, demo, en) || "") + `<header>${brand}${demoLabel()}<div class="bar">
    ${circle("help", "CircleHelp", t("Aide", "Help"))}
    <button class="circle" data-action="profile" aria-label="${t("Mon profil", "Profile")}">
      <span class="avatar">${initials(account.name)}</span></button></div></header>
    <div id="connection" role="status"></div><main class="stack">${content}</main>
    <nav>${nav
      .map(
        ([
          key,
          symbol,
          label,
        ]) => `<button data-action="${key}" ${page === key ? 'aria-current="page"' : ""}
      class="${key === "messages" && signature() !== lastSeen ? "dot" : ""}">${icon(symbol)}${label}</button>`,
      )
      .join("")}</nav>`;
  if (pending) connection();
}
function go(dest) {
  sheet.close();
  if (["days", "unpaid", "payments", "deposits", "balance"].includes(dest)) {
    part = dest;
    page = "ledger";
  } else page = dest;
  render();
  window.scrollTo(0, page === "messages" ? document.body.scrollHeight : 0);
}
function openSheet(title, html, back = "") {
  sheet.innerHTML = `<div class="bar">${back ? circle(back, "ArrowLeft", t("Retour", "Back")) : ""}
    <h2 id="sheetTitle">${title}</h2>${circle("close", "X", t("Fermer", "Close"))}</div>
    <div class="stack">${html}</div>`;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
  sheet.querySelector("button").focus({ preventScroll: true });
}
function profile() {
  openSheet(
    t("Mon profil", "My profile"),
    `<div><h2>${esc(account.name)}</h2>
    <small>${esc(account.code)} · Abidjan</small></div>
    <div class="between"><b>${t("Langue", "Language")}</b>${locale()}</div>
    <small>${t("Arrêté du compte le ", "Account cutoff on ")}${date(account.cutoff, true)} · ${esc(account.cutoff.slice(11))} GMT</small>
    ${btn("refresh", t("Actualiser", "Refresh"), "RefreshCw")}
    ${btn("logout", t("Changer de chauffeur", "Switch driver"), "Users", "primary")}`,
  );
}
function help() {
  const p = lastPayment(),
    o = account.ownership;
  openSheet(
    t("Questions fréquentes", "Quick answers"),
    list([
      entry(
        "balance",
        t("Comment est calculé mon solde ?", "How is my balance calculated?"),
        stateText() + " · " + money(Math.abs(account.balance)),
      ),
      entry(
        "unpaid",
        t("Quelles journées restent à payer ?", "Which days are unpaid?"),
        account.balance <= 0 ? t("Aucune", "None") : t("Voir le détail par date", "Check each date"),
      ),
      entry(
        "payments",
        t("Mon paiement a-t-il été reçu ?", "Was my payment received?"),
        p
          ? t("Dernier reçu · ", "Latest receipt · ") + date(p.at) + " · " + money(p.amount)
          : t("Aucun reçu confirmé", "No confirmed receipt"),
      ),
      entry(
        "claim",
        t("J’ai payé mais le reçu manque", "I paid but the receipt is missing"),
        t(
          "Signalez la date, le montant et la référence. Le bureau les vérifiera.",
          "Report the date, amount and reference for the office to check.",
        ),
      ),
      entry(
        "vehicle",
        t("Où en est le rachat ?", "How close am I to ownership?"),
        o
          ? t("Exemple · ", "Illustration · ") + money(o.accumulated)
          : t("Conditions à confirmer", "Terms pending"),
      ),
      entry(
        "message",
        t("Autre question", "Another question"),
        t("Demander au bureau", "Ask the office"),
      ),
    ]),
  );
}
function compose(kind, reference) {
  const claim = kind === "claim";
  if (reference === "opening") reference = t("Report initial", "Opening balance");
  const prompt = claim
    ? t("Paiement manquant ?", "Missing payment?")
    : kind === "dispute"
      ? t("Contester un montant", "Dispute a charge")
      : t("Écrire au bureau", "Write to the office");
  openSheet(
    prompt,
    `<form id="compose" class="stack" data-kind="${kind}">
    ${
      claim
        ? `<div class="notice">${t("Utilisez ce formulaire si vous avez déjà payé et que le paiement manque dans votre historique. Le bureau vérifiera le relevé Wave ou le registre de caisse.", "Use this only if you already paid and the payment is missing from your history. The office will check the Wave statement or cash register.")}</div>
    <small>${t("Le signalement ne modifie pas le solde.", "Sending this report leaves your balance unchanged.")}</small>
    <label>${t("Mode de paiement", "Payment method")}<select name="channel"><option value="claim">Wave</option><option value="cashCheck">${t("Espèces", "Cash")}</option></select></label>
    <label>${t("Montant versé", "Amount paid")} · FCFA<input name="amount" type="number" inputmode="numeric" min="1" max="999999999" required></label>
    <label>${t("Date du paiement", "Payment date")}<input name="date" type="date" max="${account.cutoff.slice(0, 10)}" value="${account.end}" required></label>
    <label>${t("Référence du reçu ou précisions", "Receipt reference or details")}<input name="text" maxlength="350" required></label>`
        : `
    <label>Message<textarea name="text" maxlength="500" required>${reference ? esc(reference) + " · " : ""}</textarea></label>
    <small>${t("Le bureau reçoit votre message dans Rive. Ne partagez aucun code secret.", "The office receives your message in Rive. Never include a secret code.")}</small>`
    }
    ${submit(claim ? t("Envoyer pour vérification", "Submit for review") : t("Envoyer au bureau", "Send to the office"))}</form>`,
  );
}
function simulate() {
  if (!canSimulate()) return;
  const max = Math.min(account.balance, account.wallet);
  openSheet(
    t("Essai Wave", "Wave test"),
    `<form id="simulate" class="stack">
    <div class="notice">${t("Simulation dans le registre de test. Aucun transfert réel.", "This affects the test ledger only. No real money moves.")}</div>
    <div>${line(t("Portefeuille fictif", "Test wallet"), money(account.wallet))}${balanceLine()}</div>
    <label>${t("Montant", "Amount")} · FCFA<input name="amount" type="number" inputmode="numeric" min="1" max="${max}" value="${Math.min(max, account.car?.rate || max)}" required></label>
    <small>${t("Le paiement simulé couvre d’abord les journées les plus anciennes.", "The test payment covers the oldest debt first.")}</small>
    ${submit(t("Confirmer la simulation", "Confirm simulation"))}</form>`,
  );
}

function notify(msg) {
  clearTimeout(toastTimer);
  $("#toast").textContent = msg;
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 4200);
}
function connection() {
  if (!$("#connection")) return;
  $("#connection").innerHTML = pending
    ? t("Connexion interrompue. Données à actualiser.", "Connection lost. Data may be out of date.") +
      btn("refresh", t("Réessayer", "Retry"), "RefreshCw", "link")
    : "";
}
function reset(error = "") {
  generation++;
  window.RiveHost?.stop();
  sessionStorage.removeItem(key);
  account = null;
  lastSeen = "";
  pending = false;
  sheet.close();
  sheet.replaceChildren();
  $("#toast").textContent = "";
  part = "payments";
  page = "home";
  gate(error);
}
const expired = () => t("Session terminée. Choisissez un chauffeur.", "Session ended. Choose a driver.");
async function request(path, data, polling = false) {
  const headers = { "Content-Type": "application/json", ...window.RiveHost?.headers };
  if (sessionStorage.getItem(key) && path !== "/login")
    headers.Authorization = "Bearer " + sessionStorage.getItem(key);
  if (polling) headers["X-Rive-Poll"] = "1";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const endpoint = window.RiveHost ? window.RiveHost.driverPath(path) : path;
    const response = await fetch(endpoint, {
      headers,
      method: data ? "POST" : "GET",
      signal: controller.signal,
      body: data ? JSON.stringify(data) : undefined,
    });
    if (!response.ok) throw Object.assign(Error(), { status: response.status });
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}
async function sync(manual = false) {
  if (busy || !sessionStorage.getItem(key)) return;
  const current = ++generation;
  try {
    const d = await request("/driver/account", null, !manual && !touched);
    if (generation !== current) return;
    touched = false;
    pending = false;
    connection();
    if (d.version === account?.version) {
      if (manual) notify(t("Données actualisées", "Account refreshed"));
      return;
    }
    if (sheet.open && sheet.querySelector("form")) {
      // Preserve the draft and its original version. The server will reject
      // stale submissions until the driver has seen the revised statement.
      const box = sheet.querySelector(".error");
      if (box)
        box.textContent = t(
          "Votre compte a changé. Vérifiez la mise à jour avant l’envoi.",
          "Your account changed. Review the update before sending.",
        );
      return;
    }
    const old = account;
    account = d;
    if (!old) {
      lastSeen = "";
      window.RiveHost?.watch(demo, sync, sessionStorage.getItem(key));
    }
    if (sheet.open) sheet.close();
    render();
    if (old) notify(t("Votre compte a été mis à jour.", "Your account has been updated."));
    if (page === "messages") window.scrollTo(0, document.body.scrollHeight);
  } catch (e) {
    if (generation !== current) return;
    if (e.status === 401) return reset(expired());
    if (!account) {
      root.innerHTML = (window.RiveHost?.bar(true, demo, en) || "") + `<main class="gate stack">${brand}<p>${t("Impossible d’actualiser le compte.", "Could not load your account.")}</p>${btn("refresh", t("Réessayer", "Retry"), "RefreshCw")}${btn("logout", t("Changer de chauffeur", "Switch driver"), "Users")}</main>`;
    } else {
      pending = true;
      connection();
    }
  }
}
function payload(form) {
  const f = Object.fromEntries(new FormData(form));
  if (form.id === "simulate") return { kind: "simulate", amount: Number(f.amount) };
  const body = f.text.trim().replace(/\s+/g, " ");
  if (!body) throw Object.assign(Error(), { status: 400 });
  return form.dataset.kind === "claim"
    ? {
        kind: f.channel,
        text:
          (f.channel === "claim" ? "Wave" : "Espèces") +
          " · " +
          Number(f.amount) +
          " FCFA · " +
          f.date +
          " · " +
          body,
      }
    : { kind: form.dataset.kind, text: body };
}
async function send(form) {
  if (busy) return;
  busy = true;
  generation++;
  const button = form.querySelector("button[type=submit]"),
    error = form.querySelector(".error");
  button.disabled = true;
  error.textContent = "";
  const payment = form.id === "simulate";
  try {
    const body = { ...payload(form), version: account.version };
    // Reuse the original id when retrying an uncertain network delivery.
    const signature = JSON.stringify(body);
    if (form.dataset.signature !== signature) {
      form.dataset.signature = signature;
      form.dataset.requestId = crypto.randomUUID().replaceAll("-", "");
    }
    const result = await request("/driver/account", { ...body, requestId: form.dataset.requestId });
    pending = false;
    account = result;
    go(payment ? "home" : "messages");
    notify(
      payment
        ? t("Paiement simulé enregistré", "Simulated payment recorded")
        : t("Transmis au bureau · Solde inchangé", "Sent to office · Balance unchanged"),
    );
  } catch (e) {
    if (e.status === 401) return reset(expired());
    if (e.status === 409) {
      if (payment) sheet.close();
      try {
        const d = await request("/driver/account");
        account = d;
        render();
        if (payment)
          notify(
            t(
              "Solde modifié. Vérifiez-le et recommencez.",
              "Balance changed. Check before trying again.",
            ),
          );
        else
          error.textContent =
            stateText() +
            " · " +
            money(Math.abs(d.balance)) +
            ". " +
            t(
              "Le compte a changé. Relisez puis confirmez l’envoi.",
              "Account changed. Review before sending again.",
            );
      } catch (err) {
        if (err.status === 401) reset(expired());
        else {
          pending = true;
          connection();
        }
      }
    } else {
      error.textContent =
        e.status === 429
          ? t("Réessayez dans une minute.", "Try again in one minute.")
          : e.status === 400
            ? t(
                "Vérifiez les champs et les envois déjà enregistrés.",
                "Check the fields and earlier submissions.",
              )
            : t(
                "Connexion interrompue. Réessayez pour vérifier l’envoi.",
                "Connection interrupted. Retry to check delivery.",
              );
    }
  } finally {
    busy = false;
    button.disabled = false;
  }
}
document.addEventListener("submit", (e) => {
  e.preventDefault();
  send(e.target);
});
document.addEventListener("click", async (e) => {
  const selected = e.target.closest("[data-driver]");
  if (selected) return openDriver(selected.dataset.driver);
  const action = e.target.closest("[data-action]")?.dataset.action;
  if (action === "retryList") return gate();
  if (!action || busy) return;
  touched = true;
  const [name, ...args] = action.split(":"),
    ref = args.join(":");
  if (name === "lang") {
    en = !en;
    localStorage.driverLang = en ? "en" : "fr";
    render();
    if (account) profile();
  } else if (name === "logout") {
    const closing = request("/logout", {}).catch(() => {});
    reset();
    await closing;
  } else if (name === "refresh") {
    sheet.close();
    await sync(true);
  } else if (name === "close") sheet.close();
  else if (name === "help") help();
  else if (name === "profile") profile();
  else if (name === "receipt") {
    const p = receipt(ref);
    if (p)
      openSheet(
        p.kind === "refund"
          ? t("Remboursement", "Refund")
          : p.kind === "deposit"
            ? t("Caution", "Deposit")
            : t("Reçu de paiement", "Payment receipt"),
        paymentDetail(p),
      );
  } else if (name === "day") {
    const d = lookupDay(ref);
    if (d) openSheet(t("Détail du compte", "Account details"), dayDetail(d));
  } else if (name === "simulate") simulate();
  else if (["claim", "message", "dispute"].includes(name)) compose(name, ref);
  else go(name);
});
sheet.addEventListener("cancel", (e) => {
  if (busy) e.preventDefault();
});
sheet.addEventListener("close", () => {
  if (!busy && account) sync();
});
window.addEventListener("online", () => sync());
window.addEventListener("focus", () => sync());
window.addEventListener("offline", () => {
  pending = true;
  connection();
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) sync();
});
if (!window.RiveHost) setInterval(() => {
  if (!document.hidden) sync();
}, 10000);
const selected = new URLSearchParams(location.hash.slice(1)).get("driver");
if (selected) {
  history.replaceState(null, "", location.pathname + location.search);
  sessionStorage.removeItem(key);
  openDriver(selected);
} else if (sessionStorage.getItem(key)) sync(true);
else gate();
