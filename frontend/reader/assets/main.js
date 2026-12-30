const libraryHeader = document.querySelector("header");
const main = document.querySelector("main");
const library = JSON.parse(localStorage.getItem("sf.library") || "{}");
const save = () => localStorage.setItem("sf.library", JSON.stringify(library));
const state = (id) => (library[id] ??= {});
let view = 0;
function add(parent, tag, text = "", cls = "") {
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  parent.append(el);
  return el;
}
function button(parent, label, action, cls) {
  const b = add(parent, "button", label, cls);
  b.onclick = action;
  return b;
}
function art(parent, url, title, cls = "cover") {
  if (!url) return add(parent, "div", title, cls);
  const img = add(parent, "img", "", cls);
  img.src = url;
  img.alt = title;
}
async function load(path = "") {
  clearFilm(main.querySelector(".stage"));
  main.querySelector(".stage")?.sound?.close();
  if (!libraryHeader.isConnected) main.before(libraryHeader);
  const token = ++view;
  main.textContent = "加载中…";
  try {
    const response = await fetch("/api/reader/works" + path, {
      cache: "no-store",
    });
    if (!response.ok) throw Error();
    const data = await response.json();
    if (view !== token) return;
    main.replaceChildren();
    window.scrollTo(0, 0);
    return data;
  } catch {
    if (view === token) main.textContent = "暂时无法读取，作品可能已下架。";
  }
}
const unified = document.body.hasAttribute("data-unified");
const paths = { 推荐: "/", 书架: "/bookshelf", 记录: "/history", 我的: "/profile" };
let section = "推荐";

function navigate(path) {
  if (unified && location.pathname !== path)
    history.pushState({ section }, "", path);
}

function route() {
  section = history.state?.section || "推荐";
  const match = location.pathname.match(/^\/(book|read)\/(\d+)$/);
  if (match) return detail(Number(match[2]), match[1] === "read", true);
  const tab = Object.keys(paths).find(key => paths[key] === location.pathname);
  return home(tab || "推荐", true);
}

function personal(root, books, recent) {
  const links = add(root, "div", "", "personal-links");
  add(links, "h1", "我的灯屿");
  add(links, "small", "书架和阅读进度保存在此浏览器");
  for (const [name, tab, total] of [
    ["我的书架", "书架", books.filter(b => state(b.id).star).length],
    ["阅读记录", "记录", recent.length],
  ]) {
    const item = button(links, name, () => home(tab));
    add(item, "small", total + " 部  ›");
  }
  const studio = add(links, "a", "创作者中心");
  studio.href = "/creator";
  add(studio, "span", "管理作品  ›");
}

const filters = { query: "", channel: "全部", genre: "", sort: "推荐" };
const nav = libraryHeader.querySelectorAll("[data-tab]");
nav.forEach((el) => (el.onclick = () => home(el.dataset.tab)));
const workTags = (book) => book.tags.filter((tag) => tagKind(tag) !== "频道");

function openCategories(root, books, selectGenre) {
  const dialog = add(root, "dialog", "", "category-sheet");
  dialog.setAttribute("aria-label", "全部分类");
  const heading = add(dialog, "div", "", "sheet-heading");
  add(heading, "h2", "全部分类");
  const close = button(heading, "×", () => dialog.close());
  close.setAttribute("aria-label", "关闭分类");
  const groups = { ...genreGroups };
  const legacy = legacyGenres.filter((tag) => books.some((b) => b.tags.includes(tag)));
  if (legacy.length) groups["其他题材"] = legacy;
  for (const [name, options] of Object.entries(groups)) {
    const group = add(dialog, "section");
    add(group, "h3", name);
    const choices = add(group, "div", "", "genre-options");
    for (const tag of options) {
      const item = button(choices, tag, () => {
        dialog.close();
        selectGenre(tag);
      });
      item.setAttribute("aria-pressed", tag === filters.genre);
    }
  }
  dialog.onclose = () => dialog.remove();
  dialog.showModal();
}

