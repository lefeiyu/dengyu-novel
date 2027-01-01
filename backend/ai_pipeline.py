"""StoryForge five-agent novel-to-visual-novel pipeline.
All provider keys are read from environment variables; never sent to the browser.
"""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .lanes import assign_lanes
from .story_integrity import normalize_story, audit_story
from . import prompt_taxonomy as taxonomy
from . import visual_templates as vt
from . import visual_pipeline as vp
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
            prompt='''请分析下面这段中文小说，严格只提取原文明确支持的信息，不要猜测。输出 JSON：{"characters":[{"name":"","role":"","age":"","pronouns":"","appearance":"","personality":"","background":"","goals":"","secrets":"","relations":[{"target":"","relation":""}],"voice":"","voice_profile":{"speech_length":"","vocabulary":"","address_forms":[],"avoid_words":[],"signature_action":""},"sample_lines":[""],"evidence":[{"quote":"原文短句","chapter":"__CH_TITLE__"}]}],"locations":[{"name":"","description":"","visual_features":"","time_or_weather":"","era_or_architecture":""}],"events":[{"event":"","cause":"","result":"","characters":[],"chapter":"__CH_TITLE__"}],"summary":"","era":"故事发生的时代/朝代/年代","region":"地域/国家/城市"}\n章节：__CH_TITLE__\n正文：\n__CH_TEXT__'''.replace('__CH_TITLE__', ch['title']).replace('__CH_TEXT__', ch['text'])
            data=parse_json(call_llm('story','你是严谨的长篇小说分析师。只输出 JSON，不编造。',prompt))
            extracts.append(data)
            update_job(db_path,job_id,stage='agent1',progress=10+int(18*(idx+1)/len(chapters)),message=f'Agent 1 正在分析原著（{idx+1}/{len(chapters)}）')
        merged_prompt='请合并以下分段分析，去重并统一人物/地点名称。保留证据出处。输出 JSON：{"characters":[],"locations":[],"events":[],"world_rules":[],"timeline":[],"overall_summary":"","era":"","region":"","setting":"","tone":"","summary":"","style_guide":""}。不得新增原文没有的信息。\n'+json.dumps(extracts,ensure_ascii=False)
        bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',merged_prompt))
        characters=bible.get('characters',[])[:40]; locations=bible.get('locations',[])[:30]
        if not characters:
            # 合并步骤偶尔会把数组留空，补一次强制要求，避免后续人物/图片阶段整体空转。
            retry_bible=parse_json(call_llm('story','你是小说资料库整理师。必须依据输入数据去重，未知字段留空。',
                merged_prompt+'。注意：characters 与 locations 两个数组不得为空，必须覆盖原文里所有有名有姓的角色和主要地点。',0.1))
            if retry_bible.get('characters'):
                bible=retry_bible
                characters=bible.get('characters',[])[:40]; locations=bible.get('locations',[])[:30]

        # 视觉生产模板在剧本改编前锁定：同一作品只锁一套 T1/T2/T3，之后任何 Agent 不得混搭画风。
        template_id, template_reason = vt.choose_template(options, work, chr(10).join(c['text'] for c in chapters[:3]), bible)
        t_conf = vt.get_template(template_id)
        t_style = (t_conf.get('style') or {}).get('style_block_zh') or vt._style_pair(template_id)[0]
        options['resolved_template_id'] = template_id
        log_step(db_path,job_id,'agent2_outline',f'已锁定视觉模板 {template_id}（{t_conf.get("name_zh", template_id)}）：半身母版 2:3 头到胯、舞台高 93%、单人焦点居中、全作品统一画风与色板',30)

        # Agent 2: screenplay-first adaptation (outline -> scene plan -> playable script).
        # The model must not simply segment and relabel the source prose.
        log_step(db_path,job_id,'agent2_outline','Agent 2A 正在提取剧情骨架',34)
        game_chapters=[]
        adaptation_reports=[]
        for idx,ch in enumerate(chapters):
            adapt_rule={'faithful':'严格忠于原著：不得改变关键事件、人物身份、动机、因果和结局；允许压缩描写、调整叙事媒介，但不得编造改变事实的情节。互动只允许在不改变原著结果的前提下提供观察/态度选择。',
                        'light':'保留原著主线、人物动机和结局；可增加少量有反馈的互动支线，但不得覆盖原著关键事实。',
                        'deep':'保留原著核心事件和人物弧光；可扩展支线与结局，但每项新增内容必须明确标记为 AI 创作。'}.get(options.get('adaptation','faithful'),'严格忠于原著。')
            spack = vp.script_prompt_pack(template_id, bible, characters, adapt_rule)
            # Pass A: extract only dramatic beats. This is not a prose summary.
            outline_prompt=f'''你是影视/互动叙事的「剧情总编」。阅读原著后，只提取可被演出的剧情骨架，不要改写原文。
输出严格 JSON：{{"chapter_title":"{ch['title']}","logline":"一句话概括本章戏剧冲突","events":[{{"event_id":"E1","order":1,"event":"发生了什么（客观事实）","cause":"原因","consequence":"结果/悬念","characters":["人物名"],"location":"地点","must_preserve":true,"source_evidence":"原文短引，最多40字"}}],"character_arcs":[{{"character":"","goal":"","tactic":"","emotional_turn":""}}],"mysteries":["本章建立但未解答的悬念"],"facts_not_to_invent":["不可擅自补充的事实"]}}。
规则：1. 按因果而非段落顺序归纳；2. 合并重复描写；3. 不要把天气、衣服、家具等细节当成独立剧情事件，除非它推动冲突；4. 不新增原文没有的身份、动机、对白和结果；5. 事件通常 5-12 个，按本章实际复杂度决定，不要凑数。
改编约束：{adapt_rule}
章节：{ch['title']}\n原著：\n{ch['text']}''' + spack['outline_extra']
            outline=parse_json(call_llm('writer','你是严谨的影视剧情总编。只输出 JSON，不得把原文段落复制成事件。',outline_prompt,0.15), stage=f'Agent 2A 剧情骨架：{ch["title"]}')
            events=outline.get('events',[])
            if not events: raise RuntimeError(f'章节「{ch["title"]}」未能提取剧情骨架')
            update_job(db_path,job_id,stage='agent2_sceneplan',progress=36+int(4*(idx+1)/len(chapters)),message=f'Agent 2A 已提取剧情骨架（{idx+1}/{len(chapters)}）')

            # Pass B: turn dramatic beats into shootable scenes.
            scene_prompt=f'''你是视觉小说的「分场编剧」。请根据剧情骨架设计可演出的场景表，不要写最终台词。
输出严格 JSON：{{"scenes":[{{"scene_id":"S1","order":1,"location":"具体地点","time":"时间/天气（原文有才写）","purpose":"本场戏的戏剧目的","event_ids":["E1"],"cast":["人物"],"opening_image":"开场画面，具体可绘制","actions":["可被画面表现的动作"],"dialogue_beats":["谁需要对谁说什么（只概述，不编造原句）"],"essential_information":["玩家必须知道的信息，尽量通过对白/道具/画面传达"],"compress_or_omit":["可以省略或压缩的重复说明"],"exit_hook":"场景结束时留下的悬念/转场"}}]}}。
规则：场景按地点/时间/戏剧目标变化切分，不按原文段落机械切分；一个场景围绕一个主要冲突；重要事件不能遗漏；不要把人物档案、组织百科、地理介绍整段塞进旁白；能通过背景、人物动作、道具表达的信息不要用旁白解释。场景数量按实际决定，不要为了数量拆碎。
剧情骨架：{json.dumps(outline,ensure_ascii=False)}
原著全文（仅用于核对事实）：\n{ch['text']}''' + spack['scene_rules']
            scene_plan=parse_json(call_llm('writer','你是成熟视觉小说的分场编剧。输出可执行的分场计划，拒绝文学段落搬运。',scene_prompt,0.2), stage=f'Agent 2B 场景分场：{ch["title"]}')
            scenes=scene_plan.get('scenes',[])
            if not scenes: raise RuntimeError(f'章节「{ch["title"]}」未能生成场景计划')
            update_job(db_path,job_id,stage='agent2_script',progress=40+int(5*(idx+1)/len(chapters)),message=f'Agent 2B 已完成分场设计（{idx+1}/{len(chapters)}）')

            # Pass C: write the playable visual-novel screenplay.
            script_prompt = (spack['script_rules_text'] +
                f'\n章节：{ch["title"]}\n剧情骨架：{json.dumps(outline,ensure_ascii=False)}' +
                f'\n分场计划：{json.dumps(scene_plan,ensure_ascii=False)}' +
                f'\n人物资料（含外貌、背景与性格）：{json.dumps(characters,ensure_ascii=False)[:12000]}' +
                f'\n原著全文（仅用于核实事实与核对 source_quote，不得照搬段落）：\n{ch["text"]}')
            out_data=parse_json(call_llm('writer', spack['script_system'], script_prompt, 0.25), stage=f'Agent 2C 视觉剧本编写：{ch["title"]}')
            raw_nodes=out_data.get('nodes',[])
            if not raw_nodes: raise RuntimeError(f'章节「{ch["title"]}」没有生成可玩剧本节点')
            nodes, norm_notes = vp.normalize_screenplay(raw_nodes, template_id)
            seen=set()
            for ni,n in enumerate(nodes):
                n['id']=str(n.get('id') or f'n{ni+1}')
                if n['id'] in seen: n['id']=f'n{ni+1}_{uuid.uuid4().hex[:4]}'
                seen.add(n['id'])
            ids={n['id'] for n in nodes}
            for n in nodes:
                for choice in n.get('choices',[]):
                    if choice.get('targetId') not in ids: choice['targetId']=''
                if n.get('type')=='choice' and len(n.get('choices') or [])<2:
                    n['choices']=[]; n['type']='narration'
            issues, rhythm_metrics = vp.screenplay_issues(nodes, template_id)
            blocking=[x for x in issues if x['severity']=='error' or '连续旁白' in x.get('message','') or '多个选项指向同一' in x.get('message','')]
            if blocking:
                repair_prompt=(spack['script_rules_text'] +
                    f'\n请修复以下剧本的结构性问题并保持原著关键事件不丢失。只输出完整 JSON：{{"title":"{ch["title"]}","nodes":[...]}}。' +
                    f'\nQA 错误：{json.dumps(blocking,ensure_ascii=False)}' +
                    f'\n剧情骨架：{json.dumps(outline,ensure_ascii=False)}' +
                    f'\n原剧本：{json.dumps({"nodes":nodes},ensure_ascii=False)}')
                try:
                    repaired=parse_json(call_llm('writer', spack['script_system'], repair_prompt, 0.15), stage=f'Agent 2C 修订：{ch["title"]}')
                    if repaired.get('nodes'):
                        nodes, extra_notes = vp.normalize_screenplay(repaired['nodes'], template_id)
                        norm_notes.extend(extra_notes)
                except Exception as repair_exc:
                    norm_notes.append(f'剧本修订调用未完成，保留确定性规范化结果：{str(repair_exc)[:120]}')
            seen=set()
            for ni,n in enumerate(nodes):
                n['id']=str(n.get('id') or f'n{ni+1}')
                if n['id'] in seen: n['id']=f'n{ni+1}_{uuid.uuid4().hex[:4]}'
                seen.add(n['id'])
            ids={n['id'] for n in nodes}
            for n in nodes:
                for choice in n.get('choices',[]):
                    if choice.get('targetId') not in ids: choice['targetId']=''
            issues, rhythm_metrics = vp.screenplay_issues(nodes, template_id)
            final_long=[{'node_id':n.get('id'),'length':len((n.get('text') or '').strip()),'title':n.get('title','')} for n in nodes if n.get('type')=='narration' and len((n.get('text') or '').strip())>45]
            game_chapters.append({'id':'chapter_'+uuid.uuid4().hex[:10],'title':out_data.get('title') or ch['title'],'nodes':nodes,'scenePlan':scene_plan.get('scenes',[]),'plotOutline':outline,'rhythmMetrics':rhythm_metrics,'scriptNormNotes':norm_notes})
            adaptation_reports.append({'chapter':ch['title'],'template_id':template_id,'scene_count':len(scenes),'event_count':len(events),'node_count':len(nodes),'narration_count':sum(1 for n in nodes if n.get('type')=='narration'),'dialogue_count':sum(1 for n in nodes if n.get('type')=='dialogue'),'choice_count':sum(1 for n in nodes if n.get('type')=='choice'),'long_narrations':final_long,'rhythm_metrics':rhythm_metrics,'norm_notes':norm_notes,'issues':issues})
            update_job(db_path,job_id,stage='agent2_script',progress=45+int(10*(idx+1)/len(chapters)),message=f'Agent 2C 已完成模板化剧本编写（{idx+1}/{len(chapters)}，对白均值 {rhythm_metrics["avg_chars_per_dialogue"]} 字）')

        # Agent 3: 镜头与演出润色（不覆盖模板硬约束，不破坏人物声线）
        log_step(db_path,job_id,'agent3','Agent 3 正在按锁定模板设计镜头、焦点与微表情',57)
        staging_rules = vp.script_prompt_pack(template_id, bible, characters, '')['staging_rules']
        for ci,chapter in enumerate(game_chapters):
            compact=[{'id':n['id'],'type':n['type'],'speaker':n['speaker'],'text':n['text'],'scene_name':n.get('scene_name',''),
                      'shot':n.get('shot'),'focus':n.get('focus'),'expression':n.get('expression'),'action':n.get('action')} for n in chapter['nodes']]
            prompt=('为视觉小说节点做演出微调。background 只能从地点清单原样复制（都不合适留空）：' +
                json.dumps([x.get('name','') for x in locations[:30] if x.get('name')],ensure_ascii=False) +
                staging_rules +
                '。输出 JSON：{"nodes":[{"id":"原节点id","shot":"medium","focus":"角色名或空","position":"center","expression":"neutral","action":"","background":"","transition":"fade|cut|none","music_mood":"","sfx":"","text":"原台词或润色后的完整台词"}]}\n' +
                json.dumps(compact,ensure_ascii=False))
            try:
                staging=parse_json(call_llm('director','你是视觉小说演出导演，严格遵守锁定舞台与声线规则。只输出 JSON。',prompt,0.2))
            except Exception:
                staging={'nodes':[]}
            stage_map={x.get('id'):x for x in (staging.get('nodes') or []) if isinstance(x,dict)}
            for node in chapter['nodes']:
                sd=stage_map.get(node['id'],{})
                old_d=node.get('direction') or {}
                expr=sd.get('expression') if sd.get('expression') in vp.EXPRESSIONS else node.get('expression','neutral')
                shot=sd.get('shot') if sd.get('shot') in vp.SHOTS else node.get('shot','medium')
                focus=sd.get('focus') if sd.get('focus') is not None else node.get('focus','')
                action=str(sd.get('action') if sd.get('action') is not None else node.get('action',''))[:30]
                bg_name=str(sd.get('background') or node.get('scene_name') or '')
                if bg_name and bg_name not in [x.get('name','') for x in locations[:30]]:
                    bg_name=str(node.get('scene_name') or '')
                trans=sd.get('transition') if sd.get('transition') in vp.TRANSITIONS else old_d.get('transition','fade')
                node['shot'],node['focus'],node['expression'],node['action']=shot,str(focus or ''),expr,action
                node['direction']={'position':'center','expression':expr,'action':action,'background':bg_name,
                                   'transition':trans,'music_mood':str(sd.get('music_mood') or old_d.get('music_mood') or ''),
                                   'sfx':str(sd.get('sfx') or old_d.get('sfx') or ''),'shot':shot,'focus':str(focus or '')}
                new_text=str(sd.get('text') or '').strip()
                if node['type']=='dialogue' and new_text and len(new_text)<=60 and new_text!=node['text']:
                    node['text']=new_text
                    node['source_type']='adaptation'
            vp.revalidate_staging(chapter['nodes'], template_id)

        # Agent 4（视觉模板 v1.0）：LLM 只提取可观察事实，画风/镜头/比例/光位/色板由锁定模板代码注入。
        log_step(db_path,job_id,'agent4_prompt',f'Agent 4 正在按锁定模板 {template_id}（{t_conf.get("name_zh")}）提取角色定妆与场景材质事实',62)
        style = f"{template_id} {t_conf.get('name_zh', '')}｜{t_style}"
        local_engine = image_provider() == 'local_comfyui'
        engine_on = image_engine_enabled()
        engine_provider = image_provider()
        quota = image_asset_limit() or 12
        char_total = min(len(characters), 12)
        char_quota = min(char_total, quota)
        scene_total = min(len(locations), 12)
        scene_quota = min(scene_total, quota)
        cg_quota = image_cg_asset_limit() if engine_on else 0
        char_w, char_h = engine_size_for('character')
        scene_w, scene_h = engine_size_for('scene')

        char_records = []
        for i, c in enumerate(characters[:12]):
            name = c.get('name') or f'角色{i+1}'
            char_records.append({
                'id': 'character_' + uuid.uuid4().hex[:12], 'name': name, 'role': c.get('role', ''),
                'age': c.get('age', ''), 'pronouns': c.get('pronouns', ''),
                'bio': '；'.join(x for x in [c.get('appearance', ''), c.get('personality', ''), c.get('background', ''), c.get('goals', ''), c.get('secrets', '')] if x),
                'relations': json.dumps(c.get('relations', []), ensure_ascii=False), 'voice': c.get('voice', ''),
                'sampleLines': '\n'.join(c.get('sample_lines', [])[:5]), 'portrait': '', 'artPrompt': '',
                'expressions': [], 'evidence': c.get('evidence', []),
                'dialogueStyle': {'bubble': 'soft', 'decoration': 'minimal', 'nameColor': '#2563eb'},
            })

        bundle = vp.prepare_art_bundle(
            template_id, bible, characters, locations, char_records, game_chapters,
            local_engine=local_engine, char_wh=(char_w, char_h), scene_wh=(scene_w, scene_h),
            char_quota=char_quota, scene_quota=scene_quota, cg_quota=cg_quota,
        )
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

        art_plan = bundle['art_plan']
        if engine_on and art_plan and os.getenv('ART_REVIEW','1').lower() not in {'0','false','off','no'}:
            decision = wait_art_decision(db_path, job_id, art_plan)
            art_plan = apply_art_decision(art_plan, decision)
            edited = [x['name'] for x in art_plan if x.get('edited')]
            if edited:
                log_step(db_path,job_id,'image_assets','已按你修改后的提示词绘制（仍会保留模板比例/画风硬约束）：'+'、'.join(edited[:6]),71)
            elif decision:
                log_step(db_path,job_id,'image_assets','已确认模板提示词，开始按「先背景后人物再 CG」顺序绘制',71)
            else:
                log_step(db_path,job_id,'image_assets','未收到确认，按模板锁定提示词继续绘制',71)
        prompt_overrides = {x['id']: x['prompt'] for x in art_plan}

        asset_ledger = []
        scene_records = []
        cg_generated_meta = []
        model_label = (os.getenv('SEEDREAM_MODEL') or 'seedream') if engine_provider != 'local_comfyui' else (os.getenv('COMFYUI_CHECKPOINT') or 'comfyui')

        def _ledger(asset_role, name, url, size_pair, lspec, char_id='', extra=None):
            entry = {'assetRole': asset_role, 'templateId': template_id, 'version': vt.template_version(),
                     'name': name, 'assetId': char_id, 'url': url, 'provider': engine_provider, 'model': model_label,
                     'size': list(size_pair), 'aspect': '2:3' if asset_role == 'character_master' else '16:9',
                     'lightSpec': lspec or {}, 'seed': None, 'approved': False, 'status': 'pending_human_review',
                     'parentAssetId': None, 'createdAt': now()}
            if extra:
                entry.update(extra)
            asset_ledger.append(entry)

        # 1) 先生成背景并锁定每张背景的 LightSpec（角色随后继承同一光位）。
        if engine_on:
            log_step(db_path,job_id,'image_assets',f'模板 {template_id}：先生成 {scene_quota} 张 16:9 无人场景背景（先定光位）',72)
        for i, loc in enumerate(locations[:12]):
            name = loc.get('name') or f'场景{i+1}'
            url = ''
            if engine_on and i < scene_quota:
                p = prompt_overrides.get(f'scene:{i}') or scene_art_prompts.get(name) or ''
                try:
                    url = image_generate(p, name, kind='scene', transparent=False,
                                         negative=scene_negative.get(name, ''), template_id=template_id)
                    if url:
                        _ledger('background_plate', name, url, (scene_w, scene_h), bundle['bg_light_specs'].get(name))
                except Exception as image_error:
                    image_warnings.append(f'场景「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=72+int(8*(i+1)/max(1,scene_quota)),message=f'背景版生成（先定光位，{i+1}/{scene_quota}）')
            file_name = url.rsplit('/', 1)[-1] if url else ''
            file_path = 'uploads/ai_assets/' + file_name if file_name else ''
            desc = (bundle['bg_facts'].get(name) or {}).get('scene_zh') or loc.get('description', '')
            scene_records.append((work_id, name, '背景场景', str(desc)[:500], file_name, file_path, url, 0, 'image/png' if url else '', now()))
        if engine_on and scene_quota < scene_total:
            log_step(db_path,job_id,'image_assets',f'背景按 IMAGE_ASSET_LIMIT={quota} 先出前 {scene_quota} 个；剧情用到但缺图的会在自检阶段补齐',80)

        # 2) 再生成角色半身母版（继承主场景光位；2:3 头到胯、人物占高 95%）。
        if engine_on:
            log_step(db_path,job_id,'image_assets',f'正在生成 {char_quota} 张角色半身母版（继承背景光位，无腿脚，头顶至胯部）',80)
            for i in range(char_quota):
                record = char_records[i]
                name = record['name']
                p = prompt_overrides.get('char:' + record['id']) or character_art_prompts.get(name) or ''
                try:
                    record['portrait'] = image_generate(p, name, kind='character', transparent=(engine_provider != 'local_comfyui'),
                                                        negative=character_negative.get(name, ''), template_id=template_id)
                    if record['portrait']:
                        _ledger('character_master', name, record['portrait'], (char_w, char_h), bundle['char_light_specs'].get(name), char_id=record['id'])
                    cutout_note = engine_cutout_note()
                    if cutout_note:
                        image_warnings.append(f'角色「{name}」：{cutout_note}')
                except Exception as image_error:
                    image_warnings.append(f'角色「{name}」：{str(image_error)[:200]}')
                update_job(db_path,job_id,stage='image_assets',progress=80+int(10*(i+1)/max(1,char_quota)),message=f'角色半身母版生成（{i+1}/{char_quota}）')
            if char_quota < char_total:
                log_step(db_path,job_id,'image_assets',f'角色按 IMAGE_ASSET_LIMIT={quota} 先出前 {char_quota} 位；剧情用到但缺图的会在自检阶段补齐',90)
        else:
            log_step(db_path,job_id,'image_assets','未启用图片引擎（IMAGE_PROVIDER=none），已跳过绘图；模板化剧情、人物资料与完整中英文提示词已保留',90)

        # 3) 最后按模板频率生成少量 16:9 关键 CG（唯一允许 1–3 人同框的资产）。
        cg_plans = bundle['cg_plans']
        for ci, cg in enumerate(cg_plans):
            url = ''
            if engine_on:
                p = prompt_overrides.get(cg['key']) or cg['prompt']
                try:
                    url = image_generate(p, cg['name'], kind='cg', transparent=False, negative=cg['negative'], template_id=template_id)
                    if url:
                        _ledger('cg', cg['name'], url, (scene_w, scene_h), cg.get('light_spec'), extra={'derivedFrom': 'full_illustration'})
                except Exception as image_error:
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
            'styleTemplate': {
                'id': template_id, 'version': vt.template_version(), 'locked': True,
                'nameZh': t_conf.get('name_zh', ''), 'nameEn': t_conf.get('name_en', ''),
                'selectionReason': template_reason, 'styleBlockZh': t_style,
                'palette': (t_conf.get('style') or {}).get('palette') or {},
                'lighting': (t_conf.get('style') or {}).get('lighting') or {},
                'stageRule': (vt.get_pack().get('shared') or {}).get('stage') or {},
            },
            'assetLedger': asset_ledger,
            'adaptationReport': {'method': 'template_lock -> dramatic_beats -> goal_obstacle_turn_scenes -> playable_beats -> template_QA',
                                 'template_id': template_id, 'chapters': adaptation_reports},
            'generation': {'job_id': job_id, 'source_filename': work['source_filename'],
                           'adaptation': options.get('adaptation', 'faithful'), 'created_at': now(),
                           'template_id': template_id, 'art_style': style},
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
            'dialogueTasks': dialogue_tasks,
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
        with sqlite3.connect(db_path) as c:
            bg_db_ids, cg_db_ids = {}, {}
            for row in scene_records:
                cur = c.execute('''INSERT INTO scenes(work_id,name,category,description,file_name,file_path,preview_url,size,mime_type,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''', row)
                if row[2] == '关键CG':
                    cg_db_ids[row[1]] = str(cur.lastrowid)
                else:
                    bg_db_ids[row[1]] = str(cur.lastrowid)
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
                for scene in chapter.get('scenePlan', []):
                    sid = scene.get('scene_id', '')
                    indices = [i for i, n in enumerate(node_list) if n.get('scene_id') == sid]
                    if not indices:
                        scene_name = scene.get('location', '')
                        indices = [i for i, n in enumerate(node_list) if n.get('scene_name') == scene_name]
                    if not indices:
                        continue
                    first, last = min(indices), max(indices)
                    asset_id = match_scene_id(scene.get('location', ''), scene_map)
                    if asset_id:
                        chapter['backgroundTracks'].append({'id': 'track_' + uuid.uuid4().hex[:10], 'assetId': str(asset_id), 'startIndex': first, 'duration': last - first + 1})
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
                    'expressionId': n.get('expression') or 'neutral',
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
            media_audit['lanes_assigned'] = lanes_fixed
            media_audit['single_focus_enforced'] = True
            story['mediaAudit'] = media_audit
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
        result={'template_id':template_id,'template_name':t_conf.get('name_zh',''),'cg_generated':len(cg_generated_meta),'asset_ledger_count':len(asset_ledger),'characters':len(char_records),'scenes':len(scene_records),'chapters':len(game_chapters),'nodes':sum(len(x['nodes']) for x in game_chapters),'images_enabled':engine_on,'image_provider':engine_provider,'image_status':image_status,'images_generated':len(produced_images)+repaired_images,'media_audit':media_audit,'image_warnings':image_warnings,'art_prompts_generated':True,'qa_issues':len(qa.get('issues',[])),'integrity_status':integrity_report['status'],'integrity_errors':integrity_report['summary']['errors'],'integrity_warnings':integrity_report['summary']['warnings']}
        final_message=f'已按锁定视觉模板 {template_id}（{t_conf.get("name_zh","")}）完成制作：单人焦点立绘、统一画风色板与节拍剧本已写入，可进入故事编辑器试玩。'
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
        update_job(db_path,job_id,status='completed',stage='completed',progress=100,message=final_message,result_json=json.dumps(result,ensure_ascii=False),finished_at=now())
    except Exception as exc:
        import traceback
        traceback.print_exc()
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
