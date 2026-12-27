// Full-screen visual-novel player: dialogue/narration advance linearly; choices jump to target nodes.
let playerStory = null,
  playerChapter = null,
  playerIndex = 0;
async function openPreviewChooser() {
  try {
    await loadWorks();
    if (!allWorks.length) {
      toast("还没有作品，请先创建作品");
      return;
    }
    const list = document.getElementById("storyWorkList");
    list.innerHTML = allWorks
      .map(
        (w) =>
          `<button class="story-work-option" data-preview-work="${safe(w.id)}"><img src="${safe(w.cover_url || "")}" onerror="this.style.visibility='hidden'" alt=""><span style="flex:1;min-width:0"><strong>${safe(w.title || "未命名作品")}</strong><small>${w.status === "published" ? "已发布" : "草稿 · 仅自己预览"}</small><small>${safe(w.description || "点击开始游玩")}</small></span><span style="color:var(--b);font-size:11px">开始 →</span></button>`,
      )
      .join("");
    list
      .querySelectorAll("[data-preview-work]")
      .forEach((b) =>
        b.addEventListener("click", () =>
          startPreviewForWork(b.dataset.previewWork),
        ),
      );
    document.querySelector("#storyChooserBackdrop .modal-head h2").textContent =
      "选择要预览的作品";
    document.querySelector("#storyChooserBackdrop .modal-head p").textContent =
      "选择作品后进入全屏互动小说播放器。";
    document.getElementById("storyChooserBackdrop").classList.add("show");
  } catch (e) {
    toast("读取作品失败：" + e.message);
  }
}
async function launchCurrentPreview() {
  if (!activeStoryWork || !storyData) {
    toast("请先打开一部作品");
    return;
  }
  try {
    await persistStory(false);
    await startPlayer(activeStoryWork, storyData, activeChapterId);
  } catch (e) {
    toast("启动预览失败：" + e.message);
  }
}
async function startPreviewForWork(id) {
  const work = allWorks.find((w) => String(w.id) === String(id));
  if (!work) return;
  closeStoryChooser();
  try {
    const story = await getStory(id);
    await loadStoryScenes();
    await startPlayer(work, story, story.chapters?.[0]?.id);
  } catch (e) {
    toast("读取作品失败：" + e.message);
  }
}
async function startPlayer(work, story, chapterId) {
  playerStory = story || defaultStory();
  playerChapter =
    playerStory.chapters?.find((c) => c.id === chapterId) ||
    playerStory.chapters?.[0];
  if (!playerChapter) {
    toast("这部作品还没有章节");
    return;
  }
  ensureChapterTracks(playerChapter);
  playerIndex = 0;
  await loadStoryScenes();
  document.getElementById("playerTitle").textContent =
    work.title + " · 游玩预览";
  document.getElementById("storyPreviewBackdrop").classList.add("show");
  renderPlayer();
}
function resolveSceneUrl(scene) {
  if (!scene) return "";
  if (scene.preview_url) return scene.preview_url;
  if (scene.blob) {
    const u = URL.createObjectURL(scene.blob);
    return u;
  }
  return "";
}
function renderPlayer() {
  if (!playerChapter) return;
  const nodes = playerChapter.nodes || [];
  if (playerIndex < 0 || playerIndex >= nodes.length) {
    renderPlayerEnd();
    return;
  }
  const node = nodes[playerIndex];
  document.getElementById("playerProgress").textContent =
    `${playerChapter.title} · ${playerIndex + 1}/${nodes.length}`;
  const active = (items) => activeTracks(items, playerIndex);
  const bgs = active(playerChapter.backgroundTracks || []);
  document.getElementById("playerBackgrounds").innerHTML = bgs
    .map((t) => {
      const sc = storyScenes.find((x) => String(x.id) === String(t.assetId));
      const url = resolveSceneUrl(sc);
      return url ? `<img src="${safe(url)}" alt="">` : "";
    })
    .join("");
  const chars = active(playerChapter.characterTracks || []);
  document.getElementById("playerCharacters").innerHTML = chars
    .map((t) => {
      const c = (playerStory.characters || []).find(
        (x) => String(x.id) === String(t.assetId),
      );
      return c?.portrait
        ? `<img class="player-character" src="${safe(c.portrait)}" alt="${safe(c.name || "角色")}">`
        : "";
    })
    .join("");
  document.getElementById("playerSpeaker").textContent =
    node.speaker ||
    (node.type === "narration" ? "旁白" : node.type === "scene" ? "" : "");
  document.getElementById("playerText").textContent =
    node.text || node.title || "";
  const choices = document.getElementById("playerChoices"),
    controls = document.getElementById("playerControls");
  choices.style.display = "none";
  choices.innerHTML = "";
  controls.style.display = "flex";
  if (node.type === "choice") {
    choices.style.display = "grid";
    controls.style.display = "none";
    (node.choices || []).forEach((choice, i) => {
      const btn = document.createElement("button");
      btn.className = "player-choice";
      btn.textContent = choice.text || `选项 ${i + 1}`;
      btn.onclick = () => {
        playerIndex = choiceIndex(nodes, choice, playerIndex);
        renderPlayer();
      };
      choices.appendChild(btn);
    });
    if (!(node.choices || []).length) {
      const msg = document.createElement("div");
      msg.textContent = "这个选项节点还没有设置选项。";
      choices.appendChild(msg);
    }
  } else if (node.type === "end") {
    controls.innerHTML =
      '<button onclick="renderPlayerEnd()">查看结局</button>';
  } else {
    controls.innerHTML = '<button onclick="advancePlayer()">继续　→</button>';
  }
}
function advancePlayer() {
  if (!playerChapter) return;
  playerIndex++;
  renderPlayer();
}
function renderPlayerEnd() {
  document.getElementById("playerBackgrounds").innerHTML = "";
  document.getElementById("playerCharacters").innerHTML = "";
  document.getElementById("playerSpeaker").textContent = "";
  document.getElementById("playerText").textContent = "";
  document.getElementById("playerChoices").style.display = "none";
  document.getElementById("playerControls").innerHTML =
    '<button onclick="restartPlayerChapter()">重新开始本章</button><button onclick="closeStoryPreview()">返回创作中心</button>';
  document.getElementById("playerProgress").textContent = "本章结束";
}
function restartPlayerChapter() {
  playerIndex = 0;
  renderPlayer();
}
function closeStoryPreview() {
  document.getElementById("storyPreviewBackdrop").classList.remove("show");
}
