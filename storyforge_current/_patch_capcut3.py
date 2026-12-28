import pathlib
js = pathlib.Path('_ts_studio2.js')
s = js.read_text(encoding='utf-8')

old = """    menu.style.left = Math.min(window.innerWidth - 172, x) + 'px';
    menu.style.top = Math.min(window.innerHeight - 140, y) + 'px';
    menu.classList.add('on');"""
new = """    menu.style.left = Math.min(window.innerWidth - 172, x) + 'px';
    menu.style.top = Math.min(window.innerHeight - 140, y) + 'px';
    menu.classList.add('on');
    ctxXY = { x: x, y: y };"""
assert s.count(old) == 1
s = s.replace(old, new)

old2 = "  function runCtx(cmd) {"
new2 = "  var ctxXY = { x: 120, y: 120 };\n\n  function runCtx(cmd) {"
assert s.count(old2) == 1
s = s.replace(old2, new2)

old3 = "    else if (p[0] === 'prop') showProp(p[1], p[2]);"
new3 = "    else if (p[0] === 'prop') showProp(p[1], p[2], ctxXY.x, ctxXY.y);"
assert s.count(old3) == 1
s = s.replace(old3, new3)

old4 = "  function showProp(kind, id) {"
new4 = "  function showProp(kind, id, mx, my) {"
assert s.count(old4) == 1
s = s.replace(old4, new4)

old5 = """      (kind === 'node' && ref.text ? ('<dt>内容</dt><dd>' + esc(String(ref.text).slice(0, 120)) + '</dd>') : '') +
      '</dl>';
    box.classList.add('on');"""
new5 = """      (kind === 'node' && ref.text ? ('<dt>内容</dt><dd>' + esc(String(ref.text).slice(0, 120)) + '</dd>') : '') +
      '</dl>';
    var pw = 332, ph = 240;
    var lx = (mx == null ? 120 : mx) - pw - 10;
    if (lx < 10) lx = Math.min(window.innerWidth - pw - 10, (mx || 120) + 16);
    var ly = (my == null ? 120 : my) - 30;
    ly = Math.max(70, Math.min(window.innerHeight - ph, ly));
    box.style.left = lx + 'px';
    box.style.top = ly + 'px';
    box.style.right = 'auto';
    box.classList.add('on');"""
assert s.count(old5) == 1
s = s.replace(old5, new5)
js.write_text(s, encoding='utf-8')
print('prop pos ok')
