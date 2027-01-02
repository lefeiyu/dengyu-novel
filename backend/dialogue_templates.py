"""StoryForge 台词与剧情转化模板包 v1.0（纯函数层，不依赖 LLM）。

唯一事实来源：backend/data/storyforge_dialogue_story_templates_v1.json。
职责：预设/声线/引擎/整书模式选择、分阶段 thinking 策略、整书 Canon 上下文过滤、
未来 guard、动态声线卡、确定性台词 QA 与 Voice Director 最小替换应用。
"""
from __future__ import annotations

from functools import lru_cache
import copy
import json
import os
import re
from pathlib import Path
from typing import Any

PACK_PATH = Path(__file__).resolve().parent / "data" / "storyforge_dialogue_story_templates_v1.json"
EXPRESSIONS = {"neutral", "happy", "sad", "angry", "surprised", "worried"}
SHOTS = {"establishing", "medium", "close", "insert", "cg"}
BASE_VOICES = ("D1", "D2", "D3", "D4", "D5", "D6")
ENGINES = ("L1", "L2", "L3", "L4", "L5")
STORY_MODES = ("S1", "S2", "S3", "S4", "S5")
VOICE_OPTIONS = ("D1", "D2", "D3", "D3-R", "D3-F", "D4", "D5", "D6", "D6-S", "D6-M")
PRESET_OPTIONS = ("auto", "P1", "P2", "P3", "P3-A", "P4", "P5", "P6", "P6-S")
SEED_STATUSES = {"planned", "planted", "reinforced", "misdirected", "paid_off", "open"}

STAGE_THINKING_DEFAULTS = {
    "book_canon": "enabled", "story_architect": "enabled", "dialogue_playwright": "disabled",
    "voice_director": "enabled", "continuity_auditor": "enabled", "extract": "disabled",
    "merge": "disabled", "staging": "disabled", "art": "disabled", "qa": "disabled",
}
STAGE_MAX_TOKENS_DEFAULTS = {
    "book_canon": 14000, "story_architect": 14000, "dialogue_playwright": 10000,
    "voice_director": 10000, "continuity_auditor": 10000,
}
VOICE_TARGET_LEN = {"D1": (6, 18), "D2": (8, 24), "D3": (10, 28), "D4": (4, 20), "D5": (3, 14), "D6": (8, 24)}
VOICE_REVIEW_CODES = {
    "AI_CLICHE", "DIRECT_EMOTION", "OVER_EXPLAIN", "VOICE_FLATTEN",
    "SUBTEXT_MISSING", "INTENT_MISSING", "DEEP_FIELD_LEAK",
}


@lru_cache(maxsize=1)
def get_pack() -> dict:
    return json.loads(PACK_PATH.read_text(encoding="utf-8"))


def template_version() -> str:
    return str(get_pack().get("schema_version") or "1.0.0")


def _selectable_presets() -> list[dict]:
    out = []
    for p in get_pack().get("presets") or []:
        item = {k: p.get(k) for k in ("id", "name_zh", "name_en", "voice", "engine", "story_mode", "use_when", "avoid_when", "optimizes")}
        out.append(item)
        variant = p.get("variant")
        if isinstance(variant, dict) and variant.get("id"):
            combo = [x.strip() for x in str(variant.get("combo") or "").split("+")]
            out.append({
                "id": variant["id"], "name_zh": variant.get("name_zh", variant["id"]), "name_en": variant["id"],
                "voice": combo[0] if len(combo) > 0 else item["voice"],
                "engine": combo[1] if len(combo) > 1 else item["engine"],
                "story_mode": combo[2] if len(combo) > 2 else item["story_mode"],
                "use_when": variant.get("use_when") or [], "avoid_when": [],
                "optimizes": variant.get("note") or item.get("optimizes"),
            })
    return out


def public_catalog() -> dict:
    pack = get_pack()
    return {
        "version": template_version(), "presets": _selectable_presets(),
        "voice_families": [{k: v.get(k) for k in ("id", "name_zh", "name_en", "tagline", "best_for", "subvariants")} for v in pack.get("voice_families") or []],
        "dialogue_engines": [{k: v.get(k) for k in ("id", "name_zh", "core_question", "best_for")} for v in pack.get("dialogue_engines") or []],
        "story_modes": [{k: v.get(k) for k in ("id", "name_zh", "book_question", "default_engines")} for v in pack.get("story_modes") or []],
        "thinking_policy": {
            "mode": os.getenv("STORYFORGE_THINKING_POLICY", "stage"), "defaults": dict(STAGE_THINKING_DEFAULTS),
            "note": "按阶段开启思考，结论必须落成 Book Canon/契约/审校 JSON，而不是依赖隐藏思维过程。",
        },
    }


def normalize_voice_lock(value: str) -> tuple[str, str]:
    raw = str(value or "").strip().upper()
    if raw in ("D3-R", "D3-F"):
        return "D3", raw
    if raw in ("D6-S", "D6-M"):
        return "D6", raw
    if raw in BASE_VOICES:
        return raw, ""
    return "", ""


def _norm_preset_id(value: Any) -> str:
    raw = str(value or "auto").strip().upper().replace("_", "-")
    raw = {"P3A": "P3-A", "P6S": "P6-S", "AUTO": "auto"}.get(raw, raw)
    return raw if raw in PRESET_OPTIONS else "auto"

