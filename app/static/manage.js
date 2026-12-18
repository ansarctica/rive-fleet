// The desk opens straight into the fictional fleet in either edition.
const managerHeader = () => ({ "X-Rive-Desk": "1", ...window.RiveHost?.headers });
async function managerStart() {
  await refresh();
  window.RiveHost?.watch(demo, checkDesk);
  if (openAskLink()) return;
  const selected = new URLSearchParams(location.hash.slice(1)).get("access");
  if (selected && Object.hasOwn(R.drivers, selected)) driverAccess(selected);
}
function driverAccess(code) {
  const d = R.drivers[code];
  const desc = demo
    ? t(
        "Espace de test · Le chauffeur peut simuler un versement Wave ici.",
        "Test workspace · The driver can simulate a Wave payment here.",
      )
    : t(
        "Registre actuel · Retrouvez les échanges dans Messages et les dossiers dans À vérifier.",
        "Current ledger · Open Messages for the conversation and Review for cases.",
      );
  show(
    t("Accès chauffeur", "Driver access"),
    name(d) +
      `<p>${desc}</p>
    <a class="btn primary" target="_blank" rel="noopener noreferrer" href="/driver${demo ? "?demo" : ""}#driver=${encodeURIComponent(code)}">${ic("ExternalLink")}${t("Ouvrir l’espace chauffeur", "Open driver app")}</a>
    ${btn("ownership:" + code, "Car", t("Rachat du véhicule", "Vehicle ownership"))}
    ${!demo ? `<a class="link" href="/?demo#access=${encodeURIComponent(code)}">${ic("FlaskConical")}${t("Essayer dans l’espace de test", "Try in test workspace")}</a>` : ""}`,
    "driver:" + code,
  );
}
function agreement(code) {
  const d = R.drivers[code],
    o = R.ownership[code],
    last = o?.terms.at(-1);
  const states = {
    active: t("Actif", "Active"),
    paused: t("Suspendu", "Paused"),
    ended: t("Terminé", "Ended"),
    unassigned: t("Véhicule réaffecté", "No longer assigned"),
  };
  const earliest = last
    ? new Date(Date.parse(last.date) + 86400000).toISOString().slice(0, 10)
    : [d.since, R.start].sort().at(-1);
  const max = R.cutoff.slice(0, 10);
  const canEdit = earliest <= max && o?.status !== "ended" && (o || d.vehicle);
  show(
    t("Rachat du véhicule", "Vehicle ownership"),
    name(d) +
      `<div class="notice amber">${t("Simulation visible par le chauffeur. Aucun contrat signé dans les données. Le solde reste inchangé.", "Illustration visible to the driver. No signed terms are on file. The balance stays unchanged.")}</div>
    ${
      o
        ? `<div class="box">${line(esc(o.vehicle), states[o.status])}
      ${line(t("Cumul", "Accumulated"), money(o.accumulated))}${line(t("Reste", "Remaining"), money(o.remaining))}
      ${line(t("Progression", "Progress"), num(o.percent) + " %")}</div>
      <details><summary>${t("Historique", "History")}</summary>${o.terms.map((x) => line(day(x.date), states[x.status] + " · " + x.share + " % · " + money(x.target))).join("")}</details>
      <details><summary>${t("Contributions par jour", "Daily contributions")}</summary>${o.contributions.map((x) => line(day(x.date) + " · " + money(x.paid) + " × " + x.share + " %", money(x.amount))).join("") || "—"}</details>`
        : ""
    }
    <small>${t("Seules les journées réglées sur ce véhicule comptent, même en partie. Les remboursements sont déduits. Les cautions et avoirs de départ sont exclus.", "Only funded days on this vehicle count, including partial payments. Refunds are deducted. Deposits and opening credit are excluded.")}</small>
    ${
      canEdit
        ? `<form class="stack" id="ownership" data-code="${esc(code)}">
      <h3>${o ? t("Modifier les conditions", "Change terms") : t("Nouvelle simulation", "New illustration")} · ${esc(o?.vehicle || d.vehicle)}</h3>
      <label>${t("Date d’effet incluse", "Effective from")}<input type="date" name="date" required min="${earliest}" max="${max}" value="${o ? max : earliest}"></label>
      <label>${t("Action", "Action")}<select name="status"><option value="active">${o ? t("Actualiser ou reprendre", "Amend or resume") : t("Démarrer", "Start")}</option>
      ${o ? (o.status !== "paused" ? `<option value="paused">${t("Suspendre", "Pause")}</option>` : "") + `<option value="ended">${t("Terminer définitivement", "End permanently")}</option>` : ""}</select></label>
      <div class="split" id="terms"><label>${t("Objectif", "Target")} · FCFA<input required type="number" min="${o?.target || 1}" max="999999999" name="target" value="${o?.target || ""}"></label>
      <label>${t("Part", "Share")} · %<input required type="number" min="1" max="100" name="share" value="${o?.share || ""}"></label></div>
      <small>${t("Chaque modification ajoute une date à l’historique. L’objectif peut augmenter. Une clôture est définitive.", "Each change adds a date to the history. The target can increase. Ending the agreement is final.")}</small>
      ${submit(t("Enregistrer la simulation", "Save illustration"))}</form>`
        : `<small>${t("Aucune nouvelle période disponible pour ce véhicule à cette date.", "No further period is available for this vehicle at this close.")}</small>`
    }`,
    "access:" + code,
  );
  const status = $("#ownership select");
  if (status)
    status.onchange = () => {
      $("#terms").style.display = status.value === "active" ? "" : "none";
    };
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
