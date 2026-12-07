from typing import Literal, TypedDict
from datetime import datetime

from pydantic import BaseModel, Field
from langchain_core import SystemMessage, HumanMessage
from utils import model

class DataFormat(BaseModel):
    """
    网上爬下来的数据的类型
    """
    title: str = Field(description="文章标题")
    content: str = Field(description="文章内容")
    url: str = Field(description="文章链接")
    author: str = Field(description="文章作者")
    published_time: datetime = Field(description="文章发布时间")
    article_type: Literal['散文', '小说', '金融新闻', '科技新闻', '时政报道', '视频STT', '简讯', '其他'] = Field(description="文章类型")
    
class AIScoreFormat(BaseModel):
    """
    AI文章评分(类型)
    """
    AI_score: int = Field(description="AI评分", le=10, ge=0)

def AI打分1(data: DataFormat) -> int:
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

def 相似度打分(data: DataFormat, 数据库: xxx) -> int:
    """
    传入DataFormat类型的文章和数据库，返回文章与数据库中已有文章的相似度评分
    0~10分
    """
    relative_score = 计算相似度(data, 数据库)
    return relative_score

def router(data: DataFormat, 数据库: xxx) -> bool:
    """
    能不能进数据库 能返回True 不能返回False
    """
    route = AI打分1(data) + 相似度打分(data, 数据库)
    return route >= 12  # 评分大于等于12分的文章可以进入数据库