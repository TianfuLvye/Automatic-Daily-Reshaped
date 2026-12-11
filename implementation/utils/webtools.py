
from pathlib import Path
from urllib.parse import urljoin

import feedparser
import httpx
import trafilatura
import yaml
from bs4 import BeautifulSoup
from markdownify import markdownify


def load_sources():
    """
    读取项目根目录下的信息源配置文件 sources.yaml。

    返回值：
        一个列表，每个元素为一个信息源配置字典，
        包含信息源名称、订阅地址和是否提供完整正文。
    """
    path = Path(__file__).resolve().parents[1] / "sources.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["sources"]


def fetch(url: str) -> httpx.Response:
    """
    向指定地址发送 HTTP GET 请求，获取网络资源。

    参数：
        url: 请求的网络资源地址。

    返回值：
        一个 httpx.Response 对象，包含响应正文、
        HTTP 状态码、响应头和重定向后的地址等信息。
    """
    response = httpx.get(url, timeout=12, follow_redirects=True)
    response.raise_for_status()
    return response


def fetch_feed(url: str):
    """
    获取并解析 RSS 或 Atom 订阅中的文章条目。

    参数：
        url: 原生 RSS 或 RSSHub 提供的订阅地址。

    返回值：
        一个 FeedParserDict 对象列表，每个对象包含一篇文章的
        标题、链接、作者、发布时间、摘要或完整正文等信息。
    """
    return feedparser.parse(fetch(url).content).entries


def extract_content(entry, fulltext: bool) -> tuple[str, list[str]]:
    """
    从 RSS 文章条目或原始网页中提取正文和图片链接。

    参数：
        entry: feedparser 解析得到的文章条目。
        fulltext: RSS 是否已经提供完整正文。
            为 True 时，直接使用 RSS 中的正文。
            为 False 时，访问原始网页并使用 Trafilatura 提取正文。

    返回值：
        一个二元组，第一个元素为 Markdown 格式的文章正文，
        第二个元素为去除重复链接后的正文图片链接列表。
    """
    url = entry.link

    if fulltext:
        # RSS 正文可能存放在 content 或 summary 字段中。
        html = entry.content[0].value if entry.get("content") else entry.summary
    else:
        # 下载原始网页，提取正文对应的 HTML。
        response = fetch(url)
        url = str(response.url)
        html = trafilatura.extract(
            response.text,
            url=url,
            output_format="html",
            include_images=True,
            include_links=True,
            include_formatting=True,
            include_comments=False,
        )

    soup = BeautifulSoup(html, "html.parser")
    images = []

    # 提取图片链接，并从正文中移除图片元素。
    for img in soup.find_all("img", src=True):
        images.append(urljoin(url, img["src"]))
        img.decompose()

    # 将剩余 HTML 转换为 Markdown，保留标题、列表等格式。
    content = markdownify(str(soup), heading_style="ATX").strip()

    # 去除重复的图片链接，同时保留图片的原始顺序。
    return content, list(dict.fromkeys(images))