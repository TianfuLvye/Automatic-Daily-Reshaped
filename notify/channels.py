""
from __future__ import annotations

from collections.abc import Sequence

IMPLEMENTED = ("email",)
DEFERRED = ("telegram", "feishu", "wecom", "rss", "client")


class UnknownChannelError(ValueError):
    pass


def select_channels(requested: Sequence[str] | None) -> tuple[list[str], list[str]]:
    ""
    names = [str(x).strip().lower() for x in (requested or ()) if str(x).strip()]
    if not names:
        names = ["email"]
    enabled: list[str] = []
    skipped: list[str] = []
    seen: set[str] = set()
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        if name in IMPLEMENTED:
            enabled.append(name)
        elif name in DEFERRED:
            skipped.append(name)
        else:
            raise UnknownChannelError(
                f"未知推送通道 {name!r}(支持 {', '.join(IMPLEMENTED + DEFERRED)})"
            )
    return enabled, skipped
