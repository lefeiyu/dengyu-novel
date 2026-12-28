import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

pairs = [
    ("  .ts-studio{display:none;margin-top:10px}\n  .ts-studio.on{display:block}",
     "  .ts-studio{display:none;position:fixed;inset:0;z-index:2500;background:#f3f6fb;padding:12px 16px 14px;overflow-y:auto}\n"
     "  .ts-studio.on{display:flex;flex-direction:column;gap:4px}"),
    ("  .ts-body{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}",
     "  .ts-body{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start;max-width:100%}"),
    ("  .ts-preview-card{flex:1 1 380px;min-width:0;background:#0d1118;border-radius:12px;padding:10px;border:1px solid #222a36}",
     "  .ts-preview-card{flex:1 1 380px;max-width:640px;min-width:0;background:#0d1118;border-radius:12px;padding:10px;border:1px solid #222a36}"),
    ("  .ts-scroll{overflow:auto;border:1px solid #e6ecf5;border-radius:12px;background:#fdfefe;max-height:420px;padding-bottom:6px}",
     "  .ts-scroll{overflow:auto;border:1px solid #e6ecf5;border-radius:12px;background:#fdfefe;flex:1;min-height:220px;padding-bottom:6px}"),
]

for old, new in pairs:
    assert s.count(old) == 1, old[:40]
    s = s.replace(old, new)

# 顶部栏加「关闭剪辑台」按钮
old_btn = "'<button type=\"button\" data-ts=\"try\" class=\"primary\">▶ 从这一幕试玩</button>' +"
new_btn = ("'<button type=\"button\" data-ts=\"try\" class=\"primary\">▶ 从这一幕试玩</button>' +\n"
           "            '<button type=\"button\" data-ts=\"close\">✕ 关闭剪辑台</button>' +")
assert s.count(old_btn) == 1
s = s.replace(old_btn, new_btn)

old_close = "      } else if (kind === 'try') tryFromHere();"
new_close = ("      } else if (kind === 'try') tryFromHere();\n"
             "      else if (kind === 'close') { tsOn = false; applyMode(); }")
assert s.count(old_close) == 1
s = s.replace(old_close, new_close)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('overlay patched')
