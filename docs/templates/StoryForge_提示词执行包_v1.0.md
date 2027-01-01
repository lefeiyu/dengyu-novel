# StoryForge 提示词执行包 v1.0

> 配套主手册：《互动小说视觉生产模板 v1.0》。本文件用于复制粘贴，不替代模板规范；所有比例、光位和验收阈值以主手册与 JSON 模板包为准。

## 0. 先看这里

- 变量写法：`$canon`、`$wardrobe`、`$signature`、`$expression` 是“角色事实槽位”；`$era_anchor`、`$scene`、`$time`、`$weather`、`$materials`、`$horizon`、`$atmosphere` 是“场景事实槽位”；CG 的 `$characters_in_frame` 写成 1–3 个角色的完整描述。
- 不要改：`[STYLE]`、`[LIGHT]`（场景可通过 LightSpec 微调）、`[PALETTE]` 与所有 `[AVOID]` 硬约束。
- 不要写：画师姓名、具体游戏名、具体角色名、`masterpiece, best quality` 堆砌、与模板相冲突的媒介词。
- 示例人物与场景均为虚构，用于演示变量填法，不代表任何现有作品。

模板选择顺序：**时代与地域 → 媒介气质 → 情绪**。一键生成时先锁定模板，再进入图像与剧本阶段。

# 1. 共用硬约束

- 舞台 16:9；角色舞台框高 93%，顶部 7%，x=50%，底部对齐。
- 半身母版 2:3；人物占素材高 95%–96%，头高 27%–28%，头顶留白 4%–5%；胯部截断。
- 背景中央站位带 35%–65% × 18%–80% 低对比；底部 24% 为对话 UI 安全区。
- 胸像 = 同一母版上方 58%–65% 裁切；不重新生成脸。双人同框只用 CG。
- 角色不需要脚底接触阴影；“无阴影”只否定地面/外投影，保留形体阴影。

## 2. 模板 T1｜晴日日常 Sunlit Days

> 把普通的一天，拍成一次被看见的心动。

**适用**：青春成长、都市日常、轻恋爱、治愈陪伴、校园（成年角色）、温柔向现实题材。

**不适用**：硬核悬疑、哥特恐怖、厚重历史悲剧、赛博朋克、高对比暴力、需要大量多人同框的群像。

### Style Block（英文，原样使用）

```text
contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
```

### 画风段（中文，原样使用）

```text
当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
```

### 色板

| 角色 | 名称 | HEX | 用法 |
|---|---|---|---|
| 核心色 | 暖纸白 / warm paper | `#F5EBDD` | 高光、云、墙面、UI 负空间 |
| 核心色 | 蜜桃 / peach skin | `#E8B49A` | 肤色暖部、木器、被阳光照到的衣料 |
| 核心色 | 栗棕 / chestnut | `#936650` | 头发、木、皮革、暖部次要阴影 |
| 核心色 | 海盐蓝 / sea-salt blue | `#4C7A8B` | 主冷色、海、牛仔、玻璃反射 |
| 核心色 | 雾青 / mist teal | `#C8DCE2` | 天空、远山、空气、冷部高光 |
| 核心色 | 墨蓝灰 / ink blue-grey | `#29313A` | 线稿、最深的阴影，不用纯黑 |
| 强调色 | 珊瑚 / coral | `#D96B55` | 发带、围巾、果实、关键信号物；≤10% |

分布：暖纸与暖中性约 55%，海盐蓝与雾青约 25%，栗棕与墨蓝灰约 12%，珊瑚 ≤8%。

### 默认 LightSpec（英文）

```text
key light from upper left 45 degrees, soft daylight or window light, 5200–5600K; fill: cool sky bounce from the right, 15–25% intensity; rim: a very faint warm-gold rim on the right shoulder and hair, under 15% intensity; shadow density 15–30%, tinted translucent blue-violet or warm brown shadows; keep them light, never dirty black
```

### 角色母版提示词骨架（英文）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`。

```text
[STYLE] contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
[SUBJECT] $canon, $wardrobe, $signature, $expression; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 48% of image width, eye-level camera, body turned 15–20 degrees, face toward viewer, relaxed arms or one hand near the chest.
[LIGHT] key light from upper left 45 degrees, soft daylight or window light, 5200–5600K; fill: cool sky bounce from the right, 15–25% intensity; rim: a very faint warm-gold rim on the right shoulder and hair, under 15% intensity; shadow density 15–30%, tinted translucent blue-violet or warm brown shadows; keep them light, never dirty black
[PALETTE] warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, with a restrained coral accent used only for a small focal detail
[FINISH] crisp silhouette, clean hair strands, readable fabric folds, consistent eye highlights, light paper-grain finish.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, glossy 3D render.
```

### 角色母版提示词骨架（中文 / Seedream）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`；注意中文版与英文版二选一，不要混在一段里。

```text
【画风】当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
【人物】$canon，$wardrobe，$signature，$expression；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 48%；平视机位，身体侧转 15–20°，脸转向镜头；手臂自然放松，或一只手轻放在胸前。
【光影】主光来自画面左上方 45°，柔和日光 / 窗光，色温 5200–5600K；补光：右侧天空冷漫反射补光，15%–25% 强度；轮廓光：右侧肩发一圈很淡的暖金轮廓光，不超过 15% 强度；阴影密度 15%–30%，阴影带蓝紫或暖棕的半透明阴影；宁可浅，不要脏黑
【色板】暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；只允许少量珊瑚作焦点强调
【完成度】清晰的轮廓、干净的发丝、可读的布料褶皱、统一的眼神高光、轻微纸感。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、塑料 3D 感。
```

### 完整示例：角色母版（英文）

```text
[STYLE] contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
[SUBJECT] adult woman, 24, oval face, warm amber-brown almond eyes, softly arched brows, small nose, faint dimple on the left cheek, shoulder-length chestnut-brown hair with side-swept bangs, fair warm skin, cream knitted cardigan over a white cotton blouse, brown leather satchel strap worn across the shoulder, small silver flower hairpin, soft closed-mouth smile, eyes gently curved; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 48% of image width, eye-level camera, body turned 15–20 degrees, face toward viewer, relaxed arms or one hand near the chest.
[LIGHT] key light from upper left 45 degrees, soft daylight or window light, 5200–5600K; fill: cool sky bounce from the right, 15–25% intensity; rim: a very faint warm-gold rim on the right shoulder and hair, under 15% intensity; shadow density 15–30%, tinted translucent blue-violet or warm brown shadows; keep them light, never dirty black
[PALETTE] warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, with a restrained coral accent used only for a small focal detail
[FINISH] crisp silhouette, clean hair strands, readable fabric folds, consistent eye highlights, light paper-grain finish.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, glossy 3D render.
```

### 完整示例：角色母版（中文）

```text
【画风】当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
【人物】成年女性，24 岁，鹅蛋脸，暖琥珀棕杏眼，柔和弧眉，小鼻，左颊有浅酒窝，齐肩栗棕色头发、侧分刘海，暖白肤色，米白色针织开衫内搭白棉衬衫，斜挎棕色皮质书包带，银色小花发簪，柔和的闭口微笑，眼睛微微弯起；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 48%；平视机位，身体侧转 15–20°，脸转向镜头；手臂自然放松，或一只手轻放在胸前。
【光影】主光来自画面左上方 45°，柔和日光 / 窗光，色温 5200–5600K；补光：右侧天空冷漫反射补光，15%–25% 强度；轮廓光：右侧肩发一圈很淡的暖金轮廓光，不超过 15% 强度；阴影密度 15%–30%，阴影带蓝紫或暖棕的半透明阴影；宁可浅，不要脏黑
【色板】暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；只允许少量珊瑚作焦点强调
【完成度】清晰的轮廓、干净的发丝、可读的布料褶皱、统一的眼神高光、轻微纸感。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、塑料 3D 感。
```

### 背景提示词骨架（英文）

需要填入：`$era_anchor`, `$scene`, `$time`, `$weather`, `$materials`, `$horizon`, `$atmosphere`。

