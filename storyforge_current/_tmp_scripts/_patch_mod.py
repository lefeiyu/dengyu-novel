import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')
mod = pathlib.Path('_ts_studio2.js').read_text(encoding='utf-8')

i1 = s.find('<script>')
i2 = s.find('<script>', i1 + 1)
e2 = s.find('</script>', i2)
s = s[:i2 + len('<script>')] + mod + s[e2:]
p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('script2 replaced')
