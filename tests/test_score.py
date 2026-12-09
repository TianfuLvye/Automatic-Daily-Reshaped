import os
import json
import pickle
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from pydantic import ValidationError

from implementation import SL, score
from implementation.utils import Article

RELEASE = Article(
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
ANN_RELEASE = Article(
    title="sqlite-vec 0.1.10-alpha.1 加入近似最近邻索引",
    content=(
        "Alex Garcia 发布 sqlite-vec 0.1.10-alpha.1，首次提供包含近似最近邻"
        "索引的 alpha 版本。新版本加入 rescore 和 DiskANN 索引，"
        "并包含尚未启用的实验性 IVF 索引。发布说明表示，完整文档和示例"
        "仍待补充，现阶段可以参考项目的第 276、277 和 278 号讨论。"
    ),
    url="https://github.com/asg017/sqlite-vec/releases/tag/v0.1.10-alpha.1",
    author="Alex Garcia",
    published_time=datetime(2026, 3, 31, 8, 32, tzinfo=timezone.utc),
    article_type="科技新闻",
)
BGE_RELEASE = Article(
    title="BAAI 发布 BGE 1.5 文本向量模型",
    content=(
        "北京智源人工智能研究院于 2023 年 9 月 12 日发布 BGE 1.5 文本向量"
        "模型，改进相似度分布，并增强没有额外指令时的检索能力。"
        "BGE 可以将文本映射为向量，用于检索、分类、聚类和语义搜索。"
        "同日发布的 bge-reranker-base 和 bge-reranker-large 可以对检索"
        "得到的候选文档进一步评分和排序。"
    ),
    url="https://huggingface.co/BAAI/bge-small-zh-v1.5",
    author="北京智源人工智能研究院",
    published_time=datetime(2023, 9, 12, tzinfo=timezone.utc),
    article_type="科技新闻",
)


@pytest.fixture
def database():
    """
    在 tests/.score-work/ 的独立目录中创建数据库，测试结束后关闭连接。

    参数：
        无参数。

    返回值：
        提供 SL.open_database() 返回的连接，两张表通过 create_tables() 创建。
        测试期间工作目录切换到独立目录，结束后恢复原工作目录。
        测试数据库保留在该目录，实际项目的 data.db 保持原样。
    """
    directory = Path(__file__).resolve().parent / ".score-work" / uuid4().hex
    directory.mkdir(parents=True)
    previous_directory = Path.cwd()
    os.chdir(directory)
    try:
        SL.create_tables()
        connection = SL.open_database()
        try:
            yield connection
        finally:
            connection.close()
    finally:
        os.chdir(previous_directory)


@pytest.mark.parametrize("value", range(11))
def test_score_accepts_integer_range(value):
    """
    检查评分格式接受 0 到 10 的每一个整数。

    参数：
        value: pytest 提供的待检查整数。

    返回值：
        无返回值，格式拒绝有效整数或改变数值时测试失败。
    """
    assert score.AIScoreFormat(AI_score=value).AI_score == value


@pytest.mark.parametrize("value", [-1, 11, 2.5])
def test_score_rejects_invalid_values(value):
    """
    检查评分格式拒绝越界评分和带有小数部分的评分。

    参数：
        value: pytest 提供的非法评分。

    返回值：
        无返回值，接收非法评分时测试失败。
    """
    with pytest.raises(ValidationError):
        score.AIScoreFormat(AI_score=value)


def test_empty_database(database):
    """
    检查空数据库的相似文章列表和新颖度评分。

    参数：
        database: 已经创建两张表的真实数据库连接。

    返回值：
        无返回值，要求检索返回空列表，新颖度返回 10，数据库内容保持为空。
    """
    assert SL.find_similar_articles(RELEASE, database) == []
    assert score.score_novelty(RELEASE, database) == 10
    assert database.execute("SELECT count(*) FROM data").fetchone()[0] == 0
    assert database.execute("SELECT count(*) FROM article_vectors").fetchone()[0] == 0


def test_database_schema(database):
    """
    检查连接已经加载 sqlite-vec，文章表和向量表符合当前设计。

    参数：
        database: 通过实际建表函数创建的数据库连接。

    返回值：
        无返回值，字段名称、扩展加载或重复建表出错时测试失败。
    """
    assert database.execute("SELECT vec_version()").fetchone()[0]
    assert [row["name"] for row in database.execute("PRAGMA table_info(data)")] == [
        "id", "title", "content", "url", "author", "published_time",
        "article_type", "image_url", "image", "image_types",
    ]
    assert [
        row["name"] for row in database.execute("PRAGMA table_info(article_vectors)")
    ] == ["article_id", "embedding"]
    SL.create_tables()


def test_save_article_and_restore_images(database):
    """
    保存真实文章和项目中已有的图片，检查数据库内容及图片恢复结果。

    参数：
        database: 本测试专用的数据库连接。

    返回值：
        无返回值。要求真实 API 返回的向量具有 1024 维，文章和向量编号
        一致，图片链接保存为 JSON，图片使用 pickle，检索后字段完整恢复。
    """
    image_path = (
        Path(__file__).resolve().parents[1]
        / "archive/render/newspaper_templates/apr16"
        / "The_Guardian_UK_-_16_April_p07/reference.jpg"
    )
    with Image.open(image_path) as source:
        image = source.copy()
    article = RELEASE.model_copy(
        update={"image_url": [image_path.as_uri()], "image": [image]}
    )
    assert SL.save_article(article) is None
    row = database.execute("SELECT * FROM data").fetchone()
    vector = database.execute(
        "SELECT article_id, vec_length(embedding) AS dimension FROM article_vectors"
    ).fetchone()
    assert row["title"] == article.title
    assert row["content"] == article.content
    assert row["published_time"] == article.published_time.isoformat()
    assert json.loads(row["image_url"]) == article.image_url
    assert pickle.loads(row["image"])[0].tobytes() == image.tobytes()
    assert vector["article_id"] == row["id"]
    assert vector["dimension"] == 1024

    restored = SL.find_similar_articles(article, database, limit=1)
    assert len(restored) == 1
    assert restored[0].model_dump(exclude={"image"}) == article.model_dump(exclude={"image"})
    assert restored[0].image[0].mode == image.mode
    assert restored[0].image[0].size == image.size
    assert restored[0].image[0].tobytes() == image.tobytes()


def test_duplicate_retrieval_and_score(database):
    """
    使用真实 Embedding 和评分 API 检查相似文章检索和重复文章评分。

    参数：
        database: 本测试专用的数据库连接。

    返回值：
        无返回值。要求原文排在检索结果首位，limit 限制返回数量，
        完全重复文章得 0 分，评分过程中数据库内容保持原样。
    """
    for article in [RELEASE, BGE_RELEASE, ANN_RELEASE]:
        SL.save_article(article)
    matches = SL.find_similar_articles(RELEASE, database, limit=1)
    assert len(matches) == 1
    assert matches[0] == RELEASE
    assert len(SL.find_similar_articles(RELEASE, database, limit=2)) == 2
    changes = database.total_changes
    statements = []
    database.set_trace_callback(statements.append)
    try:
        assert score.score_novelty(RELEASE, database) == 0
    finally:
        database.set_trace_callback(None)
    assert any("MATCH" in statement and "k = 10" in statement for statement in statements)
    assert database.total_changes == changes
    assert database.execute("SELECT count(*) FROM data").fetchone()[0] == 3
    assert database.execute("SELECT count(*) FROM article_vectors").fetchone()[0] == 3


def test_new_information_score(database):
    """
    检查包含新索引功能的真实发布消息能够获得新增信息评分。

    参数：
        database: 本测试专用的数据库连接。

    返回值：
        无返回值，要求评分为大于 0 且不超过 10 的整数。
    """
    for article in [RELEASE, BGE_RELEASE]:
        SL.save_article(article)
    novelty = score.score_novelty(ANN_RELEASE, database)
    assert type(novelty) is int and 0 < novelty <= 10


def test_quality_and_router(database):
    """
    使用真实大模型检查质量评分及空数据库、重复文章两种入库判断。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值。质量评分需要为 0 到 10 的整数；完整发布消息在空库中
        应达到总分要求，数据库中已有完整重复消息时应未达到总分要求。
    """
    quality = score.score_quality(RELEASE)
    assert type(quality) is int and 0 <= quality <= 10
    assert score.router(RELEASE, database) is True
    SL.save_article(RELEASE)
    assert score.router(RELEASE, database) is False


def test_missing_table_reports_error():
    """
    检查传入没有文章表的真实 SQLite 数据库时直接报告异常。

    参数：
        无参数。

    返回值：
        无返回值，没有报告 SQLite OperationalError 时测试失败。
    """
    connection = sqlite3.connect(":memory:")
    try:
        with pytest.raises(sqlite3.OperationalError, match="no such table: data"):
            score.score_novelty(RELEASE, connection)
    finally:
        connection.close()


def test_missing_vectors_reports_error(database):
    """
    检查文章表有数据、向量表没有数据时明确报错。

    参数：
        database: 本测试专用的数据库连接。

    返回值：
        无返回值，要求报错指出缺少可检索的文章向量。
    """
    database.execute(
        "INSERT INTO data(title, content, url, author, published_time, article_type) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            RELEASE.title,
            RELEASE.content,
            RELEASE.url,
            RELEASE.author,
            RELEASE.published_time.isoformat(),
            RELEASE.article_type,
        ),
    )
    database.commit()
    with pytest.raises(ValueError, match="没有可检索的文章向量"):
        score.score_novelty(RELEASE, database)
