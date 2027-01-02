"""图片提示词确认阶段的分类重算、提示词应用与负向词同步（纯函数为主）。"""
from __future__ import annotations

import copy
from typing import Any

from . import prompt_taxonomy as taxonomy
from . import visual_templates as vt

CHARACTER_SECTIONS = [
    ("canon", "C1 · 核心外貌与身份", "脸型、五官、发型发色、体型、年龄与身份锚点（未改部分锁定模板不变）", "canon_zh", "canon_en"),
    ("wardrobe", "C3 · 服装形制与材质", "服装款式、领袖结构、面料与主色", "wardrobe_zh", "wardrobe_en"),
    ("signature", "C3 · 配饰与标志特征", "标志性配饰、信物或面部标记（没有可留空）", "signature_zh", "signature_en"),
]
BACKGROUND_SECTIONS = [
    ("scene", "B1/B2 · 场景空间与陈设", "建筑结构、空间层次、家具与主要陈设（不出现人物）", "scene_zh", "scene_en"),
    ("materials", "B2 · 材质与表面质感", "木质、石材、金属、织物等材质（用顿号或逗号分隔）", "__materials_zh__", "__materials_en__"),
    ("time", "B4 · 时间/时段", "清晨、正午、黄昏、深夜等", "time", "time_en"),
    ("weather", "B4 · 天气", "晴、雨、雪、雾等", "weather", "weather_en"),
    ("atmosphere", "B4 · 空气与整体氛围", "雾气、尘埃、清冷、压抑等空气感描述", "__atmosphere_zh__", "atmosphere_en"),
]
CG_SECTIONS = [
    ("beat", "剧情瞬间与动作", "这一刻正在发生的关键动作与事件", "beat", "beat"),
    ("emotion", "情绪与张力", "画面人物此刻的情绪状态", "emotion", "emotion"),
    ("composition", "构图与人物关系", "视线、站位、镜头关系与构图意图（不改变画风）", "composition_intent", "composition_intent"),
]

Wardrobe_keys = {"outfit", "outfit color", "material"}
Signature_keys = {"mark", "head accessory", "neck accessory", "hand accessory"}
# 母版立绘基础表情固定 neutral；不同表情由母版改图变体承载，避免基础立绘与标签打架。
MASTER_SKIP_KEYS = {"expression"}


def sections_for(kind: str, facts: dict | None = None, cg_meta: dict | None = None) -> list[dict]:
    facts, cg_meta = facts or {}, cg_meta or {}
    out = []
    if kind == "character":
        defs = CHARACTER_SECTIONS
    elif kind in {"scene", "background"}:
        defs = BACKGROUND_SECTIONS
    else:
        defs = CG_SECTIONS
    for code, label, hint, zk, ek in defs:
        if code == "materials":
            mz = facts.get("materials_zh") or facts.get("materials") or []
            me = facts.get("materials_en") or []
            zh = mz if isinstance(mz, str) else "、".join(str(x) for x in mz if str(x).strip())
            en = me if isinstance(me, str) else ", ".join(str(x) for x in me if str(x).strip())
        elif code == "atmosphere" and kind != "cg":
            zh = str(facts.get("atmosphere_zh") or facts.get("atmosphere") or "")
            en = str(facts.get("atmosphere_en") or "")
        else:
            zh = str(cg_meta.get(zk, "") if kind == "cg" else facts.get(zk, "") or "")
            en = zh if kind == "cg" else str(facts.get(ek, "") or "")
        out.append({"code": code, "label": label, "hint": hint, "zh": zh, "en": en})
    return out


def _append_unique_zh(base: str, extra: str) -> str:
    base = str(base or "").strip()
    extra = str(extra or "").strip()
    if not extra:
        return base
    parts = [p.strip() for p in re_split_zh(extra) if p.strip()]
    fresh = [p for p in parts if p and p not in base]
    if not fresh:
        return base
    return base + ("，" if base else "") + "、".join(fresh)


def re_split_zh(text: str) -> list[str]:
    import re
    return [x for x in re.split(r"[，,、；;]+", text) if str(x).strip()]


def _append_unique_en(base: str, extra: str) -> str:
    base = str(base or "").strip().strip(",")
    extra = str(extra or "").strip().strip(",")
    if not extra:
        return base
    low = base.lower()
    tokens = [t.strip() for t in extra.split(",") if t.strip()]
    fresh = [t for t in tokens if t.lower() not in low]
    return (base + ", " if base else "") + ", ".join(fresh) if fresh else base