def _score_voices(text: str, bible: dict, canon: dict) -> tuple[dict[str, int], bool, bool]:
    scores = {k: 0 for k in BASE_VOICES}
    groups = {
        "D1": (["武侠", "江湖", "市井", "门派", "镖局", "客栈", "掌柜", "伙计", "帮主", "侠客", "武林", "散修", "码头", "赌坊", "漕帮", "乡土", "小人物"], 4),
        "D2": (["宫廷", "朝堂", "皇帝", "陛下", "殿下", "王爷", "丞相", "内阁", "科举", "世家", "嫡女", "庶子", "后宫", "庙堂", "官制", "宗祠", "仪制"], 4),
        "D3": (["英国", "伦敦", "英格兰", "巴黎", "法兰西", "法国", "欧洲", "俄国", "维多利亚", "爱德华", "庄园", "舞会", "伯爵", "公爵", "男爵", "爵士", "绅士", "牧师", "译本", "西方", "外国文学"], 4),
        "D4": (["校园", "青春", "恋爱", "日常", "治愈", "家庭", "都市日常", "地铁", "租房", "快递", "闺蜜", "同居", "相亲", "大学", "高中", "成长", "友情"], 3),
        "D5": (["悬疑", "推理", "谋杀", "凶杀", "尸体", "侦探", "刑警", "警察", "审讯", "证词", "证据", "嫌疑人", "谍战", "特务", "间谍", "犯罪", "冷硬", "监控", "不在场证明", "心理惊悚"], 4),
        "D6": (["科幻", "太空", "星际", "星舰", "飞船", "赛博", "人工智能", "仿生人", "异世界", "魔法学院", "法师", "奇幻", "神话", "神祇", "架空世界", "废土", "末世", "规则怪谈"], 4),
    }
    low = text.lower()
    for fam, (words, weight) in groups.items():
        hits = sum(1 for w in words if w.lower() in low)
        scores[fam] += min(hits, 6) * weight
    fairy_hits = sum(1 for w in ("爱丽丝", "梦游仙境", "仙境", "荒诞童话", "童话", "红心王后", "白兔先生", "柴郡", "疯帽子", "文字游戏", "语言游戏") if w in text)
    fairy = fairy_hits > 0
    if fairy:
        scores["D3"] += min(fairy_hits, 5) * 8
    if any(w in text for w in ("修仙", "仙侠", "修行", "仙门", "宗门", "门派")):
        scores["D1"] += 4
        scores["D2"] += 3
    region = str((bible or {}).get("region") or "") + " " + str(((canon or {}).get("book") or {}).get("region") or "")
    if re.search(r"英国|英格兰|伦敦|法国|巴黎|欧洲|俄国|德国|美国|奥地利|意大利|西方|西洋", region):
        scores["D3"] += 10
    if len(re.findall(r"\b[A-Z][a-z]{2,}\b", text[:8000])) >= 12:
        scores["D3"] += 6
    casting_family = str((((canon or {}).get("casting") or {}).get("primary_voice_family")) or "").strip().upper()
    if casting_family in scores:
        scores[casting_family] += 8
    tech = sum(1 for w in ("星际", "科幻", "赛博", "飞船", "空间站", "人工智能", "权限", "维护码", "技术") if w in text)
    myth = sum(1 for w in ("神话", "神祇", "祭祀", "仪式", "北境", "神庙") if w in text)
    tech_heavy = tech >= 3 and tech > myth
    return scores, fairy, tech_heavy


def choose_style(options: dict | None = None, work: Any = None, sample_text: str = "",
                 bible: dict | None = None, canon: dict | None = None) -> dict:
    """选择全书锁定的 P/D/L/S 组合；与视觉模板 T1/T2/T3 完全解耦。"""
    options, bible, canon = options or {}, bible or {}, canon or {}
    work_meta = {}
    if isinstance(work, dict):
        work_meta = work
    elif work is not None and hasattr(work, "keys"):
        for k in ("title", "tags", "description"):
            try:
                work_meta[k] = work[k]
            except Exception:
                pass
    sample = " ".join(str(x) for x in work_meta.values()) + "\n" + str(sample_text or "")[:24000]
    preset_id = _norm_preset_id(options.get("dialogue_preset") or options.get("dialogue_template_id") or "auto")
    preset_explicit = preset_id != "auto"
    presets = {p["id"]: p for p in _selectable_presets()}
    scores, fairy, tech_heavy = _score_voices(sample, bible, canon)
    default_map = {"D1": "P1", "D2": "P2", "D3": "P3", "D4": "P4", "D5": "P5", "D6": "P6"}

    if not preset_explicit:
        best_voice = max(BASE_VOICES, key=lambda k: scores[k])
        if scores[best_voice] <= 0:
            best_voice = str((canon.get("casting") or {}).get("primary_voice_family") or "D4")
            if best_voice not in BASE_VOICES:
                best_voice = "D4"
        preset_id = default_map[best_voice]
        if best_voice == "D3" and fairy:
            preset_id = "P3-A"
        elif best_voice == "D6" and tech_heavy:
            preset_id = "P6-S"
        reason = f"auto_heuristic:{best_voice}" + (":fairy" if preset_id == "P3-A" else "")
    else:
        reason = "author_selected_preset"

    preset = presets[preset_id]
    base_voice, subvariant = normalize_voice_lock(preset["voice"])
    engine, story_mode = preset["engine"], preset["story_mode"]

    explicit_voice = str(options.get("voice_family") or "auto").strip().upper()
    if explicit_voice not in {"", "AUTO"}:
        vf, sv = normalize_voice_lock(explicit_voice)
        if vf:
            base_voice, subvariant = vf, sv
            if not preset_explicit:
                preset = presets[default_map[base_voice]]
                preset_id, engine, story_mode = preset["id"], preset["engine"], preset["story_mode"]
            if subvariant == "D3-F":
                if options.get("dialogue_engine") in (None, "", "auto"):
                    engine = "L5"
                if options.get("story_mode") in (None, "", "auto"):
                    story_mode = "S5"
            reason += "+voice_override"

    exp_engine = str(options.get("dialogue_engine") or "auto").strip().upper()
    if exp_engine in ENGINES:
        engine, reason = exp_engine, reason + "+engine_override"
    exp_story = str(options.get("story_mode") or "auto").strip().upper()
    if exp_story in STORY_MODES:
        story_mode, reason = exp_story, reason + "+story_mode_override"

    voice_lock = subvariant or base_voice
    scope = options.get("scope") or "first"
    return {
        "preset_id": preset_id, "preset_name": preset.get("name_zh", preset_id),
        "voice_family": base_voice, "voice_subvariant": subvariant, "voice_lock": voice_lock,
        "engine": engine, "story_mode": story_mode, "reason": reason,
        "scope": scope,
        "scope_note": "首章试读演示：仅生成第一章可玩剧本，但 Book Canon 与未来 guard 仍基于整本书。" if scope == "first" else "整书制作：Book Canon、伏笔台账与人物弧光跨章连续。",
    }


