"""提示词分类体系（v12.4 内容提示词设计师专用）

把《人物提示词分类框架》《背景提示词分类》两套 Word 文档落成可计算的五级结构：
一级分类（5 类） → 二级项（如「基础属性」） → 三级字段（如「性别」） → 取值（英文 tag + 中文名）。

设计原则：
- 字段顺序固定，同一个角色 / 场景的提示词永远按同一顺序拼装，便于复现和对比；
- LLM 只负责「从给定取值里选」和「写不太确定的补充词」，拼装由本模块确定性完成；
- 英文 tag 用于 SD1.5，中文名用于前端展示，二者一一对应，前端能看到「一级一级」的分类。
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# 人物：五类（《人物提示词分类框架》）
# ---------------------------------------------------------------------------
CHARACTER_GROUPS = [
    {'code': 'C1', 'title': '一、核心人物特征类', 'purpose': '主体定义', 'items': [
        {'label': '基础属性', 'fields': [
            ('gender', '性别', {'female': '女性', 'male': '男性', 'androgynous': '中性'}),
            ('age', '年龄段', {'child': '幼年', 'teenager': '少年', 'young adult': '青年',
                              'middle-aged': '中年', 'elderly': '老年'}),
            ('ethnicity', '人种/地域感', {'east asian': '东亚', 'european': '欧美', 'fantasy race': '奇幻种族'}),
        ]},
        {'label': '身材样貌', 'fields': [
            ('build', '体型', {'slender': '纤细', 'petite': '娇小', 'curvy': '丰满',
                              'muscular': '肌肉线条', 'tall': '高挑'}),
            ('proportion', '身高比例', {'seven head proportion': '七头身', 'eight head proportion': '八头身',
                                      'realistic proportion': '写实比例'}),
            ('skin', '肤色', {'porcelain skin': '瓷白', 'fair skin': '冷白皮', 'tan skin': '小麦色'}),
        ]},
        {'label': '五官细节', 'fields': [
            ('face', '脸型', {'oval face': '鹅蛋脸', 'heart-shaped face': '瓜子脸',
                             'round face': '圆脸', 'sharp face': '瘦削脸'}),
            ('eyes', '眼型', {'phoenix eyes': '丹凤眼', 'almond eyes': '杏眼',
                             'peach blossom eyes': '桃花眼', 'round eyes': '圆眼'}),
            ('eye color', '瞳色', {'black eyes': '黑瞳', 'brown eyes': '棕瞳', 'blue eyes': '蓝瞳',
                                  'gray blue eyes': '灰蓝瞳', 'red eyes': '红瞳', 'golden eyes': '金瞳'}),
            ('nose', '鼻型', {'straight nose': '直鼻', 'small nose': '小巧鼻', 'high nose bridge': '高鼻梁'}),
            ('lips', '唇形', {'thin lips': '薄唇', 'full lips': '厚唇', 'cupid bow lips': '唇峰明显'}),
        ]},
        {'label': '发型发色', 'fields': [
            ('hair length', '发长', {'long hair': '长发', 'shoulder length hair': '齐肩短发',
                                    'short hair': '短发', 'twintails': '双马尾'}),
            ('hair color', '发色', {'black hair': '黑发', 'brown hair': '棕发', 'blonde hair': '金发',
                                   'silver hair': '银灰发', 'red hair': '红发', 'blue hair': '蓝发'}),
            ('bangs', '刘海', {'straight bangs': '平刘海', 'side swept bangs': '侧分刘海',
                              'no bangs': '无刘海', 'messy bangs': '碎刘海'}),
            ('hair texture', '发质', {'smooth hair': '顺滑', 'wavy hair': '微卷',
                                     'messy hair': '蓬乱', 'braided hair': '编发'}),
        ]},
        {'label': '特殊标记', 'fields': [
            ('mark', '标志特征', {'tear mole': '泪痣', 'freckles': '雀斑', 'scar': '疤痕',
                                'dimples': '酒窝', '': '无'}),
        ]},
    ]},
    {'code': 'C2', 'title': '二、动态与情绪类', 'purpose': '神态动作', 'items': [
        {'label': '表情神态', 'fields': [
            ('expression', '基础表情', {'smile': '微笑', 'calm': '平静', 'cold': '冷峻',
                                       'melancholy': '忧郁', 'surprised': '惊讶', 'angry': '愤怒', 'worried': '担忧'}),
            ('micro expression', '微表情', {'slightly smiling': '嘴角微扬', 'lazy gaze': '眼神慵懒',
                                           'pressed lips': '抿嘴', 'furrowed brows': '眉头微皱'}),
            ('gaze', '眼神方向', {'looking at viewer': '直视镜头', 'looking away': '看向远方',
                                 'looking down': '低垂眼帘', 'looking aside': '侧目'}),
        ]},
        {'label': '身体姿态', 'fields': [
            ('stance', '整体姿势', {'standing': '站立', 'sitting': '坐姿', 'walking': '行走',
                                  'running': '奔跑', 'leaning': '倚靠', 'side view': '侧身'}),
            ('hands', '手部动作', {'arms at sides': '双手自然垂放', 'hand on cheek': '单手托腮',
                                 'hands together': '双手交叉', 'holding object': '手持物件',
                                 'one hand raised': '单手抬起'}),
            ('legs', '腿部姿态', {'legs together': '双腿并拢', 'one leg forward': '单腿向前',
                                'crossed legs': '双腿交叉'}),
        ]},
        {'label': '互动关系', 'fields': [
            ('interaction', '互动方式', {'holding umbrella': '撑伞', 'holding book': '持书',
                                        'holding cup': '握杯', 'petting animal': '抚摸动物',
                                        'touching hair': '整理头发', '': '无'}),
        ]},
    ]},
    {'code': 'C3', 'title': '三、造型与穿搭类', 'purpose': '服饰配饰', 'items': [
        {'label': '服装形制', 'fields': [
            ('outfit', '服装类型', {'suit': '西装', 't-shirt': 'T恤', 'hoodie': '卫衣',
                                   'school uniform': '制服', 'long coat': '长风衣', 'hanfu': '汉服',
                                   'cheongsam': '旗袍', 'kimono': '和服', 'work clothes': '工装'}),
            ('outfit color', '主色', {'black': '黑', 'white': '白', 'navy': '藏青', 'gray': '灰',
                                     'brown': '棕', 'red': '红', 'blue': '蓝'}),
            ('material', '服装材质', {'silk': '真丝反光', 'leather': '皮革褶皱', 'cotton linen': '棉麻垂感',
                                    'tweed': '粗花呢', 'knit': '针织纹理'}),
        ]},
        {'label': '配饰道具', 'fields': [
            ('head accessory', '头部配饰', {'glasses': '眼镜', 'hairpin': '发簪', 'hat': '帽子',
                                          'ribbon': '发带', '': '无'}),
            ('neck accessory', '颈部配饰', {'necklace': '项链', 'scarf': '围巾', 'necktie': '领带', '': '无'}),
            ('hand accessory', '手部配饰', {'ring': '戒指', 'watch': '手表', 'gloves': '手套',
                                          'bracelet': '手环', '': '无'}),
        ]},
    ]},
    {'code': 'C4', 'title': '四、环境与氛围类', 'purpose': '场景光影', 'items': [
        {'label': '场景环境', 'fields': [
            ('scene place', '所处环境', {'cafe': '咖啡馆', 'study': '书房', 'studio': '摄影棚',
                                        'bedroom': '卧室', 'street': '街道', 'park': '公园',
                                        'seaside': '海边', 'forest': '森林', 'plain background': '纯色背景'}),
            ('time of day', '时段', {'dawn': '清晨', 'noon': '正午', 'afternoon': '午后',
                                    'dusk': '黄昏', 'night': '夜晚', 'midnight': '深夜'}),
            ('weather', '天气', {'clear sky': '晴天', 'overcast': '阴天', 'light rain': '小雨',
                                'heavy rain': '暴雨', 'snow': '雪天', 'fog': '雾天'}),
        ]},
        {'label': '光影设计', 'fields': [
            ('light direction', '光源方向', {'side light': '侧光', 'backlight': '逆光', 'top light': '顶光',
                                            'rim light': '轮廓光', 'front light': '正面光'}),
            ('light quality', '光线性质', {'soft diffused light': '柔和漫射光', 'hard light': '硬质直射光',
                                          'tyndall effect': '丁达尔光束', 'window light': '窗光',
                                          'neon light': '霓虹灯', 'rembrandt lighting': '伦勃朗光'}),
        ]},
        {'label': '色彩色调', 'fields': [
            ('palette', '主色调', {'cool blue tone': '冷蓝调', 'warm orange tone': '暖橙调',
                                  'morandi tone': '莫兰迪色', 'gray tone': '灰调', 'black gold tone': '黑金质感'}),
            ('saturation', '饱和度', {'low saturation': '低饱和', 'high saturation': '高饱和',
                                     'high contrast': '高对比'}),
            ('filter', '滤镜感', {'vintage film': '复古胶片', 'japanese fresh': '日系清新',
                                 'dark gothic': '暗黑哥特', '': '无'}),
        ]},
    ]},
    {'code': 'C5', 'title': '五、摄影与画质类', 'purpose': '镜头参数', 'items': [
        {'label': '镜头视角', 'fields': [
            ('shot', '景别', {'close-up': '特写', 'half body': '半身', 'cowboy shot': '七分身',
                             'full body': '全身', 'wide shot': '远景'}),
            ('angle', '拍摄角度', {'eye level': '平视', 'high angle': '俯拍', 'low angle': '仰拍',
                                  'three quarter view': '四分之三侧面'}),
        ]},
        {'label': '镜头参数', 'fields': [
            ('lens', '焦段感', {'85mm lens': '85mm 人像镜头', 'wide angle': '广角',
                               'telephoto': '长焦', 'standard lens': '标准焦段'}),
            ('depth of field', '景深', {'shallow depth of field': '浅景深虚化背景',
                                       'deep depth of field': '深景深'}),
            ('aperture', '光圈效果', {'bokeh': '焦外光斑', 'sharp focus': '锐利对焦', '': '无'}),
        ]},
        {'label': '画质与风格', 'fields': [
            ('art style', '艺术风格', {'anime illustration': '日系二次元', 'thick paint': '厚涂插画',
                                      'cyberpunk': '赛博朋克', 'ink wash': '国风水墨',
                                      'photorealistic': '写实摄影'}),
            ('quality', '画质参数', {'masterpiece': '杰作', 'best quality': '最高画质',
                                    '8k': '8K 超清', 'ultra detailed': '超高细节', 'noiseless': '无噪点'}),
        ]},
    ]},
]

# ---------------------------------------------------------------------------
# 背景：五类（《背景提示词分类》）
# ---------------------------------------------------------------------------
BACKGROUND_GROUPS = [
    {'code': 'B1', 'title': '一、核心场景属性类', 'purpose': '主体定义', 'items': [
        {'label': '场景基础', 'fields': [
            ('space type', '场景类型', {'indoor': '室内', 'outdoor': '室外', 'semi-open space': '半开放空间',
                                       'abstract space': '抽象空间', 'fantasy space': '奇幻异空间'}),
            ('function', '功能属性', {'bedroom': '卧室', 'living room': '客厅', 'cafe': '咖啡馆',
                                     'bookstore': '书店', 'street': '街道', 'station': '车站',
                                     'forest': '森林', 'seaside': '海边', 'factory': '工厂',
                                     'warehouse': '仓库', 'dock': '码头', 'castle': '城堡',
                                     'cave': '洞窟', 'temple': '神殿'}),
            ('scale', '空间尺度', {'micro scene': '微距场景', 'narrow space': '狭小空间',
                                 'regular space': '常规空间', 'open space': '开阔空间',
                                 'epic scene': '宏大史诗场景'}),
        ]},
        {'label': '地域时代', 'fields': [
            ('era', '地域时代', {'modern city': '现代都市', 'republican era': '复古民国',
                                'medieval europe': '中世纪欧洲', 'oriental ancient': '东方古风',
                                'cyberpunk future': '赛博科幻', 'post apocalypse': '末日废土'}),
        ]},
        {'label': '核心元素', 'fields': [
            ('architecture', '建筑形制', {'pointed roof': '尖顶', 'flat roof': '平顶',
                                          'arcade building': '骑楼', 'tower': '塔楼', '': '无'}),
            ('nature', '自然景观', {'trees': '树木', 'rocks': '岩石', 'flowers': '花草',
                                  'stream': '溪流', 'waterfall': '瀑布', '': '无'}),
            ('landmark', '标志性物件', {'street lamp': '路灯', 'signboard': '招牌', 'bridge': '桥梁',
                                       'statue': '雕像', 'bookshelf': '书架', 'clock': '时钟', '': '无'}),
            ('special mark', '特殊标识', {'graffiti': '涂鸦', 'poster': '海报', 'ruins': '残垣断壁',
                                         'runes': '古老符文', '': '无'}),
        ]},
    ]},
    {'code': 'B2', 'title': '二、动态与氛围类', 'purpose': '环境叙事', 'items': [
        {'label': '时间与天气', 'fields': [
            ('time', '时间时段', {'dawn': '清晨', 'noon': '正午', 'afternoon': '午后', 'dusk': '黄昏',
                                'night': '夜晚', 'late night': '深夜', 'daybreak': '凌晨破晓'}),
            ('weather', '天气状态', {'clear': '晴天', 'cloudy': '阴天', 'light rain': '小雨',
                                    'heavy rain': '暴雨', 'snow': '雪天', 'fog': '雾天',
                                    'windy': '大风', 'thunderstorm': '雷暴'}),
        ]},
        {'label': '动态元素', 'fields': [
            ('people activity', '人物活动', {'none': '无人物', 'pedestrian silhouette': '行人剪影',
                                            'back view figure': '独处背影'}),
            ('nature motion', '自然动态', {'falling leaves': '落叶飘飞', 'flowing water': '河水流动',
                                          'swaying curtain': '窗帘飘动', 'rain streaks': '雨丝',
                                          'snowflakes': '飞雪', '': '无'}),
            ('light motion', '光影动态', {'moving light spots': '光斑移动', 'flickering neon': '霓虹闪烁',
                                         'candle flicker': '烛光摇曳', '': '无'}),
        ]},
        {'label': '情绪基调', 'fields': [
            ('mood', '情绪基调', {'quiet healing': '静谧治愈', 'lively bustle': '喧闹烟火',
                                 'desolate': '荒凉萧瑟', 'cozy lazy': '温馨慵懒',
                                 'oppressive suspense': '压抑悬疑', 'grand epic': '恢弘壮阔'}),
        ]},
    ]},
    {'code': 'B3', 'title': '三、风格与质感类', 'purpose': '视觉调性', 'items': [
        {'label': '美术风格', 'fields': [
            ('art style', '美术风格', {'anime background': '日系二次元', 'thick paint': '厚涂插画',
                                       'ink wash': '国风水墨', 'cyberpunk': '赛博朋克',
                                       'pixel art': '像素风', 'watercolor': '水彩手绘',
                                       'steampunk': '蒸汽朋克'}),
        ]},
        {'label': '材质质感', 'fields': [
            ('texture', '材质质感', {'brick wall': '砖墙肌理', 'rough stone': '石墙粗糙感',
                                    'glass reflection': '玻璃反光', 'rusted metal': '金属锈蚀',
                                    'wood grain': '木材纹理', 'soft vegetation': '植被绒毛感'}),
        ]},
        {'label': '风格滤镜', 'fields': [
            ('filter', '风格滤镜', {'vintage film': '复古胶片', 'japanese fresh': '日系清新',
                                   'dark gothic': '暗黑哥特', 'morandi palette': '莫兰迪色系',
                                   'pastel palette': '马卡龙色系', 'black gold': '黑金质感', '': '无'}),
        ]},
        {'label': '特殊效果', 'fields': [
            ('effect', '特殊效果', {'film grain': '颗粒感', 'soft focus': '朦胧柔焦',
                                   'fisheye distortion': '鱼眼畸变', 'tilt shift': '移轴效果',
                                   'glitch art': '故障艺术', '': '无'}),
        ]},
    ]},
    {'code': 'B4', 'title': '四、光影与色彩类', 'purpose': '光影表现', 'items': [
        {'label': '光源设计', 'fields': [
            ('light source', '光源', {'sunlight': '日光', 'moonlight': '月光', 'sky light': '天光',
                                     'street lamp light': '路灯', 'ceiling light': '顶灯',
                                     'neon light': '霓虹', 'candle light': '烛光', 'torch light': '火把'}),
            ('light direction', '光源方向', {'side light': '侧光', 'backlight': '逆光', 'top light': '顶光',
                                            'bottom light': '底光', 'front light': '正面光'}),
            ('shadow', '阴影质感', {'soft shadow': '软阴影', 'hard shadow': '硬阴影',
                                   'long cast shadow': '长投影'}),
        ]},
        {'label': '色彩色调', 'fields': [
            ('palette', '主色调', {'cool blue': '冷蓝调', 'warm orange': '暖橙调', 'retro green': '复古绿',
                                  'gray tone': '灰调', 'black gold': '黑金色'}),
            ('saturation', '饱和度', {'low saturation': '低饱和灰调', 'high saturation': '高饱和浓郁',
                                     'monochrome': '黑白单色'}),
            ('temperature', '色彩倾向', {'warm tone': '暖调', 'cool tone': '冷调', 'neutral tone': '中性调'}),
            ('air', '空气质感', {'thin mist': '薄雾氤氲', 'dust particles': '尘埃颗粒',
                                'water vapor': '水汽弥漫', 'smoke': '烟尘缭绕', '': '无'}),
        ]},
    ]},
    {'code': 'B5', 'title': '五、摄影与画质类', 'purpose': '镜头参数', 'items': [
        {'label': '镜头视角', 'fields': [
            ('shot', '景别', {'close-up': '特写', 'medium shot': '中景', 'wide shot': '全景',
                             'long shot': '远景', 'aerial view': '鸟瞰全景'}),
            ('angle', '拍摄角度', {'eye level': '平视', 'high angle': '俯拍', 'low angle': '仰拍',
                                  'three quarter view': '四分之三侧角', "god's eye view": '上帝视角'}),
        ]},
        {'label': '镜头参数', 'fields': [
            ('lens', '焦段感', {'wide angle': '广角', 'standard lens': '标准焦段',
                               'telephoto': '长焦', 'fisheye lens': '鱼眼'}),
            ('depth of field', '景深', {'shallow depth of field': '浅景深虚化背景',
                                       'deep depth of field': '深景深全画面清晰'}),
            ('aperture', '光圈效果', {'lens flare': '镜头眩光', 'bokeh': '焦外光斑', '': '无'}),
        ]},
        {'label': '画质参数', 'fields': [
            ('quality', '画质参数', {'8k': '8K 超清', 'ultra detailed': '超高细节',
                                    'sharp focus': '锐利对焦', 'cinematic': '电影质感',
                                    'noiseless': '无噪点'}),
        ]},
    ]},
]

GROUPS = {'character': CHARACTER_GROUPS, 'background': BACKGROUND_GROUPS}

CHARACTER_DEFAULT_NEGATIVE = (
    'full body, legs, knees, thighs, feet, shoes, multiple people, second person, group, '
    'cropped head, cut off head, tiny figure, out of frame, ground shadow, drop shadow, '
    'floor, background scenery, text, watermark'
)
BACKGROUND_DEFAULT_NEGATIVE = (
    'people, character, person, human figure, silhouette, crowd, pedestrian, portrait, '
    'readable text, lettering, signboard, logo, subtitle, speech bubble, watermark, UI, distorted architecture'
)


def groups(kind: str) -> list:
    return GROUPS.get(kind, CHARACTER_GROUPS)


def fields(kind: str) -> list:
    """按固定顺序返回 (字段 key, 中文标签, 取值表)。"""
    out = []
    for group in groups(kind):
        for item in group['items']:
            for key, label, options in item['fields']:
                out.append((key, label, options))
    return out


def normalize(kind: str, spec: dict | None) -> dict:
    """只保留合法字段，取值统一成小写英文 tag；非法取值原样保留（防止丢信息）。"""
    spec = spec if isinstance(spec, dict) else {}
    clean = {}
    for key, _label, options in fields(kind):
        raw = spec.get(key, '')
        if isinstance(raw, (list, tuple)):
            raw = ', '.join(str(x) for x in raw if str(x).strip())
        value = str(raw or '').strip().strip(',').lower()
        clean[key] = value
    return clean


def cn_of(kind: str, key: str, value: str) -> str:
    for fkey, _label, options in fields(kind):
        if fkey == key:
            return options.get(value, value)
    return value


def codebook(kind: str) -> str:
    """给 LLM 的取值表文本：一级分类 → 二级项 → 字段：可选值。"""
    lines = []
    for group in groups(kind):
        lines.append(f"【{group['title']}（{group['purpose']}）】")
        for item in group['items']:
            parts = []
            for key, label, options in item['fields']:
                keys = [k for k in options.keys() if k]
                parts.append(f"{key}({label})：{'/'.join(keys)}")
            lines.append(f"- {item['label']}： " + '； '.join(parts))
    return '\n'.join(lines)


# 锁定视觉模板后，以下字段不再参与图像提示词拼装（防止与 2:3 胯部立绘或 16:9 空景冲突）。
CHARACTER_LOCKED_EXCLUDE = {
    'proportion', 'stance', 'legs', 'interaction',
    'scene place', 'time of day', 'weather',
    'light direction', 'light quality', 'palette', 'saturation', 'filter',
    'shot', 'angle', 'lens', 'depth of field', 'aperture', 'art style', 'quality',
}
BACKGROUND_LOCKED_EXCLUDE = {
    'people activity', 'art style', 'filter', 'angle', 'lens', 'depth of field', 'aperture', 'quality',
}


def value_allowed_for_asset(kind: str, key: str, value: str = '') -> bool:
    if kind == 'character':
        if key in CHARACTER_LOCKED_EXCLUDE:
            return False
        return True
    if kind == 'background':
        if key in BACKGROUND_LOCKED_EXCLUDE:
            return False
        if key == 'effect' and value in {'fisheye distortion', 'glitch art'}:
            return False
        if key == 'shot' and value in {'close-up', 'aerial view'}:
            return False
        return True
    return True


def compose_en(kind: str, spec: dict) -> str:
    """把分类取值按固定顺序拼成英文 tag 串（SD1.5 / ComfyUI 用）。"""
    tags = []
    for key, _label, _options in fields(kind):
        value = (spec or {}).get(key, '')
        if value and value_allowed_for_asset(kind, key, value) and value not in tags:
            tags.append(value)
    return ', '.join(tags)


def compose_cn(kind: str, spec: dict) -> str:
    """把分类取值拼成中文说明，供前端「中文说明」栏展示。"""
    chunks = []
    for group in groups(kind):
        parts = []
        for item in group['items']:
            values = []
            for key, _label, options in item['fields']:
                value = (spec or {}).get(key, '')
                if value and value_allowed_for_asset(kind, key, value):
                    values.append(options.get(value, value))
            if values:
                parts.append(f"{item['label']}：" + '、'.join(values))
        if parts:
            chunks.append(f"{group['title']}——" + '；'.join(parts))
    return '；'.join(chunks)


def breakdown(kind: str, spec: dict, include_empty: bool = False) -> list:
    """前端渲染用的分级结构：一级分组 → 二级项 → 三级字段（英文 tag / 中文名 / 可编辑标记）。"""
    out = []
    for group in groups(kind):
        items = []
        for item in group['items']:
            leaves = []
            for key, label, options in item['fields']:
                value = (spec or {}).get(key, '')
                allowed = bool(value_allowed_for_asset(kind, key, value or ''))
                if not value and not include_empty:
                    continue
                leaves.append({'field': label, 'key': key, 'en': value or '',
                               'cn': options.get(value, value) if value else '',
                               'options': options, 'allowed': allowed})
            if leaves:
                items.append({'label': item['label'], 'leaves': leaves})
        if items:
            out.append({'code': group['code'], 'title': group['title'],
                        'purpose': group['purpose'], 'items': items})
    return out


def negative(kind: str, extra: list | None = None) -> str:
    base = BACKGROUND_DEFAULT_NEGATIVE if kind == 'background' else CHARACTER_DEFAULT_NEGATIVE
    extras = [str(x).strip() for x in (extra or []) if str(x).strip()]
    return ', '.join([base] + extras)


def coverage(kind: str, spec: dict) -> dict:
    """分类填充度，用于 QA 和前端提示。"""
    total = filled = 0
    for key, _label, _options in fields(kind):
        total += 1
        if (spec or {}).get(key):
            filled += 1
    return {'filled': filled, 'total': total,
            'ratio': round(filled / total, 2) if total else 0.0}
