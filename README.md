# Automatic Daily 参考实现

Automatic Daily 是一条自动化日报流水线：优先使用 RSS、公开 API 及允许自动访问的信息源，经过筛选、抽取、排序与排版，生成适合日常阅读的多栏报纸 PDF。版式参考传统英式大报的多栏版式与信息层级；仓库中的 Sample PDF 仅用于展示生成效果，并保留原文来源链接。

## 部署

一条命令拉起主程序、DailyHotApi、RSSHub、Redis:

```bash
cp .env.example .env
docker compose up -d --build
docker compose logs -f automatic-daily
```

`./data` 和 `./config` 挂在容器外。`docker compose down` 再 `up` 不会丢库、不会丢已出的报纸。

本机 `uv run main.py …` 仍打 `127.0.0.1:6688` / `:1200`。不要和容器里的 `serve` 叠跑两份调度——调试前先 `docker compose stop automatic-daily`。

公众号另叠 WeWe:

```bash
docker compose -f docker-compose.yml -f docker-compose.wewe-rss.yml up -d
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

## 验收测试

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

依赖:`numpy`、`PyYAML`、`httpx`、`feedparser`、`newspaper-layout`、`playwright` 等(见 `pyproject.toml`)。排版需要本机 Chromium：`uv run playwright install chromium`，或设置 `CHROMIUM_PATH`。

## 已实现

| 模块 | 功能 | 说明 |
|---|---|---|
| core/schema.py | 0 | Item 契约、URL/标题归一化、时区强制 |
| core/store.py | 0/1/6 | 幂等入库、WAL、快照、蹿升检测、健康度 |
| core/base.py | 0/6 | Collector 契约、失败隔离安全壳 |
| core/registry.py | 1/3/4 | 从 sources.yaml 实例化热榜网 + RSS + 定向采集 |
| collectors/hotlist_generic.py | 1 | DailyHotApi 通用热榜采集器 |
| collectors/rss_generic.py | 3 | 通用 RSS / RSSHub 采集器 |
| console/ | — | 本机订阅台：粘贴链接改 YAML（`main.py console`） |
| collectors/targeted_xhs.py | 4 | 子进程调 MediaCrawler,jsonl → Item |
| enrich/extract.py | 5 | trafilatura 正文抽取、缓存、质量降级 |
| scheduler/run.py | 6 | APScheduler:撒网 interval + 早晚 cron |
| pipeline/health.py | 6 | 24h 从未成功 / 产出骤降 / 库水位 |
| pipeline/edition.py | 6 | 出报、版面隔离、used_in |
| render/health.py | 6 | 报纸最后一页「系统体检」 |
| render/hotlist.py | 1 | 今日新上榜 Top 20 → hotlist.md |
| render/subscriptions.py | 3 | 订阅更新 → subscriptions.md |
| pipeline/keyword.py | 2 | must/any/exclude/weight/sections/aliases + filter_matched |
| config/keywords.yaml | 2 | ≥5 组关键词（财经/政经/AI） |
| docker-compose.yml | 采集/调度 | 全家桶:Automatic Daily + DailyHot + RSSHub + Redis |
| docker-compose.wewe-rss.yml | 3.4 | 可选 WeWe RSS（公众号 → RSS） |
| pipeline/dedup.py | 7 | SimHash + 鸽笼分桶 + 语义聚类 + 事件折叠 |
| pipeline/score.py | 7 | 多簇兴趣画像、对数正态长度分、探索、MMR |
| pipeline/embed.py | 7 | 汉字 n-gram TF-IDF,SQLite 存向量 |
| pipeline/critic.py | 7 | 批判性思考评委(启发式 / 可选 LLM) |
| pipeline/rank.py | 7 | 两阶段召回,接入 produce_edition |
| pipeline/golden.py | 7 | 黄金集 ≥50、画像拟合 |
| render/ranked.py | 7 | 头版 / 深度 / 今日一问 |
| render/edition_to_articles.py | 8 | 期次目录 → articles.json |
| render/edition_to_client.py | 8 | 期次目录 → 移动端 edition.json |
| render/newspaper.py | 8 | newspaper-layout v0.4 → HTML + PDF |
| render/newspaper_templates/ | 8 | **Broadsheet / Newspaper Template** |
| notify/ | 9.1 | 通道选择 + SMTP(摘要正文,PDF 附件) |
| Dockerfile / docker-compose.yml | 部署 | 全家桶:Automatic Daily + DailyHot + RSSHub + Redis |

## 仍待实现

- 直播抓取:本机扫码 MediaCrawler + 填写 `targeted.creator_id`(fixture 路径已验收)
- 运行完善:90 天归档、磁盘水位告警;Telegram / 飞书提醒
- 知乎收藏夹 id 填进 `config/golden.yaml` 后 `golden --refresh`,用你的真收藏替换冷启动 seed
- 配 `FISHNET_LLM_API_KEY` 后评委从启发式切到 LLM(每期仍 ≤150 次,用 Flash 文本模型);头版综述也会走 Flash;配图挑选走 Visual。`FISHNET_*` 是兼容性的环境变量前缀。
- 读书滴灌（章节列表复用 `core/drip.py`）
