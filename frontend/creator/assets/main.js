const API_BASE = (window.STORYFORGE_API_BASE || "").replace(/\/$/, "");
const API = (path) => `${API_BASE}${path}`;
// 直接双击 HTML（file://）时启用浏览器本地存储；通过 Python 服务访问时仍使用 SQLite API。
const LOCAL_MODE = window.location.protocol === "file:";
const LOCAL_WORKS_KEY = "storyforge_local_works_v1";
function readLocalWorks() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_WORKS_KEY) || "[]");
  } catch (_) {
    return [];
  }
}
function writeLocalWorks(items) {
  localStorage.setItem(LOCAL_WORKS_KEY, JSON.stringify(items));
}
function fileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(new Error("读取封面失败"));
    r.readAsDataURL(file);
  });
}
function toast(s) {
  const t = document.getElementById("toastbox");
  t.textContent = s;
  t.classList.add("show");
  clearTimeout(window.tt);
  window.tt = setTimeout(() => t.classList.remove("show"), 2500);
}
function page(p) {
  document
    .querySelectorAll("[data-page]")
    .forEach((x) => x.classList.toggle("active", x.dataset.page === p));
  document.getElementById("crumb").textContent = p;
  const home = p === "创作中心",
    works = p === "作品管理",
    scenes = p === "场景管理",
    story = p === "故事编辑器",
    characters = p === "人物设定";
  document.getElementById("dashboard").style.display = home ? "block" : "none";
  document.getElementById("worksPage").style.display = works ? "block" : "none";
  document.getElementById("scenesPage").style.display = scenes
    ? "block"
    : "none";
  document.getElementById("storyPage").style.display = story ? "block" : "none";
  document.getElementById("characterPage").style.display = characters
    ? "block"
    : "none";
  if (works) loadWorks();
  if (scenes) loadScenes();
}
document
  .querySelectorAll("[data-page]")
  .forEach((x) => x.addEventListener("click", () => page(x.dataset.page)));
