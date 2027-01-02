"""视觉模板 v1.0 流水线编排：事实提取、剧本约束、提示词与镜头规划。

所有函数只通过 ai_pipeline.call_llm 调用文字模型，Prompt 骨架与硬约束来自
visual_templates（即 storyforge_visual_templates_v1.json），不在此重复发明画风。
"""
from __future__ import annotations

import copy
import re
from typing import Any

from . import prompt_taxonomy as taxonomy
from . import visual_templates as vt

EXPRESSIONS = ("neutral", "happy", "sad", "angry", "surprised", "worried")
SHOTS = ("establishing", "medium", "close", "insert", "cg")
TRANSITIONS = ("cut", "fade", "none")


def _clean_name_map(items: list[dict]) -> dict[str, str]:
    return {str(x.get("name") or "").strip(): str(x.get("name") or "").strip() for x in items if x.get("name")}


def infer_spec(kind: str, text: str) -> dict:
    """从已提取的事实文本本地匹配 taxonomy 选项（不消耗额外 LLM token，也不允许越界词）。"""
    raw = str(text or "")
    low = raw.lower()
    spec: dict[str, str] = {}
    for key, _label, options in taxonomy.fields(kind):
        if not taxonomy.value_allowed_for_asset(kind, key):
            spec[key] = ""
            continue
        found = ""
        for opt_en, opt_cn in options.items():
            if not opt_en:
                continue
            cn_hit = bool(opt_cn) and len(opt_cn) >= 1 and opt_cn in raw
            en_hit = len(opt_en) >= 3 and re.search(r"(?<![a-z])" + re.escape(opt_en.lower()) + r"(?![a-z])", low) is not None
            if cn_hit or en_hit:
                found = opt_en
                break
        spec[key] = found
    return spec


def _pack_for_name(names: dict[str, str], wanted: str) -> str:
    wanted = str(wanted or "").strip()
    if wanted in names:
        return names[wanted]
    for k in names:
        if k and (k in wanted or wanted in k):
            return k
    return ""


