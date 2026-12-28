# StoryForge 创作者中心（故事编辑器版）

## v12.7 时间线自由编排升级

在 v12.6 通用轨道时间线基础上，进一步改为“独立幕次 + 通用轨道”的剪辑台：

- **幕次独立于剧情节点数量**：新增 `chapter.timelineColumnCount`，可以先添加空白幕，再把节点拖进去；删除幕后，后续幕次左移，删除幕中的内容并入相邻幕，不会直接丢弃。
- **剧情节点统一位置字段**：新增可选 `node.timelineCol`（从 0 开始），与 `node.lane` 一起决定节点所在的幕和轨道；保存时仍保留原有 `nodes` 数组结构，播放器按幕次位置排序播放。
- **所有片段都显示为独立可拖动项**：取消同一格超过 4 个节点时的「＋N」折叠，避免被折叠的节点无法拖动。
- **鼠标/触控笔拖动**：改用 Pointer Events 统一处理鼠标/触控笔拖动，避免原生 HTML5 拖放对嵌套按钮、图片和窄片段的限制；拖到任意轨道、任意幕次后立即保存。
- **轨道增删**：顶部添加轨道；每条轨道标签上的「−」删除该轨道，轨道内节点并入相邻轨道，其余轨道自动上移。
- **幕次增删**：顶部「＋ 添加幕」增加空白列；每列幕号右上角「×」删除该列。删除时内容并入前一列（第一列则并入新的第一列），其余幕次左移。
- **播放器同步**：背景、人物、音乐和音效按节点的 `timelineCol` 对应幕次读取，避免时间线位置与素材触发位置脱节。

### v12.7 操作说明

1. 打开作品 → 进入章节 → 点击「时间线视图」。
2. 点击「＋ 添加幕」先创建空白列；点击「＋ 添加轨道」创建新行。
3. 拖动任意可见片段到目标格子。节点可以跨轨道、跨幕次移动；同一格允许放多个节点。
4. 点击幕号切换上方预览；双击背景/人物/音频片段可调整覆盖幕数。
5. 删除幕或轨道前会弹出确认提示；删除幕会合并内容，不会静默清空该幕素材。

**数据兼容说明：** 旧作品没有 `timelineCol` 和 `timelineColumnCount` 时，会按旧节点数组顺序自动初始化；新字段保存在故事 JSON 中，不需要数据库迁移。建议升级前备份作品数据。


本版本在故事编辑器版基础上，新增按作品组织的人物设定与角色资料编辑器。

## v12.6 时间线剪辑台（通用轨道 / 剪映式）

进入故事编辑器后点章节标题旁的「▦ 时间线视图」即可打开。它不是"台词一行、背景一行、人物一行"的固定表格，而是**剪映式通用轨道**：

- **每一列 = 一幕**（一个剧情节点），横向可无限滚动。
- **每一行 = 一条轨道**，轨道本身没有名字、没有类型，只是容器。
- **节点自己带类型**：台词节点 / 旁白节点 / 选项节点 / 背景节点 / 人物节点 / 音乐节点 / 音效节点。编辑器识别类型后自动决定它在画面里的位置——背景铺在背后、人物立绘按站位（左/中左/中/中右/右，说话者高亮、最多 3 人自动上镜）落位、台词落在下方对话框、音乐进入这一幕自动播放、音效进入这一幕响一次。
- 同一格里可以叠多个节点（比如一幕同时登场 6 个人），超过 4 个会自动折叠成「＋N 个节点」（悬停可看名单）。

### 怎么用

| 想做的事 | 操作 |
| --- | --- |
| 看某一幕 | 点这一列任意一格（幕号、台词、背景、人物任意一个都行）→ 上方预览与右侧「这一幕的构成」立刻切到那一幕 |
| 把节点放到别的轨道 | 按住节点往另一条轨道的某一列拖，松手即落位：台词节点换列 = 重排剧情顺序，背景/人物节点换列 = 改它从第几幕开始，音乐/音效节点换列 = 改它在第几幕触发 |
| 改人物站位 | 点人物节点上的「自动 / 左 / 中左 / 中 / 中右 / 右」小徽标即可轮换；添加人物节点时弹窗里也能直接选站位 |
| 新建节点（剪映式吸附） | 点顶部「＋ 添加节点」或轨道左侧的 ＋ → 选「台词节点 / 旁白节点 / 互动选项 / 背景节点 / 人物节点 / 音乐节点 / 音效节点」→ 一个幽灵节点会跟着鼠标走，**移到哪一行哪一列，那一格就高亮，单击即落位**（右键或 Esc 取消）。台词/旁白/选项直接打开编辑窗并插到该幕；背景/人物/音乐/音效会接着弹出素材窗，且已经预置好「从第几幕开始」与所在轨道 |
| 该格已有节点怎么办 | 落位那一刻，**原位置的素材节点自动整体下移一条轨道**（下一轨也占着就继续往下找空轨）；台词/旁白/选项因为是「一列=一幕」，落位会插到该幕之前、后面的幕整体右移 |
| 右键菜单 | 在任意节点上点右键：**🗑 删除 / ⓘ 属性 / ✎ 编辑节点**。属性卡会写明它是什么节点、在游戏画面的哪个位置（如「人物层：站位『左』，高 74%」「最底层：铺满整个画面」）、在第几轨道第几幕、用的是什么素材 |
| 加轨道 | 顶部按钮「＋ 添加轨道」（就在「＋ 添加节点」右边），每点一次多一条空轨道（写进 `chapter.laneCount`，随故事一起保存） |
| 改覆盖幕数 | 双击背景 / 人物 / 音乐 / 音效节点，填覆盖多少幕 |
| 编辑台词 | 台词格右上角 ✎，保存后剪辑台自动刷新、仍停在那一幕 |
| 删除 | 节点右上角 × |
| 连着看 | ▶ 播放 每 1.5 秒走一幕（可暂停）；⏮ / ◀ / 下一幕 ▶ 单步 |
| 直接试玩 | 「▶ 从这一幕试玩」以当前幕为起点打开正式游玩预览，试玩中**点画面任意处**即可到下一幕 |