function cardTags(book) {
  const tags = workTags(book);
  const match = filters.genre;
  if (match && tags.includes(match)) {
    return [match, ...tags.filter((tag) => tag !== match)];
  }
  return tags;
}
const progress = (b) => {
  const s = state(b.id);
  return !s.time
    ? "未读"
    : s.version === b.version
      ? "读至第 " + (s.chapter + 1) + " 章"
      : "已更新";
};
function cover(parent, b) {
  const frame = add(parent, "div", "", "jacket");
  if (b.cover) art(frame, b.cover, b.title);
  else {
    frame.dataset.design = b.id % 4;
    add(frame, "span", b.title);
  }
}
function empty(parent, title, copy, action, label) {
  const panel = add(parent, "section", "", "empty");
  add(panel, "h2", title);
  add(panel, "p", copy);
  if (action) button(panel, label, action, "primary");
}
function brand(root) {
  const logo = button(root, "灯屿", () => home("推荐"), "brand");
  logo.setAttribute("aria-label", "灯屿首页");
}
function card(parent, b, tab) {
  const item = button(parent, "", () => detail(b.id), "card");
  cover(item, b);
  const info = add(item, "div", "", "caption");
  add(info, "b", b.title);
  add(
    info,
    "small",
    tab === "推荐"
      ? cardTags(b).slice(0, 2).join(" · ") || "互动小说"
      : progress(b),
  );
  if (tab === "记录")
    add(
      info,
      "time",
      new Date(state(b.id).time).toLocaleString("zh-CN", {
        dateStyle: "medium",
        timeStyle: "short",
      }),
    );
}
function spotlight(parent, books, shelf) {
  const panel = add(parent, "section", "", "spotlight");
  let pos = 0;
  function show() {
    panel.replaceChildren();
    const book = books[pos];
    if (book.cover) art(panel, book.cover, "", "scenery");
    const content = add(panel, "div", "", "feature-copy");
    add(content, "small", shelf ? "✦  最近阅读" : "✦  本期精选");
    add(content, "h1", book.title);
    add(
      content,
      "p",
      shelf ? progress(book) : book.description || book.tags.join(" · "),
    );
    button(
      content,
      shelf && state(book.id).version === book.version ? "继续阅读 →" : "查看作品 →",
      () => detail(book.id, shelf),
      "light",
    );
    if (books.length > 1) {
      const dots = add(panel, "div", "", "dots");
      books.forEach((b, i) => {
        const dot = button(
          dots,
          "",
          () => {
            pos = i;
            show();
          },
          i === pos ? "active" : "",
        );
        dot.setAttribute("aria-label", "展示" + b.title);
      });
    }
  }
  show();
}
async function home(tab, restore = false) {
  if (!restore)
    Object.assign(filters, {
      query: "",
      genre: "",
      channel: "全部",
      sort: "推荐",
    });
  section = tab;
  navigate(paths[tab]);
  for (const el of nav)
    el.setAttribute("aria-current", el.dataset.tab === tab ? "page" : "false");
  const data = await load();
  if (!data) return;
  const browse = tab === "推荐";
  const recent = data
    .filter((b) => state(b.id).time)
    .sort((a, b) => state(b.id).time - state(a.id).time);
  const books = browse
    ? data
    : tab === "记录"
      ? recent
      : data.filter((b) => state(b.id).star);
  const root = add(main, "div", "", "library");
  const head = add(root, "div", "", "mast");
  brand(head);
  if (tab === "我的") return personal(root, data, recent);
  const search = add(head, "input");
  search.type = "search";
  search.placeholder = "搜索书名、简介或标签";
  search.setAttribute("aria-label", search.placeholder);
  search.value = filters.query;
  if (!browse) {
    add(root, "h1", tab === "书架" ? "我的书架" : "阅读记录");
    add(root, "small", books.length + " 部作品  ·  保存在此浏览器");
  }
  const bar = add(root, "div", "", "filters");
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", "频道");
  for (const name of Object.keys(genreShortcuts)) {
    button(bar, name, () => {
      filters.channel = name;
      if (browse) renderGenres();
      render();
    }).value = name;
  }

  const rail = browse ? add(root, "nav", "", "genre-rail") : null;
  function selectGenre(tag) {
    filters.genre = tag;
    renderGenres();
    render();
    const selected = rail.querySelector('[aria-pressed="true"]');
    selected.focus({ preventScroll: true });
    selected.scrollIntoView({ block: "nearest", inline: "center" });
  }
  function renderGenres() {
    const options = genreShortcuts[filters.channel].filter((tag) => standardGenres.has(tag));
    // Pin an uncommon active genre without expanding the shortcut list.
    if (filters.genre && !options.includes(filters.genre)) {
      options.unshift(filters.genre);
      options.pop();
    }
    rail.replaceChildren();
    for (const tag of ["", ...options]) {
      const item = button(rail, tag || "全部题材", () => selectGenre(tag));
      item.value = tag;
      item.setAttribute("aria-pressed", tag === filters.genre);
    }
    rail.querySelector('[aria-pressed="true"]').scrollIntoView({
      block: "nearest", inline: "center",
    });
  }
  if (browse) {
    bar.classList.add("channels");
    const more = button(bar, "全部分类", () => openCategories(root, books, selectGenre), "all-categories");
    more.setAttribute("aria-label", "全部分类");
    more.setAttribute("aria-haspopup", "dialog");
    rail.setAttribute("aria-label", "题材分类");
    renderGenres();
  } else {
    const tags = [...new Set(books.flatMap(workTags).filter(Boolean))];
    if (!tags.includes(filters.genre)) filters.genre = "";
    const select = add(bar, "select");
    select.setAttribute("aria-label", "题材分类");
    add(select, "option", "全部分类").value = "";
    for (const tag of tags) add(select, "option", tag);
    select.value = filters.genre;
    select.onchange = () => {
      filters.genre = select.value;
      render();
    };
  }
  search.oninput = () => {
    filters.query = search.value;
    render();
  };
  const results = add(root, "div");
  function render() {
    results.replaceChildren();
    bar
      .querySelectorAll("button[value]")
      .forEach((el) =>
        el.setAttribute("aria-pressed", el.value === filters.channel),
      );
    const { channel, genre, query, sort } = filters;
    const filtered = books.filter(
      (b) =>
        (channel === "全部" || b.tags.includes(channel)) &&
        (!genre || b.tags.includes(genre)) &&
        [b.title, b.description, ...b.tags]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    );
    if (browse && genre && !filtered.length && !query.trim()) {
      return empty(
        results,
        `暂无「${genre}」作品`,
        "这个频道暂时没有该题材的作品，去看看其他故事吧。",
        () => rail.firstElementChild.click(),
        "查看全部题材",
      );
    }
    if (!books.length) {
      if (browse)
        empty(results, "下一段故事，正在路上", "这里将展示已发布的互动小说。");
      else
        empty(
          results,
          tab === "书架" ? "书架还空着" : "还没有阅读记录",
          tab === "书架"
            ? "在作品详情点「加入书架」，把喜欢的故事留下。"
            : "开始阅读后，可以在这里接着读。",
          () => home("推荐"),
          "去发现",
        );
      return;
    }
    if (!filtered.length)
      return empty(
        results,
        "没有找到相关作品",
        "试试其他题材或关键词。",
        () => home(tab),
        "清空筛选",
      );
    if (!query.trim() && !genre && channel === "全部") {
      if (browse) spotlight(results, books.slice(0, 5), false);
      if (tab === "书架") {
        const last = recent.find((b) => state(b.id).star);
        if (last) spotlight(results, [last], true);
      }
    }
    if (browse) {
      const tabs = add(results, "div", "", "sort-tools");
      tabs.setAttribute("role", "group");
      tabs.setAttribute("aria-label", "排序方式");
      add(tabs, "span", "排序");
      for (const name of ["推荐", "热门", "最新"]) {
        button(
          tabs,
          name,
          () => {
            filters.sort = name;
            render();
          },
        ).setAttribute("aria-pressed", name === sort);
      }
      if (sort === "热门")
        return empty(results, "暂无热门排行", "暂时没有可用的全站阅读数据。");
      if (sort === "推荐") {
        const liked = new Set(recent.slice(0, 5).flatMap(workTags));
        const score = (b) => workTags(b).filter((t) => liked.has(t)).length;
        filtered.sort((a, b) => score(b) - score(a));
      }
    } else add(results, "h2", tab === "书架" ? "全部收藏" : "最近读过");
    const list = add(results, "div", "", tab === "记录" ? "history" : "books");
    filtered.forEach((b) => card(list, b, tab));
  }
  render();
}
async function detail(id, resumeDirectly = false, direct = false) {
  const book = await load("/" + id);
  if (!book) return;
  const s = state(id);
  if (resumeDirectly && s.version === book.version) return resumePage(book, s);
  if (direct && resumeDirectly) return play(book, 0, 0);
  navigate("/book/" + book.id);
  const root = add(main, "div", "", "library detail");
  button(
    root,
    "‹  返回" + (section === "推荐" ? "发现" : section),
    () => home(section, true),
    "return",
  );
  const hero = add(root, "section", "", "profile");
  if (book.cover) art(hero, book.cover, "", "scenery");
  cover(hero, book);
  const info = add(hero, "div", "", "info");
  add(info, "small", "互动小说   /   共 " + book.chapters.length + " 章");
  add(info, "h1", book.title);
  const tags = add(info, "div", "", "tags");
  book.tags.forEach((tag) => {
    const chip = add(tags, "span", tag);
    chip.dataset.kind = chip.title = tagKind(tag);
  });
  const actions = add(info, "div", "", "book-actions");
  const label = () => (s.star ? "移出书架" : "加入书架");
  button(actions, label(), (e) => {
    s.star = !s.star;
    save();
    e.currentTarget.textContent = label();
  });
  const resume = s.version === book.version;
  button(
    actions,
    resume ? "继续阅读" : "开始阅读",
    () => resume ? resumePage(book, s) : play(book, 0, 0),
    "primary",
  );
  const layout = add(root, "div", "", "columns");
  const left = add(layout, "div");
  add(left, "h2", "作品简介");
  add(left, "p", book.description || "暂无简介");
  if (book.characters.length) {
    add(left, "h2", "人物图鉴");
    const cast = add(left, "div", "", "portraits");
    for (const c of book.characters) {
      const item = add(cast, "article");
      if (c.portrait) art(item, c.portrait, c.name, "portrait");
      else add(item, "span", c.name?.slice(0, 1) || "人", "portrait");
      const bio = add(item, "div");
      add(bio, "b", c.name);
      add(bio, "small", [c.role, c.age].filter(Boolean).join(" · "));
      if (c.bio) add(bio, "p", c.bio);
    }
  }
  const list = add(layout, "div", "", "contents");
  add(list, "h2", "章节目录");
  if (s.slot?.version === book.version)
    button(list, "读取存档", () => resumePage(book, s.slot));
  book.chapters.forEach((ch, i) =>
    button(
      list,
      ch.title || "第" + (i + 1) + "章",
      () => play(book, i, 0),
      resume && i === s.chapter ? "current" : "",
    ),
  );
}
function resumePage(book, saved) {
  const chapter = saved.chapterId == null ? saved.chapter :
    book.chapters.findIndex(c=>c.id===saved.chapterId);
  const nodes = book.chapters[chapter]?.nodes;
  if (!nodes) return play(book, 0, 0);
  const index = saved.nodeId == null ? saved.index : nodes.findIndex(n => n.id === saved.nodeId);
  if (!nodes[index]?.type && index !== nodes.length) return play(book, chapter, 0);
  play(book, chapter, index, new Set(saved.flags || []), saved);
}

