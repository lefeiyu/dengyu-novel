import pathlib

js = pathlib.Path('_ts_studio2.js')
s = js.read_text(encoding='utf-8')

old = """  function autoSlots(n) {
    if (n <= 1) return ['center'];
    if (n === 2) return ['left', 'right'];
    if (n === 3) return ['left', 'center', 'right'];
    if (n === 4) return ['left', 'midleft', 'midright', 'right'];
    return SLOT_ORDER.slice();
  }"""
new = """  function autoSlots(n) {
    if (n <= 1) return ['center'];
    if (n === 2) return ['left', 'right'];
    return ['left', 'center', 'right'];
  }"""
assert s.count(old) == 1
s = s.replace(old, new)

old2 = """    var total = out.length + rest.length;
    autoSlots(Math.min(total, SLOT_ORDER.length)).forEach(function (s2) {
      if (!rest.length || used[s2]) return;
      used[s2] = 1;
      out.push({ t: rest.shift(), slot: s2 });
    });
    var bt = Math.min(total, SLOT_ORDER.length);
    var height = bt <= 1 ? 86 : bt === 2 ? 78 : bt === 3 ? 70 : bt === 4 ? 64 : 58;"""
new2 = """    var total = out.length + rest.length;
    var autoCap = Math.max(1, 3 - out.length);
    autoSlots(Math.min(total, 3)).forEach(function (s2) {
      if (!rest.length || used[s2] || autoCap <= 0) return;
      used[s2] = 1;
      autoCap -= 1;
      out.push({ t: rest.shift(), slot: s2 });
    });
    var bt = Math.min(out.length, 3);
    var height = bt <= 1 ? 86 : bt === 2 ? 80 : 72;"""
assert s.count(old2) == 1
s = s.replace(old2, new2)

js.write_text(s, encoding='utf-8')
print('slot cap patched')
