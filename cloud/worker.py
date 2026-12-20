"""Public Rive demo. A visitor and anyone they invite share one sample ledger."""

import csv
import json
import re
from functools import partial
from urllib.parse import urlsplit

import js
from pyodide.ffi import to_js
from storage import CloudMeter, Store, digest, initialize
from transport import exchange
from workers import DurableObject, Response, WorkerEntrypoint

import run
from app import access, api_budget, assistant, portal

API = {
    "/api",
    "/rev",
    "/replay",
    "/changes",
    "/driver/select",
    "/driver/release",
    "/driver/account",
    "/driver/list",
    "/simulate",
    "/assistant",
    "/assistant/preview",
    "/system-en.pdf",
    "/system-fr.pdf",
    "/usage",
}
HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def reply(data, status=200):
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return Response(body, status=status, headers=HEADERS)


def error(code, status):
    return reply({"error": code}, status)


def workspace(value):
    # Random IDs arrive in a header or a WebSocket subprotocol. Use a digest
    # for database keys and socket tags. No data-bearing URL is sent to the server.
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{32}", value):
        raise access.Denied()
    return digest(value)


def bearer(headers):
    value = headers.get("authorization")
    if not value:  # A missing JS header is null in the Workers runtime.
        return ""
    if not value.startswith("Bearer "):
        raise access.Denied()
    return digest(value[7:])


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlsplit(request.url)
        if url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost"):
            return error("https", 403)
        if url.path not in API:
            return error("missing", 404)
        # A single object coordinates reservations across every public demo.
        stub = self.env.FLEET.get(self.env.FLEET.idFromName("rive"))
        return await stub.fetch(request.js_object)


