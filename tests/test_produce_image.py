from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from PIL.Image import Image as ImageType

from implementation.publish import (
    PX_PER_GRID,
    NewspaperGridLayout,
    SingleNewsLayout,
    create_article_layout,
)
from implementation.utils import Article


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "tests/output_publish"


@pytest.fixture(scope="module")
def article_with_images():
    """
    读取项目工作规则全文和项目中已有的两张图片，提供真实排版素材。

    参数：
        无参数。

    返回值：
        向测试提供 Article 对象，正文为 AGENTS.md 全文，图片按照文件名
        顺序取自 tests/test_imgs，来源链接为对应文件的本地地址。
        测试结束后关闭读取的图片；读取失败时直接报告异常。
    """
    document = ROOT / "AGENTS.md"
    image_directory = ROOT / "tests/test_imgs"
    paths = sorted([*image_directory.glob("*.png"), *image_directory.glob("*.jpg")])[:2]
    assert len(paths) == 2, "tests/test_imgs 中需要至少两张现有图片"
    images = []
    try:
        for path in paths:
            with Image.open(path) as source:
                images.append(source.copy())
        yield Article(
            title="项目工作规则",
            content=document.read_text(encoding="utf-8"),
            url=document.as_uri(),
            author="",
            published_time=datetime.fromtimestamp(document.stat().st_mtime, timezone.utc),
            article_type="其他",
            image=images,
            image_url=[path.as_uri() for path in paths],
        )
    finally:
        for image in images:
            image.close()


@pytest.mark.parametrize(
    ("case", "with_images", "sizes"),
    [
        pytest.param("text", False, [(5, 6)], id="text"),
        pytest.param("mixed", True, [(5, 6)], id="mixed"),
        pytest.param("continuation", True, [(1, 1), (2, 2), (5, 6)], id="continuation"),
    ],
)
def test_produce_image_saves_png(article_with_images, case, with_images, sizes):
    """
    实际渲染纯文字、图文混排或跨区域文章，并保存全部区域图片。

    参数：
        article_with_images: 包含项目工作规则全文及两张现有图片的文章。
        case: 本次场景的名称，用于命名输出目录。
        with_images: 是否将文章附带的两张图片交给排版程序。
        sizes: 按阅读顺序排列的区域尺寸，每项为 (宽度, 高度)，单位为格子。

    返回值：
        无返回值。检查输出数量、区域顺序、像素尺寸、非空白内容和输入图片
        的完整性，检查排版完整使用正文和图片，跨区域时检查内容连续。
        将图片保存到 tests/output_publish/<场景>/region-<序号>.png，
        保存时写入 300 DPI，并重新读取 PNG，检查尺寸、DPI 和像素内容。
        再次运行时覆盖同名图片，任意检查失败时由 pytest 报告失败。
    """
    article = article_with_images
    if not with_images:
        article = article.model_copy(update={"image": None, "image_url": None})
    originals = [image.tobytes() for image in (article.image or [])]
    settings = NewspaperGridLayout(
        W=100,
        font_path="/System/Library/Fonts/Hiragino Sans GB.ttc",
        body_font_size=32,
        title_font_size=52,
    )
    layout = create_article_layout(article, sizes, settings)
    images = layout.produce_image()
    assert isinstance(images, list)
    assert len(images) == len(sizes)
    assert layout.size == sizes

    # 检查连续区域之间的文字和图片位置，确保全部素材按顺序进入排版。
    assert layout.plans[0].start.text_offset == 0
    assert layout.plans[0].start.image_offset == 0
    assert layout.plans[0].start.title_pending is True
    for previous, following in zip(layout.plans, layout.plans[1:]):
        assert previous.end == following.start
        assert following.start.title_pending is False
    assert layout.prepared.done(layout.plans[-1].end)
    assert [line for plan in layout.plans for line, _, _ in plan.text] == list(
        range(len(layout.prepared.lines))
    )
    assert [index for plan in layout.plans for index, *_ in plan.images] == list(
        range(len(article.image or []))
    )

    directory = OUTPUT / case
    directory.mkdir(parents=True, exist_ok=True)
    print(f"测试场景：{case}；正文：{len(article.content)} 字；图片：{len(originals)} 张")
    for index, (image, (width, height)) in enumerate(zip(images, sizes), start=1):
        try:
            assert isinstance(image, ImageType)
            assert image.size == (width * PX_PER_GRID, height * PX_PER_GRID)
            assert image.mode == "RGB"
            assert image.convert("L").getextrema()[0] < 255
            path = directory / f"region-{index}.png"
            image.save(path, format="PNG", dpi=(300, 300))
            with Image.open(path) as saved:
                saved.load()
                assert saved.format == "PNG"
                assert saved.size == image.size
                assert saved.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                assert ImageChops.difference(image, saved).getbbox() is None
            print(f"输出图片：{path.relative_to(ROOT)}；像素尺寸：{image.size}")
        finally:
            image.close()
    assert [image.tobytes() for image in (article.image or [])] == originals


def test_produce_image_requires_prepared_layout(article_with_images):
    """
    检查直接创建且尚未准备排版的对象在生成图片时报告异常。

    参数：
        article_with_images: fixture 提供的真实文章，用作构造对象的输入。

    返回值：
        无返回值。要求 produce_image 抛出 ValueError，提示先调用 publish()
        或 create_article_layout()；没有抛出异常或提示不符时测试失败。
    """
    layout = SingleNewsLayout(article_with_images, [(5, 6)])
    with pytest.raises(ValueError, match=r"Use publish\(\) or create_article_layout\(\) first\."):
        layout.produce_image()
