import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

old = ("  .ts-body{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}\n"
       "  .ts-preview-card{flex:1 1 420px;min-width:0;background:#0d1118;border-radius:12px;padding:10px;border:1px solid #222a36}")
new = ("  .ts-body{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}\n"
       "  @media (min-width:1000px){.ts-body{flex-wrap:nowrap}.ts-preview-card{flex:1 1 380px}.ts-side{flex:0 0 282px}}\n"
       "  .ts-preview-card{flex:1 1 380px;min-width:0;background:#0d1118;border-radius:12px;padding:10px;border:1px solid #222a36}")
assert s.count(old) == 1
s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('layout patched')
