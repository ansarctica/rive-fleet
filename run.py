"""Local management and driver application. Run with python3 run.py."""

import csv
import json
import os
import sys
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit

from app import access, gateway, operations, messaging, ownership, portal
from app.common import require
from app.contact import contact_plan
from app.imports import evidence, prepare, report, revalidate, rate_scenario
from app.ledger import APP, FILES, RULES, close

HOME = Path(os.getenv("RIVE_HOME", APP.parent / ".local"))
PORT = int(os.getenv("PORT", "8471"))
LOCK = threading.RLock()
SEND = threading.Lock()
# Share three concurrent investigations across all tabs on this desk.
ASK = threading.BoundedSemaphore(3)
DEMO = {}
ACCESS = access.Store()
STATIC = APP / "static"


def fresh():
    return {
        "files": {},
        "extra": [],
        "decisions": {},
        "cutoff": RULES["cutoff"],
        "log": [],
        "events": [],
        "rev": 0,
    }


def load(demo):
    if demo:
        return json.loads(json.dumps(DEMO)) if DEMO else fresh()
    f = HOME / "state.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else fresh()


def stamp(s, action):
    s["rev"] += 1
    s["log"].insert(
        0, [datetime.now(timezone.utc).isoformat(timespec="seconds"), action]
    )


def save(s, demo, action):
    stamp(s, action)
    if demo:
        DEMO.clear()
        DEMO.update(s)
    else:
        HOME.mkdir(exist_ok=True, parents=True)
        dest = HOME / "state.json"
        tmp = HOME / "next.json"
        tmp.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        if dest.exists():
            (HOME / "revision-{:06d}.json".format(load(False)["rev"])).write_bytes(
                dest.read_bytes()
            )
        tmp.replace(dest)


