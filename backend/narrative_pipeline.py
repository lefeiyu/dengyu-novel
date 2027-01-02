"""整书 Canon 与分阶段台词编排（与 ai_pipeline 的 LLM 客户端解耦，便于离线测试）。"""
from __future__ import annotations

import copy
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Callable

from . import dialogue_templates as dt
from . import visual_pipeline as vp

LLMFn = Callable[..., str]
ParseFn = Callable[..., dict]


def _is_fatal_llm_error(exc: Any) -> bool:
    """鉴权失败、欠费/余额不足属于致命错误：立即停跑，绝不能用空兜底继续烧下游图片钱。"""
    status = getattr(exc, "status_code", None)
    if status in (401, 402, 403):
        return True
    msg = str(exc or "").lower()
    keys = ("insufficient balance", "insufficient_quota", "insufficient quota", "insufficient funds",
            "余额不足", "欠费", "arrears", "billing", "authenticationerror", "api key format",
            "invalid api key", "error code: 401", "error code: 402", "充值后", "账户余额")
    return any(k in msg for k in keys)

NODE_CONTRACT_RULES = """【节点输出契约（必须严格遵守）】
顶层 JSON：{"nodes":[...],"needs_context":[],"struct_change_request":null}。只写当前这一个场景，不要写其他场景，不要解释。
每个 node 字段：
- id：本场景内唯一短 ID（如 n1、n2）；type：scene|narration|dialogue|choice|ending（内心声部用 narration 并设 voice_kind="inner"、speaker=""，不要混进外部对白 speaker）。
- speaker（dialogue 必填人物名，旁白填空）、voice_family（本作品锁定基础声线）、text。
- intent（这句话想让对方做什么/相信什么/感受什么）、tactic（试探/转移/加压/安抚/威胁/回避/让步等）、subtext（潜台词；非关键句可空，关键节拍必须非空且不能与 text 同义）。
- emotion（内部情绪描述，不直接写进 text）、expression（只能 neutral|happy|sad|angry|surprised|worried）、action（<=30字可演动作，无则空）、shot（establishing|medium|close|insert|cg，非必要不用 cg）。
- focus（当前焦点人物；dialogue 必须与 speaker 一致，纯空镜旁白填空）、scene_id（原样使用输入 Scene Card 的 scene_id）、scene_name（当前地点）、beat_id（必须来自输入 Beat Sheet 的 beat_id）。
- function（establish|action|dialogue|reveal|choice|transition|cliffhanger）、source_type（novel|adaptation|ai_interaction）、source_quote（只有 source_type=novel 时才填，且必须逐字照抄输入 Beat/场景原著片段中的短句<=45字；否则填空字符串并用 adaptation/ai_interaction）。
- choices：非 choice 节点为 []；choice 节点为 [{"id":"c1","text":"<=16字动作/话语/态度","targetId":"本场景内某个反馈节点的 id","conditions":{"requiresFlags":[],"forbiddenFlags":[]},"effects":{"setFlags":[],"clearFlags":[]}}]，可另加 choice_kind=expressive|consequential。
【可读性与舞台硬规则】
1. dialogue 绝对不超过 60 字，尽量落在声线目标区间；narration 建议 <=35 字、绝对不超过 45 字；scene 节点 text <=12 字。
2. 绝不连续两个 narration；长发言拆成“发言 → 对方表情/动作/反应镜头或回应 → 再发言”，不要靠机械断句。
3. text 里禁止括号舞台说明（动作写进 action）、禁止外层引号、禁止“我心里很难过”式深层自白（除非 allowed_confession）、禁止作者旁白混进台词。
4. 每个 dialogue 节点都要有非空 intent 和 tactic；关键冲突/翻面/揭示/选择节点的 subtext 要与表面话语有区分。
5. choice 默认 2–3 项，选项用动作、话语、沉默或立场表达，不要全写“我想……”；每个选项的 targetId 必须指向本场景内不同的即时反馈节点 id，且这些反馈节点真实包含在返回 nodes 中（随后再自然汇合）。
6. 非 CG 一个 focus 发言者；close 每场最多 2 次且不连续；shot=cg 全章最多 1 个高潮同框。
"""


def _safe_list(val: Any) -> list:
    return list(val) if isinstance(val, (list, tuple)) else []


def clean_scene_location(loc: Any) -> str:
    """分场地点取核心短地点名：去掉分号后拼接的陈设清单，避免一长串导致轨道匹配不到背景。"""
    raw = str(loc or "").strip()
    if not raw:
        return "主场景"
    first = re.split(r"[；;\n]+", raw)[0].strip()
    first = re.sub(r"^(室内|室外|地点|场景)[:：]", "", first).strip()
    if len(first) > 14 and "的" in first:
        tail = first.split("的")[-1].strip()
        if 2 <= len(tail) <= 10:
            first = tail
    return first[:16] or "主场景"


