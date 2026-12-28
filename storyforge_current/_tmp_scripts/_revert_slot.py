import json, urllib.request, pathlib

BASE = 'http://127.0.0.1:8000'

def get():
    with urllib.request.urlopen(BASE + '/api/works/12/story', timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))

story = get()['story']
removed = 0
for ch in story.get('chapters') or []:
    for t in ch.get('characterTracks') or []:
        if 'slot' in t:
            t.pop('slot', None)
            removed += 1
print('removed slots', removed)

data = json.dumps({'story': story}, ensure_ascii=False).encode('utf-8')
req = urllib.request.Request(BASE + '/api/works/12/story', data=data, method='PUT',
                             headers={'Content-Type': 'application/json'})
print('PUT', urllib.request.urlopen(req, timeout=30).status)

# 文档补充站位说明
readme = pathlib.Path('README.md')
s = readme.read_text(encoding='utf-8')
old = "| 人物节点 | 立绘站在中间，说话者带高光 |"
if old in s:
    s = s.replace(old, "| 人物节点 | 按**站位**落位（左 / 中左 / 中 / 中右 / 右），说话者高亮、其余压暗；一格里最多自动上镜 3 人，多出来折叠成「另有 N 人未上镜」 |")
    readme.write_text(s, encoding='utf-8')
    print('readme slot row updated')

old2 = "| 新建节点 | 点轨道左侧的 ＋"
add = ("| 改人物站位 | 点人物节点上的「自动 / 左 / 中左 / 中 / 中右 / 右」小徽标即可轮换；添加人物节点时弹窗里也能直接选站位 |\n"
       "| 新建节点 | 点轨道左侧的 ＋")
if old2 in s:
    s = s.replace(old2, add, 1)
    readme.write_text(s, encoding='utf-8')
    print('readme slot action added')

mg = pathlib.Path('MIGRATION_GUIDE.md')
t = mg.read_text(encoding='utf-8')
if 'slot' not in t:
    t = t.rstrip() + """
- 人物片段新增可选字段 `slot`（left / midleft / center / midright / right）：缺省时按同幕登场人数自动分左/中/右（1 人正中、2 人左右、3 人左中右），超过 3 人折叠提示；试玩与预览共用 `window.__sfPlaceChars()` 同一套排版算法。
"""
    mg.write_text(t, encoding='utf-8')
    print('migration slot note added')