def resolve_thinking(stage_key: str, explicit_thinking: str | None = None) -> str:
    if explicit_thinking in {"enabled", "disabled"}:
        return explicit_thinking
    key = str(stage_key or "").strip().lower()
    env_stage = os.getenv(f"STORYFORGE_THINKING_{key.upper()}", "").strip().lower()
    if env_stage in {"enabled", "disabled"}:
        return env_stage
    raw_map = os.getenv("STORYFORGE_THINKING_OVERRIDES", "").strip()
    if raw_map:
        try:
            val = str(json.loads(raw_map).get(key, "")).strip().lower()
            if val in {"enabled", "disabled"}:
                return val
        except Exception:
            pass
    global_mode = str(os.getenv("DEEPSEEK_THINKING", "auto")).strip().lower()
    policy_raw = os.getenv("STORYFORGE_THINKING_POLICY")
    policy_mode = (policy_raw or "stage").strip().lower()
    if policy_mode == "global" or (policy_raw is None and global_mode in {"enabled", "disabled"}):
        return "enabled" if global_mode in {"1", "true", "yes", "on", "enabled"} else "disabled"
    return STAGE_THINKING_DEFAULTS.get(key, "disabled")


def stage_max_tokens(stage_key: str) -> int:
    key = str(stage_key or "").strip().lower()
    default = STAGE_MAX_TOKENS_DEFAULTS.get(key, 8192)
    try:
        return max(2048, int(os.getenv(f"STORYFORGE_MAX_TOKENS_{key.upper()}", str(default))))
    except ValueError:
        return default


def system_prompt(agent_key: str) -> str:
    spec = (get_pack().get("agent_prompts") or {}).get(agent_key) or {}
    base = str(spec.get("system_zh") or "你是 StoryForge 的剧本 Agent。只输出 JSON。")
    contract = spec.get("output_contract")
    out = base
    if contract:
        out += "\n【输出 JSON 契约（字段名严格一致）】\n" + json.dumps(contract, ensure_ascii=False, separators=(",", ":"))
    if agent_key == "book_architect":
        out += "\n补充：在 secret 与 seed 对象中可额外给出 forbidden_terms 数组（3–12 字的独特名词/称呼/短语，禁止填通用词），供代码做未来泄漏硬检查。"
    return out

def _voice_spec(voice_family: str) -> dict:
    for v in get_pack().get("voice_families") or []:
        if v.get("id") == voice_family:
            return v
    return {}


def style_prompt_block(style: dict, engine_override: str = "") -> str:
    family = style.get("voice_family") or "D4"
    v = _voice_spec(family)
    fp = v.get("fingerprint") or {}
    parts = [
        f"【锁定声线 {style.get('voice_lock', family)}｜{v.get('name_zh', '')}】",
        v.get("prompt_fragment_zh") or "",
        "句法/节奏/称谓/词汇指纹：" + json.dumps(fp, ensure_ascii=False, separators=(",", ":")),
        f"旁白语体：{fp.get('narration', '')}；旁白示例（只学语体不照抄）：{v.get('narration_example', '')}",
        "禁忌与失败模式：" + json.dumps((fp.get("taboo") or []) + (v.get("failure_modes") or []), ensure_ascii=False),
    ]
    sub_id = style.get("voice_subvariant") or style.get("voice_lock")
    for sv in v.get("subvariants") or []:
        if sv.get("id") == sub_id:
            parts.append(f"子变体 {sv['id']}（{sv.get('name_zh')}）：{sv.get('rule')} 示例：{sv.get('example')}")
    if family == "D3":
        parts.append("西式文学旁白补充：直白、清楚、优雅、略带译本文学的从容感，可用自然从句交代背景；不用中文密集骈俪、江湖行话或四字成语堆砌，也不写成语法病句。")
    elif family in {"D1", "D2"}:
        parts.append("中文文风的含蓄不是看不懂：表面动作与场面事实要让玩家一遍听懂；人情、关系与深层情绪用留白、物件、动作承担。粗口/混话只在人物身份与 profanity 修饰器允许时出现。")
    eng_id = engine_override or style.get("engine") or "L1"
    eng = next((x for x in get_pack().get("dialogue_engines") or [] if x.get("id") == eng_id), {})
    if eng:
        parts.append(f"【对话引擎 {eng_id}｜{eng.get('name_zh')}】核心问题：{eng.get('core_question')}；句功能：{json.dumps(eng.get('line_functions') or [], ensure_ascii=False)}；节拍骨架：" + " → ".join(f"{s.get('step')}({s.get('job')})" for s in (eng.get("pattern") or [])))
        parts.append("引擎选项设计：" + json.dumps(eng.get("option_design") or [], ensure_ascii=False) + "；失败模式：" + json.dumps(eng.get("failure_modes") or [], ensure_ascii=False))
    sm_id = style.get("story_mode") or "S1"
    sm = next((x for x in get_pack().get("story_modes") or [] if x.get("id") == sm_id), {})
    if sm:
        parts.append(f"【整书模式 {sm_id}｜{sm.get('name_zh')}】宏观：{sm.get('macro')}；章节任务：{sm.get('chapter_job')}；信息政策：{sm.get('info_policy')}；种子政策：{sm.get('seed_policy')}")
    beats = "；".join(f"{b.get('name')}({b.get('dialogue_job')})" for b in (get_pack().get("chapter_beats") or []))
    parts.append("【默认七拍参考（5–9 拍灵活使用，不为凑拍发明事件）】" + beats)
    return "\n".join(x for x in parts if x and x.strip())


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        m = re.search(r"\d+", str(value or ""))
        return int(m.group(0)) if m else default