def extract_art_facts(template_id: str, bible: dict, characters: list[dict], locations: list[dict],
                      char_tax_specs: dict | None = None) -> dict:
    """按 art_director 契约提取可观察事实（中文 + 英文槽位），风格/镜头/光位数值由代码注入。"""
    from .ai_pipeline import call_llm, parse_json

    pack = vt.get_pack()
    base_system = ((pack.get("agent_prompts") or {}).get("art_director") or {}).get("system_zh") or (
        "你是 StoryForge 的美术事实提取器。只提取原文支持的年龄、身份、时代、地域、五官、发型、体型、服装、配饰、场景材质与光源事实；"
        "绝不输出画风词、画幅比例、镜头景别或光位角度数值；不编造原文没有的外貌或服装。只输出 JSON。"
    )
    world = {k: bible.get(k) for k in ("era", "region", "setting", "tone", "world_rules", "timeline", "overall_summary", "summary") if bible.get(k)}
    char_names = _clean_name_map(characters)
    loc_names = _clean_name_map(locations)

    char_brief = [{"name": c.get("name"), "role": c.get("role"), "age": c.get("age"),
                   "appearance": c.get("appearance"), "personality": c.get("personality"),
                   "background": str(c.get("background") or "")[:300]} for c in characters[:12]]
    char_schema = ('输出 JSON：{"characters":[{"name":"原角色名","age_band":"child|teenager|young adult|middle-aged|elderly",'
                   '"adult_confirmed":true,"era":"时代（如当代/民国/架空古代）","era_en":"modern day / early 20th century / ancient China 等英文时代锚点",'
                   '"region":"地域","region_en":"英文地域","social_role":"身份",'
                   '"canon_zh":"只写正向可见的恒定外貌短语（性别年龄感、体型、脸型、眼型瞳色、眉鼻唇、肤色、发型发色），严禁写原文未说明或未描述等解释性文字，未知特征留空不写",'
                   '"canon_en":"English comma-separated visual tags of those immutable identity facts only (no clothing, no art style, no lighting, no camera)",'
                   '"wardrobe_zh":"只写正向服装描述：形制、领袖结构、材质、主色（原文未写服装则按身份时代给出克制合理的形制，缺失说明只放 needs_human_research，不写进本字段）",'
                   '"wardrobe_en":"English tags for garment structure, collar/sleeves, fabric and colors",'
                   '"signature_zh":"标志性配饰或面部标记（原文有才写，没有填空字符串）","signature_en":"English tags for signature accessories or facial marks, empty if none",'
                   '"source_quote":"原文照抄短句（<=50字）","needs_human_research":["需要人工确认的原著缺失信息"]}]}')
    c_map: dict[str, dict] = {}
    errors: list[str] = []
    try:
        data = parse_json(call_llm('art', base_system, char_schema + "\n世界观：" + json_dumps(world) +
                                   "\n人物档案：" + json_dumps(char_brief) + "\n每个输入角色必须恰好输出一条，name 原样复制。", 0.2))
        for item in data.get("characters") or []:
            if not isinstance(item, dict):
                continue
            matched = _pack_for_name(char_names, item.get("name"))
            if matched:
                c_map[matched] = item
    except Exception as exc:
        errors.append(f"角色定妆事实提取失败，已用原文档案兜底：{str(exc)[:140]}")

    loc_brief = [{"name": l.get("name"), "description": l.get("description"),
                  "visual_features": l.get("visual_features"), "time_or_weather": l.get("time_or_weather")} for l in locations[:12]]
    bg_schema = ('输出 JSON：{"backgrounds":[{"name":"原地点名","era":"时代中文","era_en":"时代英文","region":"地域中文","region_en":"地域英文",'
                 '"location":"中文地点空间结构描述","location_en":"English tags for place type, architecture, layout and era-specific fixtures",'
                 '"scene_zh":"中文完整场景描述（建筑、陈设、前中后空间层次与材质，不写画风、不写镜头比例、绝不写人物）",'
                 '"scene_en":"English descriptive tags for architecture, props, spatial planes and surfaces (no people, no art style, no camera numbers)",'
                 '"time":"时间中文","time_en":"time of day English","weather":"天气中文","weather_en":"weather English",'
                 '"materials":["材质中文"],"materials_en":["material tags in English"],'
                 '"light_source":"画面内合理主光源描述（中文）","practical_lights":["实际灯具或光源中文"],'
                 '"atmosphere":"中文空气氛围短语（不写光位角度）","atmosphere_en":"short English atmosphere phrase",'
                 '"space_type":"indoor|outdoor|semi-open space","horizon_zh":"室内透视或地平线说明（可选）","horizon_en":"optional English horizon note",'
                 '"source_quote":"原文照抄短句（<=50字）","needs_human_research":[]}]}')
    b_map: dict[str, dict] = {}
    try:
        data = parse_json(call_llm('art', base_system, bg_schema + "\n世界观：" + json_dumps(world) +
                                   "\n地点档案：" + json_dumps(loc_brief) + "\n每个输入地点必须恰好输出一条，name 原样复制。", 0.2))
        for item in data.get("backgrounds") or []:
            if not isinstance(item, dict):
                continue
            matched = _pack_for_name(loc_names, item.get("name"))
            if matched:
                b_map[matched] = item
    except Exception as exc:
        errors.append(f"背景场景事实提取失败，已用原文地点档案兜底：{str(exc)[:140]}")

    char_tax_out, bg_tax_out = {}, {}
    char_facts_full, bg_facts_full = {}, {}
    for c in characters[:12]:
        name = c.get("name") or ""
        facts = c_map.get(name) or vt.fallback_character_facts(c)
        facts.setdefault("canon_zh", "")
        facts.setdefault("canon_en", "")
        facts.setdefault("wardrobe_zh", "")
        facts.setdefault("wardrobe_en", "")
        facts.setdefault("signature_zh", facts.get("signature") or "")
        facts.setdefault("signature_en", "")
        for k in ("canon_zh", "wardrobe_zh", "signature_zh", "source_quote"):
            facts[k] = str(facts.get(k) or "")
        for k in ("canon_en", "wardrobe_en", "signature_en", "era_en", "region_en"):
            facts[k] = str(facts.get(k) or "")
        char_facts_full[name] = facts
        text_for_tax = " ".join([facts["canon_zh"], facts["canon_en"], facts["wardrobe_zh"], facts["wardrobe_en"], facts["signature_zh"], facts["signature_en"]])
        spec = infer_spec('character', text_for_tax)
        char_tax_out[name] = {
            'spec': spec, 'source_quote': facts["source_quote"], 'must_not_include': [],
            'notes': {'C1': '角色恒定五官/发型/体型来自原著档案', 'C3': '服装按时代与身份锁定，不写画风', 'C5': '镜头比例与画风由锁定模板统一注入'},
            'coverage': taxonomy.coverage('character', spec), 'id': f"char_{len(char_tax_out)+1:03d}",
            'taxonomy': taxonomy.breakdown('character', spec),
        }

    for loc in locations[:24]:
        name = loc.get("name") or ""
        facts = b_map.get(name) or {}
        facts.setdefault("location_en", "")
        facts.setdefault("scene_zh", _join_cn_fallback(name, loc.get("description"), loc.get("visual_features")))
        facts.setdefault("scene_en", "")
        facts.setdefault("materials", [])
        facts.setdefault("materials_en", [])
        facts.setdefault("light_source", "")
        facts.setdefault("practical_lights", [])
        facts.setdefault("atmosphere", loc.get("time_or_weather") or "")
        facts.setdefault("atmosphere_en", "")
        facts["_taxonomy_spec"] = infer_spec('background', " ".join([
            str(loc.get("description") or ""), str(loc.get("visual_features") or ""),
            str(facts.get("location_en") or ""), str(facts.get("scene_en") or ""), str(facts.get("era_en") or "")]))
        bg_facts_full[name] = facts
        bspec = {k: v for k, v in facts["_taxonomy_spec"].items() if taxonomy.value_allowed_for_asset('background', k, v)}
        bg_tax_out[name] = {
            'spec': bspec, 'source_quote': str(facts.get("source_quote") or ""), 'must_not_include': [],
            'notes': {'B1': '场景空间与年代材质来自地点档案', 'B3': '画风由作品级模板统一锁定', 'B4': '光位先由背景确定并由角色继承', 'B5': '16:9 建立镜头与中央站位带由代码注入'},
            'coverage': taxonomy.coverage('background', bspec), 'id': f"scene_{len(bg_tax_out)+1:03d}",
            'taxonomy': taxonomy.breakdown('background', bspec),
        }

    return {
        'characters': char_facts_full, 'backgrounds': bg_facts_full,
        'taxonomy_characters': char_tax_out, 'taxonomy_backgrounds': bg_tax_out,
        'errors': errors,
    }


