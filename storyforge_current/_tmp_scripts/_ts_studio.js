/* ============ StoryForge 时间线剪辑台（剪映式多轨编辑视图） ============ */
(function () {
  const css = `
  .ts-studio{display:none;margin-top:10px}
  .ts-studio.on{display:block}
  .ts-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px}
  .ts-top .ts-title{font-size:13px;font-weight:700;color:#1d2733}
  .ts-top .ts-title small{font-weight:400;color:#7d8798;font-size:11px;margin-left:8px}
  .ts-top-actions{display:flex;gap:7px;flex-wrap:wrap}
  .ts-top-actions button{border:1px solid #d8e2f0;background:#fff;border-radius:8px;padding:7px 11px;font-size:11px;color:#4a5a72;cursor:pointer}
  .ts-top-actions button:hover{background:#f3f7ff;border-color:#b7cdf2}
  .ts-top-actions button.primary{background:#1f2a37;border-color:#1f2a37;color:#fff}
  .ts-body{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}
  .ts-preview-card{flex:1 1 420px;min-width:0;background:#0d1118;border-radius:12px;padding:10px;border:1px solid #222a36}
  .ts-stage{position:relative;width:100%;aspect-ratio:16/9;background:#000;border-radius:9px;overflow:hidden}
  .ts-stage .ts-bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.92}
  .ts-stage .ts-bg-empty{position:absolute;inset:0;background:repeating-linear-gradient(135deg,#161c26,#161c26 12px,#1c2431 12px,#1c2431 24px);display:flex;align-items:center;justify-content:center;color:#7e8da3;font-size:12px}
  .ts-stage .ts-chars{position:absolute;inset:0;display:flex;align-items:flex-end;justify-content:center;gap:2%;padding:0 4%}
  .ts-stage .ts-chars img{height:82%;max-width:36%;object-fit:contain;object-position:bottom center;filter:drop-shadow(0 6px 14px #000a)}
  .ts-stage .ts-chars img.talking{filter:drop-shadow(0 0 10px #8fb6ff) drop-shadow(0 6px 14px #000a)}
  .ts-dialog{position:absolute;left:50%;bottom:4%;transform:translateX(-50%);width:92%;background:rgba(8,11,17,.9);border:1px solid #ffffff2b;border-radius:9px;padding:9px 12px;color:#fff}
  .ts-dialog .ts-who{font-size:11px;font-weight:700;color:#9fc2ff;margin-bottom:3px}
  .ts-dialog .ts-say{font-size:12px;line-height:1.55;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
  .ts-dialog .ts-pills{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
  .ts-dialog .ts-pill{font-size:10px;border:1px solid #ffffff33;border-radius:6px;padding:3px 7px;color:#dbe6f7}
  .ts-preview-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:8px;color:#9fb0c8;font-size:11px}
  .ts-preview-bar button{border:1px solid #334054;background:#1a2230;color:#dce6f5;border-radius:7px;padding:5px 9px;font-size:11px;cursor:pointer}
  .ts-side{flex:0 1 260px;min-width:0;border:1px solid #e6ecf5;border-radius:12px;padding:12px;background:#fff}
  .ts-side h4{margin:0 0 8px;font-size:12px;color:#2b3646}
  .ts-side dl{margin:0;font-size:11px;color:#5a6779;line-height:1.7}
  .ts-side dt{color:#8b95a6;font-size:10px;margin-top:6px}
  .ts-side dd{margin:0;color:#2b3646;word-break:break-word}
  .ts-track-head{display:flex;align-items:center;justify-content:space-between;margin:14px 2px 6px;font-size:11px;color:#7c8698}
  .ts-scroll{overflow:auto;border:1px solid #e6ecf5;border-radius:12px;background:#fdfefe;max-height:420px;padding-bottom:6px}
  .ts-grid{display:grid;min-width:max-content;gap:2px;padding:6px 8px 8px}
  .ts-lab{position:sticky;left:0;z-index:5;background:#fdfefe;display:flex;flex-direction:column;justify-content:center;gap:2px;font-size:11px;font-weight:700;color:#5b6678;padding:4px 6px;border-right:1px solid #eef2f8}
  .ts-lab small{font-weight:400;color:#9aa5b7;font-size:9px}
  .ts-lab button{border:1px solid #e0e8f3;background:#fff;border-radius:6px;font-size:9px;color:#5d7290;padding:1px 4px;cursor:pointer;align-self:flex-start}
  .ts-cell{background:#f7faff;border-radius:6px;overflow:hidden;cursor:pointer;min-width:0;position:relative}
  .ts-cell:hover{background:#eef5ff}
  .ts-cell.ts-on{background:#e4f0ff;box-shadow:inset 0 0 0 2px #3b82f6}
  .ts-cell.ts-empty{background:#fafbfd}
  .ts-cell.ts-empty:hover{background:#f2f6fc}
  .ts-lab.ts-on{color:#1d4ed8}
  .ts-h30{height:30px}.ts-h34{height:34px}.ts-h56{height:56px}.ts-h48{height:48px}
  .ts-headcell{height:34px;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#eef3fb;color:#4b5a70;font-size:10px;font-weight:700}
  .ts-headcell span{font-size:8px;font-weight:400;color:#8c99ab;max-width:80px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .ts-line{height:56px;padding:4px 6px;display:flex;flex-direction:column;gap:2px}
  .ts-line .ts-kind{font-size:8px;color:#7d8798;letter-spacing:.04em}
  .ts-line b{font-size:10px;color:#243043;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .ts-line span{font-size:9px;color:#5f6b7d;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .ts-line .ts-edit{position:absolute;right:3px;top:2px;border:0;background:#ffffffcc;color:#546b8c;font-size:9px;border-radius:4px;cursor:pointer;padding:0 3px}
  .ts-line.ts-dialogue{background:#f4f7ff}
  .ts-line.ts-narration{background:#f8f6f2}
  .ts-line.ts-choice{background:#fdf3f4}
  .ts-line.ts-scene{background:#f2f8f3}
  .ts-line.ts-end{background:#f6f3fb}
  .ts-clip{position:absolute;inset:2px;border-radius:4px;background:#dbe9ff;border:1px solid #b9d0f5;display:flex;align-items:center;gap:3px;padding:2px 3px}
  .ts-clip.mid{border-radius:2px;border-left:0;border-right:0}
  .ts-clip.start{border-top-right-radius:2px;border-bottom-right-radius:2px;border-right:0}
  .ts-clip.end{border-top-left-radius:2px;border-bottom-left-radius:2px;border-left:0}
  .ts-clip.char{background:#ffe6e6;border-color:#f2b9b9}
  .ts-clip.music{background:#efe6ff;border-color:#cbb4f2}
  .ts-clip.sfx{background:#fff0dc;border-color:#f0c99b}
  .ts-clip img{width:26px;height:22px;object-fit:cover;border-radius:3px;flex-shrink:0}
  .ts-clip .ava{width:18px;height:18px;border-radius:50%;object-fit:cover;flex-shrink:0;background:#fff}
  .ts-clip b{font-size:8px;color:#33425a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
  .ts-clip .x{border:0;background:transparent;color:#8b6a6a;font-size:9px;cursor:pointer;margin-left:auto}
  .ts-del{position:absolute;right:1px;top:1px;z-index:2;border:0;background:#ffffffcc;color:#9a6a6a;font-size:9px;cursor:pointer;border-radius:3px}
  .player-tap-hint{font-size:11px;color:#8fa0bd;margin-left:10px}
  `;
  const stEl = document.createElement('style');
  stEl.textContent = css;
  document.head.appendChild(stEl);

  let tsSel = 0;
  let tsTimer = null;
  let tsOn = false;

  function ch() { try { return activeChapter(); } catch (e) { return null; } }
  function scenes() { return (window.__sf && window.__sf.scenes()) || []; }
  function chars() { try { return charactersOfWork() || []; } catch (e) { return []; } }
  function sceneOf(id) { return scenes().find(function (s) { return String(s.id) === String(id); }) || null; }
  function charOf(id) { return chars().find(function (c) { return String(c.id) === String(id); }) || null; }
  function shortType(t) { return ({ dialogue: '台词', narration: '旁白', choice: '选项', scene: '场景', end: '结局', ending: '结局' })[t] || '节点'; }
  function cover(tracks, N) {
    const map = [];
    for (let i = 0; i < N; i++) map.push([]);
    (tracks || []).forEach(function (t) {
      const s = Math.max(0, Math.min(N - 1, Number(t.startIndex) || 0));
      const d = Math.max(1, Number(t.duration) || 1);
      const end = Math.min(N, s + d);
      for (let i = s; i < end; i++) map[i].push({ t: t, isStart: i === s, isEnd: i === end - 1 });
    });
    return map;
  }

  function mount() {
    const main = document.querySelector('.story-main');
    if (!main) return;
    if (!document.getElementById('tsStudio')) {
      const host = document.createElement('div');
      host.className = 'ts-studio';
      host.id = 'tsStudio';
      host.innerHTML =
        '<div class="ts-top">' +
          '<div class="ts-title">时间线剪辑台<small id="tsTitleMeta"></small></div>' +
          '<div class="ts-top-actions">' +
            '<button type="button" data-ts="first">⏮ 第一幕</button>' +
            '<button type="button" data-ts="prev">◀ 上一幕</button>' +
            '<button type="button" data-ts="play" id="tsPlayBtn">▶ 播放</button>' +
            '<button type="button" data-ts="next">下一幕 ▶</button>' +
            '<button type="button" data-ts="try" class="primary">▶ 从这一幕试玩</button>' +
          '</div>' +
        '</div>' +
        '<div class="ts-body">' +
          '<div class="ts-preview-card"><div class="ts-stage" id="tsStage"></div>' +
            '<div class="ts-preview-bar"><span id="tsBeatLabel">第 1 幕</span><button type="button" data-ts="edit">✎ 编辑这一幕的节点</button></div>' +
          '</div>' +
          '<div class="ts-side"><h4>这一幕的构成</h4><dl id="tsSideBody"></dl></div>' +
        '</div>' +
        '<div class="ts-track-head"><span>轨道</span><span>点击任意一列 = 跳到那一幕；✎ 编辑节点，× 删除轨道片段</span></div>' +
        '<div class="ts-scroll" id="tsScroll"><div class="ts-grid" id="tsGrid"></div></div>';
      const anchor = document.getElementById('storyTimeline');
      if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(host, anchor.nextSibling);
      else main.appendChild(host);
      host.addEventListener('click', onStudioClick);
    }
    if (!document.getElementById('tsToggleBtn')) {
      const head = document.querySelector('.story-main-head');
      let holder = null;
      if (head) {
        const divs = head.querySelectorAll('div');
        for (let i = 0; i < divs.length; i++) { if (divs[i].querySelector('button')) { holder = divs[i]; break; } }
      }
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'link';
      btn.id = 'tsToggleBtn';
      btn.textContent = '▦ 时间线视图';
      btn.addEventListener('click', toggle);
      if (holder) holder.insertBefore(btn, holder.firstChild);
      else if (head) head.appendChild(btn);
    }
  }

  function toggle() {
    tsOn = !tsOn;
    applyMode();
    if (tsOn) refresh();
  }
  function applyMode() {
    const studio = document.getElementById('tsStudio');
    if (studio) studio.classList.toggle('on', tsOn);
    ['storyTimeline'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.style.display = tsOn ? 'none' : '';
    });
    const wrap = document.querySelector('.media-track-wrap');
    if (wrap) wrap.style.display = tsOn ? 'none' : '';
    const bar = document.querySelector('.node-addbar');
    if (bar) bar.style.display = tsOn ? 'none' : '';
    const btn = document.getElementById('tsToggleBtn');
    if (btn) btn.textContent = tsOn ? '▤ 卡片视图' : '▦ 时间线视图';
  }

  function refresh() {
    const c = ch();
    if (!c) return;
    const N = (c.nodes || []).length;
    if (tsSel > N - 1) tsSel = Math.max(0, N - 1);
    const meta = document.getElementById('tsTitleMeta');
    if (meta) meta.textContent = ' · ' + c.title + ' · ' + N + ' 幕';
    build(c);
    select(tsSel, true);
  }

  function build(c) {
    const grid = document.getElementById('tsGrid');
    if (!grid) return;
    const nodes = c.nodes || [];
    const N = Math.max(1, nodes.length);
    const bg = cover(c.backgroundTracks, N);
    const cs = cover(c.characterTracks, N);
    const bgm = cover(c.bgmTracks, 0); // 占位，音乐按事件点渲染
    let html = '';

    // 幕号行
    html += lab('幕', '每列一幕', 'ts-h34', '');
    for (let i = 0; i < N; i++) {
      const n = nodes[i];
      html += '<div class="ts-cell ts-headcell" data-col="' + i + '"><b>' + String(i + 1).padStart(2, '0') + '</b><span>' + (n ? shortType(n.type) : '空') + '</span></div>';
    }
    // 台词行
    html += lab('台词', nodes.length + ' 个节点', 'ts-h56', '');
    for (let i = 0; i < N; i++) {
      const n = nodes[i];
      if (!n) { html += '<div class="ts-cell ts-h56 ts-empty" data-col="' + i + '"></div>'; continue; }
      const speaker = n.speaker ? n.speaker : shortType(n.type);
      const text = (n.text || n.title || '').replace(/\s+/g, ' ').slice(0, 42);
      html += '<div class="ts-cell ts-line ts-h56 ts-' + (n.type || 'narration') + '" data-col="' + i + '">' +
        '<span class="ts-kind">' + shortType(n.type) + '</span>' +
        '<b>' + esc(speaker) + '</b><span>' + esc(text) + '</span>' +
        '<button type="button" class="ts-edit" data-edit="' + esc(n.id) + '" title="编辑节点">✎</button></div>';
    }
    // 背景行
    const bgCount = (c.backgroundTracks || []).length;
    html += lab('背景', bgCount + ' 段', 'ts-h48', '<button type="button" data-add="background">＋</button>');
    for (let i = 0; i < N; i++) {
      const act = bg[i][0];
      if (!act) { html += '<div class="ts-cell ts-h48 ts-empty" data-col="' + i + '"></div>'; continue; }
      const sc = sceneOf(act.t.assetId);
      const url = sc ? (typeof resolveSceneUrl === 'function' ? resolveSceneUrl(sc) : (sc.preview_url || '')) : '';
      const cls = 'ts-clip' + (act.isStart && act.isEnd ? '' : act.isStart ? ' start' : act.isEnd ? ' end' : ' mid');
      let inner = url ? '<img src="' + esc(url) + '" alt="">' : '';
      if (act.isStart) inner += '<b>' + esc(sc ? (sc.name || '场景') : '素材丢失') + '</b>';
      if (act.isStart) inner += '<button type="button" class="x" data-del="background|' + esc(act.t.id) + '">×</button>';
      html += '<div class="ts-cell ts-h48" data-col="' + i + '"><div class="' + cls + '">' + inner + '</div></div>';
    }
    // 人物行
    const chCount = (c.characterTracks || []).length;
    html += lab('人物', chCount + ' 段', 'ts-h48', '<button type="button" data-add="character">＋</button>');
    for (let i = 0; i < N; i++) {
      const acts = cs[i];
      if (!acts.length) { html += '<div class="ts-cell ts-h48 ts-empty" data-col="' + i + '"></div>'; continue; }
      let inner = '';
      acts.forEach(function (act) {
        const person = charOf(act.t.assetId);
        const portrait = person ? (person.portrait || '') : '';
        const cls = 'ts-clip char' + (act.isStart && act.isEnd ? '' : act.isStart ? ' start' : act.isEnd ? ' end' : ' mid');
        inner += '<div class="' + cls + '" style="position:static;display:flex;align-items:center;gap:3px;height:20px;' + (act.isStart ? '' : 'padding:0') + '">' +
          (portrait ? '<img class="ava" src="' + esc(portrait) + '" alt="">' : '') +
          (act.isStart ? '<b>' + esc(person ? (person.name || '角色') : '素材丢失') + '</b>' : '') +
          '</div>';
      });
      html += '<div class="ts-cell ts-h48" data-col="' + i + '" style="padding:2px;display:flex;flex-direction:column;gap:2px">' + inner + '</div>';
    }
    // 音乐行
    html += lab('音乐', ((c.bgmTracks || []).length) + ' 个事件', 'ts-h30', '<button type="button" data-add-audio="bgm">＋</button>');
    for (let i = 0; i < N; i++) html += audioCell(c, i, 'bgm', 'music');
    // 音效行
    html += lab('音效', ((c.sfxTracks || []).length) + ' 个事件', 'ts-h30', '<button type="button" data-add-audio="sfx">＋</button>');
    for (let i = 0; i < N; i++) html += audioCell(c, i, 'sfx', 'sfx');

    grid.style.gridTemplateColumns = '96px repeat(' + N + ',86px)';
    grid.innerHTML = html;
  }

  function audioCell(c, i, key, cls) {
    const items = (c[key + 'Tracks'] || []).filter(function (t) { return Number(t.startIndex) === i; });
    if (!items.length) return '<div class="ts-cell ts-h30 ts-empty" data-col="' + i + '"></div>';
    let inner = '';
    items.forEach(function (t, k) {
      const nm = t.action === 'stop' ? '停止' : (t.name || t.fileName || '音频');
      inner += '<div class="ts-clip ' + cls + '" style="position:static;height:100%;' + (k ? 'margin-top:2px;' : '') + '">' +
        '<b>' + (cls === 'music' ? '♫ ' : '⚡ ') + esc(nm) + '</b>' +
        '<button type="button" class="x" data-del-audio="' + key + '|' + esc(t.id) + '">×</button></div>';
    });
    return '<div class="ts-cell ts-h30" data-col="' + i + '" style="padding:2px">' + inner + '</div>';
  }

  function lab(name, note, hcls, extra) {
    return '<div class="ts-lab ' + hcls + '"><span>' + name + '</span><small>' + note + '</small>' + (extra || '') + '</div>';
  }
  function esc(v) {
    return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function select(col, silent) {
    const c = ch();
    if (!c) return;
    const N = (c.nodes || []).length;
    if (!N) return;
    tsSel = Math.max(0, Math.min(N - 1, col));
    if (tsTimer && !silent) stopPlay();
    document.querySelectorAll('#tsGrid .ts-on').forEach(function (el) { el.classList.remove('ts-on'); });
    document.querySelectorAll('#tsGrid [data-col="' + tsSel + '"]').forEach(function (el) { el.classList.add('ts-on'); });
    const label = document.getElementById('tsBeatLabel');
    if (label) label.textContent = '第 ' + (tsSel + 1) + ' 幕 / 共 ' + N + ' 幕';
    renderPreview(c);
    const scroller = document.getElementById('tsScroll');
    const head = document.querySelector('#tsGrid .ts-headcell[data-col="' + tsSel + '"]');
    if (scroller && head) {
      const target = head.offsetLeft - 96 + 43 - scroller.clientWidth / 2;
      scroller.scrollLeft = Math.max(0, target);
    }
  }

  function renderPreview(c) {
    const nodes = c.nodes || [];
    const node = nodes[tsSel];
    const stage = document.getElementById('tsStage');
    const side = document.getElementById('tsSideBody');
    if (!stage) return;
    if (!node) {
      stage.innerHTML = '<div class="ts-bg-empty">这一幕还没有剧情节点</div>';
      if (side) side.innerHTML = '<dt>提示</dt><dd>先在卡片视图里给这一列补一个节点。</dd>';
      return;
    }
    const N = nodes.length;
    const bgTrack = (c.backgroundTracks || []).find(function (t) {
      const s = Number(t.startIndex) || 0, d = Math.max(1, Number(t.duration) || 1);
      return tsSel >= s && tsSel < s + d;
    });
    const sc = bgTrack ? sceneOf(bgTrack.assetId) : (node.sceneId ? sceneOf(node.sceneId) : null);
    const url = sc ? (typeof resolveSceneUrl === 'function' ? resolveSceneUrl(sc) : (sc.preview_url || '')) : '';
    const activeChars = (c.characterTracks || []).filter(function (t) {
      const s = Number(t.startIndex) || 0, d = Math.max(1, Number(t.duration) || 1);
      return tsSel >= s && tsSel < s + d;
    }).map(function (t) { return charOf(t.assetId); }).filter(Boolean);
    const musicHere = (c.bgmTracks || []).filter(function (t) { return Number(t.startIndex) === tsSel; });
    const sfxHere = (c.sfxTracks || []).filter(function (t) { return Number(t.startIndex) === tsSel; });

    let html = url
      ? '<img class="ts-bg" src="' + esc(url) + '" alt="">'
      : '<div class="ts-bg-empty">这一幕没有关联背景图</div>';
    html += '<div class="ts-chars">';
    activeChars.forEach(function (person) {
      if (!person.portrait) return;
      const talking = node.speaker && person.name === node.speaker ? ' talking' : '';
      html += '<img class="' + talking.trim() + '" src="' + esc(person.portrait) + '" alt="' + esc(person.name || '') + '">';
    });
    html += '</div>';
    html += '<div class="ts-dialog"><div class="ts-who">' + esc(node.speaker || (node.type === 'narration' ? '旁白' : shortType(node.type))) + '</div>';
    html += '<div class="ts-say">' + esc(node.text || node.title || '（这一幕没有台词文本）') + '</div>';
    if (node.type === 'choice' && (node.choices || []).length) {
      html += '<div class="ts-pills">' + node.choices.map(function (o) {
        return '<span class="ts-pill">' + esc(o.text || '选项') + '</span>';
      }).join('') + '</div>';
    }
    html += '</div>';
    stage.innerHTML = html;

    if (side) {
      const speakerName = node.speaker || (node.type === 'narration' ? '旁白' : '—');
      side.innerHTML =
        '<dt>节点类型</dt><dd>' + shortType(node.type) + (node.title ? ' · ' + esc(node.title) : '') + '</dd>' +
        '<dt>说出这句话的人</dt><dd>' + esc(speakerName) + '</dd>' +
        '<dt>背后的场景</dt><dd>' + esc(sc ? (sc.name || '未命名场景') : '（这一幕没有背景轨道）') + '</dd>' +
        '<dt>登场人物</dt><dd>' + (activeChars.length ? activeChars.map(function (p) { return esc(p.name || '角色'); }).join('、') : '（这一幕没有人物轨道）') + '</dd>' +
        '<dt>音乐 / 音效</dt><dd>' + esc([].concat(
          musicHere.map(function (t) { return (t.action === 'stop' ? '停止音乐' : (t.name || t.fileName || '音乐')); }),
          sfxHere.map(function (t) { return '音效：' + (t.name || t.fileName || '音效'); })
        ).join('；') || '（这一幕没有音频事件）') + '</dd>' +
        '<dt>台词预览</dt><dd>' + esc((node.text || '').slice(0, 80) || '—') + '</dd>';
    }
  }

  function step(delta) {
    const c = ch();
    if (!c) return;
    const N = (c.nodes || []).length;
    if (!N) return;
    select(Math.max(0, Math.min(N - 1, tsSel + delta)));
  }

  function playToggle() {
    const c = ch();
    if (!c) return;
    const N = (c.nodes || []).length;
    if (!N) return;
    if (tsTimer) { stopPlay(); return; }
    const btn = document.getElementById('tsPlayBtn');
    if (btn) btn.textContent = '⏸ 暂停';
    tsTimer = setInterval(function () {
      if (tsSel >= N - 1) { stopPlay(); return; }
      select(tsSel + 1, true);
    }, 1500);
  }
  function stopPlay() {
    if (tsTimer) { clearInterval(tsTimer); tsTimer = null; }
    const btn = document.getElementById('tsPlayBtn');
    if (btn) btn.textContent = '▶ 播放';
  }

  function onStudioClick(e) {
    const del = e.target.closest('[data-del]');
    if (del) {
      e.stopPropagation();
      const parts = del.getAttribute('data-del').split('|');
      if (typeof removeMediaTrack === 'function') removeMediaTrack(parts[0], parts[1]);
      return;
    }
    const delAudio = e.target.closest('[data-del-audio]');
    if (delAudio) {
      e.stopPropagation();
      const parts = delAudio.getAttribute('data-del-audio').split('|');
      if (typeof removeAudioTrack === 'function') removeAudioTrack(parts[0], parts[1]);
      return;
    }
    const editBtn = e.target.closest('[data-edit]');
    if (editBtn) {
      e.stopPropagation();
      if (typeof editStoryNode === 'function') editStoryNode(editBtn.getAttribute('data-edit'));
      return;
    }
    const addBtn = e.target.closest('[data-add]');
    if (addBtn) {
      e.stopPropagation();
      if (typeof openMediaTrackModal === 'function') openMediaTrackModal(addBtn.getAttribute('data-add'));
      return;
    }
    const addAudio = e.target.closest('[data-add-audio]');
    if (addAudio) {
      e.stopPropagation();
      if (typeof openAudioTrackModal === 'function') openAudioTrackModal(addAudio.getAttribute('data-add-audio'));
      return;
    }
    const action = e.target.closest('[data-ts]');
    if (action) {
      const kind = action.getAttribute('data-ts');
      if (kind === 'prev') step(-1);
      else if (kind === 'next') step(1);
      else if (kind === 'first') select(0);
      else if (kind === 'play') playToggle();
      else if (kind === 'edit') {
        const c = ch();
        const node = c && (c.nodes || [])[tsSel];
        if (node && typeof editStoryNode === 'function') editStoryNode(node.id);
      } else if (kind === 'try') tryFromHere();
      return;
    }
    const cell = e.target.closest('.ts-cell');
    if (cell && cell.getAttribute('data-col') != null) {
      select(Number(cell.getAttribute('data-col')));
    }
  }

  async function tryFromHere() {
    const sf = window.__sf;
    if (!sf || !sf.work() || !sf.story()) { toast('请先打开一部作品'); return; }
    const chapter = sf.chapterId() || (sf.story().chapters || [])[0].id;
    try {
      if (typeof persistStory === 'function') await persistStory(false);
      await startPlayer(sf.work(), sf.story(), chapter, tsSel);
    } catch (err) { toast('启动预览失败：' + err.message); }
  }

  // 让编辑器重新渲染后自动跟随
  const originalRender = window.renderStoryEditor;
  window.renderStoryEditor = function () {
    const out = originalRender ? originalRender.apply(this, arguments) : undefined;
    try {
      mount();
      applyMode();
      if (tsOn) refresh();
    } catch (e) { /* 静默，避免影响编辑器主流程 */ }
    return out;
  };

  // 试玩时点画面任意处继续（选项/结局除外）
  document.addEventListener('click', function (e) {
    if (e.target.closest('button') || e.target.closest('a') || e.target.closest('input')) return;
    const stage = e.target.closest('.player-stage');
    if (!stage) return;
    const controls = document.getElementById('playerControls');
    if (!controls) return;
    const btn = Array.prototype.slice.call(controls.querySelectorAll('button')).find(function (b) {
      return (b.textContent || '').indexOf('继续') >= 0;
    });
    if (btn) { e.preventDefault(); btn.click(); }
  }, true);

  // 页面启动时的兜底挂载
  window.addEventListener('load', function () {
    try { mount(); applyMode(); } catch (e) {}
  });
  setTimeout(function () { try { mount(); } catch (e) {} }, 600);
})();
