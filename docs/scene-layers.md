# 读者端演出轨道

沿用章节节点下标和共享的 activeTracks。startIndex 从 0 开始，duration 以节点数计，默认 1。所有扩展字段均可省略。按当前节点求值，跳转和读档无需重放前文。

以下为章节中可合并的示例，ID 需要替换成作品中的真实素材 ID。

```json
{
  "backgroundTracks": [{"assetId": 12, "duration": 8}],
  "characterTracks": [
    {"assetId": "a", "position": "left", "duration": 8},
    {"assetId": "b", "position": "right", "duration": 8},
    {"assetId": "a", "startIndex": 2, "expressionId": "smile", "x": 32, "y": 2, "scale": 0.95, "zIndex": 2}
  ],
  "cgTracks": [{"assetId": 13, "startIndex": 4, "duration": 2}],
  "effectTracks": [{"kind": "warm", "duration": 4}]
}
```

- position 取 left、center、right，对应宽度的 25%、50%、75%。省略时按人数均分。x 从左起算（0 到 100），优先于 position。y 从人物层底部向上起算（-100 到 100），单位均为百分比。scale 围绕底部中心缩放（0.1 到 3）。zIndex 限于人物层内（-100 到 100）。数值请使用 JSON 数字。
- 同一人物的重叠轨道按数组顺序覆盖站位参数。最末活动轨道指定表情，省略或失效时使用默认立绘。expressionId 引用角色 expressions 中的 id，快照仅附带被引用表情的 id 和 image。建议同一人物使用对齐的透明画布。speaker 按人物名称匹配。
- 背景和 CG 分别取最后一个有素材的活动轨道，均引用现有场景库。CG 覆盖背景和人物，结束后显示当前节点对应的分层画面。effectTracks 可叠加 mist、warm 和 vignette。
- 已发布快照无需迁移。新轨道通过原有保存和发布流程生效。本次未增加作者端编辑控件。运行 python -m tests.browser 可使用临时数据库回归。
