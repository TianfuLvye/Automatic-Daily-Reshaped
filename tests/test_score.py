import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import numpy as np
import pytest
import sqlite_vec
from lxml.html import fromstring
from pydantic import ValidationError

from implementation import score
from implementation.article import Article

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
    创建真实的独立 SQLite 测试文件，并在测试结束后关闭连接。

    参数：
        无参数。

    返回值：
        向测试提供一个 SQLite 连接，data 表字段与 human_plan/SL.py 一致。
        数据库文件保留在 tests/.score-work/ 中，便于检查测试数据。
    """
    directory = Path(__file__).parent / ".score-work"
    directory.mkdir(exist_ok=True)
    connection = sqlite3.connect(directory / f"{uuid4().hex}.db")
    connection.execute(
        "CREATE TABLE data ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
        "content TEXT NOT NULL, url TEXT NOT NULL, author TEXT NOT NULL, "
        "published_time TEXT NOT NULL, article_type TEXT NOT NULL, "
        "image_url TEXT, image BLOB)"
    )
    connection.commit()
    try:
        yield connection
    finally:
        connection.close()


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


@pytest.mark.parametrize("value", [-1, 11, 2.5, "5", True])
def test_score_rejects_invalid_values(value):
    """
    检查评分格式直接拒绝越界数值及非整数值。

    参数：
        value: pytest 提供的非法评分。

    返回值：
        无返回值，没有报告 ValidationError 时测试失败。
    """
    with pytest.raises(ValidationError):
        score.AIScoreFormat(AI_score=value)


def test_empty_database(database):
    """
    检查空文章表直接返回 10，且没有创建向量表。

    参数：
        database: 包含空 data 表的真实 SQLite 连接。

    返回值：
        无返回值，评分或数据库状态与要求不符时测试失败。
    """
    assert score.相似度打分(RELEASE, database) == 10
    assert (
        database.execute(
            "SELECT name FROM sqlite_master WHERE name GLOB 'score_embeddings_*'"
        ).fetchall()
        == []
    )


def test_duplicate_retrieval_and_cached_vectors(database):
    """
    使用真实发布消息、Embedding 和大模型检查重复评分、检索结果与向量复用。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值。保存两篇真实发布消息后，将其中一篇再次评分，要求
        重复文章得到 0 分、其向量距离最小，并且第二次评分没有修改向量。
        最后提交并重新打开数据库，检查向量确实保存到了文件中。
    """
    for article in [RELEASE, BGE_RELEASE]:
        database.execute(
            "INSERT INTO data(title, content, url, author, published_time, article_type) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                article.title,
                article.content,
                article.url,
                article.author,
                article.published_time.isoformat(),
                article.article_type,
            ),
        )
    database.commit()
    previous_top_k = os.environ.get("SCORE_TOP_K")
    os.environ["SCORE_TOP_K"] = "1"
    statements = []
    database.set_trace_callback(statements.append)
    try:
        assert score.相似度打分(RELEASE, database) == 0
        (table_name,) = database.execute(
            "SELECT name FROM sqlite_master WHERE name GLOB 'score_embeddings_*' "
            "AND sql LIKE 'CREATE VIRTUAL TABLE%'"
        ).fetchone()
        (vector,) = database.execute(
            f"SELECT embedding FROM {table_name} WHERE article_id = 1"
        ).fetchone()
        matches = database.execute(
            f"SELECT article_id, distance FROM {table_name} "
            "WHERE embedding MATCH ? AND k = 1 ORDER BY distance",
            (vector,),
        ).fetchall()
        assert len(matches) == 1
        assert matches[0][0] == 1
        assert matches[0][1] == pytest.approx(0, abs=1e-6)
        assert any(
            "MATCH" in statement and "k = 1" in statement for statement in statements
        )
        changes = database.total_changes
        assert score.相似度打分(RELEASE, database) == 0
        assert database.total_changes == changes
        database.commit()
        path = database.execute("PRAGMA database_list").fetchone()[2]
        reopened = sqlite3.connect(path)
        try:
            reopened.enable_load_extension(True)
            sqlite_vec.load(reopened)
            reopened.enable_load_extension(False)
            assert (
                reopened.execute(f"SELECT count(*) FROM {table_name}").fetchone()[0]
                == 2
            )
        finally:
            reopened.close()
    finally:
        database.set_trace_callback(None)
        if previous_top_k is None:
            del os.environ["SCORE_TOP_K"]
        else:
            os.environ["SCORE_TOP_K"] = previous_top_k


def test_new_information_and_vector_updates(database):
    """
    检查真实后续版本的新增信息评分，以及历史正文更新和删除后的向量状态。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值。包含新索引功能的发布消息应比完整重复具有更高新颖度；
        将数据库中的旧文章替换为该发布消息后，要求更新向量并得到 0 分。
    """
    for article in [RELEASE, BGE_RELEASE]:
        database.execute(
            "INSERT INTO data(title, content, url, author, published_time, article_type) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                article.title,
                article.content,
                article.url,
                article.author,
                article.published_time.isoformat(),
                article.article_type,
            ),
        )
    novelty = score.相似度打分(ANN_RELEASE, database)
    assert type(novelty) is int and 0 < novelty <= 10
    (table_name,) = database.execute(
        "SELECT name FROM sqlite_master WHERE name GLOB 'score_embeddings_*' "
        "AND sql LIKE 'CREATE VIRTUAL TABLE%'"
    ).fetchone()
    old_vector = database.execute(
        f"SELECT embedding FROM {table_name} WHERE article_id = 1"
    ).fetchone()[0]
    database.execute(
        "UPDATE data SET title = ?, content = ? WHERE id = 1",
        (ANN_RELEASE.title, ANN_RELEASE.content),
    )
    database.execute("DELETE FROM data WHERE id = 2")
    assert score.相似度打分(ANN_RELEASE, database) == 0
    rows = database.execute(
        f"SELECT article_id, embedding, article_text FROM {table_name}"
    ).fetchall()
    assert len(rows) == 1 and rows[0][0] == 1
    assert rows[0][1] != old_vector
    assert rows[0][2] == f"标题：{ANN_RELEASE.title}\n正文：{ANN_RELEASE.content}"


def test_quality_and_router(database):
    """
    使用真实大模型检查质量评分及空数据库、重复文章两种入库判断。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值。质量评分需要为 0 到 10 的整数；完整发布消息在空库中
        应达到总分要求，数据库中已有完整重复消息时应未达到总分要求。
    """
    quality = score.AI打分1(RELEASE)
    assert type(quality) is int and 0 <= quality <= 10
    assert score.router(RELEASE, database) is True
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
    assert score.router(RELEASE, database) is False


def test_long_document_embedding(database):
    """
    使用 SQLite 官网完整 WAL 文档检查超过本地模型长度限制的真实文本。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值。正文从 SQLite 官网实际下载，要求长文可以评分，
        保存的 512 维向量数值有限且归一化，保存的文本包含完整正文。
    """
    response = httpx.get(
        "https://www.sqlite.org/wal.html", timeout=60, follow_redirects=True
    )
    response.raise_for_status()
    content = fromstring(response.content).text_content()
    assert len(content) > 5000
    article = Article(
        title="SQLite Write-Ahead Logging",
        content=content,
        url="https://www.sqlite.org/wal.html",
        author="SQLite",
        published_time=datetime(2010, 7, 21, tzinfo=timezone.utc),
        article_type="科技新闻",
    )
    database.execute(
        "INSERT INTO data(title, content, url, author, published_time, article_type) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            article.title,
            article.content,
            article.url,
            article.author,
            article.published_time.isoformat(),
            article.article_type,
        ),
    )
    assert score.相似度打分(article, database) == 0
    (table_name,) = database.execute(
        "SELECT name FROM sqlite_master WHERE name GLOB 'score_embeddings_*' "
        "AND sql LIKE 'CREATE VIRTUAL TABLE%'"
    ).fetchone()
    blob, text = database.execute(
        f"SELECT embedding, article_text FROM {table_name}"
    ).fetchone()
    vector = np.frombuffer(blob, dtype=np.float32)
    assert vector.shape == (512,)
    assert np.isfinite(vector).all()
    assert np.linalg.norm(vector) == pytest.approx(1, abs=1e-6)
    assert text == f"标题：{article.title}\n正文：{article.content}"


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
            score.相似度打分(RELEASE, connection)
    finally:
        connection.close()


def test_invalid_provider_reports_error(database):
    """
    检查不支持的 Embedding 服务配置直接报告异常。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值，没有报告包含配置名称的 ValueError 时测试失败；
        测试结束后恢复原先的环境变量。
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
    previous_provider = os.environ.get("EMBEDDING_PROVIDER")
    os.environ["EMBEDDING_PROVIDER"] = "unsupported"
    try:
        with pytest.raises(ValueError, match="EMBEDDING_PROVIDER"):
            score.相似度打分(RELEASE, database)
    finally:
        if previous_provider is None:
            del os.environ["EMBEDDING_PROVIDER"]
        else:
            os.environ["EMBEDDING_PROVIDER"] = previous_provider


def test_api_requires_configuration(database):
    """
    检查选择 Embedding API 后缺少模型配置时直接报告异常。

    参数：
        database: 本测试专用的 SQLite 连接。

    返回值：
        无返回值，缺少 EMBEDDING_MODEL 时需要报告 KeyError。
        测试结束后恢复原先的环境变量。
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
    previous_provider = os.environ.get("EMBEDDING_PROVIDER")
    previous_model = os.environ.pop("EMBEDDING_MODEL", None)
    os.environ["EMBEDDING_PROVIDER"] = "api"
    try:
        with pytest.raises(KeyError, match="EMBEDDING_MODEL"):
            score.相似度打分(RELEASE, database)
    finally:
        if previous_provider is None:
            del os.environ["EMBEDDING_PROVIDER"]
        else:
            os.environ["EMBEDDING_PROVIDER"] = previous_provider
        if previous_model is not None:
            os.environ["EMBEDDING_MODEL"] = previous_model