def normalize_book_canon(data: dict | None, bible: dict | None = None, all_chapters: list[dict] | None = None,
                         adaptation_mode: str = "faithful") -> dict:
    data = data if isinstance(data, dict) else {}
    bible = bible or {}
    canon = copy.deepcopy(data)
    book = canon.get("book") if isinstance(canon.get("book"), dict) else {}
    for src, dst in (("era", "era"), ("region", "region"), ("tone", "tone")):
        if not book.get(dst):
            book[dst] = bible.get(src, "")
    book.setdefault("title", bible.get("title") or "")
    book.setdefault("genre", bible.get("genre") or "")
    book.setdefault("narrative_voice", bible.get("style_guide") or bible.get("summary") or "")
    book.setdefault("theme", bible.get("overall_summary") or bible.get("summary") or "")
    book["adaptation_mode"] = adaptation_mode
    canon["book"] = book
    casting = canon.get("casting") if isinstance(canon.get("casting"), dict) else {}
    if casting.get("primary_voice_family") not in BASE_VOICES:
        casting["primary_voice_family"] = "D4"
    casting["recommended_engines"] = [x for x in (casting.get("recommended_engines") or []) if x in ENGINES]
    casting["recommended_story_modes"] = [x for x in (casting.get("recommended_story_modes") or []) if x in STORY_MODES]
    canon["casting"] = casting

    chars = [copy.deepcopy(c) for c in (canon.get("characters") or []) if isinstance(c, dict) and str(c.get("name") or "").strip()]
    known = {c["name"] for c in chars}
    for bc in (bible.get("characters") or []):
        name = str(bc.get("name") or "").strip()
        if not name or name in known:
            continue
        vp = bc.get("voice_profile") if isinstance(bc.get("voice_profile"), dict) else {}
        chars.append({
            "name": name, "aliases": [], "surface": {"role": bc.get("role", ""), "personality": bc.get("personality", ""), "appearance": bc.get("appearance", "")},
            "mask": "", "want": bc.get("goals", ""), "need": "unknown", "wound": "unknown", "lie": "unknown",
            "defense": "", "moral_line": "", "secret": {"content": "", "reveal_chapter": 0, "knowers": [], "forbidden_terms": []},
            "voice": {"family": "", "sentence_len": vp.get("speech_length") or bc.get("voice") or "", "syntax": vp.get("vocabulary") or "",
                      "address": vp.get("address_forms") or [], "lexicon": [], "taboo": vp.get("avoid_words") or [],
                      "profanity": 0, "humor": 0, "sample_evidence": bc.get("sample_lines") or []},
            "arc": [], "voice_shift": [],
        })
        known.add(name)
    canon["characters"] = chars

    seeds = []
    for i, s in enumerate(canon.get("seeds") or []):
        if not isinstance(s, dict):
            continue
        item = copy.deepcopy(s)
        item["id"] = str(item.get("id") or f"seed_{i+1:03d}")
        item["plant_chapter"] = max(1, _to_int(item.get("plant_chapter"), 1))
        item["payoff_chapter"] = max(0, _to_int(item.get("payoff_chapter"), 0))
        if item.get("status") not in SEED_STATUSES:
            item["status"] = "planned"
        item["knowers"] = list(item.get("knowers") or [])
        item["allowed_hint_chapters"] = [_to_int(x, 0) for x in (item.get("allowed_hint_chapters") or [])]
        item["forbidden_terms"] = list(item.get("forbidden_terms") or [])
        seeds.append(item)
    canon["seeds"] = seeds
    canon["relationships"] = [r for r in (canon.get("relationships") or []) if isinstance(r, dict)]
    canon["world_lexicon"] = [w for w in (canon.get("world_lexicon") or []) if isinstance(w, dict) and w.get("term")]
    canon["timeline"] = [t for t in (canon.get("timeline") or []) if isinstance(t, dict)]
    canon["uncertainties"] = list(canon.get("uncertainties") or [])
    canon["chapter_count"] = len(all_chapters or [])
    return canon


def _person_names(c: dict) -> list[str]:
    return [str(x).strip() for x in ([c.get("name")] + list(c.get("aliases") or [])) if str(x or "").strip()]


def _canon_char_matches(c: dict, names: set[str], text: str = "") -> bool:
    for nm in _person_names(c):
        if nm in names or (nm and nm in text):
            return True
    return False


def _arc_at(c: dict, chapter_number: int) -> dict:
    arc = [a for a in (c.get("arc") or []) if isinstance(a, dict)]
    past = [a for a in arc if _to_int(a.get("chapter"), 0) <= chapter_number]
    chosen = (past or arc)[-1] if (past or arc) else {}
    return {"chapter": chosen.get("chapter", chapter_number), "stage": chosen.get("stage", ""), "note": chosen.get("note", "")}


def _secret_reveal(c: dict) -> int:
    sec = c.get("secret")
    if isinstance(sec, dict):
        return _to_int(sec.get("reveal_chapter"), 0)
    return 0


def architect_canon_slice(canon: dict, chapter_number: int, chapter_text: str, cast_hint: list[str] | None = None) -> dict:
    """剧情架构层可见全书 Canon 与未来计划，但输入明确标记为规划专用。"""
    names = set(cast_hint or [])
    relevant_chars = [c for c in canon.get("characters", []) if _canon_char_matches(c, names, chapter_text)]
    if len(relevant_chars) < 4:
        have = {c.get("name") for c in relevant_chars}
        relevant_chars += [c for c in canon.get("characters", []) if c.get("name") not in have][:8 - len(relevant_chars)]
    rel_names = {n for c in relevant_chars for n in _person_names(c)}
    future_arc = []
    for c in relevant_chars:
        later = [a for a in (c.get("arc") or []) if isinstance(a, dict) and _to_int(a.get("chapter"), 0) > chapter_number]
        if later:
            future_arc.append({"character": c.get("name"), "future_stages": later[:4]})
    return {
        "book": canon.get("book", {}), "casting": canon.get("casting", {}),
        "characters": relevant_chars[:24],
        "relationships": [r for r in canon.get("relationships", []) if str(r.get("a", "")) in rel_names or str(r.get("b", "")) in rel_names][:30],
        "seeds": canon.get("seeds", [])[:80], "world_lexicon": canon.get("world_lexicon", [])[:80],
        "timeline_up_to_now": [t for t in canon.get("timeline", []) if _to_int(t.get("chapter"), 0) <= chapter_number],
        "future_arc_constraints": future_arc,
    }


