// A layer's centre and dimensions are percentages of the stage. Clock offsets
// are seconds within the current CG, independent of the chapter's beat count.
function positionImage(frame, t, chapter, scene) {
  const state=SceneNodes.resolve(chapter,t,scene);
  if(state) {
    const n=SceneNodes.graphs.get(chapter).refs.get(t);
    const [a,b,c,d,x,y]=state.matrix;
    Object.assign(frame.style,{left:(50+x)+'%',top:(50+y)+'%',
      width:n.properties.baseWidth+'%',height:n.properties.baseHeight+'%',
      transform:'translate(-50%,-50%) matrix('+[a,b,c,d,0,0]+')',zIndex:state.zIndex});
    Object.assign(frame.firstElementChild.style,{transform:'none',objectFit:t.locked?'contain':'fill',
      opacity:state.opacity});
    return;
  }
  Object.assign(frame.style, {
    left: (t.x ?? 50) + "%", top: (t.y ?? 50) + "%",
    width: (t.width ?? 30) + "%", height: (t.height ?? 30) + "%",
    transform: "translate(-50%,-50%) rotate(" + (t.angle || 0) + "deg)",
    zIndex: t.zIndex ?? 1
  });
  const image = frame.firstElementChild;
  image.style.transform = "scale(" + (t.flipX ? -1 : 1) + "," + (t.flipY ? -1 : 1) + ")";
  image.style.objectFit = t.locked ? "contain" : "fill";
  image.style.opacity = (t.opacity ?? 100) / 100;
}

function clearFilm(stage) {
  const film = stage?.querySelector(".cg-video");
  if (film) {
    film.onended = film.ontimeupdate = film.onseeked = null;
    if(film.clockId) film.cancelVideoFrameCallback(film.clockId);
    film.pause();
    film.remove();
  }
  stage?.querySelector(".film-skip")?.remove();
}

function drawMedia(stage, chapter, beat, node, {asset, finish, edit = false} = {}) {
  const src = SceneNodes.shown(chapter,node,node) && (node?.videoUrl || (node?.videoId && asset?.(node.videoId)));
  let film = stage.querySelector(".cg-video");
  if (!edit || !src || film?.getAttribute("src") !== src) {
    clearFilm(stage);
    film = null;
  }
  if (src && !film) {
    film = document.createElement("video");
    film.className = "cg-video";
    film.playsInline = film.controls = true;
    film.src = src;
    stage.append(film);
    if (!edit) {
      const skip = document.createElement("button");
      skip.className = "film-skip";
      skip.textContent = "跳过视频";
      skip.onclick = film.onended = () => {
        if (!film.isConnected) return;
        clearFilm(stage);
        stage.querySelectorAll(".image-layer").forEach(el=>el.hidden=false);
        finish?.();
      };
      stage.append(skip);
      film.play().catch(() => {}); // Native play remains available under autoplay restrictions.
    }
  }
  SceneNodes.style(film,chapter,node,node);
  let root = stage.querySelector(".image-stack:not(.under-cast)");
  if (!root) {
    root = document.createElement("div");
    root.className = "image-stack";
    stage.append(root);
  }
  let under = stage.querySelector(".under-cast");
  const unused = new Map([...stage.querySelectorAll(".image-layer")].map(el => [el.dataset.key, el]));
  const timed = [];
  for (const t of SceneNodes.active(chapter,chapter.imageTracks,beat,node)) {
    if (t.hidden) continue;
    const key = String(t.id);
    const frame = unused.get(key) || document.createElement("div");
    unused.delete(key);
    if (!frame.parentNode) {
      frame.className = "image-layer";
      frame.dataset.key = key;
      const img = new Image();
      img.draggable = false;
      img.alt = "";
      frame.append(img);
    }
    if(t.underCast && !under) {
      under = document.createElement("div");
      under.className = "image-stack under-cast";
      stage.append(under);
    }
    const parent=t.underCast?under:root;
    if(frame.parentElement!==parent) parent.append(frame);
    const url = t.url || asset(t.assetId);
    if (frame.firstChild.getAttribute("src") !== url) frame.firstChild.src = url;
    positionImage(frame,t,chapter,node);
    timed.push([frame, t]);
  }
  unused.forEach(el => el.remove());
  function syncTime() {
    for (const [frame, t] of timed) {
      frame.hidden = !!film && (film.currentTime < (t.startTime || 0) ||
        (t.endTime != null && film.currentTime >= t.endTime));
    }
  }
  if (film) {
    film.ontimeupdate = film.onseeked = syncTime;
    // Frame callbacks keep short overlays in sync even between timeupdate events.
    if (film.cancelVideoFrameCallback && film.clockId) film.cancelVideoFrameCallback(film.clockId);
    if (film.requestVideoFrameCallback && timed.length) {
      const tick = () => {
        syncTime();
        film.clockId = film.requestVideoFrameCallback(tick);
      };
      film.clockId = film.requestVideoFrameCallback(tick);
    }
  }
  syncTime();
}
