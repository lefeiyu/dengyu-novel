"""StoryForge 视觉生产模板运行时（v1.0）。

读取 docs/templates/storyforge_visual_templates_v1.json，为文本模型、图片引擎与
舞台渲染提供唯一事实来源：
- LLM 只提取角色/场景/剧情节拍事实，不能改写画风、镜头比例、光位和色板；
- 角色母版固定 2:3、头顶到胯部、人物占高 95%、头高 27%、x=50%；
- 背景 16:9 无人物、中央 35%–65% 低对比站位带、底部 24% 对话区；
- 非 CG 舞台同一时刻只显示一名焦点角色，多人同框只走 CG。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

PACK_PATH = Path(__file__).resolve().parents[1] / "docs" / "templates" / "storyforge_visual_templates_v1.json"
TEMPLATE_IDS = ("T1", "T2", "T3")
_PACK: dict | None = None

_FALLBACK_STYLE = {
    "T1": {
        "style_en": "contemporary anime visual novel illustration, clean fine warm-brown lineart, soft cel shading with gentle gradient transitions, airy luminous lighting, crisp silhouettes, subtle paper-grain finish, consistent facial construction",
        "style_zh": "当代日系二次元视觉小说插画；干净细腻的暖棕线稿；柔和赛璐璐明暗；通透明亮；轮廓清晰；细节克制；全角色统一五官构造。",
        "light_en": "key light from upper left 45 degrees, soft daylight, 5200–5600K, cool sky bounce from the right at 15–25% intensity",
        "light_zh": "主光来自画面左上方 45°，柔和日光，色温 5200–5600K，右侧冷天光补光 15%–25%。",
        "palette_en": "warm paper, peach skin, chestnut, sea-salt blue, mist teal, ink blue-grey, small coral accent",
        "palette_zh": "暖纸白、蜜桃、栗棕、海盐蓝、雾青、墨蓝灰；少量珊瑚强调",
    },
    "T2": {
        "style_en": "cinematic semi-realistic painterly illustration, controlled visible oil brushwork, deep chiaroscuro, selective detail on faces and hands, muted desaturated palette, subtle 35 mm film grain, no glossy 3D render",
        "style_zh": "电影感半写实厚涂插画；克制的油画笔触；深度明暗对比；脸部与手部选择性清晰；低饱和色域；轻微胶片颗粒；不要塑料 3D 感。",
        "light_en": "key light from upper left 45 degrees, one warm practical source 2900–3200K, cold ambient fill 6500K at 15–25%, narrow cold rim, shadow density 55–70%",
        "light_zh": "主光来自左上方 45° 单一暖色实际光源（2900–3200K），右侧 6500K 冷补光 15%–25%，冷青窄轮廓光，阴影密度 55%–70%。",
        "palette_en": "night ink, charcoal violet, cold slate, aged umber, parchment, cold fog blue, restrained rust red accent",
        "palette_zh": "墨夜、炭紫、冷石板、旧铜褐、羊皮纸、冷雾青；少量铁锈红强调",
    },
    "T3": {
        "style_en": "contemporary Chinese gongbi-inspired illustration, fine ink linework with modulated weight, mineral pigment washes, silk and aged rice-paper texture, soft ink-wash depth, consistent facial construction",
        "style_zh": "当代工笔重彩与水墨空气感结合的东方插画；细而有提按的墨线；矿物色薄染；绢本与旧宣纸肌理；统一五官构造。",
        "light_en": "key light from upper right 45 degrees, soft sky light or diffused paper-lantern light 4500–5000K, celadon cool bounce from the left about 20%, faint warm-gold rim, shadow density 20–35%",
        "light_zh": "主光来自画面右上方 45° 柔和天光或纸灯漫射光（4500–5000K），左侧青瓷色冷补光约 20%，淡暖金轮廓光，阴影密度 20%–35%。",
        "palette_en": "silk ivory, mineral gold, ochre, pine-soot green, celadon, ink, small cinnabar accent",
        "palette_zh": "绢本米白、石金、赭石、松烟绿、青瓷、墨；少量朱砂强调",
    },
}


def get_pack() -> dict:
    global _PACK
    if _PACK is None:
        if PACK_PATH.is_file():
            _PACK = json.loads(PACK_PATH.read_text(encoding="utf-8"))
        else:
            _PACK = {"schema_version": "1.0.0", "templates": [], "shared": {}}
    return _PACK


def template_version() -> str:
    return str(get_pack().get("schema_version") or "1.0.0")


def normalize_template_id(value: Any) -> str:
    raw = str(value or "").strip().upper()
    for tid in TEMPLATE_IDS:
        if raw == tid or raw.startswith(tid + " ") or raw.startswith(tid + "｜") or raw.startswith(tid + "|"):
            return tid
    aliases = {
        "晴日日常": "T1", "SUNLIT DAYS": "T1",
        "暗场电影": "T2", "NOCTURNE FILM": "T2",
        "东方卷轴": "T3", "INK SCROLL": "T3",
    }
    return aliases.get(raw, "")


def get_template(template_id: str) -> dict:
    tid = normalize_template_id(template_id) or "T1"
    for item in get_pack().get("templates") or []:
        if item.get("id") == tid:
            return item
    return {}


def public_catalog() -> list[dict]:
    out = []
    for tid in TEMPLATE_IDS:
        t = get_template(tid)
        st = t.get("style") or {}
        rhythm = (t.get("script") or {}).get("rhythm") or {}
        palette = st.get("palette") or {}
        colors = [c.get("hex") for c in (palette.get("core") or []) if c.get("hex")]
        accent = palette.get("accent") or {}
        if accent.get("hex"):
            colors.append(accent["hex"])
        out.append({
            "id": tid, "name_zh": t.get("name_zh", tid), "name_en": t.get("name_en", ""),
            "tagline": t.get("tagline", ""), "best_for": t.get("best_for", []),
            "tone": (t.get("script") or {}).get("tone", ""),
            "style_zh": st.get("style_block_zh") or _FALLBACK_STYLE[tid]["style_zh"],
            "colors": colors, "nodes_per_scene": rhythm.get("nodes_per_scene", [10, 16]),
            "dialogue_share_pct": rhythm.get("dialogue_share_pct", [60, 70]),
        })
    return out


_T3_HINTS = ("古风", "古代", "仙侠", "修仙", "修真", "宫廷", "皇宫", "江湖", "武侠", "侠客", "掌门", "太子", "殿下",
             "郡主", "王妃", "皇后", "贵妃", "朝代", "唐朝", "宋朝", "明朝", "大明", "大宋", "发簪", "玉佩", "汉服", "东方玄幻")
_T2_HINTS = ("悬疑", "推理", "侦探", "民国", "近代", "谍战", "特务", "惊悚", "恐怖", "凶杀", "谋杀", "诡秘", "暗黑",
             "黑帮", "审讯", "档案", "血迹", "复仇", "犯罪", "鸦片", "旧上海", "1920", "1930")
_T1_HINTS = ("现代", "当代", "都市", "校园", "高中", "大学", "办公室", "公司", "恋爱", "甜宠", "治愈", "青春",
             "咖啡", "海边小镇", "偶像", "娱乐圈", "职场", "同居", "心动")
_T2_STYLE_HINTS = ("厚涂", "油画", "半写实", "nocturne", "film noir", "semi-realistic")
_T3_STYLE_HINTS = ("工笔", "水墨", "国风", "重彩", "gongbi", "ink wash", "ink scroll")


def choose_template(options: dict | None = None, work: Any = None, sample_text: str = "", bible: dict | None = None) -> tuple[str, str]:
    options = options or {}
    explicit = normalize_template_id(options.get("template_id"))
    if explicit:
        return explicit, "author_selected"
    legacy = str(options.get("art_style") or "").strip()
    explicit_legacy = normalize_template_id(legacy)
    if explicit_legacy:
        return explicit_legacy, "art_style_alias"
    if legacy and legacy not in {"日系二次元视觉小说插画，精致线稿，统一色彩体系"}:
        low = legacy.lower()
        if any(k in legacy or k in low for k in _T3_STYLE_HINTS):
            return "T3", "art_style_medium"
        if any(k in legacy or k in low for k in _T2_STYLE_HINTS):
            return "T2", "art_style_medium"
        if "赛璐璐" in legacy or "日系" in legacy:
            return "T1", "art_style_medium"
    if work is not None and not isinstance(work, dict) and hasattr(work, "keys"):
        try:
            work = {k: work[k] for k in work.keys()}
        except Exception:
            work = None
    try:
        raw_tags = work.get("tags") if work is not None else []
        title = str(work.get("title") or "")
        desc = str(work.get("description") or "")
    except (AttributeError, TypeError):
        raw_tags, title, desc = [], "", ""
    if isinstance(raw_tags, str):
        txt = raw_tags.strip()
        if txt.startswith("["):
            try:
                tags = json.loads(txt)
            except (ValueError, TypeError):
                tags = [txt]
        else:
            tags = [t.strip() for t in re.split(r"[,，、]", txt) if t.strip()]
    else:
        tags = list(raw_tags or []) if isinstance(raw_tags, (list, tuple)) else []
    bible = bible or {}
    world = " ".join(str(bible.get(k) or "") for k in ("era", "setting", "tone", "overall_summary", "summary"))
    era_region_text = (world + " " + " ".join(map(str, tags))).lower()
    full_text = (era_region_text + " " + title + " " + desc + " " + sample_text[:12000]).lower()
    s3 = sum(5 for w in _T3_HINTS if w.lower() in era_region_text) + sum(2 for w in _T3_HINTS if w.lower() in full_text) + sum(2 for w in _T3_STYLE_HINTS if w.lower() in full_text)
    s2 = sum(4 for w in _T2_HINTS if w.lower() in era_region_text) + sum(2 for w in _T2_HINTS if w.lower() in full_text) + sum(2 for w in _T2_STYLE_HINTS if w.lower() in full_text)
    s1 = sum(4 for w in _T1_HINTS if w.lower() in era_region_text) + sum(1 for w in _T1_HINTS if w.lower() in full_text)
    if s3 >= max(4, s2, s1):
        return "T3", "auto_era_genre"
    if s2 >= max(4, s3, s1):
        return "T2", "auto_era_genre"
    return "T1", "auto_modern_or_default"

def expression_cue(template_id: str, expression: str = "neutral", lang: str = "zh") -> str:
    cues = (get_template(template_id).get("character") or {}).get("expressions") or []
    wanted = str(expression or "neutral").strip().lower()
    chosen = next((c for c in cues if c.get("id") == wanted), None) or next((c for c in cues if c.get("id") == "neutral"), None)
    if chosen:
        return str(chosen.get("cue_zh" if lang == "zh" else "cue_en") or "")
    return "自然平静的神态" if lang == "zh" else "calm natural gaze, relaxed closed mouth"


def default_light_spec(template_id: str) -> dict:
    tid = normalize_template_id(template_id) or "T1"
    t = get_template(tid)
    st = (t.get("style") or {}).get("lighting") or {}
    fb = _FALLBACK_STYLE[tid]
    return {
        "keyDirection": st.get("key_direction", "画面左上方 45°" if tid != "T3" else "画面右上方 45°"),
        "keyDirectionEn": st.get("key_direction_en", "upper left 45 degrees" if tid != "T3" else "upper right 45 degrees"),
        "keyTemperatureK": st.get("key_temperature_k", [5200, 5600] if tid == "T1" else [2900, 3200] if tid == "T2" else [4500, 5000]),
        "shadowDensityPct": st.get("shadow_density_pct", [15, 30] if tid == "T1" else [55, 70] if tid == "T2" else [20, 35]),
        "promptEn": t.get("light_prompt_en") or fb["light_en"],
        "promptZh": t.get("light_prompt_zh") or fb["light_zh"],
        "practicalLights": [], "atmosphere": "",
    }


def scene_light_spec(template_id: str, bg_facts: dict | None = None) -> dict:
    """背景先定光位；只在模板主光方向内补充实际光源与大气，不允许反向主光。"""
    spec = default_light_spec(template_id)
    facts = bg_facts or {}
    practical = facts.get("practical_lights") or facts.get("practicalLights") or []
    if isinstance(practical, str):
        practical = [practical] if practical.strip() else []
    practical = [str(x).strip() for x in practical if str(x).strip()][:5]
    source = str(facts.get("light_source") or "").strip()
    atmosphere = str(facts.get("atmosphere") or facts.get("staging_notes") or "").strip()
    spec["timeWeather"] = " / ".join(x for x in (str(facts.get("time") or "").strip(), str(facts.get("weather") or "").strip()) if x)
    if atmosphere or practical or source:
        src_text = ", ".join(x for x in ([source] if source else []) + practical) or "ambient bounce"
        zh_src = ", ".join(x for x in ([source] if source else []) + practical) or "环境漫射光"
        spec["promptZh"] += f"；场景实际光源补充：{zh_src}" + (f"；{atmosphere}" if atmosphere else "") + "。保持同一主光方向与色温逻辑"
        spec["promptEn"] += f"; scene practical sources: {src_text}" + (f"; atmosphere: {atmosphere}" if atmosphere else "") + ". Maintain the same key direction and palette"
    spec["practicalLights"] = practical
    spec["atmosphere"] = atmosphere
    return spec


def _style_pair(template_id: str) -> tuple[str, str]:
    st = get_template(template_id).get("style") or {}
    fb = _FALLBACK_STYLE[normalize_template_id(template_id) or "T1"]
    return (st.get("style_block_zh") or fb["style_zh"], st.get("style_block_en") or fb["style_en"])


def _palette_pair(template_id: str) -> tuple[str, str]:
    t = get_template(template_id)
    fb = _FALLBACK_STYLE[normalize_template_id(template_id) or "T1"]
    return (t.get("palette_prompt_zh") or fb["palette_zh"], t.get("palette_prompt_en") or fb["palette_en"])


def _replace_locked_sections(prompt: str, template_id: str, lang: str, light_spec: dict | None) -> str:
    """锁定 STYLE / LIGHT / PALETTE 三段；模板骨架其余比例与镜头硬约束原样保留。"""
    style_zh, style_en = _style_pair(template_id)
    pal_zh, pal_en = _palette_pair(template_id)
    default_light = default_light_spec(template_id)
    lines = []
    for line in prompt.splitlines():
        if lang == "zh":
            if line.startswith("【画风】"):
                line = "【画风】" + style_zh
            elif line.startswith("【光影】"):
                light = (light_spec or {}).get("promptZh") or default_light["promptZh"]
                line = "【光影】" + light
            elif line.startswith("【色板】"):
                line = "【色板】" + pal_zh
        else:
            if line.startswith("[STYLE]"):
                line = "[STYLE] " + style_en
            elif line.startswith("[LIGHT]"):
                light = (light_spec or {}).get("promptEn") or default_light["promptEn"]
                line = "[LIGHT] " + light
            elif line.startswith("[PALETTE]"):
                line = "[PALETTE] " + pal_en
        lines.append(line)
    return "\n".join(lines).strip() + "\n"


def _fill(template_text: str, mapping: dict[str, str]) -> str:
    out = template_text
    for key, value in mapping.items():
        out = out.replace("$" + key, str(value or "").strip())
    return out


def clean_slot_text(text: Any, max_len: int = 600) -> str:
    """清洗 LLM 事实槽位里的解释性括号注释与脏标点，只保留给图像模型的描述文字。"""
    s = str(text or "").strip()
    s = re.sub(r"[（(][^（）()]*(?:原文|未说明|未描述|推断)[^（）()]*[）)]", "", s)
    s = re.sub(r"原文未[^。；;，,]*[。；;，,]?", "", s)
    s = s.replace("。，", "，").replace("，。", "。").replace("；，", "；").replace("。；", "；").replace("。。", "。")
    s = re.sub(r"[，,]{2,}", "，", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ，,、；;")[:max_len]


def _join_cn(*parts: Any, default: str = "") -> str:
    values = [str(x).strip(" ，,、") for x in parts if str(x or "").strip(" ，,、")]
    return "，".join(values) or default


def _join_en(*parts: Any, default: str = "") -> str:
    values = [str(x).strip(" ,;") for x in parts if str(x or "").strip(" ,;")]
    return ", ".join(values) or default


def fallback_character_facts(character: dict, taxonomy_spec: dict | None = None) -> dict:
    from . import prompt_taxonomy as taxonomy
    spec = taxonomy.normalize("character", taxonomy_spec or {})
    spec = {k: v for k, v in spec.items() if taxonomy.value_allowed_for_asset("character", k, v)}
    gender = spec.get("gender") or ""
    age = str(character.get("age") or "").strip()
    role = str(character.get("role") or "").strip()
    appearance = str(character.get("appearance") or "").strip()
    bg = str(character.get("background") or "").strip()
    age_band = spec.get("age") or "young adult"
    gender_zh = taxonomy.cn_of('character', 'gender', gender) if gender else ''
    canon_zh = _join_cn(gender_zh, age, role, appearance, default="外貌以原著角色档案为准")
    tags_en = taxonomy.compose_en("character", spec)
    canon_en = tags_en or _join_en(role, age, "canonical appearance from source novel")
    return {
        "age_band": age_band,
        "adult_confirmed": (bool(re.search(r"(1[89]|[2-9]\d)\s*岁", age)) or (not age and age_band not in {"child", "teenager"})),
        "canon_zh": canon_zh,
        "canon_en": canon_en,
        "wardrobe_zh": appearance if any(w in appearance for w in ("衣", "裙", "袍", "衫", "西装", "制服")) else (bg[:80] if bg else "服装形制与材质严格遵循原著时代与身份"),
        "wardrobe_en": spec.get("outfit", "") and _join_en(spec.get("outfit"), spec.get("outfit color"), spec.get("material")) or "period-accurate outfit matching the character's canonical social role and era",
        "signature_zh": character.get("signature") or (taxonomy.cn_of("character", "mark", spec["mark"]) if spec.get("mark") else ""),
        "signature_en": spec.get("mark", "") or spec.get("head accessory", "") or "no invented signature prop beyond canon",
        "era": str(character.get("era") or ""),
        "region": str(character.get("region") or ""),
        "source_quote": "",
    }


def build_character_prompt(template_id: str, character: dict, facts: dict | None = None, *,
                           lang: str = "zh", light_spec: dict | None = None, expression: str = "neutral") -> str:
    facts = dict(facts or fallback_character_facts(character))
    fb = fallback_character_facts(character)
    canon = clean_slot_text(facts.get("canon_zh" if lang == "zh" else "canon_en") or facts.get("canon") or fb["canon_zh" if lang == "zh" else "canon_en"])
    wardrobe = clean_slot_text(facts.get("wardrobe_zh" if lang == "zh" else "wardrobe_en") or facts.get("wardrobe") or fb["wardrobe_zh" if lang == "zh" else "wardrobe_en"])
    signature = clean_slot_text(facts.get("signature_zh" if lang == "zh" else "signature_en") or facts.get("signature") or fb["signature_zh" if lang == "zh" else "signature_en"])
    era = str(facts.get("era") or "").strip()
    region = str(facts.get("region") or "").strip()
    era_tag = _join_cn(era, region) if lang == "zh" else _join_en(era, region)
    if era_tag and era_tag not in canon:
        canon = _join_cn(era_tag, canon) if lang == "zh" else _join_en(era_tag, canon)
    t = get_template(template_id)
    skeleton = (t.get("prompts") or {}).get("character_master") or {}
    text = skeleton.get("template_zh" if lang == "zh" else "template_en")
    if not text:
        style = _style_pair(template_id)[0 if lang == "zh" else 1]
        light = (light_spec or default_light_spec(template_id))["promptZh" if lang == "zh" else "promptEn"]
        text = (f"【画风】{style}\n【人物】$canon，$wardrobe，$signature，$expression。\n【镜头】仅一人，视觉小说半身立绘，从头顶画到胯部，在胯部截断；人物占画面高度约 95%，头高约占 27%，居中，头顶留白约 5%。\n【光影】{light}\n【色板】$palette\n【禁止】全身、腿、脚、鞋、第二个人、背景、文字、水印。\n") if lang == "zh" else (f"[STYLE] {style}\n[SUBJECT] $canon, $wardrobe, $signature, $expression.\n[SHOT] one person only, upper-body visual-novel sprite, from top of head to hip, cut at hip, no legs or feet; figure fills 95% of image height, head height 27% of image height, centered at x=50%, top margin 5%.\n[LIGHT] {light}\n[PALETTE] $palette\n[AVOID] full body, legs, feet, shoes, second person, background scenery, text, watermark.\n")
    if not signature or signature in {"无", "unknown", "原著未说明"}:
        text = text.replace("，$signature", "").replace("$signature, ", "").replace(", $signature", "").replace("$signature", "")
        signature = "无额外配饰" if lang == "zh" else "clean silhouette"
    mapping = {
        "canon": canon, "wardrobe": wardrobe, "signature": signature,
        "expression": expression_cue(template_id, expression or "neutral", lang),
        "palette": _palette_pair(template_id)[0 if lang == "zh" else 1],
    }
    out = _replace_locked_sections(_fill(text, mapping), template_id, lang, light_spec)
    non_adult = facts.get("adult_confirmed") is False
    age_band = str(facts.get("age_band") or "").lower()
    if non_adult or age_band in {"child", "teenager"}:
        if lang == "zh":
            out = out.replace("成年角色，脸型、发型、体型", f"严格保持原著年龄段（{facts.get('age_band') or '少年/儿童'}）的身形与脸型，脸型、发型、体型")
        else:
            out = out.replace("adult, same face", f"canon age band ({facts.get('age_band') or 'teenager'}), age-appropriate build, same face")
    return out


def build_background_prompt(template_id: str, location: dict, facts: dict | None = None, *,
                            lang: str = "zh", light_spec: dict | None = None) -> tuple[str, dict]:
    facts = facts or {}
    desc = str(location.get("description") or "").strip()
    visual = str(location.get("visual_features") or "").strip()
    time_weather = str(location.get("time_or_weather") or "").strip()
    name = str(location.get("name") or "场景").strip()
    era = str(facts.get("era") or "").strip()
    region = str(facts.get("region") or "").strip()
    era_en = str(facts.get("era_en") or "").strip()
    region_en = str(facts.get("region_en") or "").strip()
    tax_en = ""
    try:
        from . import prompt_taxonomy as taxonomy
        tax_spec = taxonomy.normalize("background", facts.get("_taxonomy_spec") or {})
        tax_spec = {k: v for k, v in tax_spec.items() if taxonomy.value_allowed_for_asset("background", k, v)}
        tax_en = taxonomy.compose_en("background", tax_spec)
    except Exception:
        tax_en = ""
    indoor_hint = str(facts.get("space_type") or "") + name + desc
    indoor = any(w in indoor_hint.lower() for w in ("室内", "indoor", "书房", "卧室", "客厅", "档案", "教室", "宫殿", "客栈", "房", "厅", "室", "店"))
    default_horizon_zh = "画面内不强行露出地平线，以墙地交界与家具透视线交代纵深" if indoor else "地平线约在画面高度 57%"
    default_horizon_en = "no visible horizon required; wall-floor junction and furniture perspective lines establish depth" if indoor else "horizon line at about 57% of frame height"

    if lang == "zh":
        scene = str(facts.get("scene_zh") or facts.get("location_zh") or facts.get("location") or _join_cn(name, desc, visual, default=name))
        era_anchor = str(facts.get("era_anchor_zh") or _join_cn(era, region, "年代细节严格以原著为准"))
        time = str(facts.get("time_zh") or facts.get("time") or time_weather or "自然时段以原著为准")
        weather = str(facts.get("weather_zh") or facts.get("weather") or "自然天气以原著为准")
        mats = facts.get("materials_zh") or facts.get("materials") or []
        materials = mats if isinstance(mats, str) else "、".join(str(x) for x in mats if str(x).strip())
        materials = materials or "原著明确的建筑材料与陈设质感"
        horizon = str(facts.get("horizon_zh") or facts.get("horizon") or default_horizon_zh)
        atmosphere = str(facts.get("atmosphere_zh") or facts.get("atmosphere") or "空气透视自然，整体氛围贴合剧情")
    else:
        scene = str(facts.get("scene_en") or facts.get("location_en") or _join_en(tax_en, default="canonical location architecture and props"))
        era_anchor = str(facts.get("era_anchor_en") or _join_en(era_en, region_en, "period details locked to the source"))
        time = str(facts.get("time_en") or (time_weather if time_weather.isascii() else "") or "canonical time of day")
        weather = str(facts.get("weather_en") or "canonical weather")
        mats = facts.get("materials_en") or []
        materials = mats if isinstance(mats, str) else ", ".join(str(x) for x in mats if str(x).strip())
        materials = materials or "period-accurate architectural surfaces and material textures"
        horizon = str(facts.get("horizon_en") or facts.get("horizon") or default_horizon_en)
        atmosphere = str(facts.get("atmosphere_en") or "natural atmospheric perspective")

    t = get_template(template_id)
    skeleton = (t.get("prompts") or {}).get("background") or {}
    text = skeleton.get("template_zh" if lang == "zh" else "template_en")
    if not text:
        raise RuntimeError(f"模板 {template_id} 缺少背景提示词骨架")
    out = _fill(text, {"scene": scene, "era_anchor": era_anchor, "time": time, "weather": weather,
                       "materials": materials, "horizon": horizon, "atmosphere": atmosphere})
    spec = light_spec or scene_light_spec(template_id, facts)
    # scene_light_spec 已把大气写入光位；同时保留骨架末尾的 atmosphere 语义但避免重复。
    out = _replace_locked_sections(out, template_id, lang, spec)
    out = re.sub(r"(【光影】[^\n]+)[；;]\s*" + re.escape(atmosphere) + r"。", r"\1。", out)
    return out, spec


def build_cg_prompt(template_id: str, cg: dict, characters: list[dict], facts_map: dict | None = None, *,
                    lang: str = "zh", light_spec: dict | None = None) -> str:
    facts_map = facts_map or {}
    names = cg.get("characters") or []
    selected = [c for c in characters if not names or c.get("name") in names][:3] or characters[:1]
    descs_zh, descs_en = [], []
    for c in selected:
        f = facts_map.get(c.get("name")) or fallback_character_facts(c)
        descs_zh.append(f"{c.get('name')}（{f.get('canon_zh', '')}，服装：{f.get('wardrobe_zh', '')}）")
        descs_en.append(f"{f.get('canon_en', '')}, wearing {f.get('wardrobe_en', '')}")
    in_frame = "；".join(descs_zh) if lang == "zh" else " and ".join(descs_en)
    if len(selected) > 1:
        in_frame = (f"{len(selected)} 位成年角色在同一空间内：" + in_frame) if lang == "zh" else (f"{len(selected)} canonical characters sharing the same space: " + in_frame)
    t = get_template(template_id)
    text = ((t.get("prompts") or {}).get("cg") or {}).get("template_zh" if lang == "zh" else "template_en")
    if not text:
        raise RuntimeError(f"模板 {template_id} 缺少 CG 提示词骨架")
    mapping = {
        "beat": str(cg.get("beat") or cg.get("event") or ("关键剧情瞬间" if lang == "zh" else "climactic story beat")),
        "characters_in_frame": in_frame or ("单人画面" if lang == "zh" else "one character in frame"),
        "emotion": str(cg.get("emotion") or ("紧张而有张力的情绪" if lang == "zh" else "emotionally charged moment")),
        "composition": str(cg.get("composition_intent") or cg.get("composition") or ("电影感中近景构图，人物与关键环境一次成图，视线集中" if lang == "zh" else "cinematic medium-close composition, integrated environment, clear focal point")),
    }
    return _replace_locked_sections(_fill(text, mapping), template_id, lang, light_spec or default_light_spec(template_id))

NEGATIVE_BASE = "lowres, bad anatomy, bad hands, extra fingers, missing fingers, deformed, blurry face, jpeg artifacts, watermark, signature, logo, text"


def avoid_from_prompt(prompt: str) -> str:
    m = re.search(r"(?:\[AVOID\]|【禁止】)\s*([^\n]+)", prompt or "")
    return m.group(1).strip() if m else ""


def negative_for(kind: str, template_id: str = "T1", extra: Any = None, prompt: str = "") -> str:
    """按资产角色给负向词；角色绝不把 'shadow' 或 'cropped' 笼统禁掉，以保留形体阴影与胯部裁切。"""
    tid = normalize_template_id(template_id) or "T1"
    t = get_template(tid)
    skeleton_key = "character_master" if kind == "character" else "background" if kind in {"scene", "background"} else "cg"
    prompt = prompt or ((t.get("prompts") or {}).get(skeleton_key) or {}).get("template_en", "")
    avoid = avoid_from_prompt(prompt)
    extras = []
    if isinstance(extra, str) and extra.strip():
        extras.append(extra.strip())
    elif isinstance(extra, (list, tuple)):
        extras.extend(str(x).strip() for x in extra if str(x).strip())
    if kind == "character":
        hard = ("full body, legs, knees, thighs, feet, shoes, second person, multiple people, crowd, group, "
                "background scenery, room interior, landscape, sky, floor, ground shadow, drop shadow, cast shadow on floor, "
                "cropped head, cut off head, tiny figure, zoomed out, wide shot, frame border")
        return ", ".join(x for x in (NEGATIVE_BASE, hard, avoid, *extras) if x)
    if kind in {"scene", "background"}:
        hard = ("people, person, human figure, human silhouette, crowd, pedestrians, face, portrait, character sprite, "
                "readable text, lettering, signboard with words, logo, UI, subtitle, watermark, frame border, fisheye, tilted horizon")
        return ", ".join(x for x in (NEGATIVE_BASE, hard, avoid, *extras) if x)
    if kind == "cg":
        hard = "text, lettering, watermark, logo, UI, speech bubble, split panel, extra person, duplicated face, pasted-on cutout"
        return ", ".join(x for x in (NEGATIVE_BASE, hard, avoid, *extras) if x)
    return ", ".join(x for x in (NEGATIVE_BASE, avoid, *extras) if x)


_LOCAL_CONFLICT_TAGS = (
    "full body", "full-body", "cowboy shot", "wide shot", "long shot", "standing full length",
    "legs together", "one leg forward", "crossed legs", "seven head proportion", "eight head proportion",
    "85mm lens", "shallow depth of field", "bokeh", "bokeh lights", "masterpiece", "best quality", "8k",
)


def for_local_positive(prompt: str, kind: str = "character") -> str:
    """把给云端语义模型的分段提示转成 SD1.5 英文正向 tag 串。

    注意：方括号标签（[SHOT]/[AVOID]）在 ComfyUI/A1111 里有强调或调度含义，必须去掉；
    正向提示里的 'no legs / 禁止' 反向描述会被 CLIP 当成正向触发词，必须剥离并交给负向通道。
    """
    text = re.sub(r"(?:\[AVOID\]|【禁止】)[^\n]*", "", prompt or "")
    text = re.sub(r"【[^】\n]+】", ", ", text)
    text = re.sub(r"\[(?:STYLE|SUBJECT|SHOT|LIGHT|PALETTE|FINISH|SCENE|COMPOSITION|EDIT|AVOID)\]", " ", text)
    # 去掉英文负向分句（no legs..., no people..., no redesign...），它们已写入 negative。
    text = re.sub(r"(?:^|[,;.])\s*no\s+[^,.;\n]+", ", ", text, flags=re.I)
    text = re.sub(r"\bno\s+(?:photorealistic|glossy|peers?)[^,.;\n]*", "", text, flags=re.I)
    text = re.sub(r"【[^】]*】", ", ", text)
    for tag in _LOCAL_CONFLICT_TAGS:
        text = re.sub(r"(^|[,;])\s*" + re.escape(tag) + r"\s*(?=[,;]|$)", r"\1", text, flags=re.I)
    text = re.sub(r"\s*\n\s*", ", ", text)
    text = re.sub(r"\s*,\s*", ", ", text)
    text = re.sub(r",{2,}", ", ", text).strip(" ,;\n")
    if kind == "character":
        anchor = "solo, one person only, upper body visual novel sprite, hip-length cut, tight framing, portrait composition, centered, plain solid grey background, simple uniform background"
        return anchor + (", " + text if text else "")
    if kind in {"scene", "background"}:
        return "scenery only, empty scene, 16:9 wide establishing shot, eye-level perspective, clean central negative space" + ", " + text
    return text


_CONFLICT_PHRASES = (
    "全身不裁切", "完整身体不裁切", "全身立绘", "全身像", "完整全身",
    "full body, standing, plain white background", "full body, standing", "full body",
)


def finalize_prompt(kind: str, prompt: str, template_id: str = "T1", negative: str = "",
                    provider: str | None = None, extra_negative: Any = None) -> tuple[str, str]:
    """出图前最后一道确定性闸门：清理冲突词、补齐模板硬约束与负向词。

    即使用户在确认弹窗里改过提示词，画风、人物占比、胯部裁切和 Avoid 也不会被悄悄丢掉。
    """
    tid = normalize_template_id(template_id) or "T1"
    raw = str(prompt or "").strip()
    for phrase in _CONFLICT_PHRASES:
        raw = re.sub(re.escape(phrase), "", raw, flags=re.I)
    is_local = (provider or "") == "local_comfyui"
    pos = for_local_positive(raw, kind) if is_local else raw
    neg = negative_for(kind, tid, extra=extra_negative, prompt=raw)
    if negative.strip() and is_local:
        neg = neg + ", " + negative.strip()
    if not is_local:
        # 云端只收正向 prompt：把禁止项以自然语言 Avoid 附加在末尾，且避免重复。
        avoid = avoid_from_prompt(raw)
        if not avoid:
            avoid = negative_for(kind, tid, extra=extra_negative)
        if "【禁止】" not in raw and "[AVOID]" not in raw:
            pos = pos.rstrip("。") + "。\n【画面硬性要求与禁止】" + avoid + "（以上禁止项均不得出现；画面内不得有任何可读文字、水印或边框）。\n"
    if negative.strip() and not is_local:
        extra_avoid = " ".join(negative.strip().split())[:800]
        if extra_avoid and extra_avoid not in pos:
            pos = pos.rstrip() + "\n【附加禁止（创作者指定）】以下元素同样不得出现：" + extra_avoid + "。"
    return pos, neg


def expression_edit_prompt(template_id: str, cue_id: str, *, lang: str = "zh") -> str:
    t = get_template(template_id)
    tpl = ((t.get("prompts") or {}).get("expression_edit") or {}).get("template_zh" if lang == "zh" else "template_en", "")
    return _fill(tpl, {"cue": expression_cue(template_id, cue_id, lang)})


def focus_name_for_node(node: dict) -> str:
    """非 CG 镜头唯一焦点：显式 focus > 说话人 > 无（旁白/建立空镜留空台）。"""
    focus = str(node.get("focus") or "").strip()
    if focus and focus.lower() not in {"none", "null", "无", "空"}:
        return focus
    if node.get("type") in {"dialogue", "choice", "ending", "end"}:
        return str(node.get("speaker") or "").strip()
    return ""


def build_focus_character_tracks(chapter: dict, character_map: dict[str, str]) -> list[dict]:
    """生成不重叠的单人焦点轨道；自定义变体按 expressionId 分段，保证变体图真正被显示与发布。

    startIndex 使用舞台幕坐标（timelineCol，缺省为节点下标），与 SceneNodes.active 一致。
    """
    nodes = chapter.get("nodes") or []
    beat_key: dict[int, tuple[str, str]] = {}
    for i, node in enumerate(nodes):
        raw_beat = node.get("timelineCol")
        beat = int(raw_beat) if raw_beat not in (None, "") else i
        if _node_has_cg(chapter, i, node):
            cid = ""
        else:
            cid = character_map.get(focus_name_for_node(node), "")
        expr_id = str(node.get("expressionAssetId") or "").strip() if cid else ""
        key = (cid, expr_id)
        if beat in beat_key and beat_key[beat] != key:
            if not beat_key[beat][0] and cid:
                beat_key[beat] = key
        else:
            beat_key[beat] = key

    tracks: list[dict] = []
    beats = sorted(beat_key)
    i = 0
    while i < len(beats):
        start = beats[i]
        cid, expr_id = beat_key[start]
        end = start + 1
        j = i + 1
        while j < len(beats) and beats[j] == end and beat_key[beats[j]] == (cid, expr_id):
            end += 1
            j += 1
        if cid:
            tr = {
                "id": "track_" + uuid_hex(10),
                "assetId": str(cid), "startIndex": start, "duration": max(1, end - start),
                "position": "center", "slot": "center", "x": 50, "y": 0, "scale": 1,
            }
            if expr_id:
                tr["expressionId"] = expr_id
            tracks.append(tr)
        i = j
    return tracks


def uuid_hex(length: int = 10) -> str:
    import uuid
    return uuid.uuid4().hex[:length]

def _node_has_cg(chapter: dict, index: int, node: dict) -> bool:
    beat = node.get("timelineCol") if node.get("timelineCol") is not None else index
    for t in chapter.get("cgTracks") or []:
        s = int(t.get("startIndex") or 0)
        if s <= beat < s + max(1, int(t.get("duration") or 1)):
            return True
    return False


def script_rhythm_summary(chapter: dict) -> dict:
    nodes = chapter.get("nodes") or []
    total = max(1, len(nodes))
    dialogues = [n for n in nodes if n.get("type") == "dialogue"]
    narrs = [n for n in nodes if n.get("type") == "narration"]
    max_consecutive, run = 0, 0
    for n in nodes:
        if n.get("type") == "narration":
            run += 1
            max_consecutive = max(max_consecutive, run)
        else:
            run = 0
    cg_nodes = sum(1 for n in nodes if n.get("shot") == "cg")
    avg_dialogue = round(sum(len((n.get("text") or "").strip()) for n in dialogues) / len(dialogues), 1) if dialogues else 0
    return {
        "nodes": len(nodes), "scenes": len({str(n.get("scene_id") or n.get("scene_name") or "") for n in nodes if n.get("scene_id") or n.get("scene_name")}),
        "dialogue_ratio": round(len(dialogues) / total, 3), "narration_ratio": round(len(narrs) / total, 3),
        "avg_chars_per_dialogue": avg_dialogue, "consecutive_narration_max": max_consecutive,
        "long_dialogues_over_60": sum(1 for n in dialogues if len((n.get("text") or "").strip()) > 60),
        "long_narrations_over_45": sum(1 for n in narrs if len((n.get("text") or "").strip()) > 45),
        "cg_nodes": cg_nodes,
    }

