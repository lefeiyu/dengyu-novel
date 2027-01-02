// A slot owns one visible image. Decode its replacement before retiring it.
class ImageSlot {
  constructor(parent, className, alt = "") {
    this.parent = parent;
    this.className = className;
    this.alt = alt;
  }

  async show(url, fallback = "") {
    if (url === this.url) return;
    this.url = url;
    const request = ++this.revision;
    if (!url) return this.replace(null);
    const img = new Image();
    img.alt = this.alt;
    img.className = this.className;
    img.src = url;
    try {
      await img.decode();
    } catch {
      if (this.revision === request) this.show(fallback);
      return;
    }
    if (this.revision === request) this.replace(img);
  }

  revision = 0;

  replace(next) {
    const old = this.current;
    this.current = next;
    if (next) this.parent.append(next);
    if (old) {
      old.classList.add("leaving");
      setTimeout(() => old.remove(), 320);
    }
  }
}

function bounded(value, min, max, fallback) {
  return Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : fallback;
}

// Keep the whole illustration visible even when its aspect ratio differs from the stage.
class IllustrationSlot extends ImageSlot {
  replace(img) {
    if (!img) return super.replace(null);
    const frame = document.createElement("div");
    frame.className = "cg-frame";
    const fill = img.cloneNode();
    fill.className = "cg-fill";
    frame.append(fill, img);
    super.replace(frame);
  }
}

const anchors = new Map([["left", 25], ["center", 50], ["right", 75]]);

const slots = new Map([
  ["left", 20], ["midleft", 34], ["center", 50], ["midright", 66], ["right", 80],
]);

// Reserve explicit positions first so an automatic actor cannot obscure a named slot.
function stagePositions(visible, timeline) {
  const positions = new Map();
  const used = new Set();
  for (const [id, { track }] of visible) {
    const x = bounded(track.x, 0, 100, null);
    const slot = slots.get(track.slot);
    const position = x ?? (used.has(slot) ? undefined : slot) ?? anchors.get(track.position);
    if (position != null) {
      positions.set(id, position);
      used.add(position);
    }
  }
  const candidates = visible.size === 1 ? [50] : visible.size === 2 ? [20, 80, 50] : [20, 50, 80, 34, 66];
  let order = 0;
  for (const id of visible.keys()) {
    const auto = (order++ + .5) * 100 / visible.size;
    if (positions.has(id)) continue;
    const x = timeline && visible.size <= slots.size
      ? candidates.find(value => !used.has(value)) ?? auto : auto;
    positions.set(id, x);
    used.add(x);
  }
  return positions;
}

class CharacterLayer {
  constructor(stage, characters) {
    this.root = add(stage, "div", "", "cast");
    this.characters = new Map(characters.map(c => [String(c.id), c]));
    this.actors = new Map();
  }

