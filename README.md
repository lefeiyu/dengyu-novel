# 灯屿 · 小说转互动视觉小说

在原项目上增加分阶段改编、作者审核和角色素材库。支持运行真实本地模型或调用兼容 API。**未配置模型时不会生成小说**，只提供已有项目的试玩和编辑。旧版模板只保留为程序回归样例。

## MacBook 快速启动

安装 [Python 3.12](https://www.python.org/downloads/macos/)，下载并解压项目。在“终端”输入 `cd `（末尾留一个空格），把项目文件夹拖入终端，按回车，然后执行

```bash
bash start.command
```

首次启动会创建 .venv 和安装依赖。提示输入 [DeepSeek API Key](https://platform.deepseek.com/api_keys) 时在终端粘贴并回车。输入不回显，密钥保存在本机 .env 明文文件，权限为仅当前用户可读写。请勿分享该文件、在聊天中贴密钥或将密钥放入仓库。跳过输入仍能导入已有作品。程序自动打开浏览器，默认 http://127.0.0.1:8765/ ，端口冲突时请打开终端显示的实际地址。保留终端，停止用 Control+C。再次启动仍运行同一条命令。

1. 在“原文”页点击“测试模型连接”。它发送一条不带小说的真实 JSON 请求，验证响应结构并显示模型和耗时，可能消耗少量额度。401 请检查密钥，402 检查余额，429 等待限流恢复。
2. 上传 UTF-8 TXT，点击“分析小说”。检查人物关系、视角、事件和场景后确认设定。要复测全自动质量，可直接确认而不改动。
3. 点击“AI 设计分支”，等复核结束。打开“剧本 → 剧情路线”跳到分歧点。可点“导出 JSON”保存作品。导入项目不会调用模型。
4. 本机 runs/运行编号/ 中按时间分别记录阶段输入、模型提示与原始答复、结构化输出、耗时及失败原因。编号在剧本下方显示。图片二进制和密钥会被过滤，小说正文和生成内容保留。记录不自动删除，分享前检查内容。

### 切换接口

如需手动配置，从 .env.example 复制到 .env，编辑后重启。环境变量优先。DeepSeek 默认设置如下，模型名可按账户支持情况修改。

```dotenv
LLM_PROVIDER=deepseek
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-v4-flash
LLM_API_KEY=填入你的密钥
```

- 其他在线接口用 `LLM_PROVIDER=compatible`，同时更换地址、模型名和密钥。例如 OpenAI 使用 https://api.openai.com/v1 ，Gemini 使用 https://generativelanguage.googleapis.com/v1beta/openai 。需支持 Chat Completions、Bearer、JSON 对象输出。请只向信任的地址发送对应供应商的密钥。禁止只改 URL 而留用原密钥。
- 本地 llama-cpp-python HTTP 服务用 `LLM_PROVIDER=llama-cpp`，地址形如 http://127.0.0.1:8899/v1 ，模型名和密钥与本地服务一致。支持带 schema 的 JSON 约束。服务须另外启动。
- 直接加载本地模型用 `LLM_PROVIDER=gguf` 和 `LLM_GGUF=/绝对路径/模型文件.gguf`，另运行 `.venv/bin/python -m pip install llama-cpp-python==0.3.38`。仓库不含模型权重。可用 [Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)。小模型可能误判身份、因果和情绪，需要作者复核。

其他系统可先运行 `python -m pip install -r requirements.txt`，再运行 `python launch.py`。仅绑定本机回环地址。不要将无鉴权服务暴露到公网。

### 图像接口

可选配置 IMAGE_API_KEY、IMAGE_BASE_URL（默认 https://api.openai.com/v1）、IMAGE_MODEL（默认 gpt-image-1）。调用 POST /images/generations，服务应返回 data[0].b64_json。如果供应商要求显式指定响应格式，可设置 IMAGE_FORMAT=b64_json。仅支持返回内嵌图片的服务。角色图按固定外貌加表情构造提示，无法保证每次生成的脸完全相同。也可直接上传 PNG、JPEG、WebP。未绑定素材时读者会看到占位标签。

密钥从进程环境或本机 .env 读取。在线分析、改编、复核会将原文或设定及剧本发送给所选服务，可能产生多笔费用。生成图片会发送相关人物或场景描述。不要提交密钥、未获许可的文本或私人项目。可选 DENGYU_SAMPLE 指向本机的项目文件，服务会通过 /sample 提供该文件，只有在访问范围受控时才设置。

## 创作与试玩

1. **原文**。选择 UTF-8 TXT 或直接粘贴小说，填标题，点“分析小说”。每次最多 3000 字符、180 个非空片段。保留行号和原文。中文双引号、直角引号及英文双引号内的文字独立标注。多行嵌套引号与没有引号的对话可能无法正确识别。
2. **设定**。在生成剧本前核对人物、关系、世界规则、场景起始行和事件。可修改、增删及指定玩家视角。参考原文证据修正模型判断。此时可导出仅含设定的项目，稍后导入继续。
3. **确认设定并改编**。模型标注引文，程序保留引号内外的所有非空文字，场景按起始行切换。用下拉框选择说话人、表情和地点，文本框改写台词。在演出编辑框中点击“恢复原文”可撤销这一段文字的改写。
4. **分歧建议**。检查位置和原著行动，修改替代行动、填写续写要求或在当前节点增加抉择。点击“AI 设计分支”。空建议时由模型找抉择。每条新分支由三句对白、一次转场、两个后续行动和分别对应的结局组成。新增节点记录来源、分歧依据和动机。自动复核后仍需检查人物身份、动机、代价、地点连续性。小模型可能漏报矛盾。审核不通过可直接编辑，或删除新增节点重试。
5. **连接与阅读**。剧情路线可跳转到分歧和后继节点。用“＋ 新剧情”创建新节点，通过“连接到”选择目标节点，支持回到主线和独立结局。原著首条边和原著终点锁定。应用前需处理断路或孤立节点。点击“应用并试玩”检查图并切换到当前节点。“原文直读”绕过分支和台词改写。“从头阅读”返回互动版。
6. **素材**。按角色 ID 绑定默认图和表情图，按场景 ID 绑定背景，改名不会丢图。只有发言人显示立绘。先选人物再选表情槽，单独上传或生成。项目内嵌图片，建议压缩后再导入。
7. 用“导出 JSON”保存完整作品，再以“导入项目”打开。日常创作无需直接编辑 JSON。浏览器单槽存档只保存当前剧本和阅读位置，刷新前请导出作品。旧版 example.json 支持只读试玩，不自动迁移。

## 运行路径与边界

- models.py 管理模型接口与 JSON Schema 校验。workflow.py 管理 analyze、cast、scenes、dialogue、branches、audit 六步。evidence.py 用原文中的亲属介绍、人物动作、地点和决策措辞补充小模型遗漏，存在误判可能。assets.py 管理图像生成。未将具体小说的姓名或结局写入生成函数。
- POST /studio/{stage} 同步执行。分析传 text 和 title，其余步骤传 book；对白和分支需要 approved=true。check 仅验证规则，art 需要 kind、id 和 face。网页通过 POST /jobs/{stage} 提交耗时任务，用 GET /jobs/{token} 轮询。结果在内存暂存，领取后移除，进程重启会丢失。
- 版本 2 项目以 source 保存原文，canon 保存可编辑设定，nodes 保存表演和边，assets 保存素材。节点 line 从 1 开始，id 从 0 开始。origin 区分原著、AI 新增及作者新增。edited 标出校订。原著文字可以在演出中改写，source 独立保留。
- 编译器检查引用、可达性、无环、原著路径和条件出口。requires 要求全部标记存在，先 clearFlags 后 setFlags。玩家点击选项只走已编译路径，模型不参与运行时判断。最多 200 个节点、2000 个展开节点。仅面向短篇，尚无跨章节记忆。

## 测试

```bash
python -m unittest -v
python -m pip install playwright
python -m playwright install chromium
# 保持 8765 服务运行，另开终端
python smoke.py
```

单元测试中的模型与图像服务替身只验证程序契约。浏览器默认测试旧版进度和分支。验收用原作及校订作品保存在私人工作区，未随仓库分发。真实本地推理、校订版试玩与在线 API 兼容性需分别评价，不以测试通过代替语义正确性。

真实模型浏览器回归可运行 `python live_check.py ../input.txt ../run-results`。它从原文开始，不导入旧设定或剧本，直接确认自动提取结果后生成。输出目录须为仓库之外的新目录。在线服务会实际处理原文并可能收费。通过仅表示流程可运行，剧情需逐条核对。

## 上游源码核查

八个仓库的 URL 和检出提交见 SOURCES。下列三个仓库有代码进入运行路径，原许可全文随附在 vendor 下。再分发时一并保留。

|项目|文件和处理|
|---|---|
|StoryWeaver，MIT|接入 TxtLoader、StructurePass._merge_into 和 RelationsPass._find_pairs。保留上游 cache.py 和两个 pass 模块，已调整日志与客户端依赖。新版分阶段提示、关系过滤与时间线由 workflow.py 和 evidence.py 管理。|
|InteractiveNarrativesUsingLLM，MIT|从 docs/app.js 提取 buildIndex、renderNode 和 DOM 绑定至 web/reader.js，加入 paint 调用。沿用原选项按钮及数字索引。编辑界面、存档、立绘适配为新增。|
|Text-Adventure-TUI，MIT 文本|原样保留 text_adventure_tui_lib/data_structures.py 和 game_state_manager.py，用 GameStateManager.set_flag、clear_flag、get_flags 编译路径。上游 LICENSE 版权行仍是占位符，README 标注 MIT，保留原文与来源，公开分发前建议向作者核实。|

其余五个仓库仅核查，未复制代码或素材。

|项目|核查结果与替代|
|---|---|
|daviburg/narrative-state-engine|框架 AGPL-3.0，内容另有许可。crew/tools/extraction.py 的 run_extraction、validate_extraction 面向会话轮次。本版使用 StoryWeaver 与独立复核，未引入会话工作流。|
|Vimpel-O-O/AI_Visual_Novel_Creator|script_generator.py 的 generate_script_rpy_file 输出 Ren’Py。README 仅说明教育和个人使用，未明确修改再分发，改用统一 JSON。|
|Taewan627/AI_visual-novel-creator|components/GamePlayer.tsx、SceneTree.tsx、services/geminiService.ts、utils/exportUtils.ts 未见明确开源授权。以 MIT 阅读器和本地编辑面板替代。|
|LudoNarrative/StoryAssembler|js/StoryAssembler/js/Condition.js 的 parts、test 及 State.js 未见明确项目许可，采用白名单布尔标记。|
|derekmerck/storytangl，MIT|engine/src/tangl/story/story_graph.py 的 StoryGraph 依赖 TraversableGraph、HasState 和运行时绑定。当前短篇只需条件跳转，已由上述状态模块与阅读器覆盖。|
