"""StoryForge five-agent novel-to-visual-novel pipeline.
All provider keys are read from environment variables; never sent to the browser.
"""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
TEXT_AGENT_ROLES = {'story', 'writer', 'director', 'art', 'dialogue', 'engineer'}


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
    # Split oversized chapters into manageable segments while retaining chapter grouping.
    result=[]
    for ch in chapters:
        body=ch['text']
        if len(body)<=18000: result.append(ch); continue
        parts=[body[i:i+16000] for i in range(0,len(body),16000)]
        for i,p in enumerate(parts,1): result.append({'title':ch['title'] if len(parts)==1 else f"{ch['title']}（片段{i}）",'text':p,'source_title':ch['title']})
    return result[:40]


def image_generate(prompt: str, name: str, transparent: bool = False) -> str:
    key=os.getenv('ARK_API_KEY')
    if not key: return ''
    try:
        from openai import OpenAI
        client=OpenAI(api_key=key,base_url=os.getenv('ARK_BASE_URL','https://ark.cn-beijing.volces.com/api/v3'),timeout=300,max_retries=1)
        model=os.getenv('SEEDREAM_MODEL','doubao-seedream-5-5-261028')
        res=client.images.generate(model=model,prompt=prompt,size='2K',output_format='png',response_format='url',extra_body={'watermark':False,'background':'transparent' if transparent else 'opaque'})
        url=res.data[0].url
        req=urllib.request.Request(url,headers={'User-Agent':'StoryForge/1.0'})
        data=urllib.request.urlopen(req,timeout=90).read()
        filename=f'{uuid.uuid4().hex}.png'; (ASSET_DIR/filename).write_bytes(data)
        return '/uploads/ai_assets/'+filename
    except Exception as e:
        raise RuntimeError(f'Seedream 图片生成失败：{str(e)[:180]}')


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
输出严格 JSON：{{"title":"{ch['title']}","nodes":[{{"id":"n1","type":"scene|narration|dialogue|choice|ending","title":"短标题","speaker":"角色名或空","text":"屏幕上实际呈现的短文本","scene_name":"地点名","source_quote":"支持该节点的原文短引（最多50字）","source_type":"novel|adaptation|ai_interaction","scene_id":"S1","beat_id":"E1","function":"establish|action|dialogue|reveal|choice|transition|cliffhanger","direction":{{"position":"left|center|right","expression":"neutral|happy|sad|angry|surprised|worried","action":"短动作","background":"地点","transition":"fade|cut|none","music_mood":"","sfx":""}},"choices":[{{"id":"c1","text":"玩家选择","targetId":"目标节点ID"}}]}}]}}。
必须遵守：
A. 旁白：每个旁白节点原则上不超过45个汉字；一个场景最多2条旁白。只交代无法由画面/对白表达的必要信息。禁止复制大段环境、服装、地理、组织背景介绍；详细设定留在世界观/人物资料里。
B. 画面优先：动作、表情、视线、道具、空间关系写进 direction，不要用旁白讲述画面已经能看见的内容。scene 节点用于场景切换/建立画面，text 可以为空或一句极短提示。
C. 对白：保留推动冲突、揭示人物关系、制造悬念的关键原著对白。不要把叙述句伪造成角色说过的话。允许对原著对白做轻微口语整理，但不能改变语义；改写对白 source_type=adaptation。
D. 内心独白：只在原文明确存在主角心理活动时使用，短句化；不得把整段世界观说明伪装成内心独白。
E. 节奏：每个节点只承载一个动作、一个信息点或一句发言。长演讲可以按语义拆成多个 dialogue 节点，但不要机械切句。通常每场 3-8 个节点，按戏剧需要决定；不要为了达到节点数填充内容。
F. 互动：没有真正可供玩家决定的时刻就不要硬塞 choice。忠于原著模式下，选项只能改变观察重点/态度/短暂反馈，不得改变关键事件。每个选项必须有独立的后续反馈节点（至少一个不同节点），不能所有选项直接指向同一个完全相同的后续台词；允许反馈后再汇合。所有 targetId 必须存在。选择节点 text 写简短问题，不要把大段旁白放在 choice 节点里。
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
            prompt='为这些视觉小说节点补充演出设计。只能使用固定位置 left/center/right，动作使用简短中文；不要改变剧情事实。输出 JSON：{"nodes":[{"id":"原节点id","position":"left|center|right","expression":"neutral|happy|sad|angry|surprised|worried","action":"","background":"","transition":"fade|cut|none","music_mood":"","sfx":"","text":"如需轻微口语润色的完整台词；无修改则原样"}]}\n'+json.dumps(compact,ensure_ascii=False)
            staging=parse_json(call_llm('director','你是视觉小说导演，输出严格 JSON。',prompt,0.2))
            stage_map={x.get('id'):x for x in staging.get('nodes',[])}
            for node in chapter['nodes']:
                s=stage_map.get(node['id'],{})
                node['direction']={k:s.get(k,(node.get('direction') or {}).get(k,'')) for k in ('position','expression','action','background','transition','music_mood','sfx')}
                if node['type']=='dialogue' and s.get('text'): node['text']=s['text']

        # Agent 4A: create art briefs with DeepSeek regardless of image-provider setup.
        # Missing ARK credentials must never block text/story generation.
        log_step(db_path,job_id,'agent4','Agent 4 正在整理角色外观与场景美术提示词',64)
        style=options.get('art_style','日系二次元视觉小说插画，精致线稿，统一色彩体系')
        char_records=[]
        image_warnings=[]
        character_art_prompts={}
        scene_art_prompts={}
        art_brief={
            'style':style,
            'characters':[{'name':c.get('name',''),'role':c.get('role',''),'appearance':c.get('appearance',''),'personality':c.get('personality',''),'background':c.get('background','')} for c in characters[:12]],
            'locations':[{'name':loc.get('name',''),'description':loc.get('description',''),'visual_features':loc.get('visual_features',''),'time_or_weather':loc.get('time_or_weather','')} for loc in locations[:12]],
        }
        art_result=parse_json(call_llm('art','你是视觉小说美术总监。为角色立绘和场景背景编写可直接用于图像生成模型的中文提示词。统一整部作品的画风；角色外貌必须忠于人物资料，不得擅自改变身份特征。只输出 JSON。',
            '根据以下资料输出 JSON：{"characters":[{"name":"原角色名","prompt":"完整角色全身立绘提示词，强调单人、透明背景、全身不裁切、无文字水印"}],"locations":[{"name":"原地点名","prompt":"完整横向16:9背景提示词，强调无人、无文字水印、适合角色立绘叠加"}]}。每个输入角色和地点都必须对应输出，名称保持完全一致。\n'+json.dumps(art_brief,ensure_ascii=False),0.25))
        character_art_prompts={x.get('name'):x.get('prompt','') for x in art_result.get('characters',[]) if x.get('name')}
        scene_art_prompts={x.get('name'):x.get('prompt','') for x in art_result.get('locations',[]) if x.get('name')}
        for i,c in enumerate(characters[:12]):
            name=c.get('name') or f'角色{i+1}'
            char_records.append({'id':'character_'+uuid.uuid4().hex[:12],'name':name,'role':c.get('role',''),'age':c.get('age',''),'pronouns':c.get('pronouns',''),'bio':'；'.join(x for x in [c.get('appearance',''),c.get('personality',''),c.get('background',''),c.get('goals',''),c.get('secrets','')] if x),'relations':json.dumps(c.get('relations',[]),ensure_ascii=False),'voice':c.get('voice',''),'sampleLines':'\n'.join(c.get('sample_lines',[])[:5]),'portrait':'','artPrompt':character_art_prompts.get(name,''),'expressions':[],'evidence':c.get('evidence',[]),'dialogueStyle':{'bubble':'soft','decoration':'minimal','nameColor':'#2563eb'}})
            update_job(db_path,job_id,stage='agent4',progress=64+int(18*(i+1)/max(1,min(len(characters),12))),message=f'Agent 4 正在制作人物资产（{i+1}/{min(len(characters),12)}）')
        scene_records=[]
        if os.getenv('ARK_API_KEY'):
            log_step(db_path,job_id,'image_assets','正在尝试生成角色立绘与场景图片（失败不会中断文字流程）',72)
            for i,(c,record) in enumerate(zip(characters[:12],char_records)):
                name=record['name']
                p=character_art_prompts.get(name) or f'高质量视觉小说角色全身立绘，单人，透明背景，角色居中，完整身体不裁切。统一画风：{style}。角色：{name}。身份：{c.get("role","")}。外貌：{c.get("appearance","")}。性格气质：{c.get("personality","")}。服装符合其背景。无文字，无水印。'
                try:
                    record['portrait']=image_generate(p,name,transparent=True)
                except Exception as image_error:
                    image_warnings.append(f'角色「{name}」：{str(image_error)[:120]}')
                update_job(db_path,job_id,stage='image_assets',progress=72+int(8*(i+1)/max(1,min(len(characters),12))),message=f'可选图片生成：角色立绘（{i+1}/{min(len(characters),12)}）')
        else:
            log_step(db_path,job_id,'image_assets','未配置 ARK_API_KEY，已跳过图片生成；人物资料和美术提示词继续保留',82)
        for i,loc in enumerate(locations[:12]):
            name=loc.get('name') or f'场景{i+1}'; url=''
            if os.getenv('ARK_API_KEY'):
                p=scene_art_prompts.get(name) or f'视觉小说背景场景插画，横向 16:9，无人物，无文字，无水印。画风：{style}。地点：{name}。环境描述：{loc.get("description","")}。视觉特征：{loc.get("visual_features","")}。时间天气：{loc.get("time_or_weather","")}。构图适合角色立绘叠加，背景层次清晰。'
                try:
                    url=image_generate(p,name)
                except Exception as image_error:
                    image_warnings.append(f'场景「{name}」：{str(image_error)[:120]}')
            file_name=url.rsplit('/',1)[-1] if url else ''
            file_path='uploads/ai_assets/'+file_name if file_name else ''
            scene_records.append((work_id,name,'背景场景',loc.get('description',''),file_name,file_path,url,0,'image/png' if url else '',now()))
            update_job(db_path,job_id,stage='image_assets',progress=80+int(10*(i+1)/max(1,min(len(locations),12))),message=f'可选图片生成：场景背景（{i+1}/{min(len(locations),12)}）')

        # Agent 5: DeepSeek QA review + deterministic engine assembly.
        log_step(db_path,job_id,'agent5','Agent 5 正在组装游戏并执行结构检查',92)
        qa_input=[{'title':ch['title'],'nodes':[{'id':n['id'],'type':n['type'],'text':n.get('text',''),'choices':n.get('choices',[]),'source_type':n.get('source_type','novel')} for n in ch['nodes']]} for ch in game_chapters]
        qa=parse_json(call_llm('engineer','你是视觉小说 QA。只检查结构和原著忠实度风险，不要重写故事。输出严格 JSON。','检查以下剧情结构，输出 {"issues":[{"severity":"warning|error","chapter":"","node_id":"","message":""}],"summary":""}。重点检查空节点、旁白冗长/照搬原文、对白不足、场景切分不合理、选项没有差异反馈、明显因果断裂、互动新增内容未标注。\n'+json.dumps(qa_input,ensure_ascii=False)[:50000],0.1))
        for chapter in game_chapters:
            ids={n['id'] for n in chapter['nodes']}
            for node in chapter['nodes']:
                if node['type']=='choice':
                    for choice in node.get('choices',[]):
                        if choice.get('targetId') and choice['targetId'] not in ids: choice['targetId']=''
        story={'version':3,'chapters':game_chapters,'characters':char_records,'worldBible':bible,'qaReport':qa,'adaptationReport':{'method':'plot_outline -> scene_plan -> screenplay -> QA','chapters':adaptation_reports},'generation':{'job_id':job_id,'source_filename':work['source_filename'],'adaptation':options.get('adaptation','faithful'),'created_at':now(),'art_style':style},'artPrompts':{'characters':[{'name':name,'prompt':prompt} for name,prompt in character_art_prompts.items()],'locations':[{'name':name,'prompt':prompt} for name,prompt in scene_art_prompts.items()]}}
        with sqlite3.connect(db_path) as c:
            for row in scene_records: c.execute('''INSERT INTO scenes(work_id,name,category,description,file_name,file_path,preview_url,size,mime_type,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',row)
            scene_map={r[0]:r[1] for r in c.execute('SELECT name,id FROM scenes WHERE work_id=?',(work_id,)).fetchall()}
            character_map={c['name']:c['id'] for c in char_records}
            for chapter in game_chapters:
                for node in chapter['nodes']:
                    scene_name=node.get('scene_name') or (node.get('direction') or {}).get('background') or ''
                    if scene_name in scene_map: node['sceneId']=str(scene_map[scene_name])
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
                    asset_id=scene_map.get(scene.get('location',''))
                    if asset_id:
                        chapter['backgroundTracks'].append({'id':'track_'+uuid.uuid4().hex[:10],'assetId':str(asset_id),'startIndex':first,'duration':last-first+1})
                    for person in scene.get('cast',[]):
                        cid=character_map.get(person)
                        if cid:
                            chapter['characterTracks'].append({'id':'track_'+uuid.uuid4().hex[:10],'assetId':cid,'startIndex':first,'duration':last-first+1})
            c.execute('''INSERT INTO work_stories(work_id,story_json,updated_at) VALUES(?,?,?) ON CONFLICT(work_id) DO UPDATE SET story_json=excluded.story_json,updated_at=excluded.updated_at''',(work_id,json.dumps(story,ensure_ascii=False),now()))
            for character in char_records:
                c.execute('''INSERT INTO work_characters(id,work_id,name,character_json,portrait_url,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET character_json=excluded.character_json,portrait_url=excluded.portrait_url,updated_at=excluded.updated_at''',(character['id'],work_id,character['name'],json.dumps(character,ensure_ascii=False),character.get('portrait',''),now()))
            c.commit()
        result={'characters':len(char_records),'scenes':len(scene_records),'chapters':len(game_chapters),'nodes':sum(len(x['nodes']) for x in game_chapters),'images_enabled':bool(os.getenv('ARK_API_KEY')) and not image_warnings,'image_status':'generated' if os.getenv('ARK_API_KEY') and not image_warnings else ('partial' if os.getenv('ARK_API_KEY') else 'skipped'),'image_warnings':image_warnings,'art_prompts_generated':True,'qa_issues':len(qa.get('issues',[]))}
        final_message='互动小说文字内容已生成，可以进入故事编辑器继续调整。'
        if not os.getenv('ARK_API_KEY'):
            final_message='文字流程已完成；未配置 ARK_API_KEY，图片生成已跳过。人物资料和美术提示词已保存。'
        elif image_warnings:
            final_message='文字流程已完成；部分图片生成失败，已跳过失败图片，不影响剧情和人物资料。'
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