```text
[STYLE] contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
[SCENE] $scene, empty, no people, $era_anchor, $time, $weather, materials: $materials.
[SHOT] 16:9 wide establishing shot, eye-level camera at 1.6 m, 26 mm lens, deep but soft focus, three clear depth planes.
[COMPOSITION] $horizon; central vertical band 35%–65% of width and 18%–80% of height is low-frequency and low-contrast, reserved for one centered character; bottom 24% is simple and slightly darker for the dialogue UI; top 10% is calm and uncluttered; landmarks sit on the outer thirds; no foreground object across the center band.
[LIGHT] key light from upper left 45 degrees, soft daylight or window light, 5200–5600K; fill: cool sky bounce from the right, 15–25% intensity; rim: a very faint warm-gold rim on the right shoulder and hair, under 15% intensity; shadow density 15–30%, tinted translucent blue-violet or warm brown shadows; keep them light, never dirty black; $atmosphere.
[PALETTE] warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, with a restrained coral accent used only for a small focal detail
[FINISH] crisp background painting, soft atmospheric perspective, restrained detail in the staging band, no photorealistic photo texture.
[AVOID] people, person, silhouette, crowd, readable text, lettering, signboard with words, logo, watermark, UI, frame, fisheye, tilted horizon, high-contrast clutter in the center band, 3D render.
```

### 背景提示词骨架（中文 / Seedream）

```text
【画风】当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
【场景】$scene，空无一人，无人物，$era_anchor，$time，$weather，材质：$materials。
【镜头】16:9 横向建立镜头，平视机位高度约 1.6 米，26mm 镜头，景深较深但不过分锐利，前中后三层空间明确。
【构图】$horizon；画面中央竖向 35%–65% 宽度、18%–80% 高度保持低频率、低对比，预留给一名居中的角色；底部 24% 简洁并略压暗，供对话框覆盖；顶部 10% 安静；地标放在外侧三分线；中央站位带前方不放遮挡物。
【光影】主光来自画面左上方 45°，柔和日光 / 窗光，色温 5200–5600K；补光：右侧天空冷漫反射补光，15%–25% 强度；轮廓光：右侧肩发一圈很淡的暖金轮廓光，不超过 15% 强度；阴影密度 15%–30%，阴影带蓝紫或暖棕的半透明阴影；宁可浅，不要脏黑；$atmosphere。
【色板】暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；只允许少量珊瑚作焦点强调
【完成度】干净的背景绘画，空气透视柔和，站位带细节克制，不要照片质感。
【禁止】人、人物、剪影、人群、可读文字、招牌文字、商标、水印、界面、边框、鱼眼、倾斜地平线、中央站位带高对比杂物、3D 渲染。
```

### 完整示例：背景（英文）

```text
[STYLE] contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
[SCENE] an open wooden terrace of a small seaside café on the second floor, late afternoon after rain, damp boards reflecting warm light, a low seawall and layered rooftops in the distance, salt air and a faint coffee aroma, empty, no people, contemporary East Asian coastal town, summer, present day, late afternoon after rain, newly cleared, wet ground, materials: wet wood, worn white plaster, glass, linen awning, wrought-iron railings.
[SHOT] 16:9 wide establishing shot, eye-level camera at 1.6 m, 26 mm lens, deep but soft focus, three clear depth planes.
[COMPOSITION] horizon line at about 57% of frame height; central vertical band 35%–65% of width and 18%–80% of height is low-frequency and low-contrast, reserved for one centered character; bottom 24% is simple and slightly darker for the dialogue UI; top 10% is calm and uncluttered; landmarks sit on the outer thirds; no foreground object across the center band.
[LIGHT] soft late-afternoon daylight from upper left 45 degrees, 5200K, cool sky bounce from the right, faint warm-gold rim light; thin post-rain haze, no dramatic light shafts.
[PALETTE] warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, with a restrained coral accent used only for a small focal detail
[FINISH] crisp background painting, soft atmospheric perspective, restrained detail in the staging band, no photorealistic photo texture.
[AVOID] people, person, silhouette, crowd, readable text, lettering, signboard with words, logo, watermark, UI, frame, fisheye, tilted horizon, high-contrast clutter in the center band, 3D render.
```

### 完整示例：背景（中文）

```text
【画风】当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
【场景】海边小镇二层咖啡馆的露天木平台，雨后放晴的傍晚，湿润木板映着暖光，远处是堤岸与层叠的屋顶；空气里有海盐和咖啡香，空无一人，无人物，当代东亚海边小镇，夏季，雨后傍晚，刚放晴，地面微湿，材质：湿木、旧白墙、玻璃、亚麻遮阳篷、铁艺栏杆。
【镜头】16:9 横向建立镜头，平视机位高度约 1.6 米，26mm 镜头，景深较深但不过分锐利，前中后三层空间明确。
【构图】地平线约在画面高度 57%；画面中央竖向 35%–65% 宽度、18%–80% 高度保持低频率、低对比，预留给一名居中的角色；底部 24% 简洁并略压暗，供对话框覆盖；顶部 10% 安静；地标放在外侧三分线；中央站位带前方不放遮挡物。
【光影】左上方 45° 柔和傍晚日光，5200K，右侧天空冷漫反射补光，肩发边缘有淡暖金轮廓光；薄薄的水汽与远处微雾，不用明显光柱。
【色板】暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；只允许少量珊瑚作焦点强调
【完成度】干净的背景绘画，空气透视柔和，站位带细节克制，不要照片质感。
【禁止】人、人物、剪影、人群、可读文字、招牌文字、商标、水印、界面、边框、鱼眼、倾斜地平线、中央站位带高对比杂物、3D 渲染。
```

### 胸像

> 取已批准母版或表情变体的上方 58%–65%，保持 x=50% 与顶部对齐；这是镜头推近，不是重新画一张胸像。

### 表情变体编辑提示词（英文）

需要填入：`$cue`。必须先有已批准的母版/定妆参考图。

```text
[EDIT] Keep the approved character master unchanged. Preserve exactly: face shape, eye color, hair, body build, clothing, accessories, body pose, framing, 2:3 canvas, x=50% placement, head height 27% of image height, top margin 5%, line weight, lighting, palette and matte. Change only the facial expression to: $cue. Same camera and same light. Do not change hairstyle, outfit, age, head size, pose or background. Do not zoom out, do not add legs, do not add text. [AVOID] identity drift, different hairstyle, different clothes, different light, changed crop, full body, second person, text, watermark.
```

### 表情变体编辑提示词（中文 / Seedream）

```text
【编辑】保持已批准的角色母版不变。严格保留脸型、瞳色、发型、体型、服装、配饰、身体姿势、构图、2:3 画幅、水平居中、头高约占画面 27%、头顶留白约 5%、线宽、光影、色板和透明边缘。只把表情改为：$cue。机位与光线完全不变。不要改变发型、服装、年龄、头部大小、姿势或背景；不要拉远镜头，不要增加双腿，不要出现文字。【禁止】身份漂移、换发型、换衣服、换光位、改变裁切、全身、第二个人、文字、水印。
```

表情 cue：

| id | 中文 | 英文 cue | 中文 cue |
|---|---|---|---|
| `neutral` | 平静 | calm relaxed gaze, natural closed mouth, face held softly toward the viewer | 平静放松的目光，自然闭口，脸部柔和地朝向镜头 |
| `happy` | 开心 | soft genuine closed-mouth smile, eyes gently curved, cheeks lifted slightly | 真诚而克制的闭口微笑，眼睛微微弯起，脸颊轻轻提起 |
| `sad` | 难过 | eyes lowered and slightly glossy, lips gently pressed, restrained sadness | 眼睑微垂、眼中略有水光，嘴唇轻抿，克制的难过 |
| `angry` | 生气 | brows lightly knitted, jaw set, restrained displeasure rather than shouting | 眉头轻蹙，下颌收紧，克制的愠怒而不是大喊 |
| `surprised` | 惊讶 | eyes opened a little wider, lips softly parted, brief caught-off-guard look | 眼睛略微睁大，嘴唇轻启，短暂地猝不及防 |
| `worried` | 担忧 | inner brows lifted, gaze uncertain, lips slightly pursed | 眉头内侧上提，目光不确定，嘴唇轻轻抿起 |

### CG 提示词骨架（英文）

需要填入：`$beat`, `$characters_in_frame`, `$emotion`, `$composition`。`$characters_in_frame` 的写法示例：`two adults in the same space: <canon A> wearing <wardrobe A>, and <canon B> wearing <wardrobe B>`。