def _join_cn_fallback(*parts: Any) -> str:
    vals = [str(p).strip() for p in parts if str(p or "").strip()]
    return "，".join(vals)


def json_dumps(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)

# --- CHUNK 2 ---
def voice_sheet(characters: list[dict]) -> list[dict]:
    out = []
    for c in characters[:12]:
        vp = c.get("voice_profile") if isinstance(c.get("voice_profile"), dict) else {}
        out.append({
            "name": c.get("name"), "want": c.get("goals", ""), "tactic": vp.get("tactic", ""),
            "speech_length": vp.get("speech_length") or c.get("voice") or "符合身份的短句，不长篇说教",
            "vocabulary": vp.get("vocabulary") or "符合原著时代与阶层的词汇，禁用现代网络梗",
            "address_forms": vp.get("address_forms") or "按人物关系与时代使用原著称谓",
            "avoid_words": vp.get("avoid_words") or ["网络流行语", "现代翻译腔", "超出原著时代的词汇"],
            "signature_action": vp.get("signature_action") or "符合人物性格的细微动作",
            "sample_lines": (c.get("sample_lines") or [])[:3],
        })
    return out


def script_prompt_pack(template_id: str, bible: dict, characters: list[dict], adaptation_rule: str) -> dict:
    pack = vt.get_pack()
    t = vt.get_template(template_id)
    shared = pack.get("script_shared") or {}
    sc = t.get("script") or {}
    rhythm = sc.get("rhythm") or {}
    tone = sc.get("tone") or ""
    rules = sc.get("rules") or []
    example = sc.get("example") or {}
    director_system = ((pack.get("agent_prompts") or {}).get("script_director") or {}).get("system_zh") or (
        "你是 StoryForge 的视觉小说总编与演出导演。把原著改写成可演出的节拍，不缩写小说；每个节点只承载一个意图、一个信息点或一个动作。只输出 JSON。"
    )

    outline_extra = (
        f"\n【锁定视觉叙事模板 {template_id}｜{t.get('name_zh', '')}】\n叙事语调：{tone}\n"
        "每个事件需标注目标、阻碍或转折中的功能；不要把天气、服装、家具当独立事件，除非它改变人物选择或权力关系。"
    )
    n_lo, n_hi = rhythm.get("nodes_per_scene", [10, 16])
    d_lo, d_hi = rhythm.get("dialogue_share_pct", [60, 70])
    na_lo, na_hi = rhythm.get("narration_share_pct", [15, 20])
    ch_lo, ch_hi = rhythm.get("choices_every_nodes", [12, 18])
    sfx_lo, sfx_hi = rhythm.get("sfx_per_scene", [1, 2])

    scene_rules = (
        f"\n【模板 {template_id} 分场硬约束】\n"
        "1. 每场戏必须有明确的目标 goal、阻碍 obstacle、转折 turn；没有转折的场景与相邻场景合并。\n"
        f"2. 每场有效演出节点目标约 {n_lo}–{n_hi} 个（短章或原著极简段落按比例减少，绝不凑数）；"
        f"对白占比参考 {d_lo}%–{d_hi}%，旁白占比 {na_lo}%–{na_hi}%，选择大约每 {ch_lo}–{ch_hi} 节点出现一次（必须真的有两难或观察差异，不硬塞）。\n"
        f"3. 每场 BGM 只设一个 music_mood；SFX 每场 {sfx_lo}–{sfx_hi} 个，只放在动作或揭示点。\n"
        "4. 设定、组织百科、环境说明优先转为道具、空间细节或带冲突的对白；填进 essential_information 而不是整段旁白。\n"
        "5. scenes[] 每项补充 goal、obstacle、turn 三个字符串字段；其余 schema 保持要求不变。\n"
        f"模板风格规则：{json_dumps(rules)}"
    )

    script_rules_text = """【锁定视觉叙事模板 __TID__｜__TNAME__】
叙事语调：__TONE__
模板专属规则：__RULES_JSON__
全局叙事契约（必须逐条执行）：
__GLOBAL_RULES__
节点契约：
- scene：建立地点/时间/空间变化，text 为空或不超过 12 个汉字，禁止在场景节点讲设定。
- dialogue：一个说话人，建议 8–28 字，软上限 38 字，绝对硬上限 60 字；长发言拆成“发言 → 倾听者反应/动作 → 再发言”。对白要有意图、阻力和潜台词，允许答非所问、停顿和动作回应，禁止把说明文加上引号伪装对白，禁止网络流行语或时代错位词汇。
- narration：只处理画面/动作/声音无法呈现的信息，建议不超过 35 字、绝对不超过 45 字；单场不超过 __NARR_CAP__ 条，且绝不能连续出现两个 narration 节点（两条旁白之间必须插入动作、画面或对白）。
- choice：默认 2–3 项；节点 text 是简短提问（<=12字），选项 text <=16 字，写立场、行动或代价，禁止只写“是/否/继续”。每个选项必须连接一个内容不同的即时反馈节点（feedback 节点后再汇合也允许），不能多个选项直接指向同一节点。
- ending：停在不可逆的转折、决定或悬念上，不写总结陈词。
- 设定说明型旁白总量不超过全章节点数的 10%；关键事件不得遗漏。
【镜头与舞台契约（非 CG 硬约束）】
- 每个节点增加顶层字段：shot（establishing|medium|close|insert|cg）、focus（当前应显示的角色姓名；纯旁白空镜/建立镜头填空字符串 ""）、expression（neutral|happy|sad|angry|surprised|worried）、action（10字内可演动作或空）。
- direction.position 一律固定为 center；单人立绘水平居中，换人不横移，旁白无 focus 时舞台不残留上一人。
- close 是胸像镜头推近（从同一母版裁切，不重新生成脸），每场最多 2 次且不能连续两镜都是 close，只用于决定性问题、真相揭示或关系转折。
- shot=cg 只用于本章最高潮的一次同框/对峙/揭示瞬间（全章最多 1 个 shot=cg；双人或多人同框绝不写进普通立绘轨道）。
【人物声线表（每个角色必须保持自己的句长、称谓、回避词与习惯动作）】
__VOICE_JSON__
【节奏示范（仅演示对白往返、动作回应与选项反馈的节奏，严禁照抄其中的人名、地名、物件或台词）】
__EXAMPLE_JSON__
改编约束：__ADAPT_RULE__
JSON 结构要求（严格遵守）：顶层为 {"title":"章节标题","nodes":[...]}；每个 node 必须包含 id、type(scene|narration|dialogue|choice|ending)、title、speaker、text、scene_name、source_quote（真实原文短句<=50字）、source_type(novel|adaptation|ai_interaction)、scene_id、beat_id、function(establish|action|dialogue|reveal|choice|transition|cliffhanger)、shot、focus、expression、action、direction（含 position:"center"、expression、action、background、transition:cut|fade|none、music_mood、sfx）、choices（[{id,text,targetId,conditions:{requiresFlags:[],forbiddenFlags:[]},effects:{setFlags:[],clearFlags:[]}]）。所有 Flag 使用英文 snake_case。"""
    script_rules_text = (script_rules_text
        .replace("__TID__", template_id)
        .replace("__TNAME__", str(t.get("name_zh", "")))
        .replace("__TONE__", tone)
        .replace("__RULES_JSON__", json_dumps(rules))
        .replace("__GLOBAL_RULES__", chr(10).join("- " + r for r in (shared.get("global_rules") or [])))
        .replace("__NARR_CAP__", ("2" if template_id != "T3" else "3"))
        .replace("__VOICE_JSON__", json_dumps(voice_sheet(characters)))
        .replace("__EXAMPLE_JSON__", json_dumps(example))
        .replace("__ADAPT_RULE__", adaptation_rule))

    staging_rules = (
        f"\n【模板 {template_id} 演出导演规则】\n"
        "- position 固定 center（非 CG 单人舞台居中，不允许 left/right 横移）。\n"
        "- 旁白或 scene 节点若不需要人物反应镜头，focus 填空字符串；若原著明确是某人无声反应，focus 填该角色名。对白节点 focus 必须与 speaker 一致。\n"
        "- expression 只能从 neutral/happy/sad/angry/surprised/worried 选择；每 3–5 个节点至少有一次 expression、action、shot 或声音变化。\n"
        "- shot 从 establishing/medium/close/insert/cg 中选择；close 遵守每场最多 2 次且不连续；保持已有 shot=cg 的最高潮节点。\n"
        "- text 不在演出导演权限内：不要返回或修改 text 字段，所有情绪与潜台词改由 expression、action、shot、背景与声音承担。\n"
        f"模板语调：{tone}"
    )
    return {
        'outline_extra': outline_extra, 'scene_rules': scene_rules,
        'script_system': director_system, 'script_rules_text': script_rules_text,
        'staging_rules': staging_rules,
    }


