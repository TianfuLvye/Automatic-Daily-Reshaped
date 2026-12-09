import ast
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
    generate_newspaper_layout,
    get_article_layout_sizes,
    publish,
)
from implementation.utils import Article


ROOT = Path(__file__).resolve().parents[1]
ARTICLE = Article(
    title="sqlite-vec 0.1.9 修复 DELETE 操作错误",
    content=(
        "Alex Garcia 发布 sqlite-vec 0.1.9，修复了一个 DELETE 操作错误。"
        "此前，在 vec0 表中使用长度超过 12 个字符的文本元数据列时，"
        "删除操作会错误报告 SQLITE_DONE。该版本修复了这一问题。"
    ),
    url="https://github.com/asg017/sqlite-vec/releases/tag/v0.1.9",
    author="Alex Garcia",
    published_time=datetime(2026, 3, 31, 8, 0, tzinfo=timezone.utc),
    article_type="科技新闻",
)


@pytest.fixture
def article_with_images():
    """
    读取项目中已有的两张报纸图片，为文章提供真实图片输入。

    参数：
        无参数。

    返回值：
        提供包含两张 PIL 图片及其本地链接的 Article 对象。
        图片顺序为第 7 页、第 9 页，测试结束后关闭图片。
    """
    paths = [
        ROOT / "archive/render/newspaper_templates/apr16"
        / "The_Guardian_UK_-_16_April_p07/reference.jpg",
        ROOT / "archive/render/newspaper_templates/apr16"
        / "The_Guardian_UK_-_16_April_p09/reference.jpg",
    ]
    images = []
    try:
        for path in paths:
            with Image.open(path) as source:
                images.append(source.copy())
        yield ARTICLE.model_copy(
            update={"image": images, "image_url": [path.as_uri() for path in paths]}
        )
    finally:
        for image in images:
            image.close()


@pytest.fixture
def document_article():
    """
    使用项目现有的 AGENTS.md 全文，提供需要连续排版的长文本。

    参数：
        无参数。

    返回值：
        包含文件真实内容、本地链接和修改时间的 Article 对象。
        标题采用文件中的项目工作规则，作者字段留空，图片使用默认值。
    """
    path = ROOT / "AGENTS.md"
    return Article(
        title="项目工作规则",
        content=path.read_text(encoding="utf-8"),
        url=path.as_uri(),
        author="",
        published_time=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
        article_type="其他",
    )


def test_layout_geometry_and_capacity():
    """
    使用设计中的 60、160、80 字样例，检查真实求解结果。

    参数：
        无参数。

    返回值：
        无返回值。要求三篇文章共用一页，每个区域为合法矩形，
        区域互不重叠并且覆盖全部 30 个格子，各篇文章的字数完整保留。
    """
    settings = NewspaperGridLayout(W=10)
    assert settings.words_per_cell == 10
    solution = generate_newspaper_layout(settings, [60, 160, 80])
    assert len(solution) == 1

    occupied = set()
    lengths = {}
    for aid, (r1, c1, r2, c2), count, transfer in solution[0]["records"]:
        assert 1 <= r1 <= r2 <= 6
        assert 1 <= c1 <= c2 <= 5
        cells = {
            (row, column)
            for row in range(r1, r2 + 1)
            for column in range(c1, c2 + 1)
        }
        assert occupied.isdisjoint(cells)
        occupied.update(cells)
        assert count <= len(cells) * 10
        assert transfer is False
        if aid:
            lengths[aid] = lengths.get(aid, 0) + count
    assert len(occupied) == 30
    assert lengths == {1: 60, 2: 160, 3: 80}


def test_article_sizes_across_pages():
    """
    使用设计中 600 字文章的样例，检查跨页区域的像素尺寸。

    参数：
        无参数。

    返回值：
        无返回值。要求文章占用两个完整版面，每页为 2480×2976 像素，
        两页各放入 300 字，第一页标记转页；查找其他文章时返回空列表。
    """
    solution = generate_newspaper_layout(NewspaperGridLayout(W=10), [600])
    assert len(solution) == 2
    assert get_article_layout_sizes(1, solution) == [(2480, 2976), (2480, 2976)]
    records = [record for page in solution for record in page["records"] if record[0] == 1]
    assert [record[2] for record in records] == [300, 300]
    assert [record[3] for record in records] == [True, False]
    assert get_article_layout_sizes(2, solution) == []


def test_publish_image_weight_and_missing_images(article_with_images):
    """
    检查同一篇真实文章在没有图片及附带两张图片时分配的面积。

    参数：
        article_with_images: 包含两张项目已有图片的 Article 对象。

    返回值：
        无返回值。要求每张图片按照 4 个格子计算加权长度，
        分配的区域是容纳该长度所需的最小合法矩形，并保留文章内容和图片。
        同时检查 image 为 None 和空列表时得到相同尺寸。
    """
    settings = NewspaperGridLayout(W=100)
    without_images, with_images = [
        publish([article], settings)[0] for article in [ARTICLE, article_with_images]
    ]
    text_weight = len(ARTICLE.content) + 20 * len(ARTICLE.title)
    areas = {height * width for height in range(1, 7) for width in range(1, 6)}
    expected_without = min(area for area in areas if area * 100 >= text_weight)
    expected_with = min(area for area in areas if area * 100 >= text_weight + 800)
    assert sum(width * height for width, height in without_images.size) == (
        expected_without * PX_PER_GRID**2
    )
    assert sum(width * height for width, height in with_images.size) == (
        expected_with * PX_PER_GRID**2
    )
    assert with_images.content == article_with_images.content
    assert with_images.image is article_with_images.image
    empty_images = ARTICLE.model_copy(update={"image": []})
    assert publish([empty_images], settings)[0].size == without_images.size