  render(tracks, speaker, timeline, chapter, node, cgActive = false, singleFocus = false) {
    // Later overlapping cues override an actor's base cue without duplicating it.
    let visible = new Map();
    for (const track of tracks) {
      const id = String(track.assetId);
      const c = this.characters.get(id);
      if (!c) continue;
      const exprId = track.expressionId || (node && node.expression);
      const expression = c.expressions?.find(e => String(e.id) === String(exprId));
      const url = expression?.image || c.portrait;
      if (url) visible.set(id, { c, track: { ...visible.get(id)?.track, ...track }, url });
    }

    // CG 生效时压住立绘；锁定模板作品非 CG 只显示当前焦点一人。
    if (cgActive) visible = new Map();
    else if (singleFocus) {
      let chosen = null;
      const focusId = node && node.focusId != null ? String(node.focusId) : "";
      const focusName = node && node.focus ? String(node.focus) : "";
      if (focusId && visible.has(focusId)) chosen = [focusId, visible.get(focusId)];
      if (!chosen && focusName) {
        const hit = [...visible.entries()].find(([, v]) => v.c.name === focusName);
        if (hit) chosen = hit;
      }
      if (!chosen && speaker) {
        const hit = [...visible.entries()].find(([, v]) => v.c.name === speaker);
        if (hit) chosen = hit;
      }
      if (!chosen && node && ["dialogue", "choice", "ending", "end"].includes(node.type) && visible.size) {
        chosen = [...visible.entries()].at(-1);
      }
      visible = chosen ? new Map([chosen]) : new Map();
    }

    for (const [id, actor] of this.actors) {
      if (visible.has(id) || actor.timer) continue;
      actor.el.classList.add("leaving");
      actor.timer = setTimeout(() => {
        actor.el.remove();
        this.actors.delete(id);
      }, 320);
    }
    const speaking = speaker && [...visible.values()].some(({c}) => c.name === speaker);
    const positions = stagePositions(visible, timeline);
    for (const [id, { c, track, url }] of visible) {
      let actor = this.actors.get(id);
      if (!actor) {
        const el = add(this.root, "div", "", "actor");
        el.dataset.actor = id;
        actor = { el, sprite: new ImageSlot(el, "sprite", c.name) };
        this.actors.set(id, actor);
      }
      clearTimeout(actor.timer);
      actor.timer = null;
      const { el, sprite } = actor;
      el.classList.remove("leaving");
      el.classList.toggle("listening", !singleFocus && !!speaking && c.name !== speaker);
      el.classList.toggle("closeup", !!(singleFocus && node && node.shot === "close"));
      el.style.left = (singleFocus ? 50 : positions.get(id)) + "%";
      el.style.bottom = bounded(track.y, -100, 100, 0) + "%";
      el.style.transform = "translateX(-50%) scale(" + (singleFocus ? 1 : bounded(track.scale, .1, 3, 1)) + ")";
      el.style.zIndex = Math.round(bounded(track.zIndex, -100, 100, 0));
      SceneNodes.style(el,chapter,track,node,el.style.transform);
      sprite.show(url, c.portrait);
    }
  }
}

class SceneLayers {
  constructor(stage, book) {
    this.singleFocus = !!(book.styleTemplate && book.styleTemplate.locked);
    this.scenes = book.scenes;
    this.background = new ImageSlot(add(stage, "div", "", "backdrop"), "bg");
    this.cast = new CharacterLayer(stage, book.characters);
    this.cg = new IllustrationSlot(add(stage, "div", "", "illustration"), "cg");
    this.effects = add(stage, "div", "", "effects");
  }

  render(chapter, index) {
    const node = chapter.nodes[index];
    const beat = timelineBeat(node, index);
    const active = tracks => node ? SceneNodes.active(chapter,tracks,beat,node) : [];
    const scene = tracks => active(tracks).map(t => this.scenes[t.assetId]).filter(Boolean).at(-1);
    const cgUrl = scene(chapter.cgTracks);
    this.background.show(scene(chapter.backgroundTracks) || this.scenes[node?.sceneId]);
    const activeChars = active(chapter.characterTracks);
    // 模板作品默认单人焦点；只要创作者在同一幕放了多条人物轨道，自动放开多人同屏按站位/槽位排布。
    const multiChar = activeChars.length > 1;
    this.cast.render(activeChars, node?.speaker,
      node?.timelineCol != null || chapter.timelineColumnCount != null,chapter,node,!!cgUrl,this.singleFocus && !multiChar);
    this.cg.show(cgUrl);
    for(const [slot,tracks] of [[this.background,chapter.backgroundTracks],[this.cg,chapter.cgTracks]]) {
      slot.parent.style.transform=slot.parent.style.opacity='';
      SceneNodes.style(slot.parent,chapter,active(tracks).at(-1),node);
    }
    const kinds = active(chapter.effectTracks).map(t => t.kind);
    for (const kind of ["mist", "warm", "vignette"])
      this.effects.classList.toggle(kind, kinds.includes(kind));
  }
}
