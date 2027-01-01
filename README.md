# 灯屿 · StoryForge 互动小说平台

一个网站提供阅读和创作功能。首页进入灯屿书房，点击「创作」打开 StoryForge 创作者中心。两个界面共用同一个 FastAPI 服务、数据库和发布快照。

## Mac 从 main 启动

先停止旧服务，备份本地数据库、上传目录和配置。在仓库根目录执行（建议 Python 3.12）：

```bash
bash start.command
```

打开 http://127.0.0.1:8000/creator ，选择「故事编辑器」和作品。默认显示剧情导图，双击剧情块进入该块时间轴。端口占用时可运行 `PORT=8765 bash start.command`。旧版根目录工具仍可用 `bash start-legacy.command`。

首次运行从 `storyforge_current/` 复制 SQLite 数据库、uploads 和已有 private 素材到 `private/storyforge/`。之后一直使用这个独立目录，不会同步旧版后续修改。请定期备份整个目录，尤其在换机器或回滚之前。AI 配置从 `backend/.env` 或环境变量读取。请勿提交密钥。

## 开发模式（使用另一套数据）

以下命令使用原整合分支的 backend 数据库和上传目录，与上面的 Mac 启动方式分开。不要按作品 ID 混合两套数据库。

建议使用 Python 3.12。首次运行时创建虚拟环境并安装依赖，已有环境可跳过。Windows 将 .venv/bin/python 换为 .venv/Scripts/python.exe。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

先停止旧的开发服务，然后只启动一个进程。

```bash
.venv/bin/python -m uvicorn backend.main:app --reload --port 8000
```

打开 http://127.0.0.1:8000/ 。如果之前用 http://127.0.0.1:8010/ 阅读，请把上面的端口改为 8010，使用同一浏览器、协议和主机名即可沿用本地书架、阅读记录和手动存档。浏览器会隔离不同端口的存储，localhost 和 127.0.0.1 也分开存储。无需同时运行两个端口。

| 页面 | 地址 |
| --- | --- |
| 发现 | / |
| 创作者中心 | /creator |
| 我的书架 | /bookshelf |
| 阅读记录 | /history |
| 我的 | /profile |
| 已发布作品详情 | /book/作品数字ID |
| 继续阅读或开始阅读 | /read/作品数字ID |

**仅限本机可信环境。** 统一入口尚无账号鉴权和作品权限控制。所有能访问该服务的人都能使用创作者 API、读写草稿及管理作品。请勿公开部署或通过公网代理统一服务。旧的 backend.reader:app 仍可单独提供只读网站，backend.creator:app 仍可供独立创作调试。

### v12.7 创作与发布

按上面任一种方式启动单个服务。创作者界面来自 main 的 76096e2，已接入同一套作品、素材和发布接口。首次启用请先备份数据库和上传目录。参考[迁移说明](docs/MIGRATION_GUIDE.md)。

1. 在故事编辑器选择作品，进入[剧情导图](docs/creator.md)。双击剧情块制作时间线，返回导图连接分支，保存并从头试玩。
2. 在作品管理点击「发布」。确认后在读者端刷新发现页。修改草稿不影响线上版本，点击「更新发布」才会替换快照。点击「取消发布」可下架作品。
3. [读者协议](docs/story-v12.7.md)支持同幕对白、五种站位和本章 Flag。作者可在故事编辑器中添加音乐和音效事件，选择有剧情的触发幕次，保存后发布。读者点右上角扬声器即可调节音乐、音效和静音。浏览器阻止自动播放时按提示点扬声器。

### 数据和配置

- 默认使用 backend/storyforge.db 和 backend/uploads/。启动时自动补齐数据库表。已有用户先阅读[迁移说明](docs/MIGRATION_GUIDE.md)。开发时建议复制数据库，启动前设置 STORYFORGE_DB 绝对路径。这个变量不会隔离上传文件。
- 手工创作和阅读无需密钥。AI 文本生成使用 backend/.env 中的 DEEPSEEK_API_KEY，自动绘图可设置 IMAGE_PROVIDER=local_comfyui 并填写本机模型名，或使用 seedream 和 ARK_API_KEY。可选透明抠图依赖 rembg 及其推理环境。ART_REVIEW=1 开启提示词确认。配置模板为 backend/.env.example。修改后重启创作者服务。
- 在作品管理中发布已保存的章节。每个非空章节应有可达的剧情正文，选项须连接同章节点。发布会包含人物资料。修改草稿后需要更新发布。取消发布会停止新的读取，已下载的内容无法收回。
- 男频、女频和题材按作品标签筛选。收藏、历史、自动进度和每部作品的一个手动存档保存在当前浏览器。阅读时点击手动存档，在详情页读取存档。更新发布后原进度和存档对新版失效。

