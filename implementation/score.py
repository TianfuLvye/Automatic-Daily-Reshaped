import sqlite3

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .SL import find_similar_articles
from .article import Article
from .utils import model


class AIScoreFormat(BaseModel):
    """
    保存大模型返回的评分。

    AI_score 接收 0 到 10 的整数，超出范围时报错。
    """

    AI_score: int = Field(description="AI评分", ge=0, le=10)


def score_quality(data: Article) -> int:
    """
    把文章的标题、正文和作者交给大模型，取得文章质量评分。

    参数：
        data: 需要评分的 Article 对象。

    返回值：
        0 到 10 的整数，分数越高表示文章质量越高。
    """
    structured_model = model.with_structured_output(
        AIScoreFormat,
        method="function_calling",
    )
    result = structured_model.invoke(
        [
            SystemMessage(content="你是一个数据处理专家，负责给文章进行评分"),
            HumanMessage(
                content=f"标题：{data.title}\n正文：{data.content}\n作者：{data.author}"
            ),
        ]
    )
    return result.AI_score


def score_novelty(data: Article, db: sqlite3.Connection) -> int:
    """
    找出最相似的 10 篇历史文章，让大模型判断新文章增加了多少信息。

    参数：
        data: 需要评分的 Article 对象。
        db: open_database() 返回的数据库连接。
            使用前需要已经创建文章表和向量表。

    返回值：
        0 到 10 的整数。完全重复为 0 分，完全新增为 10 分。
        数据库没有历史文章时返回 10。
        比较时使用新文章和历史文章的标题、完整正文。

    数据库连接由调用者关闭。
    """
    similar_articles = find_similar_articles(data, db, limit=10)
    if not similar_articles:
        return 10

    # 整理命中文章的标题与完整正文，一起交给模型比较。
    reference_text = "\n\n".join(
        f"标题：{a.title}\n正文：{a.content}" for a in similar_articles
    )
    structured_model = model.with_structured_output(
        AIScoreFormat, method="function_calling"
    )
    result = structured_model.invoke(
        [
            SystemMessage(
                content=(
                    "比较新文章和历史文章，评估新文章提供了多少新增信息。"
                    "完全重复为0分，完全新增为10分。"
                    "返回0到10的整数。"
                )
            ),
            HumanMessage(
                content=(
                    f"新文章：\n{data.title}\n{data.content}\n\n"
                    f"历史文章：\n{reference_text}"
                )
            ),
        ]
    )
    return result.AI_score


def router(data: Article, db: sqlite3.Connection) -> bool:
    """
    根据质量评分和新增信息评分，判断文章是否达到保存要求。

    参数：
        data: 需要判断的 Article 对象。
        db: open_database() 返回的数据库连接。
            使用前需要已经创建文章表和向量表。

    返回值：
        两项评分相加达到 12 分时返回 True，否则返回 False。
        返回 True 后，由调用者决定是否调用 save_article() 保存文章。

    数据库连接由调用者关闭。
    """
    return score_quality(data) + score_novelty(data, db) >= 12