class Fleet(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        initialize(ctx.storage)
        self.active = 0

    async def fetch(self, request):
        url = urlsplit(request.url)
        h = request.js_object.headers
        path = url.path
        post = request.method == "POST"
        if request.method not in ("GET", "POST"):
            return error("method", 405)
        if (post or path == "/changes") and h.get(
            "origin"
        ) != f"{url.scheme}://{url.netloc}":
            return error("origin", 403)
        if url.query and path != "/replay":
            return error("invalid", 400)
        # Retain the existing main storage key and WebSocket channel.
        demo = False
        route = path + ("?" + url.query if url.query else "")
        data = None
        try:
            if path == "/changes" and not post:
                return self.listen(h, demo)
            store = Store(self.ctx.storage, workspace(h.get("x-rive-demo")))
            driver = bearer(h)
            if driver and path not in ("/driver/account", "/driver/release"):
                raise access.Denied()
            if post:
                if (h.get("content-type") or "").split(";")[0] != "application/json":
                    return error("invalid", 415)
                size = int(h.get("content-length") or 0)
                limit = (
                    8 * 1024 * 1024
                    if path == "/api"
                    else (262144 if path.startswith("/assistant") else 8192)
                )
                if size < 1 or size > limit:
                    return error("invalid", 413)
                data = json.loads(await request.text())
                if not isinstance(data, dict):
                    return error("invalid", 400)

            if path == "/driver/list" and not post:
                drivers = run.report(store.load(demo))["drivers"]
                return reply(
                    [{"code": k, "name": v["name"]} for k, v in drivers.items()]
                )
            if path == "/driver/select" and post and not url.query:
                if (
                    set(data) != {"role", "driver", "demo"}
                    or data["role"] != "driver"
                    or data["demo"] is not False
                    or not isinstance(data["driver"], str)
                    or not re.fullmatch(r"LBP-\d+", data["driver"])
                ):
                    return error("invalid", 400)
                return reply(
                    {"token": store.select_driver(data["driver"], data["demo"])}
                )
            if path == "/driver/release" and post and driver:
                store.release(driver)
                return reply({"ok": True})
            if path == "/driver/account" and not url.query:
                session = store.driver(driver)
                return self.change(
                    store,
                    session.demo,
                    lambda: run.driver_view(session, data, store=store),
                )
            if h.get("x-rive-desk") != "1":
                raise access.Denied()
            if not post:
                if path == "/usage":
                    return reply(store.usage())
                if path == "/rev":
                    return reply(store.revision(demo))
                if path in ("/api", "/replay"):
                    return reply(run.view(route, store=store))
                if path in ("/system-en.pdf", "/system-fr.pdf"):
                    return await self.env.ASSETS.fetch(request.js_object)
            elif path in ("/assistant", "/assistant/preview") and not url.query:
                return self.ask(path, data, store)
            elif path == "/simulate":
                return self.change(store, False, lambda: run.simulate(data, store=store))
            elif path == "/api":
                if type(data.get("rev")) is not int or data["rev"] != store.revision(
                    demo
                ):
                    raise portal.Conflict()
                return self.change(
                    store, demo, lambda: run.update(data, demo, store=store)
                )
            return error("missing", 404)
        except access.Denied:
            return error("selection", 401)
        except portal.Conflict:
            return error("stale", 409)
        except api_budget.Failure as exc:
            return error(exc.code, exc.status)
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            IndexError,
            OverflowError,
            StopIteration,
            csv.Error,
            RecursionError,
        ) as exc:
            if path in ("/api", "/simulate", "/replay") and isinstance(exc, ValueError):
                return error(str(exc)[:160] or "Invalid data", 400)
            return error("invalid", 400)

    def ask(self, path, data, store):
        if not assistant.valid(data):
            return error("invalid", 400)
        if data["rev"] != store.revision(False):
            raise portal.Conflict()
        report = run.management_report(store.load(False), for_assistant=True)
        if path.endswith("/preview"):
            return reply(assistant.preview(report, data))
        if self.active >= 3:
            return error("busy", 429)
        key = getattr(self.env, "OPENAI_API_KEY", None)
        if not data.get("ledgerOnly"):
            if not key:
                return error("api_key", 503)
            store.begin_question()
        self.active += 1
        try:
            with api_budget.question(CloudMeter(store, partial(exchange, key))):
                answer = assistant.answer(report, data)
            if data["rev"] != store.revision(False):
                raise portal.Conflict()
            return reply(answer)
        finally:
            self.active -= 1

    def change(self, store, demo, action):
        rev = store.revision(demo)
        result = action()
        if rev != store.revision(demo):
            self.notify(store, demo)
        return reply(result)

    def listen(self, headers, demo):
        if (headers.get("upgrade") or "").lower() != "websocket":
            return error("websocket", 426)
        protocols = [
            s.strip() for s in (headers.get("sec-websocket-protocol") or "").split(",")
        ]
        if protocols[0] != "rive" or len(protocols) not in (2, 3):
            raise access.Denied()
        space = workspace(protocols[1])
        hashed = version = ""
        if len(protocols) == 3:
            store = Store(self.ctx.storage, space)
            hashed = digest(protocols[2])
            session = store.driver(hashed)
            if session.demo != demo:
                raise access.Denied()
            version = run.driver_view(session, store=store)["version"]
        pair = js.Object.values(js.WebSocketPair.new())
        client, server = pair[0], pair[1]
        self.ctx.acceptWebSocket(server, to_js([space + str(int(demo))]))
        server.serializeAttachment(json.dumps([hashed, version]))
        return Response(
            None,
            status=101,
            headers={"Sec-WebSocket-Protocol": "rive"},
            web_socket=client,
        )

    def notify(self, store, demo):
        # A socket receives only a change signal for this room and this mode.
        state = report = None
        for ws in self.ctx.getWebSockets(store.space + str(int(demo))):
            try:
                hashed, version = json.loads(ws.deserializeAttachment())
                if hashed:
                    session = store.driver(hashed)
                    if state is None:
                        state = store.load(demo)
                        report = run.report(state)
                    new = portal.snapshot(state, report, session)["version"]
                    if new == version:
                        continue
                    ws.serializeAttachment(json.dumps([hashed, new]))
                ws.send("changed")
            except Exception:
                try:
                    ws.close(1008, "Reconnect")
                except Exception:
                    pass

    def webSocketMessage(self, ws, message):
        ws.close(1008, "Read only")

    def webSocketClose(self, ws, code, reason, clean):
        if ws.readyState < 2:
            ws.close(1000, "Closed")

    def webSocketError(self, ws, error):
        ws.close(1011, "Reconnect")
