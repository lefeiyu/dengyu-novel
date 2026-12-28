# StoryForge DeepSeek 单 Key 版迁移说明

## 本版改动

- Agent 1、2、3、5 的所有文字模型请求统一使用 `DEEPSEEK_API_KEY`。
- 统一默认模型为 `deepseek-flash`，Base URL 为 `https://api.deepseek.com`。
- Agent 3 的对白润色也由同一个 DeepSeek 模型完成，不再调用 MiniMax。
- 移除 Kimi、Qwen、GLM、MiniMax 的独立 Key 和模型配置。
- Agent 4 也使用同一个 DeepSeek Key 编写统一美术提示词；角色立绘、场景背景，以及 AI 封面由 Seedream/火山引擎 Ark 实际绘制，仍需可选的 `ARK_API_KEY`。
- 没有 `ARK_API_KEY` 时，文字剧情、人物档案和游戏节点仍可生成，只跳过图片文件生成。

## 全新安装

1. 解压 ZIP。
2. 在项目目录执行 `python -m venv .venv`，激活虚拟环境。
3. 执行 `python -m pip install -r requirements.txt`。
4. 复制 `.env.example` 为 `.env`。
5. 至少填写 `DEEPSEEK_API_KEY`；需要自动生成封面、立绘和背景时，再填写 `ARK_API_KEY`。
6. 执行 `python -m uvicorn app:app --reload`，打开 `http://127.0.0.1:8000`。

## 从 v6 旧目录升级

建议先备份旧目录和数据库。将本 ZIP 解压到一个新目录，确认作品数据库和 `uploads` 文件夹是否需要迁移；如需保留原作品数据，将旧目录的 `storyforge.db` 与 `uploads/` 复制到新目录（先关闭旧服务）。

不要直接沿用旧 `.env`。请根据新版 `.env.example` 新建 `.env`，填写 `DEEPSEEK_API_KEY`。删除旧的 Kimi/Qwen/GLM/MiniMax 配置，避免误以为它们仍被使用。图片生成仍可选择填写 `ARK_API_KEY`。

## Thinking 设置

`DEEPSEEK_THINKING=disabled` 默认关闭思考模式以减少延迟和成本。若复杂剧情推理质量不足，可改为 `enabled` 后重启服务。模型调用名 `deepseek-flash` 按 DeepSeek 官方文档设置。

## 安全

`.env` 只放在后端项目目录，不要放进 HTML、前端代码、截图或公开代码仓库。不要把真实 API Key 发给任何人。


## v8 升级说明

v8 不需要删除旧数据库。请先备份 `storyforge.db` 与整个 `uploads/` 文件夹，再用 v8 项目文件替换旧程序文件。保留旧 `.env`、数据库和 uploads 目录。

ARK_API_KEY 可以留空。此时 Agent 4 仍会调用 DeepSeek 生成角色/场景美术提示词，但跳过实际图片生成。即使图片 API 配置错误，图片任务也只记录警告，不再让整个文字工作流失败。


## v11 热修复
请重新运行 `python -m pip install -r requirements.txt`，新增 `json-repair` 依赖。其他数据库和 uploads 迁移方式不变。

## v12 从 v11 升级

1. 先关闭 v11 服务，并备份 `storyforge.db` 与整个 `uploads/` 文件夹。
2. 解压 v12 到新目录。
3. 将 v11 的 `.env`、`storyforge.db`、`uploads/` 复制到 v12 的 `storyforge_current` 目录；不要用旧源码覆盖 v12 的 `app.py`、`ai_pipeline.py`、`story_integrity.py` 或 HTML。
4. 在 v12 目录运行 `python -m pip install -r requirements.txt`。
5. 启动 `python -m uvicorn app:app --reload`，访问 `http://127.0.0.1:8000`。
6. 打开旧作品，先检查人物、章节和素材是否正常，再运行「剧情完整性检查」。

本次故事 JSON v4 采用惰性兼容迁移：旧故事缺少的 Flag、来源状态和轨道字段会在加载/保存或检查时补齐；原节点 ID、作品 ID、人物和素材引用不会主动重建。建议保留 v11 备份直到确认旧作品运行正常。


## v12.1 音频轨道升级
无需修改数据库结构。更新代码后重启 FastAPI，首次上传音频时会自动创建 `uploads/audio/` 目录。已有作品的章节会在打开编辑器时自动补齐 `bgmTracks` 和 `sfxTracks` 空数组，原有剧情节点、图片轨道和 Flag 数据不会被删除。建议先备份 `storyforge.db` 与 `uploads/`。


