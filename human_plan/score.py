from typing import Literal, TypedDict
from datetime import datetime

from pydantic import BaseModel, Field
from langchain_core import SystemMessage, HumanMessage
from utils import model
from article import Article


class AIScoreFormat(BaseModel):
    """
    AI文章评分(类型)
    """
    AI_score: int = Field(description="AI评分", le=10, ge=0)

def AI打分1(data: Article) -> int:
    """
    给文章进行初步的AI评分，返回评分值，请你注意判断文章的完整度、内容质量、
    作者的专业性等因素，评分范围为
    0~10分
    """
    article = f"标题: {data.title}\n内容: {data.content}\n作者: {data.author}"
    structured_model = model.with_structured_output(
        AIScoreFormat,
        method="function_calling",
    )
    res = structured_model.invoke(
        [SystemMessage(content="你是一个数据处理专家，负责给文章进行评分"),
         HumanMessage(content=article)])
    return res.AI_score

def 相似度打分(data: Article, db: sqlite3.Connection) -> int:
    """
    找出与新文章最相似的 10 篇历史文章，
    让大模型判断新文章提供了多少新增信息。

    参数：
        data: 需要评分的文章。
        数据库: 已经打开的 SQLite 数据库连接。

    返回值：
        0 到 10 的整数。
        分数越高，说明文章提供的新增信息越多。
        如果没有历史文章，则返回 10。
    """
    # 找出最相似的历史文章
    历史文章 = 检索相似文章(data, db, limit=10)

    if not 历史文章:
        return 10

    # 整理文章内容，供大模型比较
    参考内容 = "\n\n".join(
        f"标题：{a.title}\n正文：{a.content}"
        for a in 历史文章
    )

    # 让大模型评估新文章包含多少新增信息
    result = model.with_structured_output(
        AIScoreFormat,
        method="function_calling"
    ).invoke([
        SystemMessage(content=(
            "比较新文章和历史文章，评估新文章提供了多少新增信息。"
            "完全重复为0分，完全新增为10分。"
            "返回0到10的整数。"
        )),
        HumanMessage(content=(
            f"新文章：\n{data.title}\n{data.content}\n\n"
            f"历史文章：\n{参考内容}"
        ))
    ])

    return result.AI_score

def router(data: Article, 数据库: xxx) -> bool:
    """
    能不能进数据库 能返回True 不能返回False
    """
    route = AI打分1(data) + 相似度打分(data, 数据库)
    return route >= 12  # 评分大于等于12分的文章可以进入数据库