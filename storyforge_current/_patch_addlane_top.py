import pathlib
js = pathlib.Path('_ts_studio2.js')
s = js.read_text(encoding='utf-8')

# 顶部按钮区：在「添加节点」后面加「添加轨道」
old = "      '<button type=\"button\" class=\"primary\" data-ts=\"addnode\">＋ 添加节点</button>' +"
new = ("      '<button type=\"button\" class=\"primary\" data-ts=\"addnode\">＋ 添加节点</button>' +\n"
       "      '<button type=\"button\" data-addlane=\"1\">＋ 添加轨道</button>' +")
assert s.count(old) == 1
s = s.replace(old, new)

# 去掉轨道区最下方那个容易被横向滚动条挡住的按钮
old2 = "      '<div class=\"ts-addlane-wrap\"><button type=\"button\" class=\"ts-addlane\" data-addlane=\"1\">＋ 添加轨道</button></div>' +\n"
assert s.count(old2) == 1
s = s.replace(old2, "")

js.write_text(s, encoding='utf-8')

r = pathlib.Path('README.md')
t = r.read_text(encoding='utf-8')
old3 = "| 加轨道 | 轨道区最下方「＋ 添加轨道」，每点一次多一条空轨道（写进 `chapter.laneCount`，随故事一起保存） |"
new3 = "| 加轨道 | 顶部按钮「＋ 添加轨道」（就在「＋ 添加节点」右边），每点一次多一条空轨道（写进 `chapter.laneCount`，随故事一起保存） |"
assert t.count(old3) == 1
t = t.replace(old3, new3)
r.write_text(t, encoding='utf-8')
print('topbar addlane ok')