## v12.2 从 v12.1 升级：本地免费图片引擎

数据库结构不变，不需要迁移数据；已有作品、人物、素材和音轨全部保留。本次只增加图片通道和两个调试接口。

### 代码变化

| 文件 | 变化 |
|---|---|
| `image_engine.py` | **新增**。统一图片入口：本机 ComfyUI / 云端 Seedream / 关闭三种通道 |
| `ai_pipeline.py` | 图片阶段改为调用 `image_engine`；Agent 4 同时输出中文 `prompt` 和英文 `prompt_en`；新增 `IMAGE_ASSET_LIMIT` 出图张数限制 |
| `app.py` | 新增 `GET /api/images/engine`、`POST /api/images/test`；封面生成改走统一图片引擎 |
| `storyforge_creator_center.html` | 图片相关提示文案改为「本地图片引擎」，不再提示配置 ARK Key |
| `.env` / `.env.example` | 新增 `IMAGE_PROVIDER`、`COMFYUI_*`、`IMAGE_ASSET_LIMIT` 配置块 |

### 升级步骤

1. 先备份整个项目目录（或至少备份 `.env`、`storyforge.db`、`uploads/`）。
2. 更新代码文件（`image_engine.py`、`ai_pipeline.py`、`app.py`、HTML）。
3. 把 `.env.example` 末尾的 `IMAGE_PROVIDER` / `COMFYUI_*` 配置块追加到自己的 `.env`，**不要覆盖已有 `DEEPSEEK_API_KEY`**。
4. 安装并启动 ComfyUI（解压到 `D:\AI\ComfyUI_windows_portable`），模型放入 `ComfyUI\models\checkpoints`，负向 embedding 放入 `ComfyUI\models\embeddings`。
5. 重启 `uvicorn`，访问 `http://127.0.0.1:8000/api/images/engine` 确认 `online` 与 `checkpoint_found` 均为 `true`。
6. 先用 `.POST /api/images/test` 或 AI 一键生成（`IMAGE_ASSET_LIMIT=2`）验证两张图，再放大生成数量。

### 回滚

把 `IMAGE_PROVIDER` 改为 `seedream` 并填写 `ARK_API_KEY` 即可回到云端；改成 `none` 则只跑文字流程。图片通道切换不需要改数据库。


## v12.3 从 v12.2 升级：人物自动抠图 + 出图前的提示词确认窗

`ai_jobs` 表会自动新增 3 列（`art_pending_json`、`art_decision_json`、`art_note`），服务启动时执行 `ensure_schema()` 完成迁移，**不需要手动改数据库**；已有作品、故事、人物、素材全部保留。

### 代码变化

| 文件 | 变化 |
|---|---|
| `cutout.py` | **新增**。rembg + isnet-anime 抠图，就地覆盖成带 Alpha 的 PNG，失败只记警告 |
| `image_engine.py` | `character` 出图后自动抠图；负向/正向提示词补 `no shadow`、`shadow/floor` 等，减少地面阴影残留；`describe()` 增加 `cutout` 状态 |
| `ai_pipeline.py` | 新增「待绘制清单 → 用户确认 → 按决策出图」的审核门（`wait_art_decision` / `apply_art_decision`）；Agent 4 增出 `source_quote`（原文依据）；人物改用决策后的提示词渲染 |
| `app.py` | `ai_jobs` 三列迁移；新增 `POST /api/ai/jobs/{job_id}/art-decision`、`POST /api/covers/preview`；封面生成支持 `final_prompt` |
| `storyforge_creator_center.html` | 新增「绘制前先确认提示词」弹窗（复用站内 `.modal` 样式）、`art_review` 阶段、封面走同一确认流程、AI 进度窗内可重新打开确认 |
| `.env` / `.env.example` | 追加 `CUTOUT_ENABLED`、`CUTOUT_MODEL`、`CUTOUT_ALPHA_MATTING`、`ART_REVIEW`、`ART_REVIEW_TIMEOUT` |
| `README.md` | 新增 v12.3 章节，更新「已知限制」中的透明背景说明 |

### 升级步骤

