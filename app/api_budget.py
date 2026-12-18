"""A shared local allowance for Rive, independent of the fleet database.

Store one counter in billionths of a US dollar. Never persist prompts, account
identifiers, API keys or provider responses. A process crash leaves its estimate
reserved. All Rive server processes in this installation share the same counter.
"""

import os
from contextlib import closing, contextmanager
from contextvars import ContextVar
from decimal import Decimal, InvalidOperation
from pathlib import Path

PRIVATE = Path(__file__).resolve().parents[1] / ".private"
DOLLAR = 1_000_000_000
PER_QUESTION = DOLLAR // 10
MAX_CALLS = 6
_current = ContextVar("rive_api_budget", default=None)


class Failure(Exception):
    """Only a fixed public code and HTTP status may leave the server."""

    def __init__(self, code, status):
        super().__init__(code)
        self.code, self.status = code, status


def setting(name, default=None):
    """Read only plain key=value entries. Never execute or interpolate .env."""
    if name in os.environ:
        return os.environ[name]
    path = PRIVATE.parent / ".env"
    try:
        if path.is_symlink() or path.stat().st_size > 16384:
            raise ValueError
        values = []
        for line in path.read_text(encoding="utf-8").splitlines():
            key, eq, value = line.partition("=")
            if eq and key.strip() == name:
                values.append(value.strip())
        if len(values) > 1:
            raise ValueError
        return values[0] if values else default
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        raise Failure(
            "budget" if name == "RIVE_API_BUDGET_USD" else "api_key", 503
        ) from None


def limit():
    try:
        value = Decimal(setting("RIVE_API_BUDGET_USD", "4.50"))
        if value.is_finite() and 0 <= value <= 1_000_000:
            return int(value * DOLLAR)
    except (InvalidOperation, ValueError, OverflowError):
        pass
    raise Failure("budget", 503)


def update(delta, *, reserving=False):
    import sqlite3

    # Reserve before a send, atomically across concurrent users and processes.
    try:
        PRIVATE.mkdir(mode=0o700, exist_ok=True)
        with closing(sqlite3.connect(PRIVATE / "usage.sqlite3", timeout=3)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS spend (id INTEGER PRIMARY KEY, nano INTEGER NOT NULL CHECK(nano >= 0))"
            )
            db.execute("INSERT OR IGNORE INTO spend VALUES (1, 0)")
            spent = db.execute("SELECT nano FROM spend WHERE id=1").fetchone()[0]
            if reserving and spent + delta > limit():
                raise Failure("budget", 429)
            if delta:
                db.execute("UPDATE spend SET nano=nano+? WHERE id=1", (delta,))
            return spent + delta
    except (OSError, sqlite3.Error, OverflowError, TypeError):
        raise Failure("budget", 503) from None


def _rate(tier):
    # Priority is the older name for Fast. Keep uncertain Fast charges reserved.
    return 1 if tier == "default" else 2


def cost(usage, *, tier="default"):
    """GPT-6 Luna text pricing. Include output reasoning tokens once.

    Rates checked 2026-12-18 at https://developers.openai.com/api/docs/models/gpt-6-luna
    Missing or inconsistent usage keeps the preflight reservation.
    """
    if not isinstance(usage, dict):
        return None
    incoming, outgoing = usage.get("input_tokens"), usage.get("output_tokens")
    detail = usage.get("input_tokens_details") or {}
    if not isinstance(detail, dict):
        return None
    cached, written = (
        detail.get("cached_tokens", 0),
        detail.get("cache_write_tokens", 0),
    )
    writes = detail.get("cache_write_tokens_details") or {}
    if not isinstance(writes, dict):
        return None
    long_writes = writes.get("ttl_12h_tokens", 0)
    if not all(
        type(x) is int and x >= 0
        for x in (incoming, outgoing, cached, written, long_writes)
    ):
        return None
    if incoming < 1 or written + cached > incoming or long_writes > written:
        return None
    price = (
        (incoming - cached - written) * 100
        + cached * 10
        + written * 125
        + long_writes * 125
    )
    return _rate(tier) * (
        (price * 2 + outgoing * 750) if incoming > 272_000 else (price + outgoing * 500)
    )


def estimate(size, max_output, *, tier="default"):
    # A conservative byte bound or an API token count for very large inputs.
    tokens = size + 4096
    if tokens > 272_000:
        return _rate(tier) * (tokens * 250 + max_output * 750)
    return _rate(tier) * (tokens * 125 + max_output * 500)


class Meter:
    transport = None

    def update(self, delta, *, reserving=False):
        return update(delta, reserving=reserving)

    def exhausted(self):
        return self.update(0) >= limit()

    def __init__(self):
        self.spent = 0
        self.calls = 0
        self.tiers = set()

    def check_calls(self):
        if self.calls >= MAX_CALLS:
            raise Failure("question_budget", 413)

    def reserve(self, size, max_output, *, tier="default"):
        self.check_calls()
        amount = estimate(size, max_output, tier=tier)
        if self.spent + amount > PER_QUESTION:
            raise Failure("question_budget", 413)
        self.update(amount, reserving=True)
        self.spent += amount
        self.calls += 1
        return amount

    def settle(self, estimate, actual):
        if actual is not None and actual != estimate:
            self.update(actual - estimate)
            self.spent += actual - estimate


@contextmanager
def question(meter=None):
    """Share the same ceiling across tool rounds and the verification retry."""
    active = _current.get()
    if active is not None:
        yield active
        return
    if meter is None:
        meter = Meter()
    token = _current.set(meter)
    try:
        yield meter
    finally:
        _current.reset(token)


if __name__ == "__main__":
    print(f"Rive API estimate ${update(0) / DOLLAR:.6f} of ${limit() / DOLLAR:.2f}")