### 引擎侧同步改造

- 剪辑台不再依赖 `backgroundTracks / characterTracks / bgmTracks / sfxTracks` 的"轨道名"，改为读取每条片段的 `lane`（第几条轨道）+ `startIndex / duration`；缺 `lane` 时按类型自动落到默认轨道（剧情 0 / 背景 1 / 人物 2 / 音乐·音效 3）。
- AI 生成时由 `ai_pipeline.assign_lanes()` 统一编排：每章节点写 `lane`、每条素材片段写 `lane`，自检结果新增 `media_audit.lanes_assigned`。所以 AI 生成的新作品一打开剪辑台，就是同样的通用轨道形态，可以直接拖。
- 数据模型没有变化（仍旧是节点数组 + 四类轨道数组），`lane` 是新增的可选字段，旧作品照常打开。

### 维护提示

剪辑台代码以 `storyforge_creator_center.html` 内**第二段 `<script>`** 为准；可维护源码副本是同目录 `_ts_studio2.js`，改完跑 `python _tmp_scripts/_patch_mod.py` 重新注入（并用 `node --check _tmp_scripts/_js_mod.js` 校验）。右键菜单、吸附落位、下推、属性卡都在这个模块里；素材落位的下推由模块暴露的 `window.__tsPushDown(lane, start, dur)`，主脚本 `saveMediaTrack / saveAudioTrack` 入轨前会调用它。它通过主脚本暴露的 `window.__sf` 读取编辑器内部状态（`storyData / storyScenes / activeStoryWork / activeChapterId` 都是 `let`，外部脚本读不到），并 wrap 了 `renderStoryEditor` 以便任何保存后自动刷新。

## 运行方式一：直接双击 HTML（本地体验）

1. 解压 ZIP。
2. 双击 `storyforge_creator_center.html`，使用 Chrome 或 Edge 打开。
3. 点击左侧「故事编辑器」或创作中心里的「故事编辑器」快捷入口。
4. 在弹窗中选择一部作品；如果还没有作品，可以先创建作品。
5. 进入故事编辑器后，在左侧切换章节，在上方添加场景、旁白、角色对话、互动选项或结局节点。
6. 点击节点卡片上的「编辑」填写内容；互动选项可以连接到本章节已有的其他节点。
7. 点击右上角「保存故事」。

本地模式下：
- 作品资料保存在浏览器 localStorage。
- 场景原文件保存在浏览器 IndexedDB。
- 每部作品的章节、剧情结构和人物资料单独保存在 localStorage。
- 角色立绘与表情图片以图片数据保存在对应作品的故事数据中；为避免浏览器存储空间不足，主立绘限制 1.2MB，单张表情图限制 350KB，单个角色图片总量限制约 2.6MB。
- 数据只属于当前浏览器和当前电脑；清理浏览器数据、更换浏览器或电脑可能导致数据不可用。

## 运行方式二：Python 后端模式

在解压目录打开终端，运行：

```bash
python -m pip install fastapi uvicorn python-multipart openai
python -m uvicorn app:app --reload
```

浏览器访问 `http://127.0.0.1:8000`。

后端模式使用 SQLite 保存作品和故事结构；章节、剧情节点、人物资料及立绘数据统一保存在 `work_stories` 表中，并按作品 ID 独立保存。场景原文件保存在 `uploads/scenes/`。

## 故事编辑器功能

- 点击「故事编辑器」后先弹出作品选择窗口，显示作品封面、名称、标签和简介。
- 每部作品拥有独立的章节目录和剧情时间线。
- 支持添加、切换、重命名章节。
- 支持五类节点：场景切换、旁白、角色对话、互动选项、结局。
- 节点可以编辑标题、说话角色、正文内容，并关联场景管理中的场景素材。
- 互动选项至少包含两个选项；每个选项可连接到本章节的目标节点。可以先添加节点，再回头编辑选项目标。
- 时间线显示节点顺序、类型、内容、关联场景和选项连接目标。
- 支持删除节点；删除节点时会清空指向该节点的选项目标，避免保留失效连接。
- 支持手动保存；新增章节和节点编辑后也会自动尝试保存。

## 场景素材支持

- 图片：PNG、JPG、JPEG、WebP、GIF、BMP。
- 像素美术源文件：Aseprite `.ase`、`.aseprite`。源文件可以保存和管理，但网页不解析 Aseprite 专有格式；如需剧情中预览，请同时导出 PNG。
- 单个场景文件最大 20MB；一次最多导入 50 个文件。

## 当前功能边界

- 当前故事编辑器是可视化剧情结构编辑器，不是完整的游戏运行引擎。
- 普通节点按时间线顺序排列；选项节点记录分支目标，但目前还没有自动布局的自由拖拽式流程图、条件变量、变量判定、分支自动汇合和可玩预览。
- 小说正文解析、AI 自动拆章、人物提取、自动生成互动分支仍属于后续开发内容。
- 目前场景素材可以关联到故事节点；人物立绘已可在人物设定模块中管理，但还没有在剧情播放运行器中渲染和切换。音乐音效和完整视觉小说播放器也尚未接入。
- AI 封面生成与角色/场景图片共用 `ARK_API_KEY`（Seedream）；直接双击 HTML 模式不能调用该接口。

## 人物设定功能说明

- 人物资料字段：名称、角色定位、年龄、称谓、人物设定、人物关系、语言风格、代表性台词。
- 视觉资产：主立绘和多张命名表情图。支持 PNG、JPG、WebP。
- 对话表现：柔和圆角、经典描边、思绪气泡三种对话框；极简、红色绶带、星形点缀三种姓名装饰；可设置角色名称颜色。
- 编辑方式：人物库中点击角色卡片可再次编辑；支持删除角色。
- 与故事编辑器衔接：编辑角色对话节点时，角色名称输入框会提示当前作品已有角色。

