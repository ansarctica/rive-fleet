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
      <a class="demoSwitch" href="${shared(path)}" target="_blank" rel="noopener">${label}
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 12l8-8M4.5 4H12v7.5"/></svg></a>
    </div></div>`;
  }

  document.addEventListener("click", e => {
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
