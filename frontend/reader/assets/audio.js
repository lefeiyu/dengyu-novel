// One controller per reading session. Never infer a soundtrack from unvisited branches.
class StoryAudio {
  constructor() {
    this.active = new Set();
    this.levels = JSON.parse(localStorage.getItem("sf.sound") || '{"music":1,"effect":1,"muted":false}');
    this.hide = () => {
      if (this.suspended) return;
      this.suspended = true;
      this.persist();
      this.reset();
    };
    this.show = () => {
      if (!this.suspended || document.hidden) return;
      this.suspended = false;
      this.enter(this.chapter, this.record.index, this.record, true, this.record);
      this.update();
    };
    this.visibility = () => document.hidden ? this.hide() : this.show();
    window.addEventListener("pagehide", this.hide);
    window.addEventListener("pageshow", this.show);
    document.addEventListener("visibilitychange", this.visibility);
  }

  reset() {
    for (const voice of this.active) this.remove(voice);
    this.music = null;
    this.beat = null;
    this.notice = "";
  }

  close() {
    this.hide();
    window.removeEventListener("pagehide", this.hide);
    window.removeEventListener("pageshow", this.show);
    document.removeEventListener("visibilitychange", this.visibility);
  }

  snapshot() {
    if (!this.music || this.music.el.ended) return null;
    return { track: this.music.track, seconds: this.music.el.currentTime };
  }

  persist() {
    if (!this.record) return;
    this.record.audio = this.snapshot();
    save();
  }

  remove(voice) {
    if (voice === this.music) this.music = null;
    this.active.delete(voice);
    cancelAnimationFrame(voice.frame);
    voice.el.onended = voice.el.onerror = null;
    voice.el.pause();
    voice.el.removeAttribute("src");
    voice.el.load();
  }

  volume(voice) {
    voice.el.muted = this.levels.muted;
    voice.el.volume = voice.gain * this.levels[voice.kind];
  }

  fade(voice, target, ms, retire = false) {
    cancelAnimationFrame(voice.frame);
    const start = performance.now(), from = voice.gain;
    const step = now => {
      const t = ms ? Math.min(1, Math.max(0, (now - start) / ms)) : 1;
      voice.gain = from * (1 - t) + target * t;
      this.volume(voice);
      if (t < 1) voice.frame = requestAnimationFrame(step);
      else if (retire) this.remove(voice);
    };
    step(start);
  }

  async start(voice) {
    voice.blocked = false;
    try {
      await voice.el.play();
    } catch (error) {
      if (!this.active.has(voice)) return;
      if (error.name === "NotAllowedError") {
        voice.blocked = true;
        this.update();
      } else this.failed(voice);
    }
  }

  failed(voice) {
    if (!this.active.has(voice)) return;
    if (voice === this.music) this.music = null;
    this.remove(voice);
    this.notice = "音频无法播放，可继续阅读";
    this.update();
  }

  create(event, kind, seconds = 0, track = 0) {
    const el = new Audio(event.url);
    const voice = { el, kind, gain: event.fadeMs ? 0 : event.volume, url: event.url,
      track, key: audioClipKey(event, track) };
    this.active.add(voice);
    el.loop = kind === "music" && event.loop;
    if (seconds > 0) el.currentTime = seconds;
    el.onerror = () => this.failed(voice);
    el.onended = () => {
      if (voice === this.music) this.music = null;
      this.remove(voice);
    };
    this.volume(voice);
    this.start(voice);
    return voice;
  }

  change(event, track, seconds) {
    const current = this.music;
    if (current && current.url !== event.url) {
      this.music = null;
      this.fade(current, 0, event.fadeMs, true);
    }
    if (event.action === "stop") return;
    const voice = this.music ??= this.create(event, "music", seconds);
    voice.track = track;
    voice.key = audioClipKey(event, track);
    voice.el.loop = event.loop;
    this.fade(voice, event.volume, event.fadeMs);
  }

