"""The access store is independent of the accounting clock and storage."""

import unittest

from app import access


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.now = 100_000
        self.store = access.Store(clock=lambda: self.now)

    def select(self, code="LBP-02", demo=False, identity="profile"):
        return self.store.select_driver(code, identity, demo)

    def denied(self, method, *args, status=401):
        with self.assertRaises(access.Denied) as error:
            method(*args)
        self.assertEqual(error.exception.status, status)

    def test_driver_code_cannot_substitute_for_a_session(self):
        store = self.store
        self.denied(store.get, "LBP-02", "driver")
        driver = self.select()
        self.denied(store.get, driver, "manager")
        self.assertEqual(
            store.get(driver, "driver"),
            access.Session("driver", "LBP-02", "profile", False),
        )

    def test_logout_affects_only_the_selected_session(self):
        store = self.store
        first, second = self.select(), self.select()
        store.logout(first)
        store.logout(first)
        self.denied(store.get, first, "driver")
        self.assertEqual(store.get(second, "driver").code, "LBP-02")

    def test_each_selection_is_bound_to_its_own_register_entry_and_workspace(self):
        store = self.store
        first = self.select()
        second = self.select("LBP-05", demo=True, identity="other")
        self.assertNotEqual(first, second)
        self.assertEqual(store.get(first, "driver").code, "LBP-02")
        self.assertEqual(
            store.get(second, "driver"), access.Session("driver", "LBP-05", "other", True)
        )
        for change in (dict(identity=""), dict(code=""), dict(demo="false")):
            with self.assertRaises(ValueError):
                self.select(**change)

    def test_import_invalidation_and_reset_respect_account_and_workspace(self):
        store = self.store
        demo = self.select(demo=True)
        other = self.select("LBP-05")
        first, second = self.select(), self.select()
        self.assertNotEqual(first, second)
        store.revoke("LBP-02", False)
        self.denied(store.get, first, "driver")
        self.denied(store.get, second, "driver")
        self.assertEqual(store.get(other, "driver").code, "LBP-05")
        store.reset(False)
        self.denied(store.get, other, "driver")
        self.assertTrue(store.get(demo, "driver").demo)
        store.reset(True)
        self.denied(store.get, demo, "driver")

    def test_poll_and_wrong_role_do_not_extend_idle_lifetime(self):
        store = self.store
        token = self.select()
        self.now += 1799
        store.get(token, "driver", touch=False)
        self.denied(store.get, token, "manager")
        self.now += 1
        self.denied(store.get, token, "driver")

    def test_activity_refreshes_idle_time_but_not_absolute_lifetime(self):
        store = self.store
        token = self.select()
        for _ in range(47):
            self.now += 15 * 60
            store.get(token, "driver")
        self.now += 15 * 60
        self.denied(store.get, token, "driver")

    def test_restart_forgets_driver_sessions(self):
        driver = self.select()
        fresh = access.Store()
        self.denied(fresh.get, driver, "driver")