def test_empty_inputs_and_html_placeholder():
    """
    检查没有文章或区域时的返回值，以及暂未实现的 HTML 方法。

    参数：
        无参数。

    返回值：
        无返回值。空文章列表和空区域列表应返回空列表，HTML 方法返回 None。
    """
    settings = NewspaperGridLayout()
    assert generate_newspaper_layout(settings, []) == []
    assert publish([], settings) == []
    layout = SingleNewsLayout(ARTICLE, [])
    assert layout.produce_image() == []
    assert layout.produce_html() is None


def test_create_article_layout_preserves_data():
    """
    检查创建排版对象时完整保存文章内容和区域顺序。

    参数：
        无参数。

    返回值：
        无返回值。要求返回 SingleNewsLayout，标题、正文、图片和尺寸与输入一致。
    """
    sizes = [(992, 1488), (1488, 1984)]
    layout = create_article_layout(ARTICLE, sizes)
    assert isinstance(layout, SingleNewsLayout)
    assert layout.title == ARTICLE.title
    assert layout.content == ARTICLE.content
    assert layout.image is ARTICLE.image
    assert layout.size == sizes


def test_produce_image_with_real_photographs(article_with_images):
    """
    实际渲染文字和两张已有图片，检查返回图片及输入图片的完整性。

    参数：
        article_with_images: 包含两张真实报纸图片的 Article 对象。

    返回值：
        无返回值。要求输出为指定尺寸的 PIL 图片，记录 300 DPI，
        添加图片后的输出与纯文字输出存在像素差异，输入图片内容保持原样。
    """
    sizes = [(2480, 2976)]
    original = [image.tobytes() for image in article_with_images.image]
    images = create_article_layout(article_with_images, sizes).produce_image()
    text_images = create_article_layout(ARTICLE, sizes).produce_image()
    assert len(images) == 1
    assert isinstance(images[0], ImageType)
    assert images[0].size == sizes[0]
    assert images[0].info["dpi"] == (300, 300)
    difference = ImageChops.difference(images[0].convert("RGB"), text_images[0].convert("RGB"))
    assert difference.getbbox() is not None
    assert [image.tobytes() for image in article_with_images.image] == original


def test_produce_image_across_different_sizes(document_article):
    """
    将项目文档实际排入连续的不同尺寸区域，检查跨页输出。

    参数：
        document_article: 包含项目工作规则全文的 Article 对象。

    返回值：
        无返回值。要求输出数量和各页尺寸保持输入顺序，正文延续到第二页，
        每张返回图片在 PDF 对象关闭后仍能读取。
    """
    sizes = [(992, 992), (1488, 1984), (1984, 2976), (992, 1488)]
    images = create_article_layout(document_article, sizes).produce_image()
    assert [image.size for image in images] == sizes
    for image in images:
        assert isinstance(image, ImageType)
        assert image.info["dpi"] == (300, 300)
        assert image.tobytes()
    for image in images[:2]:
        assert image.convert("L").getextrema()[0] < 255


def test_produce_image_reports_insufficient_space(document_article):
    """
    将真实项目文档排入一个小格，检查空间不足时直接报告异常。

    参数：
        document_article: 包含项目工作规则全文的 Article 对象。

    返回值：
        无返回值。要求抛出说明实际区域数量超过给定数量的 ValueError。
    """
    layout = create_article_layout(document_article, [(496, 496)])
    with pytest.raises(ValueError, match="文章实际需要.*给定尺寸只有"):
        layout.produce_image()


@pytest.mark.parametrize("size", [(0, 496), (496, 0), (-496, 496)])
def test_produce_image_rejects_invalid_sizes(size):
    """
    检查宽度或高度为零、负数时直接报告异常。

    参数：
        size: pytest 提供的非法 (宽度, 高度)，单位为像素。

    返回值：
        无返回值。要求在渲染之前抛出说明尺寸必须为正数的 ValueError。
    """
    with pytest.raises(ValueError, match="宽度和高度必须为正数"):
        create_article_layout(ARTICLE, [size]).produce_image()