def update(data, demo, *, store=None):
    s = (store.load if store else load)(demo)
    sessions = store if store else ACCESS
    require(s["rev"] == data["rev"], "Refresh / Actualiser")
    op = data["op"]
    before = report(s)
    if data.get("estimate"):
        require(op in ("review", "adjust", "holdGroup", "cash", "void"), "Preview")
    if op == "rate":
        return rate_scenario(s, before, data)
    if op == "backup":
        require(not demo, "Test")
        return operations.backup(s)
    if op in ("restorePreview", "restore"):
        require(not demo, "Test")
        recovered = operations.unpack(data["backup"])
        require(not revalidate(recovered), "Preuves modifiées / Changed evidence")
        restored = report(recovered)
        require(restored["wallet"] and not restored["wallet"]["gaps"], "Wave")
        if op == "restorePreview":
            return dict(
                cutoff=recovered["cutoff"],
                rev=recovered["rev"],
                debt=sum(max(0, d["balance"]) for d in restored["drivers"].values()),
            )
        require(data.get("confirmed") is True, "Confirmation")
        op_label = str(recovered["rev"]) + " · " + recovered["cutoff"]
        s = dict(recovered, rev=max(s["rev"], recovered["rev"]))
    elif op == "reset":
        s = dict(fresh(), rev=s["rev"])
    elif op in ("import", "preview"):
        require(not demo, "Test")
        op_label = prepare(s, before, data)
        if op == "preview":
            return op_label
    elif op == "holdGroup":
        key = data["key"]
        item = next(
            i
            for i in before["issues"]
            if i["key"] == key and i["kind"] == "proxy" and not i["decision"]
        )
        note = data["note"].strip()
        require(3 <= len(note) <= 500, "Note")
        ids = item["inferred"]
        require(ids, "Aucun reçu sans code / No inferred receipts")
        for p in before["payments"]:
            if p["id"] in ids:
                s.setdefault("edits", {})[p["id"]] = dict(
                    proof=p["proof"],
                    identities=[before["drivers"][p["driver"]]["identity"], None],
                    driver="",
                    purpose="hold",
                    note=note,
                    amount=p["amount"],
                )
        revalidate(s)
        op_label = " · ".join([key, *ids, note])
    elif op == "adjust":
        key = data["key"]
        p = next(p for p in before["payments"] if p["id"] == key and p.get("editable"))
        note = data["note"].strip()
        require(3 <= len(note) <= 500, "Note")
        edits = s.setdefault("edits", {})
        purpose = data["purpose"]
        code = data.get("driver", "")
        if purpose == "undo":
            require(key in edits, key)
            edits.pop(key)
        else:
            require(
                purpose == "hold" or code in before["drivers"], "Chauffeur / Driver"
            )
            if p["source"] == "Cash":
                require(str(data["amount"]).isdecimal(), "Montant entier / Whole XOF")
            edits[key] = dict(
                proof=p["proof"],
                identities=[
                    before["drivers"].get(c, {}).get("identity")
                    for c in (
                        p.get("adjustment", {}).get("previous", p["driver"]),
                        code,
                    )
                ],
                driver=code,
                purpose=purpose,
                note=note,
                amount=int(data["amount"]) if p["source"] == "Cash" else p["amount"],
            )
        revalidate(s)
        op_label = f"{key} · {purpose} · {code} · {note}"
    elif op in ("incident", "cancelIncident"):
        op_label = operations.downtime(s, before, data)
        revalidate(s)
    elif op in ("followUp", "cancelFollowUp"):
        op_label = operations.follow_up(s, before, data)
    elif op == "ownership":
        op_label = ownership.record(s, before, data)
    elif op == "whatsapp":
        # Private inbound messages originate in the selected driver's account.
        require(
            data["channel"] == "group" or data["kind"] in messaging.OUT,
            "Utilisez l’espace chauffeur / Use the driver app",
        )
        op_label = messaging.record(s, before, data)
    elif op == "note":
        key = data["key"]
        require(any(i["key"] == key for i in before["issues"]), "Case")
        note = data["note"].strip()
        require(3 <= len(note) <= 500, "Note")
        s.setdefault("notes", {}).setdefault(key, []).append(note)
        op_label = key + " · " + note
    elif op == "link":
        key, code = data["key"], data["driver"]
        require(
            key != "claim05"
            and code in before["drivers"]
            and any(
                i["key"] == key and i.get("canLink") and not i["decision"]
                for i in before["issues"]
            ),
            "Dossier / Case",
        )
        s.setdefault("links", {})[key] = code
        op_label = f"{key} · {code}"
    elif op in ("cash", "till", "tillPreview"):
        op_label = operations.record_cash(s, before, data, batch=op != "cash")
        if op == "tillPreview":
            return op_label
        revalidate(s)
    elif op == "void":
        key = data["key"]
        reason = data["note"].strip()
        row = next(
            r
            for r in s["extra"]
            if r["transaction_id"] == key and r["source"] == "Office"
        )
        require(3 <= len(reason) <= 500 and row["status"] == "succeeded", "Note")
        row["status"] = "void"
        revalidate(s)
        op_label = key + " · " + reason
    elif op == "review":
        key = data["key"]
        item = next((i for i in before["issues"] if i["key"] == key), None)
        require(item, "Case / Cas")
        note = data["note"].strip()
        require(3 <= len(note) <= 500, "Note")
        require(
            item["kind"] not in ("wallet", "held", "processing"),
            "Corriger à la source / Correct source",
        )
        code = data.get("driver", "") if item["tx"] else ""
        if data.get("undo"):
            s["decisions"].pop(key, None)
            code = "↶"
        else:
            require(not item["decision"], "Rouvrir / Reopen first")
            if item["tx"]:
                require(code in before["drivers"], "Chauffeur / Driver")
            if item["kind"] == "refundLink":
                require(
                    data.get("original") in item["candidates"],
                    "Reçu initial / Original receipt",
                )
            match = {}
            if item["kind"] == "claim" or item.get("cashClaim"):
                receipt = data.get("claim", "")
                require(
                    receipt == "reject"
                    or (
                        receipt in item["related"]
                        and any(
                            p["id"] == receipt and p["driver"] == item["driver"]
                            for p in before["payments"]
                        )
                    ),
                    "Vérifier le reçu / Check receipt",
                )
                if receipt != "reject":
                    match = {"matchedReceipt": receipt}
            if item["kind"] in (
                "disputed",
                "unknown",
                "importChange",
                "assignment",
                "tripFeed",
            ):
                waive = data.get("waive") is True or data.get("waive") == "yes"
                authorize = data.get("authorize") == "yes"
                require(
                    (authorize and not data.get("waive"))
                    or (not authorize and item.get("canWaive") and waive),
                    "Décision requise / Explicit decision required",
                )
            s["decisions"][key] = {
                "outcome": data.get("claim") or data.get("authorize") or "",
                "original": data.get("original", ""),
                "purpose": data.get("purpose", ""),
                "driver": code,
                "note": note,
                **match,
                "evidence": evidence(before, {key: match})[key],
                "beneficiary": before["drivers"][code]["identity"] if code else None,
                "waive": bool(item.get("canWaive") and data.get("waive")),
            }
        if item["tx"] or item["kind"] == "refundLink":
            revalidate(s)
        op_label = " · ".join(
            filter(
                None,
                [
                    key,
                    code,
                    data.get("claim"),
                    data.get("original"),
                    data.get("purpose"),
                    "waive" if data.get("waive") else data.get("authorize"),
                    note,
                ],
            )
        )
    else:
        raise ValueError("Action")
    after = report(s)
    if data.get("estimate"):
        return dict(
            changes=[
                [
                    code,
                    before["drivers"][code]["balance"],
                    d["balance"],
                    before["drivers"][code]["deposit"],
                    d["deposit"],
                ]
                for code, d in after["drivers"].items()
                if any(
                    d[k] != before["drivers"][code][k] for k in ("balance", "deposit")
                )
            ],
            debt=sum(max(0, d["balance"]) for d in after["drivers"].values()),
        )
    # A cleared debt ends its callback. A new debt must not inherit an old pause.
    for code in list(s.get("followUps", {})):
        if after["drivers"][code]["balance"] <= 0:
            s["followUps"].pop(code)
            op_label += " · " + code + " ✓"
    reviewer = data.get("reviewer", "").strip()
    require(len(reviewer) <= 80, "Nom / Name")
    saved_label = op if op == "reset" else op + " · " + op_label
    (store.save if store else save)(
        s, demo, reviewer + " · " + saved_label if reviewer else saved_label
    )
    if op in ("reset", "restore"):
        sessions.reset(demo)
    elif op == "import":
        for code, prior in before["drivers"].items():
            if after["drivers"].get(code, {}).get("identity") != prior["identity"]:
                sessions.revoke(code, demo)
    return {"ok": True}


