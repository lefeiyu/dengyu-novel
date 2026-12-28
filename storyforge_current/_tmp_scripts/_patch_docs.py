import pathlib

readme = pathlib.Path('README.md')
s = readme.read_text(encoding='utf-8')

anchor = "## 运行方式一：直接双击 HTML（本地体验）"
block = """## v12.6 时间线剪辑台（剪映式多轨视图）

进入故事编辑器后，章节标题旁会出现「▦ 时间线视图」按钮，点开即进入全屏剪辑台。它把「一个章节」摊平成一排**幕**：每一列 = 一幕（= 一个剧情节点），每一行 = 一条素材轨。

| 行 | 含义 | 单元格里能看到什么 |
| --- | --- | --- |
| 幕 | 幕号 | `09 / 场景` 这样的幕号与节点类型 |
| 台词 | 剧情节点 | 节点类型徽标 + 说话人 + 台词开头，右上角 ✎ 直接编辑该节点 |
| 背景 | `backgroundTracks` | 场景缩略图 + 场景名，段首一个 × 删除整段；同一段会按列铺开，看得出"哪张背景从第几幕用到第几幕" |
| 人物 | `characterTracks` | 每位登场角色的头像 + 名字，一眼看清"谁在哪一幕登场" |
| 音乐 | `bgmTracks` | ♫ 事件名 + ×，事件点落在它生效的那一幕 |
| 音效 | `sfxTracks` | ⚡ 事件名 + × |

操作逻辑：

1. **点任意一列（幕号 / 台词 / 背景 / 人物 / 音乐 / 音效任一格）** → 预览立刻跳到那一幕，整列高亮，右上方「这一幕的构成」列出：节点类型、说话人、背后的场景、登场人物、音乐音效、台词预览。
2. 上方 **预览窗口**就是玩家看到的画面：背景图 + 立绘（说话者带高光）+ 底部台词框，和正式试玩完全一致。
3. **▶ 播放** 每 1.5 秒推进一幕（可 ⏸ 暂停）；**⏮ 第一幕 / ◀ 上一幕 / 下一幕 ▶** 单步走。
4. **▶ 从这一幕试玩** → 关掉剪辑台、直接以当前选中幕为起点打开正式游玩预览；试玩中**点击画面任意处**（或点「继续」）就推进到下一幕。选项幕需要点选项，不会误跳。
5. **＋**（背景 / 人物 / 音乐 / 音效行）→ 打开原来的素材弹窗，并且**触发节点默认已经选在你当前所在的那一幕**，不用再手动找。
6. **✎**（台词格右上）→ 打开节点编辑弹窗，保存后剪辑台自动刷新、仍停在原来那一幕。**×** 删除该轨道片段。
7. 多章节作品，顶部有章节下拉，切换章节不丢剪辑台。

### 验证记录

- 作品 12（41 幕 / 8 场景 / 11 立绘）：打开剪辑台 246 个格子、6 条轨；点第 12 幕 → 雪堡背景 + 4 位角色；点第 20 幕 → 教堂背景 + 6 位角色；点第 30 幕 → 选项节点显示两条选项 pill；点第 25 幕再点背景行 ＋ → 弹窗层级正常、触发节点默认「第 25 个」。
- 播放按钮 3.2 秒内从幕 1 走到幕 3；「从这一幕试玩」在幕 20 打开预览显示 20/41，点击画面后 21/41。
- 层级：剪辑台 `z-index:900`，节点编辑弹窗 1000、游玩预览 3000，互不遮挡。
- 截图：`screenshots_v12.6/时间线剪辑台_第12幕.png`、`screenshots_v12.6/游玩预览_点画面继续.png`。

### 维护提示

剪辑台代码以 `storyforge_creator_center.html` 内**第二段 `<script>`** 为准（源码参考副本在 `_tmp_scripts/_ts_studio.js`）。它通过主脚本暴露的 `window.__sf` 读取编辑器内部状态（`storyData / storyScenes / activeStoryWork / activeChapterId` 都是 `let`，外部脚本读不到），并 wrap 了 `renderStoryEditor` 以便任何保存后自动刷新。

"""
assert s.count(anchor) == 1
s = s.replace(anchor, block + anchor)
readme.write_text(s, encoding='utf-8')
print('readme ok')

mg = pathlib.Path('MIGRATION_GUIDE.md')
t = mg.read_text(encoding='utf-8')
add = """
## v12.6：时间线剪辑台

- 前端 `storyforge_creator_center.html` 新增第二个 `<script>`（剪辑台模块，约 500 行，含独立的 `.ts-*` 样式注入）与主脚本末尾的 `window.__sf` 状态桥；`startPlayer()` 新增第 4 个参数 `startAt`，可从指定幕开始试玩；游玩预览「继续」旁新增「或点击画面任意处继续」提示。
- 不改数据模型：一幕 = 一个节点下标；背景 / 人物 / 音乐 / 音效继续沿用原有 `backgroundTracks / characterTracks / bgmTracks / sfxTracks` 的 `startIndex + duration`，剪辑台只是把它们按列铺开呈现。
- 「＋」新增片段时，触发节点默认取当前选中幕（wrap 了 `openMediaTrackModal / openAudioTrackModal`）。
- 层级：剪辑台覆盖层 `z-index:900` < 节点弹窗 1000 < 游玩预览 3000。
"""
assert '## v12.6' not in t
mg.write_text(t.rstrip() + "\n" + add, encoding='utf-8')
print('migration ok')