def test_publish_saves_output_images(article_with_images):
    """
    调用 publish() 为文章分配区域，将实际生成的排版图片保存为 PNG。

    参数：
        article_with_images: 包含现有新闻文字和两张报纸图片的 Article 对象。

    返回值：
        无返回值。要求 publish() 返回一篇文章的排版对象，生成的图片数量
        和尺寸与分配的区域一致，保存的 PNG 可以重新读取。
        文件保存在 tests/.publish-work/，并在终端打印标题、区域尺寸和路径，
        方便查看实际输出；再次运行时覆盖同名图片。
    """
    layouts = publish([article_with_images], NewspaperGridLayout(W=100))
    assert len(layouts) == 1
    directory = ROOT / "tests/.publish-work"
    directory.mkdir(parents=True, exist_ok=True)

    for article_index, layout in enumerate(layouts, start=1):
        print(f"文章标题：{layout.title}")
        print(f"区域尺寸：{layout.size}")
        images = layout.produce_image()
        assert len(images) == len(layout.size)
        for region_index, (image, size) in enumerate(zip(images, layout.size), start=1):
            assert image.size == size
            path = directory / f"article-{article_index}-region-{region_index}.png"
            image.save(path, format="PNG", dpi=(300, 300))
            with Image.open(path) as saved:
                saved.load()
                assert saved.format == "PNG"
                assert saved.size == size
            print(f"排版图片：{path}")


@pytest.fixture(scope="module")
def complex_publication():
    """
    使用三篇现有文字和 test_imgs 中的图片，生成需要跨页的报纸排版。

    参数：
        无参数。

    返回值：
        提供 (文章列表, 排版对象列表)。文字依次为已有新闻、AGENTS.md
        全文和 human_plan/layout.py 中的题目全文；每格按照 100 字计算。
        图片按照文件名顺序读取，前两张分给新闻，接下来四张分给项目规则，
        剩余图片分给排版题目。测试结束后关闭读取的图片。
    """
    image_directory = ROOT / "tests/test_imgs"
    paths = sorted([*image_directory.glob("*.png"), *image_directory.glob("*.jpg")])
    images = []
    try:
        for path in paths:
            with Image.open(path) as source:
                images.append(source.copy())
                print(f"输入图片：{path.name}，尺寸：{source.size}")

        rules_path = ROOT / "AGENTS.md"
        problem_path = ROOT / "human_plan/layout.py"
        problem = ast.get_docstring(
            ast.parse(problem_path.read_text(encoding="utf-8")), clean=False
        )
        assert problem is not None
        articles = [
            ARTICLE.model_copy(
                update={
                    "image": images[:2],
                    "image_url": [path.as_uri() for path in paths[:2]],
                }
            ),
            Article(
                title="项目工作规则",
                content=rules_path.read_text(encoding="utf-8"),
                url=rules_path.as_uri(),
                author="",
                published_time=datetime.fromtimestamp(rules_path.stat().st_mtime, timezone.utc),
                article_type="其他",
                image=images[2:6],
                image_url=[path.as_uri() for path in paths[2:6]],
            ),
            Article(
                title="文章排版(II)",
                content=problem,
                url=problem_path.as_uri(),
                author="",
                published_time=datetime.fromtimestamp(problem_path.stat().st_mtime, timezone.utc),
                article_type="其他",
                image=images[6:],
                image_url=[path.as_uri() for path in paths[6:]],
            ),
        ]
        layouts = publish(articles, NewspaperGridLayout(W=100))
        assert len(layouts) == len(articles)
        assert any(len(layout.size) > 1 for layout in layouts)
        for index, (article, layout) in enumerate(zip(articles, layouts), start=1):
            print(
                f"文章 {index}：{article.title}，正文 {len(article.content)} 字，"
                f"图片 {len(article.image)} 张，区域尺寸：{layout.size}"
            )
        yield articles, layouts
    finally:
        for image in images:
            image.close()


@pytest.mark.parametrize("article_index", [0, 1, 2], ids=["news", "rules", "layout-problem"])
def test_publish_complex_output(complex_publication, article_index):
    """
    逐篇渲染同一次 publish() 返回的复杂排版，保存各个区域的实际图片。

    参数：
        complex_publication: 包含三篇文章和对应排版对象的 fixture。
        article_index: pytest 指定的文章位置，从 0 开始。

    返回值：
        无返回值。要求文章标题、正文和图片顺序保持原样，输出图片的数量
        和尺寸与求解器分配的区域一致，保存后的 PNG 可以读取。
        文件保存在 tests/.publish-work/complex/，终端打印实际尺寸和路径。
        三篇文章分别作为测试用例执行，各自报告渲染结果。
    """
    articles, layouts = complex_publication
    article = articles[article_index]
    layout = layouts[article_index]
    assert layout.title == article.title
    assert layout.content == article.content
    assert layout.image is article.image

    print(f"开始生成文章 {article_index + 1}：{article.title}")
    print(f"区域尺寸：{layout.size}")
    images = layout.produce_image()
    assert len(images) == len(layout.size)
    directory = ROOT / "tests/.publish-work/complex"
    directory.mkdir(parents=True, exist_ok=True)

    for region_index, (image, size) in enumerate(zip(images, layout.size), start=1):
        assert isinstance(image, ImageType)
        assert image.size == size
        path = directory / f"article-{article_index + 1}-region-{region_index}.png"
        image.save(path, format="PNG", dpi=(300, 300))
        with Image.open(path) as saved:
            saved.load()
            assert saved.size == size
            assert saved.format == "PNG"
        print(f"排版图片：{path}，尺寸：{size}")
