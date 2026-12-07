"""Per-resource locking to prevent duplicate concurrent AI generation across tabs/requests."""

from contextlib import contextmanager
import threading
from typing import Iterator

_REGISTRY_LOCK = threading.Lock()
_LOCKS: dict[str, threading.Lock] = {}


def _get_lock(key: str) -> threading.Lock:
    with _REGISTRY_LOCK:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[key] = lock
        return lock


@contextmanager
def generation_lock(key: str) -> Iterator[None]:
    """
    Serialize concurrent generation requests for the same resource key.
    Callers should re-check the database inside this block and return early
    if another request already populated the resource.
    """
    lock = _get_lock(key)
    lock.acquire()
    try:
        yield
    finally:
        lock.release()
