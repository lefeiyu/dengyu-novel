// Character studio: characters are stored inside each work's story document, so local and API modes share one data model.
let editingCharacterId = null,
  characterDraftPortrait = "",
  characterDraftExpressions = [];
function charactersOfWork() {
  if (!storyData) storyData = { version: 1, chapters: [], characters: [] };
  if (!Array.isArray(storyData.characters)) storyData.characters = [];
  return storyData.characters;
}
async function openCharacterChooser() {
  try {
    await loadWorks();
    const list = document.getElementById("characterWorkList");
    if (!allWorks.length) {
      list.innerHTML =
        '<div class="story-no-works">你还没有创建作品。<br>先创建一部作品，再开始建立人物档案。<br><button class="primary" onclick="closeCharacterChooser();openWorkModal(\'create\')">＋ 创建第一部作品</button></div>';
    } else {
      list.innerHTML = allWorks
        .map(
          (w) =>
            `<button class="character-work-option" data-character-work="${safe(w.id)}"><img src="${safe(w.cover_url || "")}" onerror="this.style.visibility='hidden'" alt=""><span style="flex:1;min-width:0"><strong>${safe(w.title || "未命名作品")}</strong><small>${safe((w.tags || []).join(" · ") || "未设置标签")} · ${w.status === "published" ? "已发布" : "草稿"}</small><small>${safe(w.description || "暂无简介")}</small></span><span style="color:var(--b);font-size:11px">进入 →</span></button>`,
        )
        .join("");
      list
        .querySelectorAll("[data-character-work]")
        .forEach((b) =>
          b.addEventListener("click", () =>
            enterCharacterStudio(b.dataset.characterWork),
          ),
        );
    }
    document.getElementById("characterChooserBackdrop").classList.add("show");
  } catch (e) {
    toast("读取作品失败：" + e.message);
  }
}
function closeCharacterChooser() {
  document.getElementById("characterChooserBackdrop").classList.remove("show");
}
async function enterCharacterStudio(workId) {
  const work = allWorks.find((w) => String(w.id) === String(workId));
  if (!work) return;
  closeCharacterChooser();
  activeStoryWork = work;
  try {
    storyData = await getStory(workId);
    if (!storyData.chapters) storyData.chapters = [];
    charactersOfWork();
    document.getElementById("characterWorkMeta").textContent =
      work.title + " · " + (work.tags || []).join(" / ");
    const cover = document.getElementById("characterWorkCover");
    cover.src = work.cover_url || "";
    cover.style.display = work.cover_url ? "block" : "none";
    renderCharacterGrid();
    page("人物设定");
  } catch (e) {
    toast("打开人物设定失败：" + e.message);
  }
}
function renderCharacterGrid() {
  const grid = document.getElementById("characterGrid"),
    items = charactersOfWork();
  if (!items.length) {
    grid.className = "";
    grid.innerHTML =
      '<div class="character-empty"><div class="qicon">♙</div><b style="display:block;color:var(--ink);margin-bottom:7px">这部作品还没有角色</b>先创建主要人物，再为他们添加立绘、表情和对话风格。<br><button class="primary" style="margin-top:15px" onclick="createCharacter()">＋ 创建第一个角色</button></div>';
    return;
  }
  grid.className = "character-grid";
  grid.innerHTML = items
    .map(
      (c) =>
        `<article class="character-card" data-character-card="${safe(c.id)}"><div class="character-card-art">${c.portrait ? `<img src="${safe(c.portrait)}" alt="${safe(c.name)}">` : "<span>尚未上传立绘</span>"}</div><div class="character-card-info"><b>${safe(c.name || "未命名角色")}</b><small>${safe(c.role || "未设置角色定位")} · ${(c.expressions || []).length} 个表情</small><small>${safe((c.bio || "").slice(0, 65) || "还没有填写人物设定")}</small><div style="display:flex;justify-content:flex-end;margin-top:8px"><button class="danger-link" data-delete-character="${safe(c.id)}">删除角色</button></div></div></article>`,
    )
    .join("");
  grid.querySelectorAll("[data-character-card]").forEach((card) =>
    card.addEventListener("click", (e) => {
      if (e.target.closest("[data-delete-character]")) return;
      editCharacter(card.dataset.characterCard);
    }),
  );
  grid.querySelectorAll("[data-delete-character]").forEach((btn) =>
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const id = btn.dataset.deleteCharacter;
      if (!confirm("确定删除这个角色吗？")) return;
      const items = charactersOfWork();
      storyData.characters = items.filter((c) => c.id !== id);
      try {
        await persistStory(false);
        renderCharacterGrid();
        toast("角色已删除");
      } catch (err) {
        toast("删除后保存失败：" + err.message);
      }
    }),
  );
}
function createCharacter() {
  editingCharacterId = null;
  characterDraftPortrait = "";
  characterDraftExpressions = [];
  openCharacterEditor({
    id: makeId("character"),
    name: "",
    role: "",
    age: "",
    pronouns: "",
    bio: "",
    relations: "",
    voice: "",
    sampleLines: "",
    portrait: "",
    expressions: [],
    dialogueStyle: {
      bubble: "soft",
      decoration: "minimal",
      nameColor: "#2563eb",
    },
  });
}
function editCharacter(id) {
  const c = charactersOfWork().find((x) => x.id === id);
  if (!c) return;
  editingCharacterId = id;
  characterDraftPortrait = c.portrait || "";
  characterDraftExpressions = JSON.parse(JSON.stringify(c.expressions || []));
  openCharacterEditor(c);
}
function openCharacterEditor(c) {
  document.getElementById("characterEditorTitle").textContent =
    editingCharacterId ? "编辑角色" : "创建角色";
  document.getElementById("characterEditorSubtitle").textContent =
    (activeStoryWork?.title || "当前作品") + " · 角色资料与视觉设定";
  document.getElementById("characterName").value = c.name || "";
  document.getElementById("characterRole").value = c.role || "";
  document.getElementById("characterAge").value = c.age || "";
  document.getElementById("characterPronouns").value = c.pronouns || "";
  document.getElementById("characterBio").value = c.bio || "";
  document.getElementById("characterRelations").value = c.relations || "";
  document.getElementById("characterVoice").value = c.voice || "";
  document.getElementById("characterSampleLines").value = c.sampleLines || "";
  const st = c.dialogueStyle || {};
  document.getElementById("characterBubble").value = st.bubble || "soft";
  document.getElementById("characterDecoration").value =
    st.decoration || "minimal";
  document.getElementById("characterNameColor").value =
    st.nameColor || "#2563eb";
  document.getElementById("characterPreviewLine").value =
    "这就是我平时说话的样子。";
  document.getElementById("characterPortraitFile").value = "";
  document.getElementById("characterExpressionFiles").value = "";
  renderCharacterPortrait();
  renderCharacterExpressions();
  updateCharacterDialoguePreview();
  document.getElementById("characterEditorBackdrop").classList.add("show");
}
function renderCharacterPortrait() {
  const img = document.getElementById("characterPortraitPreview"),
    ph = document.getElementById("characterArtPlaceholder");
  if (characterDraftPortrait) {
    img.src = characterDraftPortrait;
    img.style.display = "block";
    ph.style.display = "none";
  } else {
    img.removeAttribute("src");
    img.style.display = "none";
    ph.style.display = "block";
  }
}
function clearCharacterPortrait() {
  characterDraftPortrait = "";
  renderCharacterPortrait();
  updateCharacterDialoguePreview();
}
function renderCharacterExpressions() {
  const wrap = document.getElementById("characterExpressionList");
  wrap.innerHTML =
    characterDraftExpressions
      .map(
        (e, i) =>
          `<div class="expression-item" data-expression="${i}"><div class="expression-thumb">${e.image ? `<img src="${safe(e.image)}" alt="">` : "无图片"}</div><input data-expression-name value="${safe(e.name || "表情" + (i + 1))}" maxlength="30" aria-label="表情名称"><button type="button" data-remove-expression="${i}">移除</button></div>`,
      )
      .join("") || '<div class="form-help">还没有添加表情图。</div>';
  wrap.querySelectorAll("[data-remove-expression]").forEach((b) =>
    b.addEventListener("click", () => {
      readExpressionNames();
      characterDraftExpressions.splice(Number(b.dataset.removeExpression), 1);
      renderCharacterExpressions();
    }),
  );
  wrap.querySelectorAll("[data-expression-name]").forEach((inp) =>
    inp.addEventListener("input", () => {
      characterDraftExpressions[
        Number(inp.closest("[data-expression]").dataset.expression)
      ].name = inp.value;
    }),
  );
}
function readExpressionNames() {
  document.querySelectorAll("[data-expression-name]").forEach((inp) => {
    const i = Number(inp.closest("[data-expression]").dataset.expression);
    if (characterDraftExpressions[i])
      characterDraftExpressions[i].name = inp.value.trim();
  });
}
function characterImagePayloadSize() {
  return (
    (characterDraftPortrait || "").length +
    characterDraftExpressions.reduce((n, x) => n + (x.image || "").length, 0)
  );
}
async function addCharacterExpressions(files) {
  for (const f of files) {
    if (f.size > 350 * 1024) {
      toast("单张表情图片不能超过 350KB：" + f.name);
      continue;
    }
    if (!/^image\/(png|jpeg|webp)$/.test(f.type)) {
      continue;
    }
    const image = await fileAsDataURL(f);
    if (characterImagePayloadSize() + image.length > 3500000) {
      toast("当前角色图片总量已达到上限，请压缩图片或减少表情图");
      break;
    }
    characterDraftExpressions.push({
      id: makeId("expression"),
      name: f.name.replace(/\.[^.]+$/, ""),
      image,
    });
  }
  renderCharacterExpressions();
}
function updateCharacterDialoguePreview() {
  const preview = document.getElementById("characterDialoguePreview"),
    bubble = document.getElementById("characterBubble").value,
    deco = document.getElementById("characterDecoration").value,
    color = document.getElementById("characterNameColor").value;
  preview.dataset.bubble = bubble;
  preview.dataset.deco = deco;
  document.getElementById("characterDialogueName").textContent =
    document.getElementById("characterName").value.trim() || "角色名称";
  document.getElementById("characterDialogueName").style.color = color;
  document.getElementById("characterDialogueText").textContent =
    document.getElementById("characterPreviewLine").value || "角色台词预览";
  const av = document.getElementById("characterDialogueAvatar");
  av.innerHTML = characterDraftPortrait
    ? `<img src="${safe(characterDraftPortrait)}" alt="">`
    : "立绘";
}
function closeCharacterEditor() {
  document.getElementById("characterEditorBackdrop").classList.remove("show");
}
async function saveCharacter() {
  const name = document.getElementById("characterName").value.trim();
  if (!name) {
    toast("请先填写人物名称");
    document.getElementById("characterName").focus();
    return;
  }
  readExpressionNames();
  const id = editingCharacterId || makeId("character");
  const character = {
    id,
    name,
    role: document.getElementById("characterRole").value.trim(),
    age: document.getElementById("characterAge").value.trim(),
    pronouns: document.getElementById("characterPronouns").value.trim(),
    bio: document.getElementById("characterBio").value.trim(),
    relations: document.getElementById("characterRelations").value.trim(),
    voice: document.getElementById("characterVoice").value.trim(),
    sampleLines: document.getElementById("characterSampleLines").value.trim(),
    portrait: characterDraftPortrait,
    expressions: characterDraftExpressions,
    dialogueStyle: {
      bubble: document.getElementById("characterBubble").value,
      decoration: document.getElementById("characterDecoration").value,
      nameColor: document.getElementById("characterNameColor").value,
    },
    updated_at: new Date().toISOString(),
  };
  const items = charactersOfWork(),
    idx = items.findIndex((x) => x.id === id);
  if (idx >= 0) items[idx] = character;
  else items.push(character);
  const btn = document.getElementById("saveCharacterBtn");
  btn.disabled = true;
  btn.textContent = "正在保存…";
  try {
    await persistStory(false);
    closeCharacterEditor();
    renderCharacterGrid();
    toast(editingCharacterId ? "角色资料已更新" : "角色已创建");
  } catch (e) {
    toast("角色已更新到界面，但保存失败：" + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "保存角色";
  }
}
document
  .getElementById("characterPortraitFile")
  .addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 1200 * 1024) {
      toast("立绘文件不能超过 1.2MB，建议先压缩图片");
      e.target.value = "";
      return;
    }
    const image = await fileAsDataURL(f);
    if (
      image.length +
        characterDraftExpressions.reduce(
          (n, x) => n + (x.image || "").length,
          0,
        ) >
      3500000
    ) {
      toast("立绘与表情图总量不能超过约 2.6MB，请先减少表情图");
      e.target.value = "";
      return;
    }
    characterDraftPortrait = image;
    renderCharacterPortrait();
    updateCharacterDialoguePreview();
  });
document
  .getElementById("characterExpressionFiles")
  .addEventListener("change", async (e) => {
    await addCharacterExpressions(e.target.files);
    e.target.value = "";
  });
[
  "characterName",
  "characterPreviewLine",
  "characterBubble",
  "characterDecoration",
  "characterNameColor",
].forEach((id) =>
  document
    .getElementById(id)
    .addEventListener("input", updateCharacterDialoguePreview),
);