### 模块

- backend/main.py 挂载 creator.py 和 reader.py 提供的两组 API 及站内页面。database.py 管理数据库，publication.py 生成发布快照，frontend.py 挂载页面资源，ai_pipeline.py 执行 v12.7 创作流程。
- frontend/creator 和 frontend/reader 分别维护各自的 HTML、CSS 和脚本。frontend/shared/playback.js 复用媒体轨道和选项跳转逻辑。无前端构建步骤。
- backend/compat 保存原项目独立的工作流、模型、素材生成、验证器、许可证及回归测试。没有挂载旧网页，日常运行无需启动它。兼容模块的配置模板仅供原有接口使用。
- [创作指南](docs/creator.md) · [逐文件清单及回滚](docs/inventory.md)

### 视觉与剧本生产模板（T1 / T2 / T3）

AI 一键生成已接入《StoryForge 视觉生产模板 v1.0》（规范位于 docs/templates/）：新建作品可选自动匹配或锁定 T1 晴日日常（日系赛璐璐）、T2 暗场电影（半写实厚涂）、T3 东方卷轴（工笔重彩）。角色统一为 2:3 头顶至胯部半身母版（人物占素材高 95%、头高 27%，舞台框高 93%、居中 x=50%），背景 16:9 无人物并预留中央站位带；先背景定光位再角色继承，非 CG 只显示当前焦点一人，双人同框只进关键 CG。画风、色板、光位、比例与剧本节拍由代码锁定，模型只填原著事实。参数与自测清单见 [docs/visual-templates-guide.md](docs/visual-templates-guide.md)。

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

## 时间轴编辑

[场景对象、组合、作用域和验收步骤](docs/scene-nodes.md)

在剧情导图中双击要制作的剧情块。每块从第 1 幕开始，顶部显示当前位置。用「＋ 添加」放置剧情文本、画面和声音，或插入分镜、追加空白幕、新建轨道。返回导图可管理章节、设置起点和结局。

- 点画布中的背景或人物，再点「＋ 加图片」。也可点右栏对应的加号，或选「＋ 添加 → 图片元素」。叠加图片从当前幕起，默认持续至所选素材结束，可独立编辑。图片可上传 PNG、JPG、JPEG、WebP，单张上限 25 MB。每次「添加为图层」都会生成独立的图片轨道片段。隐藏的图层仍可在时间轴上选中。删除片段不会删除上传的原件。
- 拖图片移动，拖四角缩放，拖上方圆点旋转。右栏可切换等比或自由缩放，精确输入中心坐标和尺寸（相对画布的百分比），按回车或离开输入框保存。背景可选择「铺满画布」和「移到人物后」。同组图片按层级排序，数值越大越靠前。
- 拖素材中间移动，拖两端调整范围。起止幕均计入。时间轴幕号旁的「＋」可以插入或追加节点。若要延长某条分支，在导图中把该选项改接到新块，再从新块连接原目标。已有素材跨过插入点时自动延长，位于后方的素材顺移。删除最后占用某幕的节点会收缩相应范围，仅占该幕的片段会从时间轴移除。
- CG 视频支持 MP4 和 WebM，单个上限 200 MB，编码须能在当前浏览器播放。通过「＋ 添加 → CG 视频」选择当前幕的播放节点，预览后点击「使用此视频」。同一节点只能绑定一个视频。图片的开始秒和结束秒相对每幕视频计算，开始时显示，到结束时间隐藏，留空覆盖到片尾。无视频时只按幕次计算。普通节点播完继续，选项和结局保留交互。浏览器阻止自动播放时点击视频播放键。
- 时间线播放逐幕检查构图。「从这一幕试玩」按真实剧情和选项跳转。发布后再次编辑需更新发布才会改变读者版本。
- 图片和视频原件存于 backend/private/studio/ 的作品子目录。迁移时连同数据库和 backend/uploads/ 一起备份。文件不会随 Git 同步。时间线位置和选中图层保存在当前浏览器。直接双击 HTML 不支持上传。
- 当前 AI 生成接口整部写回。检测到手动编辑时会拒绝覆盖，另建作品即可独立生成。尚未实现自动合并两版剧本。

安装开发依赖并确保 chromium 和 ffmpeg 在 PATH 中后，可在隔离数据库中运行专项测试。

```bash
.venv/bin/python -m tests.manual_studio
```
