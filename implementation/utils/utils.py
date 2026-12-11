import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_openai import OpenAIEmbeddings

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import List, Optional, TypedDict, TypeAlias
from typing_extensions import Literal
from datetime import datetime
from PIL.Image import Image as ImageType

load_dotenv()

model = init_chat_model(
    model="deepseek:deepseek-flash",
    temperature=0,
    extra_body={"thinking": {"type": "disabled"}},
)

embedding = OpenAIEmbeddings(
    model=os.environ["EMBEDDING_MODEL"],
    base_url=os.environ["EMBEDDING_BASE_URL"],
    api_key=os.environ["EMBEDDING_API_KEY"],
    check_embedding_ctx_length=False,
    encoding_format="float",
)

ArticleType: TypeAlias = Literal[
    "散文",
    "小说",
    "金融新闻",
    "科技新闻",
    "时政报道",
    "视频STT",
    "简讯",
    "其他",
]

class Article(BaseModel):
    """
    保存一篇文章的内容和来源信息。

    创建对象时，需要提供标题、正文、链接、作者、发布时间和文章类型。
    image_url 可以保存图片链接列表，image 可以保存 PIL 图片对象列表；
    这两个字段都可以省略，默认值为 None。
    """
    model_config = ConfigDict(arbitrary_types_allowed=True)

    title: str = Field(description="文章标题")
    content: str = Field(description="文章内容")
    url: str = Field(description="文章链接")
    author: str = Field(description="文章作者")
    published_time: datetime = Field(description="文章发布时间")
    article_type: ArticleType = Field(description="文章类型")
    image_url: Optional[list[str]] = Field(description="文章的图片链接", default=None)
    image: Optional[list[ImageType]] = Field(description="文章的图片", default=None)
    image_types: Optional[list[Literal["photo", "chart"]]] = Field(
        default=None,
        description="与 image 一一对应；photo 允许适量裁剪，chart 完整展示；省略时均为 photo",
    )

    @model_validator(mode="after")
    def validate_image_types(self):
        if self.image_types is not None and len(self.image_types) != len(self.image or []):
            raise ValueError("image_types must contain exactly one type per image.")
        return self
