import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

# 1) 让剪辑台能切章节
old_acc = "window.__sf={scenes:()=>storyScenes,story:()=>storyData,work:()=>activeStoryWork,chapterId:()=>activeChapterId};"
new_acc = ("window.__sf={scenes:()=>storyScenes,story:()=>storyData,work:()=>activeStoryWork,chapterId:()=>activeChapterId,"
           "setChapter:(id)=>{activeChapterId=id;renderStoryEditor();}};")
assert s.count(old_acc) == 1
s = s.replace(old_acc, new_acc)

# 2) 顶部加章节选择器（多章节时才有内容）
old_title = "'<div class=\"ts-title\">时间线剪辑台<small id=\"tsTitleMeta\"></small></div>' +"
new_title = ("'<div class=\"ts-title\">时间线剪辑台<small id=\"tsTitleMeta\"></small></div>' +\n"
             "          '<select id=\"tsChSel\" class=\"ts-chapter-sel\" title=\"切换章节\"></select>' +")
assert s.count(old_title) == 1
s = s.replace(old_title, new_title)

# 3) 样式
old_css = "  .ts-top-actions button.primary{background:#1f2a37;border-color:#1f2a37;color:#fff}"
new_css = ("  .ts-top-actions button.primary{background:#1f2a37;border-color:#1f2a37;color:#fff}\n"
           "  .ts-chapter-sel{border:1px solid #d8e2f0;border-radius:8px;padding:6px 8px;font-size:12px;color:#3a4757;background:#fff;max-width:220px}")
assert s.count(old_css) == 1
s = s.replace(old_css, new_css)

# 4) 初始化时填充章节下拉
old_refresh = "    const meta = document.getElementById('tsTitleMeta');"
new_refresh = ("    const selCh = document.getElementById('tsChSel');\n"
               "    if (selCh) {\n"
               "      const all = (window.__sf && window.__sf.story() ? window.__sf.story().chapters : []) || [];\n"
               "      selCh.innerHTML = all.map(function (x) { return '<option value=\"' + esc(x.id) + '\">' + esc(x.title) + '</option>'; }).join('');\n"
               "      selCh.value = c.id;\n"
               "      selCh.style.display = all.length > 1 ? '' : 'none';\n"
               "      if (!selCh.__bound) {\n"
               "        selCh.__bound = 1;\n"
               "        selCh.addEventListener('change', function () {\n"
               "          tsSel = 0;\n"
               "          if (window.__sf && window.__sf.setChapter) window.__sf.setChapter(this.value);\n"
               "          setTimeout(refresh, 30);\n"
               "        });\n"
               "      }\n"
               "    }\n"
               "    const meta = document.getElementById('tsTitleMeta');")
assert s.count(old_refresh) == 1
s = s.replace(old_refresh, new_refresh)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('chapter switch patched')
