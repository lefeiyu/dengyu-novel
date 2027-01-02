"""角色母版改图变体：身份锁提示词、场景语义放置与节点绑定（纯函数可独立测试）。"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from . import visual_templates as vt

CANONICAL_EXPRESSIONS = ("neutral", "happy", "sad", "angry", "surprised", "worried")

PRESETS = [
    {"label": "愤怒正脸", "change_prompt": "表情变成极度愤怒的正脸：眉头下压紧锁、眼神锐利、牙关微咬；正脸直视前方，脸、发型、服装和构图不变",
     "placement_hint": "主角或该角色极度愤怒、与人激烈争吵或对质的时候", "emotion": "angry"},
    {"label": "开心微笑", "change_prompt": "换成自然开心的微笑正脸：眼角微弯、嘴角上扬；发型、脸型、服装与光影不变",
     "placement_hint": "该角色真心开心、放松微笑或关系缓和的时刻", "emotion": "happy"},
    {"label": "悲伤垂眼", "change_prompt": "换成悲伤压抑的表情：眼帘低垂、嘴角下抿、眼眶微红；正脸略低，其他全部不变",
     "placement_hint": "该角色悲伤、失落、受伤或沉默难过的场景", "emotion": "sad"},
    {"label": "侧面三分之二", "change_prompt": "头部与肩膀转向侧面三分之二角度（three-quarter side view），目光投向画面侧方；服装与发型不变，仍保持 2:3 半身立绘",
     "placement_hint": "该角色侧身倾听、回避视线或内心动摇的场景", "emotion": "neutral"},
    {"label": "仰视压迫感", "change_prompt": "镜头从略低处仰视角色（low angle），下巴微抬、目光居高临下；脸、发型与服装不变",
     "placement_hint": "该角色强势施压、占据上风或做出重要宣告的时刻", "emotion": "angry"},
    {"label": "俯视失落感", "change_prompt": "镜头从略高处俯视角色（high angle），肩膀微收、眼神向上看；脸、发型与服装不变",
     "placement_hint": "该角色示弱、无助、被压迫或脆弱失落的时刻", "emotion": "worried"},
]

EMOTION_WORDS = {
    "angry": ("愤怒", "生气", "大怒", "暴怒", "震怒", "恼火", "怒视", "气愤", "暴跳", "火大"),
    "happy": ("开心", "高兴", "微笑", "喜悦", "愉悦", "欢快", "笑容", "欣慰", "笑"),
    "sad": ("悲伤", "难过", "伤心", "失落", "低落", "哭泣", "含泪", "眼眶红", "流泪", "忧郁", "沮丧"),
    "surprised": ("惊讶", "吃惊", "震惊", "错愕", "意外", "惊愕"),
    "worried": ("担忧", "担心", "不安", "焦虑", "紧张", "害怕", "恐惧", "忐忑", "犹豫", "惊慌"),
}

KEYWORD_TAGS = [
    (("愤怒", "生气", "大怒", "暴怒", "恼火", "怒"), "angry facial expression, furrowed brows, sharp intense gaze, pressed lips"),
    (("开心", "高兴", "微笑", "笑", "喜悦", "愉悦"), "happy smile, soft eye smile, upturned mouth corners"),
    (("悲伤", "难过", "伤心", "失落", "哭", "含泪", "泪", "忧郁"), "sad expression, downcast eyes, slightly parted downturned lips"),
    (("惊讶", "吃惊", "震惊", "错愕"), "surprised expression, widened eyes, raised eyebrows"),
    (("担忧", "担心", "不安", "焦虑", "紧张", "害怕"), "worried expression, tense eyebrows, uneasy gaze"),
    (("正脸", "正面", "直视"), "front view, facing viewer, symmetrical face"),
    (("侧脸", "纯侧面"), "side profile view"),
    (("侧面", "侧视"), "three-quarter side view, head turned sideways"),
    (("三分之二", "半侧"), "three-quarter view"),
    (("仰视", "仰角", "抬头看"), "low angle view, camera looking up from below, chin slightly raised"),
    (("俯视", "俯角", "从上往下"), "high angle view, camera looking down from above"),
    (("抱臂", "抱胸", "双臂交叉"), "arms crossed"),
    (("叉腰",), "hands on hips"),
    (("低头", "垂眼", "低垂眼帘"), "head slightly bowed, lowered gaze"),
    (("回头", "回望"), "looking back over shoulder"),
    (("抬手", "举手"), "one hand raised"),
    (("托腮",), "hand on cheek"),
]

WARDROBE_HINT_RE = re.compile(r"(?:换|改成|改穿|穿上|披上).{0,8}(衣|服|装|袍|裙|衫|外套|制服|甲|斗篷|披风|风衣|汉服|和服|西装)|服装|衣装|服饰|夜行衣|湿衣")
ANGLE_OR_POSE_RE = re.compile(r"侧|角度|仰视|俯视|抱臂|叉腰|转身|回头|动作|姿势|换|衣|服|裙|袍|雨夜|湿发")

STOP_TOKENS = {
    "主角", "角色", "人物", "希望", "想要", "生成", "放置", "放在", "使用", "出现在", "时候", "的场景", "场景",
    "极度", "非常", "特别", "所有", "相关", "对应", "表情", "正脸", "这张", "那张", "进行", "下面", "里面",
}


def emotion_for(text: str) -> str:
    for emo, words in EMOTION_WORDS.items():
        if any(w in (text or "") for w in words):
            return emo
    return "neutral"


def deterministic_change_tags(text: str) -> str:
    text = text or ""
    tags: list[str] = []
    for keys, tag in KEYWORD_TAGS:
        if any(k in text for k in keys):
            for t in tag.split(", "):
                if t not in tags:
                    tags.append(t)
    # 创作者直接写英文 tag 时也保留
    for chunk in re.findall(r"[A-Za-z][A-Za-z0-9 -]{2,40}", text):
        c = chunk.strip().lower()
        if c and c not in tags:
            tags.append(c)
    return ", ".join(tags) or "subtle facial expression variation, expressive eyes"


def normalize_requests(raw_requests: list | None, max_per_character: int = 12, max_total: int = 60) -> tuple[list[dict], list[str]]:
    out: list[dict] = []
    errors: list[str] = []
    per_char: dict[str, int] = {}
    for i, item in enumerate(raw_requests or []):
        if not isinstance(item, dict) or item.get("enabled") is False:
            continue
        char = str(item.get("character_name") or item.get("character") or "").strip()
        change = str(item.get("change_prompt") or item.get("change") or "").strip()[:800]
        place = str(item.get("placement_hint") or item.get("placement") or "").strip()[:800]
        label = str(item.get("label") or item.get("name") or f"变体{len(out) + 1}").strip()[:40] or f"变体{len(out) + 1}"
        if not char and not change and not place:
            continue  # 完全空白行忽略
        if not char:
            errors.append(f"第 {i + 1} 个变体缺少角色名")
            continue
        if not change:
            errors.append(f"角色「{char}」的变体「{label}」未填写具体变化内容")
            continue
        if not place:
            errors.append(f"角色「{char}」的变体「{label}」未填写放置场景描述")
            continue
        per_char[char] = per_char.get(char, 0) + 1
        if per_char[char] > max_per_character or len(out) >= max_total:
            errors.append(f"角色「{char}」变体数量超过上限（单角色最多 {max_per_character}，总计最多 {max_total}）")
            break
        req_id = str(item.get("request_id") or item.get("id") or "").strip() or f"vreq_{i + 1:03d}"
        seed = hashlib.sha1(f"{req_id}|{char}|{label}|{i}".encode("utf-8")).hexdigest()[:8]
        out.append({
            "request_id": req_id, "expression_id": f"expr_{seed}", "character_name": char,
            "label": label, "change_prompt": change, "placement_hint": place,
        })
    return out, errors


def _outfit_change_requested(change: str) -> bool:
    return bool(WARDROBE_HINT_RE.search(change or ""))


def build_prompts(req: dict, char_facts: dict | None, template_id: str, provider_kind: str,
                  translated_change_en: str = "") -> tuple[str, str, float]:
    """返回 (zh_prompt, en_prompt, local_denoise)。"""
    cf = char_facts or {}
    label, change = req["label"], req["change_prompt"]
    wardrobe_changes = _outfit_change_requested(change)
    canon_zh = str(cf.get("canon_zh") or cf.get("appearance") or "").strip()
    wardrobe_zh = "" if wardrobe_changes else str(cf.get("wardrobe_zh") or "").strip()
    lock_lines = (
        "【身份与画风硬锁】必须仍是参考图里的同一个角色：脸型、五官比例、眼型瞳色、鼻唇特征、肤色、年龄感、发型、发色、发质与脸部标志完全沿用参考图，严禁换脸、改年龄或换人。"
        "画风、笔触、上色质感、色板与主光方向保持原模板一致。"
        + ("本张允许修改指定服饰；未要求改动的配饰与细节仍沿用母版。" if wardrobe_changes else
           f"服装、衣领袖口、材质颜色与全部配饰完全保持参考图不变（参考服装：{wardrobe_zh or '同母版'}）。")
        + "【构图与舞台对齐锁】保持与原母版相同的 2:3 单人半身立绘构图：头顶至胯部截断、人物占画面高度约 95%、居中、头顶留白约 5%，透明或纯净背景，方便同一角色立绘在舞台上直接切换。"
        "不要添加第二个人、场景背景、前景杂物、文字或水印。"
    )
    zh = (f"【母版参考图编辑 · {label}】你是基于已生成的角色立绘母版做局部/定向变体编辑，不是从零画一个新人。\n"
          + lock_lines + "\n【本次允许变化（只改这里明确写出的部分）】" + change
          + (f"\n【角色原有五官发型参考】{canon_zh}" if canon_zh else ""))

    en_change = translated_change_en.strip() if translated_change_en.strip() else deterministic_change_tags(change)
    canon_en = str(cf.get("canon_en") or "").strip()
    wardrobe_en = "" if wardrobe_changes else str(cf.get("wardrobe_en") or "").strip()
    anchor_en = (
        "master image edit variation of the exact same character from the reference image, identical face shape and facial features, "
        "identical eye shape and iris color, same hair color and hairstyle, same age appearance, "
        + ("edited outfit as specified, original character identity unchanged" if wardrobe_changes else "exact same outfit as reference image, original clothing and accessories unchanged")
        + ", matching original art style and palette, 2:3 upper body visual novel sprite, head to hip crop, transparent clean background, centered composition, aligned with master sprite"
    )
    en = ", ".join(x for x in (en_change, anchor_en, canon_en if not canon_en.lower() in en_change.lower() else "", wardrobe_en) if x and str(x).strip())
    # 对纯表情变化用更低 denoise 保脸；角度/动作/服饰变化给稍高 denoise。
    denoise = 0.48 if ANGLE_OR_POSE_RE.search(change) else 0.36
    return zh, en, denoise


def enrich_requests_llm(llm_call: Callable, parse_json: Callable, requests: list[dict]) -> dict[str, dict]:
    """一次批量调用把创作者自由描述翻成精确英文编辑 tag 并判定基础情绪；失败时静默走词典兜底。"""
    if not requests or llm_call is None:
        return {}
    brief = [{"request_id": r["request_id"], "change": r["change_prompt"], "label": r["label"]} for r in requests[:40]]
    prompt = (
        "把下面每条中文角色立绘变体要求转成用于 SD img2img 的正向英文编辑 tag（逗号分隔，只写本次要改的表情、视线、角度、动作或指定服饰，"
        "不要写画风、不要写背景、不要写 full body、不要写否定句），并给出最接近的基础表情枚举。"
        "输出 JSON：{\"items\":[{\"request_id\":\"\",\"change_en\":\"\",\"expression_enum\":\"neutral|happy|sad|angry|surprised|worried\"}]}\n"
        + json.dumps(brief, ensure_ascii=False)
    )
    try:
        data = parse_json(llm_call("art", "你是图像编辑提示词翻译器，只输出 JSON。", prompt, 0.1, stage_key="extract"), stage="变体提示词英译")
        out = {}
        for item in data.get("items") or []:
            if isinstance(item, dict) and item.get("request_id"):
                out[str(item["request_id"])] = {
                    "change_en": str(item.get("change_en") or "").strip(),
                    "expression_enum": item.get("expression_enum") if item.get("expression_enum") in CANONICAL_EXPRESSIONS else "",
                }
        return out
    except Exception:
        return {}

def _cn_num(text: str) -> int:
    text = str(text or "").strip()
    if text.isdigit():
        return int(text)
    digits = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        return (digits.get(left, 1) * 10) + (digits.get(right, 0) if right else 0)
    return digits.get(text, 0)


def _scene_lookup(chapter: dict) -> dict[str, dict]:
    out = {}
    for sc in chapter.get("scenePlan") or []:
        if sc.get("scene_id"):
            out[f"id:{sc['scene_id']}"] = sc
        if sc.get("location"):
            out[f"loc:{sc['location']}"] = sc
    return out


def _node_scene(chapter: dict, node: dict) -> dict:
    lookup = _scene_lookup(chapter)
    return (lookup.get(f"id:{node.get('scene_id')}") or
            lookup.get(f"loc:{node.get('scene_name')}") or {})


def _hint_scopes(placement_hint: str, chapters: list[dict]) -> tuple[set[int] | None, set[str]]:
    hint = placement_hint or ""
    ch_set = set()
    for m in re.finditer(r"第\s*([0-9零〇一二两三四五六七八九十]+)\s*章", hint):
        n = _cn_num(m.group(1))
        if 1 <= n <= len(chapters):
            ch_set.add(n - 1)
    scene_names = set()
    for ch in chapters:
        for sc in ch.get("scenePlan") or []:
            loc = str(sc.get("location") or "").strip()
            if len(loc) >= 2 and loc in hint:
                scene_names.add(loc)
    return (ch_set or None), scene_names


SCENE_SCOPE_WORDS = ("书房", "大殿", "朝堂", "码头", "客栈", "庭院", "花园", "卧室", "车站", "医院", "学校", "雨夜", "雪夜", "大厅", "房间", "街")


def _hint_scope_words(hint: str) -> list[str]:
    return [w for w in SCENE_SCOPE_WORDS if w in (hint or "")]


def _hint_keywords(hint: str) -> list[str]:
    cleaned = re.sub(r"主角|角色|人物|希望|想要|生成|放置|放在|使用|出现在|时候|的场景|场景|极度|非常|特别|所有|相关|对应|这张|那张", " ", hint or "")
    words = [w.strip() for w in re.split(r"[，。；、：！？,;!?\s/（）()【】\[\]]+", cleaned) if 2 <= len(w.strip()) <= 12]
    lexicon = ("拍桌", "争吵", "吵架", "对峙", "发火", "暴怒", "愤怒", "生气", "冷笑", "微笑", "开心", "哭", "流泪", "落泪",
               "拒绝", "告白", "表白", "亲吻", "拥抱", "推开", "审问", "审讯", "密谋", "密谈", "威胁", "质问", "揭示", "真相",
               "秘密", "坦白", "道歉", "原谅", "离别", "重逢", "婚礼", "葬礼", "登基", "上朝", "舞剑", "拔剑", "受伤", "中毒")
    for w in lexicon:
        if w in (hint or "") and w not in words:
            words.append(w)
    return list(dict.fromkeys(words))[:30]


def candidate_nodes_for_character(chapters: list[dict], char_name: str, placement_hint: str,
                                  limit: int = 120) -> tuple[list[dict], dict[str, tuple[int, int, dict]]]:
    ch_filter, loc_filter = _hint_scopes(placement_hint, chapters)
    keywords = _hint_keywords(placement_hint)
    scope_words = _hint_scope_words(placement_hint)
    rows: list[dict] = []
    index: dict[str, tuple[int, int, dict]] = {}
    for ci, ch in enumerate(chapters):
        if ch_filter is not None and ci not in ch_filter:
            continue
        for ni, node in enumerate(ch.get("nodes") or []):
            if node.get("shot") == "cg" or node.get("type") == "scene":
                continue
            sc = _node_scene(ch, node)
            cast = [str(x) for x in (sc.get("cast") or [])]
            scene_loc = str(sc.get("location") or node.get("scene_name") or "")
            if loc_filter and not any(loc in scene_loc or scene_loc in loc for loc in loc_filter):
                continue
            focus = str(node.get("focus") or "").strip() or (str(node.get("speaker") or "").strip() if node.get("type") in {"dialogue", "choice", "ending"} else "")
            is_focus = focus == char_name
            is_narr_cast_reaction = node.get("type") == "narration" and not focus and char_name in cast
            if not (is_focus or is_narr_cast_reaction):
                continue
            hay = " ".join([str(ch.get("title") or ""), scene_loc, str(sc.get("purpose") or sc.get("goal") or ""),
                             str(sc.get("turn") or ""), str(node.get("text") or ""), str(node.get("action") or ""),
                             str((node.get("direction") or {}).get("sfx") or "")])
            k_score = sum(3 for w in keywords if w in hay)
            scene_bonus = sum(3 for w in scope_words if w in scene_loc) + (4 if scene_loc and scene_loc in placement_hint else 0)
            key = f"{ci}:{node.get('id')}"
            index[key] = (ci, ni, node)
            rows.append({
                "node_key": key, "chapter_index": ci, "chapter_title": str(ch.get("title") or ""),
                "node_id": str(node.get("id")), "scene_name": scene_loc,
                "scene_goal": str(sc.get("goal") or sc.get("purpose") or "")[:70],
                "scene_turn": str(sc.get("turn") or "")[:70], "type": node.get("type"),
                "speaker": str(node.get("speaker") or ""), "focus": char_name if is_narr_cast_reaction else focus,
                "text": str(node.get("text") or "")[:70], "action": str(node.get("action") or "")[:40],
                "current_expression": str(node.get("expression") or "neutral"),
                "keyword_score": k_score, "scope_score": scene_bonus, "_score": k_score + scene_bonus, "_pos": (ci, ni),
            })
    rows.sort(key=lambda r: (-r["_score"], r["_pos"]))
    chosen = rows[:limit]
    chosen.sort(key=lambda r: r["_pos"])
    keep_keys = {r["node_key"] for r in chosen}
    return chosen, {k: v for k, v in index.items() if k in keep_keys}


def apply_auto_placement(llm_call: Callable, parse_json: Callable, game_chapters: list[dict],
                         variations: list[dict]) -> tuple[list[dict], list[str]]:
    """AI 语义判定放置位置 + 确定性候选范围/冲突保护；AI 不可用时走关键词兜底。"""
    notes: list[str] = []
    prepared = []
    for v in variations:
        cands, index = candidate_nodes_for_character(game_chapters, v["character_name"], v.get("placement_hint", ""))
        item = {**v, "_cands": cands, "_index": index, "_keys": set(index.keys())}
        prepared.append(item)

    model_decisions: dict[str, dict] = {}
    active = [p for p in prepared if p["_keys"]]
    for start in range(0, len(active), 6):
        chunk = active[start:start + 6]
        payload = [{"request_id": p["request_id"], "character_name": p["character_name"], "label": p["label"],
                    "change": p["change_prompt"], "placement_hint": p["placement_hint"],
                    "candidates": [{k: c[k] for k in ("chapter_index", "chapter_title", "node_id", "scene_name", "scene_goal", "scene_turn", "type", "speaker", "text", "action")} for c in p["_cands"][:90]]}
                   for p in chunk]
        prompt = (
            "你是互动小说的演出编排导演。下面每个变体请求都有创作者写的【放置场景描述】（placement_hint），"
            "以及该角色可以合法显示立绘的候选剧情节点 candidates（已排除其他角色说话且非焦点的节点和 CG 节点）。\n"
            "请判断哪些节点真正符合创作者描述的情绪强度、情节动作与场景要求（例如‘极度愤怒’不要放到轻微不满的节点；"
            "如果指定了章节名/场景名，优先严格限定在那里；若描述很宽，选择情绪最吻合的若干节点，通常每个变体 1–12 个节点，不要贪多）。"
            "只从 candidates 里原样挑 chapter_index 和 node_id；没有合适的就返回空 targets，绝不编造节点。"
            "输出 JSON：{\"placements\":[{\"request_id\":\"\",\"targets\":[{\"chapter_index\":0,\"node_id\":\"\"}],\"reason\":\"一句话理由\"}]}\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        try:
            data = parse_json(llm_call("story_architect", "你是视觉小说演出与表情调度导演，只输出 JSON，不改剧情文字。", prompt, 0.15, stage_key="qa"), stage="表情变体场景匹配")
            for row in data.get("placements") or []:
                if isinstance(row, dict) and row.get("request_id"):
                    model_decisions[str(row["request_id"])] = row
        except Exception as exc:
            notes.append(f"部分表情变体 AI 场景匹配不可用，已用关键词规则兜底：{str(exc)[:100]}")

    claimed: dict[tuple[int, str], str] = {}
    reports = []
    for p in prepared:
        req_id, expr_id, char = p["request_id"], p["expression_id"], p["character_name"]
        hint = p.get("placement_hint", "")
        chosen_keys: list[tuple[int, str]] = []
        reason = ""
        method = "ai+guard"
        dec = model_decisions.get(req_id)
        if dec is not None:
            key_by_cid = {(int(c.get("chapter_index", -1)), str(c.get("node_id"))): (int(c["chapter_index"]), str(c["node_id"])) for c in p["_cands"]}
            for t in dec.get("targets") or []:
                if isinstance(t, dict):
                    pair = (int(t.get("chapter_index", -1)), str(t.get("node_id") or ""))
                    if pair in key_by_cid and key_by_cid[pair] not in chosen_keys:
                        chosen_keys.append(key_by_cid[pair])
            reason = str(dec.get("reason") or "按场景语义匹配")[:160]
        else:
            method = "deterministic_fallback"
            cands = p["_cands"]
            matched = [c for c in cands if int(c.get("keyword_score") or 0) > 0]
            ch_filter, loc_filter = _hint_scopes(hint, game_chapters)
            if not matched and (ch_filter is not None or loc_filter):
                matched = [c for c in cands if str(c.get("focus") or c.get("speaker")) == char][:8]
            cap = 40 if re.search(r"所有|全部|每次", hint) else 16
            chosen_keys = [(int(c["chapter_index"]), str(c["node_id"])) for c in matched[:cap]]
            reason = f"按关键词/场景约束兜底命中 {len(chosen_keys)} 个节点" if chosen_keys else "没有找到与放置描述明确匹配的节点，未强行放置"

        applied_keys = []
        for ci, nid in chosen_keys:
            marker = (ci, nid)
            if marker in claimed and claimed[marker] != req_id:
                continue  # 一个节点只挂一个变体，防止不同要求互相覆盖
            pair_in_index = next(((cidx, nidx, n) for key, (cidx, nidx, n) in p["_index"].items()
                                  if cidx == ci and str(n.get("id")) == nid), None)
            if not pair_in_index:
                continue
            _cidx, _nidx, node = pair_in_index
            claimed[marker] = req_id
            node["expressionAssetId"] = expr_id
            emo = p.get("expression_enum") if p.get("expression_enum") in CANONICAL_EXPRESSIONS else emotion_for(p.get("change_prompt", ""))
            if emo in CANONICAL_EXPRESSIONS:
                node["expression"] = emo
            node.setdefault("direction", {})["expression"] = node.get("expression") or "neutral"
            if node.get("type") == "narration" and not node.get("focus"):
                node["focus"] = char
                node["direction"]["focus"] = char
            applied_keys.append(f"{ci}:{nid}")
        reports.append({
            "request_id": req_id, "expression_id": expr_id, "character_name": char, "label": p.get("label", ""),
            "placement_hint": hint, "matched_count": len(applied_keys), "node_refs": applied_keys,
            "method": method, "reason": reason or ("已放置" if applied_keys else "无匹配节点"),
        })
    return reports, notes
