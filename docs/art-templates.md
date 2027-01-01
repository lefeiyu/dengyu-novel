> **【已归档草稿 · 请以 v1.0 为准】** 本文档为早期草稿，“人物占高 88%–92%”“左侧 1/3 站位带”“双人同屏立绘一前一后”“胸像单独重新生成”等表述已由正式模板包 v1.0 取代。当前运行规则为：头顶到胯部、人物占素材高 95%–96%、头高 27%–28%、舞台高 93%、中央 35%–65% 站位带、非 CG 单人焦点、胸像只裁母版、双人只进 CG。详见 [visual-templates-guide.md](visual-templates-guide.md)。

---

# StoryForge 互动小说美术制作模板（v1）

> 目标：让同一部作品里的**人物立绘**与**场景背景**看起来是同一个摄影师、同一个画师、同一个世界拍的。
> 所有模板的 prompt 都按「主体 / 构图 / 光 / 画风 / 渲染 / 禁止项」六段写，顺序固定，可复现。

---

## 0. 先修三个硬伤（不改这三处，模板再好也白搭）

| 位置 | 现状 | 后果 | 改成 |
|---|---|---|---|
| `backend/image_engine.py:395` `build_prompt('character')` | 硬编码 `full body, standing, centered` | 立绘全是全身像，塞进 16:9 舞台后只能缩到 40% 高，脸只有画面 6% | `upper body, bust shot, cut at hip, occupies 90% of frame height` |
| `backend/image_engine.py:90` `character_size()` | 512×768 | 全身图 + 小画布 = 脸部像素极少，表情糊 | 832×1248（本地）/ 1664×2496（Seedream 5.5） |
| `backend/image_engine.py:384` `default_negative('character')` | 禁了 `shadow, cast shadow, floor` | 合成后人物悬浮、没有接触阴影，像贴纸 | 只保留 `background scenery, multiple people`，阴影在合成层加 |
| `backend/image_engine.py:311` `_generate_seedream` | 不接收 negative | 云端路径所有负面词全部失效 | Seedream 无 negative 字段，把禁止项写进正向句子末尾：`Do not include: ...` |

---

## 1. 全局画风锚 STYLE_BLOCK（唯一常量，所有图共用）

**规则：角色、背景、封面、CG 都必须以同一串 STYLE_BLOCK 结尾。禁止角色和背景各写一套 art style。**

### 预设 A｜日系清新（对应你现在的海边 demo）

```
STYLE_BLOCK_A = japanese anime illustration, modern TV anime style, clean uniform 1.5px lineart,
3-step cel shading with soft terminator line, crisp edges, slightly desaturated pastel highlights,
no cross-hatching, no painterly brush strokes, consistent facial feature construction (same eye shape,
same nose dot, same lip rendering for every character in this project)
```

### 预设 B｜暗调胶片（悬疑、恐怖、民国）

```
STYLE_BLOCK_B = semi-realistic anime illustration, muted cinematic grading, 2-step cel shading with
soft airbrush gradients, fine grain film texture, deep blacks crushed to #14100E, warm sodium highlights,
limited palette of 6 colors, subtle chromatic aberration on edges
```

### 预设 C｜国风工笔（三国、古风）

```
STYLE_BLOCK_C = chinese gongbi illustration, ink outline with varying weight, mineral pigment flat fill,
silk texture grain, restrained palette of vermilion / indigo / ochre / bone white,
no western perspective distortion, decorative cloud and mist rendering
```

### 色板锁死（每个项目选 6 个 hex，写进 prompt）

```
PALETTE = #E8E3DA bone white, #2B3A4A indigo, #C8553D vermilion, #8A7B62 ochre, #6E8B74 moss, #1C1A17 ink
```

> 用法：在 prompt 里写 `palette limited to {PALETTE}`。不锁色板，十张图会出现十种色调。

---

## 2. 模板 A｜半身立绘（主力资产，90% 的场次用它）

**用途**：站在场景里说话的角色。这是数量最多、最影响观感的一类图。

**参数**

