from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .article import Article
from .webtools import zhihu, xhs, weibo, bilibili, x
from .utils import model


class AIScoreFormat(BaseModel):
    """
    保存大模型返回的评分。

    AI_score 接收 0 到 10 的整数，超出范围时报错。
    """
    AI_score: int = Field(description="AI评分", le=10, ge=0)


def process_raw_data(raw_data: str) -> Article:
    """
    让大模型从采集到的文本中提取文章信息。

    参数：
        raw_data: 采集工具返回的原始文本。

    返回值：
        一个 Article 对象，包含模型提取的标题、正文、来源链接、
        作者、发布时间、文章类型，以及可选的图片链接和图片。
    """
    structured_model = model.with_structured_output(
        Article,
        method="function_calling",
    )
    res = structured_model.invoke(
        [
            SystemMessage(content="你是一个数据处理专家，负责将原始数据处理成结构化数据"),
            HumanMessage(content=raw_data),
        ]
    )
    return res
