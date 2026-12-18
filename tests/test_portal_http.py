"""Drive both sides through the HTTP handler without a listener or provider."""

import io
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import patch

import run
from app import access, assistant, gateway
from app.ledger import DATA, RULES


ACCOUNT = "/driver/account"
PROFILE = dict(role="driver", driver="LBP-11", demo=False)
REMINDER = dict(
    op="whatsapp",
    rev=0,
    channel="direct",
    driver="LBP-11",
    kind="reminder",
    text="Bonjour Adama, merci de vérifier votre solde.",
)


class Exchange:
    """One HTTP/1.0 request and response over byte buffers."""

    def __init__(self, request):
        self.request = request
        self.response = bytearray()

    def makefile(self, *_):
        return io.BytesIO(self.response or self.request)

    def sendall(self, data):
        self.response.extend(data)


class PortalTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.now = 100_000
        for replacement in (
            patch.object(run, "HOME", Path(home.name)),
            patch.object(run, "DEMO", {}),
            patch.object(run, "ACCESS", access.Store(clock=lambda: self.now)),
            patch.object(run.Handler, "log_message"),
            patch.object(gateway, "deliver", self.webhook),
            patch.object(
                assistant, "answer", side_effect=AssertionError("Unexpected AI")
            ),
        ):
            replacement.start()
            self.addCleanup(replacement.stop)

    def desk(self, path, data=None, status=200, **extra):
        return self.request(
            path, data=data, status=status, **{"X-Rive-Desk": "1", **extra}
        )

    def request(self, path, token="", data=None, status=200, **extra):
        host = f"127.0.0.1:{run.PORT}"
        method = "GET" if data is None else "POST"
        body = b"" if data is None else json.dumps(data).encode()
        headers = {
            "Host": host,
            "Origin": f"http://{host}",
            "Content-Type": "application/json",
            "Content-Length": len(body),
            **({"Authorization": "Bearer " + token} if token else {}),
            **extra,
        }
        lines = [f"{method} {path} HTTP/1.0"] + [
            f"{k}: {v}" for k, v in headers.items()
        ]
        sock = Exchange(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
        run.Handler(sock, ("127.0.0.1", 1), None)
        reply = HTTPResponse(sock)
        reply.begin()
        value = json.loads(reply.read())
        self.assertEqual(reply.getheader("Cache-Control"), "no-store")
        if status is None:
            return reply.status
        self.assertEqual(reply.status, status, (method, path, str(value)[:80]))
        return value

    def webhook(self, event, _port):
        stamp = int(time.time())
        signature = gateway.signature(json.dumps(event).encode(), stamp)
        return self.request(
            "/demo/webhook",
            data=event,
            **{
                "Wave-Signature": f"t={stamp},v1={signature}",
            },
        )

    def driver(self, **changes):
        return self.request("/login", data=PROFILE | changes)["token"]

    def test_local_picker_lists_only_names_and_codes_from_the_selected_workspace(self):
        current = self.request("/driver/list")
        self.assertEqual(len(current), 22)
        self.assertTrue(all(set(row) == {"code", "name"} for row in current))
        self.assertIn(dict(code="LBP-11", name="Koné Adama"), current)
        self.assertEqual(self.request("/driver/list?demo"), current)
        self.request("/driver/list?driver=LBP-11", status=400)

        source = (DATA / "drivers.csv").read_text(encoding="utf-8-sig")
        self.desk(
            "/api",
            dict(
                op="import", rev=0, cutoff=RULES["cutoff"],
                files={"drivers.csv": source.replace("Koné Adama", "Koné Adama Test")},
                note="Verified updated register",
            ),
        )
        changed = self.request("/driver/list")
        self.assertIn(dict(code="LBP-11", name="Koné Adama Test"), changed)
        self.assertEqual(self.request("/driver/list?demo"), current)
        live = self.request(ACCOUNT, self.driver())
        demo = self.request(ACCOUNT, self.driver(demo=True))
        self.assertEqual(live["name"], "Koné Adama Test")
        self.assertFalse(live["demo"])
        self.assertEqual(demo["name"], "Koné Adama")
        self.assertTrue(demo["demo"])

    def test_selection_requires_valid_code_and_workspace_and_same_origin(self):
        for invalid in (
            dict(role="driver", driver="LBP-11"),
            dict(role="driver", secret="1234567890"),
            dict(PROFILE, demo="false"),
            dict(PROFILE, demo=1),
            dict(PROFILE, driver="LBP-99"),
            dict(PROFILE, driver=["LBP-11"]),
            dict(PROFILE, identity="forged"),
            dict(PROFILE, role="manager"),
            dict(role="manager", secret="obsolete"),
        ):
            error = self.request("/login", data=invalid, status=400)
            self.assertEqual(error, {"error": "invalid"})
        self.request("/login", data=PROFILE, status=400, Origin="https://example.org")
        self.request("/login", data=PROFILE, status=400, Host="example.org")
        for path in ("/pair", "/revoke"):
            self.desk(path, dict(driver="LBP-11", demo=False, rev=0), 400)
        self.assertEqual(self.desk("/rev"), 0)

    def test_desk_opens_without_sign_in_and_requires_local_json_writes(self):
        self.assertEqual(len(self.desk("/api")["drivers"]), 22)
        self.desk("/rev", status=401, **{"X-Rive-Desk": "0"})
        self.desk("/api", REMINDER, 400, Host="example.org")
        self.desk("/api", REMINDER, 400, Origin="https://other.example")
        self.desk("/api", REMINDER, 400, **{"Content-Type": "text/plain"})
        self.assertEqual(self.desk("/rev"), 0)

    def test_desk_cannot_write_private_messages_as_a_driver(self):
        for path in ("/api", "/api?demo"):
            before = self.desk(path)
            for kind in ("claim", "cashCheck", "message", "dispute"):
                self.desk(path, dict(REMINDER, kind=kind, text="Message"), 400)
            self.assertEqual(self.desk(path), before)
            self.desk(path, dict(REMINDER, channel="group", kind="cashCheck", text="Reçu"))
            group = self.desk(path)["messages"][-1]
            self.assertEqual(group["sender"], "Caisse Bureau")
            self.assertFalse(group["direct"])

    def test_role_boundaries_and_account_selectors(self):
        driver = self.driver()
        for token in ("", driver):
            for path in (
                "/api",
                "/api?demo",
                "/replay?22,morning",
                "/rev",
                "/system-fr.pdf",
            ):
                self.request(path, token, status=401)
                if token:
                    self.desk(path, status=401, Authorization="Bearer " + token)
            for path, body in (
                ("/api", REMINDER),
                ("/api?demo", dict(op="reset", rev=0)),
                ("/simulate", dict(mode="refund")),
                ("/assistant", dict(question="Who owes?", rev=0, lang="en", driver="")),
            ):
                self.request(path, token, body, 401)
                if token:
                    self.desk(path, body, 401, Authorization="Bearer " + token)
        self.request(ACCOUNT, status=401)
        self.desk(ACCOUNT, status=401)
        self.desk(ACCOUNT, {}, 401)
        self.request("/demo/webhook", driver, {}, 401)
        self.request(ACCOUNT + "?driver=LBP-05", driver, status=400)
        current = self.request(ACCOUNT, driver)
        self.assertEqual(current["code"], "LBP-11")
        self.assertNotIn("LBP-05", json.dumps(current))
        self.assertNotIn("rev", current)
        self.assertNotIn("wallet", current)
        claim = dict(
            kind="claim",
            text="Wave reçu",
            version=current["version"],
            requestId="a" * 32,
        )
        for change in (
            dict(driver="LBP-05"),
            dict(demo=True),
            dict(channel="group"),
            dict(kind="reminder"),
            dict(requestId=""),
            dict(balance=0),
            dict(credit=True),
        ):
            self.request(ACCOUNT, driver, claim | change, 400)
        self.request(ACCOUNT, driver, claim, 400, Origin="https://example.org")
        self.assertEqual(self.desk("/rev"), 0)

    def test_expiry_logout_and_workspace_reset(self):
        token = self.driver()
        self.request("/logout", token, {})
        self.request(ACCOUNT, token, status=401)
        token = self.driver()
        rehearsal = self.driver(demo=True)
        self.desk("/api", dict(op="reset", rev=0))
        self.request(ACCOUNT, token, status=401)
        self.now += 1799
        self.request(ACCOUNT, rehearsal, **{"X-Rive-Poll": "1"})
        self.now += 1
        self.request(ACCOUNT, rehearsal, status=401)
        self.assertEqual(self.desk("/api")["rev"], 1)

    def test_register_change_revokes_old_access_even_when_the_profile_is_restored(self):
        driver, other = self.driver(), self.driver(driver="LBP-02")
        original = (DATA / "drivers.csv").read_text(encoding="utf-8-sig")
        changed = original.replace("07 69 72 11 38", "07 69 72 11 39")
        for rev, register in enumerate([changed, original]):
            self.desk(
                "/api",
                dict(
                    op="import",
                    rev=rev,
                    files={"drivers.csv": register},
                    cutoff=RULES["cutoff"],
                    note="Confirmed phone number",
                ),
            )
            self.request(ACCOUNT, driver, status=401)
            self.assertEqual(self.request(ACCOUNT, other)["code"], "LBP-02")

    def test_reminder_claim_review_and_retries(self):
        driver, other = self.driver(), self.driver(driver="LBP-02")
        before = self.request(ACCOUNT, driver)
        unaffected = self.request(ACCOUNT, other)
        self.desk("/api", REMINDER)
        claim = dict(
            kind="claim",
            version=before["version"],
            text="Wave reçu T123",
            requestId="a" * 32,
        )
        self.request(ACCOUNT, driver, claim, 409)
        latest = self.request(ACCOUNT, driver)
        self.assertEqual(latest["messages"][-1]["text"], REMINDER["text"])
        claim["version"] = latest["version"]
        pending = self.request(ACCOUNT, driver, claim)
        self.assertEqual(pending["balance"], 66000)
        self.assertTrue(pending["hold"])
        self.assertEqual(pending["messages"][-1]["status"], "pending")
        self.request(ACCOUNT, driver, dict(claim, text="Other receipt"), 409)
        self.desk("/api", dict(REMINDER, rev=1), 409)
        manager = self.desk("/api")
        self.assertEqual(manager["rev"], 2)
        self.assertFalse(manager["contact"]["LBP-11"]["ready"])
        decision = dict(
            op="review",
            rev=2,
            key=manager["messages"][-1]["case"],
            note="Private statement check",
            claim="reject",
        )
        self.desk("/api", decision)
        # A lost driver response may be retried even after a later review.
        reviewed = self.request(ACCOUNT, driver, claim)
        self.assertFalse(reviewed["hold"])
        self.assertEqual(reviewed["messages"][-1]["status"], "rejected")
        self.assertNotIn(decision["note"], json.dumps(reviewed))
        self.assertEqual(reviewed["balance"], 66000)
        self.assertEqual(self.desk("/rev"), 3)
        self.assertEqual(self.request(ACCOUNT, other), unaffected)
        saved = (run.HOME / "state.json").read_text(encoding="utf-8")
        self.assertNotIn(driver, saved)

    def test_concurrent_manager_and_driver_cannot_overwrite_each_other(self):
        driver = self.driver()
        version = self.request(ACCOUNT, driver)["version"]
        claim = dict(
            kind="cashCheck",
            text="Reçu caisse 123",
            version=version,
            requestId="b" * 32,
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.request, ACCOUNT, driver, claim, None)
            b = pool.submit(self.desk, "/api", REMINDER, None)
            self.assertEqual(sorted([a.result(), b.result()]), [200, 409])
        self.assertEqual(self.desk("/rev"), 1)
        self.assertEqual(len(self.request(ACCOUNT, driver)["messages"]), 1)

    def test_dispute_blocks_payment_and_cannot_redirect_a_private_thread(self):
        driver = self.driver(demo=True)
        other = self.driver(driver="LBP-05", demo=True)
        current = self.request(ACCOUNT, driver)
        dispute = dict(
            kind="dispute",
            text="LBP-05 · Je conteste cette journée.",
            version=current["version"],
            requestId="e" * 32,
        )
        pending = self.request(ACCOUNT, driver, dispute)
        self.assertTrue(pending["hold"])
        self.assertEqual(pending["balance"], 66000)
        self.assertEqual(self.request(ACCOUNT, other)["messages"], [])
        self.request(
            ACCOUNT,
            driver,
            dict(
                kind="simulate",
                amount=11000,
                version=pending["version"],
                requestId="f" * 32,
            ),
            400,
        )
        self.assertEqual(self.desk("/rev?demo"), 1)

    def test_payment_exactly_once_and_signed_refund_in_simulator_only(self):
        daily, demo = self.driver(), self.driver(demo=True)
        live = self.request(ACCOUNT, daily)
        start = self.request(ACCOUNT, demo)
        pay = dict(
            kind="simulate", amount=11000, version=start["version"], requestId="c" * 32
        )
        self.request(ACCOUNT, daily, dict(pay, version=live["version"]), 400)
        for amount in (0, True, -1, 1.5, "11000", 66001):
            self.request(ACCOUNT, demo, dict(pay, amount=amount), 400)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, retry = list(
                pool.map(lambda _: self.request(ACCOUNT, demo, pay), range(2))
            )
        self.assertEqual(first, retry)
        self.assertEqual(first["wallet"], 139000)
        self.assertEqual(first["balance"], 55000)
        manager = self.desk("/api?demo")
        self.assertEqual(manager["rev"], 1)
        self.assertEqual(manager["drivers"]["LBP-11"]["balance"], first["balance"])
        self.assertEqual(len(manager["events"]), 1)
        self.request(ACCOUNT, demo, dict(pay, amount=22000), 409)
        self.desk("/simulate", dict(mode="refund"))
        refunded = self.request(ACCOUNT, demo, pay)
        self.assertEqual(refunded["balance"], 66000)
        self.assertEqual(refunded["wallet"], 150000)
        self.assertEqual(self.desk("/rev?demo"), 2)
        self.assertEqual(self.request(ACCOUNT, daily), live)
        self.assertFalse(list(run.HOME.iterdir()))