let allWorks = [];
const num = (n) => Number(n || 0).toLocaleString("zh-CN");
const dateText = (v) => (v ? new Date(v).toLocaleDateString("zh-CN") : "—");
function state(msg, kind = "") {
  const el = document.getElementById("apiState");
  el.textContent = msg;
  el.className = "api-state " + kind;
}
async function apiFetch(path, options = {}) {
  const response = await fetch(API(path), {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!response.ok)
    throw new Error((await response.text()) || `HTTP ${response.status}`);
  return response.status === 204 ? null : response.json();
}
function safe(s) {
  return String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}
function updateStats(items) {
  const published = items.filter((w) => w.status === "published").length;
  const reads = items.reduce((s, w) => s + Number(w.read_count || 0), 0);
  document.getElementById("worksTotal").textContent = num(items.length);
  document.getElementById("worksPublished").textContent = num(published);
  document.getElementById("worksDraft").textContent = num(
    items.length - published,
  );
  document.getElementById("worksReads").textContent = num(reads);
  document.getElementById("statWorks").textContent = num(items.length);
  document.getElementById("statReads").textContent = num(reads);
  document.getElementById("statFavorites").textContent = num(
    items.reduce((s, w) => s + Number(w.favorite_count || 0), 0),
  );
}
function render(items) {
  const body = document.getElementById("worksTableBody");
  if (!items.length) {
    body.innerHTML =
      '<tr><td colspan="6" class="empty-state"><b>还没有作品</b>当前作品数量为 0。点击右上角「新建作品」添加第一部作品。</td></tr>';
    return;
  }
  body.innerHTML = items
    .map(
      (w) =>
        `<tr><td><div style="display:flex;align-items:center;gap:10px"><img src="${safe(w.cover_url || "")}" onerror="this.style.display='none'" style="width:38px;height:52px;object-fit:cover;border-radius:5px;background:#f0f4fb"><div><div class="work-title">${safe(w.title || "未命名作品")}</div><div class="work-desc">${safe(w.description || "暂无简介")}</div><div class="work-desc">${(w.tags || []).map(safe).join(" · ")}</div></div></div></td><td><span class="status ${w.status === "draft" ? "draft" : ""}">${w.status === "published" ? "已发布" : "草稿"}</span></td><td>${num(w.read_count)}</td><td>${num(w.favorite_count)}</td><td>${dateText(w.created_at)}</td><td>${LOCAL_MODE ? "" : `<button class="link" onclick="publishWork(${Number(w.id)},true)">${w.status === "published" ? "更新发布" : "发布"}</button>${w.status === "published" ? `<button class="link" onclick="publishWork(${Number(w.id)},false)">取消发布</button>` : ""}`} <button class="link" data-work-preview="${Number(w.id)}">预览</button> <button class="danger-link" data-delete="${Number(w.id)}">删除</button></td></tr>`,
    )
    .join("");
  body
    .querySelectorAll("[data-delete]")
    .forEach((b) =>
      b.addEventListener("click", () => deleteWork(b.dataset.delete)),
    );
  body
    .querySelectorAll("[data-work-preview]")
    .forEach((b) =>
      b.addEventListener("click", () =>
        startPreviewForWork(b.dataset.workPreview),
      ),
    );
}
function filter() {
  const q = document.getElementById("worksSearch").value.trim().toLowerCase();
  render(
    allWorks.filter((w) =>
      String(w.title || "")
        .toLowerCase()
        .includes(q),
    ),
  );
}
async function loadWorks() {
  try {
    if (LOCAL_MODE) {
      allWorks = readLocalWorks();
      state(
        `本地模式 · 已保存 ${allWorks.length} 部作品（仅当前浏览器）`,
        "ok",
      );
    } else {
      state("正在连接数据接口…");
      const data = await apiFetch("/api/works");
      allWorks = Array.isArray(data) ? data : data.items || [];
      state(`已连接后端 · 共 ${allWorks.length} 部作品`, "ok");
    }
  } catch (e) {
    allWorks = [];
    state("接口未连接，数据按 0 显示。请启动 Python 后端。", "bad");
    console.warn(e);
  }
  updateStats(allWorks);
  filter();
  const recent = document.getElementById("recentWorks"),
    subset = allWorks.slice(0, 3);
  if (subset.length) {
    recent.className = "";
    recent.innerHTML = subset
      .map(
        (w) =>
          `<div class="event"><i class="bullet"></i><div><b>${safe(w.title)}</b><small>${w.status === "published" ? "已发布" : "草稿"} · 阅读 ${num(w.read_count)}</small></div></div>`,
      )
      .join("");
  } else {
    recent.className = "empty";
    recent.innerHTML =
      '<div class="qicon">▤</div><b>还没有作品</b><p>暂无作品。</p><button class="outline" onclick="page(\'作品管理\')">进入作品管理</button>';
  }
}
let creationMode = "create",
  selectedCover = null;
function openWorkModal(mode = "create") {
  creationMode = mode;
  selectedCover = null;
  document.getElementById("workForm").reset();
  document
    .querySelectorAll("#tagOptions .tag-chip")
    .forEach((b) => b.classList.remove("selected"));
  document.getElementById("coverPreview").textContent = "尚未选择封面";
  document.getElementById("coverPreview").innerHTML = "尚未选择封面";
  document.getElementById("modalError").style.display = "none";
  document.getElementById("aiGenerateToggle").checked = false;
  document.getElementById("aiGenerateOptions").classList.remove("show");
  document.getElementById("novelField").style.display =
    mode === "import" ? "block" : "none";
  document.getElementById("workModeBadge").textContent =
    mode === "import" ? "导入小说" : "新建作品";
  document.getElementById("workModalTitle").textContent =
    mode === "import" ? "导入小说并创建作品" : "创建你的新作品";
  document.getElementById("submitWorkBtn").textContent =
    mode === "import" ? "导入并创建作品" : "创建作品";
  document.getElementById("workModalBackdrop").classList.add("show");
  document.getElementById("workTitle").focus();
}
function closeWorkModal() {
  document.getElementById("workModalBackdrop").classList.remove("show");
}
document.getElementById("aiGenerateToggle").addEventListener("change", (e) => {
  document
    .getElementById("aiGenerateOptions")
    .classList.toggle("show", e.target.checked);
  if (e.target.checked)
    document.getElementById("novelField").style.display = "block";
  else
    document.getElementById("novelField").style.display =
      creationMode === "import" ? "block" : "none";
});
document
  .querySelectorAll("#tagOptions .tag-chip")
  .forEach((btn) =>
    btn.addEventListener("click", () => btn.classList.toggle("selected")),
  );
document.getElementById("coverFile").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.size > 8 * 1024 * 1024) {
    toast("封面图片不能超过 8MB");
    e.target.value = "";
    return;
  }
  selectedCover = file;
  const url = URL.createObjectURL(file);
  document.getElementById("coverPreview").innerHTML =
    `<img src="${url}" alt="封面预览">`;
});
document.getElementById("novelFile").addEventListener("change", (e) => {
  const f = e.target.files[0];
  document.getElementById("novelFileName").textContent = f
    ? `${f.name} · ${(f.size / 1024 / 1024).toFixed(2)} MB`
    : "支持 TXT、MD、DOCX、PDF，最大 25MB。";
});
document
  .getElementById("generateCoverBtn")
  .addEventListener("click", async () => {
    if (LOCAL_MODE) {
      toast(
        "AI 封面生成需要启动 Python 后端并配置 API Key；你仍可直接上传封面图片。",
      );
      return;
    }
    const title = document.getElementById("workTitle").value.trim();
    const description = document.getElementById("workDescription").value.trim();
    const prompt = document.getElementById("coverPrompt").value.trim();
    if (!title) {
      toast("请先填写作品名称");
      document.getElementById("workTitle").focus();
      return;
    }
    const btn = document.getElementById("generateCoverBtn");
    btn.disabled = true;
    btn.textContent = "正在生成…";
    try {
      const result = await apiFetch("/api/covers/generate", {
        method: "POST",
        body: JSON.stringify({ title, description, prompt }),
      });
      const response = await fetch(API(result.cover_url));
      const blob = await response.blob();
      selectedCover = new File([blob], "ai-cover.png", { type: "image/png" });
      document.getElementById("coverPreview").innerHTML =
        `<img src="${URL.createObjectURL(blob)}" alt="AI 生成封面">`;
      toast("封面生成成功");
    } catch (e) {
      toast(
        e.message.includes("ARK_API_KEY")
          ? "请先在后端配置 ARK_API_KEY"
          : "封面生成失败，请检查 API Key 和网络",
      );
    } finally {
      btn.disabled = false;
      btn.textContent = "✧ AI 生成封面";
    }
  });
