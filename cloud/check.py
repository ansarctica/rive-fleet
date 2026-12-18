"""Check a new demo over HTTP. No paid calls or changes to existing ledgers."""

import http.client
import json
import secrets
from urllib.parse import urlsplit


class Client:
    def __init__(self, origin):
        self.origin = origin
        self.headers = {
            "Origin": origin,
            "Content-Type": "application/json",
            "X-Rive-Desk": "1",
        }
        parsed = urlsplit(origin)
        cls = (
            http.client.HTTPSConnection
            if parsed.scheme == "https"
            else http.client.HTTPConnection
        )
        self.conn = cls(parsed.netloc, timeout=45)

    def call(self, path, data=None, status=200):
        self.conn.request(
            "GET" if data is None else "POST",
            path,
            None if data is None else json.dumps(data),
            self.headers,
        )
        response = self.conn.getresponse()
        raw = response.read()
        if response.status != status:
            raise AssertionError(
                f"{path} returned {response.status}, expected {status}"
            )
        assert not response.getheader("Set-Cookie")
        if "application/json" in response.getheader("Content-Type", ""):
            assert "no-store" in response.getheader("Cache-Control", "")
            return json.loads(raw)
        return raw


def check(origin="http://127.0.0.1:8787"):
    m, d = Client(origin), Client(origin)
    for path in ("/", "/driver", "/sim"):
        assert b"/hosted.js" in m.call(path)
    for path in ("/api", "/rev", "/usage", "/driver/list", "/driver/account"):
        m.call(path, status=401)
    for path in (
        "/login",
        "/session",
        "/.env",
        "/.dev.vars",
        "/.private/key-path",
        "/run.py",
        "/fleet_dataset/drivers.csv",
    ):
        m.call(path, status=404)
    m.headers["X-Rive-Demo"] = "invalid"
    m.call("/api", status=401)
    sample = secrets.token_hex(16)
    m.headers["X-Rive-Demo"] = d.headers["X-Rive-Demo"] = sample
    del d.headers["X-Rive-Desk"]
    d.call("/api", status=401)
    assert len(d.call("/driver/list")) == 22
    ledger = m.call("/api")
    assert len(ledger["drivers"]) == 22 and ledger["assistant"]["model"] == "gpt-6-luna"
    assert ledger["rev"] == 0 and not ledger["log"]
    assert m.call("/system-en.pdf").startswith(b"%PDF")
    assert m.call("/system-fr.pdf").startswith(b"%PDF")
    assert m.call("/replay?11,morning")["replay"] == "morning"
    rev = ledger["rev"]
    assert m.call("/api", {"op": "backup", "rev": rev})["state"]["rev"] == rev
    print("Fresh dashboard, driver list, replay, both PDFs and backup passed.")
    selection = {"role": "driver", "driver": "LBP-09", "demo": False}
    d.call("/driver/select", dict(selection, driver="LBP-999"), 401)
    d.headers["Authorization"] = (
        "Bearer " + d.call("/driver/select", selection)["token"]
    )
    account = d.call("/driver/account")
    assert (
        account["code"] == "LBP-09"
        and account["balance"] == ledger["drivers"]["LBP-09"]["balance"]
    )
    assert all(k not in account for k in ("drivers", "log", "identity", "phone", "rev"))
    d.headers["X-Rive-Demo"] = secrets.token_hex(16)
    d.call("/driver/account", status=401)
    d.headers["X-Rive-Demo"] = sample
    d.headers["X-Rive-Desk"] = "1"
    for path in ("/api", "/driver/list", "/usage"):
        d.call(path, status=401)
    q = {
        "lang": "en",
        "question": "How much does LBP-09 owe?",
        "rev": rev,
        "analyze": True,
    }
    d.call("/assistant/preview", q, 401)
    d.call("/driver/release", {})
    d.call("/driver/account", status=401)
    print("Driver account, scope and switching passed.")
    before = m.call("/usage")
    assert (before["daily"], before["limit"], before["perQuestion"]) == (
        1_000_000_000,
        4_000_000_000,
        100_000_000,
    )
    m.call("/assistant/preview", dict(q, reasoning="medium"), 400)
    profile = m.call("/assistant/preview", q)["profile"]
    assert (profile["model"], profile["reasoning"], profile["serviceTier"]) == (
        "gpt-6-luna",
        "high",
        "fast",
    )
    ranking = m.call(
        "/assistant/preview", dict(q, question="top 5 earners last 3 weeks")
    )
    assert ranking["profile"]["serviceTier"] == "fast"
    assert ranking["payload"]["focusedTask"] == "periodRanking"
    assert "access" not in ranking and len(json.dumps(ranking["payload"])) < 1300
    period = ranking["payload"]["periodAnalysis"]
    assert (period["from"], period["to"]) == ("2027-02-01", "2027-02-21")
    assert len(period["rankfares"]) == 5
    assert m.call("/usage") == before
    print(
        "Free preview and model lock passed. Estimated USD today / total",
        before["today"] / 1e9,
        before["nano"] / 1e9,
    )


if __name__ == "__main__":
    check()