| 项 | 值 |
|---|---|
| 画幅 | 2:3 竖版，1664×2496（Seedream）/ 832×1248（本地） |
| 取景 | 头顶到胯部（cut at hip），**不要腿、不要脚** |
| 人物占画面高 | **88%–92%**（头顶留 4–6% 呼吸空间，底部切在胯） |
| 人物占画面宽 | 55%–70%，水平居中 |
| 视角 | 平视，四分之三侧身，看向画面左侧约 15° |
| 背景 | 纯色中性灰 `#B8B8B8`（便于抠图），或直接要透明底 |
| 透明 | Seedream 5.5 原生 RGBA；本地 SD 走 rembg |
| 阴影 | 不要地面投影，合成层加 |

**Prompt 正文（复制即用，替换 {} 部分）**

```
{角色外观：性别、年龄段、发型发色、瞳色、服装、配饰}, one person only,

[composition] upper body portrait, from top of head down to the hip, cut at hip, no legs, no feet,
the figure occupies 90% of the image height, horizontally centered, eye level camera,
three-quarter view, body turned about 30 degrees to the viewer's left, face turned back toward viewer,
direct eye contact with the viewer, shoulders relaxed, arms visible above the waist,
the top of the head has 5% empty margin, the bottom edge cuts through the hip,

[light] {LIGHT_SPEC：soft key light from upper-left at 45 degrees, 5600K neutral white,
gentle cool rim light on the right shoulder, soft fill from below at 20% intensity},

[background] plain flat neutral gray #B8B8B8, completely uniform, no scenery, no gradient, no props,

[style] {STYLE_BLOCK}

[render] clean uniform lineart, crisp silhouette edge, clearly separated hair strands,
fabric folds readable, eyes with consistent highlight placement as the project style guide,

[exclude] full body, legs, feet, shoes, wide shot, zoomed out, multiple people, second character,
background scenery, room, street, sky, floor, ground shadow, drop shadow, text, watermark, signature,
cropped head, cut off face, deformed hands, extra fingers, blurry face
```

**为什么这样写**

- `cut at hip` + `occupies 90%` 是解决"人物太小"的唯一有效组合：模型只有看到"取景到胯 + 撑满画面"两个条件，才会把头画大。
- 明确 `no legs, no feet`——不写这句，模型会自作主张补全全身。
- 纯灰底而不是纯白：抠图算法对灰底边缘判定更稳，也更不容易被人误以为是"背景"。
- 光照写死在 prompt 里而不是靠模型猜，才能和背景对上。

---

## 3. 模板 B｜胸像特写（对话情绪镜头）

**用途**：一句话说完、需要给表情的时候切进去，一秒钟提升电影感。

| 项 | 值 |
|---|---|
| 画幅 | 1:1 或 4:5 |
| 取景 | 头顶到锁骨（bust） |
| 脸部占比 | **画面高的 55%–60%** |
| 留白 | 头顶 6%，两侧各 8% |

```
{角色外观}, one person only, close-up bust portrait, from top of head to collarbone,
the face occupies 58% of the image height, centered, eye level, facing viewer directly,
{情绪：eyes slightly narrowed / lips parted / gaze lowered},
[light] {LIGHT_SPEC 同模板 A},
[background] plain flat neutral gray, uniform,
[style] {STYLE_BLOCK}
[exclude] full body, torso below chest, hands, background scenery, text, watermark, blurry
```

**用法建议**：每章 3–5 次即可，多了会碎。用在"决定性台词"上。

---

## 4. 模板 C｜场景背景（16:9，永远不含人）

**用途**：所有场景底图。一张背景要能撑 10–20 个节点，所以构图必须"留位置给人物"。

