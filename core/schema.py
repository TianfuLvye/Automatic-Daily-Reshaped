""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode


class Source(str, Enum):
    WEIBO = "weibo"
    ZHIHU = "zhihu"
    BILIBILI = "bilibili"
    DOUYIN = "douyin"
    XHS = "xiaohongshu"
    WECHAT_MP = "wechat_mp"
    TOUTIAO = "toutiao"
    THEPAPER = "thepaper"
    NEWS = "news"
    FINANCE = "finance"
    RSS = "rss"
    OTHER = "other"


class Kind(str, Enum):
    HOTLIST = "hotlist"
    ARTICLE = "article"
    POST = "post"
    VIDEO = "video"
    QUOTE = "quote"


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

_TRACKING_PREFIXES = ("utm_", "spm_", "_hs", "mc_", "pk_", "at_", "ga_")
_TRACKING_EXACT = {
    "spm", "from", "from_source", "from_spmid", "share_token", "share_source",
    "share_medium", "share_plat", "share_tag", "share_session_id", "shareurl",
    "timestamp", "unique_k", "vd_source", "buvid", "up_id", "seid",
    "fbclid", "gclid", "yclid", "msclkid", "igshid", "ref", "ref_src",
    "referer", "referrer", "s", "src", "source", "scene", "sessionid",
    "chksm", "srcid", "sharer_sharetime", "sharer_shareid", "exportkey",
    "device_id", "traceid", "trace_id", "logid", "log_id", "click_id",
    "app_platform", "app_version", "channel", "tt_from", "u_code",
}

_ESSENTIAL_PARAMS = {
    "mp.weixin.qq.com": {"__biz", "mid", "idx", "sn"},
    "www.bilibili.com": {"p", "t"},
    "www.youtube.com": {"v", "list"},
    "www.zhihu.com": set(),
}

_HOST_CANONICAL = {
    "m.weibo.cn": "weibo.com",
    "www.weibo.com": "weibo.com",
    "m.zhihu.com": "www.zhihu.com",
    "zhuanlan.zhihu.com": "zhuanlan.zhihu.com",
    "zhihu.com": "www.zhihu.com",
    "m.bilibili.com": "www.bilibili.com",
    "b23.tv": "b23.tv",
    "bilibili.com": "www.bilibili.com",
}


def normalize_url(url: str) -> str:
    ""
    if not url:
        return ""
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url

    parts = urlsplit(url)
    host = parts.hostname or ""
    host = host.lower()
    host = _HOST_CANONICAL.get(host, host)

    essential = _ESSENTIAL_PARAMS.get(host)
    kept = []
    for k, v in parse_qsl(parts.query, keep_blank_values=False):
        lk = k.lower()
        if essential is not None:
            if lk in essential:
                kept.append((k, v))
            continue
        if lk in _TRACKING_EXACT or lk.startswith(_TRACKING_PREFIXES):
            continue
        kept.append((k, v))
    kept.sort()

    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")

    return urlunsplit(("https", host, path, urlencode(kept), ""))


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

_TITLE_NOISE = re.compile(
    r"[\s\u3000]+|[「」『』【】\[\]()《》<>“”\"'’‘·・,。.!?\:;、~\-—_|｜#]+"
)


def normalize_title(title: str) -> str:
    ""
    t = (title or "").strip().lower()
    t = re.sub(r"^\d+[.、]\s*", "", t)
    t = re.sub(r"[\u200b-\u200f\ufeff]", "", t)
    return _TITLE_NOISE.sub("", t)


# ---------------------------------------------------------------------------
# Item
# ---------------------------------------------------------------------------

@dataclass
class Item:
    source: Source
    kind: Kind
    title: str
    url: str

    summary: str | None = None
    content: str | None = None
    author: str | None = None
    author_id: str | None = None

    published_at: datetime | None = None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    rank: int | None = None
    heat: float | None = None
    tags: list[str] = field(default_factory=list)

    collector: str = ""
    raw: dict = field(default_factory=dict)

    score: float | None = None
    cluster_id: str | None = None
    llm_summary: str | None = None
    used_in: str | None = None

    content_hash: str = ""

    images: list[dict] = field(default_factory=list)

    def normalized_url(self) -> str:
        return normalize_url(self.url)

    def compute_hash(self) -> str:
        ""
        nurl = self.normalized_url()
        ntitle = normalize_title(self.title)
        if nurl:
            basis = f"{self.source.value}|url|{nurl}"
        else:
            basis = f"{self.source.value}|title|{ntitle}"
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]

    def __post_init__(self):
        if isinstance(self.source, str):
            self.source = Source(self.source)
        if isinstance(self.kind, str):
            self.kind = Kind(self.kind)
        if self.published_at and self.published_at.tzinfo is None:
            from datetime import timedelta
            self.published_at = self.published_at.replace(
                tzinfo=timezone(timedelta(hours=8))
            ).astimezone(timezone.utc)
        if self.fetched_at.tzinfo is None:
            self.fetched_at = self.fetched_at.replace(tzinfo=timezone.utc)
        if not self.content_hash:
            self.content_hash = self.compute_hash()

    def to_row(self) -> dict:
        d = asdict(self)
        d["source"] = self.source.value
        d["kind"] = self.kind.value
        d["published_at"] = self.published_at.isoformat() if self.published_at else None
        d["fetched_at"] = self.fetched_at.isoformat()
        d["tags"] = json.dumps(self.tags, ensure_ascii=False)
        d["images"] = json.dumps(self.images, ensure_ascii=False) if self.images else None
        d.pop("raw", None)
        return d

    @property
    def text_for_embedding(self) -> str:
        body = self.content or self.summary or ""
        return f"{self.title}\n{body[:2000]}"

    @property
    def length(self) -> int:
        return len(self.content or self.summary or self.title)
