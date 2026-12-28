import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

pairs = [
    ("grid.style.gridTemplateColumns = '96px repeat(' + N + ',86px)';",
     "grid.style.gridTemplateColumns = '96px repeat(' + N + ',104px)';"),
    ("  .ts-line{height:56px;padding:4px 6px;display:flex;flex-direction:column;gap:2px}",
     "  .ts-line{height:56px;padding:4px 17px 4px 6px;display:flex;flex-direction:column;gap:2px}"),
    ("  .ts-headcell span{font-size:8px;font-weight:400;color:#8c99ab;max-width:80px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
     "  .ts-headcell span{font-size:8px;font-weight:400;color:#8c99ab;max-width:96px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"),
]
for old, new in pairs:
    assert s.count(old) == 1, old[:50]
    s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('width patched')
