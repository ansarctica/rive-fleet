// This script runs before either app. Normal links share the browser's sample.
// An invitation selects a room in just this tab, without replacing other demos.
window.RiveHost = (() => {
  const valid = value => /^[a-f0-9]{32}$/.test(value || "");
  const fragment = new URLSearchParams(location.hash.slice(1));
  const invitation = fragment.get("join");
  if (valid(invitation)) {
    sessionStorage.setItem("rive.invitation", invitation);
    fragment.delete("join");
    const rest = fragment.toString();
    history.replaceState(null, "", location.pathname + location.search + (rest ? "#" + rest : ""));
  }
  // Pasting a share link into an already open dashboard may change only
  // the fragment. Reinitialize before any edits can reach the previous room.
  window.addEventListener("hashchange", event => {
    if (valid(new URLSearchParams(location.hash.slice(1)).get("join"))) {
      event.stopImmediatePropagation();
      location.reload();
    }
  });
  if (!valid(localStorage["rive.sample"])) {
    localStorage["rive.sample"] = crypto.randomUUID().replaceAll("-", "");
  }
  const invited = sessionStorage.getItem("rive.invitation");
  const room = valid(invited) ? invited : localStorage["rive.sample"];
  const headers = { "X-Rive-Demo": room };
  const driverPath = path => path === "/login" ? "/driver/select" :
    path === "/logout" ? "/driver/release" : path;

  // Use fragments so the invitation does not enter the URL on the server.
  function shared(path) {
    const url = new URL(path, location.origin);
    const hash = new URLSearchParams(url.hash.slice(1));
    hash.set("join", room);
    url.hash = hash.toString();
    return url.href;
  }
  function bar(driver, test, english) {
    const label = english ? (driver ? "Dashboard" : "Driver app") : (driver ? "Tableau de bord" : "Chauffeurs");
    const path = (driver ? "/" : "/driver") + (test ? "?demo" : "");
    return `<div class="demoBar"><div>
      <span><i></i>${english ? "Demo" : "Démo"}<span class="demoHint"> · ${english ? "Fictional data" : "Données fictives"}</span></span>
      <a class="demoVideo" href="/demo?lang=${english ? "en" : "fr"}" target="_blank" rel="noopener">
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.8"/><path d="M6.5 5.2v5.6L11 8Z" style="stroke:none;fill:currentColor"/></svg>
        ${english ? "Video" : "Vidéo"}<span>4:39</span></a>
      <a class="demoSwitch" href="${shared(path)}" target="_blank" rel="noopener">${label}
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 12l8-8M4.5 4H12v7.5"/></svg></a>
      <button type="button" data-share-demo="${test ? "test" : "main"}">
        <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M7 11l4-4M7 6l1.8-1.8a3.5 3.5 0 0 1 5 5L12 11M11 12l-1.8 1.8a3.5 3.5 0 0 1-5-5L6 7"/></svg>
        ${english ? "Share" : "Partager"}</button>
    </div></div>`;
  }

  // Give a phone or second browser a link to exactly the same sample.
  function share(test) {
    const english = document.documentElement.lang === "en";
    const dialog = document.createElement("dialog");
    dialog.className = "demoShare";
    dialog.setAttribute("aria-labelledby", "shareHeading");
    const copyLabel = english ? "Copy" : "Copier";
    const row = (path, label) => `<label>${label}<span>
        <input readonly value="${shared(path + (test ? "?demo" : ""))}">
        <button type="button" data-copy-demo aria-label="${copyLabel} · ${label}">${copyLabel}</button></span></label>`;
    dialog.innerHTML = `<div>
      <h2 id="shareHeading">${english ? "Share this demo" : "Partager cette démo"}</h2>
      <p>${english ? "Open either link on another device. Anyone with a link can view and edit this same fictional fleet." :
        "Ouvrez un lien sur un autre appareil. Toute personne disposant du lien peut consulter et modifier cette même flotte fictive."}</p>
      ${row("/",english ? "Dashboard" : "Tableau de bord")}
      ${row("/driver",english ? "Driver app" : "Espace chauffeur")}
      <button class="demoClose" type="button">${english ? "Done" : "Fermer"}</button>
    </div>`;
    dialog.querySelector(".demoClose").onclick = () => dialog.close();
    for (const button of dialog.querySelectorAll("[data-copy-demo]")) {
      button.onclick = async () => {
        const field = button.previousElementSibling;
        try {
          await navigator.clipboard.writeText(field.value);
          button.textContent = english ? "Copied" : "Copié";
          setTimeout(() => button.textContent = copyLabel, 1800);
        } catch {
          field.focus();
          field.select();
        }
      };
    }
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
  }
  document.addEventListener("click", e => {
    const button = e.target.closest("[data-share-demo]");
    if (button) {
      e.stopPropagation();
      share(button.dataset.shareDemo === "test");
    }
    // Carry this tab's invitation through the driver's account shortcut,
    // simulator and other links opened in a separate tab.
    const link = e.target.closest("a[href^='/']");
    if (link && link.origin === location.origin && ["/", "/driver", "/sim"].includes(link.pathname)) {
      link.href = shared(link.href);
    }
  }, true);

  let socket, retry, check, delay;
  function stop() {
    clearTimeout(retry);
    clearInterval(check);
    if (socket) {
      socket.onclose = null;
      socket.close();
      socket = null;
    }
  }
  function watch(demo, refresh, token) {
    stop();
    delay = 1500;
    const update = () => { if (!document.hidden) refresh(); };
    function connect() {
      const url = new URL(demo ? "/changes?demo" : "/changes", location.href);
      url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
      socket = new WebSocket(url, token ? ["rive", room, token] : ["rive", room]);
      socket.onopen = () => { delay = 1500; update(); };
      socket.onmessage = update;
      socket.onclose = () => {
        // A reset can revoke this selection while connected or during the
        // handshake. An HTTP 401 takes the driver back to the picker and
        // stops retries, even if the next socket cannot open.
        if (token) update();
        retry = setTimeout(connect, delay + Math.random() * 500);
        delay = Math.min(60000, delay * 2);
      };
    }
    check = setInterval(update, 120000);
    connect();
  }
  async function showEstimate() {
    const target = document.getElementById("cloudEstimate");
    if (!target) return;
    try {
      const {today, daily, nano, limit} = await request("/usage");
      const usd = (n, digits) => "$" + (n / 1e9).toFixed(digits);
      target.textContent = t(
        "Estimation pour tous les visiteurs · Aujourd’hui (UTC) " + usd(today, 4) + " sur " + usd(daily, 2) +
          " · Total " + usd(nano, 4) + " sur " + usd(limit, 2),
        "Estimated for all visitors · Today (UTC) " + usd(today, 4) + " of " + usd(daily, 2) +
          " · Total " + usd(nano, 4) + " of " + usd(limit, 2),
      );
    } catch {
      target.textContent = t("Estimation indisponible", "Estimate unavailable");
    }
  }
  return { headers, suffix: "." + room, driverPath, bar, watch, stop, showEstimate };
})();
