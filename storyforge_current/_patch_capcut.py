import pathlib

js = pathlib.Path('_ts_studio2.js')
s = js.read_text(encoding='utf-8')

# ---------- 1. CSS ----------
anchor_css = "      '.ts-menu .sep{height:1px;background:#eef2f8;margin:3px 0}',"
css_add = ("      '.ts-menu .sep{height:1px;background:#eef2f8;margin:3px 0}',\n"
           "      '.ts-ghost{position:fixed;z-index:2000;pointer-events:none;display:none;align-items:center;gap:6px;padding:6px 11px;border-radius:8px;background:#fff;border:1px solid #2f6ef0;color:#2b3a4d;font-size:12px;box-shadow:0 10px 24px rgba(20,40,80,.25);opacity:.95}',\n"
           "      '.ts-ghost.on{display:flex}',\n"
           "      '.ts-ghostcell{outline:2px dashed #2f6ef0;outline-offset:-2px;background:#e9f1ff!important}',\n"
           "      '.ts-ctx{position:fixed;z-index:2001;background:#fff;border:1px solid #dfe8f4;border-radius:10px;box-shadow:0 12px 28px rgba(26,42,66,.2);padding:4px;min-width:152px;display:none}',\n"
           "      '.ts-ctx.on{display:block}',\n"
           "      '.ts-ctx button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:7px 10px;border-radius:7px;font-size:12px;color:#33445c;cursor:pointer}',\n"
           "      '.ts-ctx button:hover{background:#f1f6fe}',\n"
           "      '.ts-ctx button.off{color:#c0cad6;cursor:default;background:transparent}',\n"
           "      '.ts-prop{position:fixed;z-index:2002;right:24px;top:96px;width:308px;background:#fff;border:1px solid #dfe8f4;border-radius:12px;box-shadow:0 16px 40px rgba(26,42,66,.22);padding:12px 14px;display:none}',\n"
           "      '.ts-prop.on{display:block}',\n"
           "      '.ts-prop-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:9px}',\n"
           "      '.ts-prop-head b{font-size:13px;color:#1f2a37}',\n"
           "      '.ts-prop-head button{border:0;background:#f2f6fd;border-radius:6px;width:22px;height:22px;cursor:pointer;color:#5c6c80}',\n"
           "      '.ts-prop dl{margin:0;display:grid;grid-template-columns:64px 1fr;gap:7px 10px;font-size:12px}',\n"
           "      '.ts-prop dt{color:#8a97a8}',\n"
           "      '.ts-prop dd{margin:0;color:#2b3a4d;line-height:1.5;word-break:break-word}',\n"
           "      '.ts-addlane-wrap{display:flex;padding:3px 0 8px}',\n"
           "      '.ts-addlane{border:1px dashed #c6d8f0;background:#f8fbff;color:#4a5b70;border-radius:8px;padding:8px 13px;font-size:12px;cursor:pointer}',\n"
           "      '.ts-addlane:hover{background:#eaf2ff;border-color:#9ec0ea}',")
assert s.count(anchor_css) == 1
s = s.replace(anchor_css, css_add)

# ---------- 2. 挂载：顶部按钮 + 幽灵/右键/属性 DOM + 底部加轨道 ----------
old_top = "      '<div class=\"ts-top-actions\">' +\n      '<button type=\"button\" data-ts=\"first\">⏮ 第一幕</button>' +"
new_top = ("      '<div class=\"ts-top-actions\">' +\n"
           "      '<button type=\"button\" class=\"primary\" data-ts=\"addnode\">＋ 添加节点</button>' +\n"
           "      '<button type=\"button\" data-ts=\"first\">⏮ 第一幕</button>' +")
assert s.count(old_top) == 1
s = s.replace(old_top, new_top)

