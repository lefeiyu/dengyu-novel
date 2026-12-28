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
  var SLOT_PCT = { left: 20, midleft: 34, center: 50, midright: 66, right: 80 };
  var SLOT_ORDER = ['left', 'midleft', 'center', 'midright', 'right'];
  var SLOT_LABEL = { '': '自动', left: '左', midleft: '中左', center: '中', midright: '中右', right: '右' };
  var SLOT_CYCLE = ['', 'left', 'midleft', 'center', 'midright', 'right'];

  function autoSlots(n) {
    if (n <= 1) return ['center'];
    if (n === 2) return ['left', 'right'];
    return ['left', 'center', 'right'];
  }

  /** 按站位排版登场立绘：显式 slot 优先，其余按人数自动分配左/中/右，最多 5 个上镜 */
  function placeChars(items, speakerName, charLookup) {
    var explicit = [], rest = [];
    (items || []).forEach(function (t) {
      if (t && t.slot && SLOT_PCT[t.slot] != null) explicit.push(t); else rest.push(t);
    });
    var used = {}, out = [];
    explicit.forEach(function (t) {
      if (used[t.slot]) { rest.push(t); return; }
      used[t.slot] = 1;
      out.push({ t: t, slot: t.slot });
    });
    var total = out.length + rest.length;
    var autoCap = Math.max(1, 3 - out.length);
    autoSlots(Math.min(total, 3)).forEach(function (s2) {
      if (!rest.length || used[s2] || autoCap <= 0) return;
      used[s2] = 1;
      autoCap -= 1;
      out.push({ t: rest.shift(), slot: s2 });
    });
    var bt = Math.min(out.length, 3);
    var height = bt <= 1 ? 84 : bt === 2 ? 74 : 64;
    var placed = out.map(function (x) {
      var c = charLookup(x.t.assetId) || {};
      return {
        item: x.t, slot: x.slot, pct: SLOT_PCT[x.slot], height: height,
        portrait: c.portrait || '', name: c.name || '角色',
        speaking: !!(speakerName && String(speakerName) === String(c.name))
      };
    });
    placed.sort(function (a, b) { return a.pct - b.pct; });
    return { placed: placed, hidden: rest.length };
  }

  window.__sfPlaceChars = function (items, node, characters) {
    var lookup = function (id) {
      return (characters || []).find(function (x) { return String(x.id) === String(id); });
    };
    return placeChars(items, node && node.speaker, lookup).placed;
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
      '.ts-chars{position:absolute;inset:0;pointer-events:none}',
      '.ts-char{position:absolute;bottom:27%;transform:translateX(-50%);display:flex;align-items:flex-end;justify-content:center;transition:left .25s ease,height .25s ease}',
      '.ts-char img{height:100%;object-fit:contain;filter:drop-shadow(0 8px 16px rgba(0,0,0,.45));opacity:.88}',
      '.ts-char.talking img{opacity:1;filter:drop-shadow(0 0 16px rgba(140,200,255,.72))}',
      '.ts-char-more{position:absolute;right:10px;top:10px;font-size:10px;color:#cfe0f5;background:rgba(12,18,28,.62);border-radius:999px;padding:2px 8px}',
      '.clip .slotb{margin-left:auto;border:1px solid #e7b9c9;background:#fff;border-radius:999px;font-size:9px;line-height:1;padding:2px 5px;color:#a6546f;cursor:pointer}',
      '.clip .slotb:hover{background:#ffe7ef}',
      '#playerCharacters{display:block!important;padding:0!important}',
      '.player-char-slot{position:absolute;bottom:0;transform:translateX(-50%);display:flex;align-items:flex-end;justify-content:center;transition:left .25s ease,height .25s ease}',
      '.player-char-slot img{height:100%;max-width:none;width:auto;object-fit:contain;object-position:bottom center;filter:drop-shadow(0 8px 20px rgba(0,0,0,.5))}',
      '.player-char-slot:not(.speaking){filter:brightness(.72) saturate(.88)}',
      '.player-char-slot.speaking{filter:drop-shadow(0 0 18px rgba(140,200,255,.5))}',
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
      '.clip{touch-action:none}',
      '.ts-headcell{position:relative;padding-right:20px}',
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
      '.ts-ghost{position:fixed;z-index:2000;pointer-events:none;display:none;align-items:center;gap:6px;padding:6px 11px;border-radius:8px;background:#fff;border:1px solid #2f6ef0;color:#2b3a4d;font-size:12px;box-shadow:0 10px 24px rgba(20,40,80,.25);opacity:.95}',
      '.ts-ghost.on{display:flex}',
      '.ts-ghostcell{outline:2px dashed #2f6ef0;outline-offset:-2px;background:#e9f1ff!important}',
      '.ts-ctx{position:fixed;z-index:2001;background:#fff;border:1px solid #dfe8f4;border-radius:10px;box-shadow:0 12px 28px rgba(26,42,66,.2);padding:4px;min-width:152px;display:none}',
      '.ts-ctx.on{display:block}',
      '.ts-ctx button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:7px 10px;border-radius:7px;font-size:12px;color:#33445c;cursor:pointer}',
      '.ts-ctx button:hover{background:#f1f6fe}',
      '.ts-ctx button.off{color:#c0cad6;cursor:default;background:transparent}',
      '.ts-prop{position:fixed;z-index:2002;right:24px;top:96px;width:308px;background:#fff;border:1px solid #dfe8f4;border-radius:12px;box-shadow:0 16px 40px rgba(26,42,66,.22);padding:12px 14px;display:none}',
      '.ts-prop.on{display:block}',
      '.ts-prop-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:9px}',
      '.ts-prop-head b{font-size:13px;color:#1f2a37}',
      '.ts-prop-head button{border:0;background:#f2f6fd;border-radius:6px;width:22px;height:22px;cursor:pointer;color:#5c6c80}',
      '.ts-prop dl{margin:0;display:grid;grid-template-columns:64px 1fr;gap:7px 10px;font-size:12px}',
      '.ts-prop dt{color:#8a97a8}',
      '.ts-prop dd{margin:0;color:#2b3a4d;line-height:1.5;word-break:break-word}',
      '.ts-addlane-wrap{display:flex;padding:3px 0 8px}',
      '.ts-addlane{border:1px dashed #c6d8f0;background:#f8fbff;color:#4a5b70;border-radius:8px;padding:8px 13px;font-size:12px;cursor:pointer}',
      '.ts-addlane:hover{background:#eaf2ff;border-color:#9ec0ea}',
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
      var nodeCol = (n.timelineCol === 0 || n.timelineCol) ? Math.max(0, Number(n.timelineCol) || 0) : i;
      out.push({ kind: 'node', id: n.id, start: nodeCol, dur: 1, lane: Number.isFinite(Number(n.lane)) && n.lane !== null && n.lane !== '' ? Number(n.lane) : 0, ref: n });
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
    return Math.max(1, max + 1);
  }
  function columnCount(c, clips) {
    var max = 0;
    clips.forEach(function (x) { max = Math.max(max, x.start + Math.max(1, x.dur)); });
    return Math.max(1, Number(c.timelineColumnCount) || 0, max);
  }
  function sortNodesByTimeline(c) {
    (c.nodes || []).forEach(function (n, i) {
      if (!(n.timelineCol === 0 || n.timelineCol)) n.timelineCol = i;
    });
    c.nodes.sort(function (a, b) {
      var d = Number(a.timelineCol) - Number(b.timelineCol);
      return d || 0;
    });
    c.nodes.forEach(function (n, i) { n.order = i; });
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
      '<button type="button" class="primary" data-ts="addnode">＋ 添加节点</button>' +
      '<button type="button" data-addlane="1">＋ 添加轨道</button>' +
      '<button type="button" data-addcol="1">＋ 添加幕</button>' +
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
      '<div class="ts-tracks-head"><b>轨道</b><span id="tsTrackMeta"></span><span class="hint">点任意一格 = 跳到那一幕　·　拖动任意节点 = 换轨道/换幕　·　＋添加幕/轨道　·　×删除幕/轨道</span></div>' +
      '<div class="ts-scroll" id="tsScroll"><div class="ts-grid" id="tsGrid"></div></div>' +
      '<div class="ts-menu" id="tsMenu"></div>' +
      '<div class="ts-ghost" id="tsGhost"></div>' +
      '<div class="ts-ctx" id="tsCtx"></div>' +
      '<div class="ts-prop" id="tsProp"></div>';
    document.body.appendChild(wrap);

    wrap.addEventListener('click', function (e) {
      var cb = e.target.closest('#tsCtx button');
      if (cb) {
        e.stopPropagation();
        runCtx(cb.getAttribute('data-cmd'));
        document.getElementById('tsCtx').classList.remove('on');
        return;
      }
      if (e.target.closest('#tsProp [data-prop-close]')) { hideProp(); return; }
      if (e.target.closest('[data-addlane]')) { addLane(); return; }
      var delLaneBtn = e.target.closest('[data-lane-delete]');
      if (delLaneBtn) { e.stopPropagation(); deleteLane(Number(delLaneBtn.getAttribute('data-lane-delete'))); return; }
      var delColBtn = e.target.closest('[data-col-delete]');
      if (delColBtn) { e.stopPropagation(); deleteColumn(Number(delColBtn.getAttribute('data-col-delete'))); return; }
      if (e.target.closest('[data-addcol]')) { addColumn(); return; }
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
      var sb = e.target.closest('.slotb');
      if (sb) {
        e.stopPropagation();
        var sp = sb.getAttribute('data-slot').split('|');
        var item = arrOf(sp[0]).find(function (x) { return String(x.id) === String(sp[1]); });
        if (!item) return;
        var cur = (item.slot && SLOT_PCT[item.slot] != null) ? item.slot : '';
        var next = SLOT_CYCLE[(SLOT_CYCLE.indexOf(cur) + 1) % SLOT_CYCLE.length];
        if (next) item.slot = next; else delete item.slot;
        refresh();
        try { window.persistStory(false); } catch (err) { }
        return;
      }
      var b = e.target.closest('[data-ts]');
      if (b) {
        var act = b.getAttribute('data-ts');
        if (act === 'addnode') { openMenu(b); return; }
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
      if (lab) { openMenu(lab); return; }
      var cell = e.target.closest('[data-col]');
      if (cell && !e.target.closest('.clip')) select(Number(cell.getAttribute('data-col')));
    });

    // 菜单
    document.getElementById('tsMenu').addEventListener('click', function (e) {
      var b = e.target.closest('[data-add-kind]');
      if (!b) return;
      document.getElementById('tsMenu').classList.remove('on');
      startGhost(b.getAttribute('data-add-kind'));
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#tsMenu') && !e.target.closest('[data-lane-add]') && !e.target.closest('[data-ts="addnode"]')) document.getElementById('tsMenu').classList.remove('on');
    });

    // 可靠的指针拖动：同时支持鼠标/触控笔，避免原生 HTML5 拖动在按钮、图片和窄片段上失灵
    var pointerDrag = null;
    wrap.addEventListener('pointerdown', function (e) {
      var clip = e.target.closest('.clip[data-clip]');
      if (!clip || e.target.closest('button')) return;
      pointerDrag = { raw: clip.getAttribute('data-clip'), x: e.clientX, y: e.clientY, started: false };
    });
    document.addEventListener('pointermove', function (e) {
      if (!pointerDrag) return;
      if (!pointerDrag.started && Math.hypot(e.clientX - pointerDrag.x, e.clientY - pointerDrag.y) < 7) return;
      pointerDrag.started = true;
      var target = document.elementFromPoint(e.clientX, e.clientY);
      var cell = target && target.closest ? target.closest('#tsGrid [data-lane][data-col]') : null;
      document.querySelectorAll('#tsGrid .ts-over').forEach(function (el) { if (el !== cell) el.classList.remove('ts-over'); });
      if (cell) cell.classList.add('ts-over');
      e.preventDefault();
    });
    document.addEventListener('pointerup', function (e) {
      if (!pointerDrag) return;
      var drag = pointerDrag; pointerDrag = null;
      if (!drag.started) return;
      var target = document.elementFromPoint(e.clientX, e.clientY);
      var cell = target && target.closest ? target.closest('#tsGrid [data-lane][data-col]') : null;
      document.querySelectorAll('#tsGrid .ts-over').forEach(function (el) { el.classList.remove('ts-over'); });
      if (cell) {
        var p = drag.raw.split('|');
        applyDrop(p[0], p[1], Number(cell.getAttribute('data-lane')), Number(cell.getAttribute('data-col')));
      }
    });
    // 片段拖动（保留 HTML5 兼容）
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

    // 右键菜单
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

  var pendingKind = null;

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
    var base = Math.max(Number(c.laneCount) || 0, laneCount(collectClips(c)));
    c.laneCount = base + 1;
    refresh();
    try { window.persistStory(false); } catch (e) { }
    if (typeof window.toast === 'function') window.toast('已新增轨道 ' + c.laneCount);
  }
  function deleteLane(lane) {
    var c = ch();
    if (!c) return;
    var clips = collectClips(c);
    var L = Math.max(Number(c.laneCount) || 0, laneCount(clips));
    if (L <= 1) { if (window.toast) window.toast('至少保留一条轨道'); return; }
    if (!window.confirm('删除轨道 ' + (lane + 1) + '？该轨道上的节点会并入相邻轨道，其他轨道自动上移。')) return;
    var remap = function (obj) {
      var v = Number(obj.lane) || 0;
      if (v === lane) obj.lane = Math.max(0, lane - 1);
      else if (v > lane) obj.lane = v - 1;
    };
    (c.nodes || []).forEach(remap);
    ['backgroundTracks','characterTracks','bgmTracks','sfxTracks'].forEach(function (k) { (c[k] || []).forEach(remap); });
    c.laneCount = Math.max(1, L - 1);
    refresh();
    try { window.persistStory(false); } catch (e) { }
  }
  function addColumn() {
    var c = ch();
    if (!c) return;
    var n = columnCount(c, collectClips(c));
    c.timelineColumnCount = n + 1;
    tsSel = n;
    refresh();
    try { window.persistStory(false); } catch (e) { }
    if (window.toast) window.toast('已添加第 ' + (n + 1) + ' 幕空白列');
  }
  function deleteColumn(col) {
    var c = ch();
    if (!c) return;
    var n = columnCount(c, collectClips(c));
    if (n <= 1) { if (window.toast) window.toast('至少保留一幕'); return; }
    if (!window.confirm('删除第 ' + (col + 1) + ' 幕？该幕内容将并入前一幕（第一幕则并入新的第一幕），后续幕次左移。')) return;
    var target = Math.max(0, col - 1);
    (c.nodes || []).forEach(function (x) {
      var v = (x.timelineCol === 0 || x.timelineCol) ? Number(x.timelineCol) : (c.nodes.indexOf(x));
      if (v === col) x.timelineCol = target;
      else if (v > col) x.timelineCol = v - 1;
    });
    ['backgroundTracks','characterTracks','bgmTracks','sfxTracks'].forEach(function (k) {
      (c[k] || []).forEach(function (x) {
        var v = Number(x.startIndex) || 0;
        var dur = Math.max(1, Number(x.duration) || 1);
        if (v === col) x.startIndex = target;
        else if (v > col) x.startIndex = v - 1;
        else if (v < col && v + dur > col) x.duration = Math.max(1, dur - 1);
      });
    });
    c.timelineColumnCount = Math.max(1, n - 1);
    sortNodesByTimeline(c);
    tsSel = Math.max(0, Math.min(c.timelineColumnCount - 1, target));
    refresh();
    try { window.persistStory(false); } catch (e) { }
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
    ctxXY = { x: x, y: y };
  }

  var ctxXY = { x: 120, y: 120 };

  function runCtx(cmd) {
    var p = (cmd || '').split('|');
    if (p[0] === 'del') killClip(p[1], p[2]);
    else if (p[0] === 'prop') showProp(p[1], p[2], ctxXY.x, ctxXY.y);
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

  function showProp(kind, id, mx, my) {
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
      var beat = idx >= 0 ? ((cc.nodes[idx].timelineCol === 0 || cc.nodes[idx].timelineCol) ? Number(cc.nodes[idx].timelineCol) : idx) : 0;
      beatTxt = '第 ' + (beat + 1) + ' 幕（占 1 幕）';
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
    var pw = 332, ph = 240;
    var lx = (mx == null ? 120 : mx) - pw - 10;
    if (lx < 10) lx = Math.min(window.innerWidth - pw - 10, (mx || 120) + 16);
    var ly = (my == null ? 120 : my) - 30;
    ly = Math.max(70, Math.min(window.innerHeight - ph, ly));
    box.style.left = lx + 'px';
    box.style.top = ly + 'px';
    box.style.right = 'auto';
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

  function applyDrop(kind, id, lane, col) {
    var c = ch();
    if (!c) return;
    col = Math.max(0, Number(col) || 0);
    lane = Math.max(0, Number(lane) || 0);
    if (kind === 'node') {
      var node = (c.nodes || []).find(function (n) { return String(n.id) === String(id); });
      if (!node) return;
      node.timelineCol = col;
      node.lane = lane;
      c.timelineColumnCount = Math.max(columnCount(c, collectClips(c)), col + 1);
      sortNodesByTimeline(c);
    } else {
      var item = arrOf(kind).find(function (x) { return String(x.id) === String(id); });
      if (!item) return;
      item.startIndex = col;
      item.lane = lane;
      c.timelineColumnCount = Math.max(columnCount(c, collectClips(c)), col + Math.max(1, Number(item.duration) || 1));
    }
    tsSel = col;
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
    sortNodesByTimeline(c);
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
    var totalCols = columnCount(c, collectClips(c));
    c.timelineColumnCount = totalCols;
    if (meta) meta.textContent = '· ' + (c.title || '未命名章节') + ' · ' + totalCols + ' 幕';
    if (!(c.nodes || []).length && !collectClips(c).length && !(Number(c.timelineColumnCount) > 0)) {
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
    var clips = collectClips(c);
    var N = columnCount(c, clips);
    var L = Math.max(1, Number(c.laneCount) || 0, laneCount(clips));
    var html = '';

    // 幕号行
    html += '<div class="ts-lane head"><div class="ts-lab"><b>幕</b><small>每列一幕</small></div>';
    for (var i = 0; i < N; i++) {
      var colNodes = nodes.filter(function (n, ni) { var v = (n.timelineCol === 0 || n.timelineCol) ? Number(n.timelineCol) : ni; return v === i; });
      var colLabel = colNodes.length ? nodeTypeName(colNodes[0].type) + (colNodes.length > 1 ? ' +' + (colNodes.length - 1) : '') : '空白幕';
      html += '<div class="ts-cell ts-headcell" data-col="' + i + '"><b>' + String(i + 1).padStart(2, '0') + '</b><span>' + esc(colLabel) + '</span><button type="button" data-col-delete="' + i + '" title="删除这一幕" style="position:absolute;right:3px;top:2px;border:0;background:transparent;color:#9aa8bb;cursor:pointer">×</button></div>';
    }
    html += '</div>';

    // 通用轨道：一轨一行，标签固定、节点区横向滚动
    for (var lane = 0; lane < L; lane++) {
      var inLane = clips.filter(function (x) { return x.lane === lane; }).length;
      html += '<div class="ts-lane"><div class="ts-lab"><b>轨道 ' + (lane + 1) + '</b><small>' + inLane + ' 个节点</small><div style="display:flex;gap:4px"><button type="button" data-lane-add="' + lane + '" title="在这一轨道插入节点">＋</button><button type="button" data-lane-delete="' + lane + '" title="删除这一轨道">−</button></div></div>';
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
        return '<div class="clip node ' + esc(n.type || '') + '" draggable="false" data-clip="node|' + esc(n.id) + '">' + body + btns + '</div>';
      }
      if (x.kind === 'background') {
        var sc = sceneOf(x.ref.assetId);
        var url = sceneUrl(sc);
        if (!isStart) {
          return '<div class="clip bg cont" draggable="false" data-clip="background|' + esc(x.id) + '" title="' + esc(sc ? sc.name : '背景') + '"><i class="k">' + meta.icon + '</i></div>';
        }
        body = '<i class="k">' + meta.icon + '</i>' + (url ? '<img src="' + esc(url) + '" alt="">' : '') +
          '<b>' + esc(sc ? (sc.name || '场景') : '素材丢失') + '</b>';
      } else if (x.kind === 'character') {
        var p = charOf(x.ref.assetId);
        body = (p && p.portrait ? '<img src="' + esc(p.portrait) + '" alt="">' : '<i class="k">' + meta.icon + '</i>') +
          (isStart ? '<b>' + esc(p ? (p.name || '角色') : '素材丢失') + '</b>' : '') +
          (isStart ? '<button type="button" class="slotb" data-slot="character|' + esc(x.id) + '" title="点击切换站位：自动 → 左 → 中左 → 中 → 中右 → 右">' + SLOT_LABEL[x.ref.slot || ''] + '</button>' : '');
        if (!isStart) {
          return '<div class="clip ch cont" draggable="false" data-clip="character|' + esc(x.id) + '" title="' + esc(p ? (p.name || '角色') : '角色') + '">' + body + '</div>';
        }
      } else {
        var nm = x.ref.action === 'stop' ? '停止' : (x.ref.name || x.ref.fileName || '音频');
        body = '<i class="k">' + meta.icon + '</i><b>' + esc(nm) + '</b>';
      }
      btns = '<button type="button" class="x" data-kill="' + x.kind + '|' + esc(x.id) + '">×</button>';
      return '<div class="clip ' + meta.cls + '" draggable="false" data-clip="' + x.kind + '|' + esc(x.id) + '">' + body + btns + '</div>';
    };
    // 不折叠超过 4 个的片段：每个节点都必须有独立可拖拽的命中区域。
    return here.map(oneClip).join('');
  }

  function select(col, silent) {
    var c = ch();
    if (!c) return;
    var N = columnCount(c, collectClips(c));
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
    var node = (c.nodes || []).find(function (n, i) { var v = (n.timelineCol === 0 || n.timelineCol) ? Number(n.timelineCol) : i; return v === idx; }) || {};
    return { node: node, bg: bg, chars: chars, music: music, sfx: sfx };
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

    var laid = placeChars(info.chars.map(function (x) { return x.ref; }), node.speaker, charOf);
    var charsHtml = '<div class="ts-chars">' + laid.placed.map(function (p) {
      if (!p.portrait) return '';
      return '<div class="ts-char' + (p.speaking ? ' talking' : '') + '" style="left:' + p.pct + '%;height:' + p.height + '%"><img src="' + esc(p.portrait) + '" alt="' + esc(p.name) + '"></div>';
    }).join('') + (laid.hidden ? '<span class="ts-char-more">另有 ' + laid.hidden + ' 人未上镜</span>' : '') + '</div>';

    var speaker = node.speaker || (node.type === 'narration' ? '旁白' : '');
    var text = node.text || node.title || '';
    var opts = (node.type === 'choice' && (node.choices || []).length)
      ? '<div class="opts">' + node.choices.map(function (o) { return '<span>' + esc(o.text || '选项') + '</span>'; }).join('') + '</div>'
      : '';
    var dlg = '<div class="ts-dialogue"><b>' + esc(speaker || nodeTypeName(node.type)) + '</b><p>' + esc(text) + '</p>' + opts + '</div>';

    stage.innerHTML = bgHtml + charsHtml + dlg;
    stage.dataset.col = tsSel;

    if (side) {
      var names = laid.placed.map(function (p) {
        return p.name + (p.item.slot ? '（' + (SLOT_LABEL[p.item.slot] || p.item.slot) + '）' : '');
      });
      if (laid.hidden) names.push('另有 ' + laid.hidden + ' 人未上镜');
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
      var cc = ch();
      var N = cc ? columnCount(cc, collectClips(cc)) : 0;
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
      var startNodeIndex = (c.nodes || []).findIndex(function (n, i) { var v = (n.timelineCol === 0 || n.timelineCol) ? Number(n.timelineCol) : i; return v >= tsSel; });
      if (startNodeIndex < 0) { if (window.toast) window.toast('当前幕及其后面没有可播放的剧情节点'); return; }
      if (typeof window.startPlayer === 'function') window.startPlayer(work, story, c.id, startNodeIndex);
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

  installStyle();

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
