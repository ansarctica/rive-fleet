"""Run two independently checked answers. The first verified answer wins."""

import os
import signal
import threading
from contextlib import contextmanager
from queue import SimpleQueue

_current = threading.local()


class Cancelled(Exception):
    """Another answer completed while this worker was running."""


def check_cancelled():
    """Avoid launching a retry or fallback after another answer has won."""
    worker = getattr(_current, "worker", None)
    if worker is not None:
        with worker.lock:
            if worker.cancelled:
                raise Cancelled


def _stop(proc):
    # The adapter starts a separate session for the CLI and its reader.
    if proc.returncode is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except ProcessLookupError:
        pass


class _Worker:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.cancelled = False

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.proc is not None:
                _stop(self.proc)


@contextmanager
def watch(proc):
    """Enclose communicate so the owning worker always drains and reaps its CLI."""
    worker = getattr(_current, "worker", None)
    if worker is None:
        yield
        return
    with worker.lock:
        if worker.cancelled:
            # The winner arrived between process creation and registration.
            _stop(proc)
        else:
            worker.proc = proc
    try:
        yield
    finally:
        with worker.lock:
            worker.proc = None
            cancelled = worker.cancelled
    if cancelled:
        raise Cancelled


def race(primary, alternate):
    """Return the first verified result, or the primary error if both fail."""
    workers = (_Worker(), _Worker())
    done = SimpleQueue()

    def run(index, answer):
        _current.worker = workers[index]
        try:
            result = answer()
        except BaseException as error:  # noqa: BLE001 - relay interrupts to caller
            done.put((index, None, error))
        else:
            done.put((index, result, None))
        finally:
            del _current.worker

    try:
        for index, answer in enumerate((primary, alternate)):
            threading.Thread(target=run, args=(index, answer), daemon=True).start()
        errors = {}
        for _ in workers:
            index, result, error = done.get()
            if error is None:
                return result
            if not isinstance(error, Exception):
                raise error
            errors[index] = error
        raise errors[0]
    finally:
        # A completed worker has no active process. On interruption stop both.
        for worker in workers:
            worker.cancel()
