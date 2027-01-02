# 灯屿 · StoryForge 台词与剧情模板包 v1.0

版本：v1.0  
日期：2027-01-02  
适用：`dengyu-novel` 第九版本及后续 AI 一键生成流水线

## 文件

| 文件 | 用途 |
|---|---|
| [StoryForge_台词与剧情转化生产规范_v1.0.docx](StoryForge_台词与剧情转化生产规范_v1.0.docx) | 主手册。52 页，含标杆拆解、语音/台词规则、整书架构、Agent 约束、思考实验、代码接入与验收。 |
| [StoryForge_台词与剧情转化生产规范_v1.0.pdf](StoryForge_台词与剧情转化生产规范_v1.0.pdf) | 主手册的固定版式 PDF。 |
| [storyforge_dialogue_story_templates_v1.json](storyforge_dialogue_story_templates_v1.json) | 程序可读的模板包：6 个声线、5 个对话引擎、5 个整书模式、6 个预设、角色/场景/Agent 契约、QA 与实验条件。 |
| [StoryForge_台词与整书转化提示词执行包_v1.0.md](StoryForge_台词与整书转化提示词执行包_v1.0.md) | 可直接复制或注入的 system prompt、输入模板、声线片段与范例。 |

## 这版是什么

不是把豆包参考稿的三个风格模板再润色一遍，而是把问题拆成三层：

1. **语言层**：D1 市井江湖、D2 古雅庙堂、D3 西式文学、D4 当代日常、D5 当代冷硬、D6 幻想世界；另有 D3-R/D3-F、D6-S/D6-M 子变体与人物 modifiers。
2. **场景层**：L1 双人潜台词交锋、L2 证词与矛盾攻防、L3 关系渐进、L4 群像权力场、L5 循环变奏与多声部。
3. **整书层**：S1 忠实线性、S2 悬疑伏笔、S3 关系弧光、S4 群像权谋、S5 世界展开；组合成 P1–P6 六个即用预设。

原来的 N1/N2/N3 被保留、拆分并映射为 D1/D2/D3/D4/D5；另外增加 D6。画面模板 T1/T2/T3 只决定视觉，不是声线选择器。

## 最关键的几条

- Book Canon 先建立：人物深层（mask / want / need / wound / lie / defense / arc）、声线、关系、伏笔台账、语汇、时间线。没有它，就不可能有稳定的跨章伏笔和“后面才显露”的人物。
- 章节先立约，不写台词：Story Architect 只输出 chapter_contract、scenes、beat_sheet；Dialogue Playwright 才写文字。两个写作阶段不合并。
- 每句有 intent / tactic；关键节拍有 subtext。不是每句都要双层含义，也不是所有人都不许直说情绪。直说只在人物确实会直说且章契允许时发生。
- 未来 guard：规划者看未来约束，台词编剧只看过滤后的“允许知道/不得说出”，不读后文原文。
- 思考要变成产物：Book Canon、章节契约、场景卡、节拍表、潜台词、审校记录，都是可检查的文件。不要只让模型“想久一点”。
- 两种选择：expressive（表达性，改变对方下一句反应）与 consequential（改变状态/路线/后续回响）；不要所有选项都写“我想……”。
- 语言不是国籍性格：D1/D2 的差异是句法、称谓、礼数与行话；D3 是西文文学语域的优雅与克制，不是假洋人病句；D3-F 才是爱丽丝型荒诞童话。

## 推荐使用顺序

1. 看主手册第 3 页的「执行摘要」和第 1 章：先确认“快 ≠ 想得深”，以及当前代码具体让 Agent 看到了什么。
2. 读第 5、6、7 章：选定声线/引擎/整书模式，或直接用 P1–P6 预设。
3. 按第 8 章用 Worked Example 跑一场戏：先 Book Canon → 章节契约 → 五拍 → 写节点 → 声线审校。
4. 跑第 9 章的 2×2 小试验：只开 thinking、只加结构、两者都加，比较后再决定接入投入。
5. 按第 10 章分 P0–P3 接入，按第 11 章验收。

## 当前项目里看到的关键事实

- `backend/ai_pipeline.py` 的 Agent 1 能读全部章节并合并 bible，但没有结构化的 Book Canon。
- `run_pipeline` 逐章生成，2A/2B/2C 主要只拿当前章原文；缺少前章滚动状态、全书弧光时间线、未来种子约束。
- `DEEPSEEK_THINKING` 默认 `disabled`，项目当前 `backend/.env` 也配置为 `disabled`；且是全局开关，没有按角色/阶段配置。
- `Agent 3` 演出导演目前可改写 ≤60 字台词（约 830–833 行）；这会破坏已经设计好的声线和潜台词，建议取消或交给 Voice Director。
- 视觉模板已保存六种表情的编辑提示词，但独立表情图尚未自动批量生成；本手册先把表达落实在 `expression / action / shot / narration`，等表情资产接入后再兑现“不同表情承担不同语气”。

以上是代码现状，不是本轮修改。**本轮只交付模板、规范和提示词，没有改动 `backend/`、`frontend/` 或现有作品。**

## 验证

- JSON 可解析：6 个声线、5 个对话引擎、5 个整书模式、6 个预设、5 类 Agent。
- 主手册 PDF 52 页；目录页码与正文书签一致，无空白页。
- 所有示例人物、小说段与台词均为本包自写虚构示例，不对应任何已有作品；参考作品只拆机制，不复制文本与角色设定。


## 代码接入状态（已更新）

代码接入已完成：模板包 JSON 已复制到 `backend/data/`，并由 `backend/dialogue_templates.py`、`backend/narrative_pipeline.py` 与 `backend/ai_pipeline.py` 接入主创作流水线。详见同目录 [INTEGRATION.md](INTEGRATION.md)。
