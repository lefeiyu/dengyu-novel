"""StoryForge five-agent novel-to-visual-novel pipeline.
All provider keys are read from environment variables; never sent to the browser.
"""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .story_integrity import normalize_story, audit_story
from . import prompt_taxonomy as taxonomy
from .image_engine import (
    image_enabled as image_engine_enabled,
    generate_image as engine_generate_image,
    build_prompt as engine_build_prompt,
    default_negative as engine_default_negative,
    asset_limit as image_asset_limit,
    provider as image_provider,
    character_size as engine_character_size,
    scene_size as engine_scene_size,
    last_cutout_note as engine_cutout_note,
)

BASE = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE / '.env')
except ImportError:
    pass
ASSET_DIR = BASE / 'uploads' / 'ai_assets'
ASSET_DIR.mkdir(parents=True, exist_ok=True)

# All five text-agent roles share one DeepSeek API credential and model.
# Image generation remains a separate service (ARK/Seedream), because text LLM
# credentials do not provide image-generation access.
DEEPSEEK_BASE_URL = os.getenv('DEEPSEEK_BASE_URL', 'https://api.deepseek.com')
DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-flash')
DEEPSEEK_THINKING = os.getenv('DEEPSEEK_THINKING', 'disabled').strip().lower()
TEXT_AGENT_ROLES = {'story', 'writer', 'director', 'art', 'dialogue', 'engineer', 'architect'}


def now(): return datetime.now(timezone.utc).isoformat()

def update_job(db_path: Path, job_id: str, **fields):
    conn = sqlite3.connect(db_path)
    try:
        current = conn.execute('SELECT result_json FROM ai_jobs WHERE id=?', (job_id,)).fetchone()
        if 'result_json' not in fields and current:
            fields['result_json'] = current[0]
        fields.setdefault('status', 'running')
        fields['updated_at'] = now()
        sql = ','.join(f'{k}=?' for k in fields)
        conn.execute(f'UPDATE ai_jobs SET {sql} WHERE id=?', (*fields.values(), job_id))
        conn.commit()
    finally: conn.close()


def log_step(db_path, job_id, stage, message, progress):
    update_job(db_path, job_id, stage=stage, message=message, progress=progress)


def call_llm(role: str, system: str, user: str, temperature=0.2) -> str:
    """Call the shared DeepSeek model for any text-agent role."""
    if role not in TEXT_AGENT_ROLES:
        raise RuntimeError(f'未知文字 Agent：{role}')
    key = os.getenv('DEEPSEEK_API_KEY')
    if not key:
        raise RuntimeError('未配置 DEEPSEEK_API_KEY，五个文字 Agent 共用此 Key')
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError('缺少 openai 依赖，请运行 pip install openai')
    client = OpenAI(api_key=key, base_url=DEEPSEEK_BASE_URL, timeout=240, max_retries=2)
    thinking = 'enabled' if DEEPSEEK_THINKING in {'1', 'true', 'yes', 'on', 'enabled'} else 'disabled'
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[{'role':'system','content':system},{'role':'user','content':user}],
        temperature=temperature,
        response_format={'type':'json_object'},
        extra_body={'thinking': {'type': thinking}},
    )
    content = response.choices[0].message.content or ''
    if not content.strip():
        raise RuntimeError(f'DeepSeek 返回空内容（Agent: {role}），请检查输出长度或重试')
    return content


def parse_json(raw: str, stage: str = "模型输出") -> dict:
    """Parse model JSON defensively and preserve malformed output for diagnosis.

    The model may occasionally emit an unescaped quote, control character, or
    incomplete JSON despite response_format=json_object. Try strict parsing,
    then json-repair. Never silently return an empty object.
    """
    raw = raw or ""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as strict_error:
        data = None
        repair_error = None
        try:
            from json_repair import repair_json
            data = repair_json(raw, return_objects=True)
        except Exception as exc:
            repair_error = exc

        if data is None:
            # Save the exact model response locally so the failed stage can be
            # inspected without exposing API credentials in logs.
            debug_dir = BASE / "debug_llm"
            debug_dir.mkdir(parents=True, exist_ok=True)
            safe_stage = re.sub(r"[^0-9A-Za-z_一-鿿-]+", "_", stage)[:70] or "unknown"
            debug_path = debug_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{safe_stage}.txt"
            try:
                debug_path.write_text(raw, encoding="utf-8")
            except Exception:
                debug_path = None
            line = strict_error.lineno
            col = strict_error.colno
            pos = strict_error.pos
            snippet = raw[max(0, pos - 180):min(len(raw), pos + 180)]
            detail = (
                f"{stage}：模型返回内容不是合法 JSON。"
                f"错误位置 line {line}, column {col}, char {pos}；"
                f"响应长度 {len(raw)} 字符。"
                f"附近内容：{snippet!r}。"
                f"修复器错误：{repair_error!r}。"
            )
            if debug_path:
                detail += f" 原始响应已保存到：{debug_path}"
            raise RuntimeError(detail) from strict_error

    if not isinstance(data, dict):
        raise RuntimeError(f"{stage}：模型 JSON 顶层必须是对象，实际为 {type(data).__name__}")
    return data



def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {'.txt','.md'}:
        for enc in ('utf-8-sig','utf-8','gb18030'):
            try: return path.read_text(encoding=enc)
            except UnicodeDecodeError: continue
        raise RuntimeError('无法识别小说文本编码')
    if suffix == '.docx':
        try:
            from docx import Document
            return '\n'.join(p.text for p in Document(path).paragraphs)
        except ImportError: raise RuntimeError('解析 DOCX 需要安装 python-docx')
    if suffix == '.pdf':
        try:
            from pypdf import PdfReader
            return '\n'.join((p.extract_text() or '') for p in PdfReader(str(path)).pages)
        except ImportError: raise RuntimeError('解析 PDF 需要安装 pypdf')
    raise RuntimeError('暂不支持该小说格式')


def split_chapters(text: str):
    lines = text.replace('\r','').split('\n')
    pat = re.compile(r'^\s*(第[一二三四五六七八九十百千万0-9零〇两]+[章节回卷部篇].{0,50}|序章|楔子|尾声|后记)\s*$')
    chapters, title, buf = [], '第一章', []
    for line in lines:
        if pat.match(line.strip()) and (buf or not chapters):
            if '\n'.join(buf).strip(): chapters.append({'title':title,'text':'\n'.join(buf).strip()})
            title, buf = line.strip(), []
        else: buf.append(line)
    if '\n'.join(buf).strip(): chapters.append({'title':title,'text':'\n'.join(buf).strip()})
    if not chapters: chapters=[{'title':'第一章','text':text.strip()}]
    # 书名列、空章节标题这类极短片段并入相邻章节，避免"只分析第一章"时拿到空壳。
    cleaned, carry = [], ''
    for ch in chapters:
        body = ((carry + '\n' + ch['text']).strip() if carry else ch['text'])
        carry = ''
        if len(body) < 20:
            carry = body
            continue
        item = dict(ch); item['text'] = body
        cleaned.append(item)
    if carry:
        if cleaned: cleaned[-1]['text'] = (cleaned[-1]['text'] + '\n' + carry).strip()
        else: cleaned = [{'title': '第一章', 'text': carry}]
    chapters = cleaned or chapters
    # Split oversized chapters into manageable segments while retaining chapter grouping.
    result=[]
    for ch in chapters:
        body=ch['text']
        if len(body)<=18000: result.append(ch); continue
        parts=[body[i:i+16000] for i in range(0,len(body),16000)]
        for i,p in enumerate(parts,1): result.append({'title':ch['title'] if len(parts)==1 else f"{ch['title']}（片段{i}）",'text':p,'source_title':ch['title']})
    return result[:40]


def _norm_scene_name(name):
    return re.sub(r"[\\s·・、，,。.．:：;；!?！？\\-—_=+~'\\\"“”‘’()（）\\[\\]【】「」『』《》<>/|]", "", str(name or "")).lower()


def _bigrams(text):
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


def match_scene_id(name, scene_map):
    """把节点的场景名对齐到 scenes 表 id：包含关系优先，其次按 2-gram 相似度（Dice）+ 头尾词加成。

    导演脚本里写的是「雪山庄园庭院」「圆形教堂」，素材表里是「切维厄特雪山庄园」「格鲁教教堂」，
    原名直接比会整段失配，预览里就一段背景都没有，所以这里必须容错。
    """
    key = _norm_scene_name(name)
    if not key or not scene_map:
        return ""
    norm_map = {}
    for raw_name, scene_id in scene_map.items():
        nk = _norm_scene_name(raw_name)
        if nk:
            norm_map.setdefault(nk, scene_id)
    if key in norm_map:
        return norm_map[key]
    key_grams = _bigrams(key)
    key_set = set(key_grams)
    best_id, best_score = "", 0.0
    for nk, scene_id in norm_map.items():
        if nk in key or key in nk:
            score = 0.75 + 0.25 * (min(len(nk), len(key)) / float(max(len(nk), len(key))))
        else:
            nk_grams = _bigrams(nk)
            nk_set = set(nk_grams)
            total = len(key_grams) + len(nk_grams)
            score = (2.0 * len(key_set & nk_set) / total) if total else 0.0
            if len(key) >= 2 and len(nk) >= 2:
                if key[-2:] == nk[-2:]:
                    score += 0.35
                elif key[:2] == nk[:2]:
                    score += 0.25
        if score > best_score:
            best_id, best_score = scene_id, score
    return str(best_id) if best_score >= 0.5 else ""


def _unique_scene_by_word(name, scene_names):
    """子场景名（如「庄园三层二号房间」）按共有词唯一命中母场景名时，返回该素材 id。"""
    norm = _norm_scene_name(name)
    if not norm or not scene_names:
        return ""
    grams = set(_bigrams(norm))
    hits = []
    for scene_id, scene_name in scene_names.items():
        shared = grams & set(_bigrams(_norm_scene_name(scene_name)))
        if shared:
            hits.append((len(shared), scene_id))
    if not hits:
        return ""
    hits.sort(reverse=True)
    if len(hits) == 1 or hits[0][0] > hits[1][0]:
        return str(hits[0][1])
    return ""


def _fill_track_gaps(chapter, character_map, scene_names=None):
    """给没有被媒体轨道覆盖的节点补轨道，避免游玩预览整段空白。

    没写场景名的子场景（如「庄园三层二号房间」）会自动沿用上一段背景，
    前提是两者名字有共同词（子场景跟随母场景），否则不瞎猜。
    """
    node_list = chapter.get("nodes") or []
    if not node_list:
        return
    scene_names = scene_names or {}
    cover_map = {}
    for track in chapter.get("backgroundTracks") or []:
        start = max(0, int(track.get("startIndex") or 0))
        dur = max(1, int(track.get("duration") or 1))
        for i in range(start, start + dur):
            cover_map[i] = str(track.get("assetId"))
    asset_of, prev = {}, ""
    for idx, node in enumerate(node_list):
        if idx in cover_map:
            prev = cover_map[idx]
            continue
        chosen = str(node.get("sceneId") or "")
        if not chosen and prev:
            own_name = _norm_scene_name(node.get("scene_name") or (node.get("direction") or {}).get("background") or "")
            prev_name = _norm_scene_name(scene_names.get(prev, ""))
            if own_name and prev_name and (set(_bigrams(own_name)) & set(_bigrams(prev_name))):
                chosen = prev
        raw_name = node.get("scene_name") or (node.get("direction") or {}).get("background") or ""
        if not chosen:
            chosen = _unique_scene_by_word(raw_name, scene_names)
        if not chosen and prev and not _norm_scene_name(raw_name):
            chosen = prev  # 完全没写场景的过渡/收尾节点，沿用上一段背景而不是留空
        if chosen:
            asset_of[idx] = chosen
            prev = chosen
    run_asset, run_start = "", None
    new_tracks = []
    for idx in range(len(node_list)):
        asset = asset_of.get(idx, "")
        if asset and asset == run_asset:
            continue
        if run_asset and run_start is not None:
            new_tracks.append({"id": "track_" + uuid.uuid4().hex[:10], "assetId": run_asset,
                               "startIndex": run_start, "duration": idx - run_start})
            run_asset, run_start = "", None
        if asset:
            run_asset, run_start = asset, idx
    if run_asset and run_start is not None:
        new_tracks.append({"id": "track_" + uuid.uuid4().hex[:10], "assetId": run_asset,
                           "startIndex": run_start, "duration": len(node_list) - run_start})
    chapter["backgroundTracks"] = (chapter.get("backgroundTracks") or []) + new_tracks
    chapter["backgroundTracks"].sort(key=lambda t: int(t.get("startIndex") or 0))
    # 立绘兜底：按台词说话人补角色轨道（同一角色连续出现的节点合并成一段）。
    tracked = {str(t.get("assetId")) for t in chapter.get("characterTracks") or []}
    by_name = {}
    for idx, node in enumerate(node_list):
        speaker = str(node.get("speaker") or "").strip()
        if speaker and len(speaker) <= 20:
            by_name.setdefault(speaker, []).append(idx)
    for name, indices in by_name.items():
        cid = character_map.get(name)
        if not cid or str(cid) in tracked:
            continue
        segments, start, prev_idx = [], indices[0], indices[0]
        for idx in indices[1:]:
            if idx == prev_idx + 1:
                prev_idx = idx
                continue
            segments.append((start, prev_idx))
            start = prev_idx = idx
        segments.append((start, prev_idx))
        for first, last in segments:
            chapter["characterTracks"].append({"id": "track_" + uuid.uuid4().hex[:10], "assetId": str(cid),
                                               "startIndex": first, "duration": last - first + 1})
        tracked.add(str(cid))


HTML_PATH = BASE.parent / "frontend" / "creator" / "index.html"


def _coverage_gaps(chapter):
    """返回 {节点下标: 覆盖它的背景素材 id}，用于判断轨道覆盖情况。"""
    cov = {}
    for track in chapter.get("backgroundTracks") or []:
        start = max(0, int(track.get("startIndex") or 0))
        dur = max(1, int(track.get("duration") or 1))
        for i in range(start, start + dur):
            cov[i] = str(track.get("assetId"))
    return cov


def _loose_scene_match(name, scene_map):
    """比 match_scene_id 更松的一档：只要共享任一 2-gram，取 Dice 最高者（阈值 0.3）。"""
    norm = _norm_scene_name(name)
    grams = set(_bigrams(norm))
    if not grams:
        return ""
    best, best_score = "", 0.0
    for sid, sname in scene_map.items():
        other = set(_bigrams(_norm_scene_name(sname)))
        if not other:
            continue
        score = 2 * len(grams & other) / max(1, len(grams) + len(other))
        tail_bonus = 0.1 if norm[-2:] and norm[-2:] == _norm_scene_name(sname)[-2:] else 0.0
        score += tail_bonus
        if score > best_score:
            best_score, best = score, sid
    return best if best_score >= 0.3 else ""


def _extend_tracks_to_cover(chapter):
    """最后一道补救：把相邻轨道拉长，覆盖仍空着的节点，避免预览出现空白帧。

    同素材的左右两段会合并成一段，绝不制造重叠轨道（重叠会让两张背景叠着渲染）。
    """
    nodes = chapter.get("nodes") or []
    total = len(nodes)
    tracks = chapter.get("backgroundTracks") or []
    if not tracks or not total:
        return 0
    fixed = 0
    idx = 0
    guard = 0
    while idx < total and guard < total * 4:
        guard += 1
        if idx in _coverage_gaps(chapter):
            idx += 1
            continue
        lefts = [t for t in tracks if int(t.get("startIndex") or 0) + int(t.get("duration") or 1) <= idx]
        rights = [t for t in tracks if int(t.get("startIndex") or 0) > idx]
        left = max(lefts, key=lambda t: int(t.get("startIndex") or 0)) if lefts else None
        right = min(rights, key=lambda t: int(t.get("startIndex") or 0)) if rights else None
        if left is not None and right is not None and str(left.get("assetId")) == str(right.get("assetId")):
            left["duration"] = int(right.get("startIndex") or 0) + int(right.get("duration") or 1) - int(left.get("startIndex") or 0)
            tracks.remove(right)
        elif left is not None:
            left["duration"] = int(left.get("duration") or 1) + 1
        elif right is not None:
            right["startIndex"] = int(right.get("startIndex") or 0) - 1
            right["duration"] = int(right.get("duration") or 1) + 1
        else:
            break
        fixed += 1
        idx += 1
    chapter["backgroundTracks"] = tracks
    return fixed



_LANE_DEFAULT = {'backgroundTracks': 1, 'characterTracks': 2, 'bgmTracks': 3, 'sfxTracks': 3}


def assign_lanes(chapters):
    """通用轨道编排：轨道只是容器，节点自带类型；缺 lane 时按类型落到默认轨道。

    - 台词/旁白/选项等剧情节点 -> 轨道 1（lane 0），每个节点一列即一幕
    - 背景图 -> 轨道 2（lane 1）
    - 人物立绘 -> 轨道 3（lane 2）
    - 音乐 / 音效 -> 轨道 4（lane 3）
    前端按 lane 摆放，用户可把任意节点拖到任意轨道、任意一幕。
    """
    fixed = 0
    for chp in chapters or []:
        for node in chp.get('nodes') or []:
            if node.get('lane') is None:
                node['lane'] = 0
                fixed += 1
        for key, lane in _LANE_DEFAULT.items():
            for t in chp.get(key) or []:
                if t.get('lane') is None:
                    t['lane'] = lane
                    fixed += 1
    return fixed


def audit_and_repair_media(db_path, job_id, work_id, chapters, scene_map, character_map,
                           char_records, engine_on, engine_provider,
                           character_prompts, scene_prompts, character_negative,
                           scene_negative, image_warnings):
    """Agent 6 媒体完整性自检：在出图与落库之间兜住三类致命问题。

    A 命名不一致：重算每个节点的场景关联（精确 → 包含 → 2-gram → 更松的 0.3 档），
      轨道有缺口就用子场景继承、唯一词命中、相邻轨道延展三种手段补齐。
    B 图片配额：IMAGE_ASSET_LIMIT 只画前几张，这里把「剧情里真正用到、但库里没有图」
      的场景和角色就地补画，并把 URL 写回数据库与 story。
    C 前端兜底：校验页面里是否还有 playerBackgroundHtml / 占位样式，缺失就写进报告。
    """
    report = {
        "status": "clean", "checked_nodes": 0, "scene_links_repaired": 0,
        "tracks_added": 0, "tracks_extended": 0, "placeholders": 0,
        "scene_images_missing": 0, "character_images_missing": 0,
        "images_repaired": 0, "image_failures": [], "frontend_fallback": {},
        "notes": [],
    }

    # ---------- A. 场景关联自检 ----------
    for chapter in chapters:
        nodes = chapter.get("nodes") or []
        if not nodes:
            continue
        report["checked_nodes"] += len(nodes)
        for node in nodes:
            if node.get("sceneId"):
                continue
            raw = node.get("scene_name") or (node.get("direction") or {}).get("background") or ""
            sid = match_scene_id(raw, scene_map) or _loose_scene_match(raw, scene_map)
            if sid:
                node["sceneId"] = str(sid)
                report["scene_links_repaired"] += 1
        before = len(chapter.get("backgroundTracks") or [])
        if [i for i in range(len(nodes)) if i not in _coverage_gaps(chapter)]:
            _fill_track_gaps(chapter, character_map, {str(v): k for k, v in scene_map.items()})
            report["tracks_added"] += max(0, len(chapter.get("backgroundTracks") or []) - before)
        report["tracks_extended"] += _extend_tracks_to_cover(chapter)
        cov = _coverage_gaps(chapter)
        for i, node in enumerate(nodes):
            if not node.get("sceneId") and cov.get(i):
                node["sceneId"] = str(cov[i])
        report["placeholders"] += sum(1 for i in range(len(nodes)) if i not in cov)
    if report["scene_links_repaired"] or report["tracks_added"] or report["tracks_extended"]:
        log_step(db_path, job_id, "agent5",
                 f'Agent 6 自检 A：修复场景关联 {report["scene_links_repaired"]} 处、'
                 f'新增背景轨道 {report["tracks_added"]} 段、延展轨道 {report["tracks_extended"]} 处', 94)

    # ---------- B. 图片配额补齐 ----------
    used_scene_ids, used_char_ids = set(), set()
    for chapter in chapters:
        for node in chapter.get("nodes") or []:
            if node.get("sceneId"):
                used_scene_ids.add(str(node["sceneId"]))
        for track in chapter.get("characterTracks") or []:
            used_char_ids.add(str(track.get("assetId")))
    with sqlite3.connect(db_path) as conn:
        scene_rows = conn.execute("SELECT id,name,file_name FROM scenes WHERE work_id=?", (work_id,)).fetchall()
        missing_scenes = [(str(sid), nm) for sid, nm, fn in scene_rows
                          if not fn and (not used_scene_ids or str(sid) in used_scene_ids)]
        char_rows = conn.execute("SELECT id,name,portrait_url FROM work_characters WHERE work_id=?", (work_id,)).fetchall()
        missing_chars = [(str(cid), nm) for cid, nm, url in char_rows
                         if not url and (not used_char_ids or str(cid) in used_char_ids)]
    report["scene_images_missing"] = len(missing_scenes)
    report["character_images_missing"] = len(missing_chars)
    jobs = [("scene", sid, nm) for sid, nm in missing_scenes] + [("character", cid, nm) for cid, nm in missing_chars]
    if jobs and not engine_on:
        report["notes"].append(f'图片引擎未启用，跳过 {len(jobs)} 张缺图补齐')
    elif jobs:
        log_step(db_path, job_id, "agent5",
                 f'Agent 6 自检 B：发现 {len(missing_scenes)} 个场景、{len(missing_chars)} 个角色缺图，开始补齐', 95)
        by_id = {c["id"]: c for c in char_records}
        for i, (kind, asset_id, name) in enumerate(jobs):
            prompt = (scene_prompts.get(name) if kind == "scene" else character_prompts.get(name)) or ""
            if not prompt:
                prompt = (f'anime visual novel background illustration, scenery, no humans, wide shot, detailed environment, location: {name}'
                          if kind == "scene"
                          else f'visual novel character sprite, 1 character, full body, standing, plain white background, detailed face, clean lineart, character: {name}')
            try:
                url = image_generate(prompt, name, kind=kind,
                                     transparent=(kind == "character" and engine_provider != "local_comfyui"),
                                     negative=(scene_negative.get(name, "") if kind == "scene" else character_negative.get(name, "")))
                if not url:
                    raise RuntimeError("图片引擎返回空结果")
                with sqlite3.connect(db_path) as conn:
                    if kind == "scene":
                        conn.execute("UPDATE scenes SET file_name=?,file_path=?,preview_url=?,mime_type=? WHERE id=?",
                                     (url.rsplit("/", 1)[-1], "uploads/ai_assets/" + url.rsplit("/", 1)[-1], url, "image/png", asset_id))
                    else:
                        conn.execute("UPDATE work_characters SET portrait_url=?,updated_at=? WHERE id=?", (url, now(), asset_id))
                if kind == "character" and asset_id in by_id:
                    by_id[asset_id]["portrait"] = url
                report["images_repaired"] += 1
                if kind == "character":
                    cutout_note = engine_cutout_note()
                    if cutout_note:
                        image_warnings.append(f'角色「{name}」（Agent 6 补齐）：{cutout_note}')
            except Exception as image_error:
                report["image_failures"].append(f'{kind}「{name}」：{str(image_error)[:160]}')
                image_warnings.append(f'Agent 6 补图失败：{kind}「{name}」{str(image_error)[:160]}')
            update_job(db_path, job_id, stage="agent5",
                       progress=95 + int(2 * (i + 1) / max(1, len(jobs))),
                       message=f'Agent 6 自检：补齐缺失图片（{i + 1}/{len(jobs)}）')

    # ---------- C. 前端兜底校验 ----------
    try:
        html_text = HTML_PATH.read_text(encoding="utf-8")
        report["frontend_fallback"] = {
            "player_background_html": "playerBackgroundHtml" in html_text,
            "placeholder_style": "player-bg-missing" in html_text,
        }
        if not report["frontend_fallback"]["player_background_html"]:
            report["notes"].append("页面缺少 playerBackgroundHtml 兜底函数，预览可能整片空白")
    except Exception as html_error:
        report["frontend_fallback"] = {"error": str(html_error)[:120]}
    if report["placeholders"]:
        report["status"] = "warning"
    elif report["image_failures"]:
        report["status"] = "partial"
    log_step(db_path, job_id, "agent5",
             f'Agent 6 自检完成：节点 {report["checked_nodes"]} 个、残留占位 {report["placeholders"]} 个、'
             f'补图 {report["images_repaired"]} 张、前端兜底 '
             f'{"就绪" if report["frontend_fallback"].get("player_background_html") else "缺失"}', 97)
    return report



def image_generate(prompt: str, name: str, kind: str = 'scene', transparent: bool = False,
                   negative: str = '') -> str:
    """把提示词交给当前图片引擎（默认本机 ComfyUI）并返回素材库 URL。"""
    if not image_engine_enabled():
        return ''
    try:
        engine_prompt = engine_build_prompt(kind, prompt)
        return engine_generate_image(
            engine_prompt,
            kind,
            transparent=transparent,
            negative_prompt=negative or engine_default_negative(kind),
        )
    except Exception as e:
        raise RuntimeError(f'{name} 图片生成失败：{str(e)[:200]}')


ARCHITECT_SYSTEM = (
    '你是 StoryForge 的内容提示词设计师（Prompt Architect）。你的任务不是改写小说，也不是重新决定剧情，'
    '而是把游戏导演的演出脚本，结合 Story Bible 与剧情结构，翻译成下游图像模型可以执行的分类化生成规格。'
    '规则：原著事实、人物关系、时间线不得修改；区分角色恒定信息与当前场景变量；背景图默认不含人物、文字、水印；'
    '人物必须沿用角色档案的脸型、发型、发色、服装与体型；信息不足就留空并在 notes 里说明，不要猜测补造；'
    '每个字段只能从给定取值表里选英文选项，不要自造词；输出必须是指定 JSON，不要在 JSON 之外写任何解释。'
)


def design_prompt_specs(style: str, bible: dict, characters: list, locations: list) -> dict:
    """Agent 4：把角色 / 地点资料翻译成两套五级分类规格（拼装由 prompt_taxonomy 确定性完成）。"""
    brief = {
        'style': style,
        'world': {k: (bible or {}).get(k, '') for k in ('era', 'setting', 'tone', 'rules', 'summary')},
        'characters': [{'name': c.get('name', ''), 'role': c.get('role', ''), 'age': c.get('age', ''),
                        'appearance': c.get('appearance', ''), 'personality': c.get('personality', ''),
                        'background': c.get('background', '')} for c in characters],
        'locations': [{'name': l.get('name', ''), 'description': l.get('description', ''),
                       'visual_features': l.get('visual_features', ''),
                       'time_or_weather': l.get('time_or_weather', '')} for l in locations],
    }
    instruction = (
        '项目视觉规范：' + style + '\n'
        '请为下面每个角色、每个地点各输出一条分类化图片规格，并给出 1-3 个关键场景的对白任务卡。\n'
        '要求：1) name 与输入完全一致，不能遗漏；2) spec 的每个字段只能从取值表的英文选项里原样选择，'
        '无法判断就留空字符串；3) notes 用中文为每个一级分类写一句依据，键固定为 C1..C5 / B1..B5；'
        '4) source_quote 必须照抄原著原句（≤60字）；5) 不得新增原著没有的身份、年代与关键设定；'
        '6) must_not_include 用英文列出这张图绝对不该出现的元素。\n'
        '输出结构：{"project":{"style":"","visual_bible":[""]},'
        '"characters":[{"name":"","character_id":"char_001","source_quote":"","notes":{"C1":"","C2":"","C3":"","C4":"","C5":""},'
        '"spec":{"gender":"female"},"must_not_include":["text"]}],'
        '"backgrounds":[{"name":"","scene_id":"scene_001","source_quote":"","notes":{"B1":"","B2":"","B3":"","B4":"","B5":""},'
        '"spec":{"space type":"indoor"},"must_not_include":["people"]}],'
        '"dialogue_tasks":[{"scene_id":"scene_001","speakers":[""],"scene_goal":"","emotional_progression":[""],'
        '"knowledge_constraints":[""],"canon_constraints":[""],"output_fields":["speaker_id","text","emotion","delivery","node_id"]}]}\n'
        '【人物分类取值表】\n' + taxonomy.codebook('character') + '\n'
        '【背景分类取值表】\n' + taxonomy.codebook('background') + '\n'
        '输入资料：\n' + json.dumps(brief, ensure_ascii=False)
    )
    out = {'characters': {}, 'backgrounds': {}, 'dialogue_tasks': [], 'project': {}}
    try:
        data = parse_json(call_llm('architect', ARCHITECT_SYSTEM, instruction, 0.2))
    except Exception as exc:
        out['error'] = str(exc)[:200]
        return out
    out['project'] = data.get('project') or {}
    for key, kind in (('characters', 'character'), ('backgrounds', 'background')):
        bucket = {}
        for item in data.get(key) or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get('name') or '').strip()
            if not name:
                continue
            spec = taxonomy.normalize(kind, item.get('spec'))
            bucket[name] = {
                'spec': spec,
                'source_quote': str(item.get('source_quote') or '').strip(),
                'must_not_include': [str(x) for x in (item.get('must_not_include') or []) if str(x).strip()],
                'notes': item.get('notes') if isinstance(item.get('notes'), dict) else {},
                'coverage': taxonomy.coverage(kind, spec),
                'id': str(item.get('character_id') or item.get('scene_id') or ''),
            }
        out[key] = bucket
    tasks = data.get('dialogue_tasks')
    out['dialogue_tasks'] = [x for x in tasks if isinstance(x, dict)][:6] if isinstance(tasks, list) else []
    return out


def wait_art_decision(db_path: Path, job_id: str, plan: list) -> dict | None:
    """把待绘制的提示词清单写进任务，等待前端弹窗确认。

    返回决策 JSON（{'action':'as_is'|'edited','items':[...]}）；
    超时或未收到决策时返回 None，调用方按原提示词继续。
    """
    timeout = int(os.getenv('ART_REVIEW_TIMEOUT', '1800'))
    payload = json.dumps(plan, ensure_ascii=False)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            'UPDATE ai_jobs SET stage=?, status=?, message=?, progress=?, art_pending_json=?, art_decision_json=?, updated_at=? WHERE id=?',
            ('art_review', 'running', f'等待确认 {len(plan)} 张图片的提示词（可在弹窗中修改后绘制）', 68,
             payload, '', now(), job_id),
        )
        conn.commit()
    finally:
        conn.close()

    deadline = time.time() + max(60, timeout)
    last_beat = 0.0
    while time.time() < deadline:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute('SELECT art_decision_json, status FROM ai_jobs WHERE id=?', (job_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        if (row['status'] or '').lower() in {'cancelled', 'canceled', 'failed'}:
            return None
        raw = (row['art_decision_json'] or '').strip()
        if raw:
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        if time.time() - last_beat > 45:
            last_beat = time.time()
            remaining = int(deadline - time.time())
            update_job(db_path, job_id, message=f'等待确认提示词，{remaining} 秒后自动按原提示词绘制')
        time.sleep(2)
    return None


def apply_art_decision(plan: list, decision: dict | None) -> list:
    """按用户决定覆盖提示词；action != 'edited' 时原样返回。"""
    if not decision or str(decision.get('action', '')).lower() != 'edited':
        return plan
    edits = {}
    for item in decision.get('items') or []:
        if isinstance(item, dict) and item.get('id'):
            text = (item.get('prompt') or '').strip()
            if text:
                edits[str(item['id'])] = text
    for item in plan:
        text = edits.get(item.get('id'))
        if text and text != (item.get('prompt') or '').strip():
            item['prompt_cn'] = item.get('prompt_cn') or ''
            item['prompt_original'] = item.get('prompt', '')
            item['prompt'] = text
            item['edited'] = True
    return plan


def run_pipeline(db_path: Path, job_id: str, work_id: int, options: dict):
    conn=sqlite3.connect(db_path); conn.row_factory=sqlite3.Row
    try:
        work=conn.execute('SELECT * FROM works WHERE id=?',(work_id,)).fetchone()
        if not work or not work['source_path']: raise RuntimeError('作品没有可读取的小说文件，请重新导入小说')
        novel_path=(BASE/work['source_path']).resolve()
        if not novel_path.exists(): raise RuntimeError('原始小说文件不存在')
        log_step(db_path,job_id,'preprocess','正在解析小说文件',4)
        raw=extract_text(novel_path)
        if len(raw.strip())<20: raise RuntimeError('小说正文太短或无法从文件中提取文字；扫描版 PDF 需要先 OCR')
        if len(raw)>700000: raw=raw[:700000]
        chapters=split_chapters(raw)
        if options.get('scope')=='first' : chapters=chapters[:1]
        if not chapters: raise RuntimeError('没有识别到有效章节')

        # Agent 1: per-chunk analysis + consolidated story bible.
        log_step(db_path,job_id,'agent1','Agent 1 正在阅读原著、提取人物和世界观',10)
        extracts=[]
        for idx,ch in enumerate(chapters):
            prompt=f'''请分析下面这段中文小说，严格只提取原文明确支持的信息，不要猜测。输出 JSON：{{"characters":[{{"name":"","role":"","age":"","pronouns":"","appearance":"","personality":"","background":"","goals":"","secrets":"","relations":[{{"target":"","relation":""}}],"voice":"","sample_lines":[""],"evidence":[{{"quote":"原文短句","chapter":"{ch['title']}"}}]}}],"locations":[{{"name":"","description":"","visual_features":"","time_or_weather":""}}],"events":[{{"event":"","cause":"","result":"","characters":[],"chapter":"{ch['title']}"}}],"summary":""}}\n章节：{ch['title']}\n正文：\n{ch['text']}'''
            data=parse_json(call_llm('story','你是严谨的长篇小说分析师。只输出 JSON，不编造。',prompt))
            extracts.append(data)
            update_job(db_path,job_id,stage='agent1',progress=10+int(18*(idx+1)/len(chapters)),message=f'Agent 1 正在分析原著（{idx+1}/{len(chapters)}）')
        merged_prompt='请合并以下分段分析，去重并统一人物/地点名称。保留证据出处。输出 JSON：{"characters":[],"locations":[],"events":[],"world_rules":[],"timeline":[],"overall_summary":"","style_guide":""}。不得新增原文没有的信息。\n'+json.dumps(extracts,ensure_ascii=False)
        bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',merged_prompt))
        characters=bible.get('characters',[])[:40]; locations=bible.get('locations',[])[:30]
        if not characters:
            # 合并步骤偶尔会把数组留空，补一次强制要求，避免后续人物/图片阶段整体空转。
            retry_bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',
                merged_prompt+'。注意：characters 与 locations 两个数组不得为空，必须覆盖原文里所有有名有姓的角色和主要地点。',0.1))
            if retry_bible.get('characters'):
                bible=retry_bible
                characters=bible.get('characters',[])[:40]; locations=bible.get('locations',[])[:30]

        # Agent 2: screenplay-first adaptation (outline -> scene plan -> playable script).
        # The model must not simply segment and relabel the source prose.
        log_step(db_path,job_id,'agent2_outline','Agent 2A 正在提取剧情骨架',34)
        game_chapters=[]
        adaptation_reports=[]
        for idx,ch in enumerate(chapters):
            adapt_rule={'faithful':'严格忠于原著：不得改变关键事件、人物身份、动机、因果和结局；允许压缩描写、调整叙事媒介，但不得编造改变事实的情节。互动只允许在不改变原著结果的前提下提供观察/态度选择。',
                        'light':'保留原著主线、人物动机和结局；可增加少量有反馈的互动支线，但不得覆盖原著关键事实。',
                        'deep':'保留原著核心事件和人物弧光；可扩展支线与结局，但每项新增内容必须明确标记为 AI 创作。'}.get(options.get('adaptation','faithful'),'严格忠于原著。')
            # Pass A: extract only dramatic beats. This is not a prose summary.
            outline_prompt=f'''你是影视/互动叙事的「剧情总编」。阅读原著后，只提取可被演出的剧情骨架，不要改写原文。
输出严格 JSON：{{"chapter_title":"{ch['title']}","logline":"一句话概括本章戏剧冲突","events":[{{"event_id":"E1","order":1,"event":"发生了什么（客观事实）","cause":"原因","consequence":"结果/悬念","characters":["人物名"],"location":"地点","must_preserve":true,"source_evidence":"原文短引，最多40字"}}],"character_arcs":[{{"character":"","goal":"","tactic":"","emotional_turn":""}}],"mysteries":["本章建立但未解答的悬念"],"facts_not_to_invent":["不可擅自补充的事实"]}}。
规则：1. 按因果而非段落顺序归纳；2. 合并重复描写；3. 不要把天气、衣服、家具等细节当成独立剧情事件，除非它推动冲突；4. 不新增原文没有的身份、动机、对白和结果；5. 事件通常 5-12 个，按本章实际复杂度决定，不要凑数。
改编约束：{adapt_rule}
章节：{ch['title']}\n原著：\n{ch['text']}'''
            outline=parse_json(call_llm('writer','你是严谨的影视剧情总编。只输出 JSON，不得把原文段落复制成事件。',outline_prompt,0.15), stage=f'Agent 2A 剧情骨架：{ch["title"]}')
            events=outline.get('events',[])
            if not events: raise RuntimeError(f'章节「{ch["title"]}」未能提取剧情骨架')
            update_job(db_path,job_id,stage='agent2_sceneplan',progress=36+int(4*(idx+1)/len(chapters)),message=f'Agent 2A 已提取剧情骨架（{idx+1}/{len(chapters)}）')

            # Pass B: turn dramatic beats into shootable scenes.
            scene_prompt=f'''你是视觉小说的「分场编剧」。请根据剧情骨架设计可演出的场景表，不要写最终台词。
输出严格 JSON：{{"scenes":[{{"scene_id":"S1","order":1,"location":"具体地点","time":"时间/天气（原文有才写）","purpose":"本场戏的戏剧目的","event_ids":["E1"],"cast":["人物"],"opening_image":"开场画面，具体可绘制","actions":["可被画面表现的动作"],"dialogue_beats":["谁需要对谁说什么（只概述，不编造原句）"],"essential_information":["玩家必须知道的信息，尽量通过对白/道具/画面传达"],"compress_or_omit":["可以省略或压缩的重复说明"],"exit_hook":"场景结束时留下的悬念/转场"}}]}}。
规则：场景按地点/时间/戏剧目标变化切分，不按原文段落机械切分；一个场景围绕一个主要冲突；重要事件不能遗漏；不要把人物档案、组织百科、地理介绍整段塞进旁白；能通过背景、人物动作、道具表达的信息不要用旁白解释。场景数量按实际决定，不要为了数量拆碎。
剧情骨架：{json.dumps(outline,ensure_ascii=False)}
原著全文（仅用于核对事实）：\n{ch['text']}'''
            scene_plan=parse_json(call_llm('writer','你是成熟视觉小说的分场编剧。输出可执行的分场计划，拒绝文学段落搬运。',scene_prompt,0.2), stage=f'Agent 2B 场景分场：{ch["title"]}')
            scenes=scene_plan.get('scenes',[])
            if not scenes: raise RuntimeError(f'章节「{ch["title"]}」未能生成场景计划')
            update_job(db_path,job_id,stage='agent2_script',progress=40+int(5*(idx+1)/len(chapters)),message=f'Agent 2B 已完成分场设计（{idx+1}/{len(chapters)}）')

            # Pass C: write the playable visual-novel screenplay.
            script_prompt=f'''你是资深视觉小说主编剧。请把「剧情骨架 + 分场计划」写成可直接游玩的互动小说剧本，而不是小说摘要或原文切片。
输出严格 JSON：{{"title":"{ch['title']}","nodes":[{{"id":"n1","type":"scene|narration|dialogue|choice|ending","title":"短标题","speaker":"角色名或空","text":"屏幕上实际呈现的短文本","scene_name":"地点名","source_quote":"支持该节点的原文短引（最多50字）","source_type":"novel|adaptation|ai_interaction","scene_id":"S1","beat_id":"E1","function":"establish|action|dialogue|reveal|choice|transition|cliffhanger","direction":{{"position":"left|center|right","expression":"neutral|happy|sad|angry|surprised|worried","action":"短动作","background":"地点","transition":"fade|cut|none","music_mood":"","sfx":""}},"choices":[{{"id":"c1","text":"玩家选择","targetId":"目标节点ID","conditions":{{"requiresFlags":[],"forbiddenFlags":[]}},"effects":{{"setFlags":[],"clearFlags":[]}}}}]}}]}}。
必须遵守：
A. 旁白：每个旁白节点原则上不超过45个汉字；一个场景最多2条旁白。只交代无法由画面/对白表达的必要信息。禁止复制大段环境、服装、地理、组织背景介绍；详细设定留在世界观/人物资料里。
B. 画面优先：动作、表情、视线、道具、空间关系写进 direction，不要用旁白讲述画面已经能看见的内容。scene 节点用于场景切换/建立画面，text 可以为空或一句极短提示。
C. 对白：保留推动冲突、揭示人物关系、制造悬念的关键原著对白。不要把叙述句伪造成角色说过的话。允许对原著对白做轻微口语整理，但不能改变语义；改写对白 source_type=adaptation。
D. 内心独白：只在原文明确存在主角心理活动时使用，短句化；不得把整段世界观说明伪装成内心独白。
E. 节奏：每个节点只承载一个动作、一个信息点或一句发言。长演讲可以按语义拆成多个 dialogue 节点，但不要机械切句。通常每场 3-8 个节点，按戏剧需要决定；不要为了达到节点数填充内容。
F. 互动：没有真正可供玩家决定的时刻就不要硬塞 choice。忠于原著模式下，选项只能改变观察重点/态度/短暂反馈，不得改变关键事件。每个选项必须有独立的后续反馈节点（至少一个不同节点），不能所有选项直接指向同一个完全相同的后续台词；允许反馈后再汇合。可用 effects.setFlags / effects.clearFlags 设置剧情状态，可用 conditions.requiresFlags / conditions.forbiddenFlags 控制选项可见条件；Flag 使用简短稳定的英文 snake_case 名称。所有 targetId 必须存在。选择节点 text 写简短问题，不要把大段旁白放在 choice 节点里。
G. 事实：关键事件全部来自原著；新增内容标 source_type=ai_interaction；基于原著压缩或重新组织的表达标 adaptation；直接保留的原著内容标 novel。source_quote 必须是原文中真实存在的短引。
H. 结尾：保留本章真实悬念/转折，不擅自制造新结局。节点数量按分场计划合理生成，不再使用固定 8-25 的硬性凑数要求。
改编模式：{adapt_rule}
剧情骨架：{json.dumps(outline,ensure_ascii=False)}
分场计划：{json.dumps(scene_plan,ensure_ascii=False)}
人物资料：{json.dumps(characters,ensure_ascii=False)[:9000]}
原著全文（用于核实，不得照搬）：\n{ch['text']}'''
            out_data=parse_json(call_llm('writer','你是优秀的互动视觉小说编剧。你必须重写成剧本，不是段落切片器。只输出 JSON。',script_prompt,0.25), stage=f'Agent 2C 视觉剧本编写：{ch["title"]}')
            nodes=out_data.get('nodes',[])
            if not nodes: raise RuntimeError(f'章节「{ch["title"]}」没有生成可玩剧本节点')
            # Normalize ids and references before validation.
            seen=set()
            for ni,n in enumerate(nodes):
                n.setdefault('id',f'n{ni+1}');
                if n['id'] in seen: n['id']=f'n{ni+1}_{uuid.uuid4().hex[:4]}'
                seen.add(n['id'])
                n.setdefault('speaker',''); n.setdefault('text',''); n.setdefault('scene_name',''); n.setdefault('sceneId',''); n.setdefault('choices',[])
                n.setdefault('source_type','adaptation'); n.setdefault('source_quote','')
                if n.get('type') not in {'scene','narration','dialogue','choice','ending'}: n['type']='narration'
                n['scene_id']=n.get('scene_id','')
                if n.get('type')=='choice' and len(n.get('choices',[]))<2:
                    n['choices']=[]
                    n['type']='narration'
            ids={n['id'] for n in nodes}
            for n in nodes:
                for choice in n.get('choices',[]):
                    if choice.get('targetId') not in ids: choice['targetId']=''
            # Deterministic screenplay QA. Long copied prose and fake choices are release blockers.
            issues=[]
            for n in nodes:
                txt=(n.get('text') or '').strip()
                if n.get('type')=='narration' and len(txt)>45:
                    issues.append({'severity':'warning' if len(txt)<=90 else 'error','node_id':n['id'],'message':f'旁白超过建议长度（{len(txt)}字），应压缩或拆成动作/对白/场景演出。'})
                if n.get('type')=='choice':
                    targets=[c.get('targetId') for c in n.get('choices',[])]
                    if any(not t for t in targets): issues.append({'severity':'error','node_id':n['id'],'message':'互动选项存在无效目标节点。'})
                    if len(set(targets))<len(targets): issues.append({'severity':'warning','node_id':n['id'],'message':'多个选项指向同一节点，请确认是否有不同反馈。'})
                if n.get('type')=='narration' and len(txt)>55 and n.get('source_quote') and n.get('source_quote') in txt:
                    issues.append({'severity':'warning','node_id':n['id'],'message':'旁白含原文长句，检查是否只是复制小说。'})
            # One targeted repair pass if structural screenplay errors remain.
            if any(x['severity']=='error' for x in issues):
                repair_prompt=f'''请修复下面剧本中的 QA 错误。重点：旁白超过90字必须压缩，拆分成画面动作/对白/短旁白；选项必须有有效且有差异反馈的目标；不得丢失剧情骨架中的关键事件；不得添加原著未支持的事实。只输出完整 JSON：{{"title":"{ch['title']}","nodes":[...]}}。
QA 错误：{json.dumps(issues,ensure_ascii=False)}
剧情骨架：{json.dumps(outline,ensure_ascii=False)}
原剧本：{json.dumps({'nodes':nodes},ensure_ascii=False)}'''
                repaired=parse_json(call_llm('writer','你是剧本审查后的修订编剧。只输出 JSON。',repair_prompt,0.15))
                if repaired.get('nodes'): nodes=repaired['nodes']
                # normalize ids and invalid targets after repair
                ids={n.get('id') for n in nodes}
                for n in nodes:
                    n.setdefault('id','node_'+uuid.uuid4().hex[:8]); n.setdefault('speaker',''); n.setdefault('text',''); n.setdefault('choices',[]); n.setdefault('scene_name',''); n.setdefault('sceneId',''); n.setdefault('source_type','adaptation'); n.setdefault('source_quote','')
                    if n.get('type') not in {'scene','narration','dialogue','choice','ending'}: n['type']='narration'
                    for c in n.get('choices',[]):
                        if c.get('targetId') not in ids: c['targetId']=''
            # Re-run concise checks after repair so the editor report reflects the final script.
            final_long=[{'node_id':n.get('id'),'length':len((n.get('text') or '').strip()),'title':n.get('title','')} for n in nodes if n.get('type')=='narration' and len((n.get('text') or '').strip())>45]
            final_issues=[]
            for n in nodes:
                if n.get('type')=='choice':
                    targets=[c.get('targetId') for c in n.get('choices',[])]
                    if any(not t for t in targets): final_issues.append({'severity':'error','node_id':n.get('id'),'message':'互动选项存在无效目标节点。'})
                    if len(set(targets))<len(targets): final_issues.append({'severity':'warning','node_id':n.get('id'),'message':'多个选项指向同一节点，需人工确认是否有差异反馈。'})
                if n.get('type')=='narration' and len((n.get('text') or '').strip())>90:
                    final_issues.append({'severity':'error','node_id':n.get('id'),'message':'旁白仍超过90字，建议人工拆分或压缩。'})
            issues=final_issues
            # Save scene plan and source outline for editor-side inspection/revision.
            game_chapters.append({'id':'chapter_'+uuid.uuid4().hex[:10],'title':out_data.get('title') or ch['title'],'nodes':nodes,'scenePlan':scene_plan.get('scenes',[]),'plotOutline':outline})
            adaptation_reports.append({'chapter':ch['title'],'scene_count':len(scenes),'event_count':len(events),'node_count':len(nodes),'narration_count':sum(1 for n in nodes if n.get('type')=='narration'),'dialogue_count':sum(1 for n in nodes if n.get('type')=='dialogue'),'choice_count':sum(1 for n in nodes if n.get('type')=='choice'),'long_narrations':final_long,'issues':issues})
            update_job(db_path,job_id,stage='agent2_script',progress=45+int(10*(idx+1)/len(chapters)),message=f'Agent 2C 已完成剧本编写（{idx+1}/{len(chapters)}）')

        # Agent 3: staging and dialogue polish (handled by the shared DeepSeek model).
        log_step(db_path,job_id,'agent3','Agent 3 正在设计镜头、人物位置和演出',57)
        for ci,chapter in enumerate(game_chapters):
            compact=[{'id':n['id'],'type':n['type'],'speaker':n['speaker'],'text':n['text'],'scene_name':n.get('scene_name','')} for n in chapter['nodes']]
            prompt='为这些视觉小说节点补充演出设计。只能使用固定位置 left/center/right，动作使用简短中文；不要改变剧情事实。background 必须从地点清单里原样复制一个名字（清单里都不合适就留空，不要自创新地名）：'+json.dumps([x.get('name','') for x in locations[:30] if x.get('name')],ensure_ascii=False)+'。输出 JSON：{"nodes":[{"id":"原节点id","position":"left|center|right","expression":"neutral|happy|sad|angry|surprised|worried","action":"","background":"","transition":"fade|cut|none","music_mood":"","sfx":"","text":"如需轻微口语润色的完整台词；无修改则原样"}]}\n'+json.dumps(compact,ensure_ascii=False)
            staging=parse_json(call_llm('director','你是视觉小说导演，输出严格 JSON。',prompt,0.2))
            stage_map={x.get('id'):x for x in staging.get('nodes',[])}
            for node in chapter['nodes']:
                s=stage_map.get(node['id'],{})
                node['direction']={k:s.get(k,(node.get('direction') or {}).get(k,'')) for k in ('position','expression','action','background','transition','music_mood','sfx')}
                if node['type']=='dialogue' and s.get('text'): node['text']=s['text']

        # Agent 4（v12.4）：内容提示词设计师 —— 输出五级分类化生成规格；缺失时回退到旧的美术提示词 Agent。
        log_step(db_path,job_id,'agent4_prompt','Agent 4（内容提示词设计师）正在按五级分类体系整理图片提示词',62)
        style=options.get('art_style','日系二次元视觉小说插画，精致线稿，统一色彩体系')
        char_records=[]
        image_warnings=[]
        character_art_prompts={}
        scene_art_prompts={}
        character_taxonomy={}
        scene_taxonomy={}
        character_specs={}
        scene_specs={}
        character_negative={}
        scene_negative={}
        art_brief={
            'style':style,
            'characters':[{'name':c.get('name',''),'role':c.get('role',''),'appearance':c.get('appearance',''),'personality':c.get('personality',''),'background':c.get('background','')} for c in characters[:12]],
            'locations':[{'name':loc.get('name',''),'description':loc.get('description',''),'visual_features':loc.get('visual_features',''),'time_or_weather':loc.get('time_or_weather','')} for loc in locations[:12]],
        }
        # 本地 SD1.5 只认英文 tag，因此同时保留英文分类拼装；云端 Seedream 用中文说明。
        local_engine = image_provider() == 'local_comfyui'
        background_word = 'plain white background' if local_engine else '透明背景'
        specs=design_prompt_specs(style,bible,characters[:8],locations[:8])
        character_art_prompts_en={}
        character_art_prompts_cn={}
        character_art_quotes={}
        scene_art_prompts_en={}
        scene_art_prompts_cn={}
        scene_art_quotes={}
        for name,info in (specs.get('characters') or {}).items():
            character_specs[name]=info
            character_art_prompts_en[name]=taxonomy.compose_en('character',info['spec'])
            character_art_prompts_cn[name]=taxonomy.compose_cn('character',info['spec'])
            character_art_quotes[name]=info.get('source_quote','')
            character_taxonomy[name]=taxonomy.breakdown('character',info['spec'])
            character_negative[name]=taxonomy.negative('character',info.get('must_not_include'))
        for name,info in (specs.get('backgrounds') or {}).items():
            scene_specs[name]=info
            scene_art_prompts_en[name]=taxonomy.compose_en('background',info['spec'])
            scene_art_prompts_cn[name]=taxonomy.compose_cn('background',info['spec'])
            scene_art_quotes[name]=info.get('source_quote','')
            scene_taxonomy[name]=taxonomy.breakdown('background',info['spec'])
            scene_negative[name]=taxonomy.negative('background',info.get('must_not_include'))
        if character_taxonomy or scene_taxonomy:
            cov=[x['coverage']['ratio'] for x in list(character_specs.values())+list(scene_specs.values())]
            log_step(db_path,job_id,'agent4_prompt',f'Agent 4 完成分类规格：人物 {len(character_taxonomy)} 条、背景 {len(scene_taxonomy)} 条，分类填充度均值 {round(sum(cov)/len(cov),2) if cov else 0}',64)
        missing_char=[c.get('name') for c in characters[:12] if c.get('name') and c.get('name') not in character_taxonomy]
        missing_scene=[l.get('name') for l in locations[:12] if l.get('name') and l.get('name') not in scene_taxonomy]
        art_result={}
        if missing_char or missing_scene:
            log_step(db_path,job_id,'agent4','Agent 5 正在为缺失的分类规格补写美术提示词（兜底）',64)
            fb_prompt=('美术资料：'+json.dumps(art_brief,ensure_ascii=False)+
                '。请输出 JSON：{"characters":[{"name":"原角色名","source_quote":"原文照抄、支撑外观的短句","prompt":"中文全身立绘提示词，单人、'+background_word+'、全身不裁切、无文字水印","prompt_en":"English danbooru tags: masterpiece, best quality, 1 character, full body, standing, plain white background, no text"}],'
                '"locations":[{"name":"原地点名","source_quote":"原文照抄、支撑外观的短句","prompt":"中文横向16:9背景提示词，无人、无文字水印","prompt_en":"English tags: masterpiece, best quality, anime background, no humans, wide shot, no text"}]}。每个角色与地点都要对应输出，名称完全一致，prompt_en 只能是英文逗号标签。')
            art_result=parse_json(call_llm('art','你是视觉小说美术总监。为角色立绘和场景背景编写可直接用于图像生成模型的提示词，必须来自小说原文，不得凭空增补原著没有的身份特征，统一整部作品画风。只输出 JSON。',fb_prompt,0.25))
        for x in art_result.get('characters',[]) or []:
            name=x.get('name')
            if not name: continue
            character_art_prompts_en.setdefault(name, x.get('prompt_en') or x.get('prompt',''))
            character_art_prompts_cn.setdefault(name, x.get('prompt',''))
            character_art_quotes.setdefault(name, x.get('source_quote',''))
        for x in art_result.get('locations',[]) or []:
            name=x.get('name')
            if not name: continue
            scene_art_prompts_en.setdefault(name, x.get('prompt_en') or x.get('prompt',''))
            scene_art_prompts_cn.setdefault(name, x.get('prompt',''))
            scene_art_quotes.setdefault(name, x.get('source_quote',''))
        if local_engine:
            character_art_prompts=dict(character_art_prompts_en); scene_art_prompts=dict(scene_art_prompts_en)
        else:
            character_art_prompts=dict(character_art_prompts_cn); scene_art_prompts=dict(scene_art_prompts_cn)
        for i,c in enumerate(characters[:12]):
            name=c.get('name') or f'角色{i+1}'
            char_records.append({'id':'character_'+uuid.uuid4().hex[:12],'name':name,'role':c.get('role',''),'age':c.get('age',''),'pronouns':c.get('pronouns',''),'bio':'；'.join(x for x in [c.get('appearance',''),c.get('personality',''),c.get('background',''),c.get('goals',''),c.get('secrets','')] if x),'relations':json.dumps(c.get('relations',[]),ensure_ascii=False),'voice':c.get('voice',''),'sampleLines':'\n'.join(c.get('sample_lines',[])[:5]),'portrait':'','artPrompt':character_art_prompts.get(name,''),'expressions':[],'evidence':c.get('evidence',[]),'dialogueStyle':{'bubble':'soft','decoration':'minimal','nameColor':'#2563eb'}})
            update_job(db_path,job_id,stage='agent4',progress=64+int(18*(i+1)/max(1,min(len(characters),12))),message=f'Agent 4 正在制作人物资产（{i+1}/{min(len(characters),12)}）')
        scene_records=[]
        # 图片阶段统一走 image_engine：默认本机 ComfyUI，失败只记警告不中断文字流程。
        engine_on=image_engine_enabled()
        engine_provider=image_provider()
        quota=image_asset_limit() or 12
        char_total=min(len(characters),12)
        char_quota=min(char_total,quota)
        scene_total=min(len(locations),12)
        scene_quota=min(scene_total,quota)
        char_w,char_h=engine_character_size()
        scene_w,scene_h=engine_scene_size()

        # v12.3 图片提示词清单：先让用户在前端弹窗确认/修改，再真正绘制。
        art_plan=[]
        if engine_on:
            for i in range(char_quota):
                c=characters[i]; rec=char_records[i]; nm=rec['name']
                default_prompt=(character_art_prompts.get(nm)
                    or (f'visual novel character sprite, 1 character, full body, standing, plain white background, detailed face, clean lineart, role: {c.get("role","")}'
                        if engine_provider=='local_comfyui'
                        else f'高质量视觉小说角色全身立绘，单人，角色居中，完整身体不裁切。统一画风：{style}。角色：{nm}。身份：{c.get("role","")}。外貌：{c.get("appearance","")}。性格气质：{c.get("personality","")}。服装符合其背景。无文字，无水印。'))
                art_plan.append({'id':'char:'+rec['id'],'kind':'character','category':'人物立绘','name':nm,
                                 'prompt':default_prompt,'prompt_cn':character_art_prompts_cn.get(nm,''),
                                 'source_quote':character_art_quotes.get(nm,''),
                                 'width':char_w,'height':char_h,'asset_id':rec['id'],
                                 'taxonomy':character_taxonomy.get(nm,[]),'spec':character_specs.get(nm,{}).get('spec',{}),
                                 'negative':character_negative.get(nm,''),'coverage':character_specs.get(nm,{}).get('coverage',{}),
                                 'notes':character_specs.get(nm,{}).get('notes',{}),'cutout':engine_provider=='local_comfyui'})
            for i in range(scene_quota):
                loc=locations[i]; nm=loc.get('name') or f'场景{i+1}'
                default_prompt=(scene_art_prompts.get(nm)
                    or ('anime visual novel background illustration, scenery, no humans, wide shot, detailed environment'
                        if engine_provider=='local_comfyui'
                        else f'视觉小说背景场景插画，横向 16:9，无人物，无文字，无水印。画风：{style}。地点：{nm}。环境描述：{loc.get("description","")}。视觉特征：{loc.get("visual_features","")}。时间天气：{loc.get("time_or_weather","")}。构图适合角色立绘叠加，背景层次清晰。'))
                art_plan.append({'id':f'scene:{i}','kind':'scene','category':'场景背景','name':nm,
                                 'prompt':default_prompt,'prompt_cn':scene_art_prompts_cn.get(nm,''),
                                 'source_quote':scene_art_quotes.get(nm,''),
                                 'width':scene_w,'height':scene_h,'asset_id':f'scene_{i}',
                                 'taxonomy':scene_taxonomy.get(nm,[]),'spec':scene_specs.get(nm,{}).get('spec',{}),
                                 'negative':scene_negative.get(nm,''),'coverage':scene_specs.get(nm,{}).get('coverage',{}),
                                 'notes':scene_specs.get(nm,{}).get('notes',{}),'cutout':False})

        prompt_overrides={}
        if art_plan and os.getenv('ART_REVIEW','1').lower() not in {'0','false','off','no'}:
            decision=wait_art_decision(db_path,job_id,art_plan)
            art_plan=apply_art_decision(art_plan,decision)
            edited=[x['name'] for x in art_plan if x.get('edited')]
            if edited:
                log_step(db_path,job_id,'image_assets','已按你修改后的提示词绘制：'+'、'.join(edited[:6]),71)
            elif decision:
                log_step(db_path,job_id,'image_assets','已确认提示词，开始按原提示词绘制',71)
            else:
                log_step(db_path,job_id,'image_assets','未收到确认，已按原提示词继续绘制',71)
        prompt_overrides={x['id']:x['prompt'] for x in art_plan}

        if engine_on:
            log_step(db_path,job_id,'image_assets',f'图片引擎 {engine_provider}：正在生成角色立绘（计划 {char_quota} 张，单张失败不会中断文字流程）',72)
            for i in range(char_quota):
                c=characters[i]; record=char_records[i]; name=record['name']
                p=prompt_overrides.get('char:'+record['id']) or character_art_prompts.get(name) or ''
                use_transparent=(engine_provider!='local_comfyui')
                try:
                    record['portrait']=image_generate(p,name,kind='character',transparent=use_transparent,
                                                       negative=character_negative.get(name,''))
                    cutout_note=engine_cutout_note()
                    if cutout_note: image_warnings.append(f'角色「{name}」：{cutout_note}')
                except Exception as image_error:
                    image_warnings.append(f'角色「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=72+int(8*(i+1)/max(1,char_quota)),message=f'本地图片生成：角色立绘（{i+1}/{char_quota}）')
            if char_quota<char_total:
                log_step(db_path,job_id,'image_assets',f'角色立绘按 IMAGE_ASSET_LIMIT={quota} 只生成前 {char_quota} 位；其余角色保留美术提示词',80)
        else:
            log_step(db_path,job_id,'image_assets','未启用图片引擎（IMAGE_PROVIDER=none），已跳过图片生成；人物资料和美术提示词继续保留',82)
        for i,loc in enumerate(locations[:12]):
            name=loc.get('name') or f'场景{i+1}'; url=''
            if engine_on and i<scene_quota:
                p=prompt_overrides.get(f'scene:{i}') or scene_art_prompts.get(name) or ''
                use_transparent=False
                try:
                    url=image_generate(p,name,kind='scene',transparent=use_transparent,
                                       negative=scene_negative.get(name,''))
                except Exception as image_error:
                    image_warnings.append(f'场景「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=80+int(10*(i+1)/max(1,scene_quota)),message=f'本地图片生成：场景背景（{i+1}/{scene_quota}）')
            file_name=url.rsplit('/',1)[-1] if url else ''
            file_path='uploads/ai_assets/'+file_name if file_name else ''
            scene_records.append((work_id,name,'背景场景',loc.get('description',''),file_name,file_path,url,0,'image/png' if url else '',now()))
        if engine_on and scene_quota<scene_total:
            log_step(db_path,job_id,'image_assets',f'场景背景按 IMAGE_ASSET_LIMIT={quota} 只生成前 {scene_quota} 个地点；其余保留美术提示词',90)

        # Agent 5: DeepSeek QA review + deterministic engine assembly.
        log_step(db_path,job_id,'agent5','Agent 5 正在组装游戏并执行结构检查',92)
        qa_input=[{'title':ch['title'],'nodes':[{'id':n['id'],'type':n['type'],'text':n.get('text',''),'choices':n.get('choices',[]),'source_type':n.get('source_type','novel')} for n in ch['nodes']]} for ch in game_chapters]
        qa=parse_json(call_llm('engineer','你是视觉小说 QA。只检查结构和原著忠实度风险，不要重写故事。输出严格 JSON。','检查以下剧情结构，输出 {"issues":[{"severity":"warning|error","layer":"structure|fidelity|character|timeline|causality|branching","chapter":"","node_id":"","message":"","suggestion":""}],"summary":""}。六层审核：structure检查节点结构/空内容/场景节奏；fidelity检查原著关键事件是否遗漏、事实是否被改写；character检查人物身份/关系/性格/说话者串台；timeline检查时间地点顺序；causality检查动机、因果、事件结果是否断裂；branching检查选项目标、反馈差异、Flag条件及分支可达性。不要把不确定推断当作错误，说明证据和修复建议。\n'+json.dumps(qa_input,ensure_ascii=False)[:50000],0.1))
        for chapter in game_chapters:
            ids={n['id'] for n in chapter['nodes']}
            for node in chapter['nodes']:
                if node['type']=='choice':
                    for choice in node.get('choices',[]):
                        if choice.get('targetId') and choice['targetId'] not in ids: choice['targetId']=''
        story={'version':4,'chapters':game_chapters,'characters':char_records,'worldBible':bible,'qaReport':qa,'adaptationReport':{'method':'plot_outline -> scene_plan -> screenplay -> QA','chapters':adaptation_reports},'generation':{'job_id':job_id,'source_filename':work['source_filename'],'adaptation':options.get('adaptation','faithful'),'created_at':now(),'art_style':style},'artPrompts':{'characters':[{'name':name,'prompt':prompt} for name,prompt in character_art_prompts.items()],'locations':[{'name':name,'prompt':prompt} for name,prompt in scene_art_prompts.items()]},'artReview':[{'id':x['id'],'category':x['category'],'name':x['name'],'prompt':x['prompt'],'prompt_cn':x.get('prompt_cn',''),'source_quote':x.get('source_quote',''),'edited':bool(x.get('edited')),'spec':x.get('spec',{}),'taxonomy':x.get('taxonomy',[]),'coverage':x.get('coverage',{})} for x in art_plan],'promptSpec':{'project':specs.get('project',{}),'characters':character_specs,'backgrounds':scene_specs},'dialogueTasks':specs.get('dialogue_tasks',[])}
        # Deterministic Story Integrity Engine: provenance, continuity, and branch graph checks.
        normalize_story(story, chapters)
        integrity_report = audit_story(story, chapters)
        story['integrity'] = integrity_report
        if not isinstance(qa.get('issues'), list): qa['issues'] = []
        qa['model_review'] = {'summary': qa.get('summary', ''), 'issues': qa.get('issues', [])}
        story['integrity']['model_review'] = qa['model_review']
        for model_issue in qa['issues']:
            layer = model_issue.get('layer') if isinstance(model_issue, dict) else None
            if layer in story['integrity'].get('layers', {}):
                story['integrity']['layers'][layer]['model_issues'] = story['integrity']['layers'][layer].get('model_issues', 0) + 1
        qa['issues'].extend([{k: item.get(k) for k in ('severity','chapter','node_id','message')} for item in integrity_report['issues']])
        qa['integrity_summary'] = integrity_report['summary']

        media_audit={}
        with sqlite3.connect(db_path) as c:
            for row in scene_records: c.execute('''INSERT INTO scenes(work_id,name,category,description,file_name,file_path,preview_url,size,mime_type,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',row)
            scene_map={r[0]:r[1] for r in c.execute('SELECT name,id FROM scenes WHERE work_id=?',(work_id,)).fetchall()}
            character_map={c['name']:c['id'] for c in char_records}
            for chapter in game_chapters:
                for node in chapter['nodes']:
                    scene_name=node.get('scene_name') or (node.get('direction') or {}).get('background') or ''
                    matched=match_scene_id(scene_name, scene_map)
                    node['sceneId']=str(matched) if matched else ''
                # Convert the screenplay's scene plan into real parallel media tracks.
                chapter['backgroundTracks']=[]
                chapter['characterTracks']=[]
                node_list=chapter['nodes']
                for scene in chapter.get('scenePlan',[]):
                    sid=scene.get('scene_id','')
                    indices=[i for i,n in enumerate(node_list) if n.get('scene_id')==sid]
                    if not indices:
                        scene_name=scene.get('location','')
                        indices=[i for i,n in enumerate(node_list) if n.get('scene_name')==scene_name]
                    if not indices: continue
                    first,last=min(indices),max(indices)
                    asset_id=match_scene_id(scene.get('location',''), scene_map)
                    if asset_id:
                        chapter['backgroundTracks'].append({'id':'track_'+uuid.uuid4().hex[:10],'assetId':str(asset_id),'startIndex':first,'duration':last-first+1})
                    for person in scene.get('cast',[]):
                        cid=character_map.get(person)
                        if cid:
                            chapter['characterTracks'].append({'id':'track_'+uuid.uuid4().hex[:10],'assetId':cid,'startIndex':first,'duration':last-first+1})
                _fill_track_gaps(chapter, character_map, {str(v): k for k, v in scene_map.items()})
            c.commit()
            # Agent 6 媒体完整性自检：A 场景关联 / B 图片配额 / C 前端兜底，发现问题就地修复。
            log_step(db_path,job_id,'agent5','Agent 6 正在自检：场景关联、图片配额与预览兜底',93)
            try:
                media_audit=audit_and_repair_media(db_path,job_id,work_id,game_chapters,scene_map,character_map,char_records,engine_on,engine_provider,character_art_prompts,scene_art_prompts,character_negative,scene_negative,image_warnings)
            except Exception as audit_error:
                media_audit={'status':'error','error':str(audit_error)[:200],'scene_links_repaired':0,'images_repaired':0,'placeholders':0}
                image_warnings.append(f'媒体自检异常：{str(audit_error)[:160]}')
            lanes_fixed=assign_lanes(game_chapters)
            media_audit['lanes_assigned']=lanes_fixed
            story['mediaAudit']=media_audit
            from .studio_media import protect_draft
            c.execute("BEGIN IMMEDIATE")
            protect_draft(c, work_id)
            c.execute('''INSERT INTO work_stories(work_id,story_json,updated_at) VALUES(?,?,?) ON CONFLICT(work_id) DO UPDATE SET story_json=excluded.story_json,updated_at=excluded.updated_at''',(work_id,json.dumps(story,ensure_ascii=False),now()))
            for character in char_records:
                c.execute('''INSERT INTO work_characters(id,work_id,name,character_json,portrait_url,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET character_json=excluded.character_json,portrait_url=excluded.portrait_url,updated_at=excluded.updated_at''',(character['id'],work_id,character['name'],json.dumps(character,ensure_ascii=False),character.get('portrait',''),now()))
            c.commit()
        produced_images=[r.get('portrait') for r in char_records if r.get('portrait')]+[s[6] for s in scene_records if s[6]]
        repaired_images=int((media_audit or {}).get('images_repaired') or 0)
        if not engine_on:
            image_status='skipped'
        elif not produced_images and not repaired_images:
            image_status='failed'
        elif image_warnings:
            image_status='partial'
        else:
            image_status='generated'
        result={'characters':len(char_records),'scenes':len(scene_records),'chapters':len(game_chapters),'nodes':sum(len(x['nodes']) for x in game_chapters),'images_enabled':engine_on,'image_provider':engine_provider,'image_status':image_status,'images_generated':len(produced_images)+repaired_images,'media_audit':media_audit,'image_warnings':image_warnings,'art_prompts_generated':True,'qa_issues':len(qa.get('issues',[])),'integrity_status':integrity_report['status'],'integrity_errors':integrity_report['summary']['errors'],'integrity_warnings':integrity_report['summary']['warnings']}
        final_message='互动小说文字内容已生成，可以进入故事编辑器继续调整。'
        if not engine_on:
            final_message='文字流程已完成；未启用本地图片引擎（IMAGE_PROVIDER=none），图片生成已跳过。人物资料和美术提示词已保存。'
        elif image_status=='failed':
            final_message='文字流程已完成；图片引擎（'+engine_provider+'）未能生成任何图片，已跳过。请检查 ComfyUI 是否启动、模型文件名是否正确。剧情与人物资料不受影响。'
        elif image_status=='partial':
            final_message=f'文字流程已完成；图片引擎（{engine_provider}）已生成 {len(produced_images)} 张图片，部分失败已跳过，不影响剧情和人物资料。'
        elif produced_images:
            final_message=f'文字流程已完成；本地图片引擎已生成 {len(produced_images)} 张图片，可进入故事编辑器查看。'
        audit_repaired=int((media_audit or {}).get('scene_links_repaired') or 0)
        if audit_repaired or repaired_images or int((media_audit or {}).get('placeholders') or 0):
            final_message+=f"（Agent 6 自检：修复场景关联 {audit_repaired} 处、补齐图片 {repaired_images} 张、残留占位 {int((media_audit or {}).get('placeholders') or 0)} 处）"
        update_job(db_path,job_id,status='completed',stage='completed',progress=100,message=final_message,result_json=json.dumps(result,ensure_ascii=False),finished_at=now())
    except Exception as exc:
        # Keep the last real stage instead of replacing it with the generic word
        # 'failed'; the UI can then point to the exact stage that stopped.
        failed_stage='unknown'
        try:
            with sqlite3.connect(db_path) as status_conn:
                row=status_conn.execute('SELECT stage FROM ai_jobs WHERE id=?',(job_id,)).fetchone()
                if row and row[0]: failed_stage=row[0]
        except Exception:
            pass
        update_job(db_path,job_id,status='failed',stage=failed_stage,message=str(exc)[:500],finished_at=now())
    finally: conn.close()