def simulate(data, *, store=None):
    def deliver(event):
        if store:
            return receive(event, store=store)
        return gateway.deliver(event, PORT)

    with SEND:
        with LOCK:
            s = (store.load if store else load)(True)
            r = report(s)
        if data.get("rev", s["rev"]) != s["rev"]:
            raise portal.Conflict()
        mode = data["mode"]
        if mode == "retry":
            return deliver(s["events"][-1])
        if mode == "refund":
            last = s["events"][-1]
            require(last["type"] == "merchant.payment_received", "Refund")
            payment = next(p for p in r["payments"] if p["id"] == last["data"]["id"])
            require(
                payment["driver"] and payment["kind"] == "payment",
                "Match first / Identifier",
            )
            code = payment["driver"]
            evt = gateway.event(
                {"phone": payment["phone"]},
                payment["amount"],
                code,
                s["cutoff"],
                payment["id"],
            )
        else:
            code = data["driver"]
            user = r["drivers"][code] if code else {"phone": "0000000000"}
            amount = int(data["amount"])
            wallet = portal.wallet(r, user)
            if mode == "fail" or amount > wallet:
                return {"result": "declined"}
            evt = gateway.event(user, amount, data["reference"], s["cutoff"])
        evt["revision"] = s["rev"]
        return deliver(evt)


def receive(event, *, store=None):
    s = (store.load if store else load)(True)
    for prior in s["events"]:
        if prior["id"] == event["id"] or prior["data"]["id"] == event["data"]["id"]:
            require(
                prior["type"] == event["type"] and prior["data"] == event["data"],
                "Notification contradictoire / Conflicting event",
            )
            return {"result": "duplicate"}
    if event.get("revision", s["rev"]) != s["rev"]:
        return {"result": "stale"}
    post_event(s, event)
    (store.save if store else save)(s, True, event["type"] + " · " + event["id"])
    return {"result": "posted"}