def _spec_tags(kind: str, spec: dict) -> dict[str, dict[str, str]]:
    buckets = {"canon": {"zh": "", "en": ""}, "wardrobe": {"zh": "", "en": ""}, "signature": {"zh": "", "en": ""},
               "scene": {"zh": "", "en": ""}}
    field_opts = {key: opts for key, _label, opts in taxonomy.fields(kind)}
    for key, val in (spec or {}).items():
        val = str(val or "").strip()
        if not val or key in MASTER_SKIP_KEYS or not taxonomy.value_allowed_for_asset(kind, key, val):
            continue
        opts = field_opts.get(key, {})
        cn = opts.get(val, val)
        if kind == "character":
            b = "wardrobe" if key in Wardrobe_keys else "signature" if key in Signature_keys else "canon"
        else:
            b = "scene"
        parts = [x for x in str(buckets[b]["zh"] or "").split("、") if x] + ([str(cn)] if str(cn) and str(cn) not in buckets[b]["zh"] else [])
        buckets[b]["zh"] = "、".join(dict.fromkeys(parts))
        buckets[b]["en"] = _append_unique_en(buckets[b]["en"], val)
    return buckets


def _clean_spec(kind: str, base: dict | None, incoming: dict | None) -> dict:
    merged = dict(base or {})
    if isinstance(incoming, dict):
        for k, v in incoming.items():
            merged[str(k)] = v
    norm = taxonomy.normalize(kind, merged)
    return {k: v for k, v in norm.items() if v or k in merged}


def rebuild_item_prompt(item: dict, category_edits: dict | None = None, spec: dict | None = None,
                        provider_kind: str = "") -> dict:
    """把分类槽位改动与三级分类字段改动真正写回最终中英文提示词。"""
    import re as _re
    kind = str(item.get("kind") or "character")
    tid = item.get("template_id") or "T1"
    if isinstance(tid, str):
        tid = vt.normalize_template_id(tid) or "T1"
    light_spec = item.get("lightSpec") or None
    cleaned_edits = category_edits if isinstance(category_edits, dict) else {}
    if kind == "character":
        facts = copy.deepcopy(item.get("facts") or {})
        cmap = {c: (zk, ek) for c, _l, _h, zk, ek in CHARACTER_SECTIONS}
        for code, val in cleaned_edits.items():
            if code not in cmap or not isinstance(val, dict):
                continue
            zk, ek = cmap[code]
            if val.get("zh") is not None:
                facts[zk] = str(val.get("zh") or "").strip()
            if val.get("en") is not None:
                facts[ek] = str(val.get("en") or "").strip()
        cspec = _clean_spec("character", item.get("spec"), spec)
        buckets = _spec_tags("character", cspec)
        facts["canon_zh"] = _append_unique_zh(facts.get("canon_zh", ""), buckets["canon"]["zh"])
        facts["canon_en"] = _append_unique_en(facts.get("canon_en", ""), buckets["canon"]["en"])
        facts["wardrobe_zh"] = _append_unique_zh(facts.get("wardrobe_zh", ""), buckets["wardrobe"]["zh"])
        facts["wardrobe_en"] = _append_unique_en(facts.get("wardrobe_en", ""), buckets["wardrobe"]["en"])
        facts["signature_zh"] = _append_unique_zh(facts.get("signature_zh", ""), buckets["signature"]["zh"])
        facts["signature_en"] = _append_unique_en(facts.get("signature_en", ""), buckets["signature"]["en"])
        char_arg = {"name": item.get("name", ""), "appearance": "", "age": facts.get("age_band", "")}
        p_zh = vt.build_character_prompt(tid, char_arg, facts, lang="zh", light_spec=light_spec)
        p_en = vt.build_character_prompt(tid, char_arg, facts, lang="en", light_spec=light_spec)
        new_spec = cspec
        new_sections = sections_for("character", facts)

    elif kind in {"scene", "background"}:
        facts = copy.deepcopy(item.get("facts") or {})
        cmap = {c: (zk, ek) for c, _l, _h, zk, ek in BACKGROUND_SECTIONS}
        for code, val in cleaned_edits.items():
            if code not in cmap or not isinstance(val, dict):
                continue
            zk, ek = cmap[code]
            ztext, etext = str(val.get("zh") or "").strip(), str(val.get("en") or "").strip()
            if code == "materials":
                facts["materials"] = [x.strip() for x in re_split_zh(ztext)] if ztext else []
                facts["materials_en"] = [x.strip() for x in etext.split(",") if x.strip()] if etext else []
            elif code == "atmosphere":
                if val.get("zh") is not None:
                    facts["atmosphere_zh"] = facts["atmosphere"] = ztext
                if val.get("en") is not None:
                    facts["atmosphere_en"] = etext
            else:
                if val.get("zh") is not None:
                    facts[zk] = ztext
                if val.get("en") is not None:
                    facts[ek] = etext
        bspec = _clean_spec("background", item.get("spec"), spec)
        bspec = {k: v for k, v in bspec.items() if taxonomy.value_allowed_for_asset("background", k, v)}
        buckets = _spec_tags("background", bspec)
        facts["scene_zh"] = _append_unique_zh(facts.get("scene_zh", ""), buckets["scene"]["zh"])
        facts["scene_en"] = _append_unique_en(facts.get("scene_en", ""), buckets["scene"]["en"])
        facts["_taxonomy_spec"] = bspec
        p_zh, _ = vt.build_background_prompt(tid, {"name": item.get("name", ""), "description": ""}, facts, lang="zh", light_spec=light_spec)
        p_en, _ = vt.build_background_prompt(tid, {"name": item.get("name", ""), "description": ""}, facts, lang="en", light_spec=light_spec)
        new_spec = bspec
        new_sections = sections_for("background", facts)

    else:
        meta = copy.deepcopy(item.get("cg_meta") or {})
        for code, _l, _h, mk, _ek in CG_SECTIONS:
            val = cleaned_edits.get(code)
            if isinstance(val, dict) and val.get("zh") is not None:
                meta[mk] = str(val.get("zh") or "").strip()
            elif isinstance(val, str):
                meta[mk] = val.strip()
        names = list(meta.get("characters") or [])
        char_brief = item.get("characters_brief") or [{"name": n} for n in names]
        facts_map = item.get("char_facts_for_cast") or {}
        p_zh = vt.build_cg_prompt(tid, meta, char_brief, facts_map, lang="zh", light_spec=light_spec)
        p_en = vt.build_cg_prompt(tid, meta, char_brief, facts_map, lang="en", light_spec=light_spec)
        new_spec = {}
        new_sections = sections_for("cg", {}, meta)

    primary = p_en if (provider_kind or item.get("provider") or "") == "local_comfyui" or item.get("prompt_lang") == "en" else p_zh
    # 若原本主提示词为英文（含本地标记）则保持英文主提示词
    if str(item.get("prompt") or "").lstrip().startswith("[STYLE]"):
        primary = p_en
    return {"prompt": primary, "prompt_zh": p_zh, "prompt_cn": p_zh, "prompt_en": p_en,
            "spec": new_spec, "sections": new_sections}


