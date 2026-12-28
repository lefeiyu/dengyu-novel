import pathlib

root = pathlib.Path('.')
html = root / 'storyforge_creator_center.html'
js = root / '_ts_studio2.js'

# ============ 1. 模块：站位算法与常量 ============
s = js.read_text(encoding='utf-8')

anchor = "  var CELL_W = 118;"
slot_block = """  var SLOT_PCT = { left: 20, midleft: 34, center: 50, midright: 66, right: 80 };
  var SLOT_ORDER = ['left', 'midleft', 'center', 'midright', 'right'];
  var SLOT_LABEL = { '': '自动', left: '左', midleft: '中左', center: '中', midright: '中右', right: '右' };
  var SLOT_CYCLE = ['', 'left', 'midleft', 'center', 'midright', 'right'];

  function autoSlots(n) {
    if (n <= 1) return ['center'];
    if (n === 2) return ['left', 'right'];
    if (n === 3) return ['left', 'center', 'right'];
    if (n === 4) return ['left', 'midleft', 'midright', 'right'];
    return SLOT_ORDER.slice();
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
    autoSlots(Math.min(total, SLOT_ORDER.length)).forEach(function (s2) {
      if (!rest.length || used[s2]) return;
      used[s2] = 1;
      out.push({ t: rest.shift(), slot: s2 });
    });
    var bt = Math.min(total, SLOT_ORDER.length);
    var height = bt <= 1 ? 86 : bt === 2 ? 78 : bt === 3 ? 70 : bt === 4 ? 64 : 58;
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

  var CELL_W = 118;"""
assert s.count(anchor) == 1
s = s.replace(anchor, slot_block)

# ============ 2. 模块：CSS（预览站位 + 试玩站位） ============
old_css = "      '.ts-chars{position:absolute;inset:0;display:flex;align-items:flex-end;justify-content:center;gap:6px;padding:0 8px 26%}',\n      '.ts-chars img{height:74%;object-fit:contain;filter:drop-shadow(0 10px 16px rgba(0,0,0,.5));opacity:.92}',\n      '.ts-chars img.talking{opacity:1;filter:drop-shadow(0 0 14px rgba(140,200,255,.75))}',"
new_css = ("      '.ts-chars{position:absolute;inset:0;pointer-events:none}',\n"
           "      '.ts-char{position:absolute;bottom:27%;transform:translateX(-50%);display:flex;align-items:flex-end;justify-content:center;transition:left .25s ease,height .25s ease}',\n"
           "      '.ts-char img{height:100%;object-fit:contain;filter:drop-shadow(0 8px 16px rgba(0,0,0,.45));opacity:.88}',\n"
           "      '.ts-char.talking img{opacity:1;filter:drop-shadow(0 0 16px rgba(140,200,255,.72))}',\n"
           "      '.ts-char-more{position:absolute;right:10px;top:10px;font-size:10px;color:#cfe0f5;background:rgba(12,18,28,.62);border-radius:999px;padding:2px 8px}',\n"
           "      '.clip .slotb{margin-left:auto;border:1px solid #e7b9c9;background:#fff;border-radius:999px;font-size:9px;line-height:1;padding:2px 5px;color:#a6546f;cursor:pointer}',\n"
           "      '.clip .slotb:hover{background:#ffe7ef}',\n"
           "      '#playerCharacters{display:block!important;padding:0!important}',\n"
           "      '.player-char-slot{position:absolute;bottom:0;transform:translateX(-50%);display:flex;align-items:flex-end;justify-content:center;transition:left .25s ease,height .25s ease}',\n"
           "      '.player-char-slot img{height:100%;max-width:none;width:auto;object-fit:contain;object-position:bottom center;filter:drop-shadow(0 8px 20px rgba(0,0,0,.5))}',\n"
           "      '.player-char-slot:not(.speaking){filter:brightness(.72) saturate(.88)}',\n"
           "      '.player-char-slot.speaking{filter:drop-shadow(0 0 18px rgba(140,200,255,.5))}',")
assert s.count(old_css) == 1
s = s.replace(old_css, new_css)

# ============ 3. 模块：预览按站位渲染 ============
old_render = """    var charsHtml = '<div class="ts-chars">' + info.chars.map(function (x) {
      var p = charOf(x.ref.assetId);
      if (!p || !p.portrait) return '';
      var talking = (node.speaker && String(node.speaker) === String(p.name)) ? ' class="talking"' : '';
      return '<img src="' + esc(p.portrait) + '" alt=""' + talking + '>';
    }).join('') + '</div>';"""
new_render = """    var laid = placeChars(info.chars.map(function (x) { return x.ref; }), node.speaker, charOf);
    var charsHtml = '<div class="ts-chars">' + laid.placed.map(function (p) {
      if (!p.portrait) return '';
      return '<div class="ts-char' + (p.speaking ? ' talking' : '') + '" style="left:' + p.pct + '%;height:' + p.height + '%"><img src="' + esc(p.portrait) + '" alt="' + esc(p.name) + '"></div>';
    }).join('') + (laid.hidden ? '<span class="ts-char-more">另有 ' + laid.hidden + ' 人未上镜</span>' : '') + '</div>';"""
assert s.count(old_render) == 1
s = s.replace(old_render, new_render)