## 参考的成熟视觉小说编辑器设计

本功能借鉴了 TyranoBuilder 的角色管理器与多表情图片导入方式，以及 Ren'Py 的角色名称/颜色和角色表情关联思路；对话框预览则采用可视化预设，便于不写代码的创作者使用。当前是角色资产和样式配置工具，尚未在游戏运行器中实现真实的立绘切换、动态表情播放或不同角色对话框的最终渲染。

## AI 一键生成（五 Agent 工作流）

在新建作品或导入小说窗口勾选「AI 一键生成互动小说游戏」，上传小说并选择制作范围、改编程度和美术风格。提交后会创建后台任务，进度窗口会显示每个阶段。生成结果会写入当前作品的 `work_stories`、`work_characters` 和 `scenes` 数据表。

### 五个 Agent 与模型

| Agent | 职责 | 文字模型/服务 | Key |
|---|---|---|---|
| 1 小说理解师 | 分段阅读、人物档案、世界观、事件和原著证据 | DeepSeek Flash | `DEEPSEEK_API_KEY` |
| 2 剧本改编师 | 章节、旁白、对白、选项和分支节点 | DeepSeek Flash | 同一个 `DEEPSEEK_API_KEY` |
| 3 游戏导演 | 镜头、人物位置、表情、动作、转场及对白润色 | DeepSeek Flash | 同一个 `DEEPSEEK_API_KEY` |
| 4 AI 美术总监 | DeepSeek 编写统一美术提示词；Seedream 生成角色立绘、地点背景图 | DeepSeek Flash + Seedream 5.5 | `DEEPSEEK_API_KEY` + 可选 `ARK_API_KEY`（图片服务） |
| 5 游戏工程师 | DeepSeek QA 检查 + 确定性数据组装 | DeepSeek Flash | 同一个 `DEEPSEEK_API_KEY` |

五个 Agent 的文字任务共用一个 DeepSeek Key、一个模型名称和一个 Base URL。当前默认模型 ID 为 `deepseek-flash`，默认关闭 thinking 以控制成本；可在 `.env` 中打开。模型名称和接口能力以 DeepSeek 官方文档为准。图片生成是独立能力，仍需单独的 ARK/Seedream Key；没有图片 Key 时，文字剧情、人物资料和节点仍可生成，只跳过图片文件生成。

### 配置 API Key

1. 复制 `.env.example` 为 `.env`，至少填写 `DEEPSEEK_API_KEY`。程序会自动读取 `.env`。
2. 如果还希望自动生成封面、人物立绘和场景背景，再填写 `ARK_API_KEY`；它是图像服务 Key，不是第二个文字模型 Key。
3. 不要把 Key 写进 HTML、前端 JavaScript、Git 仓库或发给其他人。
4. 安装依赖并启动服务：Windows PowerShell 示例：