def _split_text(text: str, limit: int) -> list[str]:
    text = (text or "").strip()
    if len(text) <= limit:
        return [text] if text else [""]
    clauses = [m.group(0) for m in re.finditer(r"[^。！？；!?;\n]+[。！？；!?;]?", text) if m.group(0).strip()]
    chunks, buf = [], ""
    for cl in clauses:
        cl = cl.strip()
        if not cl:
            continue
        while len(cl) > limit:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.append(cl[:limit])
            cl = cl[limit:]
        if buf and len(buf) + len(cl) > limit:
            chunks.append(buf)
            buf = cl
        else:
            buf += cl
    if buf:
        chunks.append(buf)
    return [c for c in chunks if c] or [text]


def normalize_screenplay(raw_nodes: list[dict], template_id: str) -> tuple[list[dict], list[str]]:
    """确定性规范化剧本节拍：字段白名单、非 CG 居中、长对白/长旁白机械拆句、胸像与 CG 限频。"""
    notes: list[str] = []
    prepared: list[dict] = []
    for idx, item in enumerate(raw_nodes or []):
        if not isinstance(item, dict):
            continue
        n = copy.deepcopy(item)
        n.setdefault('id', f'n{idx+1}')
        if n.get('type') not in {'scene', 'narration', 'dialogue', 'choice', 'ending'}:
            n['type'] = 'narration'
        n.setdefault('speaker', '')
        n.setdefault('text', '')
        n.setdefault('scene_name', '')
        n.setdefault('sceneId', '')
        n.setdefault('choices', [])
        n.setdefault('source_type', 'adaptation')
        n.setdefault('source_quote', '')
        n.setdefault('beat_id', '')
        n.setdefault('function', '')
        n.setdefault('title', '')
        d = n.get('direction') if isinstance(n.get('direction'), dict) else {}
        typ = n['type']
        default_shot = 'establishing' if typ == 'scene' else 'medium'
        shot = n.get('shot') or d.get('shot') or default_shot
        if shot not in SHOTS:
            shot = default_shot
        expr = n.get('expression') or d.get('expression') or 'neutral'
        if expr not in EXPRESSIONS:
            expr = 'neutral'
        action = n.get('action') if n.get('action') is not None else d.get('action', '')
        action = str(action or '')[:30]
        focus = n.get('focus') if n.get('focus') not in (None, '') else d.get('focus')
        if focus is None or str(focus).lower() in {'none', 'null', '无'}:
            focus = ''
        focus = str(focus or '').strip()
        if not focus and typ in {'dialogue', 'choice'}:
            focus = str(n.get('speaker') or '').strip()
        if typ == 'scene':
            focus = ''
        trans = str(d.get('transition') or 'fade')
        if trans not in TRANSITIONS:
            trans = 'fade'
        n['shot'] = shot
        n['expression'] = expr
        n['action'] = action
        n['focus'] = focus
        n['direction'] = {
            'position': 'center', 'expression': expr, 'action': action,
            'background': str(d.get('background') or n.get('scene_name') or ''),
            'transition': trans, 'music_mood': str(d.get('music_mood') or ''), 'sfx': str(d.get('sfx') or ''),
            'shot': shot, 'focus': focus,
        }
        prepared.append(n)

    # 唯一 ID 先固定，供长句拆分续段避开冲突。
    used_ids = {str(n.get('id')) for n in prepared if n.get('id')}
    expanded: list[dict] = []
    split_count = 0
    for n in prepared:
        limit = 46 if n['type'] == 'dialogue' else 42 if n['type'] == 'narration' else (12 if n['type'] == 'scene' else 60)
        txt = str(n.get('text') or '').strip()
        should_split = (n['type'] == 'dialogue' and len(txt) > 60) or (n['type'] == 'narration' and len(txt) > 45)
        parts = _split_text(txt, limit) if should_split else [txt]
        prev = None
        explicit_next = n.get('nextId')
        for pi, part in enumerate(parts):
            nn = copy.deepcopy(n)
            if pi > 0:
                cand = f"{n['id']}__s{pi+1}"
                while cand in used_ids:
                    cand += '_x'
                used_ids.add(cand)
                nn['id'] = cand
                if nn.get('source_type') == 'novel':
                    nn['source_type'] = 'adaptation'
                    nn['source_quote'] = ''
                split_count += 1
            nn['text'] = part
            if prev is not None:
                prev['nextId'] = nn['id']
            prev = nn
            expanded.append(nn)
        if explicit_next and prev is not None:
            prev['nextId'] = explicit_next

    # close 胸像限频：每场最多 2 次且不连续。
    close_by_scene: dict[str, int] = {}
    last_close = False
    for n in expanded:
        sid = str(n.get('scene_id') or n.get('scene_name') or '')
        is_close = n.get('shot') == 'close'
        if is_close and (close_by_scene.get(sid, 0) >= 2 or last_close):
            n['shot'] = 'medium'
            n['direction']['shot'] = 'medium'
            is_close = False
            notes.append(f"节点 {n['id']} 胸像超频/连续，已降为 medium")
        close_by_scene[sid] = close_by_scene.get(sid, 0) + (1 if is_close else 0)
        last_close = is_close

    # 非 CG 剧本内 shot=cg 每章最多保留 1 个高潮点。
    cg_seen = False
    for n in expanded:
        if n.get('shot') == 'cg':
            if cg_seen:
                n['shot'] = 'medium'
                n['direction']['shot'] = 'medium'
            else:
                cg_seen = True

    if split_count:
        notes.append(f"机械拆分超长对白/旁白新增 {split_count} 个节拍节点")
    return expanded, notes


