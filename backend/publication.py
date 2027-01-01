import base64
import json
import mimetypes
import re
from .database import BASE
from uuid import uuid4

from fastapi import HTTPException

from .audio import publish_audio
from .studio_media import publish_media


def image(url, folder):
    if re.fullmatch(r"data:image/(png|jpeg|webp|gif|bmp);base64,[A-Za-z0-9+/=]+", url):
        return url
    is_ai_master = url.startswith("/uploads/ai_assets/")
    is_char = folder == "characters"
    if folder in ("characters", "scenes") and is_ai_master:
        folder = "ai_assets"
    if re.fullmatch(rf"/uploads/{folder}/[\w-]+\.(png|jpe?g|webp|gif|bmp)", url, re.I):
        path = BASE / url[1:]
        if path.is_file():
            raw = path.read_bytes()
            if is_ai_master and path.suffix.lower() == ".png":
                try:
                    import io
                    from PIL import Image
                    with Image.open(path) as im:
                        im.thumbnail((1024, 1536) if is_char else (1920, 1080), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        if is_char and (im.mode == "RGBA" or "transparency" in im.info):
                            im.convert("RGBA").save(buf, format="WEBP", quality=90, method=6)
                        else:
                            im.convert("RGB").save(buf, format="WEBP", quality=86, method=6)
                        data = buf.getvalue()
                        if len(data) < len(raw):
                            return "data:image/webp;base64," + base64.b64encode(data).decode()
                except Exception:
                    pass
            return f"data:{mimetypes.guess_type(url)[0]};base64," + base64.b64encode(raw).decode()
    return ""


def pick(item, fields):
    return {k: v for k, v in item.items()
            if k in fields.split() and isinstance(v, (str, int, float))}


def flag_rules(raw):
    rules = {}
    for group, keys in (("conditions", ("requiresFlags", "forbiddenFlags")),
                        ("effects", ("setFlags", "clearFlags"))):
        value = raw.get(group)
        if value is None:
            continue
        validated = {}
        for key in keys:
            names = value.get(key, [])
            if not isinstance(names, list) or not all(isinstance(x, str) and x.strip() for x in names):
                raise ValueError
            if names:
                validated[key] = list(dict.fromkeys(names))
        if validated:
            rules[group] = validated
    return rules


def allowed(item, flags):
    rules = item.get("conditions", {})
    return (flags.issuperset(rules.get("requiresFlags", ()))
            and flags.isdisjoint(rules.get("forbiddenFlags", ())))


def apply_effects(item, flags):
    effects = item.get("effects")
    if not effects:
        return flags
    return flags.union(effects.get("setFlags", ())).difference(effects.get("clearFlags", ()))


def reachable(nodes):
    # A loop can revisit a choice with different options after a flag changes.
    indices = {n["id"]: i for i, n in enumerate(nodes)}
    def linear(i):
        if nodes[i].get('flowStop'):
            return indices.get(nodes[i].get('flowSkipId'), len(nodes))
        i += 1
        while i < len(nodes) and nodes[i].get("branchOnly"):
            i += 1
        return i
    pending = [(0, frozenset())]
    visited, visible, choices = set(), set(), set()
    budget = 500000
    while pending:
        i, flags = pending.pop()
        if i >= len(nodes) or (i, flags) in visited:
            continue
        n = nodes[i]
        budget -= 1 + len(flags) + len(n.get("choices", ()))
        if budget < 0 or len(visited) >= 50000:
            raise HTTPException(400, "章节条件组合过多，无法验证所有分支，请拆分章节")
        visited.add((i, flags))
        if not allowed(n, flags):
            pending.append((linear(i), flags))
            continue
        visible.add(i)
        flags = apply_effects(n, flags)
        if n["type"] == "end":
            continue
        if n["type"] == "choice":
            available = False
            for j, c in enumerate(n["choices"]):
                if allowed(c, flags):
                    available = True
                    choices.add((i, j))
                    pending.append((indices[c["targetId"]], apply_effects(c, flags)))
            if available:
                continue
        if n.get("nextId") or not n.get("flowStop"):
            pending.append((indices[n["nextId"]] if n.get("nextId") else linear(i), flags))
    # Keep jump destinations for skipped nodes, but never their draft text.
    targets = {nodes[i]["choices"][j]["targetId"] for i, j in choices}
    targets.update(n["flowSkipId"] for n in nodes if n.get("flowSkipId"))
    targets.update(nodes[i]["nextId"] for i in visible if nodes[i].get("nextId"))
    for i, n in enumerate(nodes):
        if i not in visible:
            nodes[i] = {k:n[k] for k in ('flowStop','flowSkipId') if k in n}
            if n['id'] in targets:
                nodes[i]['id']=n['id']
        elif n["type"] == "choice":
            n["choices"] = [c for j, c in enumerate(n["choices"]) if (i, j) in choices]
    return visible


def chapter(data):
    graph = data.get('storyGraph')
    if graph:
        start = next((b for b in graph['blocks'] if b['id']==graph['startId']), None)
        if not start or not start['ids'] or data['nodes'][0]['id'] != start['ids'][0]:
            raise ValueError
    nodes = []
    ids = set()
    timeline = any(n.get("timelineCol") is not None for n in data["nodes"])
    for index, raw in enumerate(data["nodes"]):
        n = pick(raw, "id type speaker text title sceneId sceneNodeId lane order nextId branchOnly videoId flowStop flowSkipId shot focus focusId expression action")
        n.update(flag_rules(raw))
        if timeline:
            col = raw.get("timelineCol")
            n["timelineCol"] = index if col in (None, "") else int(col)
            if n["timelineCol"] < 0:
                raise ValueError
        if n.get("type") == "ending":
            n["type"] = "end"
        if not n.get("id") or n["id"] in ids or n["type"] not in (
                "scene", "narration", "dialogue", "choice", "end"):
            raise ValueError
        ids.add(n["id"])
        if n["type"] == "choice":
            n["choices"] = [pick(c, "id text targetId") | flag_rules(c) for c in raw["choices"]]
            if not n["choices"]:
                raise ValueError
        nodes.append(n)
    for n in nodes:
        if n.get("nextId") and n["nextId"] not in ids:
            raise ValueError
        for c in n.get("choices", []):
            if not c["text"].strip() or c["targetId"] not in ids:
                raise ValueError
    if timeline:
        nodes.sort(key=lambda n: n["timelineCol"])  # stable within a beat
    seen = reachable(nodes)
    if not any(nodes[i]["type"] in ("dialogue", "narration", "end")
               and (nodes[i].get("text", "").strip() or nodes[i].get("videoId")) for i in seen):
        raise ValueError
    result = pick(data, "id title timelineColumnCount")
    # Preserve timeline indices without copying disconnected draft content.
    result["nodes"] = nodes
    fields = {
        "backgroundTracks": "assetId",
        "characterTracks": "assetId slot position x y scale zIndex expressionId",
        "cgTracks": "assetId",
        "effectTracks": "kind",
    }
    for key, extra in fields.items():
        tracks = data.get(key)
        result[key] = [pick(t, "id sceneNodeId lane startIndex duration " + extra)
                       for t in tracks if isinstance(t, dict)] if isinstance(tracks, list) else []
    return result


def snapshot(conn, work):
    row = conn.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work["id"],)).fetchone()
    try:
        data = json.loads(row[0]) if row else {}
        chapters, files, media = [], {}, {}
        for raw in data["chapters"]:
            if raw.get("nodes"):
                published = chapter(raw)
                publish_audio(raw, published, work["id"], files)
                publish_media(raw, published, work["id"], media)
                chapters.append(published)
        if not chapters:
            raise ValueError
        from .scene_nodes import publish_nodes
        graph = publish_nodes(data, chapters)
        referenced = {(str(t.get("assetId")), str(t["expressionId"]))
                      for ch in chapters for t in ch["characterTracks"] if "expressionId" in t}
        cast = []
        for c in data.get("characters", []):
            actor = pick(c, "id name role age bio")
            actor["portrait"] = image(c.get("portrait") or "", "characters")
            expressions = c.get("expressions")
            if isinstance(expressions, list):
                for entry in expressions:
                    if not isinstance(entry, dict) or not isinstance(entry.get("image"), str):
                        continue
                    if "id" in entry and (str(c.get("id")), str(entry["id"])) in referenced:
                        url = image(entry["image"], "characters")
                        if url:
                            actor.setdefault("expressions", []).append(dict(id=entry["id"], image=url))
            cast.append(actor)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise HTTPException(400, "请保存有效剧情，检查节点、选项文字及跳转目标")
    scenes = {}
    for ch in chapters:
        assets = [t.get("assetId") for t in ch["backgroundTracks"] + ch["cgTracks"]]
        assets.extend(n["sceneId"] for n in ch["nodes"] if "sceneId" in n)
        for key in map(str, assets):
            if key not in scenes:
                scene = conn.execute("SELECT preview_url FROM scenes WHERE id=? AND (work_id=? OR work_id IS NULL)",
                                     (key, work["id"])).fetchone()
                scenes[key] = image(scene[0], "scenes") if scene else ""
    summary = dict(pick(work, "id title description"), tags=work["tags"],
                   cover=image(work["cover_url"] or "", "covers"), version=uuid4().hex)
    story = dict(chapters=chapters, characters=cast, scenes=scenes)
    st = data.get("styleTemplate")
    if isinstance(st, dict) and st.get("id") in ("T1", "T2", "T3"):
        story["styleTemplate"] = {"id": st["id"], "version": str(st.get("version") or "1.0.0"), "locked": bool(st.get("locked", True))}
    if graph:
        story['sceneNodes'] = graph
    if media:
        story["_media"] = {v: k for k, v in media.items()}
    if files:
        story["_audio"] = {token: name for name, token in files.items()}
    conn.execute("INSERT OR REPLACE INTO publications VALUES(?,?,?)",
                 (work["id"], json.dumps(summary), json.dumps(story)))
