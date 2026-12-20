// Only local code chooses the action and label for each server-resolved link.
// None of these buttons submit a form or execute an action on render.
function assistantView(key) {
  if (key === "later" && !debts().some((d) => accountStatus(d) === "postponed")) return null;
  const views = {
    overview: ["jump:home/0", "LayoutDashboard", t("Vue d’ensemble", "Overview")],
    ready: ["jump:home/1", "UserRoundCheck", t("À relancer", "Ready for contact")],
    verify: ["jump:home/2", "ClipboardCheck", t("Soldes à vérifier", "Balances to verify")],
    later: ["jump:home/3", "CalendarCheck", t("Relances reportées", "Deferred reminders")],
    drivers: ["jump:drivers/0", "Users", t("Tous les chauffeurs", "All drivers")],
    overdue: ["jump:drivers/" + outstandingFilter, "Clock", t("Soldes à recouvrer", "Outstanding balances")],
    settled: ["jump:drivers/2", "CheckCheck", t("Comptes à jour", "Settled accounts")],
    credit: ["jump:drivers/3", "Banknote", t("Comptes avec avoir", "Accounts in credit")],
    payments: ["jump:payments/0", "ArrowLeftRight", t("Versements par jour", "Payments by day")],
    wave: ["jump:payments/1", "Wallet", t("Mouvements Wave", "Wave transactions")],
    cash: ["jump:payments/2", "Banknote", t("Reçus de caisse", "Cash receipts")],
    partial: ["jump:payments/3", "Coins", t("Versements partiels", "Partial payments")],
    deposits: ["jump:payments/4", "Landmark", t("Cautions", "Deposits")],
    unassigned: ["jump:payments/5", "Unlink", t("Versements non affectés", "Unassigned payments")],
    yesterday: ["jump:payments/6", "Calendar", t("Encaissements d’hier", "Yesterday’s collections")],
    cars: ["jump:cars/0", "Car", t("Véhicules", "Vehicles")],
    downtime: ["jump:cars/1", "Wrench", t("Arrêts signalés", "Reported downtime")],
    offRoad: ["jump:cars/2", "Car", t("À l’arrêt ou à confirmer", "Off road or unconfirmed")],
    insurance: ["jump:cars/3", "ShieldCheck", t("Assurance à vérifier", "Check insurance")],
    inbox: ["jump:messages/0", "MessageSquareText", t("Messages privés", "Private messages")],
    unanswered: ["jump:messages/1", "MessageSquareText", replyLabel()],
    inboxReview: ["jump:messages/2", "Inbox", t("Messages à vérifier", "Messages for review")],
    group: ["chat", "Users", t("Groupe interne", "Operations group")],
    review: ["jump:review/0", "Inbox", t("Dossiers à vérifier", "Open cases")],
    reviewed: ["jump:review/1", "ClipboardCheck", t("Dossiers traités", "Reviewed cases")],
    data: ["jump:data/0", "Files", t("Données et contrôle Wave", "Data and Wave reconciliation")],
    collections: ["collections", "ChartColumn", t("Encaissements", "Collections")],
    summary: ["summary", "FileText", t("Rapport du jour", "Daily report")],
    calendar: ["calendar", "CalendarDays", t("Historique de février", "February history")],
    search: ["find", "Search", t("Rechercher", "Search")],
    help: ["help", "CircleHelp", t("Guide rapide", "Quick guide")],
  };
  return Object.hasOwn(views, key) ? views[key] : null;
}

function assistantChargeRow(key) {
  const split = key.lastIndexOf("|");
  if (split < 1) return;
  const code = key.slice(0, split);
  if (!Object.hasOwn(R.drivers, code)) return;
  const row = R.drivers[code].days.find((c) => c.date === key.slice(split + 1));
  if (row) return { code, row };
}

function assistantCharge(key) {
  // A fleet answer can link to several accounts without an active driver.
  const item = assistantChargeRow(key);
  if (!item) return;
  activeDriver = item.code;
  charge(item.row.date);
}

function focusEvidence(target) {
  if (!target) return;
  target.tabIndex = -1;
  target.classList.add("aiEvidence");
  // The answer's back button is inserted after the destination opens. Account
  // for it and the sticky header before positioning either scroll container.
  requestAnimationFrame(() => {
    if (!target.isConnected || !$("#drawer").open) return;
    target.focus({ preventScroll: true });
    const center = (container, header = 0) => {
      const rect = target.getBoundingClientRect();
      // Start at the top of long messages so the author and first line are visible.
      const space = Math.max(12, (container.clientHeight - header - rect.height) / 2);
      container.scrollTop += rect.top - container.getBoundingClientRect().top - header - space;
    };
    const thread = target.closest("#conversation");
    if (thread) center(thread);
    center($("#drawer"), $("#drawer .dhead").offsetHeight);
  });
}

function messageSource(id) {
  if (!/^[a-f0-9]{24}$/.test(id)) return;
  const m = R.messages?.find((row) => row.id === id);
  if (!m || (m.direct && !Object.hasOwn(R.drivers, m.driver))) return;
  return m;
}

function assistantMessage(id) {
  const m = messageSource(id);
  if (!m) return;
  chat(m.direct ? m.driver : "");
  // A manager can send identical acknowledgements at the same close.
  focusEvidence($(`#conversation [data-message="${m.id}"]`));
}

function auditSource(key) {
  if (!/^(0|[1-9]\d*)$/.test(key)) return;
  const row = R.log?.[key];
  if (Array.isArray(row) && typeof row[0] === "string" && typeof row[1] === "string") return row;
}

