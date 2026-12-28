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
async function home(tab) {
  const books = await load();
  if (!books) return;
  const browse = tab === "推荐";
  if (browse) {
    const hero = add(main, "section", "", "banner");
    add(hero, "small", "折页精选  /  互动小说");
    add(hero, "h1", books[0]?.title || "故事，从选择开始");
    if (books.length) button(hero, "走进故事 →", () => detail(books[0].id));
  } else add(main, "h1", tab === "书架" ? "我的书架" : "阅读记录");
  const row = add(main, "div", "", "row");
  let channel = "全部";
  const channels = ["男频", "女频"];
  for (const name of ["全部", ...channels]) {
    button(
      row,
      name,
      (e) => {
        channel = name;
        row
          .querySelectorAll("button")
          .forEach((b) => b.classList.toggle("on", b === e.currentTarget));
        render();
      },
      name === channel ? "on" : "",
    );
  }
  const select = add(row, "select");
  select.setAttribute("aria-label", "分类");
  add(select, "option", "全部分类").value = "";
  for (const t of new Set(books.flatMap((b) => b.tags)))
    if (!channels.includes(t)) add(select, "option", t);
  const search = add(row, "input");
  search.placeholder = "搜索书名、简介或标签";
  search.type = "search";
  search.oninput = select.onchange = render;
  const grid = add(main, "div", "", "grid");
  function render() {
    grid.replaceChildren();
    if (tab === "记录")
      books.sort((a, b) => (state(b.id).time || 0) - (state(a.id).time || 0));
    for (const b of books) {
      const s = state(b.id);
      if (!browse && !(tab === "书架" ? s.star : s.time)) continue;
      if (channel !== "全部" && !b.tags.includes(channel)) continue;
      if (select.value && !b.tags.includes(select.value)) continue;
      if (
        ![b.title, b.description, ...b.tags]
          .join(" ")
          .toLowerCase()
          .includes(search.value.trim().toLowerCase())
      )
        continue;
      const card = button(grid, "", () => detail(b.id), "card");
      art(card, b.cover, b.title);
      add(card, "h3", b.title);
      add(
        card,
        "small",
        tab === "记录" ? new Date(s.time).toLocaleString() : b.tags.join(" · "),
      );
    }
    if (!grid.children.length)
      grid.textContent = browse
        ? "暂无匹配作品"
        : "暂无符合条件的作品，去发现页逛逛吧。";
  }
  render();
}
async function detail(id) {
  const book = await load("/" + id);
  if (!book) return;
  const s = state(id);
  const row = add(main, "div", "", "row");
  const cover = add(row, "div");
  cover.style.width = "145px";
  art(cover, book.cover, book.title);
  const info = add(row, "div");
  add(info, "small", book.tags.join(" · "));
  add(info, "h1", book.title);
  const actions = add(info, "div", "", "row");
  const resume = s.version === book.version;
  button(
    actions,
    resume ? "继续阅读" : "开始阅读",
    () => play(book, resume ? s.chapter : 0, resume ? s.index : 0),
    "on",
  );
  if (s.slot?.version === book.version) {
    button(actions, "读取存档", () => play(book, s.slot.chapter, s.slot.index));
  }
  const label = () => (s.star ? "移出书架" : "加入书架");
  button(actions, label(), (e) => {
    s.star = !s.star;
    save();
    e.currentTarget.textContent = label();
  });
  add(main, "p", book.description);
  add(main, "h2", "章节目录");
  const list = add(main, "div", "", "row");
  book.chapters.forEach((ch, i) =>
    button(list, ch.title || "第" + (i + 1) + "章", () => play(book, i, 0)),
  );
  if (book.characters.length) add(main, "h2", "人物图鉴");
  const cast = add(main, "div", "", "grid");
  for (const c of book.characters) {
    const card = add(cast, "article");
    art(card, c.portrait, c.name);
    add(card, "h3", c.name);
    add(card, "small", [c.role, c.age].filter(Boolean).join(" · "));
    add(card, "p", c.bio);
  }
}
function play(book, chapter, index) {
  const ch = book.chapters[chapter];
  const n = ch.nodes[index];
  Object.assign(state(book.id), {
    chapter,
    index,
    time: Date.now(),
    version: book.version,
  });
  save();
  main.replaceChildren();
  libraryHeader.remove();
  const stage = add(main, "section", "", "stage");
  const bar = add(stage, "nav", "", "scene-bar");
  const back = button(bar, "← 详情", () => detail(book.id), "back");
  back.title = "返回作品详情";
  add(bar, "span", ch.title || book.title, "chapter");
  const tools = add(bar, "div", "", "tools");
  button(tools, "重读本章", () => play(book, chapter, 0), "restart").title = "重读本章";
  button(tools, "手动存档", (e) => {
    state(book.id).slot = { chapter, index, version: book.version };
    save();
    e.currentTarget.textContent = "已存档";
    e.currentTarget.classList.add("saved");
  }, "bookmark").title = "手动存档";

  for (const t of activeTracks(ch.backgroundTracks, index)) {
    const url = book.scenes[t.assetId];
    if (url) art(stage, url, "", "bg");
  }
  const cast = add(stage, "div", "", "cast");
  for (const t of activeTracks(ch.characterTracks, index)) {
    const c = book.characters.find((c) => String(c.id) === String(t.assetId));
    if (c?.portrait) art(cast, c.portrait, c.name, "");
  }
  const box = add(stage, "div", "", "box");
  box.setAttribute("aria-live", "polite");
  add(
    box,
    "b",
    n.speaker ||
      { narration: "旁白", end: "结局", choice: "你的选择" }[n.type] ||
      "",
  );
  add(box, "p", n.text || n.title);
  const controls = add(box, "div", "", "actions");
  if (n.type === "choice") {
    controls.classList.add("choices");
    for (const c of n.choices)
      button(controls, c.text, () =>
        play(book, chapter, choiceIndex(ch.nodes, c, index)),
      );
  } else if (n.type !== "end" && ch.nodes[index + 1]) {
    const advance = () => play(book, chapter, index + 1);
    button(controls, "继续 →", advance, "advance");
    stage.classList.add("linear");
    stage.onclick = (event) => {
      if (event.target.closest("button, nav") || !window.getSelection().isCollapsed) return;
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
home("推荐");
