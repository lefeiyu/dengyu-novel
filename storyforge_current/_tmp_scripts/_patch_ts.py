import pathlib

html_path = pathlib.Path('storyforge_creator_center.html')
s = html_path.read_text(encoding='utf-8')
module = pathlib.Path('_ts_studio.js').read_text(encoding='utf-8')

# 1) 暴露编辑器内部状态给新模块（storyData / storyScenes 等都是 let，外部 script 拿不到）
old_tail = "loadDashboardStats();loadWorks();\n</script></body></html>"
new_tail = ("loadDashboardStats();loadWorks();\n"
            "window.__sf={scenes:()=>storyScenes,story:()=>storyData,work:()=>activeStoryWork,chapterId:()=>activeChapterId};\n"
            "</script>\n<script>\n" + module + "\n</script></body></html>")
assert s.count(old_tail) == 1, s.count(old_tail)
s = s.replace(old_tail, new_tail)

# 2) startPlayer 支持从指定幕开始试玩
old_start = "function startPlayer(work,story,chapterId){playerWork=work;playerStory=story||defaultStory();"
new_start = "function startPlayer(work,story,chapterId,startAt){playerWork=work;playerStory=story||defaultStory();"
assert s.count(old_start) == 1
s = s.replace(old_start, new_start)

old_idx = "ensureChapterTracks(playerChapter);playerIndex=0;playerVisited=0;"
new_idx = "ensureChapterTracks(playerChapter);playerIndex=Math.max(0,Math.min((playerChapter.nodes||[]).length-1,Number(startAt)||0));playerVisited=0;"
assert s.count(old_idx) == 1
s = s.replace(old_idx, new_idx)

# 3) 播放器提示：点击画面即可继续
old_btn = """controls.innerHTML='<button onclick="advancePlayer()">继续　→</button>';"""
new_btn = """controls.innerHTML='<button onclick="advancePlayer()">继续　→</button><span class="player-tap-hint">或点击画面任意处继续</span>';"""
assert s.count(old_btn) == 1
s = s.replace(old_btn, new_btn)

html_path.write_text(s, encoding='utf-8')
print('patched html chars', len(s))