document.getElementById("workForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const title = document.getElementById("workTitle").value.trim();
  const novel = document.getElementById("novelFile").files[0];
  const err = document.getElementById("modalError");
  if (!title) {
    err.textContent = "请填写作品名称。";
    err.style.display = "block";
    return;
  }
  const aiGenerate = document.getElementById("aiGenerateToggle").checked;
  if ((creationMode === "import" || aiGenerate) && !novel) {
    err.textContent = "AI 制作或导入模式需要选择一本小说文件。";
    err.style.display = "block";
    return;
  }
  if (aiGenerate && LOCAL_MODE) {
    err.textContent =
      "AI 一键生成需要启动 Python 后端，请通过 http://127.0.0.1:8000 打开 StoryForge。";
    err.style.display = "block";
    return;
  }
  if (novel && novel.size > 25 * 1024 * 1024) {
    err.textContent = "小说文件不能超过 25MB。";
    err.style.display = "block";
    return;
  }
  const tags = [
    ...document.querySelectorAll("#tagOptions .tag-chip.selected"),
  ].map((b) => b.textContent.trim());
  const custom = document
    .getElementById("customTags")
    .value.split(/[,，、]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const form = new FormData();
  form.append("title", title);
  form.append(
    "description",
    document.getElementById("workDescription").value.trim(),
  );
  form.append("tags", JSON.stringify([...new Set([...tags, ...custom])]));
  form.append("status", "draft");
  form.append(
    "import_type",
    creationMode === "import" || aiGenerate ? "import" : "create",
  );
  if (novel) form.append("novel_file", novel);
  if (selectedCover) form.append("cover_file", selectedCover);
  const submit = document.getElementById("submitWorkBtn");
  submit.disabled = true;
  submit.textContent = "正在保存…";
  try {
    if (LOCAL_MODE) {
      let cover_url = "";
      if (selectedCover) cover_url = await fileAsDataURL(selectedCover);
      const items = readLocalWorks();
      const created = {
        id: Date.now(),
        title,
        description: document.getElementById("workDescription").value.trim(),
        tags: [...new Set([...tags, ...custom])],
        status: "draft",
        read_count: 0,
        favorite_count: 0,
        created_at: new Date().toISOString(),
        cover_url,
        source_filename: novel ? novel.name : "",
        import_type: creationMode,
      };
      items.unshift(created);
      writeLocalWorks(items);
      closeWorkModal();
      toast("作品已保存到当前浏览器");
      await loadWorks();
      page("作品管理");
      return;
    }
    const response = await fetch(API("/api/works"), {
      method: "POST",
      body: form,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || "保存失败，请检查后端服务");
    }
    const created = await response.json();
    closeWorkModal();
    await loadWorks();
    page("作品管理");
    if (aiGenerate) {
      await startAIGeneration(created.id);
    } else
      toast(
        creationMode === "import" ? "小说已导入，作品已保存" : "作品创建成功",
      );
  } catch (error) {
    err.textContent = error.message;
    err.style.display = "block";
  } finally {
    submit.disabled = false;
    submit.textContent =
      creationMode === "import" ? "导入并创建作品" : "创建作品";
  }
});
const aiStages = [
  ["preprocess", "小说解析与预处理"],
  ["agent1", "Agent 1 · 小说理解与人物提取"],
  ["agent2_outline", "Agent 2A · 剧情骨架提取"],
  ["agent2_sceneplan", "Agent 2B · 场景分场设计"],
  ["agent2_script", "Agent 2C · 视觉小说剧本编写"],
  ["agent3", "Agent 3 · 游戏导演与演出设计"],
  ["agent4", "Agent 4 · 美术提示词与资产整理"],
  ["image_assets", "可选步骤 · 图片生成"],
  ["agent5", "Agent 5 · 游戏整合与质量检查"],
  ["completed", "完成"],
];
let activeAIJob = null,
  aiPollTimer = null;
