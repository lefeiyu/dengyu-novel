import json, sqlite3, sys, pathlib
import ai_pipeline as ap
import image_engine

work_id = int(sys.argv[1]) if len(sys.argv) > 1 else 12
db = pathlib.Path('storyforge.db')
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row
story_row = con.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work_id,)).fetchone()
story = json.loads(story_row['story_json'])
prompts_bg = {x['name']: x.get('prompt', '') for x in (story.get('artPrompts') or {}).get('locations', [])}
prompts_ch = {x['name']: x.get('prompt', '') for x in (story.get('artPrompts') or {}).get('characters', [])}
neg_bg, neg_ch = {}, {}
for item in story.get('artReview') or []:
    if item.get('kind') == 'scene' or item.get('category') == '场景背景':
        neg_bg[item['name']] = item.get('negative', '')
    else:
        neg_ch[item['name']] = item.get('negative', '')

print('BG prompts:', list(prompts_bg.keys()))
print('CH prompts:', list(prompts_ch.keys())[:12])

if not image_engine.image_enabled():
    print('engine disabled, abort')
    sys.exit(1)
print('comfy online:', image_engine.describe().get('online'))

scenes = con.execute("SELECT id,name,description,file_name FROM scenes WHERE work_id=?", (work_id,)).fetchall()
done = fail = 0
for sc in scenes:
    if sc['file_name']:
        continue
    prompt = prompts_bg.get(sc['name']) or 'anime visual novel background, %s, no humans, detailed environment, no text' % sc['name']
    try:
        url = ap.image_generate(prompt, sc['name'], kind='scene', negative=neg_bg.get(sc['name'], ''))
    except Exception as exc:
        fail += 1
        print('SCENE FAIL', sc['name'], str(exc)[:160], flush=True)
        continue
    fname = url.rsplit('/', 1)[-1]
    fpath = 'uploads/ai_assets/' + fname
    size = (pathlib.Path(fpath)).stat().st_size if pathlib.Path(fpath).exists() else 0
    con.execute("UPDATE scenes SET file_name=?, file_path=?, preview_url=?, size=?, mime_type=? WHERE id=?",
                (fname, fpath, url, size, 'image/png', sc['id']))
    con.commit()
    done += 1
    print('SCENE OK', sc['name'], url, flush=True)

chars = con.execute("SELECT id,name,portrait_url FROM work_characters WHERE work_id=?", (work_id,)).fetchall()
for ch in chars:
    if ch['portrait_url']:
        continue
    prompt = prompts_ch.get(ch['name']) or 'anime character, full body, standing, %s, plain white background' % ch['name']
    try:
        url = ap.image_generate(prompt, ch['name'], kind='character', negative=neg_ch.get(ch['name'], ''))
    except Exception as exc:
        fail += 1
        print('CHAR FAIL', ch['name'], str(exc)[:160], flush=True)
        continue
    con.execute("UPDATE work_characters SET portrait_url=? WHERE id=?", (url, ch['id']))
    con.commit()
    for c in story.get('characters') or []:
        if str(c.get('id')) == str(ch['id']):
            c['portrait'] = url
    done += 1
    print('CHAR OK', ch['name'], url, flush=True)

con.execute("UPDATE work_stories SET story_json=? WHERE work_id=?", (json.dumps(story, ensure_ascii=False), work_id))
con.commit()
con.close()
print('done', done, 'failed', fail)