function auditLabel(index, at) {
  return (
    t("Entrée ", "Entry ") + (Number(index) + 1) + " · " +
    esc(at.slice(0, 19).replace("T", " ")) + " GMT"
  );
}

function assistantAudit(key) {
  if (!auditSource(key)) return;
  const rows = R.log.map((_, i) => {
    const row = auditSource(String(i));
    if (!row) return "";
    return `<article class="box break" data-audit="${i}">
      <small>${auditLabel(i, row[0])}</small><p>${esc(row[1])}</p></article>`;
  });
  show(t("Historique local", "Local history"), rows.join(""));
  focusEvidence($(`#drawer [data-audit="${key}"]`));
}

function assistantLink(type, key) {
  if (typeof type !== "string" || typeof key !== "string" || !key) return "";
  const link = (action, icon, label, detail = "") =>
    act(
      action,
      sq(icon) +
        `<span class="break"><b>${label}</b>${detail ? ` <small>${detail}</small>` : ""}</span>` +
        ic("ChevronRight"),
      "item",
    );
  if (type === "view") {
    const view = assistantView(key);
    return view ? link(...view) : "";
  }
  if (type === "reason") {
    if (!/^[a-zA-Z]+$/.test(key) || !D.some(d => d.days.some(c => c.date !== "opening" && c.reason === key))) return "";
    const title = key === "sunday" ? t("Dimanches exonérés", "Free Sundays") : L(key);
    return link("aiReason:" + key, "CalendarDays", title, t("Journées et courses", "Service days and trips"));
  }
  if (type === "day") {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(key) || key < R.start || key > R.cutoff.slice(0, 10)) return "";
    if (Number.isNaN(Date.parse(key)) || new Date(key).toISOString().slice(0, 10) !== key) return "";
    return link(
      "day:" + key,
      "CalendarDays",
      day(key),
      key === R.cutoff.slice(0, 10)
        ? t("Encaissements à la clôture", "Collections through cutoff")
        : t("Encaissements et charges", "Collections and charges"),
    );
  }
  if (type === "message") {
    const m = messageSource(key);
    if (!m) return "";
    const channel = m.direct
      ? t("Privé", "Private") + " · " + esc(m.driver)
      : t("Groupe interne", "Operations group");
    const position = chatRows(m.direct ? m.driver : "").indexOf(m) + 1;
    return link(
      "aiMessage:" + key,
      "MessageSquareText",
      "WhatsApp · " + channel,
      "Message " + position + " · " + esc(m.sender) + " · " + chatStamp(m),
    );
  }
  if (type === "audit") {
    const row = auditSource(key);
    if (!row) return "";
    return link(
      "aiAudit:" + key,
      "History",
      t("Historique local", "Local history") + " · " + auditLabel(key, row[0]),
      esc(row[1].length > 90 ? row[1].slice(0, 90) + "…" : row[1]),
    );
  }
  if (type === "pay") {
    const p = payment(key);
    return p
      ? link("pay:" + key, "Receipt", esc(key), [day(p.at), esc(source(p)), money(p.amount)].join(" · "))
      : "";
  }
  if (type === "issue") {
    const q = Q.find((q) => q.key === key);
    return q ? issueItem(q) : "";
  }
  if (type === "vehicle") {
    if (!Object.hasOwn(R.cars, key)) return "";
    const car = R.cars[key];
    return link("car:" + key, "Car", esc(key), esc(car.make_model) + " · " + esc(car.plate));
  }
  if (type === "charge") {
    const item = assistantChargeRow(key);
    if (!item) return "";
    const { code, row } = item;
    return link(
      "aiCharge:" + key,
      "Calendar",
      esc(code) + " · " + day(row.date),
      L(row.reason) + " · " + money(row.due),
    );
  }
  if (!Object.hasOwn(R.drivers, key)) return "";
  const d = R.drivers[key],
    account = esc(key) + " · " + esc(d.name);
  switch (type) {
    case "driver": {
      const status = waitingForCall(d)
        ? followDate(d)
        : d.balance <= 0
          ? t("Aucune relance", "No reminder needed")
          : readyForContact(d)
            ? t("Relance possible", "Eligible for a reminder")
            : t("Relance suspendue", "Reminder on hold");
      return link("driver:" + key, "UserRound", account, money(d.balance) + " · " + status);
    }
    case "statement":
      return link("statement:" + key, "Eye", t("Aperçu chauffeur", "Driver preview"), account);
    case "history":
      return link("history:" + key, "ReceiptText", t("Versements", "Payment history"), account);
    case "trips":
      return link("aiTrips:" + key, "Route", t("Activité Yango", "Yango activity"), account);
    case "ownership":
      return link("ownership:" + key, "Car", t("Rachat du véhicule", "Vehicle ownership"), account);
    case "chat":
      return link(
        "chat:" + key,
        "MessageSquareText",
        t("Conversation privée", "Private conversation"),
        account,
      );
    case "followUp":
      return d.followUp ? link("followUp:" + key, "CalendarCheck", followDate(d), account) : "";
    case "draft":
      if (d.balance > 0 && !waitingForCall(d)) {
        const label = holds(key).length
          ? t("Demander une preuve", "Request evidence")
          : t("Ouvrir le brouillon", "Open draft");
        return link("draft:" + key, "MessageSquareText", label, account);
      }
  }
  return "";
}