```powershell
Copy-Item .env.example .env
# 用记事本打开 .env，至少填写 DEEPSEEK_API_KEY；图片生成可选填写 ARK_API_KEY
notepad .env
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

`.env` 只保存在你的本地项目目录，切勿提交到公开仓库。升级步骤另见 `MIGRATION_GUIDE.md`。

### 当前 AI 工作流边界

- 目前支持 TXT、MD、DOCX、可提取文本的 PDF；扫描版 PDF 尚未接 OCR。
- 为控制成本，单次最多处理 40 个章节/文本片段；单次最多生成 12 个角色立绘和 12 张地点背景。图片生成需配置 `ARK_API_KEY`，没有该 Key 时仍可生成文字剧情和人物档案。封面、人物立绘和地点背景均使用这一图像服务 Key。
- Seedream 5.5 当前为图片主通道。Qwen Image 3.0 Pro 已列入后续图像编辑/备用适配计划，但本版本尚未接入其单独 API。
- 当前图片为每个角色一张基础立绘、每个地点一张基础背景；表情差分、服装差分、角色一致性参考图和局部重绘需要下一阶段增强。
- `work_characters` 是人物结构化数据库，`scenes` 是按作品归属的背景资源库；故事编辑器仍读取 `work_stories.story_json` 中的角色与剧情副本，以兼容现有编辑功能。
- AI 生成属于异步后台任务；若服务进程退出，当前任务不会自动续跑。正式部署前应将任务队列升级为持久化 Worker（如 Celery/RQ）并增加断点续跑、成本预算、取消任务和审核状态。
- 首次建议只生成第一章。AI 输出需要创作者审核，不能把模型判断的原著出处视为绝对准确。


## v8 文字优先模式与进度显示改进

- ARK_API_KEY 是可选配置。未填写时，五个文字 Agent 仍会继续运行，包含小说理解、人物/地点资料、互动剧本、演出设计、美术提示词、QA 与入库。
- Agent 4 的美术提示词由 DeepSeek 生成，不再依赖 ARK Key。ARK Key 只负责把提示词真正绘制成图片。
- 已配置 ARK Key 但图片服务调用失败时，单张图片会被跳过并记录警告，不会因此中断剧情、人物资料和 QA 流程。
- 进度窗新增“可选图片生成”阶段，并显示当前 Agent 的具体任务和子任务；无 ARK Key 时会明确标记为“已跳过可选步骤”。
- 进度卡片使用固定的高对比文字颜色，避免受主题变量影响出现文字发黑/发灰而难以阅读。
- 完成结果会区分图片已生成、部分图片失败、未配置图片 Key 三种情况。

推荐：首次测试只填写 DeepSeek Key，不填写 ARK_API_KEY。先确认小说理解、人物档案和剧情 JSON 均能正常生成；之后再单独接入图片服务。


## v9：互动小说游玩预览与三轨编辑器

- 创作中心「预览作品」可选择作品并进入全屏播放器；作品管理列表也有「预览」入口。
- 故事编辑器右上角「游玩预览」可直接运行当前作品/章节。
- 播放器支持旁白、角色台词、互动选项、选项目标跳转和结局节点。
- 无背景图片时使用纯黑画面；无人物立绘时不显示人物图片，不阻止剧情播放。
- 故事编辑器保留剧情主轨，并新增背景图片轨道、人物图片轨道。图片轨道节点可设置起始剧情节点与持续节点数；持续长度可在轨道卡片中修改。
- 同一时间段允许多个背景/人物图片节点同时存在；多张背景素材会在画面中并排铺开，多个角色立绘会同时显示。
- 新字段保存在每章 `backgroundTracks` 与 `characterTracks` 中；旧故事数据会在打开编辑器时自动补充空轨道数组，不需要手工迁移。

### 轨道数据结构

每个图片轨道节点包含 `id`、`assetId`、`startIndex`、`duration`。`startIndex` 从 0 开始，`duration` 表示连续覆盖的剧情节点数量。背景素材引用场景库素材 ID；人物素材引用当前作品角色 ID。

### 预览说明

预览是本地浏览器中的真实交互式播放器，不是视频导出。玩家可以逐段推进剧情，并在选项节点选择分支；选择配置了 `targetId` 的选项会跳转到对应节点。未配置目标的选项会继续到下一个剧情节点。当前版本按章节运行，章节结束后显示本章结束页。


## v10：剧本式改编升级

本版本重点修复「把小说段落直接塞进旁白」的问题。Agent 2 改为三段式编剧流程：
1. 剧情总编：抽取关键事件、因果、人物目标和悬念；
2. 分场编剧：按戏剧目的规划场景、动作、出场人物和信息；
3. 视觉小说编剧：生成场景节点、短旁白、对白、互动选择和演出提示。

随后执行旁白长度、选项目标和差异反馈检查；发现结构性错误时进行一次定向修订。编辑器中会显示每章的场景数、剧情事件数、节点类型统计和检查警告。

重要说明：模型 API 输出仍可能有创作偏差，自动检查不能代替作者审稿。建议先用第一章测试，确认后再处理整本小说。旧版数据库与 uploads 可按迁移说明复制；请先备份。


## v11 JSON 输出容错修复

如果视觉编写阶段出现 `Expecting ',' delimiter` 等 JSON 解析错误，通常表示模型返回的 JSON 中出现未转义引号、控制字符或截断。v11 增加 `json-repair` 容错解析，并在无法修复时把对应阶段的原始模型响应保存到 `debug_llm/`，同时在任务错误中标注阶段、行列和字符位置。

升级依赖：
```powershell
python -m pip install -r requirements.txt
```

图片生成仍为可选步骤。单张角色或背景图片生成失败会记录到 `image_warnings` 并继续完成文字流程；没有 `ARK_API_KEY` 时直接跳过图片生成。


## v12：剧情完整性引擎与状态分支

本版本在 v11 原项目上增量升级，保留五 Agent、DeepSeek 单 Key、可选 Seedream 图片生成、SQLite 作品数据、三轨素材编辑器和互动播放器。

### 新增：Story Integrity Engine

- 每个剧情节点保留 `source_type`、`source_quote`、`beat_id`，并增加标准化 `provenance`：`ORIGINAL`（原著保留）、`EXPANDED`（改编/扩写）、`INVENTED`（AI 新增）、`AUTHOR_EDITED`（作者修改）。同时增加 `provenance_status` 与 `source_ref`（章节、段落、引文），支持定位核验。
- 自动检查原文引文是否能在对应章节中匹配，标记不匹配内容供作者核对；不会把语义相似误判成已验证。
- 六层检查覆盖结构、原著溯源、人物一致性、主线/时间线覆盖、因果风险、互动分支；检查空对白、过长旁白、未知说话者、地点资料缺失、人物关系对象缺失、关键事件未映射、无效选项目标、重复分支目标、不可达节点、意外循环和非法 Flag 格式。
- 生成后保存 `story.integrity` 报告；编辑器可查看状态、错误、警告和原文引证核验统计。
- 编辑器提供「运行完整性检查」按钮。检查使用本地原著文件重新建立章节文本索引，不把原文上传给额外服务。
- 检查报告是可解释的风险提示，不会自动篡改原著事实；需要作者确认后再修改。

### 新增：Flag 条件分支

- 每个选项可以配置 `conditions.requiresFlags` 和 `conditions.forbiddenFlags`，控制选项是否可见。
- 每个选项可以配置 `effects.setFlags` 和 `effects.clearFlags`，在玩家选择后更新剧情状态；编辑器提供四类 Flag 输入框。
- Flag 使用 `snake_case` 名称，例如 `trust_baimu`、`found_letter`。
- 播放器执行条件判断和状态变化；原有不带条件/效果的选项继续按旧逻辑运行。
- 旧作品在读取/保存时自动补齐空条件和效果字段，不需要重建项目。

### 数据兼容与验证

- 故事 JSON 版本升级到 v4；新增字段均采用向后兼容的默认值，不删除旧字段。
- 新增 API：`POST /api/works/{work_id}/integrity-check`。
- 新增 `story_integrity.py` 确定性检查模块。
- 标准库测试：在项目目录运行 `python -m unittest discover -s tests -v`。
- Python 后端模式下可使用完整性检查；直接双击 HTML 的离线模式保留原有编辑和预览功能，但不提供服务器端完整性检查。

### 升级注意

请先关闭旧版 StoryForge。把旧版 `.env`、`storyforge.db` 和 `uploads/` 复制到本版本项目目录；不要覆盖本版本的 Python/HTML 源码。API Key 只放在本地 `.env`，不要上传或写入前端。首次启动前执行 `python -m pip install -r requirements.txt`。


## v12.1 音乐与音效轨道

故事编辑器新增两条音频事件轨道：
- **BGM 音乐轨道**：在指定剧情节点播放/切换音乐或停止当前音乐；支持循环/单次播放、音量、淡入/淡出。
- **SFX 音效轨道**：在指定剧情节点触发一次性音效；同一节点允许叠加多个音效。
- 音频文件通过 `/api/audio-assets` 上传，保存在 `uploads/audio/`；故事 JSON 只保存音频资源 URL 和事件参数。
- 玩家进入节点时执行音频事件；跳转分支后按目标节点执行对应事件；退出预览会停止背景音乐。
- 支持 MP3/WAV/OGG/M4A/AAC/FLAC/WebM，单文件最大 30MB。音频上传需要通过 Python 后端访问（`http://127.0.0.1:8000`），直接双击 HTML 的本地模式不支持音频上传。

