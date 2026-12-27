// Story editor: per-work chapter timeline and branching nodes.
const STORY_LOCAL_PREFIX = "storyforge_story_v1_";
let activeStoryWork = null,
  storyData = null,
  activeChapterId = null,
  editingNodeId = null,
  storyScenes = [];
const makeId = (prefix) =>
  prefix +
  "_" +
  Date.now().toString(36) +
  "_" +
  Math.random().toString(36).slice(2, 7);
function defaultStory() {
  const id = makeId("chapter");
  return {
    version: 1,
    chapters: [{ id, title: "第一章", nodes: [] }],
    updated_at: new Date().toISOString(),
  };
}
function localStoryKey(workId) {
  return STORY_LOCAL_PREFIX + String(workId);
}
async function getStory(workId) {
  if (LOCAL_MODE) {
    try {
      return (
        JSON.parse(localStorage.getItem(localStoryKey(workId)) || "null") ||
        defaultStory()
      );
    } catch (_) {
      return defaultStory();
    }
  }
  const r = await apiFetch(
    "/api/works/" + encodeURIComponent(workId) + "/story",
  );
  const story = r.story || defaultStory();
  // The AI pipeline emits "ending" while the editor uses "end".
  for (const chapter of story.chapters || []) {
    for (const node of chapter.nodes || []) {
      if (node.type === "ending") node.type = "end";
    }
  }
  return story;
}
async function persistStory(showToast = true) {
  if (!activeStoryWork || !storyData) return;
  storyData.updated_at = new Date().toISOString();
  if (LOCAL_MODE) {
    localStorage.setItem(
      localStoryKey(activeStoryWork.id),
      JSON.stringify(storyData),
    );
  } else {
    await apiFetch(
      "/api/works/" + encodeURIComponent(activeStoryWork.id) + "/story",
      { method: "PUT", body: JSON.stringify({ story: storyData }) },
    );
  }
  if (showToast) toast("故事结构已保存");
}
async function openStoryChooser() {
  try {
    document.querySelector("#storyChooserBackdrop .modal-head h2").textContent =
      "选择要编辑的作品";
    document.querySelector("#storyChooserBackdrop .modal-head p").textContent =
      "每部作品都有独立的章节、时间线和互动分支。";
    await loadWorks();
    const list = document.getElementById("storyWorkList");
    if (!allWorks.length) {
      list.innerHTML =
        '<div class="story-no-works">你还没有创建作品。<br>先创建作品，再开始编排故事。<br><button class="primary" onclick="closeStoryChooser();openWorkModal(\'create\')">＋ 创建第一部作品</button></div>';
    } else {
      list.innerHTML = allWorks
        .map(
          (w) =>
            `<button class="story-work-option" data-story-work="${safe(w.id)}"><img src="${safe(w.cover_url || "")}" onerror="this.style.visibility='hidden'" alt=""><span style="flex:1;min-width:0"><strong>${safe(w.title || "未命名作品")}</strong><small>${safe((w.tags || []).join(" · ") || "未设置标签")} · ${w.status === "published" ? "已发布" : "草稿"}</small><small>${safe(w.description || "暂无简介")}</small></span><span style="color:var(--b);font-size:11px">进入 →</span></button>`,
        )
        .join("");
      list
        .querySelectorAll("[data-story-work]")
        .forEach((b) =>
          b.addEventListener("click", () =>
            enterStoryEditor(b.dataset.storyWork),
          ),
        );
    }
    document.getElementById("storyChooserBackdrop").classList.add("show");
  } catch (e) {
    toast("读取作品失败：" + e.message);
  }
}
function closeStoryChooser() {
  document.getElementById("storyChooserBackdrop").classList.remove("show");
}
async function enterStoryEditor(workId) {
  const work = allWorks.find((w) => String(w.id) === String(workId));
  if (!work) return;
  closeStoryChooser();
  activeStoryWork = work;
  try {
    storyData = await getStory(workId);
    if (!storyData.chapters?.length) storyData = defaultStory();
    storyData.chapters.forEach(ensureChapterTracks);
    activeChapterId = storyData.chapters[0].id;
    await loadStoryScenes();
    document.getElementById("storyWorkName").textContent = work.title;
    document.getElementById("storyWorkMeta").textContent =
      (work.tags || []).join(" · ") || "互动视觉小说项目";
    const cover = document.getElementById("storyWorkCover");
    cover.src = work.cover_url || "";
    cover.style.visibility = work.cover_url ? "visible" : "hidden";
    renderStoryEditor();
    page("故事编辑器");
  } catch (e) {
    toast("打开故事失败：" + e.message);
  }
}
async function loadStoryScenes() {
  try {
    storyScenes = LOCAL_MODE
      ? await localSceneRequest("readonly")
      : await apiFetch("/api/scenes");
  } catch (_) {
    storyScenes = [];
  }
}
function activeChapter() {
  return (
    storyData?.chapters?.find((c) => c.id === activeChapterId) ||
    storyData?.chapters?.[0]
  );
}
function nodeTypeName(t) {
  return (
    {
      scene: "场景切换",
      narration: "旁白",
      dialogue: "角色对话",
      choice: "互动选项",
      end: "结局",
    }[t] || "剧情节点"
  );
}
function ensureChapterTracks(ch) {
  if (!Array.isArray(ch.backgroundTracks)) ch.backgroundTracks = [];
  if (!Array.isArray(ch.characterTracks)) ch.characterTracks = [];
}
function renderStoryEditor() {
  if (!storyData || !activeStoryWork) return;
  storyData.chapters.forEach(ensureChapterTracks);
  const chapters = document.getElementById("chapterList");
  chapters.innerHTML = storyData.chapters
    .map(
      (c) =>
        `<button class="chapter-item ${c.id === activeChapterId ? "active" : ""}" data-chapter="${safe(c.id)}">▤ ${safe(c.title)}<small>${c.nodes.length}</small></button>`,
    )
    .join("");
  chapters.querySelectorAll("[data-chapter]").forEach((b) =>
    b.addEventListener("click", () => {
      activeChapterId = b.dataset.chapter;
      renderStoryEditor();
    }),
  );
  const ch = activeChapter();
  document.getElementById("activeChapterTitle").textContent = ch.title;
  document.getElementById("chapterNodeCount").textContent =
    ch.nodes.length + " 个剧情节点 · 按顺序推进";
  const timeline = document.getElementById("storyTimeline");
  renderAdaptationReport(ch);
  if (!ch.nodes.length) {
    timeline.innerHTML =
      '<div class="timeline-empty"><div style="font-size:26px;margin-bottom:9px">⌁</div><b style="display:block;color:var(--ink);margin-bottom:7px">这一章还没有剧情节点</b>从上方选择「添加场景」「旁白」「角色对话」或「互动选项」，开始搭建故事时间线。</div>';
    return;
  }
  timeline.innerHTML = ch.nodes
    .map((n, i) => {
      const scene = storyScenes.find((x) => String(x.id) === String(n.sceneId));
      const sceneMarkup = scene
        ? `<div class="node-scene">${scene.preview_url ? `<img src="${safe(scene.preview_url)}">` : "▧"}<span>关联场景：${safe(scene.name)}</span></div>`
        : "";
      const choices =
        n.type === "choice"
          ? `<div class="branch-list">${(n.choices || [])
              .map((o) => {
                const target = ch.nodes.find((x) => x.id === o.targetId);
                return `<div class="branch-item"><span>↳ ${safe(o.text || "未命名选项")}</span><span class="branch-target">${target ? "连接到：" + safe(target.title || nodeTypeName(target.type)) : "尚未连接目标节点"}</span></div>`;
              })
              .join("")}</div>`
          : "";
      const excerpt = (n.text || "").trim();
      return `<article class="timeline-node ${n.type === "choice" ? "choice" : n.type === "end" ? "end" : ""}"><div class="node-top"><span class="node-index">${String(i + 1).padStart(2, "0")}</span><span class="node-type ${n.type === "choice" ? "choice" : n.type === "end" ? "end" : ""}">${nodeTypeName(n.type)}</span><span class="node-title">${safe(n.title || nodeTypeName(n.type))}</span><div class="node-actions"><button data-edit-node="${safe(n.id)}">编辑</button><button class="node-remove" data-remove-node="${safe(n.id)}">删除</button></div></div>${n.speaker ? `<div style="font-size:10px;color:var(--b);font-weight:700;margin-bottom:5px">${safe(n.speaker)}</div>` : ""}<div class="node-copy">${safe(excerpt || "尚未填写剧情内容")}</div>${n.source_type ? `<div class="node-source">${safe({ novel: "原著保留", adaptation: "原著改编", ai_interaction: "AI新增互动" }[n.source_type] || n.source_type)}${n.source_quote ? ` · 依据：${safe(n.source_quote)}` : ""}</div>` : ""}${sceneMarkup}${choices}</article>`;
    })
    .join("");
  timeline
    .querySelectorAll("[data-edit-node]")
    .forEach((b) =>
      b.addEventListener("click", () => editStoryNode(b.dataset.editNode)),
    );
  timeline
    .querySelectorAll("[data-remove-node]")
    .forEach((b) =>
      b.addEventListener("click", () => removeStoryNode(b.dataset.removeNode)),
    );
  renderMediaTracks(ch);
}
function renderAdaptationReport(ch) {
  const panel = document.getElementById("adaptationReportPanel");
  if (!panel) return;
  const report = storyData?.adaptationReport?.chapters?.find(
    (x) => x.chapter === ch.title,
  );
  if (!report) {
    panel.style.display = "none";
    panel.innerHTML = "";
    return;
  }
  panel.style.display = "block";
  const issues = report.issues || [];
  const longOnes = report.long_narrations || [];
  panel.innerHTML = `<h4>剧本质量检查 · ${safe(ch.title)}</h4><div class="adaptation-report-stats"><span>剧情事件 ${Number(report.event_count) || 0}</span><span>场景 ${Number(report.scene_count) || 0}</span><span>节点 ${Number(report.node_count) || 0}</span><span>旁白 ${Number(report.narration_count) || 0}</span><span>对白 ${Number(report.dialogue_count) || 0}</span><span>互动 ${Number(report.choice_count) || 0}</span></div>${longOnes.map((x) => `<div class="adaptation-report-issue">旁白偏长：${safe(x.title || x.node_id)}（${Number(x.length) || 0}字）</div>`).join("")}${issues.map((x) => `<div class="adaptation-report-issue">${safe(x.message || "需要检查的剧本问题")}</div>`).join("")}${!issues.length && !longOnes.length ? '<div class="adaptation-report-good">✓ 暂未发现自动检查出的明显剧本结构问题。仍建议人工检查原著忠实度。</div>' : ""}<details style="margin-top:9px"><summary style="cursor:pointer;font-size:10px;color:#315b96">查看剧情骨架与分场计划</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:9px;line-height:1.55;color:#58677e;max-height:260px;overflow:auto">${safe(JSON.stringify({ plotOutline: ch.plotOutline || {}, scenePlan: ch.scenePlan || [] }, null, 2))}</pre></details><div style="font-size:9px;color:#8793a6;margin-top:7px">此报告是辅助检查，不代表自动证明剧本完全忠于原著。</div>`;
}
function addStoryNode(type) {
  editingNodeId = null;
  const node = {
    id: makeId("node"),
    type,
    title: nodeTypeName(type),
    speaker: "",
    text: "",
    sceneId: "",
    choices:
      type === "choice"
        ? [
            { id: makeId("option"), text: "选项一", targetId: "" },
            { id: makeId("option"), text: "选项二", targetId: "" },
          ]
        : [],
  };
  openNodeModal(node);
}
function editStoryNode(id) {
  const node = activeChapter().nodes.find((n) => n.id === id);
  if (!node) return;
  editingNodeId = id;
  openNodeModal(JSON.parse(JSON.stringify(node)));
}
function openNodeModal(node) {
  document.getElementById("nodeModalBadge").textContent = nodeTypeName(
    node.type,
  );
  document.getElementById("nodeModalTitle").textContent = editingNodeId
    ? "编辑剧情节点"
    : "添加" + nodeTypeName(node.type);
  document.getElementById("nodeTitleInput").value = node.title || "";
  document.getElementById("nodeSpeakerInput").value = node.speaker || "";
  document.getElementById("storyCharacterNames").innerHTML = charactersOfWork()
    .map((c) => `<option value="${safe(c.name)}">`)
    .join("");
  document.getElementById("nodeTextInput").value = node.text || "";
  document.getElementById("nodeSpeakerField").style.display =
    node.type === "dialogue" ? "block" : "none";
  document.getElementById("nodeSceneField").style.display = [
    "scene",
    "dialogue",
    "narration",
  ].includes(node.type)
    ? "block"
    : "none";
  document.getElementById("nodeChoicesField").style.display =
    node.type === "choice" ? "block" : "none";
  const sel = document.getElementById("nodeSceneSelect");
  sel.innerHTML =
    '<option value="">不设置场景</option>' +
    storyScenes
      .map(
        (sc) =>
          `<option value="${safe(sc.id)}">${safe(sc.name)} · ${safe(sc.category || "场景")}</option>`,
      )
      .join("");
  sel.value = node.sceneId || "";
  renderChoiceEditor(node.choices || []);
  document.getElementById("nodeModalError").style.display = "none";
  document.getElementById("storyNodeBackdrop").dataset.node =
    JSON.stringify(node);
  document.getElementById("storyNodeBackdrop").classList.add("show");
}
function renderChoiceEditor(choices) {
  const wrap = document.getElementById("nodeChoicesEditor");
  const nodes = activeChapter().nodes;
  wrap.innerHTML = choices
    .map(
      (o, i) =>
        `<div class="choice-editor-row" data-choice-row="${i}"><input data-choice-text value="${safe(o.text || "")}" placeholder="选项内容"><select data-choice-target><option value="">稍后连接 / 不指定</option>${nodes
          .filter((n) => n.id !== editingNodeId)
          .map(
            (n) =>
              `<option value="${safe(n.id)}" ${n.id === o.targetId ? "selected" : ""}>${safe(n.title || nodeTypeName(n.type))}</option>`,
          )
          .join(
            "",
          )}</select><button type="button" data-remove-choice="${i}">×</button></div>`,
    )
    .join("");
  wrap.querySelectorAll("[data-remove-choice]").forEach((b) =>
    b.addEventListener("click", () => {
      const updated = readChoiceEditor();
      updated.splice(Number(b.dataset.removeChoice), 1);
      renderChoiceEditor(updated);
    }),
  );
}
function readChoiceEditor() {
  return [...document.querySelectorAll("#nodeChoicesEditor .choice-editor-row")]
    .map((row) => ({
      id: makeId("option"),
      text: row.querySelector("[data-choice-text]").value.trim(),
      targetId: row.querySelector("[data-choice-target]").value,
    }))
    .filter((x) => x.text);
}
function closeNodeModal() {
  document.getElementById("storyNodeBackdrop").classList.remove("show");
}
async function saveStoryNode() {
  const backdrop = document.getElementById("storyNodeBackdrop");
  const node = JSON.parse(backdrop.dataset.node || "{}");
  node.title =
    document.getElementById("nodeTitleInput").value.trim() ||
    nodeTypeName(node.type);
  node.speaker = document.getElementById("nodeSpeakerInput").value.trim();
  node.text = document.getElementById("nodeTextInput").value.trim();
  node.sceneId = document.getElementById("nodeSceneSelect").value;
  node.choices = node.type === "choice" ? readChoiceEditor() : [];
  if (node.type === "choice" && node.choices.length < 2) {
    const e = document.getElementById("nodeModalError");
    e.textContent = "互动选项至少需要设置两个选项。";
    e.style.display = "block";
    return;
  }
  const ch = activeChapter();
  if (editingNodeId) {
    const idx = ch.nodes.findIndex((n) => n.id === editingNodeId);
    if (idx >= 0) ch.nodes[idx] = node;
  } else ch.nodes.push(node);
  closeNodeModal();
  renderStoryEditor();
  try {
    await persistStory(false);
  } catch (e) {
    toast("节点已在界面更新，但保存失败：" + e.message);
  }
}
async function removeStoryNode(id) {
  if (!confirm("确定删除这个剧情节点吗？")) return;
  const ch = activeChapter();
  ch.nodes = ch.nodes.filter((n) => n.id !== id);
  ch.nodes.forEach((n) => {
    if (n.type === "choice")
      n.choices = (n.choices || []).map((o) => ({
        ...o,
        targetId: o.targetId === id ? "" : o.targetId,
      }));
  });
  renderStoryEditor();
  try {
    await persistStory(false);
    toast("剧情节点已删除");
  } catch (e) {
    toast("保存失败：" + e.message);
  }
}
async function addStoryChapter() {
  const name = prompt("请输入章节名称", `第${storyData.chapters.length + 1}章`);
  if (!name?.trim()) return;
  const chapter = {
    id: makeId("chapter"),
    title: name.trim().slice(0, 80),
    nodes: [],
  };
  storyData.chapters.push(chapter);
  activeChapterId = chapter.id;
  renderStoryEditor();
  try {
    await persistStory(false);
    toast("章节已添加");
  } catch (e) {
    toast("章节添加后保存失败：" + e.message);
  }
}
async function renameStoryChapter() {
  const ch = activeChapter();
  const name = prompt("修改章节名称", ch.title);
  if (!name?.trim()) return;
  ch.title = name.trim().slice(0, 80);
  renderStoryEditor();
  try {
    await persistStory(false);
  } catch (e) {
    toast("保存失败：" + e.message);
  }
}
document
  .querySelectorAll("[data-add-node]")
  .forEach((b) =>
    b.addEventListener("click", () => addStoryNode(b.dataset.addNode)),
  );
document
  .getElementById("addChapterBtn")
  .addEventListener("click", addStoryChapter);
document
  .getElementById("renameChapterBtn")
  .addEventListener("click", renameStoryChapter);
document
  .getElementById("switchStoryWorkBtn")
  .addEventListener("click", openStoryChooser);
document.getElementById("saveStoryBtn").addEventListener("click", async () => {
  try {
    await persistStory(true);
  } catch (e) {
    toast("保存失败：" + e.message);
  }
});
document.getElementById("saveNodeBtn").addEventListener("click", saveStoryNode);
document.getElementById("addChoiceOptionBtn").addEventListener("click", () => {
  const choices = readChoiceEditor();
  choices.push({ id: makeId("option"), text: "新选项", targetId: "" });
  renderChoiceEditor(choices);
});
