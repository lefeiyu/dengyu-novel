import json, sqlite3, pathlib, shutil
from ai_pipeline import match_scene_id, _fill_track_gaps

db = pathlib.Path('storyforge.db')
backup_dir = pathlib.Path('_backup_story')
backup_dir.mkdir(exist_ok=True)
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row

works = [r['work_id'] for r in con.execute("SELECT DISTINCT work_id FROM work_stories").fetchall()]
for wid in works:
    row = con.execute("SELECT story_json FROM work_stories WHERE work_id=?", (wid,)).fetchone()
    if not row:
        continue
    story = json.loads(row['story_json'])
    if not story.get('chapters'):
        continue
    (backup_dir / f'work{wid}_story.json').write_text(json.dumps(story, ensure_ascii=False), encoding='utf-8')

    scene_map = {r['name']: r['id'] for r in con.execute("SELECT id,name FROM scenes WHERE work_id=?", (wid,)).fetchall()}
    character_map = {r['name']: r['id'] for r in con.execute("SELECT id,name FROM work_characters WHERE work_id=?", (wid,)).fetchall()}
    scene_urls = {str(r['id']): (r['preview_url'] or '') for r in con.execute("SELECT id,name,preview_url FROM scenes WHERE work_id=?", (wid,)).fetchall()}

    total_nodes = empty_scene = with_bg = no_image = 0
    for ch in story['chapters']:
        nodes = ch.get('nodes') or []
        for node in nodes:
            name = node.get('scene_name') or (node.get('direction') or {}).get('background') or ''
            matched = match_scene_id(name, scene_map)
            node['sceneId'] = str(matched) if matched else ''
        ch['backgroundTracks'] = []
        ch['characterTracks'] = []
        for scene in ch.get('scenePlan') or []:
            sid = scene.get('scene_id', '')
            idxs = [i for i, n in enumerate(nodes) if n.get('scene_id') == sid]
            if not idxs:
                loc = scene.get('location', '')
                idxs = [i for i, n in enumerate(nodes) if match_scene_id(n.get('scene_name') or '', {loc: 'x'}) == 'x'] if loc else []
            if not idxs:
                continue
            first, last = min(idxs), max(idxs)
            aid = match_scene_id(scene.get('location', ''), scene_map)
            if aid:
                ch['backgroundTracks'].append({'id': 'track_%s' % ('r' + str(len(ch['backgroundTracks']))), 'assetId': str(aid), 'startIndex': first, 'duration': last - first + 1})
            for person in scene.get('cast') or []:
                cid = character_map.get(person)
                if cid:
                    ch['characterTracks'].append({'id': 'track_c%d' % len(ch['characterTracks']), 'assetId': str(cid), 'startIndex': first, 'duration': last - first + 1})
        _fill_track_gaps(ch, character_map, {str(v): k for k, v in scene_map.items()})

        for i, node in enumerate(nodes):
            total_nodes += 1
            if not node.get('sceneId'):
                empty_scene += 1
            covered = [t for t in ch['backgroundTracks'] if i >= int(t.get('startIndex') or 0) and i < int(t.get('startIndex') or 0) + max(1, int(t.get('duration') or 1))]
            urls = [scene_urls.get(str(t.get('assetId')), '') for t in covered] + [scene_urls.get(str(node.get('sceneId')), '')]
            if any(u for u in urls):
                with_bg += 1
            else:
                no_image += 1
    con.execute("UPDATE work_stories SET story_json=? WHERE work_id=?", (json.dumps(story, ensure_ascii=False), wid))
    con.commit()
    print(f'work {wid}: nodes={total_nodes} sceneId空={empty_scene} 有背景图={with_bg} 无图(占位)={no_image} scene素材={len(scene_map)}')
con.close()
print('backup at', backup_dir.resolve())