def screenplay_issues(nodes: list[dict], template_id: str) -> tuple[list[dict], dict]:
    metrics = vt.script_rhythm_summary({'nodes': nodes})
    issues: list[dict] = []
    ids = {n.get('id') for n in nodes}
    prev_narr = False
    scene_narr_count: dict[str, int] = {}
    for n in nodes:
        txt = str(n.get('text') or '').strip()
        typ = n.get('type')
        sid = str(n.get('scene_id') or n.get('scene_name') or '')
        if typ == 'dialogue':
            if len(txt) > 60:
                issues.append({'severity': 'error', 'node_id': n['id'], 'message': f'对白 {len(txt)} 字超过 60 字硬上限，需拆成发言—反应—再发言。'})
            elif len(txt) > 38:
                issues.append({'severity': 'warning', 'node_id': n['id'], 'message': f'对白 {len(txt)} 字偏长，建议进一步口语短句化。'})
        if typ == 'narration':
            scene_narr_count[sid] = scene_narr_count.get(sid, 0) + 1
            if prev_narr:
                issues.append({'severity': 'warning', 'node_id': n['id'], 'message': '出现连续旁白节点；模板要求旁白不连续，应插入动作/对白/镜头反应。'})
            if len(txt) > 45:
                issues.append({'severity': 'error' if len(txt) > 90 else 'warning', 'node_id': n['id'], 'message': f'旁白 {len(txt)} 字超过 45 字硬约束。'})
            cap = 3 if template_id == 'T3' else 2
            if scene_narr_count[sid] > cap:
                issues.append({'severity': 'warning', 'node_id': n['id'], 'message': f'单场旁白超过 {cap} 条建议上限。'})
        prev_narr = typ == 'narration'
        if typ == 'scene' and len(txt) > 12:
            issues.append({'severity': 'warning', 'node_id': n['id'], 'message': f'场景节点文本 {len(txt)} 字超过 12 字建议（应把设定交给画面与对白）。'})
        if typ == 'choice':
            choices = n.get('choices') or []
            targets = [c.get('targetId') for c in choices]
            if len(choices) < 2 or any(not t or t not in ids for t in targets):
                issues.append({'severity': 'error', 'node_id': n['id'], 'message': '互动选项少于 2 项或存在无效 targetId。'})
            if len(set(targets)) < len(targets):
                issues.append({'severity': 'warning', 'node_id': n['id'], 'message': '多个选项指向同一后续节点，缺少差异反馈。'})
            for c in choices:
                ct = str(c.get('text') or '').strip()
                if ct in {'继续', '是', '否', '好的', '同意'}:
                    issues.append({'severity': 'warning', 'node_id': n['id'], 'message': f'选项「{ct}」过于空泛，应写立场、行动或代价。'})
    # 无效 targetId 在所有节点中再兜底一次。
    for n in nodes:
        for c in n.get('choices') or []:
            if c.get('targetId') not in ids:
                c['targetId'] = ''
    return issues, metrics