old_tail = "      '<div class=\"ts-menu\" id=\"tsMenu\"></div>';"
new_tail = ("      '<div class=\"ts-scroll\" id=\"tsScroll\"><div class=\"ts-grid\" id=\"tsGrid\"></div></div>' +\n"
            "      '<div class=\"ts-addlane-wrap\"><button type=\"button\" class=\"ts-addlane\" data-addlane=\"1\">＋ 添加轨道</button></div>' +\n"
            "      '<div class=\"ts-menu\" id=\"tsMenu\"></div>' +\n"
            "      '<div class=\"ts-ghost\" id=\"tsGhost\"></div>' +\n"
            "      '<div class=\"ts-ctx\" id=\"tsCtx\"></div>' +\n"
            "      '<div class=\"ts-prop\" id=\"tsProp\"></div>';")
# 原来的 scroll 行要一起去掉，避免重复
old_scroll = "      '<div class=\"ts-scroll\" id=\"tsScroll\"><div class=\"ts-grid\" id=\"tsGrid\"></div></div>' +\n      '<div class=\"ts-menu\" id=\"tsMenu\"></div>';"
if s.count(old_scroll) == 1:
    s = s.replace(old_scroll, new_tail)
else:
    assert s.count(old_tail) == 1
    s = s.replace(old_tail, new_tail)

# ---------- 3. 点击处理：右键菜单/属性关闭/幽灵落位/加轨道/添加节点 ----------
old_click_start = """    wrap.addEventListener('click', function (e) {
      var sb = e.target.closest('.slotb');"""
new_click_start = """    wrap.addEventListener('click', function (e) {
      var cb = e.target.closest('#tsCtx button');
      if (cb) {
        e.stopPropagation();
        runCtx(cb.getAttribute('data-cmd'));
        document.getElementById('tsCtx').classList.remove('on');
        return;
      }
      if (e.target.closest('#tsProp [data-prop-close]')) { hideProp(); return; }
      if (e.target.closest('[data-addlane]')) { addLane(); return; }
      if (pendingKind) {
        var pc = e.target.closest('#tsGrid [data-lane][data-col]');
        if (pc) {
          e.preventDefault();
          e.stopPropagation();
          var pk = pendingKind, pLane = Number(pc.getAttribute('data-lane')), pCol = Number(pc.getAttribute('data-col'));
          endGhost();
          placeNew(pk, pLane, pCol);
        }
        return;
      }
      var sb = e.target.closest('.slotb');"""
assert s.count(old_click_start) == 1
s = s.replace(old_click_start, new_click_start)

old_act = "        var act = b.getAttribute('data-ts');\n        if (act === 'close') close();"
new_act = ("        var act = b.getAttribute('data-ts');\n"
           "        if (act === 'addnode') { openMenu(b); return; }\n"
           "        if (act === 'close') close();")
assert s.count(old_act) == 1
s = s.replace(old_act, new_act)

# 每轨 ＋ 也走菜单
old_laneadd = "      var lab = e.target.closest('[data-lane-add]');\n      if (lab) { openMenu(lab.getAttribute('data-lane-add'), lab); return; }"
new_laneadd = "      var lab = e.target.closest('[data-lane-add]');\n      if (lab) { openMenu(lab); return; }"
assert s.count(old_laneadd) == 1
s = s.replace(old_laneadd, new_laneadd)

# 菜单项点击 -> 进入幽灵模式
old_menu_click = "      var b = e.target.closest('[data-add-kind]');\n      if (!b) return;\n      addAt(b.getAttribute('data-add-kind'), Number(b.getAttribute('data-lane')));\n      document.getElementById('tsMenu').classList.remove('on');"
new_menu_click = "      var b = e.target.closest('[data-add-kind]');\n      if (!b) return;\n      document.getElementById('tsMenu').classList.remove('on');\n      startGhost(b.getAttribute('data-add-kind'));"
assert s.count(old_menu_click) == 1
s = s.replace(old_menu_click, new_menu_click)

