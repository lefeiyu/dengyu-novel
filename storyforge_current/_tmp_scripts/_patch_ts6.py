import pathlib

p = pathlib.Path('storyforge_creator_center.html')
s = p.read_text(encoding='utf-8')

anchor = "  // 让编辑器重新渲染后自动跟随\n  const originalRender = window.renderStoryEditor;"
inject = """  // ＋ 添加片段时，触发节点默认落在当前选中的幕
  if (typeof openMediaTrackModal === 'function') {
    const origMedia = window.openMediaTrackModal;
    window.openMediaTrackModal = function (type) {
      origMedia(type);
      const sel = document.getElementById('mediaStartSelect');
      if (sel && sel.options.length) sel.value = String(Math.min(tsSel, sel.options.length - 1));
    };
  }
  if (typeof openAudioTrackModal === 'function') {
    const origAudio = window.openAudioTrackModal;
    window.openAudioTrackModal = function (type) {
      origAudio(type);
      const sel = document.getElementById('audioStartSelect');
      if (sel && sel.options.length) sel.value = String(Math.min(tsSel, sel.options.length - 1));
    };
  }

"""
assert s.count(anchor) == 1
s = s.replace(anchor, inject + anchor)

p.write_text(s, encoding='utf-8')
parts = s.split('<script>')
pathlib.Path('_js_mod.js').write_text(parts[2].split('</script>')[0], encoding='utf-8')
print('add-clip default patched')
