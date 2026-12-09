from base64 import b64encode
from html import escape
from io import BytesIO

import pypdfium2
from markdown_it import MarkdownIt
from PIL import Image
from PIL.Image import Image as ImageType
from pydantic import BaseModel, Field
from weasyprint import HTML

from .utils import Article
from .utils.layout import solve


# 每个格子的边长为 42 毫米，在 300 DPI 下约为 496 像素。
PX_PER_GRID = 496


class NewspaperGridLayout(BaseModel):
    """
    保存报纸每个格子可以容纳的字数。

    创建对象时可以通过 W 指定字数，省略时使用 100。
    创建后通过 words_per_cell 读取这个数值。
    每页固定为 6 行、5 列，共 30 个格子。
    """

    words_per_cell: int = Field(
        default=100,
        alias="W",
        description="每个报纸有 6×5 个格子，每个格子可放下 W 个字",
    )


class SingleNewsLayout:
    """保存一篇文章，以及这篇文章按照页码顺序占用的区域尺寸。"""

    def __init__(self, data: Article, size: list[tuple[int, int]]):
        """
        保存生成单篇文章排版所需的内容和尺寸。

        参数：
            data: 包含标题、正文和可选 PIL 图片列表的文章。
            size: 按照页码从前到后排列的区域尺寸列表。
                每项为 (宽度, 高度)，单位为像素。
                同一篇文章占用a个区域时，列表包含a个元组。

        返回值：
            无返回值。文章内容和区域尺寸保存在当前对象中。
        """
        self.title = data.title
        self.content = data.content
        self.image = data.image
        self.size = size

    def produce_html(self):
        """
        保留 HTML 输出方法，当前暂未实现。

        参数：
            无额外参数。

        返回值：
            当前返回 None。
        """
        pass

    def produce_image(self) -> list[ImageType]:
        """
        按照指定区域的尺寸，将一篇文章连续排版并生成 PIL 图片。
        正文按照 Markdown 格式排版。
        标题仅出现在第一个区域。

        参数：
            无。

        返回值：
            一组图片。
        """
        images = []
        
        return images


def generate_newspaper_layout(
    newspaperGridLayout: NewspaperGridLayout, data_lengths: list[int]
) -> tuple[dict]:
    """
    按照文章顺序和加权长度，计算每页报纸的矩形区域分配。

    参数：
        newspaperGridLayout: 每个格子可以容纳多少字的设置。
        data_lengths: 按照文章顺序排列的加权长度，文章序号从 1 开始。

    返回值：
        直接返回 utils.layout.solve() 的结果。每项代表一页，
        其中 records 的每项为 (文章序号, 格子坐标, 放入字数, 是否转页)。
        格子坐标为 (起始行, 起始列, 结束行, 结束列)，从 1 开始，包含边界。
        文章序号为 0 表示空白区域。没有文章时返回空列表。
        使用 edge="blank"，在利用率相同时优先让第一页左下角留白。
    """
    return solve(newspaperGridLayout.words_per_cell, data_lengths, edge="blank")


def get_article_layout_sizes(article_id: int, solution: tuple[dict]):
    """
    找出一篇文章在整份报纸中占用的区域，并计算各个区域的像素尺寸。

    参数：
        article_id: 要查找的文章序号，从 1 开始。
        solution: generate_newspaper_layout() 返回的结果，
            按照页码顺序保存每页的 records。

    返回值：
        按照页码从前到后排列的尺寸列表，每项为 (宽度, 高度)，单位为格子。
        没有找到这篇文章时返回空列表。
    """
    size = []
    for page in solution:
        for aid, (r1, c1, r2, c2), _, _ in page["records"]:
            if aid == article_id:
                size.append(
                    #((c2 - c1 + 1) * PX_PER_GRID, (r2 - r1 + 1) * PX_PER_GRID)
                    (c2 - c1 + 1, r2 - r1 + 1)
                )
    return size


def create_article_layout(
    content: Article, output_size: list[tuple[int, int]]
) -> SingleNewsLayout:
    """
    使用一篇文章和指定区域的尺寸，创建单篇文章的排版对象。

    参数：
        content: 包含标题、正文和可选图片列表的 Article 对象。
        output_size: 按照页码顺序排列的 (宽度, 高度) 列表，单位为像素。

    返回值：
        保存文章内容与区域尺寸的 SingleNewsLayout 对象。
        调用其 produce_image() 方法生成图片。
    """
    return SingleNewsLayout(content, output_size)


def publish(datus: list[Article], newspaperGridLayout: NewspaperGridLayout):
    """
    为一组文章分配报纸中的区域，返回各篇文章的排版对象。

    参数：
        datus: 按照排版顺序排列的 Article 对象列表。
        newspaperGridLayout: 每个格子可以容纳多少字的设置。

    返回值：
        与输入文章顺序一致的 SingleNewsLayout 对象列表。
        每个对象记录对应文章的内容和按照页码顺序排列的区域尺寸。
        输入为空列表时返回空列表。调用者通过 produce_image() 生成图片。

    文章的加权长度为正文长度加上标题长度的 20 倍，再加上每张图片
    占用的 4 个格子所能容纳的字数。image 为 None 时按零张图片计算。
    """
    data_lengths = [
        len(d.content)
        + 20 * len(d.title)
        + newspaperGridLayout.words_per_cell * 4 * len(d.image or [])
        for d in datus
    ]
    layout_solution = generate_newspaper_layout(
        newspaperGridLayout, data_lengths=data_lengths
    )

    single_news_layouts = []
    for i, each_data in enumerate(datus):
        size = get_article_layout_sizes(article_id=i + 1, solution=layout_solution)
        single_news_layouts.append(SingleNewsLayout(each_data, size))
    return single_news_layouts