音频文件请使用你拥有版权或明确获准使用的素材。


## v12.2：本地免费图片引擎（ComfyUI + SD1.5 动漫模型）

本版本把图片生成从「必须购买云端图片 Key」改成本机免费出图：StoryForge 通过 ComfyUI 的本地 HTTP API 提交提示词，ComfyUI 在你自己的显卡上出图，生成的 PNG 落盘到 `uploads/ai_assets/`，再绑定到角色立绘和场景背景。

### 三种图片通道

| `IMAGE_PROVIDER` | 说明 | 是否需要图片 Key |
|---|---|---|
| `local_comfyui`（默认） | 本机 ComfyUI + SD1.5 动漫模型，不按张付费 | 不需要 |
| `seedream` | 火山方舟 ARK / Seedream 云端接口，质量更高 | 需要 `ARK_API_KEY` |
| `none` | 关闭图片生成，只跑五个文字 Agent | 不需要 |

### 图片链路

```
五个文字 Agent（DeepSeek）
        │  Agent 4 输出中文提示词 + 英文 prompt_en
        ▼
image_engine.py（本地图片引擎适配层）
        │  POST /prompt → 轮询 /history → GET /view
        ▼
ComfyUI（127.0.0.1:8188）→ RTX 4060 8GB
        ▼
PNG → uploads/ai_assets/ → 角色立绘 / 场景背景 / 封面
```

### 关键实现

- 新增 `image_engine.py`：统一图片入口，含 ComfyUI 工作流（CheckpointLoaderSimple → CLIPTextEncode ×2 → EmptyLatentImage → KSampler → VAEDecode → SaveImage）、任务轮询、图片下载与落盘，只用标准库。
- `ai_pipeline.py` 的 `image_generate()` 改为调用适配层；Agent 4 同时产出中文 `prompt` 和英文 `prompt_en`，本地通道用英文 tag（SD1.5 只认英文），云端通道仍用中文。
- 单张图片失败只记入 `image_warnings`，不中断剧情与人物资料；结果里新增 `image_provider`、`image_status`（`generated` / `partial` / `failed` / `skipped`）、`images_generated`。
- `IMAGE_ASSET_LIMIT` 控制每类素材出图张数（角色、场景各自计数），默认 2 张，便于先验证链路再放量。
- 封面生成 `/api/covers/generate` 也改走同一图片引擎，不再强制要求 `ARK_API_KEY`。

### 新增接口

| 接口 | 用途 |
|---|---|
| `GET /api/images/engine` | 查看引擎状态：provider、ComfyUI 是否在线、checkpoint 是否找到、当前可用模型列表 |
| `POST /api/images/test` | 手动出一张测试图，参数 `{"prompt":"...","kind":"character\|scene\|cover"}`，返回 `image_url` |

### 部署步骤

1. **安装 ComfyUI**：解压 `ComfyUI_windows_portable_nvidia.7z` 到 `D:\AI\ComfyUI_windows_portable`。
2. **放模型**：把 `Counterfeit-V3.0_fix_fp16.safetensors` 放入 `ComfyUI\models\checkpoints\`；把 `EasyNegativeV2.safetensors` 放入 `ComfyUI\models\embeddings\`。
3. **配置 `.env`**：`IMAGE_PROVIDER=local_comfyui`、`COMFYUI_URL`、`COMFYUI_CHECKPOINT`（必须与文件名完全一致）。
4. **启动 ComfyUI**：双击 `ComfyUI_windows_portable\run_nvidia_gpu.bat`，浏览器确认 `http://127.0.0.1:8188` 可打开。
5. **启动 StoryForge**：双击项目内 `start_storyforge.bat`（或 `C:\ProgramData\miniconda3\python.exe -m uvicorn app:app --reload`），访问 `http://127.0.0.1:8000`。
6. **验证链路**：浏览器打开 `http://127.0.0.1:8000/api/images/engine` 看 `online` 与 `checkpoint_found` 是否为 `true`；再访问页面或用 `POST /api/images/test` 出一张测试图。

### 已知限制

- **透明背景**：SD1.5 基础文生图输出 RGB 图片，提示词写 `transparent background` 也不会得到真正的 Alpha 通道。人物立绘先用纯白背景生成，v12.3 起由 `cutout.py`（rembg + isnet-anime）在流程内自动抠成透明 PNG。
- **人物一致性**：同一提示词不保证同一张脸，需要后续接 IP-Adapter 或角色 LoRA。
- **显存**：8GB 显存下建议 512×768（人物）/ 768×432（场景）、batch=1、步数 26；出现 CUDA out of memory 就降到 448×640 / 640×360、步数 20。
- 首次生成需要加载模型，会慢一些（几十秒到一两分钟），`COMFYUI_TIMEOUT` 默认 600 秒足够。
- ComfyUI 窗口关掉后图片生成会失败，但剧情与人物资料不受影响。

---

## v12.3：人物自动抠图 + 出图前的提示词确认窗