# ============ 4. 模块：侧栏列出入场人物 + 站位 ============
old_names = """      var names = info.chars.map(function (x) {
        var p = charOf(x.ref.assetId);
        return p ? (p.name || '角色') : '素材丢失';
      });"""
new_names = """      var names = laid.placed.map(function (p) {
        return p.name + (p.item.slot ? '（' + (SLOT_LABEL[p.item.slot] || p.item.slot) + '）' : '');
      });
      if (laid.hidden) names.push('另有 ' + laid.hidden + ' 人未上镜');"""
assert s.count(old_names) == 1
s = s.replace(old_names, new_names)

# ============ 5. 模块：人物节点上的站位徽标 ============
old_char = """        body = (p && p.portrait ? '<img src="' + esc(p.portrait) + '" alt="">' : '<i class="k">' + meta.icon + '</i>') +
          (isStart ? '<b>' + esc(p ? (p.name || '角色') : '素材丢失') + '</b>' : '');"""
new_char = """        body = (p && p.portrait ? '<img src="' + esc(p.portrait) + '" alt="">' : '<i class="k">' + meta.icon + '</i>') +
          (isStart ? '<b>' + esc(p ? (p.name || '角色') : '素材丢失') + '</b>' : '') +
          (isStart ? '<button type="button" class="slotb" data-slot="character|' + esc(x.id) + '" title="点击切换站位：自动 → 左 → 中左 → 中 → 中右 → 右">' + SLOT_LABEL[x.ref.slot || ''] + '</button>' : '');"""
assert s.count(old_char) == 1
s = s.replace(old_char, new_char)

# ============ 6. 模块：点击徽标轮换站位 ============
old_click = """    wrap.addEventListener('click', function (e) {
      var b = e.target.closest('[data-ts]');"""
new_click = """    wrap.addEventListener('click', function (e) {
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
      var b = e.target.closest('[data-ts]');"""
assert s.count(old_click) == 1
s = s.replace(old_click, new_click)

# ============ 7. 模块：启动即注入样式（试玩也要站位样式） ============
old_init = "  window.__tsToggle = toggle;"
new_init = "  installStyle();\n\n  window.__tsToggle = toggle;"
assert s.count(old_init) == 1
s = s.replace(old_init, new_init)

js.write_text(s, encoding='utf-8')
print('module patched')

# ============ 8. HTML：弹窗加「立绘站位」 ============
h = html.read_text(encoding='utf-8')

old_modal = """<div class="form-field"><label>持续多少个剧情节点</label><input id="mediaDurationInput" type="number" min="1" max="300" value="3"></div>"""
new_modal = ("""<div class="form-field"><label>持续多少个剧情节点</label><input id="mediaDurationInput" type="number" min="1" max="300" value="3"></div>"""
             """<div class="form-field" id="mediaSlotField" style="display:none"><label>立绘站位</label><select class="media-modal-select" id="mediaSlotSelect"><option value="">自动（按登场人数分左/中/右）</option><option value="left">左侧</option><option value="midleft">中左</option><option value="center">正中</option><option value="midright">中右</option><option value="right">右侧</option></select></div>""")
assert h.count(old_modal) == 1
h = h.replace(old_modal, new_modal)

old_open = "document.getElementById('mediaModalError').style.display='none';sel.innerHTML="
new_open = ("document.getElementById('mediaSlotField').style.display=type==='character'?'block':'none';"
            "document.getElementById('mediaSlotSelect').value='';"
            "document.getElementById('mediaModalError').style.display='none';sel.innerHTML=")
assert h.count(old_open) == 1
h = h.replace(old_open, new_open)

old_save = "if(window.__tsWantLane!==undefined&&window.__tsWantLane!==null)item.lane=Number(window.__tsWantLane);window.__tsWantLane=null;(mediaTrackType==='background'"
new_save = ("if(window.__tsWantLane!==undefined&&window.__tsWantLane!==null)item.lane=Number(window.__tsWantLane);window.__tsWantLane=null;"
            "const slotPick=mediaTrackType==='character'?document.getElementById('mediaSlotSelect').value:'';if(slotPick)item.slot=slotPick;"
            "(mediaTrackType==='background'")
assert h.count(old_save) == 1
h = h.replace(old_save, new_save)

# ============ 9. HTML：试玩渲染改用站位 ============
old_player = """const chars=active(playerChapter.characterTracks||[]);document.getElementById('playerCharacters').innerHTML=chars.map(t=>{const c=(playerStory.characters||[]).find(x=>String(x.id)===String(t.assetId));return c?.portrait?`<img class="player-character" src="${safe(c.portrait)}" alt="${safe(c.name||'角色')}">`:'';}).join('');"""
new_player = """const chars=active(playerChapter.characterTracks||[]);const placedChars=window.__sfPlaceChars?window.__sfPlaceChars(chars,node,playerStory.characters||[]):[];document.getElementById('playerCharacters').innerHTML=placedChars.filter(x=>x.portrait).map(x=>`<div class="player-char-slot${x.speaking?' speaking':''}" style="left:${x.pct}%;height:${x.height}%"><img class="player-character" src="${safe(x.portrait)}" alt="${safe(x.name||'角色')}"></div>`).join('');"""
assert h.count(old_player) == 1
h = h.replace(old_player, new_player)

html.write_text(h, encoding='utf-8')
print('html patched')
