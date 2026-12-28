import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

# 1) 节点保存：支持"插到指定幕"并记录所属轨道
old = "else ch.nodes.push(node);"
new = ("else{if(Number.isInteger(window.__tsInsertAt)){const at=Math.max(0,Math.min(ch.nodes.length,window.__tsInsertAt));"
       "if(window.__tsInsertLane!==undefined&&window.__tsInsertLane!==null)node.lane=Number(window.__tsInsertLane);"
       "ch.nodes.splice(at,0,node);window.__tsInsertAt=null;window.__tsInsertLane=null;}else ch.nodes.push(node);}")
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new)

# 2) 背景/人物片段：记住拖到哪条轨道
old = "const item={id:makeId('track'),assetId,startIndex,duration};"
new = ("const item={id:makeId('track'),assetId,startIndex,duration};"
       "if(window.__tsWantLane!==undefined&&window.__tsWantLane!==null)item.lane=Number(window.__tsWantLane);window.__tsWantLane=null;")
assert s.count(old) == 1
s = s.replace(old, new)

# 3) 音乐/音效片段：同上
old = "(audioTrackType==='bgm'?ch.bgmTracks:ch.sfxTracks).push(item);"
new = ("if(window.__tsWantLane!==undefined&&window.__tsWantLane!==null)item.lane=Number(window.__tsWantLane);window.__tsWantLane=null;"
       "(audioTrackType==='bgm'?ch.bgmTracks:ch.sfxTracks).push(item);")
assert s.count(old) == 1
s = s.replace(old, new)

# 4) 用通用轨道版替换第二段 script
i1 = s.find('<script>')
i2 = s.find('<script>', i1 + 1)
e2 = s.find('</script>', i2)
mod = pathlib.Path('_ts_studio2.js').read_text(encoding='utf-8')
s = s[:i2 + len('<script>')] + mod + s[e2:]

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('generic tracks patched; html len', len(s))
