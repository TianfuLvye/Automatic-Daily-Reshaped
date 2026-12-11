
from datetime import datetime, timezone
from collections.abc import Iterator

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from feedparser import FeedParserDict

from .utils.utils import model, Article, ArticleType
from .utils.webtools import load_sources, fetch_feed, extract_content


class ArticleTypeFormat(BaseModel):
    """
    用于约束大模型文章分类结果的结构化输出模型。

    article_type 与 Article 共用 ArticleType 类型，
    保证分类结果属于 Article 所允许的文章类型。
    """
    article_type: ArticleType


def classify_article(title: str, content: str) -> ArticleType:
    """
    让大模型根据文章标题和正文判断文章类型。

    参数：
        title: 文章的原始标题。
        content: Markdown 格式的文章正文。

    返回值：
        Article 所允许的一种文章类型。
    """
    structured_model = model.with_structured_output(
        ArticleTypeFormat,
        method="function_calling",
    )
    result = structured_model.invoke(
        [
            SystemMessage(content="根据文章标题和正文判断文章类型。"),
            HumanMessage(content=f"{title}\n\n{content}"),
        ]
    )
    return result.article_type


def process_raw_data(
    entry: FeedParserDict,
    fulltext: bool,
) -> Article | None:
    """
    将 RSS 文章条目转换为项目使用的 Article 对象。

    参数：
        entry: feedparser 解析得到的文章条目。
        fulltext: RSS 是否已经提供完整正文，
            用于决定正文和图片的提取方式。

    返回值：
        一个 Article 对象，包含标题、正文、来源链接、
        作者、发布时间、文章类型和图片链接。
        如果缺少必要信息或正文为空，则返回 None。
    """
    date = entry.get("published_parsed")

    # 缺少标题、链接或发布时间的文章不予采集。
    if not entry.get("title") or not entry.get("link") or not date:
        return None

    content, images = extract_content(entry, fulltext)

    # 正文为空时，不再调用大模型进行分类。
    if not content.strip():
        return None

    return Article(
        title=entry.title,
        content=content,
        url=entry.link,
        author=entry.get("author", ""),
        published_time=datetime(*date[:6], tzinfo=timezone.utc),
        article_type=classify_article(entry.title, content),
        image_url=images,
    )


def collect() -> Iterator[Article]:
    """
    遍历配置文件中的所有信息源，依次采集和处理文章。

    信息源请求失败时，跳过当前信息源；
    单篇文章处理失败时，跳过当前文章，
    保证其他信息源和文章仍然能够正常采集。

    返回值：
        一个生成器，每次迭代返回一个成功采集、
        提取正文和完成分类的 Article 对象。
    """
    for source in load_sources():
        try:
            entries = fetch_feed(source["url"])
        except Exception as e:
            print(f"信息源采集失败：{source['name']}，{e}")
            continue

        for entry in entries:
            try:
                article = process_raw_data(entry, source["fulltext"])
            except Exception as e:
                print(f"文章处理失败：{entry.get('link', '未知链接')}，{e}")
                continue

            if article is not None:
                yield article