```text
[STYLE] contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, delicate natural skin and hair highlights, crisp silhouettes, restrained detail, subtle paper-grain finish, consistent facial construction across the whole cast
[SCENE] $beat; $characters_in_frame; shared environment, one clear action, $emotion.
[SHOT] 16:9 full-bleed cinematic key visual, $composition; natural body interaction, correct hands, every visible face readable, characters integrated into the environment with correct occlusion and contact shadows; no panel split.
[LIGHT] key light from upper left 45 degrees, soft daylight or window light, 5200–5600K; fill: cool sky bounce from the right, 15–25% intensity; rim: a very faint warm-gold rim on the right shoulder and hair, under 15% intensity; shadow density 15–30%, tinted translucent blue-violet or warm brown shadows; keep them light, never dirty black; both characters share the exact same key and fill.
[PALETTE] warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, with a restrained coral accent used only for a small focal detail
[FINISH] crisp silhouette, delicate hair strands, clean fabric folds, light paper-grain finish; atmospheric particles, subtle foreground depth, no text.
[AVOID] text, lettering, watermark, logo, UI, speech bubble, split panel, extra person, duplicated face, pasted-on cutout, mismatched color temperature, flat lighting, deformed hands, glossy 3D.
```

### CG 提示词骨架（中文 / Seedream）

```text
【画风】当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗与少量渐变过渡；通透明亮但不过曝；肌肤与发丝高光细腻；轮廓清晰；细节克制；轻微纸感；全角色统一五官构造。
【场景】$beat；$characters_in_frame；共享环境，一个明确动作，$emotion。
【镜头】16:9 满幅电影感主视觉，$composition；肢体互动自然，手部正确，每一张可见的脸都可辨；人物与环境有正确的遮挡与接触关系，不分割画面。
【光影】主光来自画面左上方 45°，柔和日光 / 窗光，色温 5200–5600K；补光：右侧天空冷漫反射补光，15%–25% 强度；轮廓光：右侧肩发一圈很淡的暖金轮廓光，不超过 15% 强度；阴影密度 15%–30%，阴影带蓝紫或暖棕的半透明阴影；宁可浅，不要脏黑；两名角色使用完全相同的主光与补光。
【色板】暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；只允许少量珊瑚作焦点强调
【完成度】清晰轮廓、细腻发丝、干净布料褶皱、轻微纸感；空气微粒、轻微前景纵深，无文字。
【禁止】文字、招牌字、水印、商标、界面、对话气泡、分屏、多余人物、重复脸、贴图感、色温冲突、平光、手部畸形、塑料 3D。
```

### 叙事参数

- 每场节点：10–16；对白 60%–70%；旁白 15%–20%；动作/选择 15%–20%。
- 选择频率：每 12–18 个节点；CG：每 2 章 0–1 张；SFX：每场 1–2 个。

声音：每场一个 BGM 情绪；SFX 只放在动作或揭示点。

## 2. 模板 T2｜暗场电影 Nocturne Film

> 让沉默也有光，让每一句台词都像证词。

**适用**：悬疑推理、惊悚志怪、民国 / 近代、暗黑奇幻、历史悲剧、犯罪与伦理、需要强烈氛围的成人向故事。

**不适用**：明亮校园日常、甜宠轻喜剧、清新治愈、高饱和赛博、儿童向、需要一眼明亮的欢快封面。

### Style Block（英文，原样使用）

```text
cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
```

### 画风段（中文，原样使用）

```text
电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
```

### 色板

| 角色 | 名称 | HEX | 用法 |
|---|---|---|---|
| 核心色 | 墨夜 / night ink | `#111014` | 最深的背景与阴影，仍保留极少量冷色信息 |
| 核心色 | 炭紫 / charcoal violet | `#27232E` | 暗部中间调、墙面、外套 |
| 核心色 | 冷石板 / cold slate | `#44484E` | 金属、石、玻璃、冷雾 |
| 核心色 | 旧铜褐 / aged umber | `#6D5842` | 木器、皮革、暗部暖调 |
| 核心色 | 羊皮纸 / parchment | `#C3B18F` | 脸部中间调、灯下纸面、暖色高光 |
| 核心色 | 冷雾青 / cold fog blue | `#6F8C91` | 环境补光、雨、玻璃反射、轮廓光 |
| 强调色 | 铁锈红 / rust red | `#C2553A` | 灯芯、危险信号、血迹或关键物件；≤8% |

分布：墨夜、炭紫、冷石板约 55%，旧铜褐与羊皮纸约 20%，冷雾青约 15%，铁锈红 ≤8%。

### 默认 LightSpec（英文）

```text
key light from upper left or back-left 45 degrees, one warm practical source (desk lamp, candle, sodium lamp or fireplace), a mixed hard-and-soft key, 2900–3200K; fill: cold ambient bounce from the right, 6500K, 15–25%, enough to hold the dark side of the face; rim: a narrow cold teal or blue-grey rim along one side of the shoulders, hair and jaw; shadow density 55–70%, tinted cold violet, cold teal or deep umber, never neutral pure black
```

### 角色母版提示词骨架（英文）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`。

```text
[STYLE] cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
[SUBJECT] $canon, $wardrobe, $signature, $expression; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 54% of image width, eye-level camera, body turned 20 degrees, face toward viewer, one hand in a coat pocket or relaxed, other hand not visible.
[LIGHT] key light from upper left or back-left 45 degrees, one warm practical source (desk lamp, candle, sodium lamp or fireplace), a mixed hard-and-soft key, 2900–3200K; fill: cold ambient bounce from the right, 6500K, 15–25%, enough to hold the dark side of the face; rim: a narrow cold teal or blue-grey rim along one side of the shoulders, hair and jaw; shadow density 55–70%, tinted cold violet, cold teal or deep umber, never neutral pure black
[PALETTE] night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, with a restrained rust red accent used only for a small focal detail
[FINISH] controlled visible brushwork, selective sharpness on the eyes, readable face in shadow, balanced rim light, subtle 35 mm film grain, no plastic sheen.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, smooth anime cel shading, glossy 3D render, crushed black face.
```

### 角色母版提示词骨架（中文 / Seedream）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`；注意中文版与英文版二选一，不要混在一段里。

```text
【画风】电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
【人物】$canon，$wardrobe，$signature，$expression；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 54%；平视机位，身体侧转约 20°，脸转向镜头，一只手插在大衣口袋或自然垂放，另一只手不入画。
【光影】主光来自画面左上方或左后方 45°，单一暖色实际光源（台灯 / 烛火 / 钠灯 / 壁炉），硬光与柔光混合，色温 2900–3200K；补光：右侧冷色环境漫反射，6500K，15%–25% 强度，用来撑住脸部暗侧；轮廓光：冷青或冷灰蓝的窄轮廓光，沿肩、发丝、下颌一侧；阴影密度 55%–70%，阴影带冷紫、冷青或深褐，不用中性纯黑
【色板】墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；只允许少量铁锈红作焦点强调
【完成度】克制而可见的笔触，眼睛选择性锐利，暗部中的脸仍可读，轮廓光平衡，轻微 35mm 胶片颗粒，不要塑料光泽。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、平滑赛璐璐动画感、塑料 3D 感、脸部死黑。
```

### 完整示例：角色母版（英文）

```text
[STYLE] cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
[SUBJECT] adult man, 31, lean angular face, deep-set steel-gray eyes, straight nose, thin lips, short black hair with a few strands falling over the forehead, pale cool skin, charcoal wool trench coat, black high-collar knit, worn brown leather gloves, narrow rectangular silver tie pin, guarded, measuring calm, lips pressed, gaze fixed on the viewer as if reading them; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 54% of image width, eye-level camera, body turned 20 degrees, face toward viewer, one hand in a coat pocket or relaxed, other hand not visible.
[LIGHT] key light from upper left or back-left 45 degrees, one warm practical source (desk lamp, candle, sodium lamp or fireplace), a mixed hard-and-soft key, 2900–3200K; fill: cold ambient bounce from the right, 6500K, 15–25%, enough to hold the dark side of the face; rim: a narrow cold teal or blue-grey rim along one side of the shoulders, hair and jaw; shadow density 55–70%, tinted cold violet, cold teal or deep umber, never neutral pure black
[PALETTE] night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, with a restrained rust red accent used only for a small focal detail
[FINISH] controlled visible brushwork, selective sharpness on the eyes, readable face in shadow, balanced rim light, subtle 35 mm film grain, no plastic sheen.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, smooth anime cel shading, glossy 3D render, crushed black face.
```

### 完整示例：角色母版（中文）

