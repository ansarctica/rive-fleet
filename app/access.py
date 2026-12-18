"""Ephemeral driver sessions for the loopback server. Call under run.LOCK.

Bearer tokens never enter the ledger or its backups.
Choosing a profile in the local demo does not prove the visitor's identity.
The session binds subsequent reads and writes to that register entry only.
"""

import secrets
import time
from dataclasses import dataclass


IDLE_SECONDS = 30 * 60
SESSION_SECONDS = 12 * 60 * 60


class Denied(Exception):
    status = 401

    def __init__(self):
        super().__init__("unauthorized")


@dataclass(frozen=True)
class Session:
    role: str
    code: str = ""
    identity: str = ""
    demo: bool = False


class Store:
    def __init__(self, clock=time.time):
        self.clock = clock
        self._sessions = {}

    def _expire(self):
        # Wall time includes the hours a laptop spends asleep.
        now = self.clock()
        for key, (end, idle, _) in list(self._sessions.items()):
            if now >= min(end, idle):
                del self._sessions[key]
        return now

    def select_driver(self, code, identity, demo):
        """Only use the identity resolved by the server from the current register."""
        if (
            not all(isinstance(s, str) and s for s in (code, identity))
            or type(demo) is not bool
        ):
            raise ValueError("Driver identity")
        now = self._expire()
        user = Session("driver", code, identity, demo)
        token = secrets.token_urlsafe(32)
        self._sessions[token] = (now + SESSION_SECONDS, now + IDLE_SECONDS, user)
        return token

    def revoke(self, code, demo):
        for key, (_, _, user) in list(self._sessions.items()):
            if user.role == "driver" and user.demo == demo:
                if code is None or user.code == code:
                    del self._sessions[key]

    def reset(self, demo):
        """Discard all driver sessions for one workspace on reset or restore."""
        self.revoke(None, demo)

    def get(self, token, role, touch=True):
        now = self._expire()
        if not isinstance(token, str) or token not in self._sessions:
            raise Denied()
        end, _, user = self._sessions[token]
        if user.role != role:
            raise Denied()
        # Polling for changes must not keep an unattended screen signed in.
        if touch:
            self._sessions[token] = (end, now + IDLE_SECONDS, user)
        return user

    def logout(self, token):
        if isinstance(token, str):
            self._sessions.pop(token, None)
