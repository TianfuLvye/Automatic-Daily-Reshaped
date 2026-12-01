""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from html import unescape

_BLOCK_BREAK = re.compile(
    r"(?is)"
    r"<\s*br\s*/?\s*>|"
    r"<\s*/\s*(?:p|div|h[1-6]|li|tr|blockquote|section|article|ul|ol|table)\s*>"
)
_TAG_RE = re.compile(r"<[^>]+>")
_INLINE_WS = re.compile(r"[^\S\n]+")
_BLANK = re.compile(r"\n{3,}")
_ZHIHU_SKIP_TITLE = re.compile(
    r"赞同了(?:回答|想法|文章)?|关注了|喜欢了"
)
_DAILY_HEAD = re.compile(r"\d+[、.]\s*(.+?[？?])")
_AUTHOR_NEAR_RELATED = re.compile(
    r"author\s*[:：]?.{0,160}相关文章",
    re.I | re.S,
)


def html_to_text(html: str, *, single_line: bool = False) -> str:
    ""
    if not html:
        return ""
    text = unescape(html).replace("\xa0", " ")
    text = _BLOCK_BREAK.sub("\n\n", text)
    text = _TAG_RE.sub("", text)
    return normalize_paragraphs(text, single_line=single_line)


def normalize_paragraphs(text: str, *, single_line: bool = False) -> str:
    ""
    text = (text or "").replace("\xa0", " ")
    text = _INLINE_WS.sub(" ", text)
    lines = [ln.strip() for ln in text.splitlines()]
    text = "\n".join(lines)
    text = _BLANK.sub("\n\n", text).strip()
    if single_line:
        return re.sub(r"\s+", " ", text).strip()
    return text


def strip_zhihu_footer(text: str) -> str:
    ""
    if not text:
        return text
    window = text[-1500:] if len(text) > 1500 else text
    m = _AUTHOR_NEAR_RELATED.search(window)
    if not m:
        return text.strip()
    abs_start = (len(text) - len(window)) + m.start()
    return text[:abs_start].rstrip()


def is_zhihu_skip_title(title: str) -> bool:
    ""
    return bool(_ZHIHU_SKIP_TITLE.search(title or ""))


def is_zhihu_activity_item(it) -> bool:
    source = getattr(it, "source", None)
    src = source.value if hasattr(source, "value") else source
    if src != "zhihu":
        return False
    if is_zhihu_skip_title(getattr(it, "title", "") or ""):
        return True
    collector = getattr(it, "collector", "") or ""
    return collector.endswith("_动态")


def is_zhihu_daily(it) -> bool:
    ""
    collector = getattr(it, "collector", "") or ""
    if "知乎日报" in collector:
        return True
    source = getattr(it, "source", None)
    src = source.value if hasattr(source, "value") else source
    title = html_to_text(getattr(it, "title", "") or "", single_line=True)
    return src == "zhihu" and "早报" in title


def expand_zhihu_daily_title(title: str, body: str) -> str:
    ""
    cut = (body or "").find("小李精选")
    region = body[:cut] if cut >= 0 else (body or "")
    heads: list[str] = []
    for m in _DAILY_HEAD.finditer(region):
        h = m.group(1).strip()
        if "小李精选" in h or h.startswith("背景"):
            continue
        h = re.split(r"\s*背景", h, maxsplit=1)[0].strip()
        if len(h) < 8:
            continue
        heads.append(h)
        if len(heads) >= 8:
            break
    if len(heads) >= 2:
        return "；".join(heads)
    return title


def readable_body(it) -> str:
    ""
    kind = getattr(it, "kind", None)
    kind_v = kind.value if hasattr(kind, "value") else kind
    raw = (getattr(it, "content", None) or getattr(it, "summary", None) or "")
    if kind_v == "video" and not (raw or "").strip():
        return ""
    text = normalize_paragraphs(raw)
    source = getattr(it, "source", None)
    src = source.value if hasattr(source, "value") else source
    if src == "zhihu":
        text = strip_zhihu_footer(text)
    return text.strip()


def display_title(it) -> str:
    ""
    if is_zhihu_daily(it):
        return "今日知乎日报"
    return html_to_text(getattr(it, "title", "") or "", single_line=True)


def char_count(text: str) -> int:
    ""
    return len(re.sub(r"\s+", "", text or ""))


def is_title_longer_than_body(it) -> bool:
    ""
    return char_count(display_title(it)) > char_count(readable_body(it))


def newspaper_body(it) -> str:
    ""
    body = readable_body(it)
    if not is_zhihu_daily(it):
        return body
    raw = html_to_text(getattr(it, "title", "") or "", single_line=True)
    catalog = expand_zhihu_daily_title(raw, body)
    if not catalog:
        return body
    lead = f"**{catalog}**"
    return f"{lead}\n\n{body}" if body else lead


def item_published_at(it):
    ""
    return getattr(it, "published_at", None) or getattr(it, "fetched_at", None)


CST = timezone(timedelta(hours=8))


def format_dateline(when, *, now: datetime | None = None) -> str:
    ""
    if when is None:
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=CST)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=CST)
    local = when.astimezone(CST)
    today = now.astimezone(CST).date()
    day = local.date()
    hm = local.strftime("%H:%M")
    if day == today:
        return f"今天 {hm}"
    if day == today - timedelta(days=1):
        return f"昨天 {hm}"
    return f"{day.year}年{day.month}月{day.day}日"
