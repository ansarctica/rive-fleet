"""Exercise the same SQL and money rules without Cloudflare or an API key."""

import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import run
from app import access, api_budget, openai_api
from cloud.storage import (
    CHUNK,
    CLOUD_LIMIT,
    DAILY_LIMIT,
    RETENTION,
    CloudMeter,
    Store,
    digest,
    initialize,
)


class SQLite:
    """Minimal adapter for the synchronous subset of the Workers SQL API."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.sql = self

    def exec(self, statement, *args):
        rows = [
            SimpleNamespace(**dict(row)) for row in self.db.execute(statement, args)
        ]
        return SimpleNamespace(one=lambda: rows[0], toArray=lambda: rows)

    def transactionSync(self, fn):
        with self.db:
            fn()


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLite()
        self.addCleanup(self.db.db.close)
        initialize(self.db)
        self.store = Store(self.db, digest("browser-a"))
        self.other = Store(self.db, digest("browser-b"))

    def driver(self, demo=False):
        key = digest(self.store.select_driver("LBP-11", demo))
        return key, self.store.driver(key)

    def test_driver_selection_is_bound_to_one_room(self):
        key, session = self.driver()
        self.assertEqual(session.code, "LBP-11")
        self.assertEqual(Store(self.db, self.store.space).driver(key), session)
        with self.assertRaises(access.Denied):
            self.other.driver(key)
        with self.assertRaises(access.Denied):
            self.store.select_driver("LBP-999", False)
        self.other.release(key)
        self.assertEqual(self.store.driver(key), session)
        self.store.release(key)
        with self.assertRaises(access.Denied):
            self.store.driver(key)

    def test_upgrade_only_carries_over_usage(self):
        db = SQLite()
        self.addCleanup(db.db.close)
        db.exec("CREATE TABLE ledger (demo INTEGER PRIMARY KEY, rev INTEGER)")
        db.exec("INSERT INTO ledger VALUES (0, 4)")
        db.exec("CREATE TABLE chunks (demo INTEGER, part INTEGER, body TEXT)")
        db.exec("""INSERT INTO chunks VALUES (0, 0, '{"private":true}')""")
        db.exec(
            "CREATE TABLE usage (id INTEGER PRIMARY KEY, nano INTEGER, minute INTEGER, attempts INTEGER)"
        )
        db.exec("INSERT INTO usage VALUES (1, 1400000, 0, 0)")
        initialize(db)
        room = Store(db, self.store.space)
        self.assertEqual(room.revision(False), 0)
        self.assertEqual(room.load(False), run.fresh())
        self.assertEqual(room.usage()["today"], 1_400_000)
        room.spend(100, reserving=True)
        initialize(db)
        self.assertEqual(room.usage()["nano"], 1_400_100)
        self.assertEqual(room.usage()["today"], 1_400_100)
        room.save(room.load(False), False, "public")
        self.assertEqual(db.exec("SELECT rev FROM ledger").one().rev, 4)
        self.assertEqual(
            db.exec("SELECT body FROM chunks").one().body, '{"private":true}'
        )

    def test_demo_retry_refund_reset_and_expiry(self):
        main, user = self.driver()
        key, test = self.driver(True)
        original = run.driver_view(user, store=self.store)
        initial = run.driver_view(test, store=self.store)
        data = {
            "kind": "simulate",
            "requestId": "c" * 32,
            "version": initial["version"],
            "amount": 11000,
        }
        first = run.driver_view(test, data, store=self.store)
        self.assertEqual(first, run.driver_view(test, data, store=self.store))
        self.assertEqual(first["balance"], 55000)
        self.assertEqual(self.store.revision(True), 1)
        self.assertEqual(self.other.revision(True), 0)
        self.assertEqual(self.other.load(True), run.fresh())
        run.simulate({"mode": "refund"}, store=self.store)
        self.assertEqual(run.driver_view(test, store=self.store)["balance"], 66000)
        run.update({"op": "reset", "rev": 2}, True, store=self.store)
        with self.assertRaises(access.Denied):
            self.store.driver(key)
        self.assertEqual(run.driver_view(user, store=self.store), original)
        self.assertEqual(self.store.revision(False), 0)
        with (
            patch("cloud.storage.time.time", return_value=4_000_000_000),
            self.assertRaises(access.Denied),
        ):
            self.store.driver(main)

    def test_chunks_persist_and_old_revision_fails(self):
        state = self.store.load(False)
        state["log"] = [["day", "x" * (CHUNK + 100)]]
        self.store.save(state, False, "message")
        reopened = Store(self.db, self.store.space)
        self.assertEqual(reopened.load(False), state)
        with self.assertRaises(ValueError):
            run.update({"op": "reset", "rev": 0}, False, store=reopened)
        run.update({"op": "reset", "rev": 1}, False, store=reopened)
        self.assertEqual(reopened.revision(False), 2)
        self.assertEqual(len(reopened.load(False)["log"]), 1)

    def test_storage_accounting_and_cleanup_are_isolated(self):
        self.store.save(run.fresh(), False, "old")
        size = self.db.exec("SELECT total FROM public_bytes").one().total
        self.assertGreater(size, 0)
        with (
            patch("cloud.storage.MAX_PUBLIC_BYTES", size),
            self.assertRaisesRegex(ValueError, "full"),
        ):
            self.other.save(run.fresh(), False, "new")
        self.assertEqual(self.other.revision(False), 0)
        with patch("cloud.storage.time.time", return_value=4_000_000_000 + RETENTION):
            self.other.save(run.fresh(), False, "new")
        self.assertEqual(self.store.revision(False), 0)
        self.assertEqual(self.store.load(False), run.fresh())
        self.assertEqual(self.other.revision(False), 1)
        self.assertEqual(
            self.db.exec("SELECT total FROM public_bytes").one().total, size
        )

    def test_rejection_refunds_both_counters_without_local_key(self):
        def send(body, timeout, **kwargs):
            return 429, {"error": {"code": "insufficient_quota"}}

        meter = CloudMeter(self.store, send)
        with (
            patch.object(openai_api, "api_key", side_effect=AssertionError),
            api_budget.question(meter),
            self.assertRaisesRegex(api_budget.Failure, "capacity"),
        ):
            openai_api.invoke({"focusedTask": "test"}, "", {}, float("inf"))
        self.assertEqual(self.store.spend(0), 0)
        self.assertEqual(self.other.usage()["today"], 0)

    def test_daily_limit_is_shared_and_survives_reset_and_restart(self):
        usage = self.store.usage()
        self.assertEqual(usage["daily"], 1_000_000_000)
        self.assertEqual(usage["limit"], 4_000_000_000)
        self.assertEqual(usage["perQuestion"], 100_000_000)
        self.store.spend(100_000_000, reserving=True)
        self.other.spend(700_000_000, reserving=True)
        # Upgrading a demo at the former cap leaves exactly $0.20 today.
        initialize(self.db)
        self.assertEqual(self.store.usage()["today"], 800_000_000)
        self.other.spend(200_000_000, reserving=True)
        for demo in (False, True):
            run.update({"op": "reset", "rev": 0}, demo, store=self.store)
        initialize(self.db)
        meter = CloudMeter(self.other, None)
        for try_spend in (
            meter.exhausted,
            lambda: meter.reserve(80, 1024),
            lambda: self.store.spend(1, reserving=True),
        ):
            with self.assertRaisesRegex(api_budget.Failure, "^daily_budget$") as exc:
                try_spend()
            self.assertEqual(exc.exception.status, 429)
        self.assertEqual(self.store.usage()["today"], DAILY_LIMIT)
        self.assertEqual(self.other.usage()["nano"], DAILY_LIMIT)

    def test_fast_reservation_and_actual_price_apply_to_both_counters(self):
        transport = Mock(
            return_value=(
                200,
                {
                    "status": "completed",
                    "model": openai_api.MODEL,
                    "service_tier": "fast",
                    "output": [],
                    "usage": {"input_tokens": 100, "output_tokens": 12},
                },
            )
        )
        meter = CloudMeter(self.store, transport)
        body = {"max_output_tokens": 1024, "service_tier": "fast"}
        # Enough room for a Standard reservation, but not for Fast.
        self.other.spend(DAILY_LIMIT - 1_500_000, reserving=True)
        with self.assertRaisesRegex(api_budget.Failure, "^daily_budget$"):
            openai_api.request(body, meter, float("inf"))
        transport.assert_not_called()
        self.other.spend(-1_500_000)
        openai_api.request(body, meter, float("inf"))
        transport.assert_called_once()
        self.assertEqual(meter.spent, 32_000)
        self.assertEqual(self.store.usage()["today"], DAILY_LIMIT - 3_000_000 + 32_000)
        self.assertEqual(self.other.usage()["nano"], DAILY_LIMIT - 3_000_000 + 32_000)

    def test_in_flight_reservation_blocks_another_send_before_limit(self):
        transport = Mock(
            return_value=(
                200,
                {
                    "status": "completed",
                    "model": openai_api.MODEL,
                    "output": [],
                    "usage": {"input_tokens": 100, "output_tokens": 12},
                },
            )
        )
        first = CloudMeter(self.store, transport)
        other = CloudMeter(self.other, transport)
        estimate = first.reserve(128, 1024)
        prior = DAILY_LIMIT - estimate - 1
        self.store.spend(prior, reserving=True)
        body = {"max_output_tokens": 1024}
        with self.assertRaisesRegex(api_budget.Failure, "^daily_budget$"):
            openai_api.request(body, other, float("inf"))
        transport.assert_not_called()
        first.settle(estimate, 0)
        openai_api.request(body, other, float("inf"))
        transport.assert_called_once()
        self.assertEqual(self.store.usage()["today"], prior + 16_000)
        self.assertEqual(self.other.usage()["nano"], prior + 16_000)

    def test_midnight_keeps_original_reservation_on_previous_day(self):
        meter = CloudMeter(self.store, None)
        with patch("cloud.storage.time.time", return_value=86399):
            estimate = meter.reserve(80, 1024)
            self.other.spend(DAILY_LIMIT - estimate, reserving=True)
        with patch("cloud.storage.time.time", return_value=86400):
            initialize(self.db)
            self.assertEqual(self.store.usage()["today"], 0)
            meter.settle(estimate, 1200)
            settled = DAILY_LIMIT - estimate + 1200
            self.assertEqual(self.store.usage(0)["today"], settled)
            self.assertEqual(self.store.usage()["today"], 0)
            next_call = meter.reserve(100, 2048)
            meter.settle(next_call, None)
            self.assertEqual(self.other.usage()["today"], next_call)
            self.assertEqual(self.other.usage()["nano"], settled + next_call)

    def test_lifetime_limit_still_applies_after_four_days(self):
        for day in range(4):
            self.store.spend(DAILY_LIMIT, day=day, reserving=True)
        with patch("cloud.storage.utc_day", return_value=4):
            meter = CloudMeter(self.other, None)
            self.assertEqual(self.other.usage()["today"], 0)
            self.assertTrue(meter.exhausted())
            with self.assertRaisesRegex(api_budget.Failure, "^budget$"):
                meter.reserve(80, 1024)
            self.assertEqual(self.store.spend(0), CLOUD_LIMIT)

    def test_ai_throttle_survives_reinstantiation(self):
        with patch("cloud.storage.time.time", return_value=60):
            for _ in range(10):
                self.store.begin_question()
            with self.assertRaisesRegex(api_budget.Failure, "rate_limit"):
                self.other.begin_question()
        with patch("cloud.storage.time.time", return_value=125):
            self.store.begin_question()
