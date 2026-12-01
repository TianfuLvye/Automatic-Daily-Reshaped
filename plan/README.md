# 重构计划和伪代码

先看 [重构计划](refactor.md)，了解准备怎样修改项目。再看 [数据类型](domain.pseudo)，了解文章、评分和每期报纸分别保存哪些信息。

每个 `.pseudo` 文件对应重构后的一个目录，写出这个目录处理什么事情、接收什么数据、返回什么结果。开头列出的 `.py` 文件名，是以后编写代码时的文件划分。`record` 表示一种数据结构，`enum` 列出可选值，`service` 把相关操作放在一起。具体怎样请求网页、调用模型和生成 PDF，用几行注释说明。

- [domain.pseudo](domain.pseudo) 对应 `domain/`，定义其他目录需要使用的数据类型。
- [config.pseudo](config.pseudo) 对应 `config/`，读取配置，检查配置有没有写错。
- [infrastructure.pseudo](infrastructure.pseudo) 对应 `infrastructure/`，请求网页、调用模型、识别语音和读写文件。
- [sources.pseudo](sources.pseudo) 对应 `sources/`，管理订阅，从各个平台取得原始内容。
- [content.pseudo](content.pseudo) 对应 `content/`，提取正文、准备图片，把视频转成文章。
- [selection.pseudo](selection.pseudo) 对应 `selection/`，给文章评分，选择稿件并安排栏目。
- [publication.pseudo](publication.pseudo) 对应 `publication/`，生成一期报纸，检查内容，再记录哪些文章已经刊登。
- [delivery.pseudo](delivery.pseudo) 对应 `delivery/`，发送邮件并记录发送结果。
- [storage.pseudo](storage.pseudo) 对应 `storage/`，定义数据库表，提供其他目录需要的查询和保存操作。
- [interfaces.pseudo](interfaces.pseudo) 对应 `interfaces/`，把命令行、管理页面和定时任务连接到上面的功能。
- [migrations.pseudo](migrations.pseudo) 对应 `migrations/`，修改数据库结构，把现有数据转换成新的格式。
- [tests.pseudo](tests.pseudo) 对应 `tests/`，说明各部分需要怎样测试。

现有报纸模板放进 `publication/templates/`，转写提示词放进 `content/prompts/`，管理页面的静态文件放进 `interfaces/static/`。`pyproject.toml`、`uv.lock`、Docker 配置和程序入口留在项目根目录。运行数据放在 `data/`，中间文件放在项目自己的 `tmp/`，Git 已经忽略这两个目录。
