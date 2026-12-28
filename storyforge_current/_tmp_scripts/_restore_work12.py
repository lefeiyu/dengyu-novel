import json, urllib.request, pathlib, copy

BASE = 'http://127.0.0.1:8000'
WID = '12'

def get():
    with urllib.request.urlopen(BASE + '/api/works/%s/story' % WID, timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))

def put(story):
    data = json.dumps({'story': story}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(BASE + '/api/works/%s/story' % WID, data=data, method='PUT',
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status

body = get()
story = body['story']
pathlib.Path('_backup_story/work12_story_pre_generic.json').write_text(
    json.dumps(story, ensure_ascii=False, indent=1), encoding='utf-8')

chg = story['chapters'][0]
nodes = chg['nodes']
idx = None
for i, n in enumerate(nodes):
    if '爱德温在格里芬那边' in (n.get('text') or ''):
        idx = i
        break
print('found moved node at', idx)
if idx is not None and idx != 14:
    n = nodes.pop(idx)
    nodes.insert(14, n)
    print('restored to index 14')

restored = 0
for t in chg.get('characterTracks') or []:
    if t.get('lane') == 3:
        t['lane'] = 2
        restored += 1
print('lanes restored', restored)

print('PUT', put(story))
