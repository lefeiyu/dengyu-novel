import pathlib
js = pathlib.Path('_ts_studio2.js')
s = js.read_text(encoding='utf-8')

# 1) 删掉旧版 openMenu(lane, anchor)（它覆盖了新版，且用 anchor.getBoundingClientRect 抛错导致菜单弹不出来）
i = s.index('  function openMenu(lane, anchor) {')
j = s.index('  function open() {', i)
s = s[:i] + s[j:]

# 2) 关闭菜单的全局点击要放过「＋ 添加节点」按钮，否则点开就被立刻关掉
old = "if (!e.target.closest('#tsMenu') && !e.target.closest('[data-lane-add]')) document.getElementById('tsMenu').classList.remove('on');"
new = "if (!e.target.closest('#tsMenu') && !e.target.closest('[data-lane-add]') && !e.target.closest('[data-ts=\"addnode\"]')) document.getElementById('tsMenu').classList.remove('on');"
assert s.count(old) == 1
s = s.replace(old, new)

js.write_text(s, encoding='utf-8')
print('dup openMenu removed, count now', s.count('function openMenu'))