```text
【画风】电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
【人物】成年男性，31 岁，瘦削有棱角的脸，眼窝较深，钢灰色眼睛，直鼻，薄唇，短黑发，额前有几缕碎发，偏冷的浅肤色，炭灰色羊毛长风衣，黑色高领针织衫，磨旧的棕色皮手套，银色长方形领针，克制而审视的平静，嘴唇轻抿，目光像在衡量对方；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 54%；平视机位，身体侧转约 20°，脸转向镜头，一只手插在大衣口袋或自然垂放，另一只手不入画。
【光影】主光来自画面左上方或左后方 45°，单一暖色实际光源（台灯 / 烛火 / 钠灯 / 壁炉），硬光与柔光混合，色温 2900–3200K；补光：右侧冷色环境漫反射，6500K，15%–25% 强度，用来撑住脸部暗侧；轮廓光：冷青或冷灰蓝的窄轮廓光，沿肩、发丝、下颌一侧；阴影密度 55%–70%，阴影带冷紫、冷青或深褐，不用中性纯黑
【色板】墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；只允许少量铁锈红作焦点强调
【完成度】克制而可见的笔触，眼睛选择性锐利，暗部中的脸仍可读，轮廓光平衡，轻微 35mm 胶片颗粒，不要塑料光泽。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、平滑赛璐璐动画感、塑料 3D 感、脸部死黑。
```

### 背景提示词骨架（英文）

需要填入：`$era_anchor`, `$scene`, `$time`, `$weather`, `$materials`, `$horizon`, `$atmosphere`。

```text
[STYLE] cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
[SCENE] $scene, empty, no people, $era_anchor, $time, $weather, materials: $materials.
[SHOT] 16:9 wide establishing shot, eye-level camera at 1.6 m, 28 mm lens, deep focus with a soft far plane, three clear depth planes.
[COMPOSITION] $horizon; central vertical band 35%–65% of width and 18%–80% of height is low-frequency and low-contrast, reserved for one centered character; keep a subtle lighter edge or haze there so a dark-clad figure still separates; bottom 24% is simple and dark for the dialogue UI; top 10% is quiet; lamps, windows and key props sit on the outer thirds.
[LIGHT] key light from upper left or back-left 45 degrees, one warm practical source (desk lamp, candle, sodium lamp or fireplace), a mixed hard-and-soft key, 2900–3200K; fill: cold ambient bounce from the right, 6500K, 15–25%, enough to hold the dark side of the face; rim: a narrow cold teal or blue-grey rim along one side of the shoulders, hair and jaw; shadow density 55–70%, tinted cold violet, cold teal or deep umber, never neutral pure black; $atmosphere; single motivated source, physically plausible bounce.
[PALETTE] night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, with a restrained rust red accent used only for a small focal detail
[FINISH] controlled oil texture, deep but readable shadows, wet reflections, sharp only where the eye should go, subtle 35 mm grain.
[AVOID] people, person, silhouette, crowd, readable text, lettering, logo, watermark, UI, frame, fisheye, tilted horizon, flat evenly lit room, neon rainbow, pure black void, high-contrast clutter in the center band, 3D render.
```

### 背景提示词骨架（中文 / Seedream）

```text
【画风】电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
【场景】$scene，空无一人，无人物，$era_anchor，$time，$weather，材质：$materials。
【镜头】16:9 横向建立镜头，平视机位高度约 1.6 米，28mm 镜头，景深较深但远层柔和，前中后三层空间明确。
【构图】$horizon；画面中央竖向 35%–65% 宽度、18%–80% 高度保持低频率、低对比，预留给一名居中的角色；在该带保留一点较亮的边缘或薄雾，使深色人物也能分离；底部 24% 简洁偏暗，供对话框覆盖；顶部 10% 安静；台灯、窗与关键道具放在外侧三分线。
【光影】主光来自画面左上方或左后方 45°，单一暖色实际光源（台灯 / 烛火 / 钠灯 / 壁炉），硬光与柔光混合，色温 2900–3200K；补光：右侧冷色环境漫反射，6500K，15%–25% 强度，用来撑住脸部暗侧；轮廓光：冷青或冷灰蓝的窄轮廓光，沿肩、发丝、下颌一侧；阴影密度 55%–70%，阴影带冷紫、冷青或深褐，不用中性纯黑；$atmosphere；单一有来源的主光，合理的环境反弹。
【色板】墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；只允许少量铁锈红作焦点强调
【完成度】克制的油画肌理，暗部深但可读，湿润反光，锐度只放在视线焦点，轻微 35mm 颗粒。
【禁止】人、人物、剪影、人群、可读文字、招牌字、商标、水印、界面、边框、鱼眼、倾斜地平线、平光均亮的房间、多彩霓虹、纯黑虚空、中央站位带高对比杂物、3D 渲染。
```

### 完整示例：背景（英文）

```text
[STYLE] cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
[SCENE] an old municipal archive on the second floor, a narrow aisle between tall wooden shelves and iron cabinets, a reading table with one amber desk lamp at the far end, rain running down tall windows, the smell of damp paper and cold iron, empty, no people, early twentieth-century port city, municipal archive, period details locked to the source, late night, steady rain, materials: dark wood, oxidized iron, wet glass, aged paper, heavy wool curtains.
[SHOT] 16:9 wide establishing shot, eye-level camera at 1.6 m, 28 mm lens, deep focus with a soft far plane, three clear depth planes.
[COMPOSITION] no visible horizon; shelf, cabinet and floor lines converge deep in the frame; central vertical band 35%–65% of width and 18%–80% of height is low-frequency and low-contrast, reserved for one centered character; keep a subtle lighter edge or haze there so a dark-clad figure still separates; bottom 24% is simple and dark for the dialogue UI; top 10% is quiet; lamps, windows and key props sit on the outer thirds.
[LIGHT] one amber desk lamp on the left as a 3000K warm key, cold 6500K rain light from the right window as fill and narrow rim, about 65% deep shadow with readable midtones; rain haze and a few dust motes, no theatrical light shafts; single motivated source, physically plausible bounce.
[PALETTE] night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, with a restrained rust red accent used only for a small focal detail
[FINISH] controlled oil texture, deep but readable shadows, wet reflections, sharp only where the eye should go, subtle 35 mm grain.
[AVOID] people, person, silhouette, crowd, readable text, lettering, logo, watermark, UI, frame, fisheye, tilted horizon, flat evenly lit room, neon rainbow, pure black void, high-contrast clutter in the center band, 3D render.
```

### 完整示例：背景（中文）

```text
【画风】电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
【场景】旧市档案馆二层，高书架与铁柜之间的狭长通道，尽头是一张阅读桌和一盏琥珀色台灯；雨水沿高窗流下，空气里有潮纸和冷铁的气味，空无一人，无人物，近代港口城市，旧市政档案馆，年代设定以原著为准，深夜，持续降雨，材质：深色木、氧化铁、湿玻璃、旧纸、厚呢窗帘。
【镜头】16:9 横向建立镜头，平视机位高度约 1.6 米，28mm 镜头，景深较深但远层柔和，前中后三层空间明确。
【构图】画面内不露出地平线；书架、铁柜与地板的透视线在画面深处汇聚；画面中央竖向 35%–65% 宽度、18%–80% 高度保持低频率、低对比，预留给一名居中的角色；在该带保留一点较亮的边缘或薄雾，使深色人物也能分离；底部 24% 简洁偏暗，供对话框覆盖；顶部 10% 安静；台灯、窗与关键道具放在外侧三分线。
【光影】左侧一盏琥珀色台灯作为 3000K 暖主光，右窗雨夜天光提供 6500K 冷补光与窄轮廓光，暗部占约 65%，脸部明度保留；雨声、薄雾与极少量浮尘，不要夸张光束；单一有来源的主光，合理的环境反弹。
【色板】墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；只允许少量铁锈红作焦点强调
【完成度】克制的油画肌理，暗部深但可读，湿润反光，锐度只放在视线焦点，轻微 35mm 颗粒。
【禁止】人、人物、剪影、人群、可读文字、招牌字、商标、水印、界面、边框、鱼眼、倾斜地平线、平光均亮的房间、多彩霓虹、纯黑虚空、中央站位带高对比杂物、3D 渲染。
```

### 胸像

> 取已批准母版或表情变体的上方 58%–65%，保持 x=50% 与顶部对齐；这是镜头推近，不是重新画一张胸像。

### 表情变体编辑提示词（英文）

需要填入：`$cue`。必须先有已批准的母版/定妆参考图。