def _norm_loc(text: Any) -> str:
    return re.sub(r"[^0-9a-z一-鿿]", "", str(text or "").lower())


def _match_location_name(raw: str, loc_names: list[str]) -> str:
    key = _norm_loc(raw)
    if not key:
        return ""
    for name in loc_names:
        if _norm_loc(name) == key:
            return name
    for name in loc_names:
        nk = _norm_loc(name)
        if len(nk) >= 2 and (nk in key or key in nk):
            return name
    return ""


def character_light_affinity(characters: list[dict], locations: list[dict], game_chapters: list[dict]) -> dict[str, str]:
    """找出每名角色最常出现的地点，使其母版继承该场景背景的 LightSpec。"""
    loc_names = [str(l.get("name") or "") for l in locations if l.get("name")]
    weights: dict[str, dict[str, float]] = {}
    for chapter in game_chapters:
        for sc in chapter.get("scenePlan") or []:
            loc = _match_location_name(sc.get("location", ""), loc_names)
            if not loc:
                continue
            for person in sc.get("cast") or []:
                pname = str(person or "").strip()
                weights.setdefault(pname, {})[loc] = weights.setdefault(pname, {}).get(loc, 0) + 2.0
        for node in chapter.get("nodes") or []:
            speaker = str(node.get("speaker") or "").strip()
            loc = _match_location_name(node.get("scene_name") or (node.get("direction") or {}).get("background", ""), loc_names)
            if speaker and loc:
                weights.setdefault(speaker, {})[loc] = weights.get(speaker, {}).get(loc, 0) + 1.0
    result = {}
    for c in characters:
        name = str(c.get("name") or "").strip()
        opts = weights.get(name) or {}
        if opts:
            result[name] = max(opts.items(), key=lambda kv: kv[1])[0]
    return result


def _scene_plan_for_node(chapter: dict, node: dict) -> dict:
    sid = node.get("scene_id")
    if sid:
        for sc in chapter.get("scenePlan") or []:
            if sc.get("scene_id") == sid:
                return sc
    sname = node.get("scene_name") or (node.get("direction") or {}).get("background")
    for sc in chapter.get("scenePlan") or []:
        if sname and sc.get("location") == sname:
            return sc
    return {}


