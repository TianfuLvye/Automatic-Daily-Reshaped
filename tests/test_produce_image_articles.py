from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter

import pytest
from PIL import Image, ImageChops, ImageColor
from PIL.Image import Image as ImageType

from implementation.publish import (
    ARTICLE_SEPARATOR_COLOR,
    ARTICLE_SEPARATOR_WIDTH,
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
    读取 tests/test_articles 中的全部文章和 tests/test_imgs 中的全部图片。

    参数：
        无参数。

    返回值：
        向测试提供 (文章字典, 图片路径列表, PIL 图片列表)。文章按照文件名中的
        数字编号排列，字典使用文件名去掉扩展名后的内容作为键。
        每篇文章首行中「标题：」之后的内容
        用作标题，其余文字完整用作正文。文章来源及时间取自对应本地文件。
        图片按照文件名排列，路径列表和图片列表的位置相互对应。
        测试结束后关闭图片，文件读取失败时直接报告异常。
    """
    articles = {}
    article_paths = sorted(
        (path for path in (ROOT / "tests/test_articles").iterdir() if path.is_file()),
        key=lambda path: int(path.stem[4:]),
    )
    assert article_paths, "tests/test_articles 中需要提供文章"
    for path in article_paths:
        title, separator, content = path.read_text(encoding="utf-8").partition("\n")
        assert separator and title.startswith("标题："), f"文章缺少标题行：{path}"
        articles[path.stem] = Article(
            title=title.removeprefix("标题："),
            content=content,
            url=path.as_uri(),
            author="",
            published_time=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
            article_type="其他",
        )

    image_directory = ROOT / "tests/test_imgs"
    paths = sorted(path for path in image_directory.iterdir() if path.is_file())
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


@pytest.mark.parametrize(
    ("case", "search", "beam_width", "min_image_cells", "corner_policy", "all_material"),
    [
        pytest.param("beam-64", "beam", 64, 1, "blank", False, id="beam-64"),
        pytest.param("beam-128", "beam", 128, 1, "blank", False, id="beam-128"),
        pytest.param("beam-256", "beam", 256, 1, "blank", False, id="beam-256"),
        pytest.param("exact-1-blank", "exact", 32, 1, "blank", False, id="exact-1-blank"),
        pytest.param("exact-1-largest", "exact", 32, 1, "largest", False, id="exact-1-largest"),
        pytest.param("exact-2-largest", "exact", 32, 2, "largest", False, id="exact-2-largest"),
        pytest.param("exact-4-largest", "exact", 32, 4, "largest", False, id="exact-4-largest"),
        pytest.param(
            "all-exact-3-largest", "exact", 32, 3, "largest", True,
            id="all-exact-3-largest",
        ),
        pytest.param("all-beam-64", "beam", 64, 3, "blank", True, id="all-beam-64"),
    ],
)
def test_compose_pages_saves_png(
    publication_material, case, search, beam_width, min_image_cells, corner_policy,
    all_material,
):
    """
    将指定范围的完整文章和现有图片排入同一份报纸，保存拼接后的全部页面。

    参数：
        publication_material: fixture 提供的全部文章、图片路径和 PIL 图片列表。
        case: 搜索配置的名称，用作输出目录名称。
        search: 使用 beam 束搜索或 exact 精确搜索。
        beam_width: 束搜索保留的搜索宽度，精确搜索忽略这个参数。
        min_image_cells: 每张图片至少占用多少格，全部素材的两组测试均使用 3。
        corner_policy: blank 优先使第一页左下角留白，largest 最大化该位置的空白矩形。
        all_material: True 时使用全部文章和图片，按照文章编号顺序轮流分配图片，
            每张图片使用一次，JPG 使用 photo，其余 PNG 使用 chart。
            两组均限制裁剪损失或图片区域内部留白比例最多为 0.20，
            精确搜索的 quality_budget 设置为 None。
            False 时使用 text1、text2、text3，每篇使用按文件名排列的
            连续两张图片，共使用前六张图片。

    返回值：
        无返回值。实际调用 publish() 分配区域，再调用 compose_pages()
        生成完整页面，全部素材测试保存到
        tests/output_publish/image-types-comparison/<配置>/page-<页码>.png，
        三篇文章测试保存到 tests/output_publish/search-comparison/<配置>/page-<页码>.png。
        检查全部正文和图片进入排版、同页区域互不重叠、至少一页包含多篇文章，
        并将整页中各个区域除边缘分界线之外的全部像素与文章图片逐一比较。
        检查不同文章之间的共享边界使用规定的分界线颜色和宽度。
        检查页面为 2480×3508 像素，保存的 PNG 包含 300 DPI，重新读取后
        像素内容完整保留。检查图片达到最小格子数，精确搜索报告 optimal=True，
        并检查其目标值与实际页数、文章区域面积和第一页空白矩形一致。
        metrics.json 保存配置、素材来源、图片类型、搜索耗时、页数、
        文章区域、图片面积及按实际图片区域计算的比例损失。
        终端打印文章位置及输出路径，再次运行覆盖同名图片及数据文件。
    """
    articles, paths, source_images = publication_material
    inputs = []
    names = list(articles) if all_material else ["text1", "text2", "text3"]
    for index, name in enumerate(names):
        indices = (list(range(index, len(paths), len(names))) if all_material
                   else [index * 2, index * 2 + 1])
        inputs.append(Article.model_validate({
            **dict(articles[name]),
            "image": [source_images[position] for position in indices],
            "image_url": [paths[position].as_uri() for position in indices],
            "image_types": [
                "photo" if paths[position].suffix.lower() in (".jpg", ".jpeg") else "chart"
                for position in indices
            ],
        }))
    if all_material:
        assert len(inputs) == len(articles)
        assert sorted(url for article in inputs for url in article.image_url) == sorted(
            path.as_uri() for path in paths
        )

    settings = NewspaperGridLayout(
        W=100,
        font_path="/System/Library/Fonts/Hiragino Sans GB.ttc",
        body_font_size=32,
        title_font_size=52,
        beam_width=beam_width,
        search=search,
        min_image_cells=min_image_cells,
        max_image_crop_loss=0.20,
        corner_policy=corner_policy,
        quality_budget=None if all_material and search == "exact" else 50000,
    )
    print(
        f"开始排版 {len(inputs)} 篇完整文章，"
        f"共 {sum(len(article.image) for article in inputs)} 张图片；配置：{case}。",
        flush=True,
    )
    search_stats = {}
    started = perf_counter()
    layouts = publish(inputs, settings, search_stats=search_stats)
    publish_seconds = perf_counter() - started
    print(f"搜索完成：{case}；publish 耗时：{publish_seconds:.3f} 秒。", flush=True)
    pages = compose_pages(layouts)
    try:
        assert len(layouts) == len(inputs)
        assert len(pages) == max(
            page_index for layout in layouts for page_index, _ in layout.locations
        ) + 1
        occupied = [set() for _ in pages]
        owners = [{} for _ in pages]
        page_articles = [set() for _ in pages]
        top = (3508 - 6 * PX_PER_GRID) // 2
        separator_margin = (ARTICLE_SEPARATOR_WIDTH + 1) // 2
        article_details = []

        # 核对区域内部的全部像素，区域边缘的分界线在下方单独检查。
        for article_index, (article, layout) in enumerate(zip(inputs, layouts), start=1):
            assert layout.title == article.title
            assert layout.content == article.content
            assert layout.image_types == article.image_types
            assert tuple(layout.prepared.image_types) == tuple(article.image_types)
            assert len(layout.locations) == len(layout.plans) == len(layout.size)
            assert layout.prepared.done(layout.plans[-1].end)
            assert [line for plan in layout.plans for line, _, _ in plan.text] == list(
                range(len(layout.prepared.lines))
            )
            assert [index for plan in layout.plans for index, *_ in plan.images] == list(
                range(len(article.image))
            )
            picture_cells = [width * height for plan in layout.plans
                             for _, _, _, width, height in plan.images]
            assert len(picture_cells) == len(article.image)
            assert all(cells >= min_image_cells for cells in picture_cells)
            # 使用实际内边距后的像素尺寸检查照片裁剪或图表内部留白比例。
            picture_losses = []
            for plan in layout.plans:
                for image_index, _, _, width, height in plan.images:
                    photo = layout.prepared.photos[image_index]
                    source_area = photo.width * (height * PX_PER_GRID - 24)
                    target_area = photo.height * (width * PX_PER_GRID - 24)
                    loss = 1 - min(source_area, target_area) / max(source_area, target_area)
                    assert loss <= settings.max_image_crop_loss + 1e-12
                    picture_losses.append(loss)
            article_details.append({
                "title": article.title,
                "source": article.url,
                "images": article.image_url,
                "image_types": article.image_types,
                "regions": layout.size,
                "locations": layout.locations,
                "picture_cells": picture_cells,
                "picture_losses": picture_losses,
            })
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
                    owners[page_index].update({cell: article_index for cell in cells})
                    page_articles[page_index].add(article_index)
                    left = (c1 - 1) * PX_PER_GRID
                    upper = top + (r1 - 1) * PX_PER_GRID
                    assert region.size == (
                        (c2 - c1 + 1) * PX_PER_GRID,
                        (r2 - r1 + 1) * PX_PER_GRID,
                    )
                    with pages[page_index].crop((
                        left + separator_margin, upper + separator_margin,
                        left + region.width - separator_margin,
                        upper + region.height - separator_margin,
                    )) as actual, region.crop((
                        separator_margin, separator_margin,
                        region.width - separator_margin, region.height - separator_margin,
                    )) as expected:
                        assert ImageChops.difference(actual, expected).getbbox() is None
                    print(
                        f"  第 {page_index + 1} 页；格子范围："
                        f"({r1}, {c1}) 至 ({r2}, {c2})；像素尺寸：{region.size}"
                    )
            finally:
                for region in regions:
                    region.close()

        assert any(len(article_indices) >= 2 for article_indices in page_articles)
        separator_count = 0
        separator_color = ImageColor.getrgb(ARTICLE_SEPARATOR_COLOR)
        # 检查每段共享边界的完整线宽，端点留出相交分界线所占的距离。
        for page, page_owners in zip(pages, owners):
            for row in range(1, 7):
                for column in range(1, 6):
                    owner = page_owners.get((row, column))
                    if owner is None:
                        continue
                    right_owner = page_owners.get((row, column + 1))
                    if right_owner is not None and right_owner != owner:
                        x = column * PX_PER_GRID
                        left = x - ARTICLE_SEPARATOR_WIDTH // 2
                        with page.crop((
                            left, top + (row - 1) * PX_PER_GRID + separator_margin,
                            left + ARTICLE_SEPARATOR_WIDTH,
                            top + row * PX_PER_GRID - separator_margin,
                        )) as line:
                            assert line.getextrema() == tuple((value, value) for value in separator_color)
                        separator_count += 1
                    below_owner = page_owners.get((row + 1, column))
                    if below_owner is not None and below_owner != owner:
                        y = top + row * PX_PER_GRID
                        upper = y - ARTICLE_SEPARATOR_WIDTH // 2
                        with page.crop((
                            (column - 1) * PX_PER_GRID + separator_margin, upper,
                            column * PX_PER_GRID - separator_margin,
                            upper + ARTICLE_SEPARATOR_WIDTH,
                        )) as line:
                            assert line.getextrema() == tuple((value, value) for value in separator_color)
                        separator_count += 1
        assert separator_count > 0
        # 枚举第一页包含左下角格子的矩形，计算其中最大的完整空白矩形。
        corner_cells = 0
        for width in range(1, 6):
            for height in range(1, 7):
                cells = {(row, column) for row in range(7 - height, 7)
                         for column in range(1, width + 1)}
                if occupied[0].isdisjoint(cells):
                    corner_cells = max(corner_cells, width * height)
        allocated_cells = sum(len(cells) for cells in occupied)
        if search == "exact":
            assert search_stats["optimal"] is True
            corner_penalty = (30 - corner_cells if corner_policy == "largest"
                              else int(corner_cells == 0))
            assert tuple(search_stats["objective"]) == (
                len(pages), allocated_cells, corner_penalty
            )
        output_group = "image-types-comparison" if all_material else "search-comparison"
        directory = ROOT / f"tests/output_publish/{output_group}/{case}"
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
        metrics = {
            "case": case,
            "article_count": len(inputs),
            "image_count": sum(len(article.image) for article in inputs),
            "config": settings.model_dump(),
            "publish_seconds": publish_seconds,
            "page_count": len(pages),
            "allocated_cells": allocated_cells,
            "unused_cells": 30 * len(pages) - allocated_cells,
            "first_page_corner_cells": corner_cells,
            "separator_segments": separator_count,
            "search_stats": search_stats,
            "articles": article_details,
        }
        (directory / "metrics.json").write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"搜索结果：{case}；页数：{len(pages)}；文章区域：{allocated_cells} 格；"
            f"第一页左下角空白矩形：{corner_cells} 格；"
            f"搜索耗时：{search_stats['seconds']:.3f} 秒。"
        )
    finally:
        for page in pages:
            page.close()
