# 台词与剧情模板包 v1.0 · 代码接入说明

本目录的模板与生产规范已接入创作端一键生成流水线（`backend/`）。画面模板 T1/T2/T3 保持不变，继续锁定画风、比例、光位与单人焦点舞台；台词/剧情模板独立选择、独立锁定。

## 1. 三层模板与预设

- 语言层 `D1–D6`：D1 市井江湖、D2 古雅庙堂、D3 西式文学（子变体 `D3-R` 庄园书信体、`D3-F` 童话荒诞体）、D4 当代日常、D5 当代冷硬、D6 幻想世界（子变体 `D6-S` 技术制度型、`D6-M` 神话仪式型）。
- 场景对话引擎 `L1–L5`：双人潜台词交锋、证词与矛盾攻防、关系渐进、群像权力场、循环变奏与多声部。
- 整书转化模式 `S1–S5`：忠实线性、悬疑伏笔、关系弧光、群像权谋、世界展开。
- 即用预设：`P1`、`P2`、`P3`、`P3-A`（爱丽丝型荒诞童话 `D3-F+L5+S5`）、`P4`、`P5`、`P6`、`P6-S`（科幻制度型 `D6-S+L4+S5`），或 `auto`。

声线由原著时代、地域文化、叙事传统与人物社会位置决定，**不由视觉模板 T1/T2/T3 决定**。

## 2. 角色分工与中间产物

1. **整书阅读与 Book Architect（`book_architect`）**：建立 `Book Canon`（人物 mask/want/need/wound/lie/defense/moral_line/secret/arc/voice_shift、关系称谓与未说出口的张力、伏笔 seed ledger、world_lexicon、时间线、叙事者声线与推荐声线）。即使前端选“先制作第一章”，也会阅读全书后生成 Canon；长篇首章模式下后文采用分批阅读摘要控制成本。
2. **Story Architect（`story_architect`）**：只看规划层 Canon、本章原文、前章滚动状态和未来约束，输出 `chapter_contract + scenes + beats`；禁止写台词正文，beat 的 `carrier` 仅为动作/物件/声音/沉默/旁白/对白意图。
3. **Dialogue Playwright（`dialogue_playwright`）**：按场景一次写一个场景，只接收锁定 Scene Card、Beat Sheet、本场景 cast 的动态声线卡、前 2–3 个已定节点、允许知道的信息和过滤后的未来 guard；不读未来秘密真意，不读未来 `arc` / `voice_shift`。产出节点带 `intent / tactic / subtext / emotion / expression / action / shot / focus`。
4. **Voice Director（`voice_director`）**：只审确定性 QA 标记出的节点，逐条 `pass / rewrite / delete / move_to_action / move_to_narration` 最小替换；代码强制忽略对 choice 节点或未标记节点的改动。
5. **Continuity Auditor（`continuity_auditor`）**：只报告未来泄漏、知识越权、伏笔状态、弧光跳跃、关系跳跃和词表/称谓冲突，不重写全文。
6. **演出导演（`director` / Agent 3）**：已彻底取消 `text` 改写权，只能调镜头、焦点、表情、动作、背景与声音。

产物位置：
- `story.narrativeCanon`（完整 Book Canon，含伏笔真意等内部剧透信息）
- `story.dialogueTemplate`（锁定预设、D/L/S、thinking 策略与版本）
- 每章 `chapterContract`、`scenePlan[].beats`、`futureGuard`、`continuityIssues`、`voiceReview`
- 节点级 `intent`、`tactic`、`subtext`、`voice_family`、可选 `voice_kind="inner"`（内心声部映射为 narration）
- 独立落盘文件：`backend/narrative_canon/work<work_id>_<job_id>.json`（若配置了 `STORYFORGE_DATA` 则写到对应数据目录）
- 实际调用耗时与思考开关统计：`story.generation.llmCallSummary` 及任务结果 `result.llm_timing`

**防剧透**：玩家端发布快照走 `publication.py` 白名单字段，不会带出 `narrativeCanon`、`chapterContract`、`intent/tactic/subtext` 或 `futureGuard`。

## 3. 小说 → 游戏台词的硬/软约束

