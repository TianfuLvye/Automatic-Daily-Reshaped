# 需要这几个库： pip install markdown-it-py 将 Markdown 文本转换成 HTML
# weasyprint 控制图片位置、文字环绕、字体、页面尺寸、边距和分页
# pypdf 将多个 PDF 合并、创建空白页面、缩放和移动页面内容
# pillow 图片读取、旋转、裁剪、缩放、格式转换和保存


from typing import List, Optional, TypedDict
from typing_extensions import Literal
from datetime import datetime

from pydantic import BaseModel, Field
from langchain_core import SystemMessage, HumanMessage
import layout
from random import randint

# PX_PER_GRID = 每个格子边长(42 mm)对应的像素数
PX_PER_GRID = 496 
"""
DPI	计算                42 × DPI ÷ 25.4	        PX_PER_GRID
96（屏幕 / CSS px）	        158.74	                159
150	                       248.03	               248
300（印刷）	                496.06	                496
"""

class NewspaperGridLayout(BaseModel):
    """
    报纸的格子排布（格子容纳多少字）
    """
    words_per_cell: int = Field(
        default=100,
        alias="W",
        description="每个报纸有 6×5 个格子，每个格子可放下 W 个字",
    )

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
    raw_image: Optional[list[str]] = Field(description="文章的图片链接", default=None)
    image: Optional[list[ImageType]] = Field(description="文章的图片", default=None)
    
class SingleNewsLayout:
    """
    对每一篇文章的排版 的类型
    """
    def __init__(self, data: DataFormat, size: list[tuple[int, int]]):
        """
        初始化排版类型

        Args:
            data (DataFormat): 一个DataFormat对象，里面包含文章、标题以及（可选）图片
            size (list[tuple[int, int]]): 对于每一个元组：(宽, 高) 单位为px；list里面有几项说明生成几个排版
        """
        self.title = data.title
        self.content = data.content
        self.image = data.image
        self.size = size
        
    def produce_html(self):
        """根据给定的长宽，填入内容，生成HTML"""
        pass
        # 1. 
        return HTMLTypeObject
    
    def produce_image(self):
        """根据给定的长宽，填入内容，生成图片"""
        pass
        return ImageTypeObject
    
        

def 根据所有文章长度生成报纸排版(newspaperGridLayout: NewspaperGridLayout, data_lengths: list[int]) -> tuple[dict]:
    """
    根据所有文章长度生成报纸排版
    该函数实现来自如下题目(是的，我出的)：
    文章排版(II)

    你需要帮一家报社完成一次新闻排版任务。使用固定大小的版面：每个版面都是一个 6 行 5 列的方格，共 30 个格子；每个格子可以放下 W 个字。

    对于每一个版面，你可以把这个 6×5 大方格切分成若干个新闻空位。切分必须满足：
    每个新闻空位必须是一个矩形区域；矩形由完整的格子组成；所有矩形新闻空位互不重叠；所有矩形新闻空位的并集恰好覆盖整个 6×5 版面；不允许出现 L 形、凹形等非矩形空位。
    一个矩形新闻空位的容量为：容量 = 该矩形包含的格子数 × W。
    现在有 n 篇文章需要排版，每篇文章的字数会按固定顺序给出。文章按照输入顺序依次排版。
    你需要对每个版面给出一种合法的矩形切分方案，然后按文章输入顺序把文章放入这些新闻空位中。填充的字数不能超过新闻空位的容量。
    如果当前文章太长，当前新闻空位放不下，则先把这个新闻空位填满，剩余字数转到下一个新闻空位继续放；如果当前文章能在当前新闻空位中放完，则当前新闻空位中剩余的空间不能再放下一篇文章，只能浪费。
    所谓「下一个新闻空位」，是指该新闻空位之后，下一页的任意新闻空位（注意，只能转到下一页的任意新闻空位）。
    （例：当前第三页有一个新闻需要放到「下一个新闻空位」，那么它可以放到第四页的任意一个新闻空位中，但是不能放到第3,5,6……页的新闻空位中。）
    你的答案应该具有最大的版面利用率，也就是：
    ∑(所有新闻空位容量 - 放入该空位的字数)最小。没有放任何文章的新闻空位也会计入这个求和，其「放入该空位的字数」为 0。
    
    全文见layout.py
    
    返回值格式：
    tuple[dict]                 # 第 k 个元素 = 第 k 页（n == 0 时返回 []，不是 tuple）
      └── {'score': int,        # 本页「左下角格子 (6,1) 所在空位」的浪费（字数）
           'records': [         # 本页所有空位，按输出顺序排列
               (aid, (r1, c1, r2, c2), x, transfer),
               ...
           ]}
    字段	             含义
    aid	                文章序号，从 1 开始；0 表示这个空位没放文章（空白空位）
    (r1, c1, r2, c2)	矩形左上角、右下角，坐标 1 起始、闭区间，1≤r≤6、1≤c≤5
    x	                这个空位里放了多少字
    transfer	        True = 这个空位被写满、文章没写完，剩余部分转到下一页
    """
    # 计算加权的文章长度
    # 随机数后面可以改一下

    ans = layout.solve(newspaperGridLayout.W, data_lengths, edge="blank")
    return ans
    
def 选出特定文章的排版方式(article_id: int, solution: tuple[dict]):
    """
    根据「根据所有文章长度生成报纸排版」的这个函数的返回值，和需要的文章的序号，找到这篇文章所需要的排版方式
    返回值：list[tuple[int, int]]
    对于每一个元组：(宽, 高) 单位为px；list里面有几项说明生成几个排版
    """
    size = []
    # 找到article_id=aid的每一项
    # 通过r1, c1, r2, c2计算出这个空位的大小，并且转换为px
    # 大小写入返回值 size 里面
    return size
    
    
def 从图片与文字生成排版(content: DataFormat, output_size: list[tuple[int, int]]) -> SingleNewsLayout:
    """
    根据图片和文字生成排版
    """
    return SingleNewsLayout(content, output_size)

def publish(datus: list[DataFormat], newspaperGridLayout: NewspaperGridLayout):
    """
    生成报纸
    """
    data_lengths = [len(d.content)+20*len(d.title)+newspaperGridLayout.W*randint(1,3)*len(d.image) for d in datus]
    layout_solution = 根据所有文章长度生成报纸排版(newspaperGridLayout, data_lengths=data_lengths)
    
    single_news_layouts = []
    for i, each_data in enumerate(datus):
        size = 选出特定文章的排版方式(article_id=i+1, solution=layout_solution)
        single_news_layout = SingleNewsLayout(each_data, size)
        single_news_layouts.append(single_news_layout)
    # 后面再produce_xxx，然后组合一下完事了，这里先不组合，输出看下效果
    return single_news_layouts