1. 备份 `.env`、`storyforge.db`、`uploads/`。
2. 替换代码文件（`cutout.py`、`image_engine.py`、`ai_pipeline.py`、`app.py`、HTML）。
3. 安装抠图依赖：`python -m pip install "rembg[cpu]" onnxruntime`（会带入 onnxruntime、pillow、numpy、scipy 等，约 200MB）。
4. 把 `.env.example` 末尾的 v12.3 配置块追加到自己的 `.env`。
5. 重启 `uvicorn`（`.env` 不支持热重载），访问 `http://127.0.0.1:8000/api/images/engine`，确认 `cutout.installed` 为 `true`。
6. 跑一次 AI 一键生成：Agent 4 结束后应弹出提示词确认窗；确认后人物 PNG 的 `color_type` 应为 `6`（RGBA，透明）。

### 回滚

- 不想抠图：`CUTOUT_ENABLED=0`，人物立绘恢复白底原图。
- 不想每次确认：`ART_REVIEW=0`，直接按 AI 提示词绘制（`art_review` 阶段自动跳过）。
- 想彻底回滚到 v12.2：换回旧代码并把 `ai_jobs` 的三个新增列留着即可，不影响旧逻辑。

## v12.3 → v12.4：Agent 4 内容提示词设计师 + 五级分类规格

### 文件变化

| 文件 | 变化 |
|---|---|
| `prompt_taxonomy.py` | **新增**。人物 5 大类 / 44 格、背景 5 大类 / 31 格的分类数据表；`codebook` / `normalize` / `compose_en` / `compose_cn` / `breakdown` / `negative` / `coverage` 七个确定性接口 |
| `ai_pipeline.py` | 新增 `design_prompt_specs()`（调用 `role='architect'`）与 `ARCHITECT_SYSTEM`；`TEXT_AGENT_ROLES` 增加 `architect`；新增阶段 `agent4_prompt`（62%）；`image_generate()` 增加 `negative` 参数；`art_plan` 每项带 `taxonomy/spec/negative/coverage/notes/asset_id`；缺失规格时才回退旧美术 Agent；`split_chapters()` 把 <20 字的空壳片段并入相邻章节；Agent 1 合并结果为空时自动重试一次 |
| `storyforge_creator_center.html` | 进度条新增「Agent 4 · 内容提示词设计师（五级分类）」，原 Agent 4/5 顺延为 Agent 5/6；确认小窗卡片新增分级明细树（一级分类 → 二级项 → 三级字段+中英文取值）、填充度徽标、抠图徽标、可展开负向提示词 |
| `README.md` | 新增 v12.4 章节（六 Agent 架构、分类体系、输出契约、升级步骤） |
| `prompt_taxonomy.py` 之外无新依赖 | 不需要再 pip install 任何东西 |

### 升级步骤

1. 备份 `.env`、`storyforge.db`、`uploads/`。
2. 覆盖 `prompt_taxonomy.py`、`ai_pipeline.py`、`storyforge_creator_center.html`（以及 README / 本文件）。
3. 重启后端：`C:\ProgramData\miniconda3\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000`。
4. 跑一次 AI 一键生成：进度条应出现 `Agent 4 · 内容提示词设计师（五级分类）`；到达 68% 时弹窗，每张图都能展开五级分类明细与负向词。
5. 浏览器如仍显示旧弹窗，用 `Ctrl+F5` 强刷一次（HTML 有缓存）。

### 回滚

- 想回到「只有一段整句提示词」的 v12.3：删掉 `prompt_taxonomy.py` 并还原 `ai_pipeline.py` 的 Agent 4 段与 HTML 卡片模板即可；数据库无需改动（`promptSpec` / `artReview.taxonomy` 只是多出的 JSON 字段，旧代码读不懂也不影响）。
- 分类取值如果用不满：`prompt_taxonomy.py` 里直接加/删字段元组即可，`breakdown` 与前端会自动跟着变，不需要改 HTML。


## v12.4.1 · 场景关联与预览兜底（背景不显示修复）

- `ai_pipeline.py`：新增 `_norm_scene_name` / `_bigrams` / `match_scene_id` / `_unique_scene_by_word` / `_fill_track_gaps`；节点 `sceneId` 与 `backgroundTracks.asset_id` 改为容错匹配；Agent 3 的 `background` 限定取自地点清单。
- `storyforge_creator_center.html`：新增 `playerBackgroundHtml()` 三级兜底（轨道 → `node.sceneId` → 灰条纹占位卡）与 `.player-bg-missing` 样式。
- 新增数据修复脚本 `_repair_bg.py`（全作品重算关联，备份到 `_backup_story/`）与素材补齐脚本 `_topup_assets.py`（用法：`python _topup_assets.py <work_id>`）。
- 升级后建议执行一次 `python _repair_bg.py`，老作品的预览背景立即恢复。