def post_event(s, event):
    s["extra"].append(gateway.normalize(event))
    s["events"].append(event)
    revalidate(s)
    after = report(s)
    for code in list(s.get("followUps", {})):
        if after["drivers"][code]["balance"] <= 0:
            s["followUps"].pop(code)
    return after


def driver_view(session, data=None, *, store=None):
    state = (store.load if store else load)(session.demo)
    current = report(state)
    if data is not None:
        action = portal.submit(state, current, session, data, post_event)
        if action is not None:
            current = report(state)
            result = portal.snapshot(state, current, session)
            (store.save if store else save)(state, session.demo, "Driver · " + action)
            return result
    return portal.snapshot(state, current, session)


def management_report(state, *, for_assistant=False):
    aliases = {} if for_assistant else None
    result = report(state, phone_aliases=aliases)
    if for_assistant:
        result["_phoneAliases"] = aliases
    result["ownership"] = {
        code: ownership.summary(state, result, code)
        for code in state.get("ownership", {})
    }
    result.update(log=state["log"], imported=list(state["files"]))
    return result


def view(path, *, store=None):
    url = urlsplit(path)
    demo = url.query == "demo"
    s = (store.load if store else load)(demo)
    if url.path == "/rev":
        return s["rev"]
    replay = ""
    if url.path == "/replay":
        day, mode = url.query.split(",")
        require(
            mode in ("morning", "reviewed") and day.isdecimal() and 2 <= int(day) <= 22,
            "Date",
        )
        s = fresh()
        result = close(
            cutoff=f"2027-02-{int(day):02}T08:00", reviewed=mode == "reviewed"
        )
        result.update(ownership={}, log=[], imported=[])
        replay = mode
    else:
        require(url.path == "/api", "URL")
        result = management_report(s)
        if not demo and (store or sys.platform != "emscripten"):
            from app import assistant

            result["assistant"] = assistant.profile()
    plans = contact_plan(result)
    return dict(
        result,
        replyText=messaging.REPLY_TEXT,
        proofDrafts={
            code: messaging.evidence_text(result["drivers"][code], plan, result)
            for code, plan in plans.items()
            if plan["holds"]
        },
        contact=plans,
        rev=s["rev"],
        files=FILES,
        events=s["events"],
        demo=demo,
        replay=replay,
    )


