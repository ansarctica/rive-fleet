// Rehearsal only. The app has no connection to WhatsApp.
const chatRows = (code) => (R.messages || []).filter((m) =>
  code ? m.direct && m.driver === code : !m.direct,
);
const outgoing = (m) => ["reminder", "proof", "reply", "office"].includes(m.kind);
const chatStamp = (m) => day(m.at) + " · " + esc(m.at.slice(11)) +
  (m.simulated ? " · " + t("Simulation", "Simulated") : "");

// The timeline is chronological. Several messages may share the same ledger cutoff.
let inboxThreads = [];
function conversationIndex() {
  const pending = new Set(openQ().map((q) => q.key));
  const byDriver = new Map();
  for (const m of R.messages || []) {
    if (!m.direct) continue;
    let thread = byDriver.get(m.driver);
    if (!thread) {
      thread = { driver: R.drivers[m.driver], messages: [], review: false };
    }
    thread.messages.push(m);
    thread.needsReply = !outgoing(m);
    if (pending.has(m.case)) thread.review = true;
    // Move the active conversation to the end, even when timestamps tie.
    byDriver.delete(m.driver);
    byDriver.set(m.driver, thread);
  }
  return [...byDriver.values()].reverse();
}
const replyLabel = () => t("À répondre", "Needs reply");
const reviewLabel = () => t("À vérifier", "Review");
function inbox() {
  const labels = [
    [t("Tous", "All"), inboxThreads.length],
    [replyLabel(), inboxThreads.filter((x) => x.needsReply).length],
    [reviewLabel(), inboxThreads.filter((x) => x.review).length],
  ].map(([label, count]) => label + " <span>" + count + "</span>");
  const hint = t("Chauffeur, code ou message", "Driver, code or message");
  return heading("Messages",
    t("Échanges privés avec les chauffeurs · Simulation locale de WhatsApp",
      "Private driver conversations · Local WhatsApp simulation"),
    btn("chat", "Users", t("Groupe interne", "Operations group") + " · " + chatRows("").length)
  ) + panel(`<div class="toolbar">
    <div class="search">${ic("Search")}<input id="search" type="search" placeholder="${hint}" aria-label="${hint}" value="${esc(search)}"></div>
    ${tabs("filter", labels, filter)}</div><div id="results">${inboxRows()}</div>`, "inbox");
}
function inboxRows() {
  const contactMatches = (d) => match(d.name, d.code, d.phone, d.vehicle);
  const rows = [];
  for (const { driver, messages, needsReply, review } of inboxThreads) {
    if ((filter === 1 && !needsReply) || (filter === 2 && !review)) continue;
    const m = contactMatches(driver) ? messages.at(-1) : messages.findLast((m) => match(m.text));
    if (!m) continue;
    const prefix = outgoing(m) ? t("Bureau · ", "Office · ") : "";
    rows.push(act("chat:" + driver.code, name(driver) +
      `<span class="excerpt">${prefix}${esc(m.text)}</span>
      <span class="threadFlags">${needsReply ? tag(replyLabel(), "green") : ""}${review ? tag(reviewLabel(), "amber") : ""}</span>
      <small>${day(m.at)} · ${m.at.slice(11)}</small>` + ic("ChevronRight"), "threadRow"));
  }
  if (!filter) {
    const active = new Set(inboxThreads.map((x) => x.driver.code));
    const contacts = D.filter((d) => !active.has(d.code) && contactMatches(d))
      .sort((a, b) => a.name.localeCompare(b.name, "fr"));
    if (contacts.length) {
      rows.push(`<details class="directory" ${rows.length ? "" : "open"}>
        <summary>${t("Chauffeurs sans conversation", "Drivers without a conversation")} · ${contacts.length}</summary>
        <div>${contacts.map((d) => act("chat:" + d.code, name(d) + ic("MessageSquareText"), "contact")).join("")}</div>
        </details>`);
    }
  }
  return rows.join("") || empty();
}

