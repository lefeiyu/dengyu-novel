# 灯屿 · 小说转互动视觉小说

在原项目上增加分阶段改编、作者审核和角色素材库。支持运行真实本地模型或调用兼容 API。**未配置模型时不会生成小说**，只提供已有项目的试玩和编辑。旧版模板只保留为程序回归样例。

## 本地启动

建议 Python 3.12，在仓库根目录操作。

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell 使用 .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# 按下文设置需要的模型环境变量，然后启动
python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

浏览器访问 http://127.0.0.1:8765 。单进程服务，无鉴权，勿裸露到公网。运行期间不要启动多个 worker。修改环境变量后重启服务。

### 语言模型

选择一种方式。若同时配置，本地 GGUF 优先。

- **本地**。下载 [Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) 的 Q4_K_M 文件，遵守权重许可。权重约 1.1 GB，不会随仓库分发。下例适用于有对应 wheel 的 CPU 环境。模型使用 ChatML、8192 上下文、两线程和约束解码。首次加载需要时间，双核上一篇短篇可能需要几分钟。小模型对身份、因果和情绪判断可能出错。
- **远端**。服务需支持 Chat Completions、Bearer 和 JSON 对象输出。设置 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL。默认地址为 OpenAI v1。可换成 DeepSeek 的 https://api.deepseek.com/v1 或 Gemini 的 https://generativelanguage.googleapis.com/v1beta/openai 和对应模型名。兼容性需实际测试。模型若不支持 response_format 或输出长度参数，需要调整 models.py。

```bash
# 本地方式
python -m pip install llama-cpp-python==0.3.38 --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
export LLM_GGUF=/absolute/path/to/qwen2.5-1.5b-instruct-q4_k_m.gguf

# 或使用在线服务，以下为 Bash
unset LLM_GGUF
read -rsp 'LLM Key ' LLM_API_KEY
export LLM_API_KEY
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4o-mini
```

### 图像接口

可选配置 IMAGE_API_KEY、IMAGE_BASE_URL（默认 https://api.openai.com/v1）、IMAGE_MODEL（默认 gpt-image-1）。调用 POST /images/generations，服务应返回 data[0].b64_json。如果供应商要求显式指定响应格式，可设置 IMAGE_FORMAT=b64_json。仅支持返回内嵌图片的服务。角色图按固定外貌加表情构造提示，无法保证每次生成的脸完全相同。也可直接上传 PNG、JPEG、WebP。未绑定素材时读者会看到占位标签。

密钥只从进程环境读取。在线分析、改编、复核会将原文或设定及剧本发送给所选服务，可能产生多笔费用。生成图片会发送相关人物或场景描述。不要提交密钥、未获许可的文本或私人项目。可选 DENGYU_SAMPLE 指向本机的项目文件，服务会通过 /sample 提供该文件，只有在访问范围受控时才设置。

## 创作与试玩

1. **原文**。选择 UTF-8 TXT 或直接粘贴小说，填标题，点“分析小说”。每次最多 3000 字符、180 个非空片段。保留行号和原文。中文双引号、直角引号及英文双引号内的文字独立标注。多行嵌套引号与没有引号的对话可能无法正确识别。
2. **设定**。在生成剧本前核对人物、关系、世界规则、场景起始行和事件。可修改、增删及指定玩家视角。参考原文证据修正模型判断。此时可导出仅含设定的项目，稍后导入继续。
3. **确认设定并改编**。模型标注引文，程序保留引号内外的所有非空文字，场景按起始行切换。用下拉框选择说话人、表情和地点，文本框改写台词。在演出编辑框中点击“恢复原文”可撤销这一段文字的改写。
4. **分歧建议**。检查位置和原著行动，修改替代行动、填写续写要求或在当前节点增加抉择。点击“AI 设计分支”。空建议时由模型找抉择。新增节点记录来源、分歧依据和动机。自动复核后仍需检查人物身份、动机、代价、地点连续性。小模型可能漏报矛盾。审核不通过可直接编辑，或删除新增节点重试。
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

真实模型浏览器回归可运行 `python live_check.py ../input.txt ../approved.json ../run-results`。先在设定页导出与 TXT 完全一致的已审核项目。脚本保留本次自动分析，在审核步骤导入已确认设定，再生成剧本与分支。输出目录必须是仓库外的新目录。在线服务会实际处理原文并可能收费。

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
