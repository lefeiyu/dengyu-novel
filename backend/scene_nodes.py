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