| 项 | 值 |
|---|---|
| 画幅 | 16:9，2560×1440（2K） |
| 地平线 | 画面高的 **56%–60%** |
| 相机高度 | 站立平视 1.6m（不要俯拍，否则人物贴上去会飘） |
| 透视 | 一点透视，消失点在中央偏上 |
| 焦段感 | 24–28mm 广角，深景深 |
| 人物站位区 | **左侧 1/3 或右侧 1/3 保持低对比、结构简单**（不要在该区域放复杂纹理） |
| 对话框区 | 底部 22% 保持简洁、偏暗（UI 会压在这里） |
| 禁止 | 人、人影、文字招牌、镜头畸变 |

```
{场景描述：地点、时代、天气、时间}, wide establishing shot, no people, no characters, no silhouettes,

[composition] one-point perspective, vanishing point slightly above center, horizon line at 58% of frame height,
camera at standing eye level 1.6m, 26mm wide angle, deep depth of field, everything in focus,
the left third of the frame is visually simple and low contrast (reserved staging area for a character),
the bottom 22% of the frame is simple and slightly darker (reserved for dialogue UI),

[light] {LIGHT_SPEC：key light direction, color temperature, intensity, ambient fill, practical lights},
atmosphere: {volumetric light shafts / drifting dust / light rain},

[palette] palette limited to {PALETTE},

[style] {STYLE_BLOCK}

[exclude] people, person, human figure, crowd, text, letters, signage with words, watermark, logo,
tilted horizon, fisheye distortion, extreme close-up, blurry foreground
```

**关键点**：`the left third is visually simple` 这句决定了人物站上去会不会"打架"。你现在 demo 里人物站在树和栏杆前，就是因为背景没留位。

---

## 5. 模板 D｜双人同框（互动镜头）

**用途**：两人对话、对峙、并肩。整章 1–2 次，别滥用。

**规则：只允许"一前一后"，禁止"两人同尺寸并排"**——并排必然穿帮。

| 角色 | 画面高占比 | 位置 | 清晰度 |
|---|---|---|---|
| 前景（说话的人） | 70%–78% | 左 1/3 或右 1/3 | 锐利 |
| 后景（听的人） | 45%–55% | 另一侧 1/3，略微重叠 | 略软 |

```
two characters in one frame, {角色A 外观} in the foreground on the left third,
occupying 75% of the frame height, sharp focus;
{角色B 外观} in the midground on the right third, occupying 50% of the frame height,
slightly softer focus and slightly smaller in scale, partially overlapped by A's shoulder,
their eyelines meet, A turned slightly toward B,
[light] single shared light setup: {LIGHT_SPEC}, consistent color temperature on both figures,
[background] {场景，虚化 30%},
[style] {STYLE_BLOCK}
[exclude] three or more people, identical size figures, side-by-side lineup, cut off heads, text
```

---

## 6. 模板 E｜CG 必杀图（每章一张）

**用途**：一章只做 1 张的高潮插图，玩家会截图传播的那种。

| 项 | 值 |
|---|---|
| 画幅 | 16:9 满幅 |
| 构图 | 对角构图 / 极端特写 / 低角度仰拍，三选一 |
| 人物 | 允许入画、允许肢体交叠、允许遮挡 |
| 光影 | 可以夸张（单一强光源 + 大面积阴影） |

```
cinematic key visual, 16:9 full-bleed illustration, {事件：谁在哪对谁做了什么},
dramatic diagonal composition, extreme {low angle / close-up / silhouette},
single strong {key light source} carving the figures out of darkness, deep shadow occupying 60% of frame,
characters fully integrated into the environment: contact shadows on ground, color-graded to the scene,
atmospheric particles, {STYLE_BLOCK}, subtle vignette, film grain
[exclude] text, watermark, flat lighting, pasted-on figures, mismatched color temperature
```

---

## 7. 模板 F｜证据 / 道具卡（推理线必备）

**用途**：山河旅探式的"证据链"。你的 `evidenceIndex` 正好可以挂这个。

| 项 | 值 |
|---|---|
| 画幅 | 1:1 |
| 构图 | 单件物件居中，四周留 15% |
| 光 | 左上 45° 硬光，浅景深 |
| 底 | 旧纸 / 木桌 / 布面，三选一，全项目统一 |

