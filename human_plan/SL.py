import sqlite3
from article import Article


def 创建表格() -> None:
    """
    在数据库中创建用于保存 Article 对象的表。
    如果表已经存在，则不重复创建。

    参数：
        无参数。

    返回值：
        无返回值。
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        url TEXT NOT NULL,
        author TEXT NOT NULL,
        published_time TEXT NOT NULL,
        article_type TEXT NOT NULL,
        image_url TEXT,
        image BLOB
    );
    """

    conn = sqlite3.connect("data.db")
    try:
        conn.execute(create_table_sql)
        conn.commit()
    finally:
        conn.close()


def 存入数据库(data: Article):
    """
    将一篇文章完整地存入数据库。

    参数：
        data: 需要保存的 Article 对象。

    返回值：
        无返回值。
    """
    pass


def 取出数据() -> list[Article]:
    """
    从数据库中读取所有文章，并恢复为 Article 对象。

    参数：
        无参数。

    返回值：
        包含所有文章的列表。如果数据库中没有文章，
        则返回空列表。
    """
    pass