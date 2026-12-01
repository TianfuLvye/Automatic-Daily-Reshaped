# Automatic Daily 参考实现

Automatic Daily 是一条自动化日报流水线。它使用 RSS、公开 API 及允许自动访问的信息源，经过筛选、抽取、排序与排版，生成适合日常阅读的多栏报纸 PDF。报纸的版式参考了传统英式大报的板式。

## 部署

一条命令拉起主程序、DailyHotApi、RSSHub、Redis:

```bash
cp .env.example .env
docker compose up -d --build
docker compose logs -f automatic-daily
```



## 环境

```bash
uv sync
docker compose up -d dailyhot rsshub redis
# docker compose up -d --force-recreate rsshub
# docker compose -f docker-compose.yml -f docker-compose.wewe-rss.yml up -d
```

## 常用命令

```bash
uv run main.py collect --only-hotlist
uv run main.py collect --only-rss
uv run main.py collect --only-targeted
uv run main.py collect
uv run main.py enrich --limit 20
uv run main.py transcript BV19d4y1D7n3
uv run main.py render --edition am
uv run main.py pdf --edition 2026-08-26-am
uv run main.py client
uv run main.py client --export-only
uv run main.py push --dry-run
uv run main.py push --edition 2026-09-01-pm
uv run main.py health
uv run main.py serve
uv run main.py console
uv run main.py golden
uv run main.py ab --kind am
uv run main.py feedback --edition DATE-am --n 1 --label 1
uv run main.py stats
uv run main.py render --section hotlist
uv run main.py render --section subscriptions
uv run main.py render --section all
```

## 测试

```bash
uv run python -m tests.test_all
uv run python -m tests.test_hotlist
uv run python -m tests.test_keywords
uv run python -m tests.test_rss
uv run python -m tests.test_targeted
uv run python -m tests.test_extract
uv run python -m tests.test_transcript
uv run python -m tests.test_drip
uv run python -m tests.test_scheduler
uv run python -m tests.test_ranking
uv run python -m tests.test_render
uv run python -m tests.test_notify
uv run python -m tests.test_client

uv run python -m tests.test_hotlist_endurance --hours 6

uv run python -m tests.test_hotlist_endurance --minutes 3 --interval 60
```
