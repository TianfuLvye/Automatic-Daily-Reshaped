from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from PIL.Image import Image as ImageType

from implementation.publish import (
    PX_PER_GRID,
    NewspaperGridLayout,
    compose_pages,
    create_article_layout,
    publish,
)
from implementation.utils import Article


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "tests/output_publish/articles"


@pytest.fixture(scope="module")
def publication_material():
    """
    读取用户提供的三篇文章全文和 tests/test_imgs 中的十张真实图片。

    参数：
        无参数。

    返回值：
        向测试提供 (文章字典, 图片路径列表, PIL 图片列表)。文章字典使用
        text1、text2、text3 作为键；每篇文章首行中「标题：」之后的内容
        用作标题，其余文字完整用作正文。文章来源及时间取自对应本地文件。
        图片按照文件名排列，路径列表和图片列表的位置相互对应。
        测试结束后关闭图片，文件读取失败时直接报告异常。
    """
    articles = {}
    for name in ("text1", "text2", "text3"):
        path = ROOT / f"tests/test_articles/{name}.txt"
        title, separator, content = path.read_text(encoding="utf-8").partition("\n")
        assert separator and title.startswith("标题："), f"文章缺少标题行：{path}"
        articles[name] = Article(
            title=title.removeprefix("标题："),
            content=content,
            url=path.as_uri(),
            author="",
            published_time=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
            article_type="其他",
        )

    image_directory = ROOT / "tests/test_imgs"
    paths = sorted([*image_directory.glob("*.png"), *image_directory.glob("*.jpg")])
    assert len(paths) >= 10, "测试需要 tests/test_imgs 中已有的十张图片"
    images = []
    try:
        for path in paths:
            with Image.open(path) as source:
                images.append(source.copy())
        yield articles, paths, images
    finally:
        for image in images:
            image.close()