- 小说叙述长句拆成一次呼吸能说完的动作句；去掉双方共同已知背景解释；动作括号与舞台说明剥离到 `action`；外层引号不留在对白框。
- 每句对白要有 `intent` 与 `tactic`；关键节拍要有可区分的 `subtext`，但不要求句句谜语人。
- 深层 `need/wound/lie` 默认不直接自白，只有章契/节拍 `allowed_confession` 授权时才允许直说。
- 情绪代偿：优先用 `expression`（六种枚举）、`action`、`shot` 与短旁白承担深层与潜台词。**当前独立表情图仍按视觉指南走母版编辑流程，代码不虚报已自动生成批量表情资产**，但节点级 `expression` 已完整下发到舞台与轨道。
- 选择分 `expressive`（塑造玩家表达，但要改变对方下一句反应）与 `consequential`（改变状态/路线）；不写清一色“我想……”，代码兜底确保选项目标有效且不同。
- 硬检查：`FUTURE_LEAK`、`KNOWLEDGE_LEAK`、`DEEP_FIELD_LEAK`、`DIALOGUE_OVER_60`、`INVALID_CHOICE`、`CONSEC_NARR`、`SOURCE_MISMATCH`、`MULTI_FOCUS`。
- 软检查：`AI_CLICHE`、`DIRECT_EMOTION`、`OVER_EXPLAIN`、`VOICE_FLATTEN`（含 D3 混入掌柜/师兄/江湖或“哦我的上帝”假洋人腔，D1/D2 混入现代网络/心理词）、`STYLE_QUOTA_MISS`（整章中位数诊断，不机械凑字数）、`SUBTEXT_MISSING`、`INTENT_MISSING`。

## 4. Thinking 策略（为什么以前快、现在怎么调）

默认 `STORYFORGE_THINKING_POLICY=stage`、`DEEPSEEK_THINKING=auto`：

| 阶段 | 默认 thinking | 默认 max_tokens | 默认超时 |
|---|---|---|---|
| Book Canon `book_canon` | enabled | 14000 | 360s |
| 章节契约/场景/节拍 `story_architect` | enabled | 14000 | 360s |
| 台词初稿 `dialogue_playwright` | disabled（字句与现场反应优先，可单独开） | 10000 | 240s |
| 声线审校 `voice_director` | enabled（仅审被标记节点） | 10000 | 360s |
| 连续性审计 `continuity_auditor` | enabled（只报告） | 10000 | 360s |
| 简单抽取/合并/演出 `extract/merge/staging` | disabled | 8192 | 240s |

覆盖方式（写入 `backend/.env` 后重启服务）：
- 单独开某阶段：`STORYFORGE_THINKING_DIALOGUE_PLAYWRIGHT=enabled`
- 单独关某阶段：`STORYFORGE_THINKING_BOOK_CANON=disabled`
- JSON 批量覆盖：`STORYFORGE_THINKING_OVERRIDES={"story_architect":"disabled"}`
- 恢复旧版全局开关：`STORYFORGE_THINKING_POLICY=global`，再设 `DEEPSEEK_THINKING=enabled` 或 `disabled`
- 输出预算调整：`STORYFORGE_MAX_TOKENS_BOOK_CANON=18000` 等；超时：`DEEPSEEK_TIMEOUT=420`
- `DEEPSEEK_REASONING_EFFORT` 默认留空不发送；只有确认所用模型/网关支持该字段时才填写。

如果网关不支持 `thinking: enabled` 或思考阶段的 `temperature` / `response_format` / 更高 `max_tokens`，`call_llm` 会自动降级该次请求参数后重试一次，保证中间 JSON 产物仍能落盘。

## 5. API 与测试

- `GET /api/dialogue-templates`：返回 P/D/L/S 目录与 thinking 策略。
- `POST /api/works/{id}/ai-generate` 新增可选字段：
  - `dialogue_preset`：`auto|P1|P2|P3|P3-A|P4|P5|P6|P6-S`
  - `voice_family`：`auto|D1|D2|D3|D3-R|D3-F|D4|D5|D6|D6-S|D6-M`
  - `dialogue_engine`：`auto|L1|L2|L3|L4|L5`
  - `story_mode`：`auto|S1|S2|S3|S4|S5`
- 前端创建作品弹窗已提供“台词与剧情转化模板”下拉框。

验证命令：
```bash
.venv/bin/python -m unittest discover -s tests -p "test_*.py"
.venv/bin/python -m tests.pipeline
```
