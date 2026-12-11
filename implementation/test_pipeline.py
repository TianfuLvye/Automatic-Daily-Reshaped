
from concurrent.futures import (
    ThreadPoolExecutor, wait, FIRST_COMPLETED,
)
from time import monotonic
from pathlib import Path

from .collect import process_raw_data
from .utils.utils import Article
from .utils.webtools import load_sources, fetch_feed
from .score import score_quality, score_novelty
from .SL import create_tables, open_database
from .publish import (
    NewspaperGridLayout, publish, compose_pages,
)


TIME_LIMIT = 60
MAX_WORKERS = 12
MAX_ENTRIES = 15
MAX_ARTICLES = 6
MIN_SCORE = 12


def process_article(entry, fulltext: bool) -> tuple[Article, int] | None:
    """
    处理单篇文章，并计算文章的综合评分。

    参数：
        entry: feedparser 解析得到的文章条目。
        fulltext: RSS 是否已经提供完整正文。

    返回值：
        文章对象与综合评分组成的二元组。
        如果文章缺少必要信息或综合评分低于阈值，
        则返回 None。
    """
    article = process_raw_data(entry, fulltext)
    if article is None:
        return None

    quality = score_quality(article)

    # 每个线程使用独立的 SQLite 数据库连接。
    db = open_database()
    try:
        novelty = score_novelty(article, db)
    finally:
        db.close()

    score = quality + novelty

    return (article, score) if score >= MIN_SCORE else None


def collect_articles(seconds: float = TIME_LIMIT) -> list[tuple[Article, int]]:
    """
    在指定时间内并发采集、处理和筛选文章。

    参数：
        seconds: 采集及评分阶段允许等待的时间，单位为秒。

    返回值：
        已成功完成采集和评分的文章列表。
        每个元素包含一个 Article 对象及其综合评分，
        按评分从高到低排列。
    """
    deadline = monotonic() + seconds
    executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)

    results = []
    seen = set()

    try:
        # 首先并发请求所有 RSS 信息源。
        feeds = {
            executor.submit(fetch_feed, source["url"]): source
            for source in load_sources()
        }
        tasks = set(feeds)

        while tasks and monotonic() < deadline:
            # 等待任意一个任务完成，而不是等待全部任务。
            done, tasks = wait(
                tasks,
                timeout=max(0, deadline - monotonic()),
                return_when=FIRST_COMPLETED,
            )

            for future in done:
                try:
                    result = future.result()

                    # RSS 请求完成后，提交其中的文章处理任务。
                    if future in feeds:
                        source = feeds.pop(future)

                        for entry in result[:MAX_ENTRIES]:
                            url = entry.get("link")

                            if not url or url in seen:
                                continue

                            if monotonic() >= deadline:
                                break

                            seen.add(url)
                            task = executor.submit(
                                process_article,
                                entry,
                                source["fulltext"],
                            )
                            tasks.add(task)

                    # 文章处理完成后，保存有效结果。
                    elif result is not None:
                        results.append(result)
                        article, score = result
                        print(f"[{score:2d}/20] {article.title}")

                except Exception as e:
                    print(f"采集或评分失败：{e}")

    finally:
        # 取消尚未开始的任务，不等待正在执行的任务。
        executor.shutdown(wait=False, cancel_futures=True)

    return sorted(results, key=lambda item: item[1], reverse=True)


def generate_newspaper(
    results: list[tuple[Article, int]],
    font_path: str,
    output_path: str = "newspaper.png",
) -> Path | None:
    """
    从已完成评分的文章中选择高分文章，生成单页报纸。

    参数：
        results: 按综合评分从高到低排列的文章列表。
        font_path: 排版使用的中文字体文件路径。
        output_path: 生成的报纸图片保存路径。

    返回值：
        成功生成的报纸图片路径。
        如果没有文章能够完整放入单页报纸，则返回 None。
    """
    config = NewspaperGridLayout(
        font_path=font_path,
        search="beam",
        beam_width=16,
    )

    candidates = [article for article, _ in results]

    # 优先选择高分文章。如果无法放入单页，
    # 则逐步减少文章数量，且不截断正文。
    for start in range(len(candidates)):
        articles = candidates[start:start + MAX_ARTICLES]

        while articles:
            layouts = publish(articles, config)

            # locations 中保存了每个文章区域所在的页码。
            page_count = max(
                (i for layout in layouts for i, _ in layout.locations),
                default=-1,
            ) + 1

            if page_count == 1:
                page = compose_pages(layouts)[0]
                path = Path(output_path)
                page.save(path, dpi=(300, 300))
                print(f"报纸收录 {len(articles)} 篇文章")
                return path

            articles.pop()

    return None


def pipeline(font_path: str) -> Path | None:
    """
    执行一次完整的个人日报生成流水线。

    参数：
        font_path: 报纸排版使用的中文字体文件路径。

    返回值：
        生成的报纸图片路径。
        没有可用文章时返回 None。
    """
    start = monotonic()

    # 初始化数据库，供新增信息评分使用。
    create_tables()

    print("开始并发采集文章……")
    results = collect_articles()

    print(f"采集及评分耗时：{monotonic() - start:.2f} 秒")
    print(f"共获得 {len(results)} 篇符合要求的文章")

    if not results:
        print("没有符合要求的文章，停止生成报纸。")
        return None

    print("开始生成报纸……")
    path = generate_newspaper(results, font_path)

    if path is not None:
        print(f"报纸已保存：{path.resolve()}")
    else:
        print("没有能够完整排入单页的文章。")

    print(f"流水线总耗时：{monotonic() - start:.2f} 秒")

    return path


if __name__ == "__main__":
    pipeline(font_path="NotoSansCJK-Regular.ttc")