def build_future_guard(canon: dict, chapter_number: int, chapter_text: str, chapter_contract: dict | None = None) -> dict:
    contract = chapter_contract or {}
    must_hide, arc_guards, terms = [], [], []

    def add_term(t: str, minimum: int = 4):
        t = str(t or "").strip().strip("，。；：！？,.!? ")
        if len(t) < minimum or len(t) > 24:
            return
        if t in chapter_text:
            return  # 当前章正文已经出现的词/称呼，不是未来专属信息。
        if t not in terms and len(terms) < 100:
            terms.append(t)

    for c in canon.get("characters", []):
        sec = c.get("secret") if isinstance(c.get("secret"), dict) else {}
        content = str(sec.get("content") or "").strip()
        reveal = _secret_reveal(c)
        if content and content != "unknown" and (reveal == 0 or reveal > chapter_number) and content not in chapter_text:
            must_hide.append(f"角色「{c.get('name')}」的秘密在本章不可说破（仅可用回避/动作暗示，不得解释秘密内容）")
            for ft in sec.get("forbidden_terms") or []:
                add_term(ft, 2)
            for q in re.findall(r"[「“『]([^」”』]{2,20})[」”』]", content):
                add_term(q, 3)
        cur_stage = str(_arc_at(c, chapter_number).get("stage") or "")
        for a in c.get("arc") or []:
            if isinstance(a, dict) and _to_int(a.get("chapter"), 0) > chapter_number and a.get("stage") and a.get("stage") != cur_stage:
                arc_guards.append(f"角色「{c.get('name')}」在第 {_to_int(a.get('chapter'))} 章才进入「{a.get('stage')}」阶段，本章不得提前完成该心态转变")
                break

    for s in canon.get("seeds", []):
        plant = _to_int(s.get("plant_chapter"), 1)
        payoff = _to_int(s.get("payoff_chapter"), 0)
        sid = s.get("id")
        if plant > chapter_number:
            must_hide.append(f"伏笔 {sid} 计划第 {plant} 章才埋下，本章不得出现其专属物件含义或秘密关联")
        elif payoff > chapter_number or payoff == 0:
            must_hide.append(f"伏笔 {sid} 尚未到回收窗口（计划第 {payoff or '未定'} 章），本章只可维持表面信息，不得说出真实含义")
        for ft in s.get("forbidden_terms") or []:
            add_term(ft, 2)
        if payoff > chapter_number or plant > chapter_number:
            for q in re.findall(r"[「“『]([^」”』]{2,20})[」”』]", str(s.get("true_meaning") or "")):
                add_term(q, 3)

    must_hide.extend(str(x) for x in (contract.get("must_hide") or []) if str(x).strip())
    for item in contract.get("must_hide") or []:
        text = str(item)
        for q in re.findall(r"[「“『]([^」”』]{2,20})[」”』]", text):
            add_term(q, 3)
        cleaned = re.sub(r"^(不得提前|不得|禁止|切勿|不要|不能)(透露|说出|提及|揭示|暗示)?", "", text).strip()
        if 4 <= len(cleaned) <= 14 and not re.search(r"[，。；的](秘密|真相|信息|内容)$", cleaned):
            add_term(cleaned, 4)

    return {
        "must_hide": list(dict.fromkeys(must_hide))[:40],
        "forbidden_terms": terms[:100],
        "arc_guards": arc_guards[:20],
    }

def _current_voice_shift(c: dict, chapter_number: int) -> list:
    out = []
    for item in c.get("voice_shift") or []:
        if isinstance(item, dict):
            ch_no = _to_int(item.get("chapter"), 0)
            if ch_no <= chapter_number:
                out.append(item)
        else:
            m = re.search("第\\s*(\\d+)\\s*章", str(item))
            if not m or int(m.group(1)) <= chapter_number:
                out.append(str(item)[:120])
        if len(out) >= 4:
            break
    return out


