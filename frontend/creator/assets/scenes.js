// Scene library: IndexedDB stores original image blobs locally when opened via file://.
const LOCAL_SCENES_DB = "storyforge_scene_assets_v1";
const LOCAL_SCENES_STORE = "scenes";
let currentScenes = [];
let sceneObjectUrls = [];
function openSceneDB() {
  return new Promise((resolve, reject) => {
    if (!("indexedDB" in window)) {
      reject(new Error("当前浏览器不支持本地素材数据库"));
      return;
    }
    const req = indexedDB.open(LOCAL_SCENES_DB, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(LOCAL_SCENES_STORE)) {
        const st = db.createObjectStore(LOCAL_SCENES_STORE, { keyPath: "id" });
        st.createIndex("created_at", "created_at");
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error("无法打开本地素材库"));
  });
}
async function localSceneRequest(mode, record) {
  const db = await openSceneDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(LOCAL_SCENES_STORE, mode);
    const st = tx.objectStore(LOCAL_SCENES_STORE);
    let req;
    if (mode === "readonly") req = st.getAll();
    else if (record === null) req = st.clear();
    else req = st.put(record);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
    tx.oncomplete = () => db.close();
    tx.onerror = () => {
      db.close();
      reject(tx.error);
    };
  });
}
function sceneExt(name) {
  return (String(name).split(".").pop() || "").toLowerCase();
}
function isPixelSource(file) {
  return ["ase", "aseprite"].includes(sceneExt(file.name));
}
function formatBytes(n) {
  if (n < 1024 * 1024) return (n / 1024).toFixed(0) + " KB";
  return (n / 1024 / 1024).toFixed(1) + " MB";
}
function revokeSceneUrls() {
  sceneObjectUrls.forEach(URL.revokeObjectURL);
  sceneObjectUrls = [];
}
function sceneCardMarkup(scene, url) {
  const isPixel = scene.category === "像素场景" || scene.pixel_art;
  const image = url
    ? `<img src="${url}" alt="${safe(scene.name)}" loading="lazy">`
    : `<div style="text-align:center;color:#8390a5"><div style="font-size:30px">▦</div><div style="font-size:10px">Aseprite 源文件</div></div>`;
  return `<article class="scene-card"><div class="scene-thumb ${isPixel ? "pixel" : ""}">${image}<span class="scene-kind">${safe(scene.category || "背景场景")}</span></div><div class="scene-info"><strong title="${safe(scene.name)}">${safe(scene.name)}</strong><div class="scene-meta"><span>${safe(scene.file_name || "")}</span><span>${formatBytes(scene.size || 0)}</span></div></div><div class="scene-actions"><button data-preview-scene="${safe(scene.id)}">查看详情</button><button class="delete-scene" data-delete-scene="${safe(scene.id)}">删除</button></div></article>`;
}
function renderScenes(items) {
  revokeSceneUrls();
  const grid = document.getElementById("sceneGrid");
  document.getElementById("sceneCount").textContent = String(items.length);
  const q = document.getElementById("sceneSearch").value.trim().toLowerCase();
  const filtered = items.filter((x) =>
    (x.name + " " + (x.category || "") + " " + (x.file_name || ""))
      .toLowerCase()
      .includes(q),
  );
  if (!filtered.length) {
    grid.innerHTML =
      '<div class="scene-empty" style="grid-column:1/-1"><div style="font-size:30px">▧</div><b>' +
      (items.length ? "没有找到匹配的场景" : "还没有场景素材") +
      "</b>" +
      (items.length
        ? "试试其他名称或清空搜索。"
        : "点击「添加场景」导入第一张背景图或像素风场景。") +
      "</div>";
    return;
  }
  grid.innerHTML = filtered
    .map((x) => {
      const url = x.blob ? URL.createObjectURL(x.blob) : x.preview_url || "";
      if (url && x.blob) sceneObjectUrls.push(url);
      return sceneCardMarkup(x, url);
    })
    .join("");
  grid
    .querySelectorAll("[data-delete-scene]")
    .forEach((b) =>
      b.addEventListener("click", () => deleteScene(b.dataset.deleteScene)),
    );
  grid
    .querySelectorAll("[data-preview-scene]")
    .forEach((b) =>
      b.addEventListener("click", () => previewScene(b.dataset.previewScene)),
    );
}
async function loadScenes() {
  try {
    if (LOCAL_MODE) {
      currentScenes = await localSceneRequest("readonly");
    } else {
      currentScenes = await apiFetch("/api/scenes");
    }
    renderScenes(currentScenes);
    document.getElementById("sceneHint").textContent = LOCAL_MODE
      ? "本地素材库 · 图片原文件保存在当前浏览器"
      : "项目素材库 · 图片文件保存在项目 uploads/scenes 目录";
  } catch (e) {
    currentScenes = [];
    renderScenes([]);
    document.getElementById("sceneHint").textContent = e.message;
    toast("读取场景素材失败：" + e.message);
  }
}
function openSceneModal() {
  document.getElementById("sceneName").value = "";
  document.getElementById("sceneCategory").value = "背景场景";
  document.getElementById("sceneDescription").value = "";
  document.getElementById("sceneModalFiles").value = "";
  document.getElementById("sceneModalFileName").textContent =
    "可一次选择多张图片；单个文件最大 20MB。";
  document.getElementById("sceneModalPreview").hidden = true;
  document.getElementById("sceneModalError").style.display = "none";
  document.getElementById("sceneModalBackdrop").classList.add("show");
}
function closeSceneModal() {
  document.getElementById("sceneModalBackdrop").classList.remove("show");
}
function chooseSceneFiles(files) {
  const valid = [...files];
  document.getElementById("sceneModalFiles").files = files;
  document.getElementById("sceneModalFileName").textContent = valid.length
    ? valid.map((f) => f.name + " · " + formatBytes(f.size)).join("；")
    : "可一次选择多张图片；单个文件最大 20MB。";
  const f = valid[0];
  const preview = document.getElementById("sceneModalPreview");
  if (f && !isPixelSource(f)) {
    preview.src = URL.createObjectURL(f);
    preview.hidden = false;
  } else preview.hidden = true;
  if (valid.length === 1 && !document.getElementById("sceneName").value)
    document.getElementById("sceneName").value = valid[0].name.replace(
      /\.[^.]+$/,
      "",
    );
}
async function saveScenesFromFiles(fileList) {
  const files = [...fileList];
  if (!files.length) {
    throw new Error("请先选择场景文件");
  }
  if (files.length > 50) throw new Error("一次最多导入 50 个文件");
  const allowed = [
    "png",
    "jpg",
    "jpeg",
    "webp",
    "gif",
    "bmp",
    "ase",
    "aseprite",
  ];
  for (const f of files) {
    if (!allowed.includes(sceneExt(f.name)))
      throw new Error("不支持的文件格式：" + f.name);
    if (f.size > 20 * 1024 * 1024)
      throw new Error("单个文件不能超过 20MB：" + f.name);
    if (!f.size) throw new Error("文件为空：" + f.name);
  }
  const btn = document.getElementById("saveSceneBtn");
  btn.disabled = true;
  btn.textContent = "正在导入…";
  try {
    if (LOCAL_MODE) {
      for (let i = 0; i < files.length; i++) {
        const f = files[i];
        const record = {
          id: "scene_" + Date.now() + "_" + Math.random().toString(16).slice(2),
          name:
            files.length === 1
              ? document.getElementById("sceneName").value.trim() ||
                f.name.replace(/\.[^.]+$/, "")
              : f.name.replace(/\.[^.]+$/, ""),
          category: isPixelSource(f)
            ? "像素场景"
            : document.getElementById("sceneCategory").value || "背景场景",
          description:
            files.length === 1
              ? document.getElementById("sceneDescription").value.trim()
              : "",
          file_name: f.name,
          size: f.size,
          mime_type: f.type,
          blob: f,
          pixel_art:
            isPixelSource(f) ||
            document.getElementById("sceneCategory").value === "像素场景",
          created_at: new Date().toISOString(),
        };
        await localSceneRequest("readwrite", record);
      }
    } else {
      for (const f of files) {
        const form = new FormData();
        form.append(
          "name",
          files.length === 1
            ? document.getElementById("sceneName").value.trim() ||
                f.name.replace(/\.[^.]+$/, "")
            : f.name.replace(/\.[^.]+$/, ""),
        );
        form.append(
          "category",
          isPixelSource(f)
            ? "像素场景"
            : document.getElementById("sceneCategory").value,
        );
        form.append(
          "description",
          files.length === 1
            ? document.getElementById("sceneDescription").value.trim()
            : "",
        );
        form.append("scene_file", f);
        const resp = await fetch(API("/api/scenes"), {
          method: "POST",
          body: form,
        });
        if (!resp.ok) {
          const body = await resp.json().catch(() => ({}));
          throw new Error(body.detail || "场景导入失败");
        }
      }
    }
    closeSceneModal();
    toast("成功导入 " + files.length + " 个场景");
    await loadScenes();
  } finally {
    btn.disabled = false;
    btn.textContent = "导入场景";
  }
}
async function deleteScene(id) {
  if (!confirm("确定删除这个场景素材吗？")) return;
  try {
    if (LOCAL_MODE) {
      const db = await openSceneDB();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(LOCAL_SCENES_STORE, "readwrite");
        tx.objectStore(LOCAL_SCENES_STORE).delete(id);
        tx.oncomplete = resolve;
        tx.onerror = () => reject(tx.error);
      });
      db.close();
    } else {
      const r = await fetch(API("/api/scenes/" + encodeURIComponent(id)), {
        method: "DELETE",
      });
      if (!r.ok) throw new Error("删除失败");
    }
    toast("场景已删除");
    await loadScenes();
  } catch (e) {
    toast("删除失败：" + e.message);
  }
}
function previewScene(id) {
  const item = currentScenes.find((x) => String(x.id) === String(id));
  if (!item) return;
  let url = "";
  if (item.blob) {
    url = URL.createObjectURL(item.blob);
    sceneObjectUrls.push(url);
  } else url = item.preview_url || "";
  if (url) {
    const w = window.open("", "_blank");
    if (w) {
      w.document.write(
        "<title>" +
          safe(item.name) +
          '</title><style>body{margin:0;background:#101827;display:grid;place-items:center;min-height:100vh}img{max-width:100vw;max-height:100vh;object-fit:contain}</style><img src="' +
          url +
          '">',
      );
      w.document.close();
    } else toast("浏览器拦截了预览窗口，请允许弹出窗口");
  } else toast("这是 Aseprite 源文件，请导出 PNG 后即可预览");
}
document
  .getElementById("addSceneBtn")
  .addEventListener("click", openSceneModal);
