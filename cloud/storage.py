"""Anonymous demo ledgers in one SQLite Durable Object, with one shared AI allowance."""

import hashlib
import json
import secrets
import time

import run
from app import access, api_budget

CHUNK = 512 * 1024
MAX_STATE = 8 * 1024 * 1024
MAX_PUBLIC_BYTES = 512 * 1024 * 1024
CLOUD_LIMIT = 4 * api_budget.DOLLAR
DAILY_LIMIT = 80 * api_budget.DOLLAR // 100  # $0.80 across all visitors, per UTC day
RETENTION = 30 * 86400


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def utc_day():
    return int(time.time()) // 86400


# The old password-protected ledger and sessions are deliberately never queried.
# Reuse the installation-wide spending row, including its existing reservations.
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS demo_state (
        space TEXT, demo INTEGER, rev INTEGER NOT NULL, size INTEGER NOT NULL,
        saved INTEGER NOT NULL, PRIMARY KEY(space, demo))""",
    "CREATE INDEX IF NOT EXISTS demo_saved ON demo_state(saved)",
    """CREATE TABLE IF NOT EXISTS demo_chunks (
        space TEXT, demo INTEGER, part INTEGER, body TEXT NOT NULL,
        PRIMARY KEY(space, demo, part))""",
    """CREATE TABLE IF NOT EXISTS selections (
        id TEXT PRIMARY KEY, space TEXT NOT NULL, code TEXT NOT NULL,
        identity TEXT NOT NULL, demo INTEGER NOT NULL, expires INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS by_space ON selections(space, demo, code)",
    "CREATE INDEX IF NOT EXISTS by_expiry ON selections(expires)",
    """CREATE TABLE IF NOT EXISTS usage (
        id INTEGER PRIMARY KEY, nano INTEGER NOT NULL CHECK(nano >= 0),
        minute INTEGER NOT NULL, attempts INTEGER NOT NULL)""",
    "INSERT OR IGNORE INTO usage VALUES (1, 0, 0, 0)",
    """CREATE TABLE IF NOT EXISTS daily_usage (
        day INTEGER PRIMARY KEY, nano INTEGER NOT NULL CHECK(nano >= 0))""",
    """CREATE TABLE IF NOT EXISTS public_bytes (
        id INTEGER PRIMARY KEY, total INTEGER NOT NULL CHECK(total >= 0))""",
    "INSERT OR IGNORE INTO public_bytes VALUES (1, 0)",
)


def initialize(storage):
    sql = storage.sql
    for statement in SCHEMA:
        sql.exec(statement)
    # On the first upgrade only, include the AI estimate from the earlier
    # deployment. A restart or day change must never refill today's allowance.
    sql.exec(
        """INSERT INTO daily_usage(day,nano)
           SELECT ?, nano FROM usage WHERE id=1 AND NOT EXISTS(SELECT 1 FROM daily_usage)""",
        utc_day(),
    )