def voice_cards_for_scene(canon: dict, bible_characters: list[dict], cast: list[str], chapter_number: int,
                          style: dict, relationships: list[dict] | None = None) -> list[dict]:
    """按场景 cast 动态取声线卡，不受 voice_sheet 前 12 名上限限制。"""
    bible_by_name = {str(c.get("name")): c for c in (bible_characters or []) if c.get("name")}
    canon_by_name = {}
    alias_map = {}
    for c in canon.get("characters", []):
        nm = str(c.get("name") or "")
        canon_by_name[nm] = c
        for a in c.get("aliases") or []:
            alias_map[str(a)] = nm
    target_names = []
    for raw in cast or []:
        nm = alias_map.get(str(raw), str(raw))
        if nm and nm not in target_names:
            target_names.append(nm)
    if not target_names:
        target_names = [c.get("name") for c in canon.get("characters", [])[:4] if c.get("name")]

    base_voice = style.get("voice_family") or "D4"
    fp = (_voice_spec(base_voice).get("fingerprint") or {})
    cards = []
    for nm in target_names[:20]:
        cc = canon_by_name.get(nm) or {}
        bc = bible_by_name.get(nm) or {}
        cv = cc.get("voice") if isinstance(cc.get("voice"), dict) else {}
        bvp = bc.get("voice_profile") if isinstance(bc.get("voice_profile"), dict) else {}
        voice_block = {
            "family": base_voice, "subvariant": style.get("voice_subvariant") or "",
            "sentence_len": cv.get("sentence_len") or bvp.get("speech_length") or fp.get("sentence_len") or bc.get("voice") or "",
            "syntax": cv.get("syntax") or bvp.get("syntax") or bvp.get("tactic") or "",
            "address": cv.get("address") or bvp.get("address_forms") or fp.get("address") or "",
            "lexicon": cv.get("lexicon") or [],
            "taboo": list(dict.fromkeys(list(cv.get("taboo") or []) + list(bvp.get("avoid_words") or []) + list(fp.get("taboo") or [])))[:16],
            "profanity": cv.get("profanity", 0), "humor": cv.get("humor", 0),
            "modifiers": cv.get("modifiers") or cc.get("modifiers") or {},
            "voice_shift": _current_voice_shift(cc, chapter_number),
        }
        secret_note = ""
        sec = cc.get("secret") if isinstance(cc.get("secret"), dict) else {}
        if sec.get("content") and (_secret_reveal(cc) == 0 or _secret_reveal(cc) > chapter_number):
            secret_note = "该人物此阶段有不可直接说破的秘密；用防御动作/岔开话题表达，不要替作者揭晓。"
        rel_cards = []
        for r in (relationships if relationships is not None else canon.get("relationships", [])):
            if nm in (str(r.get("a") or ""), str(r.get("b") or "")):
                other = r.get("b") if str(r.get("a")) == nm else r.get("a")
                addr = (r.get("address") or {}) if isinstance(r.get("address"), dict) else {}
                my_addr = addr.get("a_to_b") if str(r.get("a")) == nm else addr.get("b_to_a")
                rel_cards.append({"with": other, "address": my_addr or "", "power": r.get("power", ""),
                                  "surface": r.get("surface", ""), "unsaid_boundary": r.get("unsaid", "")})
        cards.append({
            "name": nm, "voice": voice_block, "arc_now": _arc_at(cc, chapter_number),
            "deep_internal_only": {
                "mask": cc.get("mask") or bc.get("personality") or "", "want": cc.get("want") or bc.get("goals") or "",
                "need": cc.get("need", ""), "wound": cc.get("wound", ""), "lie": cc.get("lie", ""),
                "defense": cc.get("defense", ""), "moral_line": cc.get("moral_line", ""),
                "usage": "只决定意图、回避与语气；非 allowed_confession 时严禁把 need/wound/lie 写成直白自白。",
            },
            "relationships": rel_cards[:8], "secret_guard_note": secret_note,
            "sample_lines": (bc.get("sample_lines") or cv.get("sample_evidence") or [])[:3],
            "signature_action": bvp.get("signature_action") or "",
        })
    return cards


def playwright_context(canon: dict, chapter_number: int, scene: dict, style: dict,
                       bible_characters: list[dict] | None = None) -> dict:
    """Dialogue Playwright 只看过滤后的当前场景信息，不读未来原文、秘密真意或未来弧光。"""
    cast = list(scene.get("cast") or [])
    cards = voice_cards_for_scene(canon, bible_characters or [], cast, chapter_number, style)
    names = set(cast)
    rels = [r for r in canon.get("relationships", []) if str(r.get("a") or "") in names or str(r.get("b") or "") in names]
    lexicon = [w for w in canon.get("world_lexicon", []) if _to_int(w.get("first_chapter"), 1) <= chapter_number]
    allowed_lexicon_terms = {w.get("term") for w in lexicon}
    planted_seeds = [
        {"id": s.get("id"), "surface_meaning": s.get("surface_meaning", ""), "status": s.get("status")}
        for s in canon.get("seeds", []) if _to_int(s.get("plant_chapter"), 1) <= chapter_number and s.get("status") != "planned"
    ][:20]
    # 防止词表把后文才出现的术语带进来。
    lexicon = [w for w in lexicon if w.get("term") in allowed_lexicon_terms]
    return {"voice_cards": cards, "relationships": rels[:12], "world_lexicon": lexicon[:30], "visible_seed_surface": planted_seeds}


def scene_source_excerpt(chapter_text: str, scene: dict, limit: int = 9000) -> str:
    if len(chapter_text) <= limit:
        return chapter_text
    positions = []
    for b in scene.get("beats") or []:
        q = str(b.get("source_quote") or "").strip()
        if len(q) >= 4:
            idx = chapter_text.find(q[:min(len(q), 16)])
            if idx >= 0:
                positions.append(idx)
    if not positions:
        return chapter_text[:limit]
    start = max(0, min(positions) - 1500)
    end = min(len(chapter_text), max(positions) + 3000)
    if end - start > limit:
        end = start + limit
    return chapter_text[start:end]

