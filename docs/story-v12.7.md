# StoryForge v12.7 读者兼容协议

对应创作者端 76096e2 和读者基线 9a62b72。本阶段只处理已送达现有保存与发布接口的故事 JSON，未连接另一套数据库。

## 章节和坐标

- 章节保留 id、title、timelineColumnCount。nodes 按 timelineCol 从小到大稳定排序，同幕保持输入次序，缺失幕次以原数组下标补齐。旧作品继续使用节点下标。
- 播放、存档和 targetId 跳转使用节点身份与排序后的下标。素材以当前节点的幕次为准，空幕不产生额外对白。lane、order 仅作为元数据，不能改变播放顺序或遮挡层级。
- backgroundTracks、characterTracks、cgTracks、effectTracks 均以 startIndex 为起点，duration 为覆盖幕数，右端不含。无背景轨道命中时回退到 node.sceneId。只读取本作品或公共场景，快照内嵌允许的图片。
- 横坐标优先级为 x、slot、position、自动分配。left、midleft、center、midright、right 分别为 20%、34%、50%、66%、80%。重复 slot 先到先占，其余自动安排。旧 position 仍为 25%、50%、75%。人物缩放、表情和 CG 见 scene-layers.md。
- 含非空 bgmTracks 或 sfxTracks 的章节暂不支持发布，返回 400，原快照保留。音频资源和播放在后续阶段接入。

## 条件和存档

节点和选项均可附带以下可选字段，值为不区分顺序的非空字符串名称列表。名称区分大小写。

```json
{
  "conditions": {"requiresFlags": ["letter"], "forbiddenFlags": ["lost"]},
  "effects": {"setFlags": ["pass"], "clearFlags": ["letter"]}
}
```

1. 新章、章节目录进入和重读均从空集合开始。当前不使用 flagsSchema 初始化，不跨章继承。
2. 必需标记全部存在且禁止标记全部不存在时进入节点，否则顺序跳过。先设置再清除，同名时清除优先。
3. 用节点执行后的状态筛选选项，选中后先应用选项效果，再按 targetId 跳转。全部不可用时允许顺序推进。跳过余下全部节点时显示章节结束。
4. 发布时按节点与标记集合联合遍历，剔除不可达内容，仅为被跳转但始终跳过的节点保留 ID。单章最多检查 50000 个状态，另设 500000 的累计工作量上限（每状态计入节点、活动标记及选项数量）。超限拒绝发布，不截断剧情。
5. 手动存档与自动进度均记录 version、chapter、nodeId、index 和执行后的 flags。恢复时不重复执行进入条件及效果。旧存档回退到 index 和空集合，跨发布版本仍禁用续读。

## 验收

在项目根目录执行 python -m tests.browser 和 python -m tests.pipeline。二者使用临时数据库。tests/v127.py 通过真实保存与发布接口提供含同幕、空幕、条件跳转、回环、站位冲突及存读档的样例。