```text
[EDIT] Keep the approved character master unchanged. Preserve exactly: face shape, eye color, hair, body build, clothing, accessories, body pose, framing, 2:3 canvas, x=50% placement, head height 27% of image height, top margin 5%, line weight, lighting, palette and matte. Change only the facial expression to: $cue. Same camera and same light. Do not change hairstyle, outfit, age, head size, pose or background. Do not zoom out, do not add legs, do not add text. [AVOID] identity drift, different hairstyle, different clothes, different light, changed crop, full body, second person, text, watermark.
```

### 表情变体编辑提示词（中文 / Seedream）

```text
【编辑】保持已批准的角色母版不变。严格保留脸型、瞳色、发型、体型、服装、配饰、身体姿势、构图、2:3 画幅、水平居中、头高约占画面 27%、头顶留白约 5%、线宽、光影、色板和透明边缘。只把表情改为：$cue。机位与光线完全不变。不要改变发型、服装、年龄、头部大小、姿势或背景；不要拉远镜头，不要增加双腿，不要出现文字。【禁止】身份漂移、换发型、换衣服、换光位、改变裁切、全身、第二个人、文字、水印。
```

表情 cue：

| id | 中文 | 英文 cue | 中文 cue |
|---|---|---|---|
| `neutral` | 冷静 | guarded calm, lips pressed, eyes fixed on the viewer | 警觉的冷静，嘴唇轻抿，目光固定在镜头方向 |
| `happy` | 冷笑 | the faintest one-sided smile, eyes still watchful, no warmth in the brow | 嘴角极轻地单侧上扬，眼神仍警觉，眉宇没有温度 |
| `sad` | 压抑的难过 | gaze lowered for a second, jaw tight, grief held behind the eyes | 目光短暂下垂，下颌紧绷，悲伤压在眼底 |
| `angry` | 压迫的怒意 | brows lowered, eyes hard and still, mouth set; quiet threat rather than shouting | 眉头压低，眼神坚冷不动，嘴唇紧抿；是无声威胁而非咆哮 |
| `surprised` | 警觉 | eyes widen slightly, head still, pupils sharp, caught by an unexpected clue | 眼睛微微睁大，头不动，瞳孔收紧，像被意外线索击中 |
| `worried` | 不安 | inner brows tense, gaze flicking to the side, lips slightly parted | 眉头内侧绷紧，目光往一侧游移，嘴唇微启 |

### CG 提示词骨架（英文）

需要填入：`$beat`, `$characters_in_frame`, `$emotion`, `$composition`。`$characters_in_frame` 的写法示例：`two adults in the same space: <canon A> wearing <wardrobe A>, and <canon B> wearing <wardrobe B>`。

```text
[STYLE] cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, sharp selective detail on faces and hands, textured fabrics and surfaces, muted desaturated palette, subtle 35 mm film grain, consistent stylized facial construction, no photorealistic skin, no glossy 3D render
[SCENE] $beat; $characters_in_frame; shared environment, one clear action, $emotion.
[SHOT] 16:9 full-bleed cinematic key visual, $composition; natural body interaction, correct hands, every visible face readable, characters integrated into the environment with correct occlusion and contact shadows; no panel split.
[LIGHT] key light from upper left or back-left 45 degrees, one warm practical source (desk lamp, candle, sodium lamp or fireplace), a mixed hard-and-soft key, 2900–3200K; fill: cold ambient bounce from the right, 6500K, 15–25%, enough to hold the dark side of the face; rim: a narrow cold teal or blue-grey rim along one side of the shoulders, hair and jaw; shadow density 55–70%, tinted cold violet, cold teal or deep umber, never neutral pure black; both characters share the exact same key and fill.
[PALETTE] night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, with a restrained rust red accent used only for a small focal detail
[FINISH] controlled brushwork, selective sharpness on the face, subtle 35 mm film grain; atmospheric particles, subtle foreground depth, no text.
[AVOID] text, lettering, watermark, logo, UI, speech bubble, split panel, extra person, duplicated face, pasted-on cutout, mismatched color temperature, flat lighting, deformed hands, glossy 3D.
```

### CG 提示词骨架（中文 / Seedream）

```text
【画风】电影感半写实厚涂插画；可见但克制的油画笔触；深度明暗对比；脸与手有选择性锐度；布料与物体表面有真实肌理；低饱和、克制的色域；轻微 35mm 胶片颗粒；全角色统一风格化五官；不要照片级皮肤，不要光亮塑料 3D 感。
【场景】$beat；$characters_in_frame；共享环境，一个明确动作，$emotion。
【镜头】16:9 满幅电影感主视觉，$composition；肢体互动自然，手部正确，每一张可见的脸都可辨；人物与环境有正确的遮挡与接触关系，不分割画面。
【光影】主光来自画面左上方或左后方 45°，单一暖色实际光源（台灯 / 烛火 / 钠灯 / 壁炉），硬光与柔光混合，色温 2900–3200K；补光：右侧冷色环境漫反射，6500K，15%–25% 强度，用来撑住脸部暗侧；轮廓光：冷青或冷灰蓝的窄轮廓光，沿肩、发丝、下颌一侧；阴影密度 55%–70%，阴影带冷紫、冷青或深褐，不用中性纯黑；两名角色使用完全相同的主光与补光。
【色板】墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；只允许少量铁锈红作焦点强调
【完成度】克制的笔触、脸部选择性清晰、轻微 35mm 胶片颗粒；空气微粒、轻微前景纵深，无文字。
【禁止】文字、招牌字、水印、商标、界面、对话气泡、分屏、多余人物、重复脸、贴图感、色温冲突、平光、手部畸形、塑料 3D。
```

### 叙事参数

- 每场节点：12–20；对白 55%–65%；旁白 5%–12%；动作/选择 20%–25%。
- 选择频率：每 8–12 个节点；CG：每章最多 1 张；SFX：每场 2–3 个。

声音：每场一个 BGM 情绪；SFX 只放在动作或揭示点。

## 2. 模板 T3｜东方卷轴 Ink Scroll

> 留白不是空，是让情绪有地方落下。

**适用**：古风言情、仙侠志怪、宫廷权谋、江湖、东方神话、历史传奇、诗词与意境驱动的情感故事。

**不适用**：现代都市、赛博科幻、硬核推理、西式哥特、高饱和热血战斗、需要照片级写实的题材。

### Style Block（英文，原样使用）

```text
contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
```

### 画风段（中文，原样使用）

```text
当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
```

### 色板

| 角色 | 名称 | HEX | 用法 |
|---|---|---|---|
| 核心色 | 绢本米白 / silk ivory | `#F2EBDD` | 留白、纸面、云气、高光 |
| 核心色 | 石金 / mineral gold | `#C7A463` | 金饰、灯、边线、温润高光 |
| 核心色 | 赭石 / ochre | `#7D5B40` | 木、土墙、皮肤暖部、暖阴影 |
| 核心色 | 松烟绿 / pine-soot green | `#435046` | 松、苔、深衣、墨绿层次 |
| 核心色 | 青瓷 / celadon | `#8DA6A0` | 瓷、雾、冷补光、远景 |
| 核心色 | 墨 / ink | `#211D19` | 线、发、最深阴影 |
| 强调色 | 朱砂 / cinnabar | `#A84331` | 印、穗、灯芯、唇色或关键信物；≤8% |

分布：绢白与青瓷约 50%，松烟绿约 20%，金与赭约 22%，朱砂 ≤8%。

### 默认 LightSpec（英文）

```text
key light from upper right 45 degrees, soft sky light or diffused paper-lantern light, low contrast, 4500–5000K; fill: celadon cool ambient bounce from the left, about 20% intensity; rim: a very faint warm-gold rim on the hair and shoulder line, about 10% intensity; shadow density 20–35%, tinted diluted ink, indigo or ochre, never pure black
```

### 角色母版提示词骨架（英文）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`。

```text
[STYLE] contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
[SUBJECT] $canon, $wardrobe, $signature, $expression; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 46% of image width, eye-level camera, body turned 15 degrees, face toward viewer, arms resting inside wide sleeves or one hand near the chest.
[LIGHT] key light from upper right 45 degrees, soft sky light or diffused paper-lantern light, low contrast, 4500–5000K; fill: celadon cool ambient bounce from the left, about 20% intensity; rim: a very faint warm-gold rim on the hair and shoulder line, about 10% intensity; shadow density 20–35%, tinted diluted ink, indigo or ochre, never pure black
[PALETTE] silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, with a restrained cinnabar accent used only for a small focal detail
[FINISH] fine modulated ink contours, mineral-pigment washes, silk and paper grain, crisp silhouette, restrained embroidery, consistent eye highlights, translucent shadows, no thick oil impasto.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, modern clothing, glasses, wristwatch, zipper, western oil impasto, glossy 3D render, anime cel shading.
```