### 一、人物立绘透明化（在流程内自动抠图）

- 新增 `cutout.py`：用 rembg + `isnet-anime` 动漫专用模型，把白底人物图转成带 Alpha 通道的 PNG。
- `image_engine.generate_image(kind='character')` 出图后立刻调 `cutout.cutout_file()` 就地覆盖同一个 PNG 文件，前端拿到的 URL 不变，但图已经是透明底。
- 顺带把负向提示词补上 `shadow, drop shadow, cast shadow, ground shadow, floor, background scenery`，正向补 `no shadow, isolated`，避免模型画出地面阴影被误当成前景保留。
- 首次使用会自动下载 `isnet-anime.onnx`（176MB）到 `C:\Users\<用户名>\.u2net\`；之后离线可用。
- 抠图失败只记一条警告（「抠图未生效（保留白底原图）：原因」），不会中断流程。
- 实测：512×768 立绘抠图约 2.7 秒，抠图后 PNG `color_type=6`（RGBA）。

### 二、出图前的提示词确认窗（每次绘制都会弹出）

流程从「Agent 4 出提示词 → 直接画」改成「先确认，再画」：

```
Agent 4 产出提示词（含从原文摘取的 source_quote）
        ▼
写入 ai_jobs.art_pending_json，stage 置为 art_review，进度停在 68%
        ▼
前端弹出「绘制前先确认提示词」小窗（与站内弹窗同一套样式）
        ▼
你在窗口里点「否，直接绘制」或「是，我要修改提示词」→ 回写 art_decision_json
        ▼
后端解锁，按最终提示词逐张出图 → 人物自动抠图 → 绑定到角色 / 场景
```

小窗里的每张待绘制图片都显示：

| 字段 | 说明 |
|---|---|
| 分类徽标 | 人物立绘 / 场景背景 / 作品封面 |
| 名称 + 尺寸 | 角色名或地点名，以及 512×768 / 768×432 / 512×768 |
| 原文依据 | Agent 4 从小说原文摘出的原句（`source_quote`），说明这条提示词是从哪句话润色来的 |
| 绘图提示词 | 引擎真正使用的提示词（本地 SD1.5 为英文 tag），点「是」后可编辑 |
| 中文说明 | 同一画面的中文润色描述，供你对照修改 |

底部两个选项按需求实现：

- **否，直接绘制**：按 AI 现成提示词立即开始（`action=as_is`）。
- **是，我要修改提示词**：所有文本框解锁为可编辑，按钮变成「按修改后的提示词绘制」；提交后逐条用你改后的提示词出图（`action=edited`）。某条留空则沿用原提示词。
- 30 分钟内没确认（`ART_REVIEW_TIMEOUT`），后端自动按原提示词继续，不会卡死任务；关掉小窗后 AI 进度窗里会出现「确认图片提示词」按钮，可随时重新打开。
- 每张图实际使用的提示词都会记进作品故事数据的 `artReview` 字段（含 `edited` 标记），方便回溯。

封面也走同一套确认：点「AI 生成封面」先请求 `POST /api/covers/preview` 拿到即将使用的提示词，在同一个窗里确认或修改后，再调 `POST /api/covers/generate`（新增 `final_prompt` 参数）。

### 三、新增接口

| 接口 | 用途 |
|---|---|
| `POST /api/ai/jobs/{job_id}/art-decision` | 提交确认结果，`{"action":"as_is\|edited","items":[{"id":"char:xxx","prompt":"..."}]}` |
| `POST /api/covers/preview` | 返回封面即将使用的提示词、分类、尺寸，供弹窗预填 |
| `GET /api/images/engine` | 返回值新增 `cutout` 段：是否启用、模型名、rembg 是否装好、上次失败原因 |

`ai_jobs` 表新增三列（启动时自动迁移，无需手动改库）：`art_pending_json`、`art_decision_json`、`art_note`。

### 四、新增配置（`.env`）

| 变量 | 默认 | 说明 |
|---|---|---|
| `CUTOUT_ENABLED` | `1` | 人物立绘是否自动抠图 |
| `CUTOUT_MODEL` | `isnet-anime` | 抠图模型；写实立绘可换 `u2net` |
| `CUTOUT_ALPHA_MATTING` | `0` | 1 = 边缘羽化细化，发丝更自然但慢 2–4 秒 |
| `ART_REVIEW` | `1` | 出图前是否弹确认窗；0 = 直接按提示词绘制 |
| `ART_REVIEW_TIMEOUT` | `1800` | 等待确认的最长秒数，超时自动继续 |

### 五、从 v12.2 升级

```bash
# 1. 装抠图依赖（约 200MB，含 onnxruntime / pillow / numpy）
C:\ProgramData\miniconda3\python.exe -m pip install "rembg[cpu]" onnxruntime

# 2. .env 追加 v12.3 配置块（本包 .env.example 末尾已给出）

# 3. 重启后端（.env 改动不支持热重载）
C:\ProgramData\miniconda3\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

重启后打开 `http://127.0.0.1:8000/api/images/engine`，`cutout.installed` 为 `true` 即抠图就绪；跑一次 AI 一键生成，Agent 4 之后会先弹提示词确认窗，确认后人物立绘落盘即为透明 PNG。

## v12.4 · Agent 4「内容提示词设计师」+ 五级分类规格

按《StoryForge新增Agent方案_内容提示词设计师》《人物提示词分类框架》《背景提示词分类》三份方案落地：在「Agent 3 导演」和「美术出图」之间插入一个专职 Agent，把导演意图翻译成**分类化、可执行的图片生成规格**，并让这些分类层级在出图前的小窗里全部可见。

### 一、六 Agent 架构（阶段名对应进度条）