class Store:
    """Bind one request to the same demo throughout asynchronous API calls."""

    def __init__(self, storage, space):
        self.storage = storage
        self.sql = storage.sql
        self.space = space

    def revision(self, demo):
        return (
            self.sql.exec(
                "SELECT coalesce((SELECT rev FROM demo_state WHERE space=? AND demo=?),0) AS rev",
                self.space,
                int(demo),
            )
            .one()
            .rev
        )

    def load(self, demo):
        rows = self.sql.exec(
            "SELECT body FROM demo_chunks WHERE space=? AND demo=? ORDER BY part",
            self.space,
            int(demo),
        ).toArray()
        return (
            json.loads("".join(row.body for row in rows)) if len(rows) else run.fresh()
        )

    def _prune(self, now):
        # Bound work per mutation. No writes or scheduled jobs for page views.
        expired = self.sql.exec(
            "SELECT space,demo,size FROM demo_state WHERE saved<? ORDER BY saved LIMIT 8",
            now - RETENTION,
        ).toArray()
        for item in expired:
            for table in ("demo_chunks", "demo_state", "selections"):
                self.sql.exec(
                    f"DELETE FROM {table} WHERE space=? AND demo=?",
                    item.space,
                    item.demo,
                )
            self.sql.exec("UPDATE public_bytes SET total=total-? WHERE id=1", item.size)

    def save(self, state, demo, action):
        run.stamp(state, action)
        body = json.dumps(state, separators=(",", ":"), allow_nan=False)
        if len(body) > MAX_STATE:
            raise ValueError("Demo too large / Démo trop volumineuse")
        now = int(time.time())
        key = self.space, int(demo)

        def commit():
            self._prune(now)
            old = (
                self.sql.exec(
                    "SELECT coalesce((SELECT size FROM demo_state WHERE space=? AND demo=?),0) AS size",
                    *key,
                )
                .one()
                .size
            )
            change = len(body) - old
            if (
                self.sql.exec("SELECT total FROM public_bytes WHERE id=1").one().total
                + change
                > MAX_PUBLIC_BYTES
            ):
                raise ValueError("Demo storage full / Stockage saturé")
            self.sql.exec("DELETE FROM demo_chunks WHERE space=? AND demo=?", *key)
            for pos in range(0, len(body), CHUNK):
                self.sql.exec(
                    "INSERT INTO demo_chunks VALUES (?, ?, ?, ?)",
                    *key,
                    pos // CHUNK,
                    body[pos : pos + CHUNK],
                )
            self.sql.exec(
                "INSERT OR REPLACE INTO demo_state VALUES (?, ?, ?, ?, ?)",
                *key,
                state["rev"],
                len(body),
                now,
            )
            self.sql.exec("UPDATE public_bytes SET total=total+? WHERE id=1", change)

        self.storage.transactionSync(commit)

    def reset(self, demo):
        self.sql.exec(
            "DELETE FROM selections WHERE space=? AND demo=?", self.space, int(demo)
        )

    def revoke(self, code, demo):
        self.sql.exec(
            "DELETE FROM selections WHERE space=? AND demo=? AND code=?",
            self.space,
            int(demo),
            code,
        )

    def select_driver(self, code, demo):
        driver = run.report(self.load(demo))["drivers"].get(code)
        if not driver:
            raise access.Denied()
        now = int(time.time())
        token = secrets.token_urlsafe(32)
        self.sql.exec("DELETE FROM selections WHERE expires<=?", now)
        self.sql.exec(
            "INSERT INTO selections VALUES (?, ?, ?, ?, ?, ?)",
            digest(token),
            self.space,
            code,
            driver["identity"],
            int(demo),
            now + access.SESSION_SECONDS,
        )
        return token

    def driver(self, hashed):
        rows = self.sql.exec(
            "SELECT code,identity,demo FROM selections WHERE id=? AND space=? AND expires>?",
            hashed,
            self.space,
            int(time.time()),
        ).toArray()
        if not len(rows):
            raise access.Denied()
        row = rows[0]
        return access.Session("driver", row.code, row.identity, bool(row.demo))

    def release(self, hashed):
        self.sql.exec(
            "DELETE FROM selections WHERE id=? AND space=?", hashed, self.space
        )

    def begin_question(self):
        # All visitors, simulator resets and shared links use one throttle.
        minute = int(time.time()) // 60
        row = self.sql.exec("SELECT minute, attempts FROM usage WHERE id=1").one()
        count = row.attempts if row.minute == minute else 0
        if count >= 10:
            raise api_budget.Failure("rate_limit", 429)
        self.sql.exec(
            "UPDATE usage SET minute=?, attempts=? WHERE id=1", minute, count + 1
        )

    def usage(self, day=None):
        row = self.sql.exec(
            """SELECT nano, coalesce((SELECT nano FROM daily_usage WHERE day=?),0) AS today
               FROM usage WHERE id=1""",
            utc_day() if day is None else day,
        ).one()
        return {
            "nano": row.nano,
            "today": row.today,
            "limit": CLOUD_LIMIT,
            "daily": DAILY_LIMIT,
            "perQuestion": api_budget.PER_QUESTION,
        }

    def spend(self, delta, *, day=None, reserving=False):
        if day is None:
            day = utc_day()
        # This entire sequence is synchronous inside the single Fleet object.
        # A missing usage report leaves both reservations in place.
        usage = self.usage(day)
        if reserving:
            if usage["nano"] + delta > CLOUD_LIMIT:
                raise api_budget.Failure("budget", 429)
            if usage["today"] + delta > DAILY_LIMIT:
                raise api_budget.Failure("daily_budget", 429)
        if delta:

            def update():
                self.sql.exec("UPDATE usage SET nano=nano+? WHERE id=1", delta)
                self.sql.exec(
                    "INSERT OR REPLACE INTO daily_usage(day,nano) VALUES (?,?)",
                    day,
                    usage["today"] + delta,
                )

            self.storage.transactionSync(update)
        return usage["nano"] + delta


class CloudMeter(api_budget.Meter):
    def __init__(self, store, transport):
        super().__init__()
        self.store = store
        self.transport = transport
        self.reservation_day = None

    def exhausted(self):
        current = self.store.usage()
        if current["nano"] >= CLOUD_LIMIT:
            return True
        if current["today"] >= DAILY_LIMIT:
            raise api_budget.Failure("daily_budget", 429)
        return False

    def update(self, delta, *, reserving=False):
        # A request can cross midnight. Settle on the original day and charge
        # the next tool call or correction to the day it actually starts.
        if reserving:
            self.reservation_day = utc_day()
        return self.store.spend(delta, day=self.reservation_day, reserving=reserving)