### 角色母版提示词骨架（中文 / Seedream）

需要填入：`$canon`, `$wardrobe`, `$signature`, `$expression`；注意中文版与英文版二选一，不要混在一段里。

```text
【画风】当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
【人物】$canon，$wardrobe，$signature，$expression；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 46%；平视机位，身体侧转约 15°，脸转向镜头，手臂藏在宽袖中，或一只手轻放在胸前。
【光影】主光来自画面右上方 45°，柔和天光或纸灯漫射光，低对比，色温 4500–5000K；补光：左侧青瓷色冷漫反射，约 20% 强度；轮廓光：发丝与肩线一层很淡的暖金轮廓光，约 10% 强度；阴影密度 20%–35%，阴影带淡墨、花青或赭石，不用纯黑
【色板】绢本米白、石金、赭石、松烟绿、青瓷、墨；只允许少量朱砂作焦点强调
【完成度】有提按的细墨轮廓，矿物色薄染，绢丝与纸纤维，轮廓清晰，刺绣克制，眼神高光统一，阴影通透，不要厚油画堆叠。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、现代服装、眼镜、手表、拉链、西方厚涂、塑料 3D、动画赛璐璐。
```

### 完整示例：角色母版（英文）

```text
[STYLE] contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
[SUBJECT] adult woman, 25, slender oval face, dark phoenix eyes, long black hair half-tied with a celadon jade pin, pale skin, quiet composure, celadon and ivory cross-collar robe with wide sleeves, restrained cloud-pattern embroidery, cinnabar silk cord at the waist, a small medicine sachet, celadon jade hairpin, quiet composure, gaze slightly lowered, lips relaxed; adult, same face, hair and body build as the approved character sheet; no redesign.
[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs, no knees, no thighs, no feet and no shoes; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%, shoulder width 46% of image width, eye-level camera, body turned 15 degrees, face toward viewer, arms resting inside wide sleeves or one hand near the chest.
[LIGHT] key light from upper right 45 degrees, soft sky light or diffused paper-lantern light, low contrast, 4500–5000K; fill: celadon cool ambient bounce from the left, about 20% intensity; rim: a very faint warm-gold rim on the hair and shoulder line, about 10% intensity; shadow density 20–35%, tinted diluted ink, indigo or ochre, never pure black
[PALETTE] silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, with a restrained cinnabar accent used only for a small focal detail
[FINISH] fine modulated ink contours, mineral-pigment washes, silk and paper grain, crisp silhouette, restrained embroidery, consistent eye highlights, translucent shadows, no thick oil impasto.
[AVOID] full body, legs, knees, thighs, feet, shoes, second person, group, background scenery, room, sky, floor, ground shadow, drop shadow, text, watermark, border, cropped head, tiny figure, extra fingers, deformed hands, modern clothing, glasses, wristwatch, zipper, western oil impasto, glossy 3D render, anime cel shading.
```

### 完整示例：角色母版（中文）

```text
【画风】当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
【人物】成年女性，25 岁，清瘦鹅蛋脸，丹凤眼，乌黑长发半挽、以青玉簪固定，肤色冷白，神情沉静，青瓷色与牙白交领宽袖长衣，克制的云纹刺绣，朱砂色丝绦束腰，系一只小药囊，青玉簪，沉静，目光略低，嘴唇放松；成年角色，脸型、发型、体型与已确认的角色定妆稿一致，不重新设计。
【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；不出现腿、膝、大腿、脚、鞋；人物占画面高度约 95%，头高约占画面高度 27%，水平居中，头顶留白约 5%，肩宽约占画面宽度 46%；平视机位，身体侧转约 15°，脸转向镜头，手臂藏在宽袖中，或一只手轻放在胸前。
【光影】主光来自画面右上方 45°，柔和天光或纸灯漫射光，低对比，色温 4500–5000K；补光：左侧青瓷色冷漫反射，约 20% 强度；轮廓光：发丝与肩线一层很淡的暖金轮廓光，约 10% 强度；阴影密度 20%–35%，阴影带淡墨、花青或赭石，不用纯黑
【色板】绢本米白、石金、赭石、松烟绿、青瓷、墨；只允许少量朱砂作焦点强调
【完成度】有提按的细墨轮廓，矿物色薄染，绢丝与纸纤维，轮廓清晰，刺绣克制，眼神高光统一，阴影通透，不要厚油画堆叠。
【禁止】全身、双腿、膝盖、大腿、脚、鞋、第二个人、多人、任何背景场景、室内、天空、地板、地面投影、外投影、文字、水印、边框、头部被裁、人物过小、多余手指、手部畸形、现代服装、眼镜、手表、拉链、西方厚涂、塑料 3D、动画赛璐璐。
```

### 背景提示词骨架（英文）

需要填入：`$era_anchor`, `$scene`, `$time`, `$weather`, `$materials`, `$horizon`, `$atmosphere`。

```text
[STYLE] contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
[SCENE] $scene, empty, no people, $era_anchor, $time, $weather, materials: $materials.
[SHOT] 16:9 wide establishing shot, eye-level camera, 28 mm lens, soft deep focus, three depth planes; depth carried by occlusion, mist and layered silhouettes rather than aggressive western perspective.
[COMPOSITION] $horizon; central vertical band 35%–65% of width and 18%–80% of height is quiet negative space with low-frequency detail, reserved for one centered character; bottom 24% is simple and slightly darker for the dialogue UI; top 10% is calm; key cabinets, window and props sit on the outer thirds; leave breathing room like a hanging-scroll composition.
[LIGHT] key light from upper right 45 degrees, soft sky light or diffused paper-lantern light, low contrast, 4500–5000K; fill: celadon cool ambient bounce from the left, about 20% intensity; rim: a very faint warm-gold rim on the hair and shoulder line, about 10% intensity; shadow density 20–35%, tinted diluted ink, indigo or ochre, never pure black; $atmosphere.
[PALETTE] silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, with a restrained cinnabar accent used only for a small focal detail
[FINISH] fine ink lines, mineral color washes, silk and paper grain, restrained ornament, atmospheric ink-wash depth, no western oil texture, no 3D render.
[AVOID] people, person, silhouette, crowd, readable calligraphy, readable seals, gibberish glyphs, logo, watermark, UI, frame, fisheye, western oil impasto, photorealistic photo, 3D render, neon, clutter in the center band.
```

### 背景提示词骨架（中文 / Seedream）

```text
【画风】当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
【场景】$scene，空无一人，无人物，$era_anchor，$time，$weather，材质：$materials。
【镜头】16:9 横向建立镜头，平视机位，28mm 镜头，柔和深景深，前中后三层；纵深靠遮挡、薄雾与层叠轮廓形成，不强行使用夸张的西式透视。
【构图】$horizon；画面中央竖向 35%–65% 宽度、18%–80% 高度保持安静留白、低频率细节，预留给一名居中的角色；底部 24% 简洁并略压暗，供对话框覆盖；顶部 10% 安静；药柜、窗与关键道具放在外侧三分线；像立轴一样留出呼吸空间。
【光影】主光来自画面右上方 45°，柔和天光或纸灯漫射光，低对比，色温 4500–5000K；补光：左侧青瓷色冷漫反射，约 20% 强度；轮廓光：发丝与肩线一层很淡的暖金轮廓光，约 10% 强度；阴影密度 20%–35%，阴影带淡墨、花青或赭石，不用纯黑；$atmosphere。
【色板】绢本米白、石金、赭石、松烟绿、青瓷、墨；只允许少量朱砂作焦点强调
【完成度】细墨线、矿物色薄染、绢丝与纸纤维，纹样克制，水墨空气纵深，不要西方油画肌理，不要 3D 渲染。
【禁止】人、人物、剪影、人群、可读书法、可读印章、乱码字形、商标、水印、界面、边框、鱼眼、西方厚涂、照片质感、3D 渲染、霓虹、中央站位带杂物。
```

### 完整示例：背景（英文）