# ---------- 4. 右键 / 幽灵跟随 / Esc ----------
old_del_listener = "    // 删除\n    wrap.addEventListener('click', function (e) {"
new_listeners = """    // 右键菜单
    wrap.addEventListener('contextmenu', function (e) {
      var clip = e.target.closest('.clip[data-clip]');
      if (!clip) return;
      e.preventDefault();
      e.stopPropagation();
      showCtx(e.clientX, e.clientY, clip.getAttribute('data-clip'));
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#tsCtx')) {
        var c1 = document.getElementById('tsCtx');
        if (c1) c1.classList.remove('on');
      }
    });
    // 吸附鼠标的幽灵节点
    document.addEventListener('mousemove', function (e) {
      if (!pendingKind) return;
      var g = document.getElementById('tsGhost');
      if (g) {
        g.style.left = (e.clientX + 14) + 'px';
        g.style.top = (e.clientY + 10) + 'px';
      }
      var cell = e.target.closest ? e.target.closest('#tsGrid [data-lane][data-col]') : null;
      document.querySelectorAll('#tsGrid .ts-ghostcell').forEach(function (el) {
        if (el !== cell) el.classList.remove('ts-ghostcell');
      });
      if (cell) cell.classList.add('ts-ghostcell');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (pendingKind) endGhost();
        var c2 = document.getElementById('tsCtx');
        if (c2) c2.classList.remove('on');
        hideProp();
      }
    });

    // 删除
    wrap.addEventListener('click', function (e) {"""
assert s.count(old_del_listener) == 1
s = s.replace(old_del_listener, new_listeners)