@pytest.mark.parametrize(
    ("case", "article_name", "image_indices", "sizes", "body_size", "title_size"),
    [
        pytest.param(
            "01-industry-text", "text1", (), [(5, 6)], 32, 52,
            id="01-industry-text",
        ),
        pytest.param(
            "02-industry-narrow", "text1", (), [(2, 6)] * 4, 32, 52,
            id="02-industry-narrow",
        ),
        pytest.param(
            "03-industry-wide", "text1", (), [(5, 2)] * 5, 32, 52,
            id="03-industry-wide",
        ),
        pytest.param(
            "04-industry-photo", "text1", (0,), [(5, 6)], 32, 52,
            id="04-industry-photo",
        ),
        pytest.param(
            "05-industry-illustration", "text1", (1,), [(5, 6)], 32, 52,
            id="05-industry-illustration",
        ),
        pytest.param(
            "06-industry-map", "text1", (2,), [(5, 6)], 32, 52,
            id="06-industry-map",
        ),
        pytest.param(
            "07-industry-two-images", "text1", (3, 4), [(5, 6)], 32, 52,
            id="07-industry-two-images",
        ),
        pytest.param(
            "08-industry-three-images", "text1", (5, 6, 7),
            [(2, 3), (3, 4), (5, 6)], 32, 52,
            id="08-industry-three-images",
        ),
        pytest.param(
            "09-ai-small-font", "text2", (), [(5, 6)], 24, 40,
            id="09-ai-small-font",
        ),
        pytest.param(
            "10-ai-large-font", "text2", (), [(5, 6)] * 2, 40, 66,
            id="10-ai-large-font",
        ),
        pytest.param(
            "11-ai-single-column", "text2", (), [(1, 6)] * 8, 32, 52,
            id="11-ai-single-column",
        ),
        pytest.param(
            "12-ai-screenshot", "text2", (8,), [(5, 6)], 32, 52,
            id="12-ai-screenshot",
        ),
        pytest.param(
            "13-ai-two-images", "text2", (9, 0), [(5, 6)] * 2, 32, 52,
            id="13-ai-two-images",
        ),
        pytest.param(
            "14-ai-four-images", "text2", (1, 2, 3, 4),
            [(3, 3), (5, 6), (5, 6)], 32, 52,
            id="14-ai-four-images",
        ),
        pytest.param(
            "15-education-text", "text3", (), [(5, 6)] * 5, 32, 52,
            id="15-education-text",
        ),
        pytest.param(
            "16-education-narrow", "text3", (), [(2, 6)] * 12, 32, 52,
            id="16-education-narrow",
        ),
        pytest.param(
            "17-education-wide", "text3", (), [(5, 3)] * 10, 32, 52,
            id="17-education-wide",
        ),
        pytest.param(
            "18-education-small-font", "text3", (2, 9), [(5, 6)] * 6, 24, 40,
            id="18-education-small-font",
        ),
        pytest.param(
            "19-education-six-images", "text3", (0, 2, 4, 6, 8, 9),
            [(3, 4), (4, 5), (5, 6), (5, 6), (5, 6), (5, 6)], 32, 52,
            id="19-education-six-images",
        ),
        pytest.param(
            "20-education-ten-images", "text3", tuple(range(10)),
            [(5, 6)] * 8, 40, 66,
            id="20-education-ten-images",
        ),
    ],
)
def test_produce_image_article_variants(
    publication_material, case, article_name, image_indices, sizes, body_size, title_size
):
    """
    使用指定文章全文、真实图片和区域尺寸生成排版图片，检查后保存 PNG。

    参数：
        publication_material: fixture 提供的文章字典、图片路径及 PIL 图片列表。
        case: 当前测试场景名称，同时用作输出目录名称。
        article_name: 要排版的文章，取值为 text1、text2 或 text3。
        image_indices: 要使用的图片在素材列表中的位置，从 0 开始，顺序即排版顺序。
        sizes: 可用区域的 (宽度, 高度) 列表，单位为格子，按阅读顺序排列。
        body_size: 正文字号，单位为像素。
        title_size: 标题字号，单位为像素。

    返回值：
        无返回值。检查全部文字和图片按顺序进入连续区域，输出数量、顺序及
        像素尺寸与实际使用的区域一致，输出包含可见内容，输入图片保持原样。
        文章提前排完时，允许末尾的备用区域保持未使用。
        将每个实际区域保存为 tests/output_publish/articles/<场景>/region-<序号>.png，
        写入 300 DPI 并重新读取，检查 PNG 格式、DPI、尺寸和全部像素内容。
        终端输出文章来源、图片来源、字号及各个区域的文字行范围和文件路径。
        再次运行时覆盖同名图片，任何检查失败时由 pytest 报告失败。
    """
    articles, paths, source_images = publication_material
    selected_images = [source_images[index] for index in image_indices]
    selected_paths = [paths[index] for index in image_indices]
    original_pixels = [image.tobytes() for image in selected_images]
    article = articles[article_name].model_copy(
        update={
            "image": selected_images,
            "image_url": [path.as_uri() for path in selected_paths],
        }
    )
    settings = NewspaperGridLayout(
        W=100,
        font_path="/System/Library/Fonts/Hiragino Sans GB.ttc",
        body_font_size=body_size,
        title_font_size=title_size,
    )
    layout = create_article_layout(article, sizes, settings)
    images = layout.produce_image()
    assert isinstance(images, list)
    assert 1 <= len(images) <= len(sizes)
    assert len(images) == len(layout.plans) == len(layout.size)
    assert layout.size == sizes[:len(images)]
    assert layout.title == article.title
    assert layout.content == article.content
    assert layout.image is selected_images

    # 检查全部正文行和图片依次进入区域，以及相邻区域之间的内容位置连续。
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
        range(len(selected_images))
    )

    directory = OUTPUT / case
    directory.mkdir(parents=True, exist_ok=True)
    print(f"\n测试场景：{case}；文章：{article.title}")
    print(f"文章来源：tests/test_articles/{article_name}.txt；正文：{len(article.content)} 字")
    print(f"正文字号：{body_size}；标题字号：{title_size}；实际区域：{layout.size}")
    for path, image in zip(selected_paths, selected_images):
        print(f"输入图片：{path.relative_to(ROOT)}；像素尺寸：{image.size}")

    for index, (image, plan) in enumerate(zip(images, layout.plans), start=1):
        try:
            assert isinstance(image, ImageType)
            assert image.mode == "RGB"
            assert image.size == (plan.width * PX_PER_GRID, plan.height * PX_PER_GRID)
            assert image.convert("L").getextrema()[0] < 255
            path = directory / f"region-{index}.png"
            image.save(path, format="PNG", dpi=(300, 300))
            with Image.open(path) as saved:
                saved.load()
                assert saved.format == "PNG"
                assert saved.size == image.size
                assert saved.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                assert ImageChops.difference(image, saved).getbbox() is None
            print(
                f"输出图片：{path.relative_to(ROOT)}；像素尺寸：{image.size}；"
                f"正文行范围：[{plan.start.text_offset}, {plan.end.text_offset})；"
                f"图片范围：[{plan.start.image_offset}, {plan.end.image_offset})"
            )
        finally:
            image.close()
    assert [image.tobytes() for image in selected_images] == original_pixels


