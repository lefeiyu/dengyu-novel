# 灯屿 · 小说转互动视觉小说

个人本地实验。Python 3.11+（实测 3.12），无需 Node、数据库或 GPU。在项目根目录执行以下命令。

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell 改用 .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

打开 http://127.0.0.1:8765 。服务无鉴权，限本机使用。网页启动时自动以模拟模式加载原创短篇《雾港来信》。内置灯塔背景和简笔立绘为本项目原创占位图。

## 体验和创作

1. 点击五次“继续”，存档。选择“循原著前行”再继续可看到小船靠岸。读档后选“留下另一封信”，拆信进入另一结局。
2. 上传 UTF-8 TXT 或粘贴文本，点击“生成剧本”。第一行兼作标题。每次最多 3000 字符、150 行，长篇请按片段实验，片段间没有自动记忆。模拟模式每个非空行是一个节点，用“阿遥（笑）：你好。”标记人物和表情。其他行视为旁白。模拟提取按关键词和共现工作，事件按原文顺序，分支用固定回信模板。整段作为一个提取单元，共现关系最多五对。无署名角色时上游关系阶段会跳过时间线。
3. 节点下拉框可跳到对应节点的首条可达路径。核对原文行号，在节点 JSON 里修改对白、人物、表情、场景或选项，点“应用并检查”。删除会尝试绕过单出口节点或移除指向它的选项，同时清理因此无法继续的入口。复杂条件、孤立节点请在完整 JSON 中一起调整。未应用的编辑在切换节点时丢失。
4. 在“场景与立绘”选背景、角色默认图或当前表情图。表情图优先，透明 PNG 效果较好。当前只显示发言人。背景跟随 scene。素材以内嵌数据保存在导出的项目中，建议使用小图。
5. “原著记忆与完整剧本”可编辑设定、增删角色和分支。应用后再导出 JSON。项目默认仅在内存，刷新前请导出。浏览器 localStorage 单槽只保存剧本节点和进度，换项目后要先导入相同剧本才能读档。共用电脑上注意清理站点数据。

## 真实模型（尚未用真实密钥测试）

使用支持 Chat Completions、Bearer 和 JSON 对象输出的兼容服务。启动前在终端配置环境变量，下面使用 Bash 隐藏输入。密钥仅由服务端读取。

```bash
read -rsp 'API Key ' LLM_API_KEY
export LLM_API_KEY
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4o-mini
python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

可换为 https://api.deepseek.com/v1 或 https://generativelanguage.googleapis.com/v1beta/openai ，同时设置账户支持的模型名。不同供应商对 max_tokens 和 response_format 的支持可能不同。未实测在线兼容性、生成质量、成本和延迟。

在页面勾选“发送文本至…”才启用在线调用。勾选后生成会发送原文、设定及剧本，执行结构提取、关系、冲突、时间线、改编和复核，多次请求可能收费。勾选状态下导入、删除和应用修改也会发送项目文本进行复核。只使用有权发送的文本。取消勾选后仅执行本地校验。在线失败会显示错误，不会自动切换为模拟。结构校验可以拒绝坏图，无法保证剧情合理。离线只检查未登记人物及部分“绝不…”承诺，在线另调用模型复核，均需人工判断。

## 接口与格式

- GET /mode 返回可用模型名，POST /run 接受 `{"text":"小说","real":false}` 或 `{"book":项目对象,"real":false}`。返回 book、tree 和 warnings。完整样例见 example.json。模型与阅读器不执行剧本代码。
- book.source 为逐行去除两端空白的原文，canon 保存 characters、locations、objects、events、social_graph、timeline、conflicts、world。nodes 用 id 唯一标识，入口 0。line 从 1 开始，invented 标记新增内容，新增行号指向改编依据。speaker 为空代表旁白。assets 键为 景/场景、角色/* 和 角色/表情。
- choices 每项含 text、nextId，可附 requires、clearFlags、setFlags 字符串数组。初始标记为空，要求全部满足才显示，先清除后设置。空选项数组代表结局。Python 将每条路径展开为独立状态，tree.original 对应作者节点，前端只沿编译后的 nextId 前进。暂限无环、最多 200 个作者节点、2000 个展开节点。拒绝悬空跳转、不可达节点、无可选出口。事件由点击选项触发。
- app.py 负责流程与校验，vendor 保存上游模块，web/reader.js 负责跳转，web/studio.js 负责编辑、素材及存档。

## 验证

```bash
python -m unittest -v
# 浏览器测试需另开终端，保持 8765 服务运行
python -m pip install playwright
python -m playwright install chromium
python smoke.py
```

单测包含模拟 HTTP 响应的六次模型调用，未访问在线模型。浏览器测试覆盖上传、两条路径、读写进度、编辑、导入导出、删除和图片绑定。

## 上游源码核查

八个仓库的 URL 和检出提交见 SOURCES。下列三个仓库有代码进入运行路径，原许可全文随附在 vendor 下。再分发时一并保留。

|项目|文件和处理|
|---|---|
|StoryWeaver，MIT|复制 storyweaver/ingestion/formats/txt.py 的 TxtLoader 和 extraction/cache.py 的 ExtractionCache。接入 extraction/pass_structure.py 的 StructurePass.run、_merge_into 与 pass_relations.py 的 RelationsPass.run、_find_pairs、_build_social_graph、_build_timeline。移除原客户端类型导入和进度条，替换日志，调整输出预算与时间线提示。缓存仅存在于单次请求临时目录。|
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