# ---------- 5. 替换 addAt + openMenu，加入幽灵/落位/属性/右键/加轨道 ----------
i_add = s.index('  function addAt(')
j_add = s.index('  function applyDrop(')
new_block = '''  var pendingKind = null;

  function startGhost(kind) {
    pendingKind = kind;
    var meta = KIND_META[kind];
    var g = document.getElementById('tsGhost');
    if (g) {
      g.innerHTML = '<i>' + meta.icon + '</i>' + meta.name;
      g.classList.add('on');
    }
    document.body.classList.add('ts-placing');
    if (typeof window.toast === 'function') window.toast('移动鼠标到目标轨道与幕，单击即可放下；右键或 Esc 取消');
  }

  function endGhost() {
    pendingKind = null;
    var g = document.getElementById('tsGhost');
    if (g) g.classList.remove('on');
    document.body.classList.remove('ts-placing');
    document.querySelectorAll('#tsGrid .ts-ghostcell').forEach(function (el) { el.classList.remove('ts-ghostcell'); });
  }

  /** 素材节点落下前：把同一格里的素材整段下移一条轨道（若下一轨也占着，继续找空轨） */
  function pushDownRange(lane, start, dur) {
    var c = ch();
    if (!c) return 0;
    var end = start + Math.max(1, dur);
    var occupied = function (ln) {
      return collectClips(c).filter(function (x) {
        return x.kind !== 'node' && x.lane === ln && (x.start + Math.max(1, x.dur)) > start && x.start < end;
      });
    };
    var ln = lane, guard = 0;
    while (occupied(ln).length && guard++ < 30) {
      var blockers = occupied(ln);
      var free = ln + 1, g2 = 0;
      while (occupied(free).length && g2++ < 30) free++;
      blockers.forEach(function (x) { x.ref.lane = free; });
      return blockers.length;
    }
    return 0;
  }

  window.__tsPushDown = pushDownRange;

  function placeNew(kind, lane, col) {
    var c = ch();
    if (!c) return;
    if (kind === 'node' || kind === 'narration' || kind === 'choice') {
      window.__tsInsertAt = col;
      window.__tsInsertLane = lane;
      if (typeof window.addStoryNode === 'function') window.addStoryNode(kind === 'node' ? 'dialogue' : kind);
      return;
    }
    var dur = kind === 'bgm' || kind === 'sfx' ? 1 : 3;
    if (kind === 'background' || kind === 'character') {
      pushDownRange(lane, col, dur);
      if (typeof window.openMediaTrackModal === 'function') {
        window.__tsWantLane = lane;
        window.openMediaTrackModal(kind);
        var sel = document.getElementById('mediaStartSelect');
        if (sel && sel.options.length) sel.value = String(Math.min(col, sel.options.length - 1));
        var du = document.getElementById('mediaDurationInput');
        if (du) du.value = String(Math.max(1, Math.min(dur, (c.nodes || []).length || dur)));
      }
      return;
    }
    if (kind === 'bgm' || kind === 'sfx') {
      pushDownRange(lane, col, 1);
      if (typeof window.openAudioTrackModal === 'function') {
        window.__tsWantLane = lane;
        window.openAudioTrackModal(kind);
        var asel = document.getElementById('audioStartSelect');
        if (asel && asel.options.length) asel.value = String(Math.min(col, asel.options.length - 1));
      }
    }
  }

  function addLane() {
    var c = ch();
    if (!c) return;
    var base = Math.max(4, Number(c.laneCount) || 0, laneCount(collectClips(c)));
    c.laneCount = base + 1;
    refresh();
    try { window.persistStory(false); } catch (e) { }
    if (typeof window.toast === 'function') window.toast('已新增轨道 ' + c.laneCount);
  }

  function showCtx(x, y, raw) {
    var p = raw.split('|');
    var isNode = p[0] === 'node';
    var menu = document.getElementById('tsCtx');
    if (!menu) return;
    menu.innerHTML =
      '<button type="button" data-cmd="del|' + raw + '">🗑 删除</button>' +
      '<button type="button" data-cmd="prop|' + raw + '">ⓘ 属性</button>' +
      '<button type="button" data-cmd="edit|' + raw + '"' + (isNode ? '' : ' class="off"') + '>✎ 编辑节点</button>';
    menu.style.left = Math.min(window.innerWidth - 172, x) + 'px';
    menu.style.top = Math.min(window.innerHeight - 140, y) + 'px';
    menu.classList.add('on');
  }

  function runCtx(cmd) {
    var p = (cmd || '').split('|');
    if (p[0] === 'del') killClip(p[1], p[2]);
    else if (p[0] === 'prop') showProp(p[1], p[2]);
    else if (p[0] === 'edit' && p[1] === 'node' && typeof window.editStoryNode === 'function') window.editStoryNode(p[2]);
  }

  function typeNameOf(kind, ref) {
    if (kind === 'node') return nodeTypeName(ref && ref.type) + '节点';
    return KIND_META[kind] ? KIND_META[kind].name : '节点';
  }

  function screenPosOf(kind, ref) {
    if (kind === 'node') {
      var t = ref.type;
      if (t === 'choice') return '画面下方对话框：显示「' + (ref.title || '选项') + '」的两个选项按钮';
      if (t === 'ending' || t === 'end') return '画面下方对话框：结局文字';
      if (t === 'narration') return '画面下方对话框：旁白文字';
      if (t === 'scene') return '画面下方对话框：场景描写';
      return '画面下方对话框：说话人「' + (ref.speaker || '—') + '」';
    }
    if (kind === 'background') return '最底层：铺满整个画面，位于所有人物背后';
    if (kind === 'character') {
      var c = ch();
      var beat = Number(ref.startIndex) || 0;
      var laid = c ? placeChars(collectClips(c).filter(function (x) { return x.kind === 'character' && covers(x, beat); }).map(function (x) { return x.ref; }), null, charOf) : { placed: [] };
      var mine = laid.placed.filter(function (x) { return String(x.item.id) === String(ref.id); })[0];
      if (mine) return '人物层：站位「' + (SLOT_LABEL[mine.slot] || mine.slot) + '」，高 ' + mine.height + '%';
      return '人物层：当前幕未上镜（一格里最多自动上镜 3 人）';
    }
    if (kind === 'bgm') return '无画面：进入该幕后播放，直到下一条切换或停止';
    if (kind === 'sfx') return '无画面：进入该幕时播放一次';
    return '—';
  }

  function showProp(kind, id) {
    var ref = null;
    if (kind === 'node') {
      var c = ch();
      ref = c && (c.nodes || []).find(function (n) { return String(n.id) === String(id); });
    } else {
      ref = arrOf(kind).find(function (x) { return String(x.id) === String(id); });
    }
    if (!ref) return;
    var title = typeNameOf(kind, ref);
    var pos = screenPosOf(kind, ref);
    var laneTxt = ref.lane != null ? ('轨道 ' + (Number(ref.lane) + 1)) : '轨道（自动）';
    var beatTxt;
    if (kind === 'node') {
      var cc = ch();
      var idx = (cc.nodes || []).findIndex(function (n) { return String(n.id) === String(id); });
      beatTxt = '第 ' + (idx + 1) + ' 幕（占 1 幕）';
    } else {
      beatTxt = '第 ' + (Number(ref.startIndex) + 1) + ' 幕起，覆盖 ' + Math.max(1, Number(ref.duration) || 1) + ' 幕';
    }
    var assetTxt = '—';
    if (kind === 'background') { var sc = sceneOf(ref.assetId); assetTxt = sc ? (sc.name || '场景') : '素材丢失'; }
    else if (kind === 'character') { var pp = charOf(ref.assetId); assetTxt = pp ? (pp.name || '角色') : '素材丢失'; }
    else if (kind === 'bgm' || kind === 'sfx') assetTxt = ref.name || ref.fileName || '未选择音频';
    else assetTxt = (ref.title || '未命名') + (ref.speaker ? (' · ' + ref.speaker) : '');

    var box = document.getElementById('tsProp');
    if (!box) return;
    box.innerHTML =
      '<div class="ts-prop-head"><b>节点属性</b><button type="button" data-prop-close>×</button></div>' +
      '<dl>' +
      '<dt>类型</dt><dd>' + esc(title) + '</dd>' +
      '<dt>画面位置</dt><dd>' + esc(pos) + '</dd>' +
      '<dt>轨道 / 幕</dt><dd>' + esc(laneTxt) + ' · ' + esc(beatTxt) + '</dd>' +
      '<dt>素材</dt><dd>' + esc(assetTxt) + '</dd>' +
      (kind === 'node' && ref.text ? ('<dt>内容</dt><dd>' + esc(String(ref.text).slice(0, 120)) + '</dd>') : '') +
      '</dl>';
    box.classList.add('on');
  }

  function hideProp() {
    var box = document.getElementById('tsProp');
    if (box) box.classList.remove('on');
  }

  function openMenu(anchor) {
    var menu = document.getElementById('tsMenu');
    menu.innerHTML =
      '<button type="button" data-add-kind="node">💬 台词节点</button>' +
      '<button type="button" data-add-kind="narration">📖 旁白节点</button>' +
      '<button type="button" data-add-kind="choice">🔀 互动选项</button>' +
      '<div class="sep"></div>' +
      '<button type="button" data-add-kind="background">🖼 背景节点</button>' +
      '<button type="button" data-add-kind="character">👤 人物节点</button>' +
      '<button type="button" data-add-kind="bgm">♫ 音乐节点</button>' +
      '<button type="button" data-add-kind="sfx">⚡ 音效节点</button>';
    var r = anchor.getBoundingClientRect();
    menu.style.left = Math.min(window.innerWidth - 180, r.left) + 'px';
    menu.style.top = Math.min(window.innerHeight - 300, r.bottom + 4) + 'px';
    menu.classList.add('on');
  }

'''
s = s[:i_add] + new_block + s[j_add:]

# ---------- 6. 轨道数量支持手工新增 ----------
old_lane = "    var L = laneCount(clips);"
new_lane = "    var L = Math.max(4, Number(c.laneCount) || 0, laneCount(clips));"
assert s.count(old_lane) == 1
s = s.replace(old_lane, new_lane)

js.write_text(s, encoding='utf-8')
print('module ok')