def _norm_text(s: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:'\"“”‘’（）()【】\[\]—…-]+", "", str(s or ""))


def _is_allowed_confession(n: dict, allowed: Any) -> bool:
    if n.get("allowed_confession") is True or allowed is True:
        return True
    if isinstance(allowed, list):
        vals = {str(x) for x in allowed}
        return str(n.get("speaker") or "") in vals or str(n.get("beat_id") or "") in vals or str(n.get("id") or "") in vals
    return False


AI_CLICHES = (
    "命运的齿轮", "空气仿佛凝固", "时间仿佛静止", "眼底闪过一丝", "嘴角勾起一抹", "五味杂陈",
    "这一刻她终于明白", "这一刻他终于明白", "心跳漏了一拍", "理智告诉我", "我理解你的感受",
    "你的情绪是合理的", "做最真实的自己", "与自己和解", "原生家庭", "情绪价值",
)
MODERN_SLANG = (
    "破防", "内卷", "躺平", "社死", "家人们", "绝绝子", "yyds", "PUA", "内耗", "心理阴影",
    "原生家庭", "情绪价值", "直播间", "刷礼物", "朋友圈", "微信", "手机",
)
D3_CHINESE_TELLS = ("掌柜", "店小二", "师兄", "师弟", "掌门", "江湖", "老子", "大爷我", "咱们哥俩", "在下不才")
FAKE_FOREIGN = ("哦我的上帝", "噢我的上帝", "哦，我的上帝", "噢，我的上帝", "我的天哪上帝")
DIRECT_EMOTION_RE = re.compile(r"我(?:现在)?(?:很|非常|真的好|太|特别)?(?:生气|难过|伤心|害怕|恐惧|委屈|痛苦|绝望)")


def run_dialogue_checks(nodes: list[dict], ctx: dict) -> list[dict]:
    """执行手册 11.1/11.2 的确定性硬检查与软检查；返回带 code 的 issues。"""
    issues: list[dict] = []
    chapter_text = str(ctx.get("chapter_text") or "")
    norm_chapter = _norm_text(chapter_text)
    future_guard = ctx.get("future_guard") or {}
    forbidden_terms = [str(t) for t in (future_guard.get("forbidden_terms") or []) if len(str(t)) >= 2]
    contract = ctx.get("chapter_contract") or {}
    allowed_confession = contract.get("allowed_confession", [])
    style = ctx.get("style") or {}
    base_voice = style.get("voice_family") or "D4"
    canon = ctx.get("canon") or {}
    canon_chars = {c.get("name"): c for c in (canon.get("characters") or []) if c.get("name")}
    scene_map = {str(s.get("scene_id")): s for s in (ctx.get("scenes") or []) if isinstance(s, dict)}
    key_beats = set()
    beat_map = {}
    for sc in ctx.get("scenes") or []:
        for b in sc.get("beats") or []:
            bid = str(b.get("beat_id") or "")
            beat_map[bid] = b
            ftext = str(b.get("function") or "")
            if b.get("conflict") or b.get("info_change") or re.search(r"揭示|翻面|高潮|代价|转折|冲突|试探|加压|climax|reveal", ftext, re.I):
                key_beats.add(bid)

    def emit(sev: str, code: str, n: dict, msg: str, fix: str = "", kind: str = ""):
        item = {"severity": sev, "code": code, "id": code, "node_id": str(n.get("id") or ""), "message": msg, "suggestion": fix}
        if kind:
            item["kind"] = kind
        issues.append(item)

    ids = {str(n.get("id")) for n in nodes}
    prev_narr = False
    lengths = []
    for n in nodes:
        typ = n.get("type")
        text = str(n.get("text") or "").strip()
        if typ == "dialogue":
            lengths.append(len(text))
        if typ == "dialogue" and len(text) > 60:
            emit("error", "DIALOGUE_OVER_60", n, f"单节点对白 {len(text)} 字超过 60 字硬上限。", "拆成发言—反应—再发言。")
        if typ == "narration":
            if prev_narr:
                emit("error", "CONSEC_NARR", n, "两个 narration 旁白节点相邻。", "中间插入动作/表情/对白反应，或合并精简。")
            if len(text) > 45:
                emit("warning" if len(text) <= 90 else "error", "NARRATION_LONG", n, f"旁白 {len(text)} 字超过 45 字约束。", "精简为画面无法给出的一个细节。")
        prev_narr = typ == "narration"

        if typ == "choice":
            choices = n.get("choices") or []
            targets = [str(c.get("targetId") or "") for c in choices]
            if len(choices) < 2 or any(not t or t not in ids for t in targets) or len(set(targets)) != len(targets):
                emit("error", "INVALID_CHOICE", n, "选项少于 2、targetId 无效或多个选项无差异反馈。", "修正为指向不同即时反馈节点的 2–3 个选项。")

        shot = n.get("shot") or (n.get("direction") or {}).get("shot") or "medium"
        focus = str(n.get("focus") or (n.get("direction") or {}).get("focus") or "").strip()
        if shot != "cg" and typ == "dialogue" and focus and n.get("speaker") and focus != str(n.get("speaker")):
            emit("error", "MULTI_FOCUS", n, f"非 CG 对白焦点「{focus}」与发言者「{n.get('speaker')}」不一致。", "非 CG 画面只聚焦当前发言者。")

        if n.get("source_type") == "novel":
            q = _norm_text(n.get("source_quote") or "")
            if len(q) < 3 or q not in norm_chapter:
                emit("error", "SOURCE_MISMATCH", n, "标注 novel 的 source_quote 无法在本章原文核对。", "修正为真实原文短引，或改 source_type 为 adaptation。")

        # 未来泄漏、知识越权、深层自白只在具体可核对证据下判 error。
        hit_terms = [t for t in forbidden_terms if t and t in text]
        if hit_terms:
            emit("error", "FUTURE_LEAK", n, f"出现未来 guard 禁止词/短语：{'、'.join(hit_terms[:4])}", "删除未来信息，改为当前章可观察事实。", "future_leak")

        sc = scene_map.get(str(n.get("scene_id") or "")) or {}
        ks = sc.get("knowledge_state") or {}
        know_terms = []
        if isinstance(ks, dict):
            for k in ("forbidden_terms", "must_not_know"):
                know_terms.extend(str(x) for x in (ks.get(k) or []) if str(x))
            spk_rules = ks.get(str(n.get("speaker") or ""))
            if isinstance(spk_rules, list):
                know_terms.extend(str(x) for x in spk_rules if str(x))
        if typ == "dialogue" and any(t and t in text for t in know_terms):
            emit("error", "KNOWLEDGE_LEAK", n, "角色说出了当前 knowledge_state 不允许知道的信息。", "改为猜测、被指出或删去该信息。", "knowledge_leak")

        allowed_here = _is_allowed_confession(n, allowed_confession)
        if typ == "dialogue" and not allowed_here:
            cc = canon_chars.get(str(n.get("speaker") or "")) or {}
            norm_line = _norm_text(text)
            for field in ("need", "wound", "lie"):
                deep_val = _norm_text(cc.get(field) if isinstance(cc.get(field), str) else "")
                if len(deep_val) >= 6 and deep_val in norm_line:
                    emit("error", "DEEP_FIELD_LEAK", n, f"未获章契 allowed_confession 授权，直接说出了深层字段 {field}。", "改为回避、动作、物件或半句话。", "deep_field_leak")
                    break

        if typ == "dialogue":
            if not str(n.get("intent") or "").strip():
                emit("warning", "INTENT_MISSING", n, "对白缺少 intent（这句话想让对方做什么/相信什么）。", "补写具体意图，不要用作者说明替代。")
            if not str(n.get("tactic") or "").strip():
                emit("warning", "INTENT_MISSING", n, "对白缺少 tactic（试探/转移/施压/回避等策略）。", "标注本句对话策略。")
            if str(n.get("beat_id") or "") in key_beats and (not str(n.get("subtext") or "").strip() or _norm_text(n.get("subtext")) == _norm_text(text)):
                emit("warning", "SUBTEXT_MISSING", n, "关键节拍缺少可指认的潜台词，或 subtext 与表面台词同义。", "用回避/动作/双层语义补足，不必句句隐藏。")
            cliches = [w for w in AI_CLICHES if w in text]
            if cliches or re.search(r"不是[^。！？]{1,18}[，,]?而是[^。！？]{1,24}", text):
                emit("warning", "AI_CLICHE", n, f"出现 AI 套话/对称金句/作者总结腔：{'、'.join(cliches[:3]) or '不是…而是…'}", "改成具体动作、物件或当下反应。")
            if DIRECT_EMOTION_RE.search(text) and not allowed_here and not n.get("direct_emotion_allowed"):
                emit("warning", "DIRECT_EMOTION", n, "直接命名自身强烈情绪，但章契未标记 allowed_confession。", "优先改为表情/动作/停顿；若人物确实直说则标 direct_emotion_allowed。")
            if re.search(r"(正如你所知|你要知道的是|其实我跟你说过|说白了就是因为|不得不解释一下)", text):
                emit("warning", "OVER_EXPLAIN", n, "台词像在给双方解释已知背景（as-you-know 说明腔）。", "删去双方已知信息，只留此刻新增压力。")

        full_voice_text = text if typ in {"dialogue", "narration"} else ""
        if full_voice_text:
            if base_voice in {"D1", "D2"}:
                bad = [w for w in MODERN_SLANG if w in full_voice_text]
                if bad:
                    emit("warning", "VOICE_FLATTEN", n, f"{base_voice} 声线串入现代词/网络词：{'、'.join(bad[:4])}", "按原著时代与阶层语汇改写。")
            elif base_voice == "D3":
                bad = [w for w in D3_CHINESE_TELLS + FAKE_FOREIGN if w in full_voice_text]
                if bad:
                    emit("warning", "VOICE_FLATTEN", n, f"西式声线混入中式江湖称呼或假洋人感叹：{'、'.join(bad[:4])}", "改用先生/夫人/小姐等自然礼貌称谓与克制反讽，不写假洋人腔。")

    if len(lengths) >= 5:
        lo, hi = VOICE_TARGET_LEN.get(base_voice, (4, 24))
        med = sorted(lengths)[len(lengths) // 2]
        if med < lo * 0.65 or med > hi * 1.6:
            issues.append({"severity": "warning", "code": "STYLE_QUOTA_MISS", "id": "STYLE_QUOTA_MISS", "node_id": "",
                           "message": f"本章对白中位句长 {med} 字明显偏离 {base_voice} 目标区间 {lo}–{hi}（整章分布诊断，非逐句硬卡）。",
                           "suggestion": "抽查 2–3 个偏长/偏碎节点微调，不要机械凑字数。"})
    return issues


def apply_voice_reviews(nodes: list[dict], reviews: list[dict], flagged_ids: set[str], chapter_text: str = "") -> tuple[list[dict], int]:
    """只处理 flagged_ids；绝不改 choice 节点、choices、targetId 或未标记节点。"""
    out = copy.deepcopy(nodes)
    review_map = {str(r.get("node_id")): r for r in (reviews or []) if isinstance(r, dict) and str(r.get("node_id")) in flagged_ids}
    removed_targets: dict[str, str] = {}
    applied = 0
    i = 0
    while i < len(out):
        n = out[i]
        nid = str(n.get("id"))
        r = review_map.get(nid)
        if not r or n.get("type") == "choice":
            i += 1
            continue
        verdict = str(r.get("verdict") or "pass")
        rep = r.get("replacement") if isinstance(r.get("replacement"), dict) else {}
        if verdict == "pass":
            i += 1
            continue
        if verdict == "delete" and len(out) > 2:
            successor = str(out[i + 1].get("id")) if i + 1 < len(out) else ""
            removed_targets[nid] = successor
            out.pop(i)
            applied += 1
            continue
        if verdict in {"rewrite", "move_to_action", "move_to_narration"}:
            new_text = str(rep.get("text") or "").strip()
            if verdict in {"move_to_action", "move_to_narration"}:
                action_txt = str(rep.get("action") or n.get("action") or "").strip()
                cand = new_text or action_txt
                prev_narr = i > 0 and out[i - 1].get("type") == "narration"
                next_narr = i + 1 < len(out) and out[i + 1].get("type") == "narration"
                if cand and not prev_narr and not next_narr:
                    n["type"] = "narration"
                    n["speaker"] = ""
                    n["voice_kind"] = "inner" if verdict == "move_to_narration" and n.get("voice_kind") == "inner" else "narration"
                    n["text"] = cand[:45]
                elif action_txt:
                    n["action"] = action_txt[:30]
                    if new_text and len(new_text) <= 60:
                        n["text"] = new_text
            elif new_text and len(new_text) <= 60:
                n["text"] = new_text
            for key, limit in (("subtext", 80), ("action", 30)):
                if rep.get(key) is not None and str(rep.get(key)).strip():
                    n[key] = str(rep[key]).strip()[:limit]
            if rep.get("expression") in EXPRESSIONS:
                n["expression"] = rep["expression"]
                n.setdefault("direction", {})["expression"] = rep["expression"]
            if rep.get("shot") in SHOTS and n.get("shot") != "cg":
                n["shot"] = rep["shot"]
            n.setdefault("direction", {})["action"] = n.get("action", "")
            if n.get("source_type") == "novel" and _norm_text(n.get("text")) not in _norm_text(chapter_text):
                n["source_type"] = "adaptation"
            applied += 1
        i += 1

    if removed_targets:
        for n in out:
            if n.get("nextId") in removed_targets:
                n["nextId"] = removed_targets[n["nextId"]]
            for c in n.get("choices") or []:
                if c.get("targetId") in removed_targets:
                    c["targetId"] = removed_targets[c["targetId"]]
    return out, applied
