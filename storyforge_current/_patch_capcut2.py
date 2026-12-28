import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

old_m = "if(slotPick)item.slot=slotPick;(mediaTrackType==='background'?ch.backgroundTracks:ch.characterTracks).push(item);"
new_m = ("if(slotPick)item.slot=slotPick;"
         "if(window.__tsPushDown)try{window.__tsPushDown(item.lane==null?0:Number(item.lane),startIndex,duration);}catch(e){}"
         "(mediaTrackType==='background'?ch.backgroundTracks:ch.characterTracks).push(item);")
assert s.count(old_m) == 1
s = s.replace(old_m, new_m)

old_a = "(audioTrackType==='bgm'?ch.bgmTracks:ch.sfxTracks).push(item);"
new_a = ("if(window.__tsPushDown)try{window.__tsPushDown(item.lane==null?0:Number(item.lane),Number(item.startIndex)||0,1);}catch(e){}"
         "(audioTrackType==='bgm'?ch.bgmTracks:ch.sfxTracks).push(item);")
assert s.count(old_a) == 1
s = s.replace(old_a, new_a)

p.write_text(s, encoding='utf-8')
print('save hooks patched')