```
single object still life, {物件}, centered, 15% margin on all sides,
top-down 30 degree angle, soft directional light from upper-left, shallow depth of field,
resting on {统一底材：aged paper with foxing stains},
muted palette matching {PALETTE}, subtle wear and dust, macro detail on texture,
{STYLE_BLOCK}
[exclude] text, labels, hands, multiple objects, bright saturated colors, reflection glare
```

---

## 8. 画风统一：六步落地法

### 第 1 步｜先做一张"定妆照"（Style Anchor）

先只生成 **1 张**「主角 + 所在场景」同框图，人工确认满意后，**把它固定为整个项目的参考图**。
之后每一张角色图、每一张背景图，都把这张作为 image reference 传进去（Seedream 支持参考图，本地可用 IP-Adapter）。

> 这是最有效的一步。文字描述再精确，也不如一张图对模型说"就要这个感觉"。

### 第 2 步｜STYLE_BLOCK 收敛成一个常量

现在 `prompt_taxonomy.py` 里角色有 C5「艺术风格」（anime illustration / ink wash / cyberpunk…），背景有 B3「美术风格」（anime background / watercolor / pixel art…），**两套词表各自独立**——这就是画风漂移的根源。

改法：删掉两边的 art style 字段，统一读 `STYLE_BLOCK`，由项目级 `.env` 或作品级 `art_style` 决定用 A/B/C 哪个预设。

### 第 3 步｜色板写死 6 个 hex

在作品级配置里存 `PALETTE`，所有 prompt 末尾拼 `palette limited to ...`。

### 第 4 步｜光照由场景决定，角色继承

生成背景时先定 `LIGHT_SPEC`（方向 / 色温 / 强度），**把它写进 story JSON 的 scene 字段**；生成角色时读同一条。

```
scene.light = { "dir": "upper-left 45", "temp": "5600K", "key": "soft", "rim": "cool #9FC3E0" }
```

没有这一步，就会出现你现在的情况：亮到发白的天海，配一个暗黑西装男。

### 第 5 步｜上色级数与线宽统一

写进 STYLE_BLOCK：`3-step cel shading` + `1.5px lineart`。不要有的图厚涂、有的图赛璐璐。

### 第 6 步｜合成层统一后处理（前端/后端都能做）

1. **接触阴影**：人物脚下加一个椭圆柔和阴影，透明度 18–25%，模糊半径 = 人物宽度 8%。
2. **色温统一**：人物叠一层场景主色的 `mix-blend-mode: soft-light`，不透明度 12%。
3. **边缘光**：人物右侧加 1px 冷色描边（对应背景的 rim light 方向）。
4. **轻微颗粒**：整屏统一叠加 4% 噪点，把人物和背景"粘"在一起。

做完这四步，即使是分别生成的两张图，也能看起来像同一次拍摄。

---

## 9. 舞台参数（前端轨道怎么摆）

你的 `characterTracks` 用「舞台百分比」定位，所以立绘按这套数字摆：

| 轨道字段 | 值 | 说明 |
|---|---|---|
| height | **78%** | 半身立绘在舞台里的可见高度 |
| bottom / y | **96%** | 底部略低于画面底边，切掉不留白 |
| x | 单人居中 50%，双人 28% / 72% | |
| anchor | bottom-center | 缩放时脚不跑 |
| 层级 | 背景 < 后景角色 < 前景角色 < CG < UI | |

**为什么是 78% 不是 100%**：留 18% 给对话框压住，同时保证头顶不顶到画面边。

---

## 10. 验收清单（每批图生成后过一遍）

- [ ] 人物是否切在胯部、没有腿和脚
- [ ] 头顶留白是否在 4–6%
- [ ] 脸是否清晰（放大到 100% 时眼睛有细节）
- [ ] 背景是否没有人和文字
- [ ] 背景左侧 1/3 是否足够干净
- [ ] 角色与背景的色温是否一致（把两张并排看，一眼看是否"分家"）
- [ ] 同一项目里所有图的线条粗细、上色级数是否一致
- [ ] 合成后脚下是否有接触阴影