function renderAIProgress(job) {
  const pct = Number(job.progress || 0);
  document.getElementById("aiProgressFill").style.width = pct + "%";
  document.getElementById("aiProgressPercent").textContent = pct + "%";
  const stageNames = Object.fromEntries(aiStages);
  document.getElementById("aiProgressStage").textContent =
    stageNames[job.stage] || job.stage || job.status;
  document.getElementById("aiProgressMessage").textContent =
    job.message || "正在处理…";
  const current = aiStages.findIndex((x) => x[0] === job.stage);
  const terminal = job.status === "completed" || job.status === "failed";
  document.getElementById("aiProgressSteps").innerHTML = aiStages
    .map((x, i) => {
      const done = job.status === "completed" || (current >= 0 && i < current);
      const active = !terminal && i === current;
      const failed = job.status === "failed" && i === current;
      const imageState = job.result?.image_status;
      const imageNote =
        x[0] === "image_assets" && job.status === "completed"
          ? imageState === "skipped"
            ? "未配置 ARK Key，已跳过可选图片步骤"
            : imageState === "partial"
              ? "部分图片失败，文字流程不受影响"
              : "图片生成已完成"
          : "";
      const skipped =
        job.stage === "agent5" &&
        x[0] === "image_assets" &&
        !job.message?.includes("尝试生成图片");
      return `<div class="ai-progress-step ${done ? "done" : failed ? "failed" : active ? "active" : ""}"><i class="ai-progress-dot"></i><div><b>${x[1]}</b><small>${imageNote || (done ? "已完成" : active ? job.message || "进行中" : skipped ? "未配置图片 Key，已跳过" : job.status === "failed" && i === current ? "此阶段失败" : "等待前序阶段完成")}</small></div></div>`;
    })
    .join("");
  if (job.status === "completed") {
    const r = job.result || {};
    const imageText =
      r.image_status === "generated"
        ? "图片资源已生成并保存。"
        : r.image_status === "partial"
          ? "部分图片生成失败，但文字流程已完成，可稍后补图。"
          : "未配置 ARK_API_KEY，已跳过图片生成；人物资料和美术提示词已正常生成。";
    document.getElementById("aiProgressResult").textContent =
      `制作完成：${r.chapters || 0} 个章节、${r.nodes || 0} 个剧情节点、${r.characters || 0} 个角色。${imageText}`;
    document.getElementById("aiProgressClose").disabled = false;
    document.getElementById("aiOpenStoryBtn").style.display = "inline-flex";
    clearTimeout(aiPollTimer);
  } else if (job.status === "failed") {
    document.getElementById("aiProgressResult").textContent =
      "制作失败：" +
      (job.message || "未知错误") +
      "。请查看后端终端中的具体错误信息；图片生成错误不应再导致整个流程失败。";
    document.getElementById("aiProgressClose").disabled = false;
    clearTimeout(aiPollTimer);
  }
}
async function pollAIJob() {
  if (!activeAIJob) return;
  try {
    const job = await apiFetch("/api/ai/jobs/" + activeAIJob);
    renderAIProgress(job);
    if (job.status === "queued" || job.status === "running")
      aiPollTimer = setTimeout(pollAIJob, 1800);
  } catch (e) {
    document.getElementById("aiProgressMessage").textContent =
      "读取制作进度失败：" + e.message;
    aiPollTimer = setTimeout(pollAIJob, 3000);
  }
}
async function startAIGeneration(workId) {
  document.getElementById("aiProgressBackdrop").classList.add("show");
  document.getElementById("aiProgressClose").disabled = true;
  document.getElementById("aiOpenStoryBtn").style.display = "none";
  document.getElementById("aiProgressResult").textContent =
    "请保持此页面打开。完成后，生成内容会自动保存到当前作品的人物库、场景库和故事编辑器。";
  document.getElementById("aiProgressSteps").innerHTML = "";
  try {
    const result = await apiFetch(`/api/works/${workId}/ai-generate`, {
      method: "POST",
      body: JSON.stringify({
        scope: document.getElementById("aiScope").value,
        adaptation: document.getElementById("aiAdaptation").value,
        art_style: document.getElementById("aiArtStyle").value,
      }),
    });
    activeAIJob = result.job_id;
    pollAIJob();
    document.getElementById("aiProgressClose").onclick = () =>
      document.getElementById("aiProgressBackdrop").classList.remove("show");
    document.getElementById("aiOpenStoryBtn").onclick = async () => {
      document.getElementById("aiProgressBackdrop").classList.remove("show");
      await loadWorks();
      openStoryChooser();
    };
  } catch (e) {
    document.getElementById("aiProgressMessage").textContent =
      "无法启动 AI 制作";
    document.getElementById("aiProgressResult").textContent = e.message;
    document.getElementById("aiProgressClose").disabled = false;
    document.getElementById("aiProgressClose").onclick = () =>
      document.getElementById("aiProgressBackdrop").classList.remove("show");
  }
}
async function publishWork(id, publish) {
  if (
    !confirm(
      publish ? "发布已保存的剧情和人物资料到读者端？" : "确认下架作品？",
    )
  )
    return;
  try {
    await apiFetch("/api/works/" + id, {
      method: "PATCH",
      body: JSON.stringify({ status: publish ? "published" : "draft" }),
    });
    await loadWorks();
    toast(publish ? "发布成功" : "已取消发布");
  } catch (e) {
    toast(e.message);
  }
}
async function deleteWork(id) {
  if (!confirm("确定删除这部作品吗？")) return;
  if (LOCAL_MODE) {
    writeLocalWorks(
      readLocalWorks().filter((w) => String(w.id) !== String(id)),
    );
    toast("作品已删除");
    await loadWorks();
    return;
  }
  try {
    await apiFetch(`/api/works/${id}`, { method: "DELETE" });
    toast("作品已删除");
    await loadWorks();
  } catch (e) {
    toast("删除失败，请检查后端接口");
  }
}
document
  .getElementById("addWorkBtn")
  .addEventListener("click", () => openWorkModal("create"));
document.getElementById("refreshWorksBtn").addEventListener("click", loadWorks);
document.getElementById("worksSearch").addEventListener("input", filter);
if (LOCAL_MODE) {
  state("本地模式 · 数据保存在当前浏览器", "ok");
  document.querySelector(".modal-note").textContent =
    "作品保存在当前浏览器；清除浏览器数据可能导致作品丢失";
}
