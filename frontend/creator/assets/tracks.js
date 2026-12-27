// Parallel background/character tracks. Duration is measured in consecutive story nodes.
let mediaTrackType = "background";
function openMediaTrackModal(type) {
  const ch = activeChapter();
  if (!ch?.nodes?.length) {
    toast("请先添加至少一个剧情节点");
    return;
  }
  mediaTrackType = type;
  const sel = document.getElementById("mediaAssetSelect");
  let options = [];
  if (type === "background") {
    options = storyScenes
      .filter((x) => x.preview_url || x.blob)
      .map((x) => ({ id: x.id, name: x.name }));
  } else {
    options = charactersOfWork()
      .filter((x) => x.portrait)
      .map((x) => ({ id: x.id, name: x.name }));
  }
  document.getElementById("mediaTrackBadge").textContent =
    type === "background" ? "BACKGROUND TRACK" : "CHARACTER TRACK";
  document.getElementById("mediaTrackTitle").textContent =
    type === "background" ? "添加背景图片节点" : "添加人物图片节点";
  document.getElementById("mediaModalHint").textContent =
    type === "background"
      ? "可以在同一时间段叠加多张背景，形成拼接式大场景。"
      : "可以在同一时间段叠加多个角色立绘。";
  document.getElementById("mediaModalError").style.display = "none";
  sel.innerHTML = options.length
    ? options
        .map((x) => `<option value="${safe(x.id)}">${safe(x.name)}</option>`)
        .join("")
    : '<option value="">暂无可用图片素材</option>';
  document.getElementById("mediaStartSelect").innerHTML = ch.nodes
    .map(
      (n, i) =>
        `<option value="${i}">第 ${i + 1} 个：${safe(n.title || nodeTypeName(n.type))}</option>`,
    )
    .join("");
  document.getElementById("mediaDurationInput").value = Math.min(
    3,
    ch.nodes.length,
  );
  document.getElementById("mediaTrackBackdrop").classList.add("show");
}
function closeMediaTrackModal() {
  document.getElementById("mediaTrackBackdrop").classList.remove("show");
}
async function saveMediaTrack() {
  const ch = activeChapter();
  ensureChapterTracks(ch);
  const assetId = document.getElementById("mediaAssetSelect").value;
  if (!assetId) {
    const e = document.getElementById("mediaModalError");
    e.textContent = "没有可用图片。请先上传背景图片或为角色添加立绘。";
    e.style.display = "block";
    return;
  }
  const startIndex = Number(
      document.getElementById("mediaStartSelect").value || 0,
    ),
    duration = Math.max(
      1,
      Math.min(
        300,
        Number(document.getElementById("mediaDurationInput").value || 1),
      ),
    );
  const item = { id: makeId("track"), assetId, startIndex, duration };
  (mediaTrackType === "background"
    ? ch.backgroundTracks
    : ch.characterTracks
  ).push(item);
  closeMediaTrackModal();
  renderStoryEditor();
  try {
    await persistStory(false);
    toast("图片节点已添加");
  } catch (e) {
    toast("添加成功但保存失败：" + e.message);
  }
}
function renderMediaTracks(ch) {
  const root = document.getElementById("mediaTracks");
  if (!root) return;
  ensureChapterTracks(ch);
  const count = Math.max(1, ch.nodes.length);
  const renderLane = (items, type) => {
    const label = type === "background" ? "背景图片" : "人物图片";
    const cls = type === "character" ? "character" : "";
    const assets = type === "background" ? storyScenes : charactersOfWork();
    if (!items.length)
      return `<div class="media-lane"><div class="media-lane-label">${label}</div><div class="media-lane-grid" style="--node-count:${count}"><div class="track-empty">暂无${label}节点</div></div></div>`;
    const cells = items
      .map((it) => {
        const asset = assets.find((x) => String(x.id) === String(it.assetId));
        const name = asset?.name || "素材已丢失";
        const start = Math.max(
          0,
          Math.min(count - 1, Number(it.startIndex) || 0),
        );
        const span = Math.max(
          1,
          Math.min(count - start, Number(it.duration) || 1),
        );
        return `<div class="media-track-item ${cls}" style="grid-column:${start + 1}/span ${span}"><button title="删除轨道节点" onclick="removeMediaTrack('${type}','${safe(it.id)}')">×</button><b>${safe(name)}</b><small>节点 ${start + 1} 起 · 持续 <input type="number" min="1" max="300" value="${Number(it.duration) || 1}" onchange="resizeMediaTrack('${type}','${safe(it.id)}',this.value)"> 格</small></div>`;
      })
      .join("");
    return `<div class="media-lane"><div class="media-lane-label">${label}</div><div class="media-lane-grid" style="--node-count:${count}">${cells}</div></div>`;
  };
  root.innerHTML =
    renderLane(ch.backgroundTracks, "background") +
    renderLane(ch.characterTracks, "character");
}
async function resizeMediaTrack(type, id, value) {
  const ch = activeChapter();
  ensureChapterTracks(ch);
  const arr = type === "background" ? ch.backgroundTracks : ch.characterTracks;
  const item = arr.find((x) => x.id === id);
  if (item) item.duration = Math.max(1, Math.min(300, Number(value) || 1));
  renderMediaTracks(ch);
  try {
    await persistStory(false);
  } catch (e) {
    toast("保存持续长度失败：" + e.message);
  }
}
async function removeMediaTrack(type, id) {
  const ch = activeChapter();
  ensureChapterTracks(ch);
  if (type === "background")
    ch.backgroundTracks = ch.backgroundTracks.filter((x) => x.id !== id);
  else ch.characterTracks = ch.characterTracks.filter((x) => x.id !== id);
  renderStoryEditor();
  try {
    await persistStory(false);
  } catch (e) {
    toast("删除后保存失败：" + e.message);
  }
}