@pytest.mark.parametrize("beam_width", [64, 128, 256], ids=lambda width: f"beam-{width}")
def test_compose_pages_saves_png(publication_material, beam_width):
    """
    将三篇完整文章及六张现有图片排入同一份报纸，保存拼接后的全部页面。

    参数：
        publication_material: fixture 提供的三篇文章、图片路径和 PIL 图片列表。
            按 text1、text2、text3 的顺序排版，每篇使用列表中连续的两张图片。
        beam_width: 排版搜索宽度，分别使用 64、128、256。

    返回值：
        无返回值。实际调用 publish() 分配区域，再调用 compose_pages()
        生成完整页面，保存到 tests/output_publish/compose/beam-<宽度>/page-<页码>.png。
        检查全部正文和图片进入排版、同页区域互不重叠、至少一页包含多篇文章，
        并将整页中每个区域的像素与对应文章单独生成的图片逐一比较。
        检查页面为 2480×3508 像素，保存的 PNG 包含 300 DPI，重新读取后
        像素内容完整保留。终端打印文章位置及输出路径，再次运行覆盖同名图片。
    """
    articles, paths, source_images = publication_material
    inputs = []
    for index, name in enumerate(("text1", "text2", "text3")):
        start = index * 2
        inputs.append(articles[name].model_copy(update={
            "image": source_images[start:start + 2],
            "image_url": [path.as_uri() for path in paths[start:start + 2]],
        }))

    settings = NewspaperGridLayout(
        W=100,
        font_path="/System/Library/Fonts/Hiragino Sans GB.ttc",
        body_font_size=32,
        title_font_size=52,
        beam_width=beam_width,
    )
    print(f"开始排版三篇完整文章，每篇附带两张图片；beam_width={beam_width}。", flush=True)
    layouts = publish(inputs, settings)
    pages = compose_pages(layouts)
    try:
        assert len(layouts) == len(inputs)
        assert len(pages) == max(
            page_index for layout in layouts for page_index, _ in layout.locations
        ) + 1
        occupied = [set() for _ in pages]
        page_articles = [set() for _ in pages]
        top = (3508 - 6 * PX_PER_GRID) // 2

        # 使用文章单独生成的区域图片核对整页中的对应区域，检查拼接位置和内容。
        for article_index, (article, layout) in enumerate(zip(inputs, layouts), start=1):
            assert layout.title == article.title
            assert layout.content == article.content
            assert len(layout.locations) == len(layout.plans) == len(layout.size)
            assert layout.prepared.done(layout.plans[-1].end)
            assert [line for plan in layout.plans for line, _, _ in plan.text] == list(
                range(len(layout.prepared.lines))
            )
            assert [index for plan in layout.plans for index, *_ in plan.images] == [0, 1]
            print(f"文章 {article_index}：{article.title}；区域：{layout.size}")
            regions = layout.produce_image()
            try:
                assert len(regions) == len(layout.locations)
                for (page_index, (r1, c1, r2, c2)), region in zip(layout.locations, regions):
                    assert 1 <= r1 <= r2 <= 6
                    assert 1 <= c1 <= c2 <= 5
                    cells = {
                        (row, column)
                        for row in range(r1, r2 + 1)
                        for column in range(c1, c2 + 1)
                    }
                    assert occupied[page_index].isdisjoint(cells)
                    occupied[page_index].update(cells)
                    page_articles[page_index].add(article_index)
                    left = (c1 - 1) * PX_PER_GRID
                    upper = top + (r1 - 1) * PX_PER_GRID
                    assert region.size == (
                        (c2 - c1 + 1) * PX_PER_GRID,
                        (r2 - r1 + 1) * PX_PER_GRID,
                    )
                    with pages[page_index].crop((
                        left, upper, left + region.width, upper + region.height
                    )) as actual:
                        assert ImageChops.difference(actual, region).getbbox() is None
                    print(
                        f"  第 {page_index + 1} 页；格子范围："
                        f"({r1}, {c1}) 至 ({r2}, {c2})；像素尺寸：{region.size}"
                    )
            finally:
                for region in regions:
                    region.close()

        assert any(len(article_indices) >= 2 for article_indices in page_articles)
        directory = ROOT / f"tests/output_publish/compose/beam-{beam_width}"
        directory.mkdir(parents=True, exist_ok=True)
        for page_number, page in enumerate(pages, start=1):
            assert isinstance(page, ImageType)
            assert page.mode == "RGB"
            assert page.size == (2480, 3508)
            assert page.convert("L").getextrema()[0] < 255
            path = directory / f"page-{page_number}.png"
            page.save(path, format="PNG", dpi=(300, 300))
            with Image.open(path) as saved:
                saved.load()
                assert saved.format == "PNG"
                assert saved.size == page.size
                assert saved.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                assert ImageChops.difference(saved, page).getbbox() is None
            print(
                f"完整页面：{path.relative_to(ROOT)}；像素尺寸：{page.size}；"
                f"文章序号：{sorted(page_articles[page_number - 1])}"
            )
    finally:
        for page in pages:
            page.close()