  enter(ch, index, record, fresh, saved) {
    if (fresh || this.chapter !== ch) this.reset();
    this.chapter = ch;
    this.record = record;
    const beat = timelineBeat(ch.nodes[index], index);
    if (beat === this.beat) return;
    this.beat = beat;
    this.notice = "";
    const node = ch.nodes[index], tracks = ch.bgmTracks || [];
    const shown = event => SceneNodes.shown(ch, event, node);
    const active = tracks.map((event, i) => ({event, i, key: audioClipKey(event, i)}))
      .filter(({event}) => activeTracks([event], beat).length && shown(event));
    const stopped = active.some(({event}) => event.action === "stop" && Number(event.startIndex) === beat);
    const selected = stopped ? null : active.filter(({event}) => event.action !== "stop").at(-1);
    if (this.music && (!selected || this.music.url !== selected.event.url)) {
      const current = this.music;
      this.music = null;
      this.fade(current, 0, tracks[current.track]?.fadeMs || 0, true);
    }
    const effects = (ch.sfxTracks || []).map((event, i) => ({event, i, key: audioClipKey(event, i)}))
      .filter(({event}) => activeTracks([event], beat).length && shown(event));
    const effectKeys = new Set(effects.map(item => item.key));
    for (const voice of [...this.active]) {
      if (voice.kind === "effect" && !effectKeys.has(voice.key)) this.remove(voice);
    }
    if (saved) {
      if (selected) {
        const cue = saved.audio, previous = cue && tracks[cue.track];
        const seconds = previous && audioClipKey(previous, cue.track) === selected.key ? cue.seconds : 0;
        this.change(selected.event, selected.i, seconds);
      }
      return;
    }
    if (selected && (!this.music || this.music.key !== selected.key)) {
      this.change(selected.event, selected.i);
    } else if (selected && this.music) {
      this.music.track = selected.i;
      this.music.el.loop = selected.event.loop;
    }
    for (const item of effects) {
      if (![...this.active].some(voice => voice.kind === "effect" && voice.key === item.key))
        this.create(item.event, "effect", 0, item.i);
    }
  }

  update() {
    if (!this.toggle) return;
    const blocked = [...this.active].some(v => v.blocked);
    this.toggle.classList.toggle("muted", this.levels.muted);
    this.status.textContent = blocked ? "点按声音按钮启用播放" : this.notice;
    this.mute.textContent = this.levels.muted ? "恢复声音" : "全部静音";
  }

  controls(tools) {
    const toggle = this.toggle = button(tools, "声音设置", () => {
      const pending = [...this.active].filter(v => v.blocked);
      if (pending.length) {
        pending.forEach(v => this.start(v));
        this.update();
        return;
      }
      panel.hidden = !panel.hidden;
      toggle.setAttribute("aria-expanded", String(!panel.hidden));
    }, "sound");
    toggle.title = "声音设置";
    toggle.setAttribute("aria-expanded", "false");
    this.status = add(tools, "span", "", "audio-status");
    this.status.setAttribute("role", "status");
    const panel = add(tools, "div", "", "mixer");
    panel.hidden = true;
    const sync = () => {
      localStorage.setItem("sf.sound", JSON.stringify(this.levels));
      for (const v of this.active) this.volume(v);
      this.update();
    };
    for (const [key, label] of [["music", "音乐"], ["effect", "音效"]]) {
      const slider = add(add(panel, "label", label), "input");
      slider.type = "range";
      slider.value = this.levels[key] * 100;
      slider.oninput = () => {
        this.levels[key] = Number(slider.value) / 100;
        sync();
      };
    }
    this.mute = button(panel, "", () => {
      this.levels.muted = !this.levels.muted;
      sync();
    }, "silence");
    panel.onkeydown = event => {
      if (event.key === "Escape") { toggle.click(); toggle.focus(); }
    };
    this.update();
  }
}
