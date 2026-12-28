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

class CharacterLayer {
  constructor(stage, characters) {
    this.root = add(stage, "div", "", "cast");
    this.characters = new Map(characters.map(c => [String(c.id), c]));
    this.actors = new Map();
  }

  render(tracks, speaker) {
    // Later overlapping cues override an actor's base cue without duplicating it.
    const visible = new Map();
    for (const track of tracks) {
      const id = String(track.assetId);
      const c = this.characters.get(id);
      if (!c) continue;
      const expression = c.expressions?.find(e => String(e.id) === String(track.expressionId));
      const url = expression?.image || c.portrait;
      if (url) visible.set(id, { c, track: { ...visible.get(id)?.track, ...track }, url });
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
    let order = 0;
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
      el.classList.toggle("listening", !!speaking && c.name !== speaker);
      const auto = (order++ + .5) * 100 / visible.size;
      el.style.left = bounded(track.x, 0, 100, anchors.get(track.position) ?? auto) + "%";
      el.style.bottom = bounded(track.y, -100, 100, 0) + "%";
      el.style.transform = "translateX(-50%) scale(" + bounded(track.scale, .1, 3, 1) + ")";
      el.style.zIndex = Math.round(bounded(track.zIndex, -100, 100, 0));
      sprite.show(url, c.portrait);
    }
  }
}

class SceneLayers {
  constructor(stage, book) {
    this.scenes = book.scenes;
    this.background = new ImageSlot(add(stage, "div", "", "backdrop"), "bg");
    this.cast = new CharacterLayer(stage, book.characters);
    this.cg = new IllustrationSlot(add(stage, "div", "", "illustration"), "cg");
    this.effects = add(stage, "div", "", "effects");
  }

  render(chapter, index) {
    const active = tracks => activeTracks(tracks || [], index);
    const scene = tracks => active(tracks).map(t => this.scenes[t.assetId]).filter(Boolean).at(-1);
    this.background.show(scene(chapter.backgroundTracks));
    this.cast.render(active(chapter.characterTracks), chapter.nodes[index].speaker);
    this.cg.show(scene(chapter.cgTracks));
    const kinds = active(chapter.effectTracks).map(t => t.kind);
    for (const kind of ["mist", "warm", "vignette"])
      this.effects.classList.toggle(kind, kinds.includes(kind));
  }
}
