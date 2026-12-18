// Keep each conversation in this tab and on the revision that produced it.
// Only an explicit Ask submits a question. A preview never calls the API.
const aiThreads = new Map();

function aiModel(id) {
  return id
    .replace(/^gpt-/, "GPT‑")
    .replace(/-([a-z])([a-z]+)$/, (_, first, rest) => " " + first.toUpperCase() + rest);
}

// Offline, replay and demo workspaces keep the manual ledger tools in
// their own drawer. They never contribute an answer to an AI conversation.
function localToolsMode() {
  return portable || demo || !!R.replay;
}

function assistantButton(code = "") {
  const local = localToolsMode();
  const label = local ? t("Outils du registre", "Ledger tools") : t("Assistant", "Ask Rive");
  return act(code ? "assist:" + code : "assist", ic(local ? "ReceiptText" : "Spark") + label, "btn ask", label);
}

// Legacy balance links only choose the account. Never submit or calculate
// an answer on behalf of the person opening the link.
function openAskLink() {
  if (sim) return false;
  if (location.hash === "#ask") {
    assistant();
    return true;
  }
  const code = location.hash.match(/^#ask\/(LBP-\d{1,6})\/balance$/)?.[1];
  if (!code || !Object.hasOwn(R.drivers, code)) return false;
  assistant(code);
  return true;
}

// Examples fill an empty draft. Submitting is always a separate action.
function fleetExamples() {
  const questions = [
    t("Donne le top 5 des chauffeurs par recettes la semaine dernière et trace les courses par jour pour la flotte.",
      "Last week, chart the top five earners and show daily fleet trips."),
    t("Compare les recettes brutes et les versements nets du 8 au 14 février avec le 15 au 21 février. Quelle est la variation de chaque total ?",
      "Compare gross fares and net payments for 8–14 February with 15–21 February. How much did each total change?"),
    t("La semaine dernière, donne le top 3 des chauffeurs par recettes. Quand a eu lieu le dernier versement de chacun ? Montre les reçus.",
      "Chart last week’s top three earners. When was each driver’s latest payment that week? Show the receipts."),
    t("Pour chaque chauffeur qui a écrit en privé, combien de temps s’est écoulé entre son dernier message et son dernier versement ?",
      "For each driver who messaged privately, how far apart were the latest incoming message and latest credited payment?"),
    t("Peut-on classer les chauffeurs par bénéfice après carburant, assurance et entretien ? Quelles données manquent ?",
      "Can we rank drivers by profit after fuel, insurance and maintenance? What data is missing?"),
  ];
  return `<details class="aiExamples"><summary>${t("Exemples d’analyses de la flotte", "Try a fleet question")}</summary>
    ${questions.map(q => '<button type="button">' + esc(q) + '</button>').join("")}</details>`;
}

function ledgerTools(d) {
  const items = d
    ? [
        ["balance", t("Comment expliquer ce solde ?", "How is this balance calculated?")],
        ["next", t("Quelle est la prochaine étape ?", "What should I do next?")],
      ]
    : [
        ["ready", t("Qui puis-je relancer aujourd’hui ?", "Who can I contact today?")],
        ["check", t("Quels comptes faut-il vérifier ?", "Which accounts need checking?")],
        [
          "unassigned",
          t("Quels versements restent à identifier ?", "Which payments still need a match?"),
        ],
      ];
  const explanation = portable
    ? t("Pour utiliser l’IA, ouvrez Start Rive sur un ordinateur configuré avec une clé API OpenAI.",
        "For AI, run Start Rive on a computer configured with an OpenAI API key.")
    : t("L’assistant IA est disponible dans le registre actif.", "AI is available in the live workspace.");
  return `<small>${explanation}</small>
    <div class="quickAnswers"><h3>${t("Calculs locaux", "Local calculations")}</h3>
      ${items.map(([key, text]) => act("quick:" + key, text + ic("ArrowRight"), "item spread")).join("")}
    </div>`;
}

function assistantForm(code, fromChat) {
  const d = R.drivers[code];
  return `<form id="ask" class="stack" data-code="${esc(code)}" data-chat="${fromChat}">
    <div class="spread modelLine"><strong>${ic("Spark")} ${esc(aiModel(R.assistant.model))}</strong>
      <span>${t("Lecture seule", "Read only")}</span></div>
    <label><span id="askLabel">${t("Votre question", "Your question")}</span>
    <textarea name="question" rows="3" maxlength="${R.assistant.question}" required placeholder="${d ? t("Quels jours restent impayés ? Montre les reçus.", "Which days are still unpaid? Show me the receipts.") : t("Qui a gagné le plus la semaine dernière ? Donne le top 5 et trace les courses par jour.", "Chart last week’s top five earners and show daily fleet trips.")}"></textarea></label>
    ${d ? "" : fleetExamples()}
    <div id="aiHistory"></div>
    ${chatPicker(code, fromChat)}
    <label class="textOption"><input name="includeText" type="checkbox">
      <span>${t("Inclure tous les textes sources", "Include all source text")}
        <small>${
          d
            ? t(
                "Conversation privée, notes et libellés de ce compte pour cette question.",
                "This account’s private conversation, notes and memos for this question.",
              )
            : t(
                "Toutes les conversations, même privées, les notes, justificatifs, libellés et le journal pour cette question.",
                "All chats, including private ones, notes, evidence, memos and the change log for this question.",
              )
        }</small>
      </span></label>
    ${aiAccess(!!d)}
    ${window.RiveHost ? '<small id="cloudEstimate"></small>' : ""}
    <div class="askFooter">
      <small>${t("Chaque question utilise l’API payante d’OpenAI. Données fictives uniquement.",
        "Each question uses the paid OpenAI API. Use fictional data.")}</small>
      <button class="btn primary" type="submit">${ic("ArrowRight")}${t("Demander", "Ask")}</button>
    </div>
  </form>`;
}

function assistant(code = "", fromChat = false) {
  const d = R.drivers[code], local = localToolsMode();
  const content = local ? ledgerTools(d) : R.assistant
    ? assistantForm(code, fromChat) : `<div class="notice amber">${aiError("unavailable")}</div>`;
  const scope = d
    ? t("Ce compte uniquement", "This account only")
    : `${D.length} ${t("comptes", "accounts")} · ${P.length} ${t("mouvements", "transactions")} · ${C.length} ${t("véhicules", "vehicles")}`;
  show(
    local ? t("Outils du registre", "Ledger tools") : t("Assistant Rive", "Ask Rive"),
    `<div class="scope">${ic("Eye")}<div><b>${d ? esc(d.name) + " · " + esc(d.code) : t("Flotte d’Abidjan", "Abidjan fleet")}</b>
      <small>${scope}</small><small>${day(R.cutoff)} · ${R.cutoff.slice(11)} GMT · ${t("Lecture seule", "Read only")}</small></div></div>
    <div id="answer" data-code="${esc(code)}" role="status"></div>${content}`,
    fromChat ? "chat:" + code : d ? "driver:" + code : "",
  );
  if (local || !R.assistant) return;
  window.RiveHost?.showEstimate();
  const ask = $("#ask");
  ask.querySelector(".aiExamples")?.addEventListener("click", event => {
    if (!event.target.matches("button") || ask.elements.question.value) return;
    event.currentTarget.open = false;
    const draft = ask.elements.question;
    draft.value = event.target.textContent;
    draft.dispatchEvent(new Event("input", {bubbles: true}));
    draft.focus();
  });
  if (!aiThreads.has(code)) aiThreads.set(code, { turns: [] });
  const thread = aiThreads.get(code);
  if (fromChat && !thread.turns.some(turn => turn.pending))
    ask.elements.question.value = t(
      "Que disent ces messages et que confirme le registre ?",
      "What was reported here, and what does the ledger confirm?",
    );
  renderThread(ask, thread);
  const restore = thread.restore;
  delete thread.restore;
  if (restore && restore.turn === thread.turns.at(-1)) {
    document.querySelectorAll("#answer details").forEach((el, index) => {
      el.open = !!restore.open[index];
    });
    $("#drawer").scrollTop = restore.top;
    document.querySelectorAll("#answer button")[restore.focus]?.focus({preventScroll: true});
  }
  ask.addEventListener("input", (event) => {
    $("#aiPreview").replaceChildren();
    if (thread.retry) {
      thread.retry.question = ask.elements.question.value;
      thread.retry.continue = !!ask.elements.continue?.checked;
    }
    if (event.target.name === "continue") {
      $("#askLabel").textContent = event.target.checked
        ? t("Question suivante", "Follow-up question")
        : t("Nouvelle question", "New question");
    }
    if (event.target.name === "includeText") {
      const picker = ask.querySelector(".chatPicker");
      if (picker) picker.hidden = event.target.checked;
    }
  });
}

function aiAccess(scoped) {
  const scope = scoped
    ? t(
        "Toutes les journées, les courses, les affectations, le rachat, les paiements et les vérifications de ce compte. Pour comparer des comptes, ouvrez l’assistant depuis l’en-tête.",
        "Every day, trip summary, assignment, ownership record, payment and review for this account. Open Ask Rive from the header to compare accounts.",
      )
    : t(
        "Toute la flotte par code, les journées, courses, véhicules, rachats, paiements, le portefeuille Wave et toutes les vérifications. Depuis un compte, l’assistant se limite à ce chauffeur.",
        "The fleet by code, daily charges, trips, vehicles, ownership, payments, Wave wallet and all reviews. Open Ask Rive inside a driver account to narrow the scope.",
      );
  return `<details class="aiAccess">
    <summary>${ic("Eye")}${t("Ce que voit OpenAI", "What OpenAI sees")}</summary>
    <label class="textOption"><input type="checkbox" name="investigate">
      <span>${t("Envoyer toutes les données du périmètre dès le départ", "Send all records in scope up front")}
        <small>${t("Votre sélection de textes et de messages reste inchangée.",
          "Your selection of messages and source text still applies.")}</small>
      </span></label>
    <p>${t("Pour un solde, un classement sur une ou plusieurs semaines, une liste de relances ou un lien précis, Rive peut limiter les données envoyées et les réponses possibles. Vérifiez le périmètre avant l’envoi.",
      "For a balance, weekly ranking, reminder list or link, Rive can limit the data sent and the possible replies. Preview the data and read-only access before asking.")}</p>
    <p>${scope}</p>
    <p>${t(
      "Si les sources ne sont pas vérifiables, Rive peut renvoyer une fois la même question avec les mêmes données et une consigne de correction.",
      "If a source check fails, Rive may resubmit the same question and data once with a correction request.",
    )}</p>
    <p>${t(
      "Une analyse peut inclure les dates et types de messages. Seuls les textes sélectionnés sont joints, avec les noms des expéditeurs. Les textes sources peuvent contenir des données personnelles. Vérifiez aussi votre question.",
      "An investigation may include message times and types. Only selected texts are attached, with their senders. Source text can contain personal details. Review your question too.",
    )}</p>
    <p>${t(
      "Vous seul pouvez ouvrir les liens, modifier le registre ou envoyer un message.",
      "Only you can open links, change records or send messages.",
    )}</p>
    ${act("previewAI", (window.RiveHost ? t("Aperçu de la question", "Preview question") : t("Aperçu local de la question", "Preview locally")) + ic("ArrowRight"), "link")}
    <div id="aiPreview" role="status"></div>
  </details>`;
}

// Parallel questions are independent. Only a completed conversation ending
// at the most recently submitted question can provide follow-up context.
function aiHistory(thread) {
  if (thread.turns.some(turn => turn.pending)) return [];
  const complete = thread.turns.filter(turn => !turn.error);
  return complete.slice(Math.max(0, complete.findLastIndex(turn => turn.fresh)));
}

// Restore exact record tokens before including an answer in a follow-up.
function historyEntry(turn) {
  const answer = turn.answer.replace(/\[(\d+)\]/g, (mark, n) =>
    turn.citations?.[n - 1] ? "[" + turn.citations[n - 1] + "]" : mark);
  if ([...answer].length > 24000)
    throw Error(t("Historique trop long. Décochez les échanges précédents.", "History is too long. Uncheck prior questions to continue."));
  return {question: turn.question, answer};
}

function questionData(form) {
  const data = new FormData(form),
    driver = form.dataset.code;
  const includeText = data.has("includeText");
  return {
    rev: R.rev,
    driver,
    lang: en ? "en" : "fr",
    screen: form.dataset.chat === "true" ? "chat" : driver ? "account" : page,
    question: data.get("question").trim(),
    ...(data.has("investigate") ? {investigate: true} : {analyze: true}),
    includeText,
    messages: includeText ? [] : data.getAll("messages"),
    history: data.has("continue") ? aiHistory(aiThreads.get(driver)).map(historyEntry) : [],
  };
}

function needsSelection(form, data) {
  return (
    form.dataset.chat === "true" && !data.messages.length && !data.includeText && !data.history.length
  );
}

function aiError(code) {
  const errors = {
    no_model_reply: t(
      "Rive n’a reçu aucune réponse vérifiée du modèle. Actualisez la page et réessayez.",
      "Rive received no verified AI reply. Refresh the page and try again.",
    ),
    interrupted: t("La connexion a été interrompue avant la fin de l’analyse.", "The connection ended before the analysis was complete."),
    stale: t(
      "Le registre a changé. Actualisez la page puis réessayez.",
      "The ledger changed. Refresh before trying again.",
    ),
    capacity: t(
      "Le crédit ou le quota API OpenAI est épuisé. Vérifiez la facturation du projet.",
      "OpenAI API quota exhausted. Check the project’s billing and credits.",
    ),
    api_key: t(
      "La clé API OpenAI est absente ou refusée. Vérifiez la configuration du serveur.",
      "The OpenAI API key is missing or was rejected. Check the server configuration.",
    ),
    rate_limit: t(
      "Trop de demandes pour le moment. Réessayez plus tard.",
      "The API is busy. Wait before asking again.",
    ),
    budget: t(
      "Rive a suspendu les appels payants. Vérifiez le plafond et le compteur de dépenses.",
      "Paid requests are paused. Check Rive’s spending cap and usage counter.",
    ),
    daily_budget: t(
      "La limite quotidienne de la démo est atteinte. Réessayez après minuit UTC. Les aperçus restent gratuits.",
      "The demo has reached its daily AI limit. Try again after midnight UTC. Previews are still free.",
    ),
    question_budget: t(
      "Cette demande dépasse le budget par question. Limitez le périmètre ou retirez des pièces jointes.",
      "This would exceed the per-question budget. Narrow the scope or remove attachments.",
    ),
    incomplete: t(
      "La réponse a atteint la limite de longueur. Posez une question plus précise.",
      "The response reached its length limit. Try a narrower question.",
    ),
    api_request: t(
      "L’API a refusé la demande. Vérifiez la configuration du serveur.",
      "The API declined the request. Check the server configuration.",
    ),
    unverified: t(
      "Rive a masqué une réponse impossible à vérifier. Consultez le registre ou précisez le compte ou la date.",
      "Rive withheld an answer it couldn’t verify. Check the ledger or specify an account or date.",
    ),
    runtime: t(
      "Rive n’a pas pu vérifier la réponse du modèle.",
      "Rive could not verify the model response.",
    ),
    model: t(
      "Ce projet API ne permet pas d’utiliser GPT‑6 Luna.",
      "This API project does not have access to GPT‑6 Luna.",
    ),
    busy: t(
      "Rive traite déjà plusieurs questions. Votre question est conservée ici. Réessayez dès qu’une réponse arrive.",
      "Rive is working on other questions. Your question is still here. Try again when one finishes.",
    ),
    timeout: t(
      "Délai dépassé. Réessayez dans un instant.",
      "OpenAI timed out. Try again in a moment.",
    ),
    invalid: t(
      "Vérifiez votre question et les messages choisis.",
      "Check your question and the selected messages.",
    ),
    too_large: t(
      "Trop de données. Limitez la question à un compte ou retirez les textes sources.",
      "Too much data. Ask from one account or remove the source text.",
    ),
  };
  return Object.hasOwn(errors, code)
    ? errors[code]
    : t(
        "L’API OpenAI est indisponible. Réessayez plus tard.",
        "The OpenAI API is unavailable. Try again later.",
      );
}

async function previewAI() {
  const form = $("#ask"),
    data = questionData(form);
  const output = document.createElement("div");
  form.querySelector("#aiPreview").replaceChildren(output);
  if (!data.question) {
    output.textContent = t(
      "Saisissez une question pour voir les données sélectionnées.",
      "Type a question to preview the selected data.",
    );
    return form.elements.question.focus();
  }
  if (needsSelection(form, data)) {
    output.textContent = t("Cochez un message à analyser.", "Select a message to analyse.");
    form.querySelector(".chatPicker").open = true;
    return;
  }
  output.textContent = t("Préparation…", "Preparing…");
  try {
    const result = await request("/assistant/preview", data);
    if (!output.isConnected || result.rev !== R.rev) return;
    const {access, payload} = result;
    const available = access?.payload || payload;
    if (!payload || !available?.close || !result.profile) throw Error("no_model_reply");
    const facts = available.close;
    const explanation = t("Le modèle reçoit d’abord un résumé. Il peut ensuite demander d’autres données dans le périmètre indiqué, sans modifier le registre.",
      "The model starts with a summary and can look up more records within this scope. It cannot edit the ledger.");
    const summary = payload.focusedTask
      ? `<p>${t(
          "Seuls la question, les éléments ci-dessous et les liens proposés seront envoyés. Aucun accès supplémentaire au registre ou aux messages.",
          "Only this question, the facts below and the listed destinations go to the model. No additional ledger or message access.",
        )}</p>`
      : access
      ? `<p>${explanation}</p>
        ${line(t("Périmètre", "Scope"), available.scope === "fleet" ? t("Flotte", "Fleet") : esc(available.scope))}
        ${line(t("Messages accessibles", "Available messages"), facts.whatsapp?.length || 0)}
        ${line(t("Textes sources", "Source text"), facts.sourceText ? t("Oui", "Yes") : t("Non", "No"))}`
      : `${line(t("Comptes", "Accounts"), facts.accounts.length)}
      ${line(
        t("Journées et reports", "Days and openings"),
        sum(facts.accounts, (a) => a.charges.length),
      )}
      ${line(t("Véhicules", "Vehicles"), facts.vehicles.length)}
      ${line(t("Dossiers ouverts / traités", "Open / closed cases"), facts.reviewCount + " / " + facts.resolvedCount)}
      ${line(t("Mouvements", "Transactions"), facts.receipts.length)}
      ${line(t("Messages joints", "Attached messages"), facts.whatsapp?.length || 0)}
      ${line(t("Textes sources", "Source text"), facts.sourceText ? t("Oui", "Yes") : t("Non", "No"))}`;
    output.innerHTML = `<b>${window.RiveHost ? t("Aperçu · Aucun envoi à OpenAI","Preview · Nothing sent to OpenAI") : t("Aperçu local · Aucun envoi à OpenAI", "Local preview · Nothing sent to OpenAI")}</b>
      ${line(t("Modèle", "Model"), esc(aiModel(result.profile.model)))}
      ${summary}
      ${line(t("Questions précédentes", "Previous questions"), available.history?.length || 0)}`;
    for (const [label, get] of [
      [access ? t("Données envoyées au départ", "Initial data") : t("Données exactes", "Exact data"),
        () => JSON.stringify(payload, null, 2)],
      ...(access ? [
        [t("Toutes les données accessibles", "All available data"), () => JSON.stringify(available, null, 2)],
        [t("Requêtes autorisées", "Allowed queries"),
          () => JSON.stringify({description: access.description, schema: access.schema}, null, 2)],
      ] : []),
      [t("Consignes de Rive en anglais", "Rive instructions"), () => result.instructions],
      [t("Liens qu’OpenAI peut suggérer", "Links OpenAI can suggest"), () => result.links.join(", ")],
    ]) {
      const section = document.createElement("details");
      section.innerHTML = `<summary>${label}</summary><pre tabindex="0"></pre>`;
      section.addEventListener("toggle", () => (section.lastChild.textContent = get()), { once: true });
      output.append(section);
    }
    output.scrollIntoView({ block: "nearest" });
  } catch (e) {
    output.textContent = aiError(e.message);
  }
}

function quickAnswer(key) {
  if (!localToolsMode()) return;
  const box = $("#answer");
  box.innerHTML = aiResult(ledgerTurn(key, R.drivers[box.dataset.code]));
  box.scrollIntoView({ block: "start" });
}

function ledgerTurn(key, d) {
  const links = [];
  function cite(type, id) {
    const at = links.findIndex((item) => item.type === type && item.id === id);
    return "[" + (at < 0 ? links.push({type, id}) : at + 1) + "]";
  }
  let answer = "", selection = 0;
  if (key === "balance" && d) {
    answer = balanceExplanation(d, cite);
  } else if (key === "next" && d) {
    answer = waitingForCall(d)
      ? followDate(d) + " " + cite("followUp", d.code)
      : holds(d.code).length
        ? reason(holds(d.code)[0].kind)
        : d.balance > 0
          ? nextStep(d)
          : t("Aucune relance à faire.", "No reminder needed.");
    for (const q of holds(d.code)) answer += " " + cite("issue", q.key);
    if (d.balance > 0 && !waitingForCall(d)) answer += " " + cite("draft", d.code);
  } else if (key === "unassigned") {
    const rows = unknown();
    answer = rows.length
      ? t("Montant à identifier", "Awaiting identification") + " · " +
        money(sum(rows, (p) => Math.max(0, p.amount))) + " " + cite("view", "unassigned") +
        (pendingRefunds() ? "\n" + L("refundLink") + " · " + money(pendingRefunds()) : "") +
        "\n" + reason("unmatched") + " " + rows.map((p) => cite("pay", p.id)).join("")
      : t("Tout est affecté.", "Nothing is awaiting allocation.");
  } else {
    const ready = key === "ready";
    const rows = debts().filter((row) => ready ? readyForContact(row) : holds(row.code).length);
    answer = (ready ? t("Relances possibles", "Ready for contact")
      : t("Justificatifs à vérifier avant toute relance", "Check evidence before requesting payment")) +
      " · " + rows.length + " · " + money(sum(rows, (row) => row.balance));
    for (const row of rows) {
      const label = /^LBP-\d+$/.test(row.code) ? row.code : t("Compte", "Account");
      answer += "\n- " + label + " · " + money(row.balance) + " " + cite("driver", row.code);
      if (waitingForCall(row)) answer += " · " + followDate(row) + " " + cite("followUp", row.code);
      if (!ready) for (const q of holds(row.code)) answer += " " + cite("issue", q.key);
    }
    if (rows.length) selection = ready ? 1 : 2;
  }
  return {route: "ledger", answer, links, selection};
}

function balanceExplanation(d, cite) {
  const amount = money(Math.abs(d.balance));
  const label = /^LBP-\d+$/.test(d.code) ? d.code + " · " : "";
  const lines = [
    label + (d.balance < 0 ? t("Avoir de ", "Credit of ") : t("Reste à payer · ", "Amount due · ")) +
      amount + " " + cite("driver", d.code),
    t("Report + charges − versements nets", "Opening + charges − net receipts") +
      "\n" + num(d.opening) + " + " + num(d.expected) +
      " − " + (d.received < 0 ? "(" + num(d.received) + ")" : num(d.received)) +
      " = " + money(d.balance) + " " + cite("history", d.code),
  ];
  if (d.deposit) {
    const deposits = P.filter((p) => p.driver === d.code && p.kind === "deposit");
    lines.push(t("Caution séparée · ", "Separate deposit · ") + money(d.deposit) +
      " " + deposits.map((p) => cite("pay", p.id)).join(""));
  }
  for (const c of d.days.filter((row) => row.left > 0 && row.left < row.due)) {
    const evidence = c.funded.map(([id]) => id === "opening" ?
      cite("driver", d.code) : cite("pay", id));
    lines.push(day(c.date) + " · " + money(c.due - c.left) + t(" couverts", " covered") +
      " " + evidence.join("") + ", " + money(c.left) + t(" encore dus", " still due") +
      " " + cite("charge", d.code + "|" + c.date) + ".");
  }
  return lines.join("\n\n");
}

// The answer and its numbered references are immutable. Presentation can
// group repeated links without changing the evidence sent with follow-ups.
function answerSource(link, number) {
  const container = document.createElement("div");
  const row = assistantLink(link.type, link.id);
  container.innerHTML = row;
  const button = container.querySelector("button[data-act]");
  if (!button) return null;
  const action = button.dataset.act;
  const title = "Source " + number + " · " +
    [...button.querySelectorAll("b, small")].map((el) => el.textContent.trim()).join(" · ");
  let label = button.querySelector("b")?.textContent || button.textContent.trim();
  if (link.type === "pay") {
    const p = payment(link.id);
    label = source(p) + " · " + day(p.at) + " · " + money(p.amount);
  } else if (link.type === "message") {
    label = button.querySelector("small").textContent.split(" · ")[0];
  } else if (link.type === "trips") {
    label = "Yango · " + link.id;
  } else if (link.type === "charge") {
    label = day(link.id.split("|").at(-1));
    if (label !== day("opening")) label = t("Journée du ", "Charge · ") + label;
  } else if (link.type === "audit") {
    label = t("Journal", "Log") + " · " + (Number(link.id) + 1);
  }
  return {action, row, label, title, exact: act(action, number, "aiExact", title)};
}

function aiResult(turn) {
  const sources = turn.links.map((link, i) => answerSource(link, i + 1));
  // Same-day equal payments can have different outcomes. Keep the time
  // visible on collisions and the unique ID available in the full list.
  const counts = new Map();
  for (const s of sources) if (s) counts.set(s.label, (counts.get(s.label) || 0) + 1);
  sources.forEach((s, index) => {
    if (!s) return;
    const {type, id} = turn.links[index];
    let label = s.label;
    if (counts.get(label) > 1) {
      if (type === "pay") label += " · " + payment(id).at.slice(11, 19);
      if (type === "charge") label += " · " + id.split("|")[0];
      label += " · #" + (index + 1);
    }
    s.label = label;
    s.compact = act(s.action, esc(label) + ic("ArrowUpRight"), "aiCite", s.title);
  });
  const seen = new Set();
  const words = (s) => esc(s)
    .replace(/\b\d{4}-\d{2}-\d{2}\b/g, (iso) =>
      day(iso, {day: "numeric", month: "short", year: "numeric"}))
    .replace(/(\d) (FCFA|XOF)\b/g, "$1&nbsp;$2")
    .replace(/\b(?:LBP|V)-\d+\b/g, (code) => {
      if (code.startsWith("V-") && Object.hasOwn(R.cars, code))
        return act("car:" + code, code, "aiAccount", R.cars[code].plate);
      if (!Object.hasOwn(R.drivers, code)) return code;
      const name = R.drivers[code].name;
      const label = seen.has(code) ? code : esc(name) + ' <span>(' + code + ')</span>';
      seen.add(code);
      return act("driver:" + code, label, "aiAccount", name + " · " + code);
    });

  function paragraph(line, first = false) {
    const refs = new Set(), embedded = new Set();
    function prose(fragment) {
      const parts = fragment.split(/(\s*\[\d+\])/g);
      return parts.map((part, index) => {
        if (index % 2 === 0) return words(part);
        const n = Number(part.trim().slice(1, -1));
        if (!sources[n - 1]) return esc(part);
        refs.add(n);
        // A reference can be the object of a verb ("Open [3]", "Le reçu
        // est [2]"). In that case a hidden marker would leave a broken sentence.
        const noun = /(?:\b(?:is|are|was|were|see|open|check|from|via|in|and|est|sont|voir|ouvrez|voir aussi|consultez|dans|et)|[:=→])$/i
          .test(parts[index - 1].trimEnd());
        if (noun) embedded.add(n);
        const s = sources[n - 1];
        const label = noun ? " " + act(s.action, esc(s.label), "aiInline", s.title) : "";
        return label + '<span class="aiPin"> ' + s.exact + '</span>';
      }).join("");
    }
    // A model can put its answer and explanation in a single paragraph.
    // Keep one set of links for the point and emphasize just the conclusion.
    const lead = first && line.match(/^.{16,}?[.!?](?:\s*\[\d+\])*(?=\s+\p{Lu})/u)?.[0];
    const text = lead
      ? '<span class="aiLead">' + prose(lead) + '</span> ' + prose(line.slice(lead.length).trimStart())
      : prose(line);
    // Accounts and cars already open directly from their names. Other
    // records get one descriptive link per point, even if cited many times.
    const records = [...refs].filter((n) => {
      if (embedded.has(n)) return false;
      const {type, id} = turn.links[n - 1];
      if (type === "driver" && seen.has(id)) return false;
      return !["driver", "vehicle"].includes(type) ||
        !line.match(/\b(?:LBP|V)-\d+\b/g)?.includes(id);
    });
    return {html: '<p>' + text + '</p>', records};
  }

  // Keep one visible shortcut to each shared view. Specific receipts,
  // messages and reviews stay beside the claims they support.
  const visibleViews = new Set();
  function trail(records) {
    records = records.filter(n => !visibleViews.has(n));
    if (!records.length) return "";
    if (records.length <= 2) for (const n of records) {
      if (turn.links[n - 1].type === "view") visibleViews.add(n);
    }
    const chips = records.map((n) => sources[n - 1].compact).join("");
    const row = '<div class="aiTrail">' + chips + '</div>';
    const relatedViews = records.length === 3 && records.every(n => {
      const link = turn.links[n - 1];
      return link.id === turn.links[records[0] - 1].id && ["chat", "history", "trips"].includes(link.type);
    });
    return records.length <= 2 || relatedViews ? row :
      `<details class="aiMany"><summary>${records.length} ${t("sources pour ce passage", "sources for this point")}</summary>${row}</details>`;
  }

  const blocks = [];
  let list = [], previous = [];
  function endList() {
    if (!list.length) return;
    previous = [];
    // The same record can substantiate the entire breakdown. Keep any
    // row-specific evidence beside its amount and every numbered pin intact.
    const shared = list.length === 1 ? [] :
      list[0].records.filter(n => list.every(row => row.records.includes(n)));
    const items = list.map(({html, records}) =>
      "<li>" + html + trail(records.filter(n => !shared.includes(n))) + "</li>");
    blocks.push('<ul>' + items.join("") + '</ul>' + trail(shared));
    list = [];
  }
  for (const line of turn.answer.split(/\r?\n/)) {
    if (!line.trim()) continue;
    if (/^[-•] /.test(line)) list.push(paragraph(line.slice(2)));
    else {
      endList();
      const {html, records} = paragraph(line, !blocks.length);
      // If two adjacent points share a receipt or charge, show the pair
      // together. A collapsed group always stays with its own point.
      const merged = [...new Set([...previous, ...records])];
      const together = merged.length <= 2 && records.some(n => previous.includes(n)) &&
        merged.every(n => turn.links[n - 1].type !== "view");
      if (together) blocks.pop();
      previous = together ? merged : records;
      blocks.push(html, trail(previous));
    }
  }
  endList();
  // A long chart should follow the model's conclusion and its source links.
  const charts = aiCharts(turn, sources);
  if (charts) blocks.splice(blocks[0]?.startsWith("<p>") ? 2 : 1, 0, charts);
  const origin = turn.route === "ledger"
    ? t("Calcul du registre · Aucun envoi à OpenAI", "Ledger calculation · Nothing sent to OpenAI")
    : aiModel(turn.model) + (turn.serviceTier === "fast" ? " · Fast" : "");
  const queries = turn.retrieval?.queries;
  const reads = Number.isSafeInteger(queries) && queries > 0
    ? `<small class="aiReads">${queries === 1
        ? t("Une consultation supplémentaire du registre", "One additional ledger lookup")
        : num(queries) + t(" consultations supplémentaires du registre", " additional ledger lookups")}${t(" pour cette réponse", " for this answer")}</small>`
    : "";
  const records = sources.length ? `<details class="sources numbered">
    <summary>${t("Sources et références détaillées", "Records and inline references")} · ${sources.length}</summary>
    ${reads}
    ${turn.model ? `<small class="aiProofNote">${t(
      "Rive contrôle les chiffres cités. Vérifiez l’interprétation dans les pièces d’origine avant d’agir.",
      "Rive checks cited figures. Check the interpretation against these records before acting.",
    )}</small>` : ""}
    ${sources.map((s) => s?.row || `<div class="item">${t("Source indisponible", "Source unavailable")}</div>`).join("")}</details>` : "";
  return `<div class="insight aiReply">
    ${turn.hypothetical ? `<small class="aiScenario">${t("Hypothèse · Aucun versement enregistré", "Hypothetical payment · No entry posted")}</small>` : ""}
    <small class="aiOrigin">${esc(origin)}</small>
    <div class="aiBody">${blocks.join("")}</div>
    ${turn.selection ? btn("focusGroup:" + turn.selection, "ArrowRight", t("Afficher la sélection", "Show selection")) : ""}
    </div>${records}`;
}

// The server creates charts only for rendered reports. The destinations
// come from that answer's own reference list, never from a model action.
function aiCharts(turn, sources) {
  if (!turn.charts?.length || !turn.citations) return "";
  const label = value => value.replace(/\b\d{4}-\d{2}-\d{2}\b/g, iso => day(iso));
  return turn.charts.map(({title, unit, rows}) => {
    if (!rows.length || rows.some(r => !Number.isSafeInteger(r.value) ||
        !sources[turn.citations.indexOf(r.ref)])) return "";
    const values = rows.map(r => r.value);
    const low = Math.min(0, ...values), high = Math.max(0, ...values);
    const scale = 100 / (high - low || 1);
    const bars = rows.map(r => {
      const source = sources[turn.citations.indexOf(r.ref)];
      const name = label(r.label);
      const value = num(r.value) + " " + unit;
      const left = (Math.min(0, r.value) - low) * scale, width = Math.abs(r.value) * scale;
      const bar = '<i style="left:' + left + '%;width:' + width + '%"></i>';
      const track = '<span class="aiTrack" aria-hidden="true" style="--zero:' + (-low * scale) + '%">' + bar + '</span>';
      return act(source.action, '<span>' + esc(name) + '</span><b>' + esc(value) + '</b>' + track,
        "aiBar" + (r.value < 0 ? " negative" : ""), name + " · " + value + " · " + source.title);
    }).join("");
    return '<figure class="aiChart"><figcaption>' + esc(label(title)) + '</figcaption>' + bars + '</figure>';
  }).join("");
}

// Measure the actual wait across closing and reopening the drawer. Don't
// announce each tick or imply that we know which stage the model is in.
function showWait(timer, started) {
  if (!timer.isConnected) return;
  const seconds = Math.floor((performance.now() - started) / 1000);
  if (seconds) timer.textContent = " · " + seconds + " s";
  setTimeout(() => showWait(timer, started), 1000);
}

// Reserve the position before starting the request. Completions replace
// their own slots, so a slow answer never overwrites a newer question.
function startTurn(thread, turn, fresh) {
  turn.slot = (thread.turns.at(-1)?.slot || 0) + 1;
  turn.overlapsQuestion = thread.turns.some(row => row.pending);
  turn.fresh = fresh || turn.overlapsQuestion;
  thread.turns.push(turn);
  delete thread.retry;
}

function trimTurns(thread, turn) {
  if (turn.fresh && !turn.overlapsQuestion && !turn.error)
    thread.turns = thread.turns.slice(thread.turns.indexOf(turn));
  if (!thread.turns.some(row => row.pending))
    thread.turns = thread.turns.slice(-R.assistant.history);
}

function renderTurn(turn) {
  const question = `<div class="aiQuestion" data-slot="${turn.slot}">${esc(turn.question)}</div>`;
  if (turn.pending) {
    const status = t("Analyse IA en cours…", "AI analysis in progress…");
    return question + `<div class="scope thinking">${ic("LoaderCircle")}<div>${status}<span aria-hidden="true"></span>
      <small>${t("Vous pouvez poser une autre question indépendante.", "You can ask another independent question.")}</small></div></div>`;
  }
  if (turn.error) {
    const reattach = turn.attached ? t(
      "Pour réessayer avec les mêmes sources, joignez-les à nouveau.",
      "To retry with the same source text, attach it again.",
    ) : "";
    return question + `<div class="notice amber">${aiError(turn.error)} ${reattach}</div>`;
  }
  return question + aiResult(turn);
}

function renderThread(form, thread, completed = null) {
  const box = $("#answer"), turns = thread.turns, last = turns.at(-1);
  const pending = turns.filter(turn => turn.pending);
  const history = aiHistory(thread);
  // A reply can arrive during typing, preview or attachment selection. Never
  // reset that draft or silently add newly available history to it.
  const drafting = completed && (form.elements.question.value ||
    form.querySelector("input:checked, #aiPreview:not(:empty)"));
  const top = form.getBoundingClientRect().top;
  const split = Math.max(0, turns.findLastIndex(turn => !turn.overlapsQuestion));
  const earlier = turns.slice(0, split);
  // Keep an open set of sources in place as a different question finishes.
  const inspecting = completed && box.querySelector(
    ":scope > .aiReply:has(details[open]), :scope > .aiReply:has(+ .sources[open])",
  );
  const priorSources = inspecting?.nextElementSibling;
  const slot = inspecting?.previousElementSibling.dataset.slot;
  const previousTop = inspecting?.getBoundingClientRect().top;
  box.innerHTML = (earlier.length
    ? `<details class="pastAI"><summary>${t("Questions précédentes", "Earlier questions")} · ${earlier.length}</summary>
       ${earlier.map(renderTurn).join("")}</details>` : "") + turns.slice(split).map(renderTurn).join("");
  box.querySelectorAll(".thinking span").forEach((timer, i) => showWait(timer, pending[i].started));
  const panel = inspecting && box.querySelector(`:scope > .aiQuestion[data-slot="${slot}"] + .aiReply`);
  if (panel) {
    if (priorSources?.matches(".sources")) panel.nextElementSibling.replaceWith(priorSources);
    panel.replaceWith(inspecting);
  }
  if (thread.retry && !drafting) form.elements.question.value = thread.retry.question;

  const label = history.length === 1 && turns.length > 1
    ? t("Joindre uniquement le dernier échange réussi", "Include only the last answered question and reply")
    : t("Joindre les échanges précédents", "Include prior questions and answers");
  form.querySelector("#aiHistory").innerHTML = history.length
    ? `<div class="spread">
    <label class="textOption"><input name="continue" type="checkbox">
      <span>${label} (${history.length})</span></label>
    ${act("clearAI", t("Effacer", "Clear"), "link")}
  </div>` : "";
  if (history.length)
    form.elements.continue.checked = !drafting && (thread.retry?.continue ?? true);
  form.querySelector("#askLabel").textContent = form.elements.continue?.checked
    ? t("Question suivante", "Follow-up question")
    : last ? t("Nouvelle question", "New question") : t("Votre question", "Your question");
  if (last)
    form.elements.question.placeholder = pending.length
      ? t("Poser une autre question, sans historique…", "Ask another question without history…")
      : t("Demandez une précision ou un justificatif…", "Ask for more detail or supporting records…");
  if (drafting) {
    $("#drawer").scrollTop += form.getBoundingClientRect().top - top;
  } else if (panel) {
    $("#drawer").scrollTop += inspecting.getBoundingClientRect().top - previousTop;
  } else if (last) {
    const questions = box.querySelectorAll(":scope > .aiQuestion");
    const index = completed ? turns.indexOf(completed) - split : questions.length - 1;
    (questions[index] || box).scrollIntoView({block: "start"});
  }
}

async function askRive(form) {
  $("#drawer .error").textContent = "";
  const thread = aiThreads.get(form.dataset.code);
  if (!thread) throw Error(aiError("stale"));
  const data = questionData(form);
  if (!data.question) return form.elements.question.focus();
  if (thread.turns.some(({pending}) => pending && pending.question === data.question &&
      pending.lang === data.lang &&
      pending.includeText === data.includeText && pending.investigate === data.investigate &&
      pending.messages.join() === data.messages.join()))
    throw Error(t("Cette question est déjà en cours.", "This question is already in progress."));
  if (needsSelection(form, data)) {
    form.querySelector(".chatPicker").open = true;
    throw Error(
      t("Cochez au moins un message pour cette question.", "Select at least one message for this question."),
    );
  }
  const turn = {question: data.question, pending: data, started: performance.now()};
  startTurn(thread, turn, !data.history.length);
  // Clear this request's opt-ins now, never when a response arrives.
  form.reset();
  form.querySelectorAll("details").forEach((el) => (el.open = false));
  form.querySelector("#aiPreview").replaceChildren();
  form.querySelector(".chatPicker")?.removeAttribute("hidden");
  if (form.querySelector("#chatCount")) form.querySelector("#chatCount").textContent = "0";
  form.querySelectorAll("[name=messages]:not([data-long])").forEach(el => el.disabled = false);
  renderThread(form, thread);
  function redraw() {
    const current = $("#ask");
    if (aiThreads.get(data.driver) === thread && current?.dataset.code === data.driver)
      renderThread(current, thread, turn);
  }
  try {
    const result = await request("/assistant", data);
    if (result.rev !== R.rev || R.replay) throw Error("stale");
    // A local result or an incomplete response cannot stand in for the AI.
    if (result.route === "ledger" || typeof result.model !== "string" || !result.model ||
        typeof result.reasoning !== "string" || !result.reasoning ||
        typeof result.answer !== "string" || !result.answer.trim() ||
        !Array.isArray(result.links)) throw Error("no_model_reply");
    Object.assign(turn, result);
  } catch (e) {
    turn.error = e instanceof TypeError || e instanceof SyntaxError ? "interrupted" : e.message || "unavailable";
    turn.attached = !!data.messages.length || data.includeText;
    if (turn === thread.turns.at(-1))
      thread.retry = {question: data.question, continue: !!data.history.length};
  } finally {
    delete turn.pending;
    // Completion changes the set of answers and source buttons.
    delete thread.restore;
    trimTurns(thread, turn);
    redraw();
    window.RiveHost?.showEstimate();
  }
}