function play(book, chapter, index, incoming, restoring = null) {
  const fresh = !incoming || !!restoring;
  incoming ??= new Set();
  navigate("/read/" + book.id);
  const ch = book.chapters[chapter];
  // Saved flags already include this node's effects, which may disable its own entry.
  if (!restoring) index = nextVisible(ch.nodes, index, incoming);
  const n = ch.nodes[index] ?? { type: "end", text: "本章结束" };
  const flags = restoring ? incoming : applyEffects(n, incoming);
  const progress = { chapter, chapterId:ch.id, index, nodeId: n.id, flags: [...flags], version: book.version };
  Object.assign(state(book.id), progress, { time: Date.now() });
  libraryHeader.remove();
  let stage = main.querySelector(".stage");
  if (!stage) {
    main.replaceChildren();
    stage = add(main, "section", "", "stage");
    SceneNodes.init(book);
    stage.layers = new SceneLayers(stage, book);
    if (book.chapters.some(c => c.bgmTracks?.length || c.sfxTracks?.length))
      stage.sound = new StoryAudio();
  }
  if (stage.sound) {
    stage.sound.enter(ch, index, state(book.id), fresh, restoring);
    state(book.id).audio = stage.sound.snapshot();
  }
  save();
  stage.onclick = null;
  stage.classList.remove("linear");
  stage.querySelector(".scene-bar")?.remove();
  stage.querySelector(".box")?.remove();
  stage.layers.render(ch, index);
  const bar = add(stage, "nav", "", "scene-bar");
  const back = button(bar, "← 详情", () => detail(book.id), "back");
  back.title = "返回作品详情";
  add(bar, "span", ch.title || book.title, "chapter");
  const tools = add(bar, "div", "", "tools");
  stage.sound?.controls(tools);
  button(tools, "重读本章", () => play(book, chapter, 0), "restart").title = "重读本章";
  button(tools, "手动存档", (e) => {
    state(book.id).slot = { ...progress, audio: stage.sound?.snapshot() };
    save();
    e.currentTarget.textContent = "已存档";
    e.currentTarget.classList.add("saved");
  }, "bookmark").title = "手动存档";

  const box = add(stage, "div", "", "box");
  const dialogue = add(box, "div", "", "dialogue");
  dialogue.setAttribute("aria-live", "polite");
  add(
    dialogue,
    "b",
    n.speaker ||
      { narration: "旁白", end: "结局", choice: "你的选择" }[n.type] ||
      "",
  );
  add(dialogue, "p", n.text || n.title);
  SceneNodes.style(dialogue,ch,n,n);
  const controls = add(box, "div", "", "actions");
  const choices = (n.choices || []).filter(c => meetsConditions(c, flags));
  const next = nextVisible(ch.nodes, followingIndex(ch.nodes, index), flags);
  drawMedia(stage, ch, timelineBeat(n,index), n, {
    finish: () => {
      if (!choices.length && n.type !== "end") play(book, chapter, next, flags);
    }
  });
  if (choices.length) {
    controls.classList.add("choices");
    for (const c of choices)
      button(controls, c.text, () =>
        play(book, chapter, choiceIndex(ch.nodes, c, index), applyEffects(c, flags)),
      );
  } else if (n.type !== "end" && ch.nodes[next]) {
    const advance = () => play(book, chapter, next, flags);
    button(controls, "继续 →", advance, "advance");
    stage.classList.add("linear");
    stage.onclick = (event) => {
      if (stage.querySelector(".cg-video") || event.target.closest("button, nav, video") || !window.getSelection().isCollapsed) return;
      if (box.scrollTop + box.clientHeight < box.scrollHeight - 1) {
        box.scrollBy(0, box.clientHeight * 0.8);
        return;
      }
      advance();
    };
  } else if (book.chapters[chapter + 1]) {
    button(controls, "下一章", () => play(book, chapter + 1, 0));
  } else {
    controls.classList.add("ending");
    button(controls, "记录", () => home("记录"));
    button(controls, "全书完 · 返回详情", () => detail(book.id));
  }
  stage.tabIndex = -1;
  stage.focus({ preventScroll: true });
}
if (unified) {
  window.addEventListener("popstate", route);
  window.addEventListener("pageshow", event => {
    if (event.persisted) route();
  });
  route();
} else home("推荐");