class Handler(BaseHTTPRequestHandler):
    def respond(self, body, kind="application/json", status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def token(self):
        value = self.headers.get("Authorization", "")
        return value[7:] if value.startswith("Bearer ") else ""

    def driver_session(self):
        return ACCESS.get(
            self.token(), "driver", touch=self.headers.get("X-Rive-Poll") != "1"
        )

    def require_desk(self):
        # This separates the two local clients, without authenticating a manager.
        # Anyone using the workstation can open the management interface.
        if self.headers.get("X-Rive-Desk") != "1" or "Authorization" in self.headers:
            raise access.Denied()

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        url = urlsplit(self.path)
        try:
            if url.path == "/driver/list":
                require(self.path in ("/driver/list", "/driver/list?demo"), "Path")
                with LOCK:
                    drivers = report(load(url.query == "demo"))["drivers"]
                # The demo picker exposes names and codes only. Account details
                # always require the session of a selected register entry.
                return self.respond(
                    [
                        {"code": code, "name": driver["name"]}
                        for code, driver in drivers.items()
                    ]
                )
            if url.path == "/driver/account":
                with LOCK:
                    user = self.driver_session()
                    require(self.path == url.path, "Path")
                    result = driver_view(user)
                return self.respond(result)
            if url.path in (
                "/api",
                "/replay",
                "/rev",
                "/system-en.pdf",
                "/system-fr.pdf",
            ):
                self.require_desk()
                if not url.path.endswith(".pdf"):
                    with LOCK:
                        result = view(self.path)
                    return self.respond(result)
        except access.Denied as exc:
            return self.respond({"error": str(exc)}, status=exc.status)
        except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
            message = "invalid" if url.path.startswith("/driver/") else str(exc)
            return self.respond({"error": message}, status=400)
        if url.path in ("/system-en.pdf", "/system-fr.pdf"):
            return self.respond(
                (APP.parent / "docs" / "part-a" / url.path[1:]).read_bytes(),
                "application/pdf",
            )
        f = "index.html" if url.path in ("/", "/sim") else url.path[1:]
        if url.path in ("/driver", "/driver/"):
            f = "driver.html"
        if f not in [
            "driver.html",
            "driver.css",
            "driver.js",
            "manage.js",
            "index.html",
            "style.css",
            "app.js",
            "desk.js",
            "ai-links.js",
            "assistant.js",
            "messages.js",
            "activity.js",
            "desk.css",
            "icons.js",
            "inter.woff2",
            "mark.svg",
        ]:
            return self.send_error(404)
        mime = {
            "html": "text/html",
            "js": "text/javascript",
            "css": "text/css",
            "woff2": "font/woff2",
            "svg": "image/svg+xml",
        }
        self.respond((STATIC / f).read_bytes(), mime[f.split(".")[-1]])

    def ask(self, data):
        # The standalone edition never loads the online adapter or calls this route.
        from app import assistant

        if not assistant.valid(data):
            return self.respond({"error": "invalid"}, status=400)

        def current():
            with LOCK:
                if load(False)["rev"] != data["rev"]:
                    raise assistant.Failure("stale", 409)

        try:
            with LOCK:
                state = load(False)
            if state["rev"] != data["rev"]:
                raise assistant.Failure("stale", 409)
            report = management_report(state, for_assistant=True)
            if self.path == "/assistant/preview":
                result = assistant.preview(report, data)
            else:
                result = assistant.answer(report, data, slots=ASK, workspace=HOME)
            current()
            return self.respond(result)
        except assistant.Failure as exc:
            return self.respond({"error": exc.code}, status=exc.status)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_POST(self):
        try:
            size = int(self.headers["Content-Length"])
            if (
                self.path in ("/login", "/driver/account")
                and size > 8192
                or self.path in ("/assistant", "/assistant/preview")
                and size > 262144
            ):
                return self.respond({"error": "invalid"}, status=413)
            require(self.valid() and 0 < size <= 32000000, "Max 32 MB")
            raw = self.rfile.read(size)
            if self.path == "/demo/webhook":
                if not gateway.verify(raw, self.headers.get("Wave-Signature", "")):
                    return self.respond({}, status=401)
                with LOCK:
                    return self.respond(receive(json.loads(raw)))
            require(
                self.headers.get("Origin") == "http://" + self.headers["Host"]
                and self.headers.get("Content-Type") == "application/json",
                "Origin",
            )
            data = json.loads(raw)
            require(isinstance(data, dict), "JSON")
            if self.path == "/login":
                require(set(data) == {"role", "driver", "demo"}, "Fields")
                code, demo = data["driver"], data["demo"]
                require(
                    data["role"] == "driver"
                    and type(demo) is bool
                    and isinstance(code, str),
                    "Profile",
                )
                with LOCK:
                    identity = report(load(demo))["drivers"][code]["identity"]
                    token = ACCESS.select_driver(code, identity, demo)
                return self.respond({"token": token})
            if self.path == "/logout":
                with LOCK:
                    ACCESS.logout(self.token())
                return self.respond({"ok": True})
            if self.path == "/driver/account":
                with LOCK:
                    result = driver_view(self.driver_session(), data)
                return self.respond(result)
            self.require_desk()
            if self.path in ("/assistant", "/assistant/preview"):
                return self.ask(data)
            if self.path == "/simulate":
                return self.respond(simulate(data))
            require(self.path in ("/api", "/api?demo"), "Path")
            with LOCK:
                demo = self.path.endswith("?demo")
                state = load(demo)
                if type(data.get("rev")) is not int or state["rev"] != data["rev"]:
                    raise portal.Conflict()
                result = update(data, demo)
            self.respond(result)
        except access.Denied as exc:
            self.respond({"error": str(exc)}, status=exc.status)
        except portal.Conflict:
            self.respond({"error": "stale"}, status=409)
        except (
            OverflowError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            StopIteration,
            csv.Error,
            URLError,
            AttributeError,
        ) as e:
            if self.path in ("/driver/account", "/login"):
                return self.respond({"error": "invalid"}, status=400)
            self.respond(
                {"error": str(e)[:160] or "Invalid data / Données invalides"},
                status=400,
            )


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print("Rive · " + url, flush=True)
    if "--open" in sys.argv:
        webbrowser.open(url)
    server.serve_forever()