function bubble(m) {
  const q = Q.find((q) => q.key === m.case);
  const p = m.receipt && payment(m.receipt);
  const link = q
    ? act("issue:" + q.key, (q.decision ? t("Vérifié", "Reviewed") : t("À vérifier", "Review")) +
      " · " + L(q.kind) + ic("ChevronRight"), "link")
    : p ? act("pay:" + p.id, esc(p.id) + " · " + money(p.amount) + ic("ChevronRight"), "link") : "";
  return `<article class="bubble ${outgoing(m) ? "out" : ""}" data-message="${esc(m.id)}">
    <b>${esc(m.sender)}${!m.direct && m.driver ? " · " + esc(m.driver) : ""}</b>
    <p>${esc(m.text)}</p>${link}<small>${chatStamp(m)}</small></article>`;
}
function officeComposer(d, rows) {
  if (!d || R.replay) return "";
  const limited = holds(d.code).length || waitingForCall(d);
  const received = rows.findLastIndex((m) => !outgoing(m));
  if (limited && (received < 0 || rows.slice(received + 1).some((m) => m.kind === "reply")))
    return `<small>${t("Les messages libres sont suspendus pendant la vérification ou le report de relance.",
      "Free-form messages are paused during a review or scheduled follow-up.")}</small>`;
  return `<form id="reply" class="stack" data-code="${esc(d.code)}" data-kind="${received < 0 ? "office" : "reply"}">
    <label>${limited ? t("Accusé de réception uniquement", "Acknowledgement only") : t("Message au chauffeur", "Message to driver")}
    <textarea name="text" rows="3" maxlength="1600" required ${limited ? "readonly>" + esc(R.replyText) : ">"}</textarea></label>
    ${submit(received < 0 ? t("Envoyer dans Rive", "Send in Rive") : t("Répondre dans Rive", "Reply in Rive"))}
  </form>`;
}
function chat(code = "") {
  const rows = chatRows(code), direct = !!code, d = R.drivers[code];
  const label = direct ? t("Conversation privée", "Private conversation") : t("Groupe interne", "Operations group");
  const intro = direct
    ? t("Simulation privée sur cet appareil. Aucun message ne quitte Rive via WhatsApp.",
        "Private simulation on this device. Nothing is sent through WhatsApp.")
    : t("La caisse de Yopougon signale ici les espèces reçues. Les opérations relaient les déclarations à vérifier sur le relevé Wave.",
        "The Yopougon cashier reports cash here. Operations relays claims for the office to check against the Wave statement.");
  show("WhatsApp · " + label,
    (direct ? name(d) : "") + `<small>${intro}</small>
    <div class="actions threadActions">
    ${direct && page === "messages" ? btn("driver:" + code, "Users", t("Voir le compte", "View account")) : ""}
    ${!direct && !R.replay ? btn("incoming:", "Plus", t("Simuler un message du groupe", "Simulate group message")) : ""}
    ${rows.length && !portable && !demo && !R.replay ? btn("chatAsk:" + code, "Spark", t("Analyser avec Rive", "Ask about chat")) : ""}
    </div>
    ${rows.length > 5 ? `<input type="search" id="chatFind" aria-label="${t("Rechercher", "Search")}" placeholder="${t("Rechercher dans la conversation", "Search conversation")}">` : ""}
    <div class="thread" id="conversation" data-driver="${esc(code)}">${rows.map(bubble).join("") || `<small>${t("Aucun message pour le moment.", "No messages yet.")}</small>`}</div>
    ${officeComposer(d, rows)}
    ${direct && d.balance > 0 && !waitingForCall(d) ? btn("draft:" + code, "MessageSquareText", holds(code).length ? checkLabel() : t("Brouillon de relance", "Draft reminder")) : ""}
    <small>${t("Les déclarations de paiement vont dans À vérifier. Elles ne modifient pas le solde.",
      "Payment reports go to Review and leave the balance unchanged.")}</small>`,
    direct && page !== "messages" ? "driver:" + code : "",
  );
  const thread = $("#conversation");
  thread.scrollTop = thread.scrollHeight;
  $("#chatFind")?.addEventListener("input", (event) => {
    const find = event.target.value.trim().toLowerCase();
    const hits = rows.filter((m) => [m.sender, m.text, m.driver, m.receipt, chatStamp(m)]
      .join(" ").toLowerCase().includes(find));
    thread.innerHTML = hits.map(bubble).join("") || empty();
    thread.scrollTop = thread.scrollHeight;
  });
}
function incomingGroupMessage() {
  show(t("Message du groupe", "Operations message"),
    `<form id="incoming" class="stack">
      <div class="notice blue">${t("Simulation locale · Aucun envoi. Une déclaration suspend la relance jusqu’à vérification et ne crédite aucun compte.",
        "Local simulation · Nothing is sent. A payment report pauses reminders pending review. It never credits an account.")}</div>
      <label>${t("Chauffeur concerné", "Driver concerned")}<select name="driver" required>${options()}</select></label>
      <label>${t("Type de message", "Message type")}<select name="kind">
        <option value="cashCheck">${t("Caisse · espèces à vérifier", "Cashier · cash to verify")}</option>
        <option value="claim">${t("Opérations · déclaration Wave à vérifier", "Operations · Wave claim to check")}</option>
        <option value="message">${t("Opérations · autre information", "Operations · other update")}</option></select></label>
      <label>Message<input required maxlength="500" name="text" placeholder="${t("Ex. Bamba a déposé 11 000 F", "e.g. Bamba paid 11,000 in cash")}"></label>
      <small>${day(R.cutoff)} · ${R.cutoff.slice(11)} GMT</small>
      ${submit(t("Simuler la réception", "Simulate incoming message"))}</form>`,
    "chat",
  );
}
async function recordMessage(fields) {
  await save("whatsapp", fields);
  chat(fields.channel === "direct" ? fields.driver : "");
  toast(outgoing(fields) ? t("Notification simulée · Aucun envoi", "Notification simulated · Nothing sent")
    : t("À vérifier · Solde inchangé", "Moved to Review · Balance unchanged"));
}
function chatPicker(code, expanded) {
  const rows = chatRows(code).reverse();
  if (!rows.length) return "";
  return `<details class="chatPicker" ${expanded ? "open" : ""}>
    <summary>WhatsApp · ${code ? t("Privé", "Private") : t("Opérations", "Operations")} · <span id="chatCount">0</span>/12</summary>
    <small>${t("Cochez les extraits à joindre ou choisissez tous les textes sources ci-dessous. Le texte et l’expéditeur peuvent être traités en ligne. Utilisez uniquement des exemples fictifs.",
      "Choose excerpts here or include all source text below. Text and senders may be processed online. Use fictional examples only.")}</small>
    <div class="quotes">${rows.map(m => `<label><input type="checkbox" name="messages" value="${esc(m.id)}"
      ${m.text.length > 1600 || m.sender.length > 100 ? 'disabled data-long="true"' : ""}>
      <span><b>${esc(m.sender)} · ${chatStamp(m)}</b>${esc(m.text)}</span></label>`).join("")}</div>
    </details>`;
}
document.addEventListener("change", (e) => {
  if (!e.target.matches(".chatPicker input")) return;
  const n = document.querySelectorAll(".quotes input:checked").length;
  $("#chatCount").textContent = n;
  document.querySelectorAll(".quotes input:not(:checked):not([data-long])")
    .forEach((el) => el.disabled = n >= 12);
});
function sourceMeaning(file) {
  return {
    "drivers.csv": t("Contrats et soldes de départ", "Contracts and opening balances"),
    "vehicles.csv": t("Tarif journalier de chaque véhicule", "Daily rate for each vehicle"),
    "vehicle_assignments.csv": t("Qui avait le véhicule et à quelles dates", "Who had each car and when"),
    "wave_business_transactions.csv": t("Versements, cautions et remboursements Wave", "Wave receipts, deposits and refunds"),
    "whatsapp_ops_group_export.txt": t("Caisse et déclarations à vérifier", "Cash reports and claims to check"),
    "downtime_log.csv": t("Jours d’arrêt à contrôler", "Reported days off the road"),
    "yango_daily_earnings.csv": t("Courses pour contrôler les arrêts · aucun versement", "Trips help verify downtime · no payment credit"),
  }[file] || "";
}
