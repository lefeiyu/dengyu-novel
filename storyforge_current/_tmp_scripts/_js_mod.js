/* StoryForge 时间线剪辑台 v2 —— 通用轨道版
 * 核心：轨道只是容器，不预设类型；节点（台词/背景/人物/音乐/音效）自带 kind，
 * 放进任意轨道的任意一幕，预览时自动归位：背景在背后、人物在中间、台词在下方、音乐自动播放。
 */
(function () {
  if (window.__tsStudioInstalled) return;
  window.__tsStudioInstalled = true;

  var KIND_META = {
    node: { name: '台词节点', icon: '💬', cls: 'node', lane: 0 },
    background: { name: '背景节点', icon: '🖼', cls: 'bg', lane: 1 },
    character: { name: '人物节点', icon: '👤', cls: 'ch', lane: 2 },
    bgm: { name: '音乐节点', icon: '♫', cls: 'music', lane: 3 },
    sfx: { name: '音效节点', icon: '⚡', cls: 'sfx', lane: 3 }
  };
  var CELL_W = 118;
  var tsSel = 0;
  var tsTimer = null;

  function installStyle() {
    if (document.getElementById('tsStyle')) return;
    var st = document.createElement('style');
    st.id = 'tsStyle';
    st.textContent = [
      '.ts-studio{position:fixed;inset:0;z-index:900;background:#eef2f8;display:none;flex-direction:column;font-family:inherit}',
      '.ts-studio.on{display:flex}',
      '.ts-top{display:flex;align-items:center;gap:10px;padding:10px 16px;background:#fff;border-bottom:1px solid #e2eaf5;flex-wrap:wrap}',
      '.ts-title{font-size:15px;font-weight:700;color:#1f2a37;letter-spacing:.3px}',
      '.ts-title small{display:block;font-size:11px;font-weight:400;color:#7b8a9c;margin-top:2px;letter-spacing:0}',
      '.ts-chapter-sel{border:1px solid #d8e2f0;border-radius:8px;padding:6px 8px;font-size:12px;color:#3a4757;background:#fff;max-width:220px}',
      '.ts-top-actions{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap}',
      '.ts-top-actions button{border:1px solid #d8e2f0;background:#fff;color:#33445c;border-radius:8px;padding:7px 11px;font-size:12px;cursor:pointer;transition:.15s}',
      '.ts-top-actions button:hover{background:#f2f6fd;border-color:#b9cdea}',
      '.ts-top-actions button.primary{background:#1f2a37;border-color:#1f2a37;color:#fff}',
      '.ts-body{flex:1;min-height:0;display:flex;gap:12px;padding:12px 16px 8px;overflow:hidden}',
      '.ts-left{flex:0 0 58%;min-width:0;display:flex;flex-direction:column;gap:8px}',
      '.ts-stage{position:relative;flex:1;min-height:0;border-radius:14px;overflow:hidden;background:radial-gradient(circle at 50% 36%,#1d2836,#0a0e16 75%);box-shadow:0 14px 34px rgba(26,42,66,.18)}',
      '.ts-bg{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;overflow:hidden}',
      '.ts-bg img{width:100%;height:100%;object-fit:cover;display:block}',
      '.ts-bg-missing{width:86%;height:70%;border-radius:10px;display:flex;align-items:center;justify-content:center;color:#8fa3bd;font-size:12px;background:repeating-linear-gradient(45deg,#16202c,#16202c 12px,#1b2634 12px,#1b2634 24px);border:1px dashed #33465e}',
      '.ts-chars{position:absolute;inset:0;display:flex;align-items:flex-end;justify-content:center;gap:6px;padding:0 8px 26%}',
      '.ts-chars img{height:74%;object-fit:contain;filter:drop-shadow(0 10px 16px rgba(0,0,0,.5));opacity:.92}',
      '.ts-chars img.talking{opacity:1;filter:drop-shadow(0 0 14px rgba(140,200,255,.75))}',
      '.ts-dialogue{position:absolute;left:5%;right:5%;bottom:5%;background:rgba(9,14,22,.84);border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:10px 14px;color:#fff;backdrop-filter:blur(2px)}',
      '.ts-dialogue b{display:block;font-size:12px;color:#8ec6ff;margin-bottom:4px;letter-spacing:.4px}',
      '.ts-dialogue p{margin:0;font-size:13px;line-height:1.55;max-height:52px;overflow:hidden}',
      '.ts-dialogue .opts{margin-top:6px;display:flex;gap:6px;flex-wrap:wrap}',
      '.ts-dialogue .opts span{font-size:11px;padding:3px 9px;border-radius:999px;background:rgba(255,255,255,.14)}',
      '.ts-meta{display:flex;align-items:center;gap:10px;font-size:12px;color:#5c6c80;padding:0 2px}',
      '.ts-meta button{margin-left:auto;border:1px solid #d8e2f0;background:#fff;border-radius:8px;padding:6px 10px;font-size:12px;color:#33445c;cursor:pointer}',
      '.ts-side{flex:1;min-width:250px;max-width:330px;background:#fff;border:1px solid #e4ecf6;border-radius:14px;padding:12px 14px;overflow:auto}',
      '.ts-side h3{margin:0 0 8px;font-size:13px;color:#1f2a37}',
      '.ts-side dl{margin:0;display:grid;grid-template-columns:76px 1fr;gap:6px 8px;font-size:12px}',
      '.ts-side dt{color:#8a97a8}',
      '.ts-side dd{margin:0;color:#2b3a4d;line-height:1.5;word-break:break-word}',
      '.ts-tags{display:flex;gap:4px;flex-wrap:wrap}',
      '.ts-tags span{font-size:11px;padding:2px 7px;border-radius:999px;background:#f1f6fd;color:#41536b;border:1px solid #e3ecf8}',
      '.ts-tracks-head{display:flex;align-items:center;gap:10px;padding:0 16px;font-size:12px;color:#7b8a9c}',
      '.ts-tracks-head b{color:#33445c;font-size:13px}',
      '.ts-tracks-head .hint{margin-left:auto}',
      '.ts-scroll{flex:0 0 auto;height:52%;min-height:230px;overflow:auto;padding:8px 16px 14px 0}',
      '.ts-grid{display:block;width:max-content;min-width:100%}',
      '.ts-lane{display:flex;gap:3px;margin-bottom:3px;align-items:stretch}',
      '.ts-lane.head{position:sticky;top:0;z-index:5;background:#eef2f8;padding-bottom:2px}',
      '.ts-lab{position:sticky;left:0;z-index:3;flex:0 0 96px;width:96px;display:flex;flex-direction:column;justify-content:center;gap:2px;background:#f7f9fd;border:1px solid #e6eefa;border-radius:8px;padding:4px 8px;font-size:11px;color:#4a5b70}',
      '.ts-lab b{font-size:11px;color:#33445c}',
      '.ts-lab small{font-size:10px;color:#93a1b3}',
      '.ts-lab button{align-self:flex-start;border:1px solid #d8e2f0;background:#fff;border-radius:6px;width:20px;height:18px;line-height:1;font-size:12px;color:#41536b;cursor:pointer;padding:0}',
      '.ts-lab button:hover{background:#eaf2ff}',
      '.ts-cell{position:relative;flex:0 0 118px;width:118px;min-height:52px;border:1px solid #edf2fb;border-radius:6px;background:#fbfcfe;padding:1px;display:flex;flex-direction:column;gap:1px;cursor:pointer;transition:border-color .12s,box-shadow .12s}',
      '.ts-cell:hover{border-color:#bfd5f2}',
      '.ts-cell.ts-on{border-color:#2f6ef0;box-shadow:0 0 0 2px rgba(47,110,240,.16)}',
      '.ts-cell.ts-empty{background:repeating-linear-gradient(135deg,#fbfdff,#fbfdff 8px,#f6f9ff 8px,#f6f9ff 16px)}',
      '.ts-cell.ts-over{border-color:#2f6ef0;background:#eef4ff}',
      '.ts-headcell{align-items:center;justify-content:center;min-height:34px;background:#f2f6fd;color:#33445c}',
      '.clip{width:100%;min-height:22px}',
      '.ts-headcell b{font-size:12px}',
      '.ts-headcell span{font-size:10px;color:#8494a8}',
      '.clip{position:relative;border-radius:6px;padding:3px 5px;font-size:11px;line-height:1.35;display:flex;align-items:center;gap:4px;overflow:hidden;cursor:grab;user-select:none}',
      '.clip:active{cursor:grabbing}',
      '.clip .k{font-size:10px;flex:0 0 auto;opacity:.85}',
      '.clip b{font-size:11px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.clip span.tx{color:#5a6a7e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1;min-width:0}',
      '.clip.node{background:#fff;border:1px solid #e2eaf5;border-left:3px solid #4b8bf5}',
      '.clip.node.dialogue{border-left-color:#4b8bf5}',
      '.clip.node.narration{border-left-color:#9aa8bb}',
      '.clip.node.scene{border-left-color:#7bc7a4}',
      '.clip.node.choice{border-left-color:#f0a33a}',
      '.clip.node.ending,.clip.node.end{border-left-color:#d95c5c}',
      '.clip.bg{background:#e6effb;border:1px solid #c9dcf3}',
      '.clip.bg img{width:34px;height:22px;border-radius:4px;object-fit:cover;flex:0 0 auto}',
      '.clip.cont{border-left:0;border-top-left-radius:0;border-bottom-left-radius:0;border-right:0;border-top-right-radius:0;border-bottom-right-radius:0}',
      '.clip.cont::before{content:"";flex:1;min-width:10px;height:6px;border-radius:3px;background:#a9c4e4;opacity:.75}',
      '.clip.ch.cont::before{background:#eba7ba}',
      '.clip.cont .x{display:none}',
      '.clip.ch{background:#ffe9ef;border:1px solid #f5c9d6}',
      '.clip.ch img{width:18px;height:18px;border-radius:50%;object-fit:cover;flex:0 0 auto}',
      '.clip.music{background:#e8f7ee;border:1px solid #bfe6cf}',
      '.clip.more{background:#eef3fb;border:1px dashed #cddff4;color:#5c6c80;justify-content:center;font-size:10px}',
      '.clip.sfx{background:#fff2e2;border:1px solid #f4d9ae}',
      '.clip .x,.clip .ed{position:absolute;right:2px;top:2px;width:15px;height:15px;border:0;border-radius:4px;background:rgba(255,255,255,.85);color:#8a97a8;font-size:11px;line-height:1;cursor:pointer;padding:0;display:none}',
      '.clip:hover .x,.clip:hover .ed{display:block}',
      '.clip .x:hover{background:#ffe0e0;color:#c33}',
      '.clip .ed{right:19px}',
      '.clip .ed:hover{background:#e4efff;color:#2f6ef0}',
      '.ts-menu{position:fixed;z-index:950;background:#fff;border:1px solid #dfe8f4;border-radius:10px;box-shadow:0 12px 30px rgba(26,42,66,.18);padding:4px;min-width:150px;display:none}',
      '.ts-menu.on{display:block}',
      '.ts-menu button{display:flex;align-items:center;gap:7px;width:100%;border:0;background:transparent;padding:7px 9px;border-radius:7px;font-size:12px;color:#33445c;cursor:pointer;text-align:left}',
      '.ts-menu button:hover{background:#f1f6fe}',
      '.ts-menu .sep{height:1px;background:#eef2f8;margin:3px 0}',
      '.story-main.ts-focus #adaptationReportPanel,.story-main.ts-focus .story-bottom-note{display:none!important}',
      '.player-tap-hint{margin-left:10px;font-size:12px;color:rgba(255,255,255,.55);align-self:center}'
    ].join('\n');
    document.head.appendChild(st);
  }

  function ch() {
    var st = window.__sf && window.__sf.story();
    var id = window.__sf && window.__sf.chapterId();
    if (!st || !st.chapters) return null;
    return st.chapters.find(function (c) { return c.id === id; }) || null;
  }
  function storyScenes() { return (window.__sf && window.__sf.scenes()) || []; }
  function storyCharacters() {
    var st = window.__sf && window.__sf.story();
    return (st && st.characters) || [];
  }
  function esc(v) {
    return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function sceneOf(id) { return storyScenes().find(function (s) { return String(s.id) === String(id); }) || null; }
  function charOf(id) { return storyCharacters().find(function (s) { return String(s.id) === String(id); }) || null; }
  function sceneUrl(sc) {
    if (!sc) return '';
    try {
      if (typeof window.resolveSceneUrl === 'function') return window.resolveSceneUrl(sc) || '';
      return sc.preview_url || '';
    } catch (e) { return sc.preview_url || ''; }
  }
  function nodeTypeName(t) {
    var m = { dialogue: '台词', narration: '旁白', scene: '场景', choice: '选项', ending: '结局', end: '结局' };
    return m[t] || t || '节点';
  }

  function arrOf(kind) {
    var c = ch();
    if (!c) return [];
    if (kind === 'background') return c.backgroundTracks || (c.backgroundTracks = []);
    if (kind === 'character') return c.characterTracks || (c.characterTracks = []);
    if (kind === 'bgm') return c.bgmTracks || (c.bgmTracks = []);
    if (kind === 'sfx') return c.sfxTracks || (c.sfxTracks = []);
    return [];
  }

  /** 把一章拆成通用剪辑片段：[{kind,id,start,dur,lane,ref}] */
  function collectClips(c) {
    var out = [];
    (c.nodes || []).forEach(function (n, i) {
      out.push({ kind: 'node', id: n.id, start: i, dur: 1, lane: Number.isFinite(Number(n.lane)) && n.lane !== null && n.lane !== '' ? Number(n.lane) : 0, ref: n });
    });
    [['background', 'backgroundTracks'], ['character', 'characterTracks'], ['bgm', 'bgmTracks'], ['sfx', 'sfxTracks']].forEach(function (pair) {
      (c[pair[1]] || []).forEach(function (t) {
        var kind = pair[0];
        var start = Number(t.startIndex || 0);
        var defLane = KIND_META[kind].lane;
        out.push({
          kind: kind, id: t.id, start: start,
          dur: kind === 'bgm' || kind === 'sfx' ? 1 : Math.max(1, Number(t.duration) || 1),
          lane: (t.lane === 0 || t.lane) ? Number(t.lane) : defLane,
          ref: t
        });
      });
    });
    return out;
  }
  function laneCount(clips) {
    var max = 0;
    clips.forEach(function (x) { if (x.lane > max) max = x.lane; });
    return Math.max(4, max + 1);
  }
  function covers(clip, col) { return col >= clip.start && col < clip.start + clip.dur; }

  function mount() {
    if (document.getElementById('tsStudio')) return;
    var wrap = document.createElement('div');
    wrap.id = 'tsStudio';
    wrap.className = 'ts-studio';
    wrap.innerHTML =
      '<div class="ts-top">' +
      '<div class="ts-title">时间线剪辑台<small id="tsTitleMeta"></small></div>' +
      '<select id="tsChSel" class="ts-chapter-sel" title="切换章节"></select>' +
      '<div class="ts-top-actions">' +
      '<button type="button" data-ts="first">⏮ 第一幕</button>' +
      '<button type="button" data-ts="prev">◀ 上一幕</button>' +
      '<button type="button" data-ts="play">▶ 播放</button>' +
      '<button type="button" data-ts="next">下一幕 ▶</button>' +
      '<button type="button" class="primary" data-ts="try">▶ 从这一幕试玩</button>' +
      '<button type="button" data-ts="close">✕ 关闭剪辑台</button>' +
      '</div></div>' +
      '<div class="ts-body">' +
      '<div class="ts-left"><div class="ts-stage" id="tsStage"></div>' +
      '<div class="ts-meta"><span id="tsBeatLabel"></span><button type="button" data-ts="edit">✎ 编辑这一幕的节点</button></div></div>' +
      '<aside class="ts-side"><h3>这一幕的构成</h3><dl id="tsSideBody"></dl></aside>' +
      '</div>' +
      '<div class="ts-tracks-head"><b>轨道</b><span id="tsTrackMeta"></span><span class="hint">点任意一格 = 跳到那一幕　·　拖动节点 = 换轨道/换幕　·　双击片段可改持续幕数</span></div>' +
      '<div class="ts-scroll" id="tsScroll"><div class="ts-grid" id="tsGrid"></div></div>' +
      '<div class="ts-menu" id="tsMenu"></div>';
    document.body.appendChild(wrap);

    wrap.addEventListener('click', function (e) {
      var b = e.target.closest('[data-ts]');
      if (b) {
        var act = b.getAttribute('data-ts');
        if (act === 'close') close();
        else if (act === 'play') (tsTimer ? stopPlay() : play());
        else if (act === 'first') select(0);
        else if (act === 'prev') select(tsSel - 1);
        else if (act === 'next') select(tsSel + 1);
        else if (act === 'try') tryFromHere();
        else if (act === 'edit') {
          var c = ch(); var n = c && (c.nodes || [])[tsSel];
          if (n && typeof window.editStoryNode === 'function') window.editStoryNode(n.id);
        }
        return;
      }
      var lab = e.target.closest('[data-lane-add]');
      if (lab) { openMenu(lab.getAttribute('data-lane-add'), lab); return; }
      var cell = e.target.closest('[data-col]');
      if (cell && !e.target.closest('.clip')) select(Number(cell.getAttribute('data-col')));
    });

    // 菜单
    document.getElementById('tsMenu').addEventListener('click', function (e) {
      var b = e.target.closest('[data-add-kind]');
      if (!b) return;
      addAt(b.getAttribute('data-add-kind'), Number(b.getAttribute('data-lane')));
      document.getElementById('tsMenu').classList.remove('on');
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#tsMenu') && !e.target.closest('[data-lane-add]')) document.getElementById('tsMenu').classList.remove('on');
    });

    // 片段拖动
    wrap.addEventListener('dragstart', function (e) {
      var clip = e.target.closest('.clip[data-clip]');
      if (!clip) return;
      e.dataTransfer.setData('text/plain', clip.getAttribute('data-clip'));
      e.dataTransfer.effectAllowed = 'move';
    });
    wrap.addEventListener('dragover', function (e) {
      var cell = e.target.closest('[data-lane][data-col]');
      if (!cell) return;
      e.preventDefault();
      cell.classList.add('ts-over');
    });
    wrap.addEventListener('dragleave', function (e) {
      var cell = e.target.closest('[data-lane][data-col]');
      if (cell) cell.classList.remove('ts-over');
    });
    wrap.addEventListener('drop', function (e) {
      var cell = e.target.closest('[data-lane][data-col]');
      if (!cell) return;
      e.preventDefault();
      cell.classList.remove('ts-over');
      var raw = e.dataTransfer.getData('text/plain');
      if (!raw) return;
      var p = raw.split('|');
      applyDrop(p[0], p[1], Number(cell.getAttribute('data-lane')), Number(cell.getAttribute('data-col')));
    });
    window.addEventListener('dragend', function () {
      document.querySelectorAll('#tsGrid .ts-over').forEach(function (el) { el.classList.remove('ts-over'); });
    });

    // 双击改持续幕数
    wrap.addEventListener('dblclick', function (e) {
      var clip = e.target.closest('.clip[data-clip]');
      if (!clip) return;
      var p = clip.getAttribute('data-clip').split('|');
      if (p[0] === 'node') return;
      var item = arrOf(p[0]).find(function (x) { return String(x.id) === String(p[1]); });
      if (!item) return;
      var v = window.prompt('这一段覆盖多少幕？', String(item.duration || 1));
      if (v === null) return;
      var n = Math.max(1, parseInt(v, 10) || 1);
      item.duration = n;
      refresh();
      window.persistStory(false);
    });

    // 删除
    wrap.addEventListener('click', function (e) {
      var x = e.target.closest('.x');
      if (!x) return;
      e.stopPropagation();
      var p = x.getAttribute('data-kill').split('|');
      killClip(p[0], p[1]);
    });
    // 编辑节点
    wrap.addEventListener('click', function (e) {
      var ed = e.target.closest('.ed');
      if (!ed) return;
      e.stopPropagation();
      if (typeof window.editStoryNode === 'function') window.editStoryNode(ed.getAttribute('data-node'));
    });
  }

  function addAt(kind, lane) {
    if (kind === 'node' || kind === 'narration' || kind === 'choice') {
      window.__tsInsertAt = tsSel;
      window.__tsInsertLane = lane;
      if (typeof window.addStoryNode === 'function') window.addStoryNode(kind === 'node' ? 'dialogue' : kind);
      return;
    }
    if (kind === 'background' || kind === 'character') {
      if (typeof window.openMediaTrackModal === 'function') {
        window.__tsWantLane = lane;
        window.openMediaTrackModal(kind);
        var sel = document.getElementById('mediaStartSelect');
        if (sel && sel.options.length) sel.value = String(Math.min(tsSel, sel.options.length - 1));
      }
      return;
    }
    if (kind === 'bgm' || kind === 'sfx') {
      if (typeof window.openAudioTrackModal === 'function') {
        window.__tsWantLane = lane;
        window.openAudioTrackModal(kind);
        var asel = document.getElementById('audioStartSelect');
        if (asel && asel.options.length) asel.value = String(Math.min(tsSel, asel.options.length - 1));
      }
    }
  }

  function applyDrop(kind, id, lane, col) {
    var c = ch();
    if (!c) return;
    if (kind === 'node') {
      var from = (c.nodes || []).findIndex(function (n) { return n.id === id; });
      if (from < 0) return;
      var node = c.nodes.splice(from, 1)[0];
      node.lane = lane;
      var to = Math.max(0, Math.min(c.nodes.length, col));
      c.nodes.splice(to, 0, node);
    } else {
      var item = arrOf(kind).find(function (x) { return String(x.id) === String(id); });
      if (!item) return;
      item.startIndex = Math.max(0, col);
      item.lane = lane;
    }
    tsSel = Math.max(0, Math.min((c.nodes || []).length - 1, col));
    refresh();
    try { window.persistStory(false); } catch (e) { }
  }

  function killClip(kind, id) {
    var c = ch();
    if (!c) return;
    if (kind === 'node') {
      if (typeof window.removeStoryNode === 'function') window.removeStoryNode(id);
      return;
    }
    var arr = arrOf(kind);
    var idx = arr.findIndex(function (x) { return String(x.id) === String(id); });
    if (idx < 0) return;
    arr.splice(idx, 1);
    refresh();
    try { window.persistStory(false); } catch (e) { }
  }

  function openMenu(lane, anchor) {
    var menu = document.getElementById('tsMenu');
    menu.innerHTML =
      '<button type="button" data-add-kind="node" data-lane="' + lane + '">💬 台词节点</button>' +
      '<button type="button" data-add-kind="narration" data-lane="' + lane + '">📖 旁白节点</button>' +
      '<button type="button" data-add-kind="choice" data-lane="' + lane + '">🔀 互动选项</button>' +
      '<div class="sep"></div>' +
      '<button type="button" data-add-kind="background" data-lane="' + lane + '">🖼 背景节点</button>' +
      '<button type="button" data-add-kind="character" data-lane="' + lane + '">👤 人物节点</button>' +
      '<button type="button" data-add-kind="bgm" data-lane="' + lane + '">♫ 音乐节点</button>' +
      '<button type="button" data-add-kind="sfx" data-lane="' + lane + '">⚡ 音效节点</button>';
    var r = anchor.getBoundingClientRect();
    menu.style.left = Math.min(window.innerWidth - 170, r.left) + 'px';
    menu.style.top = Math.min(window.innerHeight - 260, r.bottom + 4) + 'px';
    menu.classList.add('on');
  }

  function open() {
    mount();
    installStyle();
    var el = document.getElementById('tsStudio');
    el.classList.add('on');
    document.querySelector('.story-main') && document.querySelector('.story-main').classList.add('ts-focus');
    var btn = document.getElementById('tsToggleBtn');
    if (btn) btn.textContent = '✕ 退出时间线视图';
    refresh();
  }
  function close() {
    var el = document.getElementById('tsStudio');
    if (el) el.classList.remove('on');
    stopPlay();
    document.querySelector('.story-main') && document.querySelector('.story-main').classList.remove('ts-focus');
    var btn = document.getElementById('tsToggleBtn');
    if (btn) btn.textContent = '▦ 时间线视图';
  }
  function toggle() {
    var el = document.getElementById('tsStudio');
    if (el && el.classList.contains('on')) close(); else open();
  }

  function refresh() {
    var c = ch();
    if (!c) return;
    var selCh = document.getElementById('tsChSel');
    if (selCh) {
      var all = (window.__sf && window.__sf.story() ? window.__sf.story().chapters : []) || [];
      selCh.innerHTML = all.map(function (x) { return '<option value="' + esc(x.id) + '">' + esc(x.title) + '</option>'; }).join('');
      selCh.value = c.id;
      selCh.style.display = all.length > 1 ? '' : 'none';
      if (!selCh.__bound) {
        selCh.__bound = 1;
        selCh.addEventListener('change', function () {
          tsSel = 0;
          if (window.__sf && window.__sf.setChapter) window.__sf.setChapter(this.value);
          setTimeout(refresh, 30);
        });
      }
    }
    var meta = document.getElementById('tsTitleMeta');
    if (meta) meta.textContent = '· ' + (c.title || '未命名章节') + ' · ' + ((c.nodes || []).length) + ' 幕';
    if (!(c.nodes || []).length) {
      document.getElementById('tsGrid').innerHTML = '<div style="padding:26px;font-size:13px;color:#7b8a9c">这一章还没有任何节点。点上方的「轨道 ＋」插入一个台词节点开始。</div>';
      document.getElementById('tsStage').innerHTML = '';
      document.getElementById('tsSideBody').innerHTML = '<dt>提示</dt><dd>没有节点就没有「幕」</dd>';
      return;
    }
    build(c);
    select(tsSel, true);
  }

  function build(c) {
    var grid = document.getElementById('tsGrid');
    if (!grid) return;
    var nodes = c.nodes || [];
    var N = nodes.length;
    var clips = collectClips(c);
    var L = laneCount(clips);
    var html = '';

    // 幕号行
    html += '<div class="ts-lane head"><div class="ts-lab"><b>幕</b><small>每列一幕</small></div>';
    for (var i = 0; i < N; i++) {
      html += '<div class="ts-cell ts-headcell" data-col="' + i + '"><b>' + String(i + 1).padStart(2, '0') + '</b><span>' + esc(nodeTypeName(nodes[i] && nodes[i].type)) + '</span></div>';
    }
    html += '</div>';

    // 通用轨道：一轨一行，标签固定、节点区横向滚动
    for (var lane = 0; lane < L; lane++) {
      var inLane = clips.filter(function (x) { return x.lane === lane; }).length;
      html += '<div class="ts-lane"><div class="ts-lab"><b>轨道 ' + (lane + 1) + '</b><small>' + inLane + ' 个节点</small><button type="button" data-lane-add="' + lane + '" title="在这一轨道插入节点">＋</button></div>';
      for (var col = 0; col < N; col++) {
        html += '<div class="ts-cell" data-lane="' + lane + '" data-col="' + col + '">' + cellHtml(clips, lane, col) + '</div>';
      }
      html += '</div>';
    }

    grid.innerHTML = html;
    var tm = document.getElementById('tsTrackMeta');
    if (tm) tm.textContent = '· ' + L + ' 条轨道（类型自动识别：' + N + ' 幕 / ' + clips.filter(function (x) { return x.kind !== 'node'; }).length + ' 个素材节点）';
  }

  function cellHtml(clips, lane, col) {
    var here = clips.filter(function (x) { return x.lane === lane && covers(x, col); });
    if (!here.length) return '';
    var oneClip = function (x) {
      var isStart = col === x.start;
      var meta = KIND_META[x.kind];
      var body = '', btns = '';
      if (x.kind === 'node') {
        var n = x.ref;
        var speaker = n.speaker || nodeTypeName(n.type);
        var text = (n.text || n.title || '').replace(/\s+/g, ' ');
        body = '<i class="k">' + meta.icon + '</i><b>' + esc(speaker) + '</b><span class="tx">' + esc(text.slice(0, 30)) + '</span>';
        btns = '<button type="button" class="ed" data-node="' + esc(n.id) + '" title="编辑节点">✎</button>' +
          '<button type="button" class="x" data-kill="node|' + esc(n.id) + '">×</button>';
        return '<div class="clip node ' + esc(n.type || '') + '" draggable="true" data-clip="node|' + esc(n.id) + '">' + body + btns + '</div>';
      }
      if (x.kind === 'background') {
        var sc = sceneOf(x.ref.assetId);
        var url = sceneUrl(sc);
        if (!isStart) {
          return '<div class="clip bg cont" draggable="true" data-clip="background|' + esc(x.id) + '" title="' + esc(sc ? sc.name : '背景') + '"><i class="k">' + meta.icon + '</i></div>';
        }
        body = '<i class="k">' + meta.icon + '</i>' + (url ? '<img src="' + esc(url) + '" alt="">' : '') +
          '<b>' + esc(sc ? (sc.name || '场景') : '素材丢失') + '</b>';
      } else if (x.kind === 'character') {
        var p = charOf(x.ref.assetId);
        body = (p && p.portrait ? '<img src="' + esc(p.portrait) + '" alt="">' : '<i class="k">' + meta.icon + '</i>') +
          (isStart ? '<b>' + esc(p ? (p.name || '角色') : '素材丢失') + '</b>' : '');
        if (!isStart) {
          return '<div class="clip ch cont" draggable="true" data-clip="character|' + esc(x.id) + '" title="' + esc(p ? (p.name || '角色') : '角色') + '">' + body + '</div>';
        }
      } else {
        var nm = x.ref.action === 'stop' ? '停止' : (x.ref.name || x.ref.fileName || '音频');
        body = '<i class="k">' + meta.icon + '</i><b>' + esc(nm) + '</b>';
      }
      btns = '<button type="button" class="x" data-kill="' + x.kind + '|' + esc(x.id) + '">×</button>';
      return '<div class="clip ' + meta.cls + '" draggable="true" data-clip="' + x.kind + '|' + esc(x.id) + '">' + body + btns + '</div>';
    };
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

  function select(col, silent) {
    var c = ch();
    if (!c) return;
    var N = (c.nodes || []).length;
    if (!N) return;
    tsSel = Math.max(0, Math.min(N - 1, col));
    if (tsTimer && !silent) stopPlay();
    document.querySelectorAll('#tsGrid .ts-on').forEach(function (el) { el.classList.remove('ts-on'); });
    document.querySelectorAll('#tsGrid [data-col="' + tsSel + '"]').forEach(function (el) { el.classList.add('ts-on'); });
    var label = document.getElementById('tsBeatLabel');
    if (label) label.textContent = '第 ' + (tsSel + 1) + ' 幕 / 共 ' + N + ' 幕';
    renderPreview(c);
    var scroller = document.getElementById('tsScroll');
    var head = document.querySelector('#tsGrid .ts-headcell[data-col="' + tsSel + '"]');
    if (scroller && head) {
      var sr = scroller.getBoundingClientRect(), hr = head.getBoundingClientRect();
      var target = scroller.scrollLeft + (hr.left - sr.left) - 96 - (scroller.clientWidth - 96) / 2 + CELL_W / 2;
      scroller.scrollLeft = Math.max(0, target);
    }
  }

  function compose(c, idx) {
    var clips = collectClips(c).filter(function (x) { return covers(x, idx); });
    var bg = null, chars = [], music = null, sfx = [];
    clips.forEach(function (x) {
      if (x.kind === 'background') bg = x;
      else if (x.kind === 'character') chars.push(x);
      else if (x.kind === 'bgm') music = x;
      else if (x.kind === 'sfx') sfx.push(x);
    });
    return { node: (c.nodes || [])[idx], bg: bg, chars: chars, music: music, sfx: sfx };
  }

  function renderPreview(c) {
    var stage = document.getElementById('tsStage');
    var side = document.getElementById('tsSideBody');
    if (!stage) return;
    var info = compose(c, tsSel);
    var node = info.node || {};
    var sc = info.bg ? sceneOf(info.bg.ref.assetId) : (node.sceneId ? sceneOf(node.sceneId) : null);
    var url = sceneUrl(sc);

    var bgHtml = url
      ? '<div class="ts-bg"><img src="' + esc(url) + '" alt=""></div>'
      : '<div class="ts-bg"><div class="ts-bg-missing">场景：' + esc(sc ? sc.name : (node.sceneId ? '未找到素材' : '本幕没有背景节点')) + ' · 暂无背景图</div></div>';

    var charsHtml = '<div class="ts-chars">' + info.chars.map(function (x) {
      var p = charOf(x.ref.assetId);
      if (!p || !p.portrait) return '';
      var talking = (node.speaker && String(node.speaker) === String(p.name)) ? ' class="talking"' : '';
      return '<img src="' + esc(p.portrait) + '" alt=""' + talking + '>';
    }).join('') + '</div>';

    var speaker = node.speaker || (node.type === 'narration' ? '旁白' : '');
    var text = node.text || node.title || '';
    var opts = (node.type === 'choice' && (node.choices || []).length)
      ? '<div class="opts">' + node.choices.map(function (o) { return '<span>' + esc(o.text || '选项') + '</span>'; }).join('') + '</div>'
      : '';
    var dlg = '<div class="ts-dialogue"><b>' + esc(speaker || nodeTypeName(node.type)) + '</b><p>' + esc(text) + '</p>' + opts + '</div>';

    stage.innerHTML = bgHtml + charsHtml + dlg;
    stage.dataset.col = tsSel;

    if (side) {
      var names = info.chars.map(function (x) {
        var p = charOf(x.ref.assetId);
        return p ? (p.name || '角色') : '素材丢失';
      });
      var musicText = info.music ? ('♫ ' + (info.music.ref.action === 'stop' ? '停止音乐' : (info.music.ref.name || '音乐'))) : '（这一幕没有音乐节点）';
      var sfxText = info.sfx.length ? info.sfx.map(function (x) { return '⚡ ' + (x.ref.name || '音效'); }).join('、') : '（无）';
      side.innerHTML =
        '<dt>幕</dt><dd>第 ' + (tsSel + 1) + ' 幕 · ' + esc(nodeTypeName(node.type)) + '</dd>' +
        '<dt>节点</dt><dd>' + esc(node.title || '未命名') + '</dd>' +
        '<dt>说话人</dt><dd>' + esc(node.speaker || '—') + '</dd>' +
        '<dt>背景</dt><dd>' + esc(sc ? sc.name : '未设置') + '</dd>' +
        '<dt>登场人物</dt><dd>' + (names.length ? '<div class="ts-tags">' + names.map(function (n) { return '<span>' + esc(n) + '</span>'; }).join('') + '</div>' : '—') + '</dd>' +
        '<dt>音乐</dt><dd>' + esc(musicText) + '</dd>' +
        '<dt>音效</dt><dd>' + esc(sfxText) + '</dd>' +
        '<dt>台词</dt><dd>' + esc(text || '—') + '</dd>';
    }
  }

  function play() {
    var c = ch();
    if (!c || !(c.nodes || []).length) return;
    var btn = document.querySelector('[data-ts="play"]');
    if (btn) btn.textContent = '⏸ 暂停';
    tsTimer = setInterval(function () {
      var N = (ch().nodes || []).length;
      if (tsSel >= N - 1) { stopPlay(); return; }
      select(tsSel + 1, true);
    }, 1500);
  }
  function stopPlay() {
    if (tsTimer) clearInterval(tsTimer);
    tsTimer = null;
    var btn = document.querySelector('[data-ts="play"]');
    if (btn) btn.textContent = '▶ 播放';
  }
  function tryFromHere() {
    var c = ch();
    var story = window.__sf && window.__sf.story();
    var work = window.__sf && window.__sf.work();
    if (!c || !story || !work) return;
    try {
      if (typeof window.persistStory === 'function') window.persistStory(false);
      if (typeof window.startPlayer === 'function') window.startPlayer(work, story, c.id, tsSel);
    } catch (e) { if (typeof window.toast === 'function') window.toast('无法启动试玩：' + e.message); }
  }

  // 试玩时点画面任意处 = 点「继续」
  document.addEventListener('click', function (e) {
    var stage = e.target.closest && e.target.closest('.player-stage');
    if (!stage) return;
    if (e.target.closest('button')) return;
    var controls = document.getElementById('playerControls');
    if (!controls || controls.style.display === 'none') return;
    var btn = [].slice.call(controls.querySelectorAll('button')).filter(function (b) {
      return b.textContent.indexOf('继续') >= 0;
    })[0];
    if (btn) { e.stopPropagation(); btn.click(); }
  }, true);

  window.__tsToggle = toggle;
  window.__tsOpen = open;
  window.__tsClose = close;

  // 挂到编辑器渲染流程：每次重绘后刷新剪辑台 & 保证开关按钮存在
  var origRender = window.renderStoryEditor;
  window.renderStoryEditor = function () {
    var r = origRender.apply(this, arguments);
    var host = document.querySelector('.story-main-head');
    if (host && !document.getElementById('tsToggleBtn')) {
      var b = document.createElement('button');
      b.id = 'tsToggleBtn';
      b.type = 'button';
      b.textContent = '▦ 时间线视图';
      b.style.cssText = 'margin-left:8px;border:1px solid #d8e2f0;background:#fff;border-radius:8px;padding:6px 10px;font-size:12px;color:#33445c;cursor:pointer';
      b.onclick = toggle;
      host.appendChild(b);
    }
    if (document.getElementById('tsStudio') && document.getElementById('tsStudio').classList.contains('on')) refresh();
    return r;
  };
})();
