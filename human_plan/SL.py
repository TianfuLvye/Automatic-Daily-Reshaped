import sqlite3
from article import Article

def 创建表格():
    """
    创建表格
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        url TEXT NOT NULL,
        author TEXT NOT NULL,
        published_time DATETIME NOT NULL,
        article_type TEXT NOT NULL
    )
    """ # 建表语句 按照Article建立
    # 建表
    conn = ...

def 存入数据库(data:Article):
    """
    存入数据
    """
    pass

def 取出数据():
    """
    取出数据
    """
    pass