| 阶段 key | 进度 | 名称 | 作用 |
|---|---|---|---|
| `agent1` | 10% | Agent 1 小说理解 | 读原著、提人物/地点/事件 |
| `agent2_outline` / `agent2_sceneplan` / `agent2_script` | 34/40/45% | Agent 2A/2B/2C | 剧情骨架 → 分场 → 剧本 |
| `agent3` | 57% | Agent 3 游戏导演 | 镜头、站位、演出设计 |
| **`agent4_prompt`** | **62%** | **Agent 4 内容提示词设计师** | **导演脚本 → 五级分类图片规格** |
| `agent4` | 64% | Agent 5 美术资产整理 | 建档人物/地点、组装资产清单 |
| `art_review` | 68% | 图片提示词确认 | 前端弹窗确认/修改 |
| `image_assets` | 72–90% | 图片生成 | ComfyUI 出图 + 人物自动抠图 |
| `agent5` | 92% | Agent 6 游戏整合与质检 | QA + 结构检查 + 落库 |

### 二、新增模块 `prompt_taxonomy.py`

只做确定性拼装，不做创作，保证同一份 spec 每次拼出的提示词完全一致。

- **人物**：`CHARACTER_GROUPS` 五类（一、核心人物特征类 / 二、动态与情绪类 / 三、造型与穿搭类 / 四、环境与氛围类 / 五、摄影与画质类），约 30 个三级字段、**44 个可填格子**。
- **背景**：`BACKGROUND_GROUPS` 五类（一、核心场景属性类 / 二、动态与氛围类 / 三、风格与质感类 / 四、光影与色彩类 / 五、摄影与画质类），约 28 个三级字段、**31 个可填格子**。
- 接口：`codebook(kind)`（喂给 LLM 的取值表）、`normalize()`（只保留合法字段）、`compose_en()`（英文 tag 串，给 SD1.5）、`compose_cn()`（中文分级说明，给云端模型和用户看）、`breakdown()`（前端分级树）、`negative(kind, extra)`（默认负向词 + `must_not_include`）、`coverage()`（填充度）。

### 三、Agent 4 的输出约定

```json
{
  "project": {"style": "", "visual_bible": ["统一色板", "统一线稿"]},
  "characters": [{"name": "沈砚", "character_id": "char_001", "source_quote": "原文照抄的短句",
                  "notes": {"C1": "为什么这样定妆", "...": "..."},
                  "spec": {"gender": "female", "hair length": "long hair"},
                  "must_not_include": ["modern clothing"]}],
  "backgrounds": [{"name": "北岸灯塔", "scene_id": "scene_001", "source_quote": "…", "spec": {"space type": "outdoor"}}],
  "dialogue_tasks": [{"scene_id": "scene_001", "scene_goal": "", "knowledge_constraints": [""]}]
}
```

约束写死在系统提示词里：不得改写原著事实与人物关系；角色恒定信息（脸型/发型/发色/服装/体型）与当前场景变量（姿势/表情/视线）必须分开；背景默认不含人物、文字、水印、UI；只能从取值表里选词，缺信息留空并写进 `notes`，不许猜。任一角色/地点缺规格时，才回退调用旧的美术提示词 Agent 兜底，图片失败也永不阻断文字流程。

`spec` 会同时落进三个地方：`artPrompts`（拼好的提示词）、`promptSpec`（原始分类取值，可复算）、`artReview`（每张图的 `taxonomy` 分级树 + `spec` + `coverage`）。

### 四、确认小窗里的分级明细

每张图片卡片新增「提示词分类明细」区：

- 一级分类（带用途标签：主体定义 / 神态动作 / 服饰配饰 / 环境氛围 / 镜头语言）：`一、核心人物特征类  主体定义  4 项`
- 二级项：`基础属性`、`身材样貌`、`五官细节`、`发型发色`…
- 三级字段 + 取值：`性别 女性 female`（中文名 + 引擎实际使用的英文 tag，两者相同就只显示一个）
- 右上角显示填充度 `已填 40/44 字段`；人物卡片额外显示绿色徽标「生成后自动抠成透明底」
- 卡片底部可展开「负向提示词（这张图不要出现的元素）」，每张图独立传给引擎

### 五、顺带修的两处稳定性问题

1. `split_chapters()` 会把「书名行 / 空章节标题」切成不足 20 字的空壳章节；`scope=first` 时正好只分析这个空壳，导致**人物与地点全为空、一张图都不出**。现在这种极短片段会并入相邻章节。
2. Agent 1 的合并步骤偶尔会把 `characters` 数组留空，现在会自动补一次「数组不得为空」的强制重试。

### 六、升级说明

无需安装新依赖，覆盖代码 + 重启后端即可：