def _norm_quote(s: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:'\"“”‘’（）()【】\[\]—…-]+", "", str(s or ""))


def _local_digest(ch: dict) -> dict:
    text = ch.get("text") or ""
    quotes = [m.group(1) for m in re.finditer(r"[“「『]([^”」』\n]{2,45})[”」』]", text) if m.group(1).strip()]
    excerpt = (text[:650] + " …… " + text[max(0, len(text)//2 - 250):len(text)//2 + 250] + " …… " + text[-650:]).strip()
    return {
        "summary": f"{ch.get('title','')}：原文开头/中段/结尾摘录，{excerpt[:500]}",
        "events": [], "characters": [], "locations": [],
        "sample_lines": quotes[:8], "excerpt": excerpt[:1800],
    }


def collect_chapter_extracts(llm_call: LLMFn, parse_json: ParseFn, all_chapters: list[dict], scope: str,
                             progress_cb: Callable[[str, str, int], None] | None = None,
                             extract_cache: dict | None = None,
                             on_extract_done: Callable[[dict], None] | None = None) -> list[dict]:
    """逐章细抽取 + 首章试读时对大书后段做分批全书阅读，避免只读第一章或逐章慢读全本。"""
    extract_prompt_tail = (
        '"voice_shift":"不同压力下的语气变化","deep_clues":{"mask":"","want":"","wound_hint":""},'
        '"speech_quotes":["最能体现此人说话方式的原文台词短句"]}],"locations":[{"name":"","description":"","visual_features":"","time_or_weather":"","era_or_architecture":""}],'
        '"events":[{"event":"","cause":"","result":"","characters":[],"chapter":""}],"summary":"本章核心因果与人物状态变化","era":"","region":"","culture_tradition":"中国/西方/混合等叙事传统","narrative_voice":"叙述者口吻"}\n'
    )

    def one_extract(ch: dict, idx: int) -> dict:
        prompt = (
            '请分析下面小说章节，严格只提取原文明确支持的信息，不编造。输出 JSON：'
            '{"characters":[{"name":"","role":"","age":"","pronouns":"","appearance":"","personality":"","background":"","goals":"","secrets":"",'
            '"relations":[{"target":"","relation":""}],"voice":"","voice_profile":{"speech_length":"","vocabulary":"","address_forms":[],"avoid_words":[],"signature_action":""},'
            '"sample_lines":[""],"evidence":[{"quote":"原文短句","chapter":"' + ch["title"] + '"}],'
            + extract_prompt_tail
            + f'章节序号：{idx + 1}\n章节：{ch["title"]}\n正文：\n{ch["text"][:45000]}'
        )
        data = parse_json(llm_call("story", "你是严谨的长篇小说分析师。只输出 JSON，不编造。", prompt, 0.15, stage_key="extract"), stage=f"Agent 1 章节分析：{ch['title']}")
        return _coerce_extract(data, ch)

    extracts: list[dict | None] = [None] * len(all_chapters)
    cache = extract_cache if extract_cache is not None else {}

    def cached_one(idx: int, ch: dict) -> dict:
        ck = str(idx)
        if ck in cache and isinstance(cache[ck], dict):
            return cache[ck]
        try:
            res = one_extract(ch, idx)
        except Exception as exc:
            if _is_fatal_llm_error(exc):
                raise RuntimeError(f"小说资料抽取因 API 鉴权/余额问题中断，已停止扣费；请处理后点「重试」继续：{str(exc)[:180]}") from exc
            res = _local_digest(ch)
        cache[ck] = res
        if on_extract_done:
            on_extract_done(cache)
        return res

    if scope != "first" or len(all_chapters) <= 30:
        todo = list(enumerate(all_chapters))
        for k, (idx, ch) in enumerate(todo):
            extracts[idx] = cached_one(idx, ch)
            if progress_cb:
                progress_cb("agent1", f"Agent 1 正在阅读原著（{k + 1}/{len(todo)}）", 10 + int(18 * (k + 1) / max(1, len(todo))))
    else:
        front = list(enumerate(all_chapters[:3]))
        for k, (idx, ch) in enumerate(front):
            extracts[idx] = cached_one(idx, ch)
            if progress_cb:
                progress_cb("agent1", f"Agent 1 正在精读开篇（{k + 1}/{len(front)}）", 10 + k)
        bundles, cur, cur_chars = [], [], 0
        for idx in range(len(front), len(all_chapters)):
            item = _local_digest(all_chapters[idx])
            item.update({"chapter": idx + 1, "title": all_chapters[idx]["title"]})
            size = len(item.get("excerpt", "")) + 300
            if cur and cur_chars + size > 32000:
                bundles.append(cur)
                cur, cur_chars = [], 0
            cur.append(item)
            cur_chars += size
        if cur:
            bundles.append(cur)
        for bi, bundle in enumerate(bundles):
            if all(str(int(it["chapter"]) - 1) in cache for it in bundle):
                for item in bundle:
                    extracts[int(item["chapter"]) - 1] = cache[str(int(item["chapter"]) - 1)]
                continue
            prompt = (
                "以下是同一本书按顺序排列的多章原文摘录与原文台词句。请为每一章输出简明但具体的全书阅读摘要，识别跨章伏笔埋设、"
                "人物性格后显线索、秘密知情者与叙述语调。输出 JSON：{\"chapters\":[{\"chapter\":序号,\"title\":\"\",\"summary\":\"\","
                "\"events\":[{\"event\":\"\",\"cause\":\"\",\"result\":\"\",\"characters\":[]}],\"characters\":[{\"name\":\"\",\"personality\":\"\",\"goals\":\"\",\"secrets\":\"\",\"voice\":\"\",\"sample_lines\":[]}],\"locations\":[],\"quotes\":[]}]}。不得编造摘录没有的事实。\n"
                + json.dumps(bundle, ensure_ascii=False)
            )
            data = {}
            try:
                data = parse_json(llm_call("story", "你是长篇小说整书阅读编辑，只输出 JSON。", prompt, 0.15, stage_key="extract"), stage=f"Agent 1 全书分批阅读 {bi + 1}")
            except Exception as exc:
                if _is_fatal_llm_error(exc):
                    raise RuntimeError(f"全书分批阅读因 API 鉴权/余额问题中断，已停止扣费；请点「重试」继续：{str(exc)[:180]}") from exc
                data = {}
            rows = data.get("chapters") if isinstance(data, dict) else None
            row_map = {}
            for r in (rows or []):
                if isinstance(r, dict):
                    row_map[_to_idx(r.get("chapter"))] = r
            for item in bundle:
                chno = int(item["chapter"])
                src = row_map.get(chno) or next((r for r in (rows or []) if isinstance(r, dict) and r.get("title") == item["title"]), None)
                if isinstance(src, dict):
                    merged = dict(_local_digest(all_chapters[chno - 1]))
                    merged.update(src)
                    extracts[chno - 1] = _coerce_extract(merged, all_chapters[chno - 1])
                else:
                    extracts[chno - 1] = _coerce_extract(item, all_chapters[chno - 1])
                cache[str(chno - 1)] = extracts[chno - 1]
            if on_extract_done:
                on_extract_done(cache)
            if progress_cb:
                progress_cb("agent1", f"Agent 1 正在分批阅读后文全书（{bi + 1}/{len(bundles)} 批）", 14 + int(14 * (bi + 1) / len(bundles)))
    return [e if isinstance(e, dict) else _local_digest(all_chapters[i]) for i, e in enumerate(extracts)]


def _to_idx(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        m = re.search(r"\d+", str(v or ""))
        return int(m.group(0)) if m else 0


def _coerce_extract(data: Any, ch: dict) -> dict:
    data = data if isinstance(data, dict) else {}
    base = _local_digest(ch)
    out = dict(base)
    out.update(data)
    for key in ("characters", "locations", "events", "sample_lines"):
        if not isinstance(out.get(key), list):
            out[key] = []
    if not isinstance(out.get("summary"), str):
        out["summary"] = str(out.get("summary") or "")
    return out

def build_book_canon(llm_call: LLMFn, parse_json: ParseFn, all_chapters: list[dict], extracts: list[dict],
                     bible: dict, options: dict, work_id: int, job_id: str, base_dir: Path) -> dict:
    total = max(1, len(all_chapters))
    payload = None
    for budget_chars in (90000, 72000, 56000):
        summaries, excerpts = [], []
        sum_cap = max(90, min(320, int((budget_chars * 0.58) / total)))
        per_excerpt = max(160, min(1800, int((budget_chars * 0.36) / total)))
        for i, (ch, ex) in enumerate(zip(all_chapters, extracts)):
            ev_list = []
            for ev in _safe_list(ex.get("events"))[:4]:
                if isinstance(ev, dict):
                    ev_list.append(str(ev.get("event") or ev.get("text") or "")[:60])
                elif str(ev).strip():
                    ev_list.append(str(ev)[:60])
            char_briefs = []
            for c in _safe_list(ex.get("characters"))[:8]:
                if isinstance(c, dict) and c.get("name"):
                    char_briefs.append(f"{c.get('name')}:{str(c.get('goals') or c.get('personality') or '')[:28]}")
            summaries.append({
                "c": i + 1, "t": str(ch.get("title") or "")[:30], "s": str(ex.get("summary") or "")[:sum_cap],
                "e": ev_list, "p": char_briefs,
                "nv": str(ex.get("narrative_voice") or ex.get("culture_tradition") or "")[:40],
            })
            text = ch.get("text") or ""
            if len(text) <= per_excerpt:
                snippet = text
            else:
                snippet = text[:int(per_excerpt * 0.65)] + "……" + text[-int(per_excerpt * 0.35):]
            excerpts.append({"c": i + 1, "ex": snippet, "q": [str(q)[:45] for q in _safe_list(ex.get("sample_lines"))[:4]]})
        payload = {
            "book_title": (bible or {}).get("title") or "", "adaptation_mode": options.get("adaptation", "faithful"),
            "scope": options.get("scope", "first"),
            "author_constraints": (
                "先读完整本书再判断人物深层、arc、伏笔与声线。输出务必紧凑：优先完整保留 casting、seeds、relationships、world_lexicon；"
                "characters 聚焦不超过 32 位核心与重要有名角色（其余有名角色代码会从 bible 自动补齐），每人 arc 只写 3–6 个关键阶段、"
                "source_quote 每条<=18字。后续才显露的性格写入 arc 与 voice_shift；c=章节序号。"
            ),
            "book_chapter_summaries": summaries, "selected_source_quotes": excerpts,
            "story_bible_hint": {k: bible.get(k) for k in ("era", "region", "tone", "genre", "overall_summary") if isinstance(bible, dict)},
        }
        if len(json.dumps(payload, ensure_ascii=False)) <= budget_chars + 12000:
            break
    # 硬兜底：若章节极多导致仍超预算，按比例抽稀 excerpt 而绝不抽掉章节摘要。
    raw_payload = json.dumps(payload, ensure_ascii=False)
    while len(raw_payload) > 98000 and any(len(x.get("ex", "")) > 160 for x in payload["selected_source_quotes"]):
        for x in payload["selected_source_quotes"]:
            x["ex"] = x.get("ex", "")[:160]
            x["q"] = x.get("q", [])[:2]
        raw_payload = json.dumps(payload, ensure_ascii=False)
    user_prompt = json.dumps(payload, ensure_ascii=False)
    canon_data = {}
    last_err = None
    for attempt in range(2):
        try:
            suffix = "" if attempt == 0 else "\n注意：上一次输出解析失败或 characters 为空，请输出精简、合法、字段完整的 JSON，优先保证人物深层/声线/arc、seeds 与 casting。"
            canon_data = parse_json(
                llm_call("book_architect", dt.system_prompt("book_architect"), user_prompt + suffix, 0.2, stage_key="book_canon"),
                stage="整书 Book Canon",
            )
            if canon_data.get("characters") or canon_data.get("book"):
                last_err = None
                break
        except Exception as exc:
            last_err = exc
            if _is_fatal_llm_error(exc):
                raise RuntimeError(f"整书 Book Canon 因 API 鉴权/余额问题中断，已停止扣费；请点「重试」继续：{str(exc)[:180]}") from exc
            canon_data = {}
    canon = dt.normalize_book_canon(canon_data, bible, all_chapters, options.get("adaptation", "faithful"))
    if last_err and not canon_data:
        canon["uncertainties"] = list(canon.get("uncertainties") or []) + [f"Book Canon 模型输出未完成，已用 bible 确定性补齐基础人物卡：{str(last_err)[:120]}"]
    # 用 bible 中更完整的原著声音样本/外貌/关系补齐同名 Canon 人物，供声线卡取用。
    bible_chars = {c.get("name"): c for c in (bible.get("characters") or []) if isinstance(c, dict) and c.get("name")}
    for c in canon.get("characters", []):
        bc = bible_chars.get(c.get("name")) or {}
        cv = c.get("voice") if isinstance(c.get("voice"), dict) else {}
        if not cv.get("sample_evidence"):
            cv["sample_evidence"] = (bc.get("sample_lines") or [])[:3]
        c["voice"] = cv
    try:
        folder = Path(base_dir) / "narrative_canon"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"work{work_id}_{job_id}.json").write_text(json.dumps(canon, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return canon


def _normalize_architecture(data: dict, ch: dict, chapter_number: int, style: dict) -> tuple[dict, list[dict]]:
    raw_contract = data.get("chapter_contract") if isinstance(data.get("chapter_contract"), dict) else {}
    contract = {
        "chapter": chapter_number, "title": str(raw_contract.get("title") or ch.get("title") or ""),
        "function": str(raw_contract.get("function") or "推动本章原著因果并改变人物信息/关系状态"),
        "pov": str(raw_contract.get("pov") or ""), "time": str(raw_contract.get("time") or ""),
        "entry_state": str(raw_contract.get("entry_state") or ""), "exit_state": str(raw_contract.get("exit_state") or ""),
        "dominant_question": str(raw_contract.get("dominant_question") or ""),
        "must_cover_events": _safe_list(raw_contract.get("must_cover_events")),
        "must_preserve": _safe_list(raw_contract.get("must_preserve")),
        "must_reveal": _safe_list(raw_contract.get("must_reveal")), "may_hint": _safe_list(raw_contract.get("may_hint")),
        "must_hide": _safe_list(raw_contract.get("must_hide")),
        "seed_actions": [x for x in _safe_list(raw_contract.get("seed_actions")) if isinstance(x, dict)],
        "character_states": _safe_list(raw_contract.get("character_states")),
        "relationship_states": _safe_list(raw_contract.get("relationship_states")),
        "allowed_confession": raw_contract.get("allowed_confession") if isinstance(raw_contract.get("allowed_confession"), (list, bool)) else [],
        "choice_points": [x for x in _safe_list(raw_contract.get("choice_points")) if isinstance(x, dict)],
        "ending_condition": str(raw_contract.get("ending_condition") or ""),
    }
    raw_scenes = [s for s in _safe_list(data.get("scenes")) if isinstance(s, dict)]
    scenes = []
    used_sids = set()
    beat_counter = 0
    carriers = {"action", "object", "sound", "silence", "narration", "dialogue_intent"}
    for si, raw in enumerate(raw_scenes[:14]):
        sid = str(raw.get("scene_id") or f"S{si + 1}")
        if sid in used_sids:
            sid = f"S{si + 1}_{uuid.uuid4().hex[:3]}"
        used_sids.add(sid)
        scene = {
            "scene_id": sid, "order": si + 1, "location": clean_scene_location(raw.get("location") or raw.get("scene_name")),
            "time": str(raw.get("time") or ""), "pov": str(raw.get("pov") or contract.get("pov") or ""),
            "cast": [str(x) for x in _safe_list(raw.get("cast")) if str(x).strip()],
            "goal": str(raw.get("goal") or raw.get("purpose") or ""), "obstacle": str(raw.get("obstacle") or ""),
            "turn": str(raw.get("turn") or raw.get("exit_hook") or ""),
            "purpose": str(raw.get("purpose") or raw.get("goal") or contract.get("function") or ""),
            "entry_emotion": str(raw.get("entry_emotion") or ""), "exit_emotion": str(raw.get("exit_emotion") or ""),
            "engine": raw.get("engine") if raw.get("engine") in dt.ENGINES else style.get("engine"),
            "knowledge_state": raw.get("knowledge_state") if isinstance(raw.get("knowledge_state"), dict) else {},
            "beats": [],
        }
        raw_beats = [b for b in _safe_list(raw.get("beats")) if isinstance(b, dict)]
        if not raw_beats:
            # 兼容旧格式/降级分场：dialogue_beats 只是意图概述，不当作最终台词。
            labels = _safe_list(raw.get("dialogue_beats")) or [scene["goal"] or "建立场面目标", scene["obstacle"] or "阻力出现", scene["turn"] or "局面变化"]
            raw_beats = [{"function": str(lb), "carrier": "dialogue_intent", "info_change": str(lb)} for lb in labels if str(lb).strip()]
        for bi, b in enumerate(raw_beats[:20]):
            beat_counter += 1
            bid = str(b.get("beat_id") or f"B{beat_counter}")
            if any(bb.get("beat_id") == bid for sc in scenes for bb in sc["beats"]):
                bid = f"B{beat_counter}_{bi + 1}"
            scene["beats"].append({
                "beat_id": bid, "function": str(b.get("function") or b.get("dialogue_job") or f"推进 {si + 1}-{bi + 1}"),
                "carrier": b.get("carrier") if b.get("carrier") in carriers else "dialogue_intent",
                "source_type": b.get("source_type") if b.get("source_type") in {"novel", "adaptation", "ai_interaction"} else "adaptation",
                "source_quote": str(b.get("source_quote") or b.get("source_evidence") or "")[:50],
                "conflict": str(b.get("conflict") or b.get("obstacle") or scene["obstacle"] or ""),
                "info_change": str(b.get("info_change") or b.get("info") or ""),
                "relationship_change": str(b.get("relationship_change") or ""),
                "must_not_say": _safe_list(b.get("must_not_say")),
                "allowed_confession": bool(b.get("allowed_confession", False)),
            })
        scenes.append(scene)

    cps = contract["choice_points"]
    for ci, cp in enumerate(cps):
        cp["id"] = str(cp.get("id") or f"CP{ci + 1}")
        cp["kind"] = cp.get("kind") if cp.get("kind") in {"expressive", "consequential"} else "expressive"
        target_scene = str(cp.get("scene_id") or "")
        if target_scene not in used_sids:
            cp["scene_id"] = scenes[ci % len(scenes)]["scene_id"] if scenes else "S1"
    return contract, scenes


def _scene_plan_out(scenes: list[dict], contract: dict) -> list[dict]:
    out = []
    for sc in scenes:
        beats = sc.get("beats") or []
        out.append({
            "scene_id": sc["scene_id"], "order": sc["order"], "location": sc["location"], "time": sc["time"],
            "purpose": sc.get("purpose") or sc["goal"], "goal": sc["goal"], "obstacle": sc["obstacle"], "turn": sc["turn"],
            "event_ids": [b["beat_id"] for b in beats], "cast": sc["cast"],
            "opening_image": next((b.get("info_change") for b in beats[:1] if b.get("info_change")), sc.get("entry_emotion") or sc["location"]),
            "actions": [b.get("function") for b in beats if b.get("carrier") == "action"][:6],
            "dialogue_beats": [f"{b.get('function')}（意图层概述，非台词）" for b in beats][:12],
            "essential_information": contract.get("must_reveal", [])[:6],
            "compress_or_omit": [], "exit_hook": sc["turn"], "engine": sc.get("engine"), "beats": beats,
        })
    return out

def _clean_dialogue_surface(text: str, action: str) -> tuple[str, str]:
    t = str(text or "").strip()
    acts = []
    while True:
        m = re.match(r"^[（(]([^）)]{1,40})[）)]\s*", t)
        if not m:
            break
        acts.append(m.group(1).strip())
        t = t[m.end():].strip()
    m2 = re.search(r"\s*[（(]([^（）()]{1,40})[）)]$", t)
    if m2:
        acts.append(m2.group(1).strip())
        t = t[:m2.start()].strip()
    if len(t) >= 4 and ((t[0] == "“" and t[-1] == "”") or (t[0] == '"' and t[-1] == '"')):
        t = t[1:-1].strip()
    if acts and not str(action or "").strip():
        action = "、".join(acts)[:30]
    return t, action


def _merge_short_adjacent_narrations(nodes: list[dict]) -> tuple[list[dict], int]:
    nodes = [dict(n) for n in nodes]
    merged_count = 0
    i = 0
    redirects = {}
    while i + 1 < len(nodes):
        a, b = nodes[i], nodes[i + 1]
        if a.get("type") == "narration" and b.get("type") == "narration" and str(a.get("scene_id") or "") == str(b.get("scene_id") or ""):
            ta, tb = str(a.get("text") or "").strip(), str(b.get("text") or "").strip()
            if not ta or ta[-1:] in "。！？!?；;":
                cand = ta + tb
            else:
                cand = ta + "，" + tb
            if len(cand) <= 45:
                a["text"] = cand
                if len(str(a.get("subtext") or "")) < len(str(b.get("subtext") or "")):
                    a["subtext"] = b.get("subtext", "")
                redirects[str(b.get("id"))] = str(a.get("id"))
                nodes.pop(i + 1)
                merged_count += 1
                continue
        i += 1
    if redirects:
        ids = {str(n.get("id")) for n in nodes}
        for n in nodes:
            if str(n.get("nextId") or "") in redirects:
                target = redirects[str(n.get("nextId"))]
                n["nextId"] = target if target != n.get("id") else ""
            for c in n.get("choices") or []:
                if str(c.get("targetId") or "") in redirects:
                    target = redirects[str(c.get("targetId"))]
                    if target and target in ids and target != n.get("id"):
                        c["targetId"] = target
    return nodes, merged_count


def _assemble_chapter_nodes(blocks: list[tuple[dict, list[dict]]], ch: dict, contract: dict,
                            style: dict, norm_notes: list[str]) -> list[dict]:
    prepared = []
    used_ids = set()
    norm_chapter = _norm_quote(ch.get("text") or "")
    downgraded = 0
    for bi, (scene, raw_nodes) in enumerate(blocks):
        local_map = {}
        local_block = []
        scene_beat_ids = {b["beat_id"] for b in scene.get("beats") or []}
        default_beat = next(iter(scene_beat_ids), "")
        beat_lookup = {b["beat_id"]: b for b in scene.get("beats") or []}
        for ri, raw in enumerate(raw_nodes):
            if not isinstance(raw, dict):
                continue
            n = dict(raw)
            old_id = str(n.get("id") or f"n{ri + 1}")
            safe_local = re.sub(r"[^0-9A-Za-z_-]", "_", old_id)[:28] or f"n{ri + 1}"
            gid = f"s{scene.get('order', bi + 1)}_{safe_local}"
            while gid in used_ids:
                gid += "_x"
            used_ids.add(gid)
            local_map.setdefault(old_id, gid)
            typ = str(n.get("type") or "dialogue")
            voice_kind = str(n.get("voice_kind") or "")
            if typ in {"inner_voice", "inner"} or (voice_kind == "inner" and typ != "dialogue"):
                typ, voice_kind, n["speaker"] = "narration", "inner", ""
            if typ not in {"scene", "narration", "dialogue", "choice", "ending"}:
                typ = "narration"
            text, action = _clean_dialogue_surface(n.get("text", ""), n.get("action", ""))
            if typ == "scene":
                text = text[:12]
            speaker = str(n.get("speaker") or "").strip()
            if typ == "dialogue" and not speaker and len(scene.get("cast") or []) == 1:
                speaker = scene["cast"][0]
            if typ != "dialogue" and voice_kind != "inner":
                speaker = "" if typ in {"scene", "choice"} else speaker
            src_type = n.get("source_type") if n.get("source_type") in {"novel", "adaptation", "ai_interaction"} else "adaptation"
            src_quote = str(n.get("source_quote") or "")[:50]
            if src_type == "novel" and (len(_norm_quote(src_quote)) < 3 or _norm_quote(src_quote) not in norm_chapter):
                src_type, src_quote = "adaptation", ""
                downgraded += 1
            beat_id = str(n.get("beat_id") or "")
            if beat_id not in scene_beat_ids:
                beat_id = default_beat
            beat = beat_lookup.get(beat_id) or {}
            default_func = {"scene": "establish", "narration": "action", "dialogue": "dialogue", "choice": "choice", "ending": "cliffhanger"}.get(typ, "dialogue")
            func = str(n.get("function") or default_func)
            if func not in {"establish", "action", "dialogue", "reveal", "choice", "transition", "cliffhanger"}:
                func = default_func
            choices = []
            for ci, c in enumerate(_safe_list(n.get("choices"))):
                if isinstance(c, dict):
                    choices.append({
                        "id": str(c.get("id") or f"c{ci + 1}"), "text": str(c.get("text") or "").strip()[:24],
                        "targetId": str(c.get("targetId") or ""),
                        "conditions": c.get("conditions") if isinstance(c.get("conditions"), dict) else {"requiresFlags": [], "forbiddenFlags": []},
                        "effects": c.get("effects") if isinstance(c.get("effects"), dict) else {"setFlags": [], "clearFlags": []},
                    })
            focus = speaker if typ == "dialogue" and speaker else str(n.get("focus") or "")
            if typ == "scene":
                focus = ""
            old_dir = n.get("direction") if isinstance(n.get("direction"), dict) else {}
            clean = {
                **n, "id": gid, "type": typ, "speaker": speaker, "text": text, "action": str(action or "")[:30],
                "scene_id": scene["scene_id"], "scene_name": scene["location"],
                "direction": {**old_dir, "background": scene["location"]},
                "beat_id": beat_id, "function": func, "voice_family": str(n.get("voice_family") or style.get("voice_family")),
                "intent": str(n.get("intent") or "").strip(), "tactic": str(n.get("tactic") or "").strip(),
                "subtext": str(n.get("subtext") or "").strip(), "focus": focus,
                "source_type": src_type, "source_quote": src_quote, "choices": choices,
                "allowed_confession": bool(n.get("allowed_confession") or beat.get("allowed_confession")),
            }
            if voice_kind == "inner":
                clean["voice_kind"] = "inner"
            if n.get("choice_kind") in {"expressive", "consequential"}:
                clean["choice_kind"] = n["choice_kind"]
            if n.get("nextId"):
                clean["nextId"] = str(n["nextId"])
            local_block.append(clean)
        prepared.extend(local_block)
        # 暂存局部映射供跨场景重映射完成后统一改写。
        for node in local_block:
            node["_local_map"] = local_map

    ids = {str(n["id"]) for n in prepared}
    positions = {str(n["id"]): i for i, n in enumerate(prepared)}
    for i, n in enumerate(prepared):
        lmap = n.pop("_local_map", {})
        if n.get("nextId") in lmap:
            n["nextId"] = lmap[n["nextId"]]
        elif n.get("nextId") not in ids:
            n.pop("nextId", None)
        for c in n.get("choices") or []:
            if c["targetId"] in lmap:
                c["targetId"] = lmap[c["targetId"]]

    # 确保每个 choice 选项有不同且存在的即时反馈目标；优先保留模型自己的有效目标。
    for i, n in enumerate(prepared):
        if n.get("type") != "choice":
            continue
        choices = n.get("choices") or []
        used_targets, fixed = set(), []
        for c in choices:
            t = str(c.get("targetId") or "")
            if t and t in ids and t != n["id"] and t not in used_targets:
                used_targets.add(t)
                fixed.append(c)
        remaining = [c for c in choices if c not in fixed]
        candidates = [m for m in prepared[i + 1:] if m.get("type") != "choice" and str(m["id"]) not in used_targets]
        candidates += [m for m in prepared[:i] if m.get("type") != "choice" and str(m["id"]) not in used_targets and m["id"] != n["id"]]
        for c in remaining:
            if candidates:
                cand = candidates.pop(0)
                c["targetId"] = str(cand["id"])
                used_targets.add(c["targetId"])
                fixed.append(c)
            else:
                fixed.append(c)
        # 保持模型原选项顺序（fixed 中有效项与补全项顺序接近；按原 choices 顺序排序）。
        order_map = {id(c): idx for idx, c in enumerate(choices)}
        n["choices"] = sorted(fixed, key=lambda c: order_map.get(id(c), 999))
    if downgraded:
        norm_notes.append(f"{downgraded} 处 source_quote 未能在本章原文逐字核对，已诚实改标 adaptation")
    return prepared


def _repair_links(nodes: list[dict]) -> list[dict]:
    ids = {str(n.get("id")) for n in nodes}
    for n in nodes:
        for c in n.get("choices") or []:
            if c.get("targetId") not in ids:
                c["targetId"] = ""
    return nodes


def _run_voice_director(llm_call: LLMFn, parse_json: ParseFn, nodes: list[dict], scenes: list[dict],
                        contract: dict, canon: dict, characters: list[dict], ch: dict, style: dict,
                        qa_ctx: dict, norm_notes: list[str]) -> tuple[list[dict], int]:
    check_issues = dt.run_dialogue_checks(nodes, qa_ctx)
    ranked_ids = []
    for it in check_issues:
        nid = str(it.get("node_id") or "")
        if it.get("code") in dt.VOICE_REVIEW_CODES and nid and nid not in ranked_ids:
            ranked_ids.append(nid)
    type_map = {str(n["id"]): n for n in nodes}
    flagged = [type_map[nid] for nid in ranked_ids[:36] if nid in type_map and type_map[nid].get("type") in {"dialogue", "narration"}]
    if not flagged:
        return nodes, 0
    flagged_ids = {str(n["id"]) for n in flagged}
    scene_ids = {str(n.get("scene_id")) for n in flagged}
    sc_cards = [{k: sc.get(k) for k in ("scene_id", "location", "goal", "obstacle", "turn", "engine", "knowledge_state")}
                for sc in scenes if str(sc.get("scene_id")) in scene_ids]
    cast = []
    for sc in scenes:
        if str(sc.get("scene_id")) in scene_ids:
            for nm in sc.get("cast") or []:
                if nm not in cast:
                    cast.append(nm)
    for n in flagged:
        if n.get("speaker") and n["speaker"] not in cast:
            cast.append(n["speaker"])
    vcards = dt.voice_cards_for_scene(canon, characters, cast, int(contract.get("chapter") or 1), style)
    compact_nodes = [{k: n.get(k) for k in ("id", "type", "speaker", "text", "intent", "tactic", "subtext", "expression", "action", "shot", "beat_id", "function", "scene_id", "allowed_confession")} for n in flagged]
    prompt = (
        "【Scene Card】" + json.dumps(sc_cards, ensure_ascii=False)
        + "\n【人物声线】" + json.dumps(vcards, ensure_ascii=False)
        + "\n【锁定语体】" + dt.style_prompt_block(style)
        + "\n【allowed_confession】" + json.dumps(contract.get("allowed_confession", []), ensure_ascii=False)
        + "\n【待审节点（仅允许审阅这些 node_id）】" + json.dumps(compact_nodes, ensure_ascii=False)
        + "\n【任务】逐条给出 pass/rewrite/delete/move_to_action/move_to_narration 与最小 replacement；严禁改 choice、选项、targetId 或剧情事实。"
    )
    try:
        data = parse_json(llm_call("voice_director", dt.system_prompt("voice_director"), prompt, 0.15, stage_key="voice_director"), stage=f"声线审校：{ch['title']}")
        reviews = [r for r in _safe_list(data.get("reviews")) if isinstance(r, dict)]
    except Exception as exc:
        norm_notes.append(f"声线导演审校未完成，保留初稿：{str(exc)[:100]}")
        return nodes, 0
    out, applied = dt.apply_voice_reviews(nodes, reviews, flagged_ids, ch.get("text") or "")
    out = _repair_links(out)
    return out, applied


def _run_continuity_auditor(llm_call: LLMFn, parse_json: ParseFn, nodes: list[dict], canon: dict,
                            contract: dict, future_guard: dict, ch: dict, norm_notes: list[str]) -> list[dict]:
    compact_nodes = [{"id": n.get("id"), "type": n.get("type"), "speaker": n.get("speaker"), "text": n.get("text"),
                      "intent": n.get("intent"), "subtext": n.get("subtext"), "expression": n.get("expression"),
                      "action": n.get("action"), "voice_kind": n.get("voice_kind"), "choices": n.get("choices")} for n in nodes]
    chno = int(contract.get("chapter") or 1)
    canon_view = {
        "characters": [{"name": c.get("name"), "arc_now": dt._arc_at(c, chno), "moral_line": c.get("moral_line"),
                        "secret_reveal_chapter": dt._secret_reveal(c), "secret_knowers": (c.get("secret") or {}).get("knowers", []) if isinstance(c.get("secret"), dict) else []}
                       for c in canon.get("characters", [])[:30]],
        "relationships": canon.get("relationships", [])[:30], "seeds": canon.get("seeds", [])[:50],
        "timeline": [t for t in canon.get("timeline", []) if dt._to_int(t.get("chapter"), 0) <= chno],
        "world_lexicon": canon.get("world_lexicon", [])[:40],
    }
    prompt = (
        "【Book Canon 相关状态】" + json.dumps(canon_view, ensure_ascii=False)[:22000]
        + "\n【Seed Ledger】" + json.dumps(canon.get("seeds", [])[:50], ensure_ascii=False)[:12000]
        + "\n【Chapter Contract】" + json.dumps(contract, ensure_ascii=False)[:12000]
        + "\n【当前允许/禁止信息】" + json.dumps({"must_reveal": contract.get("must_reveal"), "guard": future_guard}, ensure_ascii=False)[:10000]
        + "\n【候选节点】" + json.dumps(compact_nodes, ensure_ascii=False)[:45000]
        + "\n【任务】只报告 issues（severity/kind/node_id/evidence/message/suggested_fix），不要重写。"
    )
    try:
        data = parse_json(llm_call("continuity_auditor", dt.system_prompt("continuity_auditor"), prompt, 0.1, stage_key="continuity_auditor"), stage=f"连续性审计：{ch['title']}")
        out = []
        for item in _safe_list(data.get("issues")):
            if not isinstance(item, dict):
                continue
            msg = str(item.get("message") or item.get("evidence") or item.get("suggested_fix") or "").strip()
            if msg:
                out.append({"severity": "error" if item.get("severity") == "error" else "warning",
                            "code": "CONTINUITY_" + str(item.get("kind") or "audit").upper(), "node_id": str(item.get("node_id") or ""),
                            "message": "连续性审计：" + msg, "suggestion": str(item.get("suggested_fix") or "")})
        return out[:60]
    except Exception as exc:
        norm_notes.append(f"连续性审计模型未完成（确定性 QA 已执行）：{str(exc)[:100]}")
        return []

def _verify_sources(nodes: list[dict], chapter_text: str) -> list[dict]:
    norm = _norm_quote(chapter_text)
    for n in nodes:
        if n.get("type") == "dialogue" and n.get("speaker"):
            n["focus"] = str(n.get("speaker"))
        if n.get("source_type") == "novel":
            q = _norm_quote(n.get("source_quote") or "")
            if len(q) < 3 or q not in norm:
                n["source_type"], n["source_quote"] = "adaptation", ""
    return nodes


def _ensure_choice_targets(nodes: list[dict]) -> None:
    ids = {str(n["id"]) for n in nodes}
    for i, n in enumerate(nodes):
        if n.get("type") != "choice":
            continue
        choices = n.get("choices") or []
        used, result = set(), []
        for c in choices:
            t = str(c.get("targetId") or "")
            if t and t in ids and t != n["id"] and t not in used:
                used.add(t)
                result.append(c)
        fixed_ids = {id(c) for c in result}
        candidates = [m for m in nodes[i + 1:] if m.get("type") != "choice" and str(m["id"]) not in used]
        for c in choices:
            if id(c) in fixed_ids:
                continue
            if candidates:
                cand = candidates.pop(0)
                c["targetId"] = str(cand["id"])
                used.add(c["targetId"])
            result.append(c)
        result.sort(key=lambda c: choices.index(c))
        n["choices"] = result


def _deterministic_structure_guards(nodes: list[dict], scenes: list[dict], norm_notes: list[str]) -> list[dict]:
    """不调用模型改结构：代码内消除无效选项、连续旁白，并保证每个场景至少有节点。"""
    scene_by_id = {str(sc["scene_id"]): sc for sc in scenes}
    fixed_choices = 0
    out: list[dict] = []
    for n in nodes:
        n = dict(n)
        sid = str(n.get("scene_id") or (scenes[0]["scene_id"] if scenes else "S1"))
        sc = scene_by_id.get(sid) or (scenes[0] if scenes else {})
        n["scene_id"] = sid
        n["scene_name"] = str(sc.get("location") or n.get("scene_name") or "主场景")
        n.setdefault("direction", {})["background"] = n["scene_name"]
        if n.get("type") == "choice":
            valid_choices = [c for c in (n.get("choices") or []) if str(c.get("text") or "").strip()]
            if len(valid_choices) < 2:
                q = str(n.get("text") or "").strip() or str(sc.get("turn") or sc.get("goal") or "局面暂时停住。").strip()
                n["type"] = "narration" if q else "scene"
                n["text"] = (q or str(sc.get("location") or "场景"))[:45 if n["type"] == "narration" else 12]
                if n["type"] == "narration" and n["text"][-1:] not in "。！？!?":
                    n["text"] = n["text"].rstrip("，、") + "。"
                n["speaker"] = ""
                n["choices"] = []
                n["function"] = "transition"
                fixed_choices += 1
            else:
                n["choices"] = valid_choices
        if n.get("type") == "dialogue":
            n["focus"] = str(n.get("speaker") or "") or n.get("focus") or ""
            n["direction"]["focus"] = n["focus"]
        out.append(n)
    if fixed_choices:
        norm_notes.append(f"确定性修复 {fixed_choices} 个有效选项不足 2 项的节点为过渡节拍（未丢场景）")

    repaired: list[dict] = []
    inserted = 0
    used_ids = {str(n.get("id")) for n in out}
    for n in out:
        if repaired and repaired[-1].get("type") == "narration" and n.get("type") == "narration":
            sid = str(n.get("scene_id") or "")
            sc = scene_by_id.get(sid) or {}
            loc = str(sc.get("location") or n.get("scene_name") or "场景")[:12]
            nid = f"loc_{len(repaired) + 1}"
            while nid in used_ids:
                nid += "_x"
            used_ids.add(nid)
            first_beat = (sc.get("beats") or [{}])[0].get("beat_id", "") if sc.get("beats") else ""
            bid = str(n.get("beat_id") or first_beat)
            repaired.append({
                "id": nid, "type": "scene", "speaker": "", "text": loc, "title": loc,
                "scene_id": sid, "scene_name": n.get("scene_name") or loc, "beat_id": bid,
                "function": "establish", "source_type": "adaptation", "source_quote": "",
                "shot": "establishing", "focus": "", "expression": "neutral", "action": "", "choices": [],
                "intent": "", "tactic": "", "subtext": "", "voice_family": str(n.get("voice_family") or ""),
                "direction": {"position": "center", "expression": "neutral", "action": "", "background": n.get("scene_name") or loc,
                              "transition": "cut", "music_mood": "", "sfx": "", "shot": "establishing", "focus": ""},
            })
            inserted += 1
        repaired.append(n)
    if inserted:
        norm_notes.append(f"确定性插入 {inserted} 个场景转场节点消除连续旁白")

    present_sids = {str(n.get("scene_id")) for n in repaired}
    for sc in scenes:
        sid = str(sc["scene_id"])
        if sid not in present_sids:
            loc = str(sc.get("location") or "场景")[:12]
            repaired.append({
                "id": f"ensure_{sid}", "type": "narration", "speaker": "", "text": (sc.get("turn") or sc.get("goal") or loc)[:45],
                "scene_id": sid, "scene_name": sc.get("location") or loc, "beat_id": (sc.get("beats") or [{}])[0].get("beat_id", ""),
                "function": "transition", "source_type": "adaptation", "source_quote": "", "shot": "medium", "focus": "",
                "expression": "neutral", "action": "", "choices": [], "intent": "", "tactic": "", "subtext": "",
                "direction": {"position": "center", "expression": "neutral", "action": "", "background": sc.get("location") or loc,
                              "transition": "fade", "music_mood": "", "sfx": "", "shot": "medium", "focus": ""},
            })
            norm_notes.append(f"场景 {sid} 曾无节点，已按场景契约补齐最小过渡节点")
    return repaired


def _combined_issues(nodes: list[dict], template_id: str, qa_ctx: dict) -> tuple[list[dict], dict]:
    vp_issues, metrics = vp.screenplay_issues(nodes, template_id)
    vp_issues = [x for x in vp_issues if "连续旁白" not in str(x.get("message", ""))]
    return vp_issues + dt.run_dialogue_checks(nodes, qa_ctx), metrics


def generate_chapters(llm_call: LLMFn, parse_json: ParseFn, target_chapters: list[dict], target_indices: list[int],
                      all_chapters: list[dict], extracts: list[dict], bible: dict, characters: list[dict],
                      template_id: str, options: dict, book_canon: dict, style: dict,
                      progress_cb: Callable[[str, str, int], None] | None = None,
                      chapter_cache: dict | None = None,
                      on_chapter_done: Callable[[dict], None] | None = None) -> tuple[list[dict], list[dict]]:
    cache = chapter_cache if chapter_cache is not None else {}
    adapt_rule = {
        "faithful": "严格忠于原著：不得改变关键事件、人物身份、动机、因果和结局；允许压缩描写、调整叙事媒介，但不得编造改变事实的情节。互动只允许在不改变原著结果的前提下提供观察/态度选择。",
        "light": "保留原著主线、人物动机和结局；可增加少量有反馈的互动支线，但不得覆盖原著关键事实，新增内容标 ai_interaction。",
        "deep": "保留原著核心事件和人物弧光；可扩展支线与结局，但每项新增内容必须明确标记为 ai_interaction，不得伪装成原著。",
    }.get(options.get("adaptation", "faithful"), "严格忠于原著。")

    prior_brief = []
    for i in range(len(target_chapters) and target_indices[0] or 0):
        ex = extracts[i] if i < len(extracts) else {}
        prior_brief.append(f"第{i + 1}章《{all_chapters[i].get('title', '')}》：{str(ex.get('summary') or '')[:180]}")
    prev_state = {
        "prior_chapter_summaries": prior_brief[-12:],
        "exit_state": "", "character_states": [], "relationship_states": [], "last_visible_lines": [],
        "note": "由上一章实际剧本与章节契约滚动更新；未来秘密只以 guard 形式约束本章。",
    }
    game_chapters, adaptation_reports = [], []
    total = max(1, len(target_chapters))

    for idx, ch in enumerate(target_chapters):
        chapter_number = target_indices[idx] + 1
        ckey = str(chapter_number)
        if ckey in cache and isinstance(cache[ckey], dict) and cache[ckey].get("game_chapter"):
            ent = cache[ckey]
            game_chapters.append(copy.deepcopy(ent["game_chapter"]))
            adaptation_reports.append(copy.deepcopy(ent.get("report") or {}))
            prev_state = copy.deepcopy(ent.get("prev_state") or prev_state)
            if progress_cb:
                progress_cb("agent2_script", f"续跑复用第 {chapter_number} 章已完成的剧本与契约（不重复调用台词模型）", 45 + int(10 * (idx + 1) / total))
            continue
        spack = vp.script_prompt_pack(template_id, bible, characters, adapt_rule)
        arch_slice = dt.architect_canon_slice(book_canon, chapter_number, ch.get("text") or "")
        pre_guard = dt.build_future_guard(book_canon, chapter_number, ch.get("text") or "", {})
        arch_user = (
            f"【锁定】template_id={template_id}（视觉模板只管舞台/镜头/节奏，不决定声线）；voice_lock={style['voice_lock']}；"
            f"engine={style['engine']}；story_mode={style['story_mode']}\n"
            + dt.style_prompt_block(style) + "\n\n【Book Canon｜规划层相关部分】\n" + json.dumps(arch_slice, ensure_ascii=False)
            + "\n\n【前章结束状态】\n" + json.dumps(prev_state, ensure_ascii=False)[:6000]
            + "\n\n【本章原文（第 " + str(chapter_number) + " 章）】\n" + ch.get("text", "")[:65000]
            + "\n\n【未来约束（只在计划层防止提前泄漏，不得在本章写成明示）】\n" + json.dumps({"must_hide": pre_guard["must_hide"], "future_arc_constraints": arch_slice.get("future_arc_constraints")}, ensure_ascii=False)
            + "\n\n【改编约束】" + adapt_rule + "\n" + spack["scene_rules"]
            + "\n【补充结构要求】每个 scene 的 location 只写 2–12 字简洁地点名（如“河岸草地”“兔子洞竖井”“低矮走廊”），不要用分号拼接家具/门帘清单。只输出 chapter_contract + scenes（含 beats），绝不输出 nodes 或台词正文。beats 的 carrier 只能是 action/object/sound/silence/narration/dialogue_intent；"
              "每个 beat 给 source_type 与可核对的 source_quote（<=45字）。本章默认 5–9 拍（按原著复杂度 5–9 或更多真实节拍，不为凑拍发明事件）；"
              "choice_points 标注 kind=expressive|consequential 及 options.polarity/target_id（分支骨架，不写最终选项台词）。"
        )
        if progress_cb:
            progress_cb("agent2_outline", f"剧情架构 Agent 正在为第 {chapter_number} 章立约、设计场景与节拍（{idx + 1}/{total}）", 33 + int(3 * idx / total))
        arch_data = None
        for attempt in range(2):
            try:
                arch_data = parse_json(
                    llm_call("story_architect", dt.system_prompt("story_architect"), arch_user + ("" if attempt == 0 else "\n上次 scenes 为空或 JSON 非法，请只输出合法 JSON。"), 0.2, stage_key="story_architect"),
                    stage=f"章节契约与分场：{ch['title']}",
                )
                if arch_data.get("scenes"):
                    break
            except Exception as exc:
                if _is_fatal_llm_error(exc):
                    raise RuntimeError(f"剧情架构因 API 鉴权/余额问题中断，已停止扣费；已完成章节已保留，点「重试」继续：{str(exc)[:180]}") from exc
                arch_data = arch_data or {}
        contract, scenes = _normalize_architecture(arch_data or {}, ch, chapter_number, style)
        if not scenes:
            raise RuntimeError(f"章节「{ch['title']}」未能生成场景契约与分场")
        contract["choice_points"] = contract.get("choice_points") or []
        future_guard = dt.build_future_guard(book_canon, chapter_number, ch.get("text") or "", contract)

        blocks: list[tuple[dict, list[dict]]] = []
        accumulated_preview: list[dict] = []
        scene_notes: list[str] = []
        for si, scene in enumerate(scenes):
            pctx = dt.playwright_context(book_canon, chapter_number, scene, style, characters)
            scene_card = {k: scene.get(k) for k in ("scene_id", "location", "time", "pov", "cast", "goal", "obstacle", "turn", "engine", "entry_emotion", "exit_emotion", "knowledge_state")}
            scene_cps = [cp for cp in contract.get("choice_points", []) if cp.get("scene_id") == scene["scene_id"]]
            allowed_info = {"chapter_must_reveal": contract.get("must_reveal"), "chapter_may_hint": contract.get("may_hint"),
                            "scene_beat_info_changes": [b.get("info_change") for b in scene.get("beats") or [] if b.get("info_change")],
                            "visible_seed_surface": pctx.get("visible_seed_surface")}
            forbidden_guard = {"must_hide": future_guard["must_hide"], "forbidden_terms": future_guard["forbidden_terms"], "arc_guards": future_guard["arc_guards"], "beat_must_not_say": [x for b in scene.get("beats") or [] for x in (b.get("must_not_say") or [])]}
            excerpt = dt.scene_source_excerpt(ch.get("text") or "", scene)
            user_prompt = (
                f"【锁定】voice_family={style['voice_family']}；voice_lock={style['voice_lock']}；scene_engine={scene.get('engine') or style['engine']}；"
                f"story_mode={style['story_mode']}；narrative_voice={book_canon.get('book', {}).get('narrative_voice', '')}\n"
                + dt.style_prompt_block(style, str(scene.get("engine") or ""))
                + "\n\n【Scene Card（结构已锁定，不得改目标/阻碍/转折）】\n" + json.dumps(scene_card, ensure_ascii=False)
                + "\n\n【Beat Sheet（节拍已锁定，按 beat_id 写节点；carrier 不是台词本身）】\n" + json.dumps(scene.get("beats") or [], ensure_ascii=False)
                + "\n\n【本章 Choice Skeleton（只属于本场景的分支骨架）】\n" + json.dumps(scene_cps, ensure_ascii=False)
                + "\n\n【人物声线卡（按场景 cast 动态提取；深层字段只供内化，不得直接念出）】\n" + json.dumps(pctx["voice_cards"], ensure_ascii=False)
                + "\n\n【人物关系与称谓/世界词表】\n" + json.dumps({"relationships": pctx["relationships"], "world_lexicon": pctx["world_lexicon"]}, ensure_ascii=False)[:12000]
                + "\n\n【前 2–3 个已定节点（衔接现场语气与反应）】\n" + json.dumps(accumulated_preview[-3:], ensure_ascii=False)
                + "\n\n【当前场景对应原著片段（仅核对事实与 source_quote，不得整段照搬）】\n" + excerpt
                + "\n\n【当前允许知道的信息】\n" + json.dumps(allowed_info, ensure_ascii=False)
                + "\n\n【不得提前说出的 guard】\n" + json.dumps(forbidden_guard, ensure_ascii=False)
                + "\n\n【任务】只写本场景可演节点；每句有意图/tactic，关键节拍有潜台词；不足上下文写 needs_context，不要编未来。"
            )
            if progress_cb:
                progress_cb("agent2_script", f"台词编剧 Agent 正在写第 {chapter_number} 章场景 {si + 1}/{len(scenes)}（声线 {style['voice_lock']}）", 38 + int(9 * (idx + si / len(scenes)) / total))
            raw_nodes, out_data = [], {}
            for attempt in range(2):
                try:
                    out_data = parse_json(
                        llm_call("dialogue_playwright", dt.system_prompt("dialogue_playwright") + "\n" + NODE_CONTRACT_RULES, user_prompt + ("" if attempt == 0 else "\n请重新只输出合法 JSON，nodes 不得为空。"), 0.3, stage_key="dialogue_playwright"),
                        stage=f"台词编剧：{ch['title']}/{scene['scene_id']}",
                    )
                    raw_nodes = [x for x in _safe_list(out_data.get("nodes")) if isinstance(x, dict)]
                    if raw_nodes:
                        break
                except Exception as exc:
                    if _is_fatal_llm_error(exc):
                        raise RuntimeError(f"台词生成因 API 鉴权/余额问题中断，已停止扣费；已完成章节已保留，点「重试」只续写未完成部分：{str(exc)[:180]}") from exc
                    raw_nodes = []
            notes_for_scene = []
            if not raw_nodes:
                notes_for_scene.append(f"场景 {scene['scene_id']} 模型未产出节点，已按场景契约生成最小占位节拍供人工修订")
                raw_nodes = [
                    {"id": "fallback_s", "type": "scene", "speaker": "", "text": scene["location"][:12], "scene_name": scene["location"], "source_type": "adaptation"},
                    {"id": "fallback_n", "type": "narration", "speaker": "", "text": (scene["turn"] or scene["goal"] or "局面发生变化。")[:45], "scene_name": scene["location"], "source_type": "adaptation"},
                ]
            if isinstance(out_data.get("needs_context"), list) and out_data.get("needs_context"):
                notes_for_scene.append(f"场景 {scene['scene_id']} 台词编剧反馈 needs_context：{str(out_data['needs_context'])[:160]}")
            scene_notes.extend(notes_for_scene)
            blocks.append((scene, raw_nodes))
            for n in raw_nodes[-3:]:
                accumulated_preview.append({"type": n.get("type"), "speaker": n.get("speaker", ""), "text": str(n.get("text") or "")[:80], "scene_id": scene["scene_id"]})

        norm_notes = list(scene_notes)

        nodes = _assemble_chapter_nodes(blocks, ch, contract, style, norm_notes)
        nodes, split_notes = vp.normalize_screenplay(nodes, template_id)
        norm_notes.extend(split_notes)
        nodes, merged_n = _merge_short_adjacent_narrations(nodes)
        if merged_n:
            norm_notes.append(f"确定性合并过短相邻旁白 {merged_n} 处")
        nodes = _verify_sources(_repair_links(nodes), ch.get("text") or "")
        _ensure_choice_targets(nodes)

        nodes = _deterministic_structure_guards(nodes, scenes, norm_notes)
        nodes = _verify_sources(_repair_links(nodes), ch.get("text") or "")
        _ensure_choice_targets(nodes)

        qa_ctx = {"chapter_text": ch.get("text") or "", "chapter_number": chapter_number, "style": style,
                  "canon": book_canon, "chapter_contract": contract, "future_guard": future_guard, "scenes": scenes}
        issues, rhythm_metrics = _combined_issues(nodes, template_id, qa_ctx)
        content_codes = {"FUTURE_LEAK", "KNOWLEDGE_LEAK", "DEEP_FIELD_LEAK"}
        content_err_ids = []
        for it in issues:
            if it.get("code") in content_codes and it.get("severity") == "error" and it.get("node_id") and str(it["node_id"]) not in content_err_ids:
                content_err_ids.append(str(it["node_id"]))
        if content_err_ids:
            by_id_orig = {str(n["id"]): n for n in nodes}
            target_set = [nid for nid in content_err_ids if nid in by_id_orig]
            fixed_ids = []
            for start in range(0, len(target_set), 8):
                chunk_ids = target_set[start:start + 8]
                chunk_nodes = [{"id": nid, "speaker": by_id_orig[nid].get("speaker"), "type": by_id_orig[nid].get("type"),
                                "text": by_id_orig[nid].get("text"), "intent": by_id_orig[nid].get("intent")} for nid in chunk_ids]
                t_prompt = (
                    dt.style_prompt_block(style) + "\n【禁止出现的信息词】" + json.dumps(future_guard.get("forbidden_terms"), ensure_ascii=False)
                    + "\n【需要最小改写的节点】" + json.dumps(chunk_nodes, ensure_ascii=False)
                    + "\n【任务】只为上述 id 各给一句合规替代表达（去掉未来秘密/越权知识/未授权深层自白，保留人物声线与当下意图），不改 id。"
                      '输出 JSON：{"replacements":[{"id":"","text":""}]}' 
                )
                try:
                    rep = parse_json(llm_call("dialogue_playwright", dt.system_prompt("dialogue_playwright"), t_prompt, 0.15, stage_key="dialogue_playwright"), stage=f"违规台词按 ID 最小替换：{ch['title']}")
                    rep_map = {str(r.get("id")): str(r.get("text") or "").strip() for r in (rep.get("replacements") or []) if isinstance(r, dict) and r.get("id")}
                except Exception:
                    rep_map = {}
                for nid in chunk_ids:
                    orig = by_id_orig[nid]
                    limit = 60 if orig.get("type") == "dialogue" else 45
                    nt = str(rep_map.get(nid) or "")[:limit]
                    if not nt:
                        nt = str(orig.get("text") or "")[:limit]
                    for term in future_guard.get("forbidden_terms") or []:
                        if term:
                            nt = nt.replace(term, "那件事")
                    orig["text"] = nt[:limit]
                    orig["source_type"] = "adaptation"
                    orig["source_quote"] = ""
                    fixed_ids.append(nid)
            if fixed_ids:
                norm_notes.append(f"对 {len(fixed_ids)} 个未来/知识/深层泄漏节点做了按 ID 局部替换（场景结构未改动）")
            nodes = _deterministic_structure_guards(nodes, scenes, norm_notes)
            nodes = _repair_links(nodes)
            _ensure_choice_targets(nodes)
            issues, rhythm_metrics = _combined_issues(nodes, template_id, qa_ctx)

        if progress_cb:
            progress_cb("agent2_script", f"声线导演正在审校第 {chapter_number} 章台词与潜台词（{idx + 1}/{total}）", 49 + int(4 * idx / total))
        nodes, voice_applied = _run_voice_director(llm_call, parse_json, nodes, scenes, contract, book_canon, characters, ch, style, qa_ctx, norm_notes)
        continuity_issues = _run_continuity_auditor(llm_call, parse_json, nodes, book_canon, contract, future_guard, ch, norm_notes)
        issues, rhythm_metrics = _combined_issues(nodes, template_id, qa_ctx)
        report_issues = (issues + continuity_issues)[:120]
        long_narr = [{"node_id": n.get("id"), "length": len(str(n.get("text") or "").strip()), "title": n.get("title", "")} for n in nodes if n.get("type") == "narration" and len(str(n.get("text") or "").strip()) > 45]

        scene_out = _scene_plan_out(scenes, contract)
        represented = {str(n.get("beat_id") or "") for n in nodes}
        outline_events = []
        for sc in scenes:
            for b in sc.get("beats") or []:
                if b["beat_id"] in represented:
                    outline_events.append({
                        "event_id": b["beat_id"], "order": len(outline_events) + 1,
                        "event": b.get("function") or b.get("info_change") or "剧情推进", "cause": b.get("conflict") or "",
                        "consequence": b.get("info_change") or sc.get("turn") or "", "characters": sc.get("cast") or [],
                        "location": sc.get("location") or "", "must_preserve": True, "source_evidence": str(b.get("source_quote") or "")[:40],
                    })
        outline = {
            "chapter_title": contract.get("title") or ch["title"], "logline": contract.get("dominant_question") or contract.get("function") or "",
            "events": outline_events, "character_arcs": [x for x in contract.get("character_states") or [] if isinstance(x, dict)],
            "mysteries": [contract["dominant_question"]] if contract.get("dominant_question") else [], "facts_not_to_invent": contract.get("must_hide") or [],
        }
        ch_obj = {
            "id": "chapter_" + uuid.uuid4().hex[:10], "title": contract.get("title") or ch["title"], "nodes": nodes,
            "scenePlan": scene_out, "plotOutline": outline, "chapterContract": contract,
            "dialogueStyleLock": {k: style.get(k) for k in ("preset_id", "preset_name", "voice_family", "voice_subvariant", "voice_lock", "engine", "story_mode")},
            "futureGuard": {"must_hide": future_guard["must_hide"], "arc_guards": future_guard["arc_guards"]},
            "rhythmMetrics": rhythm_metrics, "scriptNormNotes": norm_notes,
            "voiceReview": {"applied": voice_applied}, "continuityIssues": continuity_issues[:30],
        }
        game_chapters.append(ch_obj)
        rep_obj = {
            "chapter": ch["title"], "template_id": template_id, "dialogue_preset": style["preset_id"],
            "voice_lock": style["voice_lock"], "story_mode": style["story_mode"], "scene_count": len(scenes),
            "event_count": len(outline_events), "node_count": len(nodes),
            "narration_count": sum(1 for n in nodes if n.get("type") == "narration"),
            "dialogue_count": sum(1 for n in nodes if n.get("type") == "dialogue"),
            "choice_count": sum(1 for n in nodes if n.get("type") == "choice"),
            "long_narrations": long_narr, "rhythm_metrics": rhythm_metrics, "norm_notes": norm_notes,
            "issues": report_issues, "voice_reviews_applied": voice_applied, "continuity_issue_count": len(continuity_issues),
            "chapter_contract": contract, "future_guard": future_guard,
        }
        adaptation_reports.append(rep_obj)
        last_lines = [str(n.get("text") or "") for n in nodes if n.get("type") == "dialogue"][-3:]
        prev_state = {
            "prior_chapter_summaries": (prev_state.get("prior_chapter_summaries") or [])[-10:] + [f"第{chapter_number}章《{ch['title']}》：{str(contract.get('exit_state') or contract.get('function') or '')[:220]}"],
            "exit_state": contract.get("exit_state") or "", "character_states": contract.get("character_states") or [],
            "relationship_states": contract.get("relationship_states") or [], "last_visible_lines": last_lines,
        }
        cache[ckey] = {"game_chapter": copy.deepcopy(ch_obj), "report": copy.deepcopy(rep_obj), "prev_state": copy.deepcopy(prev_state)}
        if on_chapter_done:
            on_chapter_done(cache)
        if progress_cb:
            progress_cb("agent2_script", f"已完成第 {chapter_number} 章台词与整书连续性处理（{idx + 1}/{total}，对白均值 {rhythm_metrics.get('avg_chars_per_dialogue', 0)} 字）", 45 + int(10 * (idx + 1) / total))
    return game_chapters, adaptation_reports
