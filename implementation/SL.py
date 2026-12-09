import json
import pickle
import sqlite3

import sqlite_vec

from .utils import embedding, Article


def open_database() -> sqlite3.Connection:
    """
    打开当前工作目录中的 data.db，并加载 sqlite-vec。

    参数：
        无参数。

    返回值：
        一个数据库连接，查询结果支持通过列名读取字段。
        data.db 文件不存在时，会创建一个空数据库文件。
        调用者使用完连接后，需要调用 close() 关闭连接。
    """
    db = sqlite3.connect("data.db")
    db.row_factory = sqlite3.Row
    db.enable_load_extension(True)
    try:
        sqlite_vec.load(db)
    finally:
        db.enable_load_extension(False)
    return db


def create_tables() -> None:
    """
    在 data.db 中创建保存文章和文章向量的两张表。

    参数：
        无参数。

    返回值：
        无返回值。

    data 表保存文章内容、来源信息和图片类型，图片类型使用 JSON。
    article_vectors 表保存文章编号和 1024 维向量，
    检索时使用余弦距离比较向量。
    已经存在的表保持原样，函数结束时关闭数据库连接。
    """
    db = open_database()
    try:
        with db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    url TEXT NOT NULL,
                    author TEXT NOT NULL,
                    published_time TEXT NOT NULL,
                    article_type TEXT NOT NULL,
                    image_url TEXT,
                    image BLOB,
                    image_types TEXT
                )
                """
            )
            db.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS article_vectors USING vec0(
                    article_id INTEGER PRIMARY KEY,
                    embedding FLOAT[1024] distance_metric=cosine
                )
                """
            )
    finally:
        db.close()


def save_article(data: Article):
    """
    为一篇文章生成向量，然后把文章和向量一起保存到 data.db。

    参数：
        data: 需要保存的 Article 对象。
            标题和完整正文一起发送给 Embedding API。
            发布时间保存为 ISO 格式字符串，图片链接和图片类型使用 JSON，
            图片对象列表使用 pickle。None 保存为 SQL NULL，
            空列表仍然保存为空列表。

    返回值：
        无返回值。

    使用前需要调用 create_tables() 创建数据库表。
    文章和向量放在同一个事务中保存，任意一次写入失败，
    本次事务中的写入都会撤销，错误继续报告给调用者。
    API 请求失败时停止保存，函数结束时关闭数据库连接。
    """
    vector = embedding.embed_query(f"标题：{data.title}\n正文：{data.content}")
    if len(vector) != 1024:
        raise ValueError(
            "Embedding 维度与 article_vectors 的 1024 维定义不一致，"
            "需要重建向量表，请先获得批准。"
        )
    image_url = (
        json.dumps(data.image_url, ensure_ascii=False)
        if data.image_url is not None
        else None
    )
    image = pickle.dumps(data.image) if data.image is not None else None
    image_types = (
        json.dumps(data.image_types, ensure_ascii=False)
        if data.image_types is not None
        else None
    )

    db = open_database()
    try:
        # 两次写入共用一个事务，确保文章与向量一起保存。
        with db:
            cursor = db.execute(
                """
                INSERT INTO data (
                    title, content, url, author, published_time,
                    article_type, image_url, image, image_types
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.title,
                    data.content,
                    data.url,
                    data.author,
                    data.published_time.isoformat(),
                    data.article_type,
                    image_url,
                    image,
                    image_types,
                ),
            )
            db.execute(
                "INSERT INTO article_vectors (article_id, embedding) VALUES (?, ?)",
                (cursor.lastrowid, sqlite_vec.serialize_float32(vector)),
            )
    finally:
        db.close()


def find_similar_articles(
    data: Article, db: sqlite3.Connection, limit: int = 10
) -> list[Article]:
    """
    从数据库中找出与给定文章最相似的历史文章。

    参数：
        data: 用于比较的 Article 对象。
            标题和完整正文一起发送给 Embedding API，取得查询向量。
        db: open_database() 返回的数据库连接。
            使用前需要已经创建文章表和向量表。
        limit: 最多返回多少篇文章，默认值为 10。

    返回值：
        Article 对象组成的列表，最相似的文章排在前面。
        每篇文章的图片链接、图片和图片类型都会恢复成保存前的列表，
        None 和空列表也会分别保留。
        数据库没有文章时返回空列表。
        只在已经保存向量的文章中查找，因此结果可能少于 limit 篇。

    数据库有文章，但查询没有找到对应记录时报错。
    数据库连接由调用者关闭。
    """
    if db.execute("SELECT 1 FROM data LIMIT 1").fetchone() is None:
        return []

    vector = embedding.embed_query(f"标题：{data.title}\n正文：{data.content}")
    if len(vector) != 1024:
        raise ValueError(
            "Embedding 维度与 article_vectors 的 1024 维定义不一致，"
            "需要重建向量表，请先获得批准。"
        )

    # 先检索文章编号，再读取命中文章的完整记录。
    rows = db.execute(
        """
        WITH matches AS (
            SELECT article_id, distance
            FROM article_vectors
            WHERE embedding MATCH ? AND k = ?
        )
        SELECT data.*
        FROM matches
        JOIN data ON data.id = matches.article_id
        ORDER BY matches.distance
        """,
        (sqlite_vec.serialize_float32(vector), limit),
    ).fetchall()
    if not rows:
        raise ValueError("数据库中已有文章，但没有可检索的文章向量，需要先准备历史向量。")

    articles = []
    for row in rows:
        values = dict(row)
        del values["id"]
        values["image_url"] = (
            json.loads(values["image_url"])
            if values["image_url"] is not None
            else None
        )
        values["image"] = (
            pickle.loads(values["image"]) if values["image"] is not None else None
        )
        values["image_types"] = (
            json.loads(values["image_types"])
            if values["image_types"] is not None
            else None
        )
        articles.append(Article(**values))
    return articles
