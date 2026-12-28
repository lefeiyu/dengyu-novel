import pathlib

p = pathlib.Path('_ts_studio2.js')
s = p.read_text(encoding='utf-8')

old = """    if (!here.length) return '';
    return here.map(function (x) {"""
new = """    if (!here.length) return '';
    var oneClip = function (x) {"""
assert s.count(old) == 1
s = s.replace(old, new)

old2 = """    }).join('');
  }

  function select(col, silent) {"""
new2 = """    };
    if (here.length <= 4) return here.map(oneClip).join('');
    var rest = here.slice(3).map(function (x) {
      if (x.kind === 'node') return (x.ref.speaker || nodeTypeName(x.ref.type));
      if (x.kind === 'background') return (sceneOf(x.ref.assetId) || {}).name || '背景';
      if (x.kind === 'character') return (charOf(x.ref.assetId) || {}).name || '角色';
      return (x.ref.name || '音频');
    });
    return here.slice(0, 3).map(oneClip).join('') +
      '<div class="clip more" title="' + esc(rest.join('、')) + '">＋' + (here.length - 3) + ' 个节点</div>';
  }

  function select(col, silent) {"""
assert s.count(old2) == 1
s = s.replace(old2, new2)

old3 = "'.clip.music{background:#e8f7ee;border:1px solid #bfe6cf}',"
new3 = ("'.clip.music{background:#e8f7ee;border:1px solid #bfe6cf}',\n"
        "      '.clip.more{background:#eef3fb;border:1px dashed #cddff4;color:#5c6c80;justify-content:center;font-size:10px}',")
assert s.count(old3) == 1
s = s.replace(old3, new3)

p.write_text(s, encoding='utf-8')
print('overflow chip added')
