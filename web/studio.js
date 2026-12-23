const $ = (id) => document.getElementById(id);
const pretty = (obj) => JSON.stringify(obj, null, 2);
let book;
function notice(s) {
  $("status").textContent = s;
  const info = $("taskStatus");
  if (info) info.textContent = s;
}
function guard(fn) {
  return async (event) => {
    try {
      await fn(event);
    } catch (e) {
      notice(e.message);
    }
  };
}
let mode = {},
  section = 0,
  draftBook,
  active = 0,
  dirty = false,
  working = false,
  assetPerson,
  assetScene,
  expression = "默认";
const view = $("view"),
  emotions = [
    "平静",
    "疑惑",
    "惊讶",
    "焦急",
    "愤怒",
    "悲伤",
    "恐惧",
    "坚定",
    "微笑",
    "痛苦",
    "震惊",
    "急切",
    "担忧",
  ];
const copy = structuredClone;
function el(parent, tag, text = "", attrs = {}) {
  const x = document.createElement(tag);
  x.textContent = text;
  Object.assign(x, attrs);
  parent.append(x);
  return x;
}
function btn(parent, text, fn, hot = false) {
  return el(parent, "button", text, {
    className: hot ? "hot" : "",
    onclick: guard(fn),
  });
}
function group(title) {
  const g = el(view, "fieldset");
  el(g, "legend", title);
  return g;
}
function field(
  parent,
  label,
  item,
  key,
  options = null,
  multi = false,
  onChange = null,
) {
  const l = el(parent, "label", label);
  const x = el(l, options ? "select" : multi ? "textarea" : "input");
  x.setAttribute("aria-label", label);
  if (multi) x.rows = 3;
  if (options)
    for (const opt of options)
      x.append(
        Array.isArray(opt) ? new Option(opt[1], opt[0]) : new Option(opt, opt),
      );
  x.value = item[key] ?? "";
  x.oninput = () => {
    const old = item[key];
    item[key] = x.value;
    dirty = true;
    if (onChange) onChange(x.value, old);
  };
  return x;
}
async function api(stage, data) {
  let r = await fetch((stage === "check" ? "/studio/" : "/jobs/") + stage, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  let result = await r.json();
  while (result.job) {
    await new Promise((done) => setTimeout(done, 850));
    r = await fetch("/jobs/" + result.job, { cache: "no-store" });
    result = await r.json();
  }
  if (!r.ok) throw Error(result.detail);
  return result;
}
async function job(fn) {
  if (working) return;
  working = true;
  $("view").inert = true;
  $("pages").inert = true;
  $("project").disabled = true;
  try {
    await fn();
  } finally {
    working = false;
    $("view").inert = false;
    $("pages").inert = false;
    $("project").disabled = false;
  }
}
let originalMode = false;
function clearReader() {
  book = null;
  compiled = [];
  nodesById.clear();
  originalMode = false;
  $("choices").replaceChildren();
  $("text").textContent = "等待你审核原著设定";
  $("speaker").textContent = "";
  $("portrait").hidden = true;
  $("endNotice").hidden = true;
  $("stage").style.backgroundImage = "";
  $("tag").textContent = "占位背景";
  $("progress").textContent = "";
  $("original").disabled = true;
}
function paint(n) {
  const a = book.assets;
  const bg = imageURL(a["scene/" + n.sceneId] || a["景/" + n.scene]);
  const img = imageURL(
    a["actor/" + n.characterId + "/" + n.face] ||
      a["actor/" + n.characterId + "/默认"] ||
      a[n.speaker + "/" + n.face] ||
      a[n.speaker + "/*"],
  );
  $("stage").style.backgroundImage = bg
    ? "url(" + bg + ")"
    : book.version === 2
      ? stagePlaceholder(n)
      : "";
  $("portrait").hidden = !n.speaker;
  if (n.speaker) $("portrait").src = img || portrait(n);
  $("tag").textContent = [
    n.scene,
    n.invented ? n.origin : "",
    !bg ? "占位背景" : "",
    n.speaker && !img ? "占位立绘" : "",
  ]
    .filter(Boolean)
    .join(" · ");
  $("original").disabled = book.version !== 2;
  $("progress").textContent =
    "#" +
    n.original +
    "　" +
    (n.origin || (n.invented ? "改编" : "原著")) +
    (n.edited ? " · 已编辑" : "") +
    "　L" +
    n.line +
    (n.speaker ? " · " + n.face : "");
  if (section === 2 && !dirty) {
    active = n.original;
    render();
  }
}
function render() {
  $("pages").replaceChildren();
  ["原文", "设定", "剧本", "素材"].forEach((t, i) => {
    btn(
      $("pages"),
      t,
      () => {
        section = i;
        render();
        view.parentElement.scrollTop = 0;
      },
      section === i,
    ).disabled =
      i > 0 &&
      (!draftBook ||
        draftBook.version !== 2 ||
        (i === 2 && !draftBook.nodes.length));
  });
  view.replaceChildren();
  [upload, canon, editor, assets][section]();
}
let input = { title: "", text: "" };
function upload() {
  el(
    view,
    "small",
    mode.model ? "语言模型 · " + mode.model : "未配置语言模型 · 仅可导入项目",
  );
  btn(view, "测试模型连接", () =>
    job(async () => {
      notice("连接测试中 · 只发送简短测试指令");
      const r = await api("connect", {});
      notice(
        "连接成功 · " + r.backend + " / " + r.model + " · " + r.elapsed + " 秒",
      );
    }),
  );
  if (!mode.model)
    el(
      view,
      "p",
      "在本机 .env 配置 LLM_API_KEY 后重启。未配置时仍可导入作品。",
    );
  if (mode.sample)
    btn(
      view,
      "打开已复核作品",
      async () => load(await (await fetch("/sample")).json()),
      true,
    );
  const file = el(
    el(view, "label", "选择 UTF-8 小说 TXT", { className: "upload" }),
    "input",
    "",
    { type: "file", accept: ".txt", id: "txt" },
  );
  file.onchange = guard(async () => {
    const f = file.files[0];
    input = { title: f.name.replace(/\.txt$/i, ""), text: await f.text() };
    render();
  });
  field(view, "作品名称", input, "title");
  field(view, "小说原文 · 最多 3000 字符", input, "text", null, true).rows = 12;
  el(
    view,
    "p",
    "分析将把原文交给上方模型。人物、场景和事件经你审核后才会改编。",
  );
  btn(
    view,
    "分析小说",
    () =>
      job(async () => {
        notice("1/3　提取事件与世界规则…");
        let b = (await api("analyze", input)).book;
        for (const [s, msg] of [
          ["cast", "2/3　提取人物与关系"],
          ["scenes", "3/3　定位场景"],
        ]) {
          notice(msg + "…");
          b = (await api(s, { book: b })).book;
        }
        clearReader();
        draftBook = b;
        section = 1;
        dirty = false;
        render();
        notice("请审核右侧设定，核对原文行号。");
      }),
    true,
  ).disabled = !mode.model;
  btn(view, "载入旧版程序测试样例", async () =>
    load(await (await fetch("/example.json")).json()),
  );
}
function canon() {
  const b = draftBook,
    c = b.canon;
  field(view, "标题", b, "title");
  const original = el(view, "details");
  el(original, "summary", "逐行核对原文");
  el(
    original,
    "pre",
    b.source
      .map((s, i) => (s ? i + 1 + "　" + s : ""))
      .filter(Boolean)
      .join("\n"),
  );
  field(view, "世界规则", c, "world", null, true);
  for (const line of c.ruleLines || [])
    el(view, "small", "原文 L" + line + " " + b.source[line - 1]);
  if (!c.characters.some((p) => p.id === c.viewpoint))
    c.viewpoint = c.characters[0]?.id;
  field(
    view,
    "玩家视角",
    c,
    "viewpoint",
    c.characters.map((p) => [p.id, p.name]),
  );
  function list(arr, title, blank, fields) {
    arr.forEach((item, i) => {
      const g = group(
        title + " " + (i + 1) + (item.invented ? " · AI 新增" : ""),
      );
      fields(g, item);
      btn(g, "移除" + title, () => {
        if (arr === c.characters) {
          if (b.nodes.some((n) => n.characterId === item.id))
            throw Error("请先为引用这个角色的台词更换说话人");
          c.social_graph = c.social_graph.filter(
            (e) => e.from !== item.name && e.to !== item.name,
          );
        }
        if (arr === c.locations && b.nodes.some((n) => n.sceneId === item.id))
          throw Error("请先为引用此场景的节点更换场景");
        arr.splice(i, 1);
        dirty = true;
        render();
      });
    });
    btn(view, "＋ " + title, () => {
      arr.push(blank());
      dirty = true;
      render();
    });
  }
  list(
    c.characters,
    "人物",
    () => ({
      id: crypto.randomUUID(),
      name: "新人物",
      description: "",
      appearance: "",
    }),
    (g, p) => {
      field(g, "姓名", p, "name", null, false, (name, old) => {
        for (const edge of c.social_graph)
          for (const k of ["from", "to"]) if (edge[k] === old) edge[k] = name;
        for (const n of b.nodes) if (n.characterId === p.id) n.speaker = name;
      }).onchange = render;
      field(g, "身份与动机", p, "description", null, true);
      field(g, "固定外貌", p, "appearance", null, true);
      if (p.lines?.length) {
        const details = el(g, "details");
        el(details, "summary", "查看原文证据");
        for (const line of p.lines)
          el(details, "p", "L" + line + " " + b.source[line - 1]);
      }
      el(
        g,
        "small",
        p.id + (p.lines?.length ? " · L" + p.lines.join(", ") : ""),
      );
    },
  );
  const names = c.characters.map((p) => p.name);
  list(
    c.social_graph,
    "关系",
    () => ({ from: names[0], to: names[1], description: "" }),
    (g, e) => {
      field(g, "人物", e, "from", names);
      field(g, "关联人物", e, "to", names);
      field(g, "关系说明", e, "description");
    },
  );
  list(
    c.locations,
    "场景",
    () => ({
      id: crypto.randomUUID(),
      line: "1",
      name: "新场景",
      description: "",
    }),
    (g, s) => {
      field(g, "名称", s, "name", null, false, (v) => {
        for (const n of b.nodes) if (n.sceneId === s.id) n.scene = v;
      });
      field(g, "首次出现行号", s, "line");
      field(g, "环境", s, "description", null, true);
    },
  );
  list(
    c.events,
    "事件",
    () => ({ line: "1", description: "" }),
    (g, e) => {
      field(g, "原文行号", e, "line");
      field(g, "事件", e, "description", null, true);
    },
  );
  if (b.nodes.length) btn(view, "应用设定到现有剧本", () => job(() => apply()));
  btn(
    view,
    b.nodes.length ? "审核并重新改编" : "确认设定并改编",
    () =>
      job(async () => {
        if (
          b.nodes.length &&
          !confirm("重新生成将替换剧本，请先导出备份。继续？")
        )
          return;
        notice("4/6　识别说话人、情绪及场景…");
        const r = await api("dialogue", { approved: true, book: b });
        draftBook = r.book;
        active = 0;
        section = 2;
        await apply();
        notice("主线已保留。请检查说话人与分歧建议，再点「AI 设计分支」。");
      }),
    true,
  ).disabled = !mode.model;
}
async function design() {
  notice("5/6　寻找分歧与新结局…");
  const result = await api("branches", { approved: true, book: draftBook });
  accept(result);
  await apply(true);
}
function accept(r) {
  originalMode = false;
  book = r.book;
  draftBook = copy(book);
  dirty = false;
  compiled = r.tree;
  buildIndex(compiled);
  const row = r.tree.find((n) => n.original === active) || r.tree[0];
  active = row.original;
  renderNode(row.id);
  render();
  notice(
    (book.runId ? "本机记录 · runs/" + book.runId + "\n" : "") +
      book.title +
      " · " +
      book.mode +
      " · " +
      book.nodes.length +
      " 个节点\n" +
      (r.warnings || []).join("\n"),
  );
}
async function apply(audit = false) {
  notice(audit ? "6/6　模型检查动机与世界规则…" : "检查主线与跳转…");
  const r = await api(audit ? "audit" : "check", { book: draftBook });
  accept(r);
  if (audit)
    notice(
      "本机记录 · runs/" +
        r.runId +
        "\n模型复核 · 仍需作者确认\n" +
        (r.warnings.join("\n") || "未报告冲突"),
    );
}
async function load(b) {
  active = 0;
  if (!b.nodes.length && b.version === 2) {
    clearReader();
    draftBook = b;
    section = 1;
    render();
    return;
  }
  const r = await api("check", { book: b });
  section = b.version === 2 ? 2 : 0;
  accept(r);
  if (section === 0) notice("旧版项目 · 只读试玩 · 固定模板仅供程序测试");
}
function editor() {
  const b = draftBook,
    ns = b.nodes;
  const n = ns.find((x) => x.id === active) || ns[0];
  active = n.id;
  const titles = ns.map((x) => [
    x.id,
    "#" +
      x.id +
      " " +
      x.origin +
      " · " +
      (x.speaker || "旁白") +
      " " +
      x.text.slice(0, 14),
  ]);
  const jump = el(view, "select", "", { id: "node" });
  jump.setAttribute("aria-label", "选择剧情节点");
  for (const [k, t] of titles) jump.append(new Option(t, k));
  jump.value = active;
  jump.onchange = () => {
    active = +jump.value;
    originalMode = false;
    buildIndex(compiled);
    const row = compiled.find((x) => x.original === active);
    if (row) renderNode(row.id);
    render();
  };
  el(
    view,
    "small",
    n.origin + " · 依据 L" + n.line + " " + b.source[n.line - 1],
  );
  if (n.invented && n.origin === "AI 新增")
    el(view, "small", "请核对新增内容的身份、时空与因果。");
  const prediction = b.canon.modelTags?.[n.id];
  if (prediction)
    el(
      view,
      "small",
      "模型初判 · " +
        prediction.speaker +
        " / " +
        prediction.face +
        "　下方为结合原文证据后的可编辑结果",
    );
  if (n.reason) el(view, "p", n.reason);
  const routes = ns.filter((x) => x.choices.length > 1);
  if (routes.length) {
    const map = el(view, "details");
    el(map, "summary", "剧情路线 · " + routes.length + " 处分歧");
    for (const x of routes) {
      el(map, "small", "#" + x.id + " · " + x.scene + " · L" + x.line);
      btn(map, "查看分歧", () => {
        jump.value = x.id;
        jump.onchange();
      });
      for (const c of x.choices) {
        const target = ns.find((t) => t.id === c.nextId);
        btn(
          map,
          c.text + " → #" + c.nextId + " · " + (target?.origin || "未连接"),
          () => {
            jump.value = c.nextId;
            jump.onchange();
          },
        );
      }
    }
  }
  if (!ns.some((x) => x.invented) && mode.model) {
    const plans = (b.canon.decisions ??= []);
    const box = group("分歧建议 · 可修改");
    for (const [i, d] of plans.entries()) {
      field(box, "在此处之后", d, "after", titles.slice(0, -1));
      field(box, "原著行动", d, "main");
      field(box, "替代行动", d, "alternative");
      field(box, "续写要求（可选）", d, "guide", null, true);
      btn(box, "移除建议", () => {
        plans.splice(i, 1);
        render();
      });
    }
    if (!plans.length) el(box, "small", "留空时由模型寻找抉择。");
    if (n.choices.length && plans.length < 4)
      btn(box, "＋ 在当前节点分歧", () => {
        plans.push({
          after: String(n.id),
          main: "沿原著继续",
          alternative: "",
        });
        render();
      });
    btn(box, "AI 设计分支", () => job(design), true);
  }
  const g = group("演出");
  field(
    g,
    "说话人",
    n,
    "characterId",
    [["", "旁白"], ...b.canon.characters.map((c) => [c.id, c.name])],
    false,
    (id) => {
      n.speaker = b.canon.characters.find((c) => c.id === id)?.name || "";
      n.edited = true;
    },
  );
  field(
    g,
    "表情",
    n,
    "face",
    [...new Set([n.face, ...emotions])],
    false,
    () => (n.edited = true),
  );
  field(
    g,
    "场景",
    n,
    "sceneId",
    b.canon.locations.map((c) => [c.id, c.name]),
    false,
    (id) => {
      n.scene = b.canon.locations.find((c) => c.id === id).name;
      n.edited = true;
    },
  );
  field(g, "台词或旁白", n, "text", null, true, () => (n.edited = true)).id =
    "lineText";
  if (!n.invented)
    btn(g, "恢复原文", () => {
      n.text = originalParts(b)[n.id];
      dirty = true;
      render();
    });
  n.choices.forEach((c, i) => {
    const fixed = !n.invented && !i;
    const box = group(fixed ? "原著路线 · 顺序锁定" : "选项 " + (i + 1));
    field(box, "按钮文字", c, "text");
    if (fixed) el(box, "small", "→ #" + c.nextId);
    else {
      field(
        box,
        "连接到",
        c,
        "nextId",
        titles.filter(
          ([id]) =>
            id !== n.id && (n.invented || ns.find((x) => x.id === id).invented),
        ),
        false,
        (id) => (c.nextId = +id),
      );
      btn(box, "移除连线", () => {
        n.choices.splice(i, 1);
        dirty = true;
        render();
      });
    }
  });
  if (n.invented || n.choices.length) {
    btn(view, "＋ 新剧情", () => {
      const id = 1 + Math.max(...ns.map((x) => x.id));
      ns.push({
        ...n,
        id,
        origin: "作者新增",
        reason: "",
        invented: true,
        text: "新的剧情",
        choices: [],
      });
      n.choices.push({ text: "新的选择", nextId: id });
      dirty = true;
      render();
    });
    const alt = ns.find((x) => x.id !== n.id && (x.invented || n.invented));
    if (alt)
      btn(view, "＋ 连接已有节点", () => {
        n.choices.push({ text: "新的选择", nextId: alt.id });
        dirty = true;
        render();
      });
  } else el(view, "small", "原著结局 · 请在此前的节点创建分歧");
  if (n.invented)
    btn(view, "删除此节点", () => {
      if (!confirm("删除此节点及仅由它通往的新增剧情？")) return;
      for (const x of ns)
        x.choices = x.choices.filter((c) => c.nextId !== n.id);
      const seen = new Set();
      function walk(id) {
        if (seen.has(id)) return;
        seen.add(id);
        ns.find((x) => x.id === id)?.choices.forEach((c) => walk(c.nextId));
      }
      walk(0);
      b.nodes = ns.filter((x) => !x.invented || seen.has(x.id));
      active = 0;
      dirty = true;
      render();
    });
  btn(view, "应用并试玩", () => job(() => apply()), true);
  if (mode.model) {
    btn(view, "AI 复核", () => job(() => apply(true)));
  }
}
function originalParts(b) {
  return b.source
    .filter((s) => s.trim())
    .flatMap((s) => s.split(/(“[^”]*”|「[^」]*」|"[^"]*")/).filter(Boolean));
}
$("project").onchange = guard(async (e) => {
  await load(JSON.parse(await e.target.files[0].text()));
  e.target.value = "";
});
$("reset").onclick = () => {
  if (book) {
    originalMode = false;
    buildIndex(compiled);
    renderNode(0);
  }
};
let compiled = [];
$("original").onclick = () => {
  if (book?.version !== 2) return;
  const parts = originalParts(book);
  const rows = book.nodes
    .filter((n) => !n.invented)
    .map((n) => ({
      ...n,
      original: n.id,
      text: parts[n.id],
      edited: false,
      choices: n.choices.slice(0, 1).map((c) => ({ ...c, text: "继续" })),
    }));
  originalMode = true;
  buildIndex(rows);
  renderNode(0);
  notice("原文直读 · 点击从头阅读返回互动版");
};
$("save").onclick = guard(() => {
  if (!book) throw Error("请先生成或导入剧本");
  localStorage.setItem(
    "isle",
    JSON.stringify({
      nodes: book.nodes,
      currentId,
      originalMode,
    }),
  );
  notice("已保存当前进度");
});
$("restore").onclick = guard(() => {
  const slot = JSON.parse(localStorage.getItem("isle"));
  if (!book || !slot || pretty(slot.nodes) !== pretty(book.nodes))
    throw Error("没有匹配此剧本的存档");
  if (slot.originalMode) $("original").click();
  else {
    originalMode = false;
    buildIndex(compiled);
  }
  renderNode(slot.currentId);
  notice("已恢复进度");
});
$("export").onclick = guard(() => {
  if (!draftBook) throw Error("请先分析或导入作品");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([pretty(draftBook)], { type: "application/json" }),
  );
  a.download = draftBook.title + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
guard(async () => {
  mode = await (await fetch("/mode")).json();
  if (mode.sample) {
    const b = await (await fetch("/sample")).json();
    input = { title: b.title, text: b.source.join("\n") };
    await load(b);
    return;
  }
  $("text").textContent = "导入小说，或载入已有作品";
  $("tag").textContent = "占位背景";
  render();
})();
