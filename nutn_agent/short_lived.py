"""Entries kept in memory for a while: conversations and proposals waiting for a decision."""

from __future__ import annotations

from collections.abc import Callable
from threading import RLock
from time import monotonic
from typing import Generic, TypeVar
from uuid import uuid4

T = TypeVar("T")


class Full(Exception):
    """No room: nothing may be dropped to make some."""


class ShortLived(Generic[T]):
    """Entries by id that disappear when their time is up.

    get() returns the stored object itself, so hold `lock` while changing it. Entries that `in_use`
    accepts never expire and are never dropped for room.
    """

    def __init__(self, *, ttl: float, cap: int, drop_oldest: bool = True,
                 clock: Callable[[], float] = monotonic, in_use: Callable[[T], bool] = lambda value: False,
                 on_drop: Callable[[str], None] = lambda key: None):
        self.ttl = ttl
        self.cap = cap
        self.clock = clock
        self.lock = RLock()
        self._drop_oldest = drop_oldest
        self._in_use = in_use
        self._on_drop = on_drop
        self._entries: dict[str, tuple[float, T]] = {}

    def add(self, value: T, key: str | None = None) -> str:
        """Store under a new id, dropping the entry nearest its deadline when full; else raise Full."""
        with self.lock:
            self._expire()
            if len(self._entries) >= self.cap:
                idle = [item for item, (_, stored) in self._entries.items() if not self._in_use(stored)]
                if not self._drop_oldest or not idle:
                    raise Full
                self._drop(min(idle, key=lambda item: self._entries[item][0]))
            key = key or uuid4().hex
            self._entries[key] = (self.clock() + self.ttl, value)
            return key

    def get(self, key: str) -> T | None:
        with self.lock:
            self._expire()
            entry = self._entries.get(key)
            return entry[1] if entry else None

    def touch(self, key: str) -> None:
        """Start the entry's time again."""
        with self.lock:
            if key in self._entries:
                self._entries[key] = (self.clock() + self.ttl, self._entries[key][1])

    def pop(self, key: str) -> T | None:
        """Take the entry out; a second call finds nothing, so a proposal is decided once."""
        with self.lock:
            value = self.get(key)
            if key in self._entries:
                self._drop(key)
            return value

    def __len__(self) -> int:
        with self.lock:
            self._expire()
            return len(self._entries)

    def _expire(self) -> None:
        now = self.clock()
        for key, (deadline, value) in list(self._entries.items()):
            if deadline <= now and not self._in_use(value):
                self._drop(key)

    def _drop(self, key: str) -> None:
        del self._entries[key]
        self._on_drop(key)