```powershell
C:\ProgramData\miniconda3\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

验证：跑一次 AI 一键生成，进度条会出现 `Agent 4 · 内容提示词设计师（五级分类）`，随后弹窗每张图都带分类明细；成品人物 PNG 仍为 512×768 RGBA 透明立绘。


## v12.4.1 · 游玩预览背景不显示的修复（场景关联重建）

问题现象：AI 生成跑完、素材也落了盘，但进「游玩预览」背景一片空白，看起来像根本没生成。

定位到三个叠加原因：

1. **命名不一致 → 关联断裂**：`scenes` 表里的场景名来自 Agent 1 / Agent 4 的地点名（「切维厄特雪山庄园」「格鲁教教堂」「洞穴（圣所）」），剧情节点的 `scene_name` / `direction.background` 来自 Agent 3 导演的自由表达（「雪山庄园庭院」「圆形教堂」「庄园三层二号房间」）。旧代码用 `if scene_name in scene_map` 精确比对，作品 12 只有 6/41 命中，大量节点取不到 `sceneId`，`backgroundTracks` 也随之为空。
2. **图片配额太小**：`.env` 的 `IMAGE_ASSET_LIMIT=2` 只给前 2 个地点/角色出图，其余场景行 `file_name` 与角色 `portrait` 全空。
3. **前端没有兜底**：`renderPlayer()` 只查 `backgroundTracks`，取不到就输出空串，既不回退 `node.sceneId`，也不提示「暂无背景图」，无法判断是没生成还是没关联。

修复内容：

- `ai_pipeline.py`
  - 新增 `_norm_scene_name()`（去空白与中英引号、标点）、`_bigrams()`、`match_scene_id()`：完全相同 → 包含关系 → 2-gram Dice 相似度（尾词相同 +0.35 / 首词相同 +0.25，阈值 0.5）三档容错匹配。
  - 节点关联改用 `match_scene_id()`；`backgroundTracks` 的 `asset_id` 同样走容错匹配。
  - 新增 `_fill_track_gaps()`：① 已有轨道覆盖的节点跳过；② 未被覆盖的节点优先用自己的 `sceneId`；③ 与上一段背景名共享 2-gram 时沿用上一段（子场景跟随母场景）；④ 仍未命中则用 `_unique_scene_by_word()` 在全部场景名里按共享 2-gram 唯一命中母场景；⑤ 连续同素材合并成一条轨道并 `sort`；⑥ 无立绘轨道的角色按 `speaker` 自动补 `characterTracks`。
  - Agent 3 系统提示词增加约束：`background` 必须原样取自地点清单，清单里都不合适就留空，禁止自创地名，从源头减少命名分叉。
- `storyforge_creator_center.html`
  - 新增 `playerBackgroundHtml(node, tracks)`：轨道 → `node.sceneId` → 灰条纹占位卡（`场景：X · 暂无背景图`）三级兜底；`renderPlayer()` 改用它渲染；新增 `.player-bg-missing` 样式。
- 数据修复工具（项目根，可直接复用）
  - `_repair_bg.py`：遍历所有作品，先备份 story 到 `_backup_story/`，再按新的容错匹配重算节点 `sceneId`、重建 `backgroundTracks` / `characterTracks`，并打印每部作品覆盖率。
  - `_topup_assets.py <work_id>`：为 `scenes.file_name` 为空的地点、`work_characters.portrait_url` 为空的角色补出图（人物自动抠透明底），并把 URL 写回数据库与 `story_json`。

修复后实测覆盖率（节点有背景图 / 无图占位）：

| 作品 | 节点 | 有背景图 | 占位 |
|---|---|---|---|
| 6 | 42 | 41 | 1 |
| 12 | 41 | 41 | 0 |
| 13 | 41 | 41 | 0 |

以后如果又出现背景空白：先看预览里是不是灰条纹占位卡——出现占位卡说明「场景识别对但素材没图」，跑 `_topup_assets.py`；完全空白说明 `backgroundTracks` 又断了，跑 `_repair_bg.py`。


## v12.5 · Agent 6 媒体完整性自检（关联 / 配额 / 兜底三闸门）

背景不显示那次，是靠人工排查 + 三个脚本补回来的。本版把这三件事固化进「Agent 6 · 游戏整合、质量检查与媒体自检」，以后每次生成都会自动查验并在发现时就地修复，不再需要手动跑脚本。

### 三道闸门

| 闸门 | 查验内容 | 发现后自动修复 |
|---|---|---|
| A 场景关联 | 逐节点重算 `sceneId`，再算背景轨道覆盖率 | 先走 `match_scene_id()`（精确 → 包含 → 2-gram + 首尾词加权）；仍不中走更松的 `_loose_scene_match()`（共享任一 2-gram，阈值 0.3）；轨道有缺口按「子场景继承母场景 → 唯一词命中 → `_extend_tracks_to_cover()` 延展相邻轨道（同素材左右段自动合并，不制造重叠）」补齐 |
| B 图片配额 | 只查「剧情里真正用到、但库里 `file_name` / `portrait_url` 为空」的场景与角色 | 就地调 `image_generate()` 补画（角色自动抠透明底），把 URL 写回 `scenes` / `work_characters` 与 story，所以 `IMAGE_ASSET_LIMIT` 只决定「首批弹窗确认几张」，不再决定最终成品有几张图 |
| C 前端兜底 | 校验 `storyforge_creator_center.html` 里 `playerBackgroundHtml` 与 `player-bg-missing` 是否还在 | 缺失时写进自检报告与 job 结果，提示前端兜底被破坏；同时用轨道资产回填 `sceneId`，让「轨道丢了但场景认识」的节点也能显示背景 |

### 报告与可见性

- 自检结果写入 `story['mediaAudit']`，字段：`checked_nodes / scene_links_repaired / tracks_added / tracks_extended / placeholders / scene_images_missing / character_images_missing / images_repaired / image_failures / frontend_fallback / notes / status`。
- `ai_jobs.result_json` 增加 `media_audit`，完成提示会带一句「Agent 6 自检：修复场景关联 N 处、补齐图片 M 张、残留占位 K 处」；前端进度面板同样展示这句。
- 阶段文案改为「Agent 6 · 游戏整合、质量检查与媒体自检」，进度 92 → 97 之间会实时显示「Agent 6 正在自检」「补齐缺失图片（i/n）」。
- 自检只补「章节实际引用的资产」，不会给整本书的每个地点无脑出图；补图失败只记 warning，不会中断文字流程。

### 验证记录

- 模拟库测试（`storyforge.db` 副本，作品 13）：清空全部 `sceneId` 与背景轨道、抹掉 2 张场景图与 2 张立绘 → 自检一次跑完，修复场景关联 36 处、新增轨道 6 段、补齐 4 张图，覆盖率 41/41、占位 0、`frontend_fallback` 两项均为 true。
- 端到端测试（真实小说 + `IMAGE_ASSET_LIMIT=2` + 关闭确认弹窗）：流水线 `completed`，自检发现 3 个场景缺图并补画，最终 43/43 节点有背景、占位 0，完成提示带自检摘要（测试作品已删除）。