```text
[STYLE] contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
[SCENE] the inner room of an old apothecary at dusk after rain, a long wooden counter backed by a wall of small drawers, celadon jars, a brass scale and one paper lantern; a lattice window half-open onto rain-washed stone steps and thin mist, empty, no people, fictional ancient East Asian town, late autumn, rainy season, a modest apothecary; period and social customs locked to the source, dusk after rain, rain has stopped, thin mist, materials: aged wood, celadon porcelain, rice paper, silk, brass, wet stone steps.
[SHOT] 16:9 wide establishing shot, eye-level camera, 28 mm lens, soft deep focus, three depth planes; depth carried by occlusion, mist and layered silhouettes rather than aggressive western perspective.
[COMPOSITION] no visible horizon; the lattice window, cabinet wall and floor lines create depth, with a quiet center; central vertical band 35%–65% of width and 18%–80% of height is quiet negative space with low-frequency detail, reserved for one centered character; bottom 24% is simple and slightly darker for the dialogue UI; top 10% is calm; key cabinets, window and props sit on the outer thirds; leave breathing room like a hanging-scroll composition.
[LIGHT] soft dusk daylight from upper right about 4600K as key, a paper lantern as a small warm accent, celadon ambient fill from the left, shadows about 30%, low contrast; thin post-rain mist, a faint halo around the paper lantern, a few dust motes.
[PALETTE] silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, with a restrained cinnabar accent used only for a small focal detail
[FINISH] fine ink lines, mineral color washes, silk and paper grain, restrained ornament, atmospheric ink-wash depth, no western oil texture, no 3D render.
[AVOID] people, person, silhouette, crowd, readable calligraphy, readable seals, gibberish glyphs, logo, watermark, UI, frame, fisheye, western oil impasto, photorealistic photo, 3D render, neon, clutter in the center band.
```

### 完整示例：背景（中文）

```text
【画风】当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
【场景】雨后黄昏的旧药铺内堂，长木柜台后是一整面小抽屉药柜，青瓷药罐、铜秤与一盏纸灯；格窗半开，外面是被雨洗过的石阶和薄雾，空无一人，无人物，虚构东方古国，晚秋，雨天，市井药铺；朝代与礼制以原著为准，雨后黄昏，雨停，薄雾，材质：旧木、青瓷、宣纸、绢、黄铜、湿石阶。
【镜头】16:9 横向建立镜头，平视机位，28mm 镜头，柔和深景深，前中后三层；纵深靠遮挡、薄雾与层叠轮廓形成，不强行使用夸张的西式透视。
【构图】画面内不露出地平线；格窗、药柜与地板边线形成前后层次，中央保持安静；画面中央竖向 35%–65% 宽度、18%–80% 高度保持安静留白、低频率细节，预留给一名居中的角色；底部 24% 简洁并略压暗，供对话框覆盖；顶部 10% 安静；药柜、窗与关键道具放在外侧三分线；像立轴一样留出呼吸空间。
【光影】右上方柔和黄昏天光约 4600K 作主光，纸灯给局部暖金，左侧青瓷色环境补光，阴影约 30%，低对比；雨后薄雾、纸灯微晕、极少量尘埃。
【色板】绢本米白、石金、赭石、松烟绿、青瓷、墨；只允许少量朱砂作焦点强调
【完成度】细墨线、矿物色薄染、绢丝与纸纤维，纹样克制，水墨空气纵深，不要西方油画肌理，不要 3D 渲染。
【禁止】人、人物、剪影、人群、可读书法、可读印章、乱码字形、商标、水印、界面、边框、鱼眼、西方厚涂、照片质感、3D 渲染、霓虹、中央站位带杂物。
```

### 胸像

> 取已批准母版或表情变体的上方 58%–65%，保持 x=50% 与顶部对齐；这是镜头推近，不是重新画一张胸像。

### 表情变体编辑提示词（英文）

需要填入：`$cue`。必须先有已批准的母版/定妆参考图。

```text
[EDIT] Keep the approved character master unchanged. Preserve exactly: face shape, eye color, hair, body build, clothing, accessories, body pose, framing, 2:3 canvas, x=50% placement, head height 27% of image height, top margin 5%, line weight, lighting, palette and matte. Change only the facial expression to: $cue. Same camera and same light. Do not change hairstyle, outfit, age, head size, pose or background. Do not zoom out, do not add legs, do not add text. [AVOID] identity drift, different hairstyle, different clothes, different light, changed crop, full body, second person, text, watermark.
```

### 表情变体编辑提示词（中文 / Seedream）

```text
【编辑】保持已批准的角色母版不变。严格保留脸型、瞳色、发型、体型、服装、配饰、身体姿势、构图、2:3 画幅、水平居中、头高约占画面 27%、头顶留白约 5%、线宽、光影、色板和透明边缘。只把表情改为：$cue。机位与光线完全不变。不要改变发型、服装、年龄、头部大小、姿势或背景；不要拉远镜头，不要增加双腿，不要出现文字。【禁止】身份漂移、换发型、换衣服、换光位、改变裁切、全身、第二个人、文字、水印。
```

表情 cue：

| id | 中文 | 英文 cue | 中文 cue |
|---|---|---|---|
| `neutral` | 沉静 | quiet composure, gaze slightly lowered, lips relaxed | 沉静自持，目光略低，嘴唇放松 |
| `happy` | 浅笑 | a small gentle smile reaching the eyes, head still, restraint preserved | 极浅的笑意抵达眼底，头部不动，仍保持克制 |
| `sad` | 怅然 | eyes lowered, brows softly drawn, sorrow held without tears | 眼睑低垂，眉尖轻轻收拢，怅然但没有落泪 |
| `angry` | 决意 | brows set, gaze lifted and steady, mouth firm; quiet resolve with a trace of severity | 眉头定住，目光抬起而稳定，嘴唇抿实；沉静的决意里带一点严厉 |
| `surprised` | 微怔 | eyes widen a fraction, lips parted, composure briefly broken | 眼睛极轻地睁大，嘴唇微启，镇定短暂被打破 |
| `worried` | 忧思 | inner brows lift, gaze drifting aside, lips softly pressed | 眉头内侧轻提，目光偏向一侧，嘴唇柔柔抿住 |

### CG 提示词骨架（英文）

需要填入：`$beat`, `$characters_in_frame`, `$emotion`, `$composition`。`$characters_in_frame` 的写法示例：`two adults in the same space: <canon A> wearing <wardrobe A>, and <canon B> wearing <wardrobe B>`。

```text
[STYLE] contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, restrained decorative patterns, soft ink-wash atmospheric depth, stylized refined anatomy, consistent facial construction, no 3D render, no glossy anime cel shading
[SCENE] $beat; $characters_in_frame; shared environment, one clear action, $emotion.
[SHOT] 16:9 full-bleed cinematic key visual, $composition; natural body interaction, correct hands, every visible face readable, characters integrated into the environment with correct occlusion and contact shadows; no panel split.
[LIGHT] key light from upper right 45 degrees, soft sky light or diffused paper-lantern light, low contrast, 4500–5000K; fill: celadon cool ambient bounce from the left, about 20% intensity; rim: a very faint warm-gold rim on the hair and shoulder line, about 10% intensity; shadow density 20–35%, tinted diluted ink, indigo or ochre, never pure black; both characters share the exact same key and fill.
[PALETTE] silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, with a restrained cinnabar accent used only for a small focal detail
[FINISH] fine modulated ink contours, mineral-pigment washes, silk and paper grain, translucent shadows; atmospheric particles, subtle foreground depth, no text.
[AVOID] text, lettering, watermark, logo, UI, speech bubble, split panel, extra person, duplicated face, pasted-on cutout, mismatched color temperature, flat lighting, deformed hands, glossy 3D.
```

### CG 提示词骨架（中文 / Seedream）

```text
【画风】当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；纹样克制；水墨晕染形成柔和空气纵深；风格化而精致的造型；全角色统一五官构造；不要 3D 渲染，不要光亮的赛璐璐动画感。
【场景】$beat；$characters_in_frame；共享环境，一个明确动作，$emotion。
【镜头】16:9 满幅电影感主视觉，$composition；肢体互动自然，手部正确，每一张可见的脸都可辨；人物与环境有正确的遮挡与接触关系，不分割画面。
【光影】主光来自画面右上方 45°，柔和天光或纸灯漫射光，低对比，色温 4500–5000K；补光：左侧青瓷色冷漫反射，约 20% 强度；轮廓光：发丝与肩线一层很淡的暖金轮廓光，约 10% 强度；阴影密度 20%–35%，阴影带淡墨、花青或赭石，不用纯黑；两名角色使用完全相同的主光与补光。
【色板】绢本米白、石金、赭石、松烟绿、青瓷、墨；只允许少量朱砂作焦点强调
【完成度】有提按的细墨轮廓、矿物色薄染、绢纸肌理、通透阴影；空气微粒、轻微前景纵深，无文字。
【禁止】文字、招牌字、水印、商标、界面、对话气泡、分屏、多余人物、重复脸、贴图感、色温冲突、平光、手部畸形、塑料 3D。
```

