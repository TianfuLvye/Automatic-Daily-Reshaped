# 文件阅读顺序

1. [models.pseudo](models.pseudo)：文章、来源、评分、报纸条目、反馈、热榜、节目和邮件记录。
2. [config.pseudo](config.pseudo)：用户可调整的主题、模型、权重、栏目与出报设置。
3. [app.pseudo](app.pseudo)：采集新闻、保存新闻、选择新闻、生成报纸的顺序调用。
4. [collect.pseudo](collect.pseudo)：订阅、DeepSeek 搜索、网页正文、OCR 和视频转写。
5. [storage.pseudo](storage.pseudo)：十张业务表、文章去重、选稿保存和刊登事务。
6. [selection.pseudo](selection.pseudo)：LangChain 评分、跨期评分复用、事件归并与 CP-SAT 选稿。
7. [publication.pseudo](publication.pseudo)：配图、分页、导出、结果检查和邮件发送。
8. [tests.pseudo](tests.pseudo)：需要运行的真实功能测试。

实现代码使用四个业务目录 `collect/`、`storage/`、`selection/`、`publication/`，根目录提供 `app.py`、`config.py`、`models.py`，测试放在 `tests/`。模块内部按具体代码职责划分文件。

`record` 表示数据字段，`table` 表示数据库表。数据列表和分组可在内存中直接传递。Article 的同一 identity 表示同一篇新闻，每条记录保存一种不可变正文，历史报纸通过 article_id 读取实际刊登的内容。

官方接口依据：[DeepSeek Search 与 Fetch](https://api-docs.deepseek.com/guides/search/)、[DeepSeek OCR](https://api-docs.deepseek.com/guides/ocr/)、[LangChain 结构化输出](https://docs.langchain.com/oss/python/langchain/models#structured-output)、[OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver)。
