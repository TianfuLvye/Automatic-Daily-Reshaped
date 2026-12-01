""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Iterable

from core.schema import Item
from core.store import Store

log = logging.getLogger("automatic_daily")


class BaseCollector(ABC):
    ""
    name: str = "unnamed"
    interval_minutes: int = 60
    enabled: bool = True
    board: str | None = None

    @abstractmethod
    def collect(self) -> Iterable[Item]:
        ...

    def __repr__(self):
        return f"<{self.__class__.__name__} {self.name} every {self.interval_minutes}m>"


class EmptyResultError(RuntimeError):
    ""


def run_collector(c: BaseCollector, store: Store, *, max_seconds: int = 300,
                  min_expected: int = 1) -> tuple[int, int]:
    ""
    run_id = store.start_run(c.name)
    t0 = time.monotonic()
    try:
        items = []
        for it in c.collect():
            items.append(it)
            if time.monotonic() - t0 > max_seconds:
                log.warning("[%s] 超时截断于 %d 条", c.name, len(items))
                break
        if len(items) < min_expected:
            raise EmptyResultError(f"{c.name} 仅返回 {len(items)} 条")

        new, dup = store.upsert_items(items)
        if c.board:
            store.record_snapshot(items, c.board)
        store.finish_run(run_id, "ok", len(items), new)
        log.info("[%s] ok total=%d new=%d dup=%d", c.name, len(items), new, dup)
        return new, dup
    except Exception as e:
        store.finish_run(run_id, "failed", 0, 0, error=repr(e)[:500])
        log.exception("[%s] failed", c.name)
        return 0, 0
