# 需要这几个库： pip install markdown-it-py 将 Markdown 文本转换成 HTML
# weasyprint 控制图片位置、文字环绕、字体、页面尺寸、边距和分页
# pypdf 将多个 PDF 合并、创建空白页面、缩放和移动页面内容
# pillow 图片读取、旋转、裁剪、缩放、格式转换和保存


from typing import List, Optional, TypedDict
from typing_extensions import Literal
from datetime import datetime

from pydantic import BaseModel, Field
from langchain_core import SystemMessage, HumanMessage
from layout import

class StoryFormat(BaseModel):
    """
    报纸模板中的文章占位
    """
    id: str = Field(description="文章ID")
    column_start: int = Field(description="文章起始列")
    column_span: int = Field(description="文章宽度，以列记")
    top: float = Field(description="文章上边距")
    bottom: float = Field(description="文章下边距")
    role: Literal['lead', 'secondary', 'normal', 'brief'] = Field(description="文章占整版的大小，主、副、普通、简讯")
    image_style: Optional[Literal['none', 'small', 'medium', 'large']] = Field(description="文章图片样式，无、小、中、大", default='none')
    image_position: Optional[Literal['none', 'left', 'right', 'top', 'middle']] = Field(description="文章图片位置，无、左、右、上、中间", default='none')
    headline_weight: Optional[Literal['small', 'medium', 'large', 'very_large']] = Field(description="文章标题占排版的大小，小、中、大、特大", default='medium')


class NewspaperTemplateFormat(BaseModel):
    """
    报纸模板的类型
    """
    template_id: str = Field(description="模板ID")
    page: int = Field(description="页码")
    personal_rating: int = Field(description="个人评分", le=5, ge=1)
    
    column_count: int = Field(description="列数")
    content_left: float = Field(description="左起边距")
    content_right: float = Field(description="右止边距")
    content_top: float = Field(description="上起边距")
    content_bottom: float = Field(description="下止边距")
    
    stories: list[StoryFormat] = Field(description="文章列表")
    
    def 获得文章布局(self) -> List[StoryFormat]:
        """
        根据各种边距，计算文章的布局
        """
        for story in self.stories:
            story.top = (story.top - self.content_top) / (self.content_bottom - self.content_top)
            story.bottom = (story.bottom - self.content_top) / (self.content_bottom - self.content_top)
        return self.stories
    

def from_template(templates: list[NewspaperTemplateFormat], data: list[DataFormat]) -> NewspaperTemplateFormat:
    """
    模仿报纸模板生成排版
    """
    # 贪心地将文章放入模板中

    
    """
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


    输入格式

    第一行包含两个整数 W 和 n，分别表示每个格子可以放下的字数，以及文章数量。
    第二行包含 n 个整数，按顺序给出每篇文章的字数。
    其中：每个版面固定为 6×5；每个格子容量为 W；文章需要按照第二行给出的顺序排版。

    输出格式

    第一行输出一个整数 t，表示你一共使用了多少个版面。
    接下来依次输出这 t 个版面的信息。对于每个版面，输出如下内容：
    第一行，行首空两格，输出一个整数 m，表示本版面切分出的新闻空位数量。
    接下来 m 行，每行行首空四格，描述一个矩形新闻空位。第 k 行描述本版面的第 k 个新闻空位，格式为：
    id > (r1,c1) (r2,c2) x
    其中：
    id 代表当前新闻空位放的文章的序号（从 1 开始编号）；
    (r1,c1) 是该矩形空位左上角格子的坐标；
    (r2,c2) 是该矩形空位右下角格子的坐标；
    坐标从 1 开始，行坐标范围为 1～6，列坐标范围为 1～5；
    该矩形空位包含第 r1 行到第 r2 行、第 c1 列到第 c2 列的所有格子；
    x 表示放入该新闻空位的字数；
    如果该新闻空位没有放任何文章，则 x = 0。
    如果当前文章在该新闻空位中没有放完，需要转到下一个新闻空位，则在 x 后面加上转页标记：「,转第k页」
    如果当前文章在该新闻空位中已经放完，则 x 后面不加任何转页标记。
    每个版面中的 m 个矩形新闻空位必须满足：
    都在 6×5 的版面内；
    都是矩形；
    互不重叠；
    并集恰好覆盖整个 6×5 版面。

    目标
    在所有满足文章顺序、矩形切分、容量限制的合法方案中，选择使总浪费 ∑(所有新闻空位容量 - 放入该空位的字数) 最小的方案。
    如果存在多个总浪费相同的合法方案，在总浪费相同的情况下，优先使左下角格子所在空位的浪费最大.
    如果仍然存在多个方案，则随便输出一种。
    
    输入样例1
    10 3
    60 160 80
    
    输出样例1
    1
      3
        1 > (1,1) (6,1) 60
        2 > (1,2) (4,5) 160
        3 > (5,2) (6,5) 80
    
    输入样例2
    10 1
    600
    
    输出样例2
    2
      1
        1 > (1,1) (6,5) 300, 转第2页
      1
        1 > (1,1) (6,5) 300
    
    条件限制：W <= 1000, n <= 300, 文章字数 <= 50000. 运行时间限制：没有固定限制，最好在2s以内
    """

    
    
    
    
def 从图片与文字生成排版(images: list[ImageType], text: MarkdownType, title: str, output_height: int, output_width: int):
    """
    根据图片和文字生成排版
    """
    layout = LayoutType()
    layout.add(images=images, text=text, title=title)
    layout.set_output_size(output_height, output_width)
    执行排版生成……
    return layout