import pathlib

readme = pathlib.Path('README.md')
s = readme.read_text(encoding='utf-8')

start = s.index('## v12.6 时间线剪辑台')
end = s.index('## 运行方式一：')
block = """## v12.6 时间线剪辑台（通用轨道 / 剪映式）

进入故事编辑器后点章节标题旁的「▦ 时间线视图」即可打开。它不是"台词一行、背景一行、人物一行"的固定表格，而是**剪映式通用轨道**：

- **每一列 = 一幕**（一个剧情节点），横向可无限滚动。
- **每一行 = 一条轨道**，轨道本身没有名字、没有类型，只是容器。
- **节点自己带类型**：台词节点 / 旁白节点 / 选项节点 / 背景节点 / 人物节点 / 音乐节点 / 音效节点。编辑器识别类型后自动决定它在画面里的位置——背景铺在背后、人物立绘站在中间、台词落在下方对话框、音乐进入这一幕自动播放、音效进入这一幕响一次。
- 同一格里可以叠多个节点（比如一幕同时登场 6 个人），超过 4 个会自动折叠成「＋N 个节点」（悬停可看名单）。

### 怎么用

| 想做的事 | 操作 |
| --- | --- |
| 看某一幕 | 点这一列任意一格（幕号、台词、背景、人物任意一个都行）→ 上方预览与右侧「这一幕的构成」立刻切到那一幕 |
| 把节点放到别的轨道 | 按住节点往另一条轨道的某一列拖，松手即落位：台词节点换列 = 重排剧情顺序，背景/人物节点换列 = 改它从第几幕开始，音乐/音效节点换列 = 改它在第几幕触发 |
| 新建节点 | 点轨道左侧的 ＋ → 菜单里选「台词节点 / 旁白节点 / 互动选项 / 背景节点 / 人物节点 / 音乐节点 / 音效节点」，**默认落在你当前所在的那一幕、就落在这条轨道** |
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

剪辑台代码以 `storyforge_creator_center.html` 内**第二段 `<script>`** 为准（源码参考副本在 `_tmp_scripts/_ts_studio2.js`）。它通过主脚本暴露的 `window.__sf` 读取编辑器内部状态（`storyData / storyScenes / activeStoryWork / activeChapterId` 都是 `let`，外部脚本读不到），并 wrap 了 `renderStoryEditor` 以便任何保存后自动刷新。

"""
s = s[:start] + block + s[end:]
readme.write_text(s, encoding='utf-8')

mg = pathlib.Path('MIGRATION_GUIDE.md')
t = mg.read_text(encoding='utf-8')
i = t.find('## v12.6')
if i >= 0:
    t = t[:i].rstrip() + """

## v12.6：时间线剪辑台（通用轨道）

- 前端 `storyforge_creator_center.html` 第二个 `<script>` 为剪辑台模块：轨道只是容器，节点自带 `kind`（台词/旁白/选项/背景/人物/音乐/音效），预览时按类型自动归位（背景在后、立绘在中、台词在下、音乐自动播）。
- 节点与素材片段新增可选字段 `lane`（第几条轨道）；缺省时自动取默认轨道（剧情 0 / 背景 1 / 人物 2 / 音乐·音效 3）。旧作品无需迁移。
- 交互：点任意一格跳幕；拖拽节点换轨道/换幕（台词节点换列即重排剧情）；轨道 ＋ 菜单在图示位置插入对应类型节点（默认落在当前幕与当前轨道）；双击改覆盖幕数。
- `saveStoryNode` 支持 `window.__tsInsertAt / __tsInsertLane`（在指定幕插入节点）；`saveMediaTrack / saveAudioTrack` 支持 `window.__tsWantLane`（记住插入到哪条轨道）。
- 后端 `ai_pipeline.assign_lanes(chapters)` 在 Agent 6 自检后执行，给 AI 生成的故事补齐 `lane`，结果写入 `media_audit.lanes_assigned`。
- 剪辑台覆盖层 `z-index:900` < 节点弹窗 1000 < 游玩预览 3000；试玩点击画面推进的监听也在该模块内。
"""
mg.write_text(t, encoding='utf-8')
print('docs updated')
