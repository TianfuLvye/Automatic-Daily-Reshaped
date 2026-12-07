# 整体步骤：
# -> collect收集
# -> score打分
# -> SL(save & load)保存到数据库与加载
# -> publish刊出

# 从互联网上爬取内容

from typing import Literal, Optional, TypedDict
from datetime import datetime

from pydantic import BaseModel, Field
from langchain_core import SystemMessage, HumanMessage
from article import Article
    
class AIScoreFormat(BaseModel):
    """
    AI文章评分(类型)
    """
    AI_score: int = Field(description="AI评分", le=10, ge=0)

# 假设同级文件夹webtools里面已经实现了rsshub爬取知乎、小红书等平台的内容
from webtools import zhihu, xhs, weibo, bilibili, x
# 假设同级文件夹utils里面已经实现了model
from utils import model



def 处理源数据(raw_data: str) -> Article:
    """
    处理webtools里面传来的源数据，返回结构化数据
    """
    structured_model = model.with_structured_output(
        Article,
        method="function_calling",
    )
    res = structured_model.invoke(
        [SystemMessage(content="你是一个数据处理专家，负责将原始数据处理成结构化数据"),
         HumanMessage(content=raw_data)])
    return res


