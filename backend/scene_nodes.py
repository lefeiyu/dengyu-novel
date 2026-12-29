"""Publish only numeric presentation data and reachable ancestors, never editor properties."""
from math import isfinite

KINDS = ('nodes', 'imageTracks', 'characterTracks', 'backgroundTracks',
         'bgmTracks', 'sfxTracks', 'cgTracks', 'effectTracks')


def publish_nodes(raw, chapters):
    nodes = {n['nodeId']: n for n in raw.get('sceneNodes', [])}
    result = {}
    for chapter in chapters:
        for key in KINDS:
            for clip in chapter.get(key, []):
                ref = clip.get('sceneNodeId')
                path = set()
                while ref:
                    if ref in path:
                        raise ValueError('循环绑定')
                    if ref in result:
                        break
                    path.add(ref)
                    node = nodes[ref]
                    transform = {}
                    for field in ('x', 'y', 'angle', 'scaleX', 'scaleY', 'shear', 'flipX', 'flipY'):
                        value = node['transform'][field]
                        if not isinstance(value, (int, float)) or not isfinite(value):
                            raise ValueError('无效变换')
                        transform[field] = value
                    props = {k: float(node['properties'][k]) for k in ('baseWidth', 'baseHeight')
                             if k in node.get('properties', {})}
                    result[ref] = dict(nodeId=ref, parentId=node.get('parentId'),
                                       scope=node['scope'], scopeId=node['scopeId'],
                                       sceneChapter=node.get('sceneChapter'), type=node['type'],
                                       visible=bool(node['visible']), opacity=float(node['opacity']),
                                       zIndex=int(node['zIndex']), transform=transform, properties=props)
                    ref = node.get('parentId')
    return list(result.values())


def validate_graph(story):
    """Reject invalid graph writes without requiring a graph on legacy drafts."""
    if 'sceneNodes' not in story:
        return
    items = story['sceneNodes']
    if not isinstance(items, list):
        raise ValueError
    nodes = {n['nodeId']: n for n in items}
    if len(nodes) != len(items):
        raise ValueError
    chapters = {c['id']: c for c in story['chapters']}
    if len(chapters) != len(story['chapters']):
        raise ValueError
    scenes = {cid: {t['id'] for t in c.get('nodes', [])} for cid, c in chapters.items()}

    def owner(n):
        return n.get('sceneChapter') if n['scope'] == 'Scene' else n['scopeId']

    checked = set()
    for node_id, n in nodes.items():
        if not isinstance(node_id, str) or not node_id:
            raise ValueError
        scope = n['scope']
        if scope not in ('Global', 'Chapter', 'Scene'):
            raise ValueError
        if scope == 'Global' and n['scopeId'] != story['sceneId']:
            raise ValueError
        if scope == 'Chapter' and owner(n) not in chapters:
            raise ValueError
        if scope == 'Scene' and n['scopeId'] not in scenes[owner(n)]:
            raise ValueError
        m = n['transform']
        if not all(isinstance(m[k], (int, float)) and isfinite(m[k])
                   for k in ('x', 'y', 'angle', 'scaleX', 'scaleY', 'shear')):
            raise ValueError
        if m['scaleX'] <= 0 or m['scaleY'] <= 0 or m['scaleX'] * m['scaleY'] < 1e-9:
            raise ValueError
        parent = n.get('parentId')
        if parent is not None:
            p = nodes[parent]
            if p['scope'] != 'Global':
                if scope == 'Global' or owner(p) != owner(n):
                    raise ValueError
                if p['scope'] == 'Scene' and (scope != 'Scene' or p['scopeId'] != n['scopeId']):
                    raise ValueError
        path = set()
        while node_id is not None and node_id not in checked:
            if node_id in path:
                raise ValueError
            path.add(node_id)
            node_id = nodes[node_id].get('parentId')
        checked.update(path)
    for cid, chapter in chapters.items():
        for key in KINDS:
            for clip in chapter.get(key) or []:
                if 'sceneNodeId' in clip:
                    node = nodes[clip['sceneNodeId']]
                    if node['scope'] != 'Global' and owner(node) != cid:
                        raise ValueError
