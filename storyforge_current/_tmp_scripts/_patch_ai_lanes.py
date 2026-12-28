import pathlib

p = pathlib.Path('ai_pipeline.py')
s = p.read_text(encoding='utf-8')

helper = '''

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

'''

anchor = "\ndef audit_and_repair_media("
assert s.count(anchor) == 1
s = s.replace(anchor, helper + "\ndef audit_and_repair_media(")

old = "            story['mediaAudit']=media_audit"
new = ("            lanes_fixed=assign_lanes(game_chapters)\n"
       "            media_audit['lanes_assigned']=lanes_fixed\n"
       "            story['mediaAudit']=media_audit")
assert s.count(old) == 1
s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('ai_pipeline lanes ok')