## v12.5 · Agent 6 媒体完整性自检

- `ai_pipeline.py`：新增 `_coverage_gaps` / `_loose_scene_match` / `_extend_tracks_to_cover` / `audit_and_repair_media`；Agent 6 阶段（stage `agent5`）在落库前执行 A 场景关联、B 图片配额、C 前端兜底三项查验并就地修复。
- 自检报告写入 `story['mediaAudit']` 与 `ai_jobs.result_json.media_audit`；完成提示与前端进度面板会展示「修复关联 N 处 / 补齐图片 M 张 / 残留占位 K 处」。
- `storyforge_creator_center.html`：阶段名改为「Agent 6 · 游戏整合、质量检查与媒体自检」，并展示自检摘要。
- `IMAGE_ASSET_LIMIT` 语义变化：只限制「首批送审/绘制的数量」，Agent 6 会把剧情用到的其余资产补齐。

## v12.6：时间线剪辑台（通用轨道）

- 前端 `storyforge_creator_center.html` 第二个 `<script>` 为剪辑台模块：轨道只是容器，节点自带 `kind`（台词/旁白/选项/背景/人物/音乐/音效），预览时按类型自动归位（背景在后、立绘在中、台词在下、音乐自动播）。
- 节点与素材片段新增可选字段 `lane`（第几条轨道）；缺省时自动取默认轨道（剧情 0 / 背景 1 / 人物 2 / 音乐·音效 3）。旧作品无需迁移。
- 交互：点任意一格跳幕；拖拽节点换轨道/换幕（台词节点换列即重排剧情）；轨道 ＋ 菜单在图示位置插入对应类型节点（默认落在当前幕与当前轨道）；双击改覆盖幕数。
- `saveStoryNode` 支持 `window.__tsInsertAt / __tsInsertLane`（在指定幕插入节点）；`saveMediaTrack / saveAudioTrack` 支持 `window.__tsWantLane`（记住插入到哪条轨道）。
- 后端 `ai_pipeline.assign_lanes(chapters)` 在 Agent 6 自检后执行，给 AI 生成的故事补齐 `lane`，结果写入 `media_audit.lanes_assigned`。
- 剪辑台覆盖层 `z-index:900` < 节点弹窗 1000 < 游玩预览 3000；试玩点击画面推进的监听也在该模块内。
- 人物片段新增可选字段 `slot`（left / midleft / center / midright / right）：缺省时按同幕登场人数自动分左/中/右（1 人正中、2 人左右、3 人左中右），超过 3 人折叠提示；试玩与预览共用 `window.__sfPlaceChars()` 同一套排版算法。


### v12.6 补丁：剪映式节点操作（右键菜单 / 吸附添加 / 加轨道）

- 新增字段 `chapter.laneCount`（Number，可选）：手工「＋ 添加轨道」时自增，`build()` 取 `max(4, laneCount, 实际最大 lane+1)` 作为轨道行数；旧数据没有这个字段也能正常打开。
- 新增模块函数：`startGhost/endGhost/placeNew`（吸附落位）、`pushDownRange`（该格已有素材则整体下移一条轨道，暴露为 `window.__tsPushDown`）、`showCtx/runCtx`（右键菜单）、`showProp/hideProp`（属性卡）、`addLane`。
- 主脚本挂钩：`saveMediaTrack()` 与 `saveAudioTrack()` 在 push 入轨前调用 `window.__tsPushDown(lane, startIndex, duration)`，保证从素材窗直接新增时也会把原节点下推。
- DOM 新增：`#tsGhost`（跟随鼠标的幽灵节点）、`#tsCtx`（右键菜单）、`#tsProp`（属性卡）、`[data-addlane]`（添加轨道按钮）、`[data-ts="addnode"]`（顶部添加节点按钮）。
- 回归：`?v=` 强刷后进入故事编辑器 → 开剪辑台 → 顶部「＋ 添加节点」→ 选类型 → 移到某格单击 → 素材窗预置正确 → 右键任意节点 → 属性卡内容正确 → 底部「＋ 添加轨道」行数 +1。