def apply_item_decisions(plan: list, items: list) -> list:
    """把弹窗提交的主提示词、中文参考、负向词与分类记录写回 art_plan（原地与返回值一致）。"""
    import copy as _copy
    out = [_copy.deepcopy(x) for x in (plan or [])]
    by_id = {str(it.get("id")): it for it in (items or []) if isinstance(it, dict) and it.get("id")}
    for p in out:
        incoming = by_id.get(str(p.get("id")))
        if not incoming:
            continue
        prompt = str(incoming.get("prompt") or "").strip()
        orig_prompt = str(p.get("prompt") or "").strip()
        if prompt and prompt != orig_prompt:
            p["prompt"] = prompt
            p["prompt_cn"] = str(incoming.get("prompt_cn") or p.get("prompt_cn") or prompt)
            p["edited"] = True
        elif prompt:
            p["prompt"] = prompt
        if incoming.get("prompt_cn") is not None and str(incoming.get("prompt_cn")).strip():
            p["prompt_cn"] = str(incoming.get("prompt_cn")).strip()
        if incoming.get("negative") is not None and str(incoming.get("negative")).strip() != str(p.get("negative") or "").strip():
            p["negative"] = str(incoming.get("negative") or "").strip()
            p["negative_edited"] = True
            p["edited"] = True
        if isinstance(incoming.get("spec"), dict) and incoming.get("spec"):
            p["spec"] = _clean_spec(p.get("kind", "character"), p.get("spec"), incoming["spec"])
            p["taxonomy"] = taxonomy.breakdown("character" if p.get("kind") == "character" else "background", p["spec"]) if p.get("kind") != "cg" else []
        if isinstance(incoming.get("category_edits"), dict) and incoming.get("category_edits"):
            p["category_edits"] = incoming["category_edits"]
    return out