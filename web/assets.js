const imageURL = (s) =>
  /^data:image\/(png|jpeg|webp);base64,[a-z0-9+/=]+$/i.test(s) ? s : "";
function portrait(n) {
  const seed = colorSeed(n.characterId || n.speaker);
  const short = seed % 2 === 0;
  const hair = "hsl(" + seed + " 26% 18%)";
  const coat = "hsl(" + seed + " 37% 34%)";
  const smile = /笑|喜|开心/.test(n.face);
  const frown = /怒|哀|痛|悲|担忧|焦急|不悦/.test(n.face);
  const shock = /惊|恐|震/.test(n.face);
  const mouth = shock
    ? "M145 143a5 7 0 1 0 10 0a5 7 0 1 0-10 0"
    : "M140 143q10 " + (smile ? 14 : frown ? -10 : 0) + " 20 0";
  const brow = frown
    ? "M110 91l18 7m44 0l18-7"
    : shock
      ? "M110 87h16m48 0h16"
      : "M110 96h16m48 0h16";
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 500">
  <path fill="${hair}" d="M74 110Q65 10 150 10T226 110L${short ? "212 160H88" : "250 330H50"}Z"/>
  <path fill="#f3c6a9" d="M130 140h40v65h-40z"/><ellipse cx="150" cy="103" rx="64" ry="72" fill="#ffdbc0"/>
  <path fill="${hair}" d="M80 116Q62 5 150 16Q232 6 220 130L170 53Q154 90 95 100L130 62Z"/>
  <path fill="none" stroke="#543846" stroke-width="5" stroke-linecap="round" d="M119 109v6m62-6v6${mouth} ${brow}"/>
  <path fill="${coat}" d="M10 500L28 246Q28 200 125 182L150 211L175 182Q272 200 272 246L290 500Z"/>
  <path fill="#e2ab71" d="M95 189L150 238L205 189L175 180L150 207L125 180Z"/></svg>`;
  return "data:image/svg+xml," + encodeURIComponent(svg);
}
function assets() {
  const b = draftBook;
  el(
    view,
    "small",
    mode.image
      ? "图像服务 · " + mode.image
      : "未配置图像服务 · 未上传的图片均为占位素材",
  );
  function panel(kind, items, selected) {
    const scene = kind === "scene",
      g = group(scene ? "场景背景" : "角色立绘");
    if (!items.length) return;
    const item = items.find((x) => x.id === selected) || items[0];
    field(
      g,
      scene ? "场景" : "角色",
      { id: item.id },
      "id",
      items.map((x) => [x.id, x.name]),
      false,
      (id) => {
        if (scene) assetScene = id;
        else assetPerson = id;
        render();
      },
    );
    if (!scene) {
      field(g, "统一外貌", item, "appearance", null, true);
      const faces = [
        ...new Set([
          "默认",
          ...b.nodes
            .filter((n) => n.characterId === item.id)
            .map((n) => n.face),
          ...emotions,
          expression,
        ]),
      ];
      field(g, "表情槽", { expression }, "expression", faces, false, (f) => {
        expression = f;
        render();
      });
    }
    const slot = scene
      ? "scene/" + item.id
      : "actor/" + item.id + "/" + expression;
    if (imageURL(b.assets[slot])) el(g, "img", "", { src: b.assets[slot] });
    else el(g, "small", "此槽未配置 · 试玩使用默认图或占位图");
    function put(url) {
      if (!imageURL(url)) throw Error("请选择 PNG、JPEG 或 WebP");
      b.assets[slot] = url;
      if (book && book.title === b.title) {
        book.assets[slot] = url;
        renderNode(currentId);
      }
      render();
    }
    const file = el(
      el(g, "label", "上传图片", { className: "upload" }),
      "input",
      "",
      { type: "file", accept: "image/png,image/jpeg,image/webp" },
    );
    file.onchange = () => {
      const r = new FileReader();
      r.onload = guard(() => put(r.result));
      r.readAsDataURL(file.files[0]);
    };
    if (mode.image)
      btn(g, "生成图片", () =>
        job(async () => {
          notice("生成中…");
          const r = await api("art", {
            book: { canon: b.canon },
            kind,
            id: item.id,
            face: expression,
          });
          put(r.image);
          notice("已绑定图片");
        }),
      );
  }
  panel("actor", b.canon.characters, assetPerson);
  panel("scene", b.canon.locations, assetScene);
}
function colorSeed(id) {
  return Array.from(id).reduce((v, c) => (v * 31 + c.codePointAt(0)) % 360, 0);
}
function stagePlaceholder(n) {
  const hue = 185 + (colorSeed(n.sceneId || n.scene) % 115);
  const rows = Array.from({ length: 8 }, (_, i) => {
    const x = i * 135 - 35;
    return `<rect x="${x}" y="100" width="114" height="224" rx="55" fill="url(#glass)" stroke="#141930" stroke-width="9"/>
    <path d="M${x + 57} 98v225 M${x} 190h114" stroke="#20263b" stroke-width="6"/>`;
  }).join("");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 620">
    <defs>
    <linearGradient id="glass" x2="0" y2="1"><stop stop-color="hsl(${hue},45%,28%)"/><stop offset="1" stop-color="hsl(${hue},34%,72%)"/></linearGradient>
    <linearGradient id="floor" x2="0" y2="1"><stop stop-color="#151932"/><stop offset="1" stop-color="hsl(${hue},43%,42%)"/></linearGradient>
    <radialGradient id="light"><stop stop-color="#ffdea8" stop-opacity=".6"/><stop offset="1" stop-color="#ffdea8" stop-opacity="0"/></radialGradient>
    </defs>
    <path fill="#252841" d="M0 0H1000V620H0Z"/>
    ${rows}
    <path fill="url(#floor)" d="M0 360H1000V620H0Z"/>
    <path d="M0 350H1000M0 66H1000" stroke="#151932" stroke-width="14"/>
    <path d="M0 560L290 360M710 360L1000 560M0 420H1000" stroke="#ccc" stroke-opacity=".2"/>
    ${[157, 830].map((x) => `<path d="M${x} 0v112" stroke="#101420" stroke-width="5"/><circle cx="${x}" cy="135" r="106" fill="url(#light)"/><circle cx="${x}" cy="135" r="16" fill="#ffe2ac"/>`).join("")}
  </svg>`;
  return 'url("data:image/svg+xml,' + encodeURIComponent(svg) + '")';
}
