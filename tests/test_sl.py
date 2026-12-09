import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from implementation import SL
from implementation.utils import Article


@pytest.mark.parametrize(
    "image_types",
    [
        pytest.param(["chart", "photo"], id="image-types"),
        pytest.param([], id="empty-list"),
        pytest.param(None, id="none"),
    ],
)
def test_image_types_saved_and_restored(image_types):
    """
    使用真实 Embedding API 保存文章，检查图片类型的数据库内容及读取结果。

    参数：
        image_types: pytest 提供的图片类型列表、空列表或 None。
            非空列表和 None 场景使用项目中已有的两张图片，空列表场景没有图片。

    返回值：
        无返回值。要求图片类型列表按原顺序保存为 JSON，None 保存为 SQL NULL，
        相似文章检索后各字段与原文一致，图片的模式、尺寸和像素完整恢复。
        数据库保存在 tests/.score-work/ 的独立目录中，结束后关闭连接、图片，
        并恢复原工作目录。API 请求或数据库操作失败时直接报告异常。
    """
    root = Path(__file__).resolve().parents[1]
    image_paths = [] if image_types == [] else [
        root / "tests/test_imgs/Aquired_Lands_of_the_US_zh-hans.png",
        root / "tests/test_imgs/c4c6fa58a812593120b1e4aea0ff4009375537941.jpg",
    ]
    directory = root / "tests/.score-work" / uuid4().hex
    directory.mkdir(parents=True)
    previous_directory = Path.cwd()
    images = []
    try:
        for path in image_paths:
            with Image.open(path) as source:
                images.append(source.copy())
        article = Article(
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
            image_url=[path.as_uri() for path in image_paths],
            image=images,
            image_types=image_types,
        )
        os.chdir(directory)
        SL.create_tables()
        assert SL.save_article(article) is None
        connection = SL.open_database()
        try:
            row = connection.execute("SELECT image_types FROM data").fetchone()
            if image_types is None:
                assert row["image_types"] is None
            else:
                assert json.loads(row["image_types"]) == image_types

            restored = SL.find_similar_articles(article, connection, limit=1)
            assert len(restored) == 1
            result = restored[0]
            try:
                assert result.model_dump(exclude={"image"}) == article.model_dump(
                    exclude={"image"}
                )
                assert len(result.image) == len(images)
                for saved_image, original in zip(result.image, images):
                    assert saved_image.mode == original.mode
                    assert saved_image.size == original.size
                    assert saved_image.tobytes() == original.tobytes()
            finally:
                for image in result.image:
                    image.close()
        finally:
            connection.close()
    finally:
        os.chdir(previous_directory)
        for image in images:
            image.close()