document
  .getElementById("chooseScenesBtn")
  .addEventListener("click", () =>
    document.getElementById("sceneFiles").click(),
  );
document.getElementById("sceneFiles").addEventListener("change", (e) => {
  if (e.target.files.length) {
    openSceneModal();
    document.getElementById("sceneModalFiles").files = e.target.files;
    chooseSceneFiles(e.target.files);
  }
});
document
  .getElementById("sceneModalFiles")
  .addEventListener("change", (e) => chooseSceneFiles(e.target.files));
document.getElementById("saveSceneBtn").addEventListener("click", async () => {
  const err = document.getElementById("sceneModalError");
  err.style.display = "none";
  try {
    await saveScenesFromFiles(document.getElementById("sceneModalFiles").files);
  } catch (e) {
    err.textContent = e.message;
    err.style.display = "block";
  }
});
document
  .getElementById("sceneSearch")
  .addEventListener("input", () => renderScenes(currentScenes));
const sceneDrop = document.getElementById("sceneDrop");
sceneDrop.addEventListener("dragover", (e) => {
  e.preventDefault();
  sceneDrop.classList.add("dragover");
});
sceneDrop.addEventListener("dragleave", () =>
  sceneDrop.classList.remove("dragover"),
);
sceneDrop.addEventListener("drop", (e) => {
  e.preventDefault();
  sceneDrop.classList.remove("dragover");
  if (e.dataTransfer.files.length) {
    openSceneModal();
    chooseSceneFiles(e.dataTransfer.files);
  }
});