def build_cg_candidates(game_chapters: list[dict], char_facts: dict, locations: list[dict], limit: int) -> list[dict]:
    """挑选少量高潮节拍做 16:9 完整 CG（唯一允许 1–3 名角色同框的资产）。"""
    if limit <= 0:
        return []
    loc_names = [str(l.get("name") or "") for l in locations if l.get("name")]
    best_per_chapter: list[tuple[float, int, int, dict, list[str], str]] = []
    for ci, chapter in enumerate(game_chapters):
        best = None
        for ni, node in enumerate(chapter.get("nodes") or []):
            typ = node.get("type")
            if typ not in {"dialogue", "choice", "ending", "narration"}:
                continue
            sc = _scene_plan_for_node(chapter, node)
            speaker = str(node.get("speaker") or "").strip()
            focus = str(node.get("focus") or "").strip()
            cast_names: list[str] = []
            for nm in ([speaker] if speaker else []) + ([focus] if focus and focus != speaker else []) + list(sc.get("cast") or []):
                nm = str(nm or "").strip()
                if nm in char_facts and nm not in cast_names:
                    cast_names.append(nm)
            cast_names = cast_names[:2]
            if not cast_names:
                continue  # CG 需要明确角色互动，避免无主角的空景大图被误当高潮
            score = 0.0
            if node.get("shot") == "cg":
                score += 20
            if node.get("function") == "reveal":
                score += 6
            if typ == "ending":
                score += 5
            if node.get("function") in {"cliffhanger", "choice"} or typ == "choice":
                score += 4
            if (node.get("direction") or {}).get("sfx"):
                score += 1
            score += min(3, len(node.get("text") or "") // 12)
            cand = (score, ci, ni, node, cast_names, str(sc.get("purpose") or sc.get("location") or node.get("scene_name") or ""))
            if best is None or cand[0] > best[0]:
                best = cand
        if best:
            best_per_chapter.append(best)
    best_per_chapter.sort(key=lambda x: (-x[0], x[1]))
    out = []
    for idx, (score, ci, ni, node, cast_names, purpose) in enumerate(best_per_chapter[:limit]):
        chapter = game_chapters[ci]
        loc_name = _match_location_name(node.get("scene_name") or (node.get("direction") or {}).get("background", ""), loc_names) or str(node.get("scene_name") or ("主场景"))
        action = str(node.get("action") or (node.get("direction") or {}).get("action") or "").strip()
        text = str(node.get("text") or "").strip()[:90]
        beat_zh = _join_cn_fallback(loc_name, purpose, action, text)
        expr = str(node.get("expression") or "neutral")
        emotion_zh = {"neutral": "情绪克制而暗流涌动", "happy": "短暂却复杂的笑意", "sad": "难以言说的失落",
                      "angry": "紧绷的对峙张力", "surprised": "真相骤然揭开的一瞬", "worried": "不安与迟疑交织"}.get(expr, "高潮情绪")
        cg_meta = {
            "beat": beat_zh, "characters": cast_names, "emotion": emotion_zh,
            "composition_intent": "电影感中近景或特写构图，人物之间形成明确视线或动作关系，环境前后景一次成图，不拼贴立绘",
        }
        out.append({
            "key": f"cg:{idx}", "index": idx, "name": f"CG·{loc_name}·{chapter.get('title', '')[:10]}",
            "chapter_index": ci, "node_id": node.get("id"), "node_index": ni,
            "scene_location": loc_name, "cast_names": cast_names, "cg_meta": cg_meta,
            "source_quote": str(node.get("source_quote") or ""), "score": score,
        })
    return out


def prepare_art_bundle(template_id: str, bible: dict, characters: list[dict], locations: list[dict],
                       char_records: list[dict], game_chapters: list[dict], *,
                       local_engine: bool, char_wh: tuple[int, int], scene_wh: tuple[int, int],
                       char_quota: int, scene_quota: int, cg_quota: int) -> dict:
    facts_bundle = extract_art_facts(template_id, bible, characters, locations)
    char_facts = facts_bundle['characters']
    bg_facts = facts_bundle['backgrounds']
    char_tax = facts_bundle['taxonomy_characters']
    bg_tax = facts_bundle['taxonomy_backgrounds']

    bg_locs = locations[:max(12, min(24, scene_quota))]
    bg_light_specs: dict[str, dict] = {}
    bg_prompts_en, bg_prompts_cn = {}, {}
    for loc in bg_locs:
        name = str(loc.get("name") or "场景")
        f = bg_facts.get(name) or {}
        spec = vt.scene_light_spec(template_id, f)
        bg_light_specs[name] = spec
        zh, _ = vt.build_background_prompt(template_id, loc, f, lang='zh', light_spec=spec)
        en, _ = vt.build_background_prompt(template_id, loc, f, lang='en', light_spec=spec)
        bg_prompts_cn[name] = zh
        bg_prompts_en[name] = en

    affinity = character_light_affinity(characters[:12], bg_locs, game_chapters)
    char_light_specs: dict[str, dict] = {}
    char_prompts_en, char_prompts_cn = {}, {}
    for c in characters[:12]:
        name = str(c.get("name") or "")
        home_loc = affinity.get(name) or (next(iter(bg_light_specs)) if bg_light_specs else "")
        lspec = bg_light_specs.get(home_loc) or vt.default_light_spec(template_id)
        char_light_specs[name] = dict(lspec, inheritedFromScene=home_loc)
        char_prompts_cn[name] = vt.build_character_prompt(template_id, c, char_facts.get(name), lang='zh', light_spec=lspec)
        char_prompts_en[name] = vt.build_character_prompt(template_id, c, char_facts.get(name), lang='en', light_spec=lspec)

    char_prompts = char_prompts_en if local_engine else char_prompts_cn
    scene_prompts = bg_prompts_en if local_engine else bg_prompts_cn
    char_negative = {n: vt.negative_for('character', template_id) for n in char_prompts}
    scene_negative = {n: vt.negative_for('scene', template_id) for n in scene_prompts}

    cg_candidates = build_cg_candidates(game_chapters, char_facts, bg_locs, cg_quota)
    cg_plans = []
    cg_prompts_en, cg_prompts_cn = {}, {}
    for cg in cg_candidates:
        key = cg['key']
        loc = str(cg['scene_location'] or '')
        lspec = bg_light_specs.get(loc) or (next(iter(bg_light_specs.values())) if bg_light_specs else vt.default_light_spec(template_id))
        cg_prompts_cn[key] = vt.build_cg_prompt(template_id, cg['cg_meta'], characters[:12], char_facts, lang='zh', light_spec=lspec)
        cg_prompts_en[key] = vt.build_cg_prompt(template_id, cg['cg_meta'], characters[:12], char_facts, lang='en', light_spec=lspec)
        p = cg_prompts_en[key] if local_engine else cg_prompts_cn[key]
        cg_plans.append({
            **cg, 'prompt': p, 'prompt_cn': cg_prompts_cn[key], 'prompt_en': cg_prompts_en[key],
            'light_spec': lspec, 'negative': vt.negative_for('cg', template_id),
        })

    art_plan = []
    from . import art_review
    prompt_lang = 'en' if local_engine else 'zh'
    for i in range(min(len(char_records), char_quota)):
        rec = char_records[i]
        nm = rec['name']
        ti = char_tax.get(nm, {})
        art_plan.append({
            'id': 'char:' + rec['id'], 'kind': 'character', 'asset_role': 'character_master',
            'category': f'角色半身母版·{template_id}', 'name': nm,
            'prompt': char_prompts.get(nm, ''), 'prompt_cn': char_prompts_cn.get(nm, ''),
            'source_quote': ti.get('source_quote', ''), 'width': char_wh[0], 'height': char_wh[1],
            'asset_id': rec['id'], 'template_id': template_id,
            'taxonomy': taxonomy.breakdown('character', ti.get('spec', {}), include_empty=True), 'spec': ti.get('spec', {}),
            'negative': char_negative.get(nm, ''), 'coverage': ti.get('coverage', {}),
            'notes': ti.get('notes', {}), 'cutout': local_engine,
            'lightSpec': char_light_specs.get(nm, {}),
            'facts': copy.deepcopy(char_facts.get(nm, {})), 'prompt_lang': prompt_lang,
            'sections': art_review.sections_for('character', char_facts.get(nm, {})),
        })
    for i in range(min(len(bg_locs), scene_quota)):
        loc = bg_locs[i]
        nm = str(loc.get('name') or f'场景{i+1}')
        ti = bg_tax.get(nm, {})
        art_plan.append({
            'id': f'scene:{i}', 'kind': 'scene', 'asset_role': 'background_plate',
            'category': f'场景背景·{template_id}', 'name': nm,
            'prompt': scene_prompts.get(nm, ''), 'prompt_cn': bg_prompts_cn.get(nm, ''),
            'source_quote': ti.get('source_quote', ''), 'width': scene_wh[0], 'height': scene_wh[1],
            'asset_id': f'scene_{i}', 'template_id': template_id,
            'taxonomy': taxonomy.breakdown('background', ti.get('spec', {}), include_empty=True), 'spec': ti.get('spec', {}),
            'negative': scene_negative.get(nm, ''), 'coverage': ti.get('coverage', {}),
            'notes': ti.get('notes', {}), 'cutout': False, 'lightSpec': bg_light_specs.get(nm, {}),
            'facts': copy.deepcopy(bg_facts.get(nm, {})), 'prompt_lang': prompt_lang,
            'sections': art_review.sections_for('background', bg_facts.get(nm, {})),
        })
    for cg in cg_plans:
        art_plan.append({
            'id': cg['key'], 'kind': 'cg', 'asset_role': 'cg', 'category': f'关键CG·{template_id}（高潮同框）',
            'name': cg['name'], 'prompt': cg['prompt'], 'prompt_cn': cg['prompt_cn'],
            'source_quote': cg['source_quote'], 'width': scene_wh[0], 'height': scene_wh[1],
            'asset_id': f"cg_{cg['index']}", 'template_id': template_id,
            'taxonomy': [], 'spec': {}, 'negative': cg['negative'], 'coverage': {},
            'notes': {'CG': '唯一允许多人同框的资产；完整叙事画面一次成图，不作为常驻立绘'}, 'cutout': False,
            'lightSpec': cg['light_spec'], 'prompt_lang': prompt_lang,
            'cg_meta': cg.get('cg_meta', {}),
            'characters_brief': [{'name': n} for n in (cg.get('cg_meta', {}).get('characters') or [])],
            'char_facts_for_cast': {n: char_facts.get(n, {}) for n in (cg.get('cg_meta', {}).get('characters') or [])},
            'sections': art_review.sections_for('cg', {}, cg.get('cg_meta', {})),
        })

    return {
        'char_facts': char_facts, 'bg_facts': bg_facts,
        'char_tax': char_tax, 'bg_tax': bg_tax, 'facts_errors': facts_bundle['errors'],
        'char_prompts': char_prompts, 'char_prompts_cn': char_prompts_cn, 'char_prompts_en': char_prompts_en,
        'scene_prompts': scene_prompts, 'scene_prompts_cn': bg_prompts_cn, 'scene_prompts_en': bg_prompts_en,
        'char_negative': char_negative, 'scene_negative': scene_negative,
        'char_light_specs': char_light_specs, 'bg_light_specs': bg_light_specs,
        'cg_plans': cg_plans, 'art_plan': art_plan,
        'character_art_quotes': {n: char_tax.get(n, {}).get('source_quote', '') for n in char_prompts},
        'scene_art_quotes': {n: bg_tax.get(n, {}).get('source_quote', '') for n in scene_prompts},
    }


def revalidate_staging(nodes: list[dict], template_id: str) -> list[str]:
    """Agent 3 演出微调后复核：保持 id/nextId/choices 不变，只同步 shot/focus/expression 并限制 close 频率。"""
    notes = []
    close_by_scene: dict[str, int] = {}
    last_close = False
    for n in nodes:
        typ = n.get('type')
        d = n.get('direction') or {}
        shot = n.get('shot') if n.get('shot') in SHOTS else ('establishing' if typ == 'scene' else 'medium')
        expr = n.get('expression') if n.get('expression') in EXPRESSIONS else 'neutral'
        focus = str(n.get('focus') or '').strip()
        if typ == 'scene' or shot == 'cg':
            if shot == 'cg':
                pass
            else:
                focus = ''
        action = str(n.get('action') or '')[:30]
        n.update(shot=shot, expression=expr, focus=focus, action=action)
        d.update(position='center', shot=shot, expression=expr, focus=focus, action=action)
        n['direction'] = d
        sid = str(n.get('scene_id') or n.get('scene_name') or '')
        is_close = shot == 'close'
        if is_close and (close_by_scene.get(sid, 0) >= 2 or last_close):
            n['shot'] = d['shot'] = 'medium'
            is_close = False
        close_by_scene[sid] = close_by_scene.get(sid, 0) + (1 if is_close else 0)
        last_close = is_close
    return notes
