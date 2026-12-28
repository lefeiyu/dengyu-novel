# 灯屿 · StoryForge 互动小说平台

创作者在私有工作台中导入、编辑和发布故事。读者书房只读取已发布的快照。两个服务共享同一 SQLite 文件，各自只提供自己的页面和共用播放器脚本。

## 从仓库根目录启动

建议使用 Python 3.12。在 macOS 或 Linux 中运行以下命令。Windows 可用 .venv/Scripts/python.exe 替换 .venv/bin/python。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.creator:app --port 8000
```

在第二个终端进入同一目录。

```bash
.venv/bin/python -m uvicorn backend.reader:app --port 8010
```

| 产品端 | 本机入口 | 检查方式 |
| --- | --- | --- |
| 创作者中心 | http://127.0.0.1:8000/ | GET /api/health 返回 ok 为 true |
| 折页书房 | http://127.0.0.1:8010/ | GET /api/reader/works 返回数组，未发布时为空 |

两端可单独启动。创作者端没有身份鉴权并提供上传目录，仅供本机可信用户使用。只允许对外代理读者端。切勿公开仓库中的数据库或小说文件。

### v12.7 创作与发布

从仓库根目录启动以上两个服务。创作者界面来自 main 的 76096e2，已接入同一套作品、素材和发布接口。首次启用请先备份数据库和上传目录。参考[迁移说明](docs/MIGRATION_GUIDE.md)。

1. 进入故事编辑器，打开「时间线视图」，可新增幕次、轨道、拖动片段并试玩。关闭剪辑台后确认保存成功。
2. 在作品管理点击「发布」。确认后在读者端刷新发现页。修改草稿不影响线上版本，点击「更新发布」才会替换快照。点击「取消发布」可下架作品。
3. [读者协议](docs/story-v12.7.md)支持同幕对白、五种站位和本章 Flag。作者可在故事编辑器中添加音乐和音效事件，选择有剧情的触发幕次，保存后发布。读者点右上角扬声器即可调节音乐、音效和静音。浏览器阻止自动播放时按提示点扬声器。

### 数据和配置

- 默认使用 backend/storyforge.db 和 backend/uploads/。启动时自动补齐数据库表。已有用户先阅读[迁移说明](docs/MIGRATION_GUIDE.md)。开发时建议复制数据库，在两个终端设置相同的 STORYFORGE_DB 绝对路径。这个变量不会隔离上传文件。
- 手工创作和阅读无需密钥。AI 文本生成使用 backend/.env 中的 DEEPSEEK_API_KEY，自动绘图可设置 IMAGE_PROVIDER=local_comfyui 并填写本机模型名，或使用 seedream 和 ARK_API_KEY。可选透明抠图依赖 rembg 及其推理环境。ART_REVIEW=1 开启提示词确认。配置模板为 backend/.env.example。修改后重启创作者服务。
- 在作品管理中发布已保存的章节。每个非空章节应有可达的剧情正文，选项须连接同章节点。发布会包含人物资料。修改草稿后需要更新发布。取消发布会停止新的读取，已下载的内容无法收回。
- 男频、女频和题材按作品标签筛选。收藏、历史、自动进度和每部作品的一个手动存档保存在当前浏览器。阅读时点击手动存档，在详情页读取存档。更新发布后原进度和存档对新版失效。

### 模块

- backend/creator.py 和 backend/reader.py 为两个 ASGI 入口。database.py 管理数据库，publication.py 生成发布快照，frontend.py 挂载页面资源，ai_pipeline.py 执行 v12.7 创作流程。
- frontend/creator 和 frontend/reader 分别维护各自的 HTML、CSS 和脚本。frontend/shared/playback.js 复用媒体轨道和选项跳转逻辑。无前端构建步骤。
- backend/compat 保存原项目独立的工作流、模型、素材生成、验证器、许可证及回归测试。没有挂载旧网页，日常运行无需启动它。兼容模块的配置模板仅供原有接口使用。
- [创作指南](docs/creator.md) · [逐文件清单及回滚](docs/inventory.md)

## 自动验证

以下命令在仓库根目录执行。浏览器测试使用 Linux 或 macOS，已有 chromium 命令可跳过浏览器安装。

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest tests.test_story_integrity
.venv/bin/python -m tests.pipeline
.venv/bin/python -m tests.browser
.venv/bin/python -m unittest discover -s backend/compat
```

pipeline 用固定模型响应验证创作流程中的模型角色调用、数据库写入和发布，不调用在线服务。browser 使用临时目录、空库和动态端口，覆盖导入、角色和剧情编辑、预览、发布、阅读、分支、收藏、存读档、下架和入口隔离。
