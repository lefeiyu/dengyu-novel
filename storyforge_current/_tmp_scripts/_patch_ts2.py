import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

old1 = "  .player-tap-hint{font-size:11px;color:#8fa0bd;margin-left:10px}"
new1 = ("  .player-tap-hint{font-size:11px;color:#8fa0bd;margin-left:10px}\n"
        "  .story-main.ts-focus #adaptationReportPanel{display:none!important}\n"
        "  .story-main.ts-focus .story-bottom-note{display:none}")
assert s.count(old1) == 1
s = s.replace(old1, new1)

old2 = "    const bar = document.querySelector('.node-addbar');"
new2 = ("    const main = document.querySelector('.story-main');\n"
        "    if (main) main.classList.toggle('ts-focus', tsOn);\n"
        "    const bar = document.querySelector('.node-addbar');")
assert s.count(old2) == 1
s = s.replace(old2, new2)

old3 = "    if (tsOn) refresh();\n  }\n  function applyMode()"
new3 = ("    if (tsOn) { refresh(); const sd = document.getElementById('tsStudio'); if (sd) setTimeout(function () { sd.scrollIntoView({ block: 'start', behavior: 'smooth' }); }, 60); }\n  }\n  function applyMode()")
assert s.count(old3) == 1
s = s.replace(old3, new3)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('patched ok')