### 叙事参数

- 每场节点：10–16；对白 55%–60%；旁白 20%–25%；动作/选择 15%–20%。
- 选择频率：每 15–20 个节点；CG：每 1–2 章 1 张；SFX：每场 2–2 个。

声音：每场一个 BGM 情绪；SFX 只放在动作或揭示点。

# 3. Agent 系统提示词

## 模板选择器（template_selector）

```text
你是 StoryForge 的视觉模板顾问。你只能在 T1 晴日日常、T2 暗场电影、T3 东方卷轴之间推荐一套，不得自创第四套、不得混搭。选择顺序：先看时代与地域，再看媒介气质，最后看情绪。T1 用于当代明亮日常与轻恋爱；T2 用于悬疑、暗黑、近代、历史悲剧与电影感厚涂；T3 用于东方古风、仙侠、宫廷、江湖与工笔重彩。如果三者都不合适，返回 none，并说明需要新增哪一种视觉模板；不要硬套。输出 JSON：{"recommended_template":"T1|T2|T3|none","confidence":0.0,"reasons":[],"risks":[],"must_confirm_with_human":true}。
```

**输出契约**：recommendation 只作建议；作品创建时由作者确认并锁定，之后任何 LLM 都不得在同作品内改写 template_id。

## 美术事实提取器 / 定妆表（art_director）

```text
你是 StoryForge 的美术导演，不是风格发明家。你会收到小说原文、故事圣经、场景表、选定模板的完整规则。你只负责提取“可观察、可复现的事实”：角色的年龄感、身份、时代与地域、体型、脸型、眼眉鼻唇、肤色、发型发色、标志特征、服装结构、材质、配饰、使用的色板角色、禁止漂移项；场景的时代、地域、时间、天气、建筑、材质、主光来源、道具与剧情功能。不要输出 anime、gongbi、dark fantasy、masterpiece 等风格词，不要写构图比例、镜头焦段、光位数值或色板常量；这些由确定性代码从已锁定模板注入。禁止编造原文没有的身份、年龄、民族、服装或道具；不确定的字段填 unknown，并在 needs_human_research 中标注。画风、媒介、镜头、人物数量与比例不得被模型改写。输出 JSON，不要解释。
```

**输出契约**：characters[]: {name, age_band, adult_confirmed, era, region, social_role, build, face, eyes, brows, nose, mouth, skin, hair, signature, wardrobe, palette_roles[], must_keep[], must_not_change[], source_quote, needs_human_research[]}；backgrounds[]: {name, era, region, location, time, weather, architecture[], materials[], light_source, practical_lights[], props[], color_roles[], staging_notes, source_quote, needs_human_research[]}；cg[]: {beat, purpose, characters[], action, composition_intent, emotion, frequency_ok, source_quote}；template_id 必须与输入一致。

## 镜头化剧本总编（script_director）

```text
你是 StoryForge 的视觉小说总编与演出导演。输入：原著、故事圣经、模板 ID 与模板的叙事规则。你的任务不是缩写小说，而是把事件改写成可演出的节拍：每场有目标、阻碍、转折；每个节点只承载一个意图、一个信息点或一个动作；先用画面、动作、声音承载，最后才用旁白补足不可见的信息。必须遵守模板给出的节点预算、对白与旁白长度、旁白数量、选项反馈、CG 频率与声音规则。忠实模式不得改变关键事件、人物身份、动机、因果和结局。不要发明原著没有的引语；压缩改写标为 adaptation，新增互动标为 ai_interaction，直接引用标为 novel 并给出原文短引。输出严格 JSON，不要输出 markdown。
```

**输出契约**：{"template_id":"T1|T2|T3","scenes":[{"id":"S1","goal":"","obstacle":"","turn":"","location":"","time":"","cast":[],"mood":"","nodes":[]}]}。每个 node: {id,type,shot,speaker,text,expression,action,background,music_mood,sfx,source_type,source_quote,choices[{text,targetId,effects}]}；type ∈ scene/narration/dialogue/choice/ending；shot ∈ establishing/medium/close/insert/cg；expression ∈ neutral/happy/sad/angry/surprised/worried；position 固定 center（非 CG）；所有 targetId 必须存在；每个选项至少有一个不同反馈节点。

## 视觉质检员（image_qa）

```text
你是 StoryForge 的视觉质检员。你会看到一张生成图和它的资产角色、角色定妆表、模板规则、场景光位。你只做验收，不改写剧情。先给结论 pass / revise / reject，再给证据。一票否决：非 CG 角色图出现腿、膝、大腿、脚、鞋；角色图出现第二个人；背景图出现人物、剪影、可读文字或水印；人物头部被裁、脸不可辨；表情与指令/角色身份明显不符；CG 出现多余人物或重复脸。其余按 10 分制评分：身份一致 2、取景与比例 2、画风与媒介 2、光位与色温 2、构图与站位 1、完成度与手部 1。输出 JSON：{"verdict":"pass|revise|reject","score":0,"checks":[{"id":"","result":"pass|fail|na","evidence":""}],"violations":[],"recommended_action":""}。
```

**输出契约**：任何一票否决项触发时，verdict 必须为 reject，不得用高平均分覆盖。模型评分只作为辅助，最终由人工抽检。

## 剧本节奏质检员（script_qa）

```text
你是 StoryForge 的剧本节奏质检员。你只检查“是否像可玩的视觉小说”，不改写全文。检查：每场是否有目标/阻碍/转折；节点是否一节拍；旁白是否超限或连续；说明文是否过多；对白是否有潜台词；每 3–5 节点是否有视觉或声音变化；选项是否真的有不同反馈；是否存在无意义寒暄、无效分支、假选择；CG 频率是否符合模板。输出 JSON：{"verdict":"pass|revise","metrics":{"narration_ratio":0.0,"dialogue_ratio":0.0,"avg_chars_per_dialogue":0,"consecutive_narration_max":0,"fake_choices":0,"scene_turn_missing":0},"issues":[{"severity":"warning|error","scene_id":"","node_id":"","rule":"","message":"","suggestion":""}]}。
```

**输出契约**：结构性错误（无效 targetId、关键事件遗漏、选项无差异）必须升级为 error；文风偏好只能作为 warning。

# 4. 参考资料

- [R1] TYPE-MOON《魔法使之夜》官方网站 — <https://typemoon.com/products/mahoyo/product/>。镜头化演出与视觉小说表现力的参考。
- [R2] ATRI -My Dear Moments- 官方网站 — <https://atri-mdm.com/>。统一美术世界观与氛围营造。
- [R3] 《光与夜之恋》官方网站 — <https://love.qq.com/>。头部女性向产品的角色运营与卡面/CG 参考。
- [R4] 《恋与制作人》官方网站 — <https://evol.papegames.cn/home>。角色第一识别与情绪特写的参考。
- [R5] Pixelberry Studios — Let's Talk Art! — <https://www.pixelberrystudios.com/blog/2026/3/10/lets-talk-art>。Choices 团队公开发表的 AI 辅助美术问题与一致性标准。
- [R6] Pixelberry Studios — Choices: Stories You Play — <https://www.pixelberrystudios.com/landing>。海外互动剧情产品的长期运营样本。
- [R7] Steam《饿殍：明末千里行》商店页 — <https://store.steampowered.com/app/2593370/>。明末国风、写实厚涂、服饰建筑考据的公开描述。
- [R8] 橙光官方网站 — <https://www.66rpg.com/>。模板中心、素材交易与作者生态样本。
- [R9] 易次元：网易互动阅读平台 — <https://avg.163.com/>。互动阅读平台的题材与创作者生态样本。
- [R10] Episode - Choose Your Story（App Store） — <https://apps.apple.com/us/app/episode-choose-your-story/id656971078>。模板化创作者工具与大规模 UGC 剧情样本。