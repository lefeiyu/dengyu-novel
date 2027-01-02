"""StoryForge five-agent novel-to-visual-novel pipeline.
All provider keys are read from environment variables; never sent to the browser.
"""
from __future__ import annotations
import copy, hashlib, json, os, re, sqlite3, time, uuid, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .lanes import assign_lanes
from .story_integrity import normalize_story, audit_story
from . import prompt_taxonomy as taxonomy
from . import visual_templates as vt
from . import visual_pipeline as vp
from . import art_review as areview
from . import art_expressions as axp
from . import pipeline_resume as pres
from . import dialogue_templates as dt
from . import narrative_pipeline as npipeline
from .image_engine import (
    image_enabled as image_engine_enabled,
    generate_image as engine_generate_image,
    edit_image as engine_edit_image,
    build_prompt as engine_build_prompt,
    default_negative as engine_default_negative,
    asset_limit as image_asset_limit,
    provider as image_provider,
    character_size as engine_character_size,
    scene_size as engine_scene_size,
    last_cutout_note as engine_cutout_note,
    cg_asset_limit as image_cg_asset_limit,
    size_for as engine_size_for,
)

BASE = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE / '.env')
except ImportError:
    pass
BASE = Path(os.environ.get("STORYFORGE_DATA", BASE)).resolve()
ASSET_DIR = BASE / 'uploads' / 'ai_assets'
ASSET_DIR.mkdir(parents=True, exist_ok=True)

# All five text-agent roles share one DeepSeek API credential and model.
# Image generation remains a separate service (ARK/Seedream), because text LLM
# credentials do not provide image-generation access.
DEEPSEEK_BASE_URL = os.getenv('DEEPSEEK_BASE_URL', 'https://api.deepseek.com')
DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-flash')
DEEPSEEK_THINKING = os.getenv('DEEPSEEK_THINKING', 'auto').strip().lower()
TEXT_AGENT_ROLES = {'story', 'writer', 'director', 'art', 'dialogue', 'engineer', 'architect',
                    'book_architect', 'story_architect', 'dialogue_playwright', 'voice_director', 'continuity_auditor'}
LLM_CALL_STATS = []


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


def call_llm(role: str, system: str, user: str, temperature=0.2, *, thinking=None, stage_key='', max_tokens=None, timeout=None) -> str:
    """Call the shared DeepSeek model with per-stage thinking and output budgets.

    Backward compatible with positional temperature. Hidden reasoning text is never
    returned or persisted; only the requested JSON artifact is consumed.
    """
    if role not in TEXT_AGENT_ROLES:
        raise RuntimeError(f'未知文字 Agent：{role}')
    key = os.getenv('DEEPSEEK_API_KEY')
    if not key:
        raise RuntimeError('未配置 DEEPSEEK_API_KEY，五个文字 Agent 共用此 Key')
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError('缺少 openai 依赖，请运行 pip install openai')
    skey = (stage_key or role or '').strip().lower()
    think_mode = dt.resolve_thinking(skey, thinking)
    default_timeout = 360 if think_mode == 'enabled' else 240
    effective_timeout = float(timeout or os.getenv('DEEPSEEK_TIMEOUT') or default_timeout)
    budget = int(max_tokens or dt.stage_max_tokens(skey))
    client = OpenAI(api_key=key, base_url=DEEPSEEK_BASE_URL, timeout=effective_timeout, max_retries=2)
    extra_body = {'thinking': {'type': think_mode}}
    effort = os.getenv('DEEPSEEK_REASONING_EFFORT', '').strip()
    if effort and think_mode == 'enabled':
        extra_body['reasoning_effort'] = effort
    t0 = time.time()
    req = {
        'model': DEEPSEEK_MODEL,
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
        'temperature': temperature,
        'max_tokens': budget,
        'response_format': {'type': 'json_object'},
        'extra_body': extra_body,
    }
    try:
        response = client.chat.completions.create(**req)
    except Exception as first_exc:
        # 兼容不同模型/网关对 thinking、max_tokens 上限、temperature 或 response_format 的差异。
        msg = str(first_exc).lower()
        if getattr(first_exc, 'status_code', None) == 400 or any(k in msg for k in ('max_tokens', 'max completion tokens', 'response_format', 'json_object', 'thinking', 'reasoning', 'temperature')):
            if 'thinking' in msg or 'reasoning' in msg:
                req['extra_body'] = {'thinking': {'type': 'disabled'}}
            if 'response_format' in msg or 'json_object' in msg:
                req.pop('response_format', None)
            if 'temperature' in msg:
                req.pop('temperature', None)
            if 'max_tokens' in msg or 'token' in msg or (req.get('max_tokens') and req['max_tokens'] > 8192):
                req['max_tokens'] = min(budget, 8192)
            response = client.chat.completions.create(**req)
        else:
            raise
    content = response.choices[0].message.content or ''
    LLM_CALL_STATS.append({
        'role': role, 'stage_key': skey, 'thinking': (req.get('extra_body', {}).get('thinking') or {}).get('type', think_mode), 'max_tokens': req.get('max_tokens', budget),
        'duration_ms': int((time.time() - t0) * 1000), 'output_chars': len(content),
    })
    if len(LLM_CALL_STATS) > 500:
        del LLM_CALL_STATS[:100]
    if not content.strip():
        raise RuntimeError(f'DeepSeek 返回空内容（Agent: {role}，stage: {skey}，max_tokens={budget}），可能是推理预算耗尽或输出超限')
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
    return result[:200]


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
    # 非 CG 舞台同一时刻只显示当前焦点角色：统一按节点说话人/焦点生成不重叠的居中轨道。
    chapter["characterTracks"] = vt.build_focus_character_tracks(chapter, character_map)


HTML_PATH = Path(__file__).resolve().parents[1] / "frontend" / "creator" / "index.html"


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



def audit_and_repair_media(db_path, job_id, work_id, chapters, scene_map, character_map,
                           char_records, engine_on, engine_provider,
                           character_prompts, scene_prompts, character_negative,
                           scene_negative, image_warnings, template_id='T1'):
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
        scene_rows = conn.execute("SELECT id,name,file_name FROM scenes WHERE work_id=? AND category!='关键CG'", (work_id,)).fetchall()
        missing_scenes = [(str(sid), nm) for sid, nm, fn in scene_rows
                          if not fn and (not used_scene_ids or str(sid) in used_scene_ids)]
        # 此时 work_characters 尚未写入（在 Agent 6 之后才 INSERT），必须直接检查内存中的 char_records。
        missing_chars = [(str(rec['id']), rec.get('name', '')) for rec in char_records
                         if not rec.get('portrait') and (not used_char_ids or str(rec['id']) in used_char_ids)]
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
                p_lang = 'en' if engine_provider == 'local_comfyui' else 'zh'
                prompt = (vt.build_background_prompt(template_id, {'name': name}, {}, lang=p_lang)[0]
                          if kind == "scene"
                          else vt.build_character_prompt(template_id, {'name': name, 'appearance': ''}, None, lang=p_lang))
            try:
                url = image_generate(prompt, name, kind=kind,
                                     transparent=(kind == "character" and engine_provider != "local_comfyui"),
                                     negative=(scene_negative.get(name, "") if kind == "scene" else character_negative.get(name, "")),
                                     template_id=template_id)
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
                   negative: str = '', template_id: str = '') -> str:
    """出图前过视觉模板硬约束闸门，再交给当前图片引擎（ComfyUI / Seedream）。"""
    if not image_engine_enabled():
        return ''
    tid = template_id or 'T1'
    try:
        engine_prompt, engine_negative = vt.finalize_prompt(
            kind, prompt, tid, negative=negative, provider=image_provider())
        return engine_generate_image(
            engine_prompt, kind, transparent=transparent,
            negative_prompt=engine_negative, template_id=tid,
        )
    except Exception as e:
        raise RuntimeError(f'{name} 图片生成失败：{str(e)[:200]}')


def image_edit_generate(prompt: str, reference_image: str, name: str, negative: str = '',
                        template_id: str = '', denoise: float | None = None) -> str:
    """以角色母版为参考图做定向编辑，保留模板比例/画风硬锁。"""
    if not image_engine_enabled():
        return ''
    tid = template_id or 'T1'
    try:
        engine_prompt, engine_negative = vt.finalize_prompt(
            'character', prompt, tid, negative=negative, provider=image_provider())
        return engine_edit_image(
            engine_prompt, reference_image, kind='character',
            transparent=(image_provider() != 'local_comfyui'),
            negative_prompt=engine_negative, template_id=tid, denoise=denoise)
    except Exception as e:
        raise RuntimeError(f'{name} 母版改图失败：{str(e)[:220]}')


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


def wait_art_decision(db_path: Path, job_id: str, plan: list, candidate_characters: list | None = None) -> dict | None:
    """把待绘制提示词清单写进任务，等待前端弹窗确认；返回 prompt/negative/spec 与变体请求决策。"""
    timeout = int(os.getenv('ART_REVIEW_TIMEOUT', '1800'))
    payload = json.dumps(plan, ensure_ascii=False)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute('SELECT result_json FROM ai_jobs WHERE id=?', (job_id,)).fetchone()
        try:
            result_obj = json.loads(cur[0]) if cur and cur[0] else {}
            if not isinstance(result_obj, dict):
                result_obj = {}
        except Exception:
            result_obj = {}
        result_obj['candidate_characters'] = list(candidate_characters or [])[:100]
        conn.execute(
            'UPDATE ai_jobs SET stage=?, status=?, message=?, progress=?, art_pending_json=?, art_decision_json=?, result_json=?, updated_at=? WHERE id=?',
            ('art_review', 'running', f'等待确认 {len(plan)} 张图片的提示词与人物变体（可在弹窗中修改、配置表情变体）', 68,
             payload, '', json.dumps(result_obj, ensure_ascii=False), now(), job_id),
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
        _check_job_active(db_path, job_id)
        if row is None or (row['status'] or '').lower() in {'cancelled', 'canceled'}:
            raise PipelineCancelled('图片提示词确认期间任务被取消')
        if (row['status'] or '').lower() == 'failed':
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
            update_job(db_path, job_id, message=f'等待确认提示词与变体配置，{remaining} 秒后自动按原提示词继续')
        time.sleep(2)
    return None


def apply_art_decision(plan: list, decision: dict | None) -> list:
    """按用户决定覆盖主提示词、负向词、spec 与分类编辑记录；记录修改前提示词。"""
    if not decision or str(decision.get('action', '')).lower() != 'edited':
        return plan
    orig_by_id = {str(x.get('id')): x.get('prompt', '') for x in plan}
    plan_by_id = {str(x.get('id')): x for x in plan}
    items_in = [dict(x) for x in (decision.get('items') or []) if isinstance(x, dict)]
    for inc in items_in:
        p0 = plan_by_id.get(str(inc.get('id')))
        if not p0:
            continue
        prompt_untouched = str(inc.get('prompt') or '').strip() == str(p0.get('prompt') or '').strip()
        spec_changed = isinstance(inc.get('spec'), dict) and inc['spec'] and inc['spec'] != (p0.get('spec') or {})
        cat_changed = isinstance(inc.get('category_edits'), dict) and bool(inc['category_edits'])
        if prompt_untouched and (cat_changed or spec_changed):
            rebuilt = areview.rebuild_item_prompt(p0, inc.get('category_edits'), inc.get('spec'), provider_kind=image_provider())
            inc['prompt'] = rebuilt['prompt']
            inc['prompt_cn'] = rebuilt.get('prompt_zh') or inc.get('prompt_cn') or ''
    out = areview.apply_item_decisions(plan, items_in)
    for item in out:
        iid = str(item.get('id'))
        if item.get('edited') and iid in orig_by_id:
            item.setdefault('prompt_original', orig_by_id[iid])
    return out


def _ensure_bible_locations(bible: dict, extracts: list) -> dict:
    """合并模型漏返 locations 时，用逐章抽取的地点确定性并集补齐；era/region 同步兜底。"""
    bible = dict(bible or {})
    out = []
    seen = set()

    def push(item):
        if not isinstance(item, dict):
            return
        name = str(item.get("name") or "").strip()
        if not name:
            return
        key = _norm_scene_name(name)
        if not key or key in seen:
            return
        seen.add(key)
        clean = dict(item)
        clean["name"] = name
        out.append(clean)

    for x in bible.get("locations") or []:
        push(x)
    for ex in (extracts or []):
        for x in (ex.get("locations") or []):
            push(x)
        for k in ("era", "region", "culture_tradition"):
            if not bible.get(k) and ex.get(k):
                bible[k] = ex.get(k)
    bible["locations"] = out[:30]
    return bible


def _build_scene_background_locations(game_chapters: list, bible_locations: list) -> list:
    """以每章实际 scenePlan 的每一幕地点为主生成背景清单，同地点共享一张底图并记录 (ci, scene_id) 引用。"""
    try:
        max_bg = max(4, int(os.getenv('SCENE_BACKGROUND_LIMIT', '24')))
    except ValueError:
        max_bg = 24
    bg = []
    by_name = {}

    def bible_match(name: str) -> dict:
        key = _norm_scene_name(name)
        for bl in bible_locations or []:
            bname = str(bl.get("name") or "")
            if not bname:
                continue
            nk = _norm_scene_name(bname)
            if nk == key or (len(nk) >= 2 and (nk in key or key in nk)):
                return bl
        return {}

    for ci, ch in enumerate(game_chapters or []):
        for sp in ch.get("scenePlan") or []:
            loc_name = npipeline.clean_scene_location(sp.get("location"))
            if loc_name in by_name:
                refs = by_name[loc_name].setdefault("_refs", [])
                ref = (ci, str(sp.get("scene_id") or ""))
                if ref not in refs:
                    refs.append(ref)
                continue
            ref_b = bible_match(loc_name)
            opening = str(sp.get("opening_image") or sp.get("goal") or sp.get("purpose") or "").strip()
            desc = "，".join(x for x in [loc_name, str(ref_b.get("description") or "").strip(), opening[:120]] if x)
            item = {
                "name": loc_name,
                "description": desc or loc_name,
                "visual_features": str(ref_b.get("visual_features") or sp.get("turn") or "").strip(),
                "time_or_weather": str(sp.get("time") or ref_b.get("time_or_weather") or "").strip(),
                "era_or_architecture": str(ref_b.get("era_or_architecture") or "").strip(),
                "_refs": [(ci, str(sp.get("scene_id") or ""))],
            }
            bg.append(item)
            by_name[loc_name] = item
            if len(bg) >= max_bg:
                break
        if len(bg) >= max_bg:
            break
    if not bg:
        for bl in (bible_locations or [])[:12]:
            nm = npipeline.clean_scene_location(bl.get("name"))
            if nm not in by_name:
                it = dict(bl)
                it["name"] = nm
                it["_refs"] = []
                bg.append(it)
                by_name[nm] = it
    return bg


def _canon_voice_label(c: dict, canon: dict, dstyle: dict) -> str:
    nm = c.get('name')
    cc = next((x for x in (canon.get('characters') or []) if x.get('name') == nm), {})
    cv = cc.get('voice') if isinstance(cc.get('voice'), dict) else {}
    syn = str(cv.get('syntax') or '')[:60]
    addr = str(cv.get('address') or '')[:40]
    base = c.get('voice') if isinstance(c.get('voice'), str) else ''
    label = f"{dstyle.get('voice_lock', '')}｜{syn}" + (f"｜称谓：{addr}" if addr else '')
    return (label if len(label) > 4 else (base or label))[:160]


def _llm_timing_summary(stats: list) -> dict:
    by_stage = {}
    for row in stats:
        k = str(row.get('stage_key') or row.get('role') or 'unknown')
        bucket = by_stage.setdefault(k, {'calls': 0, 'thinking_calls': 0, 'duration_ms': 0, 'output_chars': 0})
        bucket['calls'] += 1
        bucket['thinking_calls'] += 1 if row.get('thinking') == 'enabled' else 0
        bucket['duration_ms'] += int(row.get('duration_ms') or 0)
        bucket['output_chars'] += int(row.get('output_chars') or 0)
    return {'total_calls': len(stats), 'total_duration_ms': sum(int(r.get('duration_ms') or 0) for r in stats),
            'thinking_enabled_calls': sum(1 for r in stats if r.get('thinking') == 'enabled'), 'by_stage': by_stage}


class PipelineCancelled(Exception):
    """合作式取消信号：不污染失败状态，已落盘检查点保留供重试续跑。"""


def _check_job_active(db_path: Path, job_id: str):
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        row = conn.execute('SELECT status FROM ai_jobs WHERE id=?', (job_id,)).fetchone()
    except sqlite3.Error:
        return
    finally:
        if conn is not None:
            conn.close()
    if row is None or (row[0] or '').lower() in {'cancelled', 'canceled'}:
        raise PipelineCancelled('任务已取消或对应作品已删除')


def _is_fatal_image_error(exc: Exception) -> bool:
    msg = str(exc or '').lower()
    keys = ('authenticationerror', 'api key format', 'invalid api key', 'error code: 401', 'error code: 402',
            'insufficient balance', 'insufficient_quota', '余额不足', '欠费', 'arrears')
    return any(k in msg for k in keys)


def run_pipeline(db_path: Path, job_id: str, work_id: int, options: dict):
    options = dict(options or {})
    llm_stat_start = len(LLM_CALL_STATS)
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
        all_chapters=split_chapters(raw)
        if not all_chapters: raise RuntimeError('没有识别到有效章节')
        scope = options.get('scope') or 'first'
        target_indices = [0] if scope == 'first' else list(range(len(all_chapters)))
        chapters = [all_chapters[i] for i in target_indices]
        _check_job_active(db_path, job_id)

        # 可落盘检查点：重试时按 source_hash 与 options_hash 校验，小说或参数变了绝不误用旧缓存。
        chain_id = str(options.get('_resume_chain_id') or job_id)
        resume_enabled = bool(options.get('_resume_enabled'))
        ckpt_store = pres.CheckpointStore(BASE, work_id, chain_id)
        src_hash = pres.source_fingerprint(raw, scope)
        opt_hash = pres.options_fingerprint(options)
        ckpt_data = ckpt_store.load_valid(src_hash, opt_hash) if resume_enabled else {}
        if not ckpt_data:
            ckpt_data = ckpt_store.fresh(src_hash, opt_hash, options)
        stages = ckpt_data.setdefault('stages', {})
        img_cache = ckpt_data.setdefault('images', {})
        resume_stats = {'enabled': resume_enabled, 'reused_bible': False, 'reused_canon': False,
                        'reused_chapters': 0, 'reused_images': 0, 'resumed_from_stage': ''}
        save_ckpt = lambda: ckpt_store.save(ckpt_data)
        save_ckpt()

        def _text_progress(stage, message, progress):
            log_step(db_path,job_id,stage,message,progress)

        # Agent 1：整书阅读（逐章抽取缓存每次完成一章立即落盘）
        log_step(db_path,job_id,'agent1','Agent 1 正在阅读整本书、提取人物声线与深层线索',10)
        if resume_enabled and stages.get('agent1'):
            extracts = stages['agent1']['extracts']
            bible = stages['agent1']['bible']
            resume_stats['reused_bible'] = True
            resume_stats['resumed_from_stage'] = 'after_agent1'
            log_step(db_path,job_id,'agent1','续跑复用上次已完成的原著分析与合并资料库（跳过已付费抽取调用）',28)
        else:
            extract_cache = ckpt_data.setdefault('extract_cache', {})
            def _on_extract_cache(c):
                ckpt_data['extract_cache'] = {str(k): v for k, v in c.items()}
                save_ckpt()
            extracts = npipeline.collect_chapter_extracts(
                call_llm, parse_json, all_chapters, scope, _text_progress,
                extract_cache=extract_cache, on_extract_done=_on_extract_cache)
            merged_prompt='请合并以下分段/分批阅读分析，去重并统一人物/地点名称，保留证据出处与原著称谓。输出 JSON：{"characters":[],"locations":[],"events":[],"world_rules":[],"timeline":[],"overall_summary":"","era":"","region":"","setting":"","tone":"","genre":"","summary":"","style_guide":""}。不得新增原文没有的信息。' + chr(10) + json.dumps(extracts,ensure_ascii=False)[:90000]
            bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',merged_prompt,0.15,stage_key='merge'))
            bible = _ensure_bible_locations(bible, extracts)
            characters=bible.get('characters',[])[:120]; locations=bible.get('locations',[])[:30]
            if not characters:
                retry_bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',
                    merged_prompt+'。注意：characters 与 locations 两个数组不得为空，必须覆盖原文里所有有名有姓的角色和主要地点。',0.1,stage_key='merge'))
                if retry_bible.get('characters'):
                    bible=retry_bible
                    bible = _ensure_bible_locations(bible, extracts)
            stages['agent1'] = {'extracts': copy.deepcopy(extracts), 'bible': copy.deepcopy(bible)}
            save_ckpt()

        characters=bible.get('characters',[])[:120]
        template_id, template_reason = vt.choose_template(options, work, chr(10).join(c['text'] for c in chapters[:3]), bible)
        t_conf = vt.get_template(template_id)
        t_style = (t_conf.get('style') or {}).get('style_block_zh') or vt._style_pair(template_id)[0]
        options['resolved_template_id'] = template_id

        if resume_enabled and stages.get('canon'):
            book_canon = stages['canon']['book_canon']
            dstyle = stages['canon']['dstyle']
            resume_stats['reused_canon'] = True
            log_step(db_path,job_id,'agent1','续跑复用上次已完成的 Book Canon（跳过深度思考 Canon 调用）',30)
        else:
            log_step(db_path,job_id,'agent1',f'整书叙事架构师正在建立 Book Canon（全书 {len(all_chapters)} 章：深层人物/弧光/伏笔/声线）',29)
            book_canon = npipeline.build_book_canon(call_llm, parse_json, all_chapters, extracts, bible, options, work_id, job_id, BASE)
            sample_idx = sorted({i for i in (0, 1, 2, len(all_chapters)//2, len(all_chapters)-2, len(all_chapters)-1) if 0 <= i < len(all_chapters)})
            sample_text = chr(10).join(all_chapters[i]['text'][:4500] for i in sample_idx)
            dstyle = dt.choose_style(options, work, sample_text, bible, book_canon)
            stages['canon'] = {'book_canon': copy.deepcopy(book_canon), 'dstyle': copy.deepcopy(dstyle)}
            save_ckpt()
        options['resolved_dialogue_preset'] = dstyle['preset_id']
        log_step(db_path,job_id,'agent2_outline',f'已锁定视觉模板 {template_id}；台词/剧情模板 {dstyle["preset_id"]}（声线 {dstyle["voice_lock"]}）',31)

        # 分阶段写剧本：已完成章节从 checkpoint 恢复，只写未完成章节；每完成一章立即落盘。
        chapter_cache = ckpt_data.setdefault('chapters', {})
        reused_before = len(chapter_cache)
        def _on_chapter_cache(c):
            ckpt_data['chapters'] = c
            save_ckpt()
        game_chapters, adaptation_reports = npipeline.generate_chapters(
            call_llm, parse_json, chapters, target_indices, all_chapters, extracts, bible, characters,
            template_id, options, book_canon, dstyle, _text_progress,
            chapter_cache=chapter_cache, on_chapter_done=_on_chapter_cache,
        )
        resume_stats['reused_chapters'] = min(len(chapters), reused_before)

        # 每一幕背景以实际分场 scenePlan 地点为准（不受 bible 合并遗漏或 IMAGE_ASSET_LIMIT 截断影响）
        bg_locations = _build_scene_background_locations(game_chapters, bible.get('locations') or [])
        bible["locations"] = [{k: v for k, v in x.items() if not str(k).startswith("_")} for x in bg_locations]
        locations = bg_locations

        # 每一幕背景以实际分场 scenePlan 地点为准
        bg_locations = _build_scene_background_locations(game_chapters, bible.get('locations') or [])
        bible["locations"] = [{k: v for k, v in x.items() if not str(k).startswith("_")} for x in bg_locations]
        locations = bg_locations

        local_engine = image_provider() == 'local_comfyui'
        engine_on = image_engine_enabled()
        engine_provider = image_provider()
        quota = image_asset_limit() or 12
        char_total = min(len(characters), 12)
        char_quota = min(char_total, quota)
        scene_total = len(locations)
        scene_quota = scene_total
        cg_quota = image_cg_asset_limit() if engine_on else 0
        char_w, char_h = engine_size_for('character')
        scene_w, scene_h = engine_size_for('scene')

        if resume_enabled and stages.get('art_bundle'):
            ab = stages['art_bundle']
            game_chapters = ab['game_chapters']
            char_records = ab['char_records']
            bundle = ab['bundle']
            resume_stats['resumed_from_stage'] = 'after_art_bundle'
            log_step(db_path, job_id, 'agent4_prompt', '续跑复用已确认的演出方案与美术提示词骨架（跳过演出与提示词提取模型调用）', 62)
        else:
            log_step(db_path,job_id,'agent3','Agent 3 正在按锁定视觉模板设计镜头、焦点与微表情（不改台词）',57)
            staging_rules = vp.script_prompt_pack(template_id, bible, characters, '')['staging_rules']
            for ci,chapter in enumerate(game_chapters):
                _check_job_active(db_path, job_id)
                compact=[{'id':n['id'],'type':n['type'],'speaker':n['speaker'],'text':n['text'],'scene_name':n.get('scene_name',''),
                          'shot':n.get('shot'),'focus':n.get('focus'),'expression':n.get('expression'),'action':n.get('action')} for n in chapter['nodes']]
                prompt=('为视觉小说节点做演出微调（text 仅供你判断情绪，禁止改动或返回 text）。background 只能从地点清单原样复制（都不合适留空）：' +
                    json.dumps([x.get('name','') for x in locations[:30] if x.get('name')],ensure_ascii=False) +
                    staging_rules +
                    chr(10) + '【最高优先级权限约束】忽略上文关于 text 轻微润色的说明：你无权改写台词或旁白文字，输出中严禁包含 text 字段；不得改 id、choices、targetId。' + chr(10) +
                    '。输出 JSON：{"nodes":[{"id":"原节点id","shot":"medium","focus":"角色名或空","position":"center","expression":"neutral","action":"","background":"","transition":"fade|cut|none","music_mood":"","sfx":""}]}' + chr(10) +
                    json.dumps(compact,ensure_ascii=False))
                try:
                    staging=parse_json(call_llm('director','你是视觉小说演出导演，严格遵守舞台规则，绝不改写任何台词文字。只输出 JSON。',prompt,0.2,stage_key='staging'))
                except Exception:
                    staging={'nodes':[]}
                stage_map={x.get('id'):x for x in (staging.get('nodes') or []) if isinstance(x,dict)}
                for node in chapter['nodes']:
                    sd=stage_map.get(node['id'],{})
                    old_d=node.get('direction') or {}
                    expr=sd.get('expression') if sd.get('expression') in vp.EXPRESSIONS else node.get('expression','neutral')
                    shot=sd.get('shot') if sd.get('shot') in vp.SHOTS else node.get('shot','medium')
                    focus=sd.get('focus') if sd.get('focus') is not None else node.get('focus','')
                    if node['type']=='dialogue' and node.get('speaker'):
                        focus=node['speaker']
                    action=str(sd.get('action') if sd.get('action') is not None else node.get('action',''))[:30]
                    bg_name=str(sd.get('background') or node.get('scene_name') or '')
                    if bg_name and bg_name not in [x.get('name','') for x in locations[:30]]:
                        bg_name=str(node.get('scene_name') or '')
                    trans=sd.get('transition') if sd.get('transition') in vp.TRANSITIONS else old_d.get('transition','fade')
                    node['shot'],node['focus'],node['expression'],node['action']=shot,str(focus or ''),expr,action
                    node['direction']={'position':'center','expression':expr,'action':action,'background':bg_name,
                                       'transition':trans,'music_mood':str(sd.get('music_mood') or old_d.get('music_mood') or ''),
                                       'sfx':str(sd.get('sfx') or old_d.get('sfx') or ''),'shot':shot,'focus':str(focus or '')}
                vp.revalidate_staging(chapter['nodes'], template_id)

            log_step(db_path,job_id,'agent4_prompt',f'Agent 4 正在按锁定模板 {template_id}（{t_conf.get("name_zh")}）提取角色定妆与场景材质事实',62)
            char_records = []
            for i, c in enumerate(characters[:12]):
                name = c.get('name') or f'角色{i+1}'
                char_records.append({
                    'id': 'character_' + uuid.uuid4().hex[:12], 'name': name, 'role': c.get('role', ''),
                    'age': c.get('age', ''), 'pronouns': c.get('pronouns', ''),
                    'bio': '；'.join(x for x in [c.get('appearance', ''), c.get('personality', ''), c.get('background', ''), c.get('goals', ''), c.get('secrets', '')] if x),
                    'relations': json.dumps(c.get('relations', []), ensure_ascii=False), 'voice': _canon_voice_label(c, book_canon, dstyle),
                    'sampleLines': '\n'.join(c.get('sample_lines', [])[:5]), 'portrait': '', 'artPrompt': '',
                    'expressions': [], 'evidence': c.get('evidence', []),
                    'dialogueStyle': {'bubble': 'soft', 'decoration': 'minimal', 'nameColor': '#2563eb'},
                })
            bundle = vp.prepare_art_bundle(
                template_id, bible, characters, locations, char_records, game_chapters,
                local_engine=local_engine, char_wh=(char_w, char_h), scene_wh=(scene_w, scene_h),
                char_quota=char_quota, scene_quota=scene_quota, cg_quota=cg_quota,
            )
            stages['art_bundle'] = {'game_chapters': copy.deepcopy(game_chapters),
                                    'char_records': copy.deepcopy(char_records), 'bundle': copy.deepcopy(bundle)}
            save_ckpt()

        style = f"{template_id} {t_conf.get('name_zh', '')}｜{t_style}"
        character_art_prompts = bundle['char_prompts']
        scene_art_prompts = bundle['scene_prompts']
        character_negative = bundle['char_negative']
        scene_negative = bundle['scene_negative']
        character_taxonomy = {n: bundle['char_tax'].get(n, {}).get('taxonomy', []) for n in character_art_prompts}
        scene_taxonomy = {n: bundle['bg_tax'].get(n, {}).get('taxonomy', []) for n in scene_art_prompts}
        character_specs = {n: {**{k: v for k, v in bundle['char_tax'].get(n, {}).items() if k != 'taxonomy'},
                               'facts': bundle['char_facts'].get(n, {}), 'lightSpec': bundle['char_light_specs'].get(n, {})}
                           for n in character_art_prompts}
        scene_specs = {n: {**{k: v for k, v in bundle['bg_tax'].get(n, {}).items() if k != 'taxonomy'},
                           'facts': bundle['bg_facts'].get(n, {}), 'lightSpec': bundle['bg_light_specs'].get(n, {})}
                       for n in scene_art_prompts}

        for i, rec in enumerate(char_records):
            nm = rec['name']
            rec['canon'] = {k: v for k, v in (bundle['char_facts'].get(nm) or {}).items() if not k.startswith('_')}
            rec['master'] = {'role': 'character_master', 'aspect': '2:3', 'x': 0.5, 'headPct': 0.27,
                             'subjectPct': 0.95, 'topMarginPct': 0.05, 'crop': 'top_of_head_to_hip'}
            rec['lightSpec'] = bundle['char_light_specs'].get(nm, {})
            rec['artPrompt'] = character_art_prompts.get(nm, '')
            rec['artPromptCn'] = bundle['char_prompts_cn'].get(nm, '')
            rec['assetRole'] = 'character_master'
            rec['expressionEditPrompts'] = {eid: vt.expression_edit_prompt(template_id, eid, lang='zh')
                                           for eid in ('neutral', 'happy', 'sad', 'angry', 'surprised', 'worried')}
        log_step(db_path,job_id,'agent4_prompt',f'模板 {template_id} 提示词已按统一骨架生成：角色母版 {len(character_art_prompts)} 条、背景 {len(scene_art_prompts)} 条、关键 CG 候选 {len(bundle["cg_plans"])} 条',66)
        image_warnings = list(bundle['facts_errors'])

        art_plan = copy.deepcopy(bundle['art_plan'])
        decision = None
        candidate_chars = [{'name': c.get('name', ''), 'role': c.get('role', '')} for c in characters[:80] if c.get('name')]
        ad_stage = stages.get('art_decision') if resume_enabled else None
        if ad_stage and ad_stage.get('done'):
            decision = ad_stage.get('decision')
            log_step(db_path, job_id, 'image_assets', '续跑沿用上次已确认的图片提示词与变体配置（不重复弹窗、不丢修改）', 71)
        else:
            if engine_on and art_plan and os.getenv('ART_REVIEW','1').lower() not in {'0','false','off','no'}:
                decision = wait_art_decision(db_path, job_id, art_plan, candidate_characters=candidate_chars)
            stages['art_decision'] = {'done': True, 'decision': copy.deepcopy(decision)}
            save_ckpt()  # 先保存确认过的提示词/变体配置，再开始扣费出图
        if decision and str(decision.get('action', '')).lower() == 'edited':
            art_plan = apply_art_decision(art_plan, decision)
        if decision:
            for it in art_plan:
                nm = it.get('name') or ''
                if it.get('asset_role') == 'character_master' and nm:
                    character_art_prompts[nm] = it.get('prompt') or character_art_prompts.get(nm, '')
                    bundle['char_prompts'][nm] = character_art_prompts[nm]
                    character_negative[nm] = it.get('negative', character_negative.get(nm, ''))
                elif it.get('asset_role') == 'background_plate' and nm:
                    scene_art_prompts[nm] = it.get('prompt') or scene_art_prompts.get(nm, '')
                    scene_negative[nm] = it.get('negative', scene_negative.get(nm, ''))
            for rec in char_records:
                if rec['name'] in character_art_prompts:
                    rec['artPrompt'] = character_art_prompts[rec['name']]
        raw_expr_reqs = (decision or {}).get('expression_requests') or []
        expression_requests, expr_req_errors = axp.normalize_requests(raw_expr_reqs)
        image_warnings_early = list(expr_req_errors) if expr_req_errors else []
        prompt_overrides = {x['id']: x['prompt'] for x in art_plan}
        negative_overrides = {x['id']: x.get('negative', '') for x in art_plan}
        expression_summary = {'requested': len(expression_requests), 'generated': 0, 'placed_nodes': 0, 'placements': [], 'notes': list(image_warnings_early)}

        asset_ledger = []
        scene_records = []
        cg_generated_meta = []
        model_label = (os.getenv('SEEDREAM_MODEL') or 'seedream') if engine_provider != 'local_comfyui' else (os.getenv('COMFYUI_CHECKPOINT') or 'comfyui')

        def _ledger(asset_role, name, url, size_pair, lspec, char_id='', extra=None):
            entry = {'assetRole': asset_role, 'templateId': template_id, 'version': vt.template_version(),
                     'name': name, 'assetId': char_id, 'url': url, 'provider': engine_provider, 'model': model_label,
                     'size': list(size_pair), 'aspect': '2:3' if asset_role in ('character_master', 'character_expression') else '16:9',
                     'lightSpec': lspec or {}, 'seed': None, 'approved': False, 'status': 'pending_human_review',
                     'parentAssetId': None, 'createdAt': now()}
            if extra:
                entry.update(extra)
            asset_ledger.append(entry)

        def _cached_url(key, *hash_parts):
            ent = img_cache.get(key)
            ph = pres.prompt_hash(*hash_parts)
            if ent and ent.get('ph') == ph and pres.asset_file_exists(BASE, ent.get('url')):
                resume_stats['reused_images'] += 1
                return ent['url']
            return None

        def gen_img(key, prompt, name, kind='scene', transparent=False, negative=''):
            _check_job_active(db_path, job_id)
            got = _cached_url(key, prompt)
            if got:
                return got
            url = image_generate(prompt, name, kind=kind, transparent=transparent, negative=negative, template_id=template_id)
            if url:
                img_cache[key] = {'url': url, 'ph': pres.prompt_hash(prompt)}
                save_ckpt()  # 每出好一张图立即落盘，中断/欠费也不重画这张
            return url

        def gen_edit_img(key, prompt, reference_image, name, denoise=None):
            _check_job_active(db_path, job_id)
            got = _cached_url(key, prompt, reference_image)
            if got:
                return got
            url = image_edit_generate(prompt, reference_image, name, template_id=template_id, denoise=denoise)
            if url:
                img_cache[key] = {'url': url, 'ph': pres.prompt_hash(prompt, reference_image)}
                save_ckpt()
            return url

        # 1) 先生成背景并锁定每张背景的 LightSpec（角色随后继承同一光位）。
        if engine_on:
            log_step(db_path,job_id,'image_assets',f'模板 {template_id}：按实际分场生成全部 {scene_total} 个场景地点的背景图（每一幕都有背景）',72)
        for i, loc in enumerate(locations):
            name = loc.get('name') or f'场景{i+1}'
            url = ''
            if engine_on:
                p = prompt_overrides.get(f'scene:{i}') or scene_art_prompts.get(name) or ''
                try:
                    url = gen_img(f'scene_bg:{i}:{name}', p, name, 'scene', False,
                                  negative=negative_overrides.get(f'scene:{i}', scene_negative.get(name, '')))
                    if url:
                        _ledger('background_plate', name, url, (scene_w, scene_h), bundle['bg_light_specs'].get(name))
                except Exception as image_error:
                    if isinstance(image_error, PipelineCancelled) or _is_fatal_image_error(image_error):
                        raise RuntimeError(f'图片接口鉴权/余额或取消原因中断，已保留已出图片，处理后可点「重试」续跑：{str(image_error)[:160]}') from image_error
                    image_warnings.append(f'场景「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=72+int(8*(i+1)/max(1,scene_quota)),message=f'背景版生成（先定光位，{i+1}/{scene_quota}）')
            file_name = url.rsplit('/', 1)[-1] if url else ''
            file_path = 'uploads/ai_assets/' + file_name if file_name else ''
            desc = (bundle['bg_facts'].get(name) or {}).get('scene_zh') or loc.get('description', '')
            scene_records.append((work_id, name, '背景场景', str(desc)[:500], file_name, file_path, url, 0, 'image/png' if url else '', now()))


        # 2) 再生成角色半身母版（继承主场景光位；2:3 头到胯、人物占高 95%）。
        if engine_on:
            log_step(db_path,job_id,'image_assets',f'正在生成 {char_quota} 张角色半身母版（继承背景光位，无腿脚，头顶至胯部）',80)
            for i in range(char_quota):
                record = char_records[i]
                name = record['name']
                p = prompt_overrides.get('char:' + record['id']) or character_art_prompts.get(name) or ''
                try:
                    record['portrait'] = gen_img('char_master:' + record['id'], p, name, 'character', (engine_provider != 'local_comfyui'),
                                                 negative=negative_overrides.get('char:' + record['id'], character_negative.get(name, '')))
                    if record['portrait']:
                        _ledger('character_master', name, record['portrait'], (char_w, char_h), bundle['char_light_specs'].get(name), char_id=record['id'])
                    cutout_note = engine_cutout_note()
                    if cutout_note:
                        image_warnings.append(f'角色「{name}」：{cutout_note}')
                except Exception as image_error:
                    if isinstance(image_error, PipelineCancelled) or _is_fatal_image_error(image_error):
                        raise RuntimeError(f'图片接口鉴权/余额或取消原因中断，已保留已出图片，处理后可点「重试」续跑：{str(image_error)[:160]}') from image_error
                    image_warnings.append(f'角色「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=80+int(10*(i+1)/max(1,char_quota)),message=f'角色半身母版生成（{i+1}/{char_quota}）')
            if char_quota < char_total:
                log_step(db_path,job_id,'image_assets',f'角色按 IMAGE_ASSET_LIMIT={quota} 先出前 {char_quota} 位；剧情用到但缺图的会在自检阶段补齐',90)
        else:
            log_step(db_path,job_id,'image_assets','未启用图片引擎（IMAGE_PROVIDER=none），已跳过绘图；模板化剧情、人物资料与完整中英文提示词已保留',90)

        # 2.5) 创作者指定的人物变体：先确保目标角色已有母版，再基于母版参考图做定向改图并自动编排场景。
        if engine_on and expression_requests:
            by_name = {r['name']: r for r in char_records}
            wanted_names = []
            for req in expression_requests:
                if req['character_name'] not in wanted_names:
                    wanted_names.append(req['character_name'])
            src_by_name = {c.get('name'): c for c in characters if c.get('name')}
            for wname in wanted_names:
                src = src_by_name.get(wname) or {'name': wname}
                if wname not in by_name:
                    rec_new = {
                        'id': 'character_' + uuid.uuid4().hex[:12], 'name': wname, 'role': src.get('role', ''),
                        'age': src.get('age', ''), 'pronouns': src.get('pronouns', ''),
                        'bio': '；'.join(x for x in [src.get('appearance', ''), src.get('personality', ''), src.get('background', '')] if x),
                        'relations': json.dumps(src.get('relations', []), ensure_ascii=False),
                        'voice': str(src.get('voice') or '')[:160],
                        'sampleLines': '\n'.join(src.get('sample_lines', [])[:5]), 'portrait': '', 'artPrompt': '',
                        'expressions': [], 'evidence': src.get('evidence', []),
                        'dialogueStyle': {'bubble': 'soft', 'decoration': 'minimal', 'nameColor': '#2563eb'},
                        'master': {'role': 'character_master', 'aspect': '2:3', 'x': 0.5, 'headPct': 0.27, 'subjectPct': 0.95, 'topMarginPct': 0.05, 'crop': 'top_of_head_to_hip'},
                        'lightSpec': bundle['char_light_specs'].get(wname) or vt.default_light_spec(template_id),
                    }
                    char_records.append(rec_new)
                    by_name[wname] = rec_new
                rec_target = by_name[wname]
                if not character_art_prompts.get(wname):
                    p_fb = prompt_overrides.get('char:' + rec_target['id']) or vt.build_character_prompt(
                        template_id, {'name': wname, 'appearance': (src_by_name.get(wname) or {}).get('appearance', '')},
                        (bundle['char_facts'].get(wname) or None), lang='en' if local_engine else 'zh')
                    character_art_prompts[wname] = p_fb
                rec_target['artPrompt'] = character_art_prompts.get(wname, rec_target.get('artPrompt', ''))

            # 给所有尚未出母版但被请求了变体的角色补出母版（不受 IMAGE_ASSET_LIMIT 名额限制）
            pending_master_names = [n for n in wanted_names if not by_name[n].get('portrait')]
            for mi, mname in enumerate(pending_master_names):
                rec_m = by_name[mname]
                mp = rec_m.get('artPrompt') or vt.build_character_prompt(
                    template_id, {'name': mname}, bundle['char_facts'].get(mname), lang='en' if local_engine else 'zh')
                try:
                    log_step(db_path, job_id, 'image_assets', f'正在为变体角色「{mname}」补出母版（{mi + 1}/{len(pending_master_names)}）', 88)
                    rec_m['portrait'] = gen_img('char_master:' + rec_m['id'], mp, mname, 'character', (engine_provider != 'local_comfyui'),
                                                negative=character_negative.get(mname, ''))
                    rec_m['artPrompt'] = mp
                    if rec_m['portrait']:
                        _ledger('character_master', mname, rec_m['portrait'], (char_w, char_h), bundle['char_light_specs'].get(mname), char_id=rec_m['id'])
                    cn = engine_cutout_note()
                    if cn:
                        image_warnings.append(f'角色「{mname}」母版：{cn}')
                except Exception as merr:
                    if isinstance(merr, PipelineCancelled) or _is_fatal_image_error(merr):
                        raise RuntimeError(f'图片接口鉴权/余额或取消原因中断，已保留已出图片，处理后可点「重试」续跑：{str(merr)[:160]}') from merr
                    image_warnings.append(f'变体角色「{mname}」母版生成失败，跳过其变体：{str(merr)[:180]}')
            char_total = len(char_records)

            log_step(db_path, job_id, 'image_assets', f'正在基于角色母版生成 {len(expression_requests)} 张人物变体（锁脸/锁发型/默认锁服装）', 90)
            if resume_enabled and stages.get('var_translations') is not None:
                translated_map = stages.get('var_translations') or {}
            else:
                translated_map = axp.enrich_requests_llm(call_llm, parse_json, expression_requests)
                stages['var_translations'] = translated_map
                save_ckpt()
            generated_variations = []
            for vi, req in enumerate(expression_requests):
                char, label = req['character_name'], req['label']
                rec_v = by_name.get(char)
                if not rec_v or not rec_v.get('portrait'):
                    expression_summary['notes'].append(f'角色「{char}」变体「{label}」没有可用母版图片，未生成')
                    continue
                trans = translated_map.get(req['request_id']) or {}
                zh_p, en_p, denoise = axp.build_prompts(req, bundle['char_facts'].get(char), template_id, engine_provider, trans.get('change_en', ''))
                use_p = en_p if engine_provider == 'local_comfyui' else zh_p
                try:
                    url = gen_edit_img('var:' + req['request_id'], use_p, rec_v['portrait'], f'{char}·{label}', denoise=denoise)
                    if not url:
                        raise RuntimeError('图片引擎返回空结果')
                    expr_entry = {
                        'id': req['expression_id'], 'name': label, 'image': url,
                        'changePrompt': req['change_prompt'], 'placementHint': req['placement_hint'],
                        'derivedFromMaster': rec_v['portrait'], 'editPrompt': use_p[:1200], 'identityLocked': True,
                    }
                    rec_v['expressions'] = [e for e in (rec_v.get('expressions') or []) if e.get('id') != req['expression_id']]
                    rec_v.setdefault('expressions', []).append(expr_entry)
                    _ledger('character_expression', f'{char}·{label}', url, (char_w, char_h),
                            bundle['char_light_specs'].get(char), char_id=rec_v['id'],
                            extra={'parentAssetId': rec_v['id'], 'expressionId': req['expression_id'],
                                   'baseMasterUrl': rec_v['portrait'], 'changePrompt': req['change_prompt'],
                                   'placementHint': req['placement_hint'], 'derivedFrom': 'master_reference_edit'})
                    emo = trans.get('expression_enum') if trans.get('expression_enum') in axp.CANONICAL_EXPRESSIONS else axp.emotion_for(req['change_prompt'])
                    generated_variations.append({
                        'request_id': req['request_id'], 'expression_id': req['expression_id'],
                        'character_name': char, 'label': label, 'change_prompt': req['change_prompt'],
                        'placement_hint': req['placement_hint'], 'expression_enum': emo,
                    })
                    expression_summary['generated'] += 1
                    cut_note = engine_cutout_note()
                    if cut_note:
                        expression_summary['notes'].append(f'变体「{char}·{label}」抠图提示：{cut_note}')
                except Exception as verr:
                    if isinstance(verr, PipelineCancelled) or _is_fatal_image_error(verr):
                        raise RuntimeError(f'图片接口鉴权/余额或取消原因中断，已保留已出图片，处理后可点「重试」续跑：{str(verr)[:160]}') from verr
                    image_warnings.append(f'角色「{char}」变体「{label}」生成失败：{str(verr)[:200]}')
                update_job(db_path, job_id, stage='image_assets', progress=89 + int(3 * (vi + 1) / max(1, len(expression_requests))),
                           message=f'基于母版绘制人物变体（{vi + 1}/{len(expression_requests)}）')

            log_step(db_path, job_id, 'image_assets', f'已生成 {expression_summary["generated"]} 张变体，正在按创作者描述的场景自动编排立绘', 92)
            placement_reports, placement_notes = axp.apply_auto_placement(call_llm, parse_json, game_chapters, generated_variations)
            expr_by_id = {}
            for rec_e in char_records:
                for e in rec_e.get('expressions') or []:
                    expr_by_id[e['id']] = e
            for pr in placement_reports:
                e = expr_by_id.get(pr['expression_id'])
                if e is not None:
                    e['placements'] = {'matchedCount': pr['matched_count'], 'nodeRefs': pr['node_refs'],
                                       'reason': pr['reason'], 'method': pr['method']}
                expression_summary['placed_nodes'] += int(pr.get('matched_count') or 0)
            expression_summary['placements'] = placement_reports
            expression_summary['notes'].extend(placement_notes)

        # 3) 最后按模板频率生成少量 16:9 关键 CG（唯一允许 1–3 人同框的资产）。
        cg_plans = bundle['cg_plans']
        for ci, cg in enumerate(cg_plans):
            url = ''
            if engine_on:
                p = prompt_overrides.get(cg['key']) or cg['prompt']
                try:
                    url = gen_img('cg:' + cg['key'], p, cg['name'], 'cg', False, negative_overrides.get(cg['key'], cg['negative']))
                    if url:
                        _ledger('cg', cg['name'], url, (scene_w, scene_h), cg.get('light_spec'), extra={'derivedFrom': 'full_illustration'})
                except Exception as image_error:
                    if isinstance(image_error, PipelineCancelled) or _is_fatal_image_error(image_error):
                        raise RuntimeError(f'关键CG图片接口鉴权/余额或取消原因中断，已出图已保留，可点「重试」续跑：{str(image_error)[:160]}') from image_error
                    image_warnings.append(f'关键CG「{cg["name"]}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=90+int(2*(ci+1)/max(1,len(cg_plans))),message=f'关键 CG 叙事插图（{ci+1}/{len(cg_plans)}）')
            if url:
                file_name = url.rsplit('/', 1)[-1]
                file_path = 'uploads/ai_assets/' + file_name
                scene_records.append((work_id, cg['name'], '关键CG', cg['cg_meta']['beat'][:500], file_name, file_path, url, 0, 'image/png', now()))
                cg_generated_meta.append({'scene_name': cg['name'], 'chapter_index': cg['chapter_index'],
                                          'node_id': cg['node_id'], 'node_index': cg['node_index'], 'url': url})

        dialogue_tasks = [{'scene_id': sc.get('scene_id'), 'speakers': sc.get('cast') or [],
                           'scene_goal': sc.get('purpose') or sc.get('goal') or '', 'obstacle': sc.get('obstacle') or '',
                           'turn': sc.get('turn') or '', 'emotional_progression': [sc.get('mood') or ''],
                           'canon_constraints': ['不改变原著关键事件与人物动机'],
                           'output_fields': ['speaker', 'text', 'expression', 'action', 'shot', 'focus']} for ch in game_chapters for sc in (ch.get('scenePlan') or [])[:3]][:6]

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
        story = {
            'version': 4, 'chapters': game_chapters, 'characters': char_records, 'worldBible': bible, 'qaReport': qa,
            'narrativeCanon': book_canon,
            'dialogueTemplate': {**dstyle, 'version': dt.template_version(), 'locked': True, 'thinkingPolicy': {k: dt.resolve_thinking(k) for k in ('book_canon','story_architect','dialogue_playwright','voice_director','continuity_auditor','extract')}},
            'styleTemplate': {
                'id': template_id, 'version': vt.template_version(), 'locked': True,
                'nameZh': t_conf.get('name_zh', ''), 'nameEn': t_conf.get('name_en', ''),
                'selectionReason': template_reason, 'styleBlockZh': t_style,
                'palette': (t_conf.get('style') or {}).get('palette') or {},
                'lighting': (t_conf.get('style') or {}).get('lighting') or {},
                'stageRule': (vt.get_pack().get('shared') or {}).get('stage') or {},
            },
            'assetLedger': asset_ledger,
            'adaptationReport': {'method': 'book_canon -> chapter_contract_scene_beats -> dialogue_playwright -> voice_director -> continuity_auditor + template_QA',
                                 'template_id': template_id, 'dialogue_template': {k: dstyle.get(k) for k in ('preset_id','preset_name','voice_family','voice_subvariant','voice_lock','engine','story_mode','reason')},
                                 'chapters': adaptation_reports},
            'generation': {'job_id': job_id, 'source_filename': work['source_filename'],
                           'adaptation': options.get('adaptation', 'faithful'), 'created_at': now(),
                           'template_id': template_id, 'art_style': style, 'dialogue_preset': dstyle['preset_id'],
                            'voice_lock': dstyle['voice_lock'], 'dialogue_engine': dstyle['engine'], 'story_mode': dstyle['story_mode'],
                            'llmCallSummary': _llm_timing_summary(LLM_CALL_STATS[llm_stat_start:])},
            'artPrompts': {
                'template_id': template_id,
                'characters': [{'name': n, 'prompt': p, 'prompt_cn': bundle['char_prompts_cn'].get(n, ''), 'asset_role': 'character_master'} for n, p in character_art_prompts.items()],
                'locations': [{'name': n, 'prompt': p, 'prompt_cn': bundle['scene_prompts_cn'].get(n, ''), 'asset_role': 'background_plate'} for n, p in scene_art_prompts.items()],
            },
            'artReview': [{'id': x['id'], 'kind': x['kind'], 'assetRole': x.get('asset_role'), 'templateId': template_id,
                           'category': x['category'], 'name': x['name'], 'prompt': x['prompt'], 'prompt_cn': x.get('prompt_cn', ''),
                           'source_quote': x.get('source_quote', ''), 'edited': bool(x.get('edited')),
                           'spec': x.get('spec', {}), 'taxonomy': x.get('taxonomy', []), 'coverage': x.get('coverage', {})} for x in art_plan],
            'promptSpec': {'project': {'template_id': template_id, 'style': t_style, 'stage': (vt.get_pack().get('shared') or {}).get('stage') or {}},
                           'characters': character_specs, 'backgrounds': scene_specs},
            'dialogueTasks': dialogue_tasks, 'expressionPlan': expression_summary,
        }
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
        _check_job_active(db_path, job_id)
        story.setdefault('generation', {})['resume'] = resume_stats
        with sqlite3.connect(db_path) as c:
            bg_db_ids, cg_db_ids = {}, {}
            c.execute("DELETE FROM scenes WHERE work_id=? AND category IN ('背景场景','关键CG')", (work_id,))
            c.execute("DELETE FROM work_characters WHERE work_id=?", (work_id,))
            bg_row_ids = []
            for row in scene_records:
                cur = c.execute('''INSERT INTO scenes(work_id,name,category,description,file_name,file_path,preview_url,size,mime_type,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''', row)
                if row[2] == '关键CG':
                    cg_db_ids[row[1]] = str(cur.lastrowid)
                else:
                    bg_db_ids[row[1]] = str(cur.lastrowid)
                    bg_row_ids.append(str(cur.lastrowid))
            asset_by_chapter_scene = {}
            for bi, bgloc in enumerate(locations):
                if bi < len(bg_row_ids):
                    for (ci_ref, sid_ref) in bgloc.get('_refs') or []:
                        asset_by_chapter_scene[(int(ci_ref), str(sid_ref))] = bg_row_ids[bi]
            scene_map = {r[0]: r[1] for r in c.execute("SELECT name,id FROM scenes WHERE work_id=? AND category!='关键CG' ORDER BY id ASC", (work_id,)).fetchall()}
            for entry in asset_ledger:
                if entry.get('assetRole') == 'background_plate' and entry['name'] in bg_db_ids:
                    entry['assetDbId'] = bg_db_ids[entry['name']]
                elif entry.get('assetRole') == 'cg' and entry['name'] in cg_db_ids:
                    entry['assetDbId'] = cg_db_ids[entry['name']]
            character_map = {ch['name']: ch['id'] for ch in char_records}
            for ci, chapter in enumerate(game_chapters):
                for node in chapter['nodes']:
                    scene_name = node.get('scene_name') or (node.get('direction') or {}).get('background') or ''
                    matched = match_scene_id(scene_name, scene_map)
                    node['sceneId'] = str(matched) if matched else ''
                    node['focusId'] = character_map.get(str(node.get('focus') or ''), '')
                # 背景轨道来自分场计划；人物轨道不按 cast 整段铺满，只按当前焦点生成。
                chapter['backgroundTracks'] = []
                chapter['characterTracks'] = []
                node_list = chapter['nodes']
                first_bg_asset = bg_row_ids[0] if bg_row_ids else ''
                per_node_assets = []
                for ni, n in enumerate(node_list):
                    sid = str(n.get('scene_id') or '')
                    aid = asset_by_chapter_scene.get((ci, sid), '')
                    if not aid and n.get('scene_name'):
                        aid = str(match_scene_id(n.get('scene_name'), scene_map) or _loose_scene_match(n.get('scene_name'), scene_map) or '')
                    if not aid:
                        aid = per_node_assets[-1] if per_node_assets and per_node_assets[-1] else first_bg_asset
                    if aid:
                        n['sceneId'] = str(aid)
                    per_node_assets.append(aid)
                ti = 0
                while ti < len(per_node_assets):
                    aid = per_node_assets[ti]
                    tj = ti + 1
                    while tj < len(per_node_assets) and per_node_assets[tj] == aid:
                        tj += 1
                    if aid:
                        chapter['backgroundTracks'].append({'id': 'track_' + uuid.uuid4().hex[:10], 'assetId': aid, 'startIndex': ti, 'duration': tj - ti})
                    ti = tj
                _fill_track_gaps(chapter, character_map, {str(v): k for k, v in scene_map.items()})

                # CG 只挂在对应高潮节点上；未成功出图的 shot=cg 回退为普通 medium 镜头。
                cg_tracks = []
                covered_beats = set()
                for meta in cg_generated_meta:
                    if meta['chapter_index'] != ci or meta['scene_name'] not in cg_db_ids:
                        continue
                    idx = next((k for k, n in enumerate(node_list) if n.get('id') == meta['node_id']), int(meta.get('node_index') or 0))
                    if not (0 <= idx < len(node_list)):
                        continue
                    node = node_list[idx]
                    start = int(node['timelineCol']) if node.get('timelineCol') not in (None, '') else idx
                    cg_tracks.append({'id': 'track_' + uuid.uuid4().hex[:10], 'assetId': str(cg_db_ids[meta['scene_name']]),
                                      'startIndex': start, 'duration': 1, 'lane': 0})
                    node['shot'] = node['direction']['shot'] = 'cg'
                    covered_beats.add(start)
                chapter['cgTracks'] = cg_tracks
                for idx, node in enumerate(node_list):
                    beat = int(node['timelineCol']) if node.get('timelineCol') not in (None, '') else idx
                    if node.get('shot') == 'cg' and beat not in covered_beats:
                        node['shot'] = node['direction']['shot'] = 'medium'
                chapter['characterTracks'] = vt.build_focus_character_tracks(chapter, character_map)
                chapter['shots'] = [{
                    'nodeId': n.get('id'), 'kind': n.get('shot') or 'medium',
                    'focus': n.get('focus') or '', 'focusId': n.get('focusId') or '',
                    'expressionId': n.get('expression') or 'neutral', 'expressionAssetId': n.get('expressionAssetId') or '',
                    'cgAssetId': next((t['assetId'] for t in cg_tracks if int(t['startIndex']) <= (int(n['timelineCol']) if n.get('timelineCol') not in (None, '') else idx) < int(t['startIndex']) + int(t.get('duration') or 1)), None),
                } for idx, n in enumerate(node_list)]
            c.commit()
            log_step(db_path,job_id,'agent5','Agent 6 正在自检：场景关联、缺图补齐与预览兜底',93)
            try:
                media_audit = audit_and_repair_media(db_path, job_id, work_id, game_chapters, scene_map, character_map, char_records, engine_on, engine_provider, character_art_prompts, scene_art_prompts, character_negative, scene_negative, image_warnings, template_id=template_id)
            except Exception as audit_error:
                media_audit = {'status': 'error', 'error': str(audit_error)[:200], 'scene_links_repaired': 0, 'images_repaired': 0, 'placeholders': 0}
                image_warnings.append(f'媒体自检异常：{str(audit_error)[:160]}')
            # Agent 6 补图/补轨后再次确保非 CG 舞台无多人残留轨道。
            for chapter in game_chapters:
                chapter['characterTracks'] = vt.build_focus_character_tracks(chapter, character_map)
            lanes_fixed = assign_lanes(game_chapters)
            for _ch in game_chapters:
                _ml = 0
                for _k in ('nodes','backgroundTracks','characterTracks','cgTracks','bgmTracks','sfxTracks','imageTracks'):
                    for _x in (_ch.get(_k) or []):
                        if isinstance(_x.get('lane'), int): _ml = max(_ml, _x['lane'])
                _ch['laneCount'] = max(int(_ch.get('laneCount') or 1), _ml + 1)
            media_audit['lanes_assigned'] = lanes_fixed
            media_audit['single_focus_enforced'] = True
            story['mediaAudit'] = media_audit
            from .studio_media import protect_draft
            _check_job_active(db_path, job_id)
            c.execute("BEGIN IMMEDIATE")
            _st = c.execute('SELECT status FROM ai_jobs WHERE id=?', (job_id,)).fetchone()
            if not _st or _st[0] == 'cancelled' or not c.execute('SELECT 1 FROM works WHERE id=?', (work_id,)).fetchone():
                raise PipelineCancelled('任务或作品已取消/删除，停止写入旧结果')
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
        result={'template_id':template_id,'dialogue_preset':dstyle['preset_id'],'voice_lock':dstyle['voice_lock'],'engine':dstyle['engine'],'story_mode':dstyle['story_mode'],'template_name':t_conf.get('name_zh',''),'cg_generated':len(cg_generated_meta),'asset_ledger_count':len(asset_ledger),'characters':len(char_records),'scenes':len(scene_records),'chapters':len(game_chapters),'nodes':sum(len(x['nodes']) for x in game_chapters),'images_enabled':engine_on,'image_provider':engine_provider,'llm_timing':_llm_timing_summary(LLM_CALL_STATS[llm_stat_start:]),'expressions_generated':expression_summary.get('generated',0),'expression_placed_nodes':expression_summary.get('placed_nodes',0),'image_status':image_status,'images_generated':len(produced_images)+repaired_images,'media_audit':media_audit,'image_warnings':image_warnings,'art_prompts_generated':True,'qa_issues':len(qa.get('issues',[])),'integrity_status':integrity_report['status'],'integrity_errors':integrity_report['summary']['errors'],'integrity_warnings':integrity_report['summary']['warnings'],'resume':resume_stats}
        final_message=f'已按视觉模板 {template_id} 与台词/剧情模板 {dstyle["preset_id"]}（声线 {dstyle["voice_lock"]}）完成制作：Book Canon、章节契约、声线审校与连续性检查已写入，可进入故事编辑器试玩。'
        if not engine_on:
            final_message='文字流程已完成；未启用图片引擎（IMAGE_PROVIDER=none），已跳过出图；模板化剧情与完整中英文绘图提示词已保存。'
        elif image_status=='failed':
            final_message='文字流程已完成；图片引擎（'+engine_provider+'）未能生成任何图片，已跳过。请检查 ComfyUI 是否启动、模型文件名是否正确。剧情与人物资料不受影响。'
        elif image_status=='partial':
            final_message=f'文字流程已完成；图片引擎（{engine_provider}）已生成 {len(produced_images)} 张图片，部分失败已跳过，不影响剧情和人物资料。'
        elif produced_images:
            final_message=f'图片引擎（{engine_provider}）已生成 {len(produced_images) + repaired_images} 张图片（含自检补图 {repaired_images} 张），模板 {template_id}，可进入故事编辑器查看或发布后试玩。'
        audit_repaired=int((media_audit or {}).get('scene_links_repaired') or 0)
        if audit_repaired or repaired_images or int((media_audit or {}).get('placeholders') or 0):
            final_message+=f"（Agent 6 自检：修复场景关联 {audit_repaired} 处、补齐图片 {repaired_images} 张、残留占位 {int((media_audit or {}).get('placeholders') or 0)} 处）"
        if expression_summary.get('generated'):
            final_message += f"（另按你的配置基于原角色母版生成 {expression_summary['generated']} 张表情/角度/状态变体，并自动放置到 {expression_summary['placed_nodes']} 个剧情节点）"
        if resume_stats.get('reused_images') or resume_stats.get('reused_chapters') or resume_stats.get('reused_bible'):
            final_message += f"（续跑复用：已复用 {resume_stats['reused_images']} 张已出图片、{resume_stats['reused_chapters']} 个已完成章节等，未重复扣费）"
        update_job(db_path,job_id,status='completed',stage='completed',progress=100,message=final_message,result_json=json.dumps(result,ensure_ascii=False),finished_at=now())
    except PipelineCancelled:
        try:
            update_job(db_path,job_id,status='cancelled',message='已取消生成（已完成的剧本与已出图片已保留，可点重试继续）',finished_at=now())
        except Exception:
            pass
    except Exception as exc:
        import traceback
        traceback.print_exc()
        # Keep the last real stage instead of replacing it with the generic word
        # 'failed'; the UI can then point to the exact stage that stopped.
        failed_stage='unknown'
        try:
            status_conn = sqlite3.connect(db_path)
            try:
                row=status_conn.execute('SELECT stage,status FROM ai_jobs WHERE id=?',(job_id,)).fetchone()
                if row and row[0]: failed_stage=row[0]
                if row and (row[1] or '').lower() == 'cancelled':
                    update_job(db_path,job_id,status='cancelled',message='已取消生成（已保留检查点供重试）',finished_at=now())
                    return
            finally:
                status_conn.close()
        except Exception:
            pass
        update_job(db_path,job_id,status='failed',stage=failed_stage,message=str(exc)[:500],finished_at=now())
    finally: conn.close()
