import base64
import json
import mimetypes
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException


def image(url, folder):
    if re.fullmatch(r"data:image/(png|jpeg|webp|gif|bmp);base64,[A-Za-z0-9+/=]+", url):
        return url
    if folder in ("characters", "scenes") and url.startswith("/uploads/ai_assets/"):
        folder = "ai_assets"
    if re.fullmatch(rf"/uploads/{folder}/[\w-]+\.(png|jpe?g|webp|gif|bmp)", url, re.I):
        path = Path(__file__).parent / url[1:]
        if path.is_file():
            return f"data:{mimetypes.guess_type(url)[0]};base64," + base64.b64encode(path.read_bytes()).decode()
    return ""


def pick(item, fields):
    return {k: v for k, v in item.items()
            if k in fields.split() and isinstance(v, (str, int, float))}


def chapter(data):
    nodes = []
    ids = set()
    for raw in data["nodes"]:
        n = pick(raw, "id type speaker text title")
        if n.get("type") == "ending":
            n["type"] = "end"
        if not n.get("id") or n["id"] in ids or n["type"] not in (
                "scene", "narration", "dialogue", "choice", "end"):
            raise ValueError
        ids.add(n["id"])
        if n["type"] == "choice":
            n["choices"] = [pick(c, "text targetId") for c in raw["choices"]]
            if not n["choices"]:
                raise ValueError
        nodes.append(n)
    for n in nodes:
        for c in n.get("choices", []):
            if not c["text"].strip() or c["targetId"] not in ids:
                raise ValueError
    # Only publish nodes reachable from the chapter entrance.
    indices = {n["id"]: i for i, n in enumerate(nodes)}
    pending, seen = [0], set()
    while pending:
        i = pending.pop()
        if i in seen or i >= len(nodes):
            continue
        seen.add(i)
        n = nodes[i]
        if n["type"] == "choice":
            pending.extend(indices[c["targetId"]] for c in n["choices"])
        elif n["type"] != "end":
            pending.append(i + 1)
    if not any(nodes[i]["type"] in ("dialogue", "narration", "end")
               and nodes[i].get("text", "").strip() for i in seen):
        raise ValueError
    result = pick(data, "title")
    # Preserve timeline indices without copying disconnected draft content.
    result["nodes"] = [n if i in seen else {} for i, n in enumerate(nodes)]
    fields = {
        "backgroundTracks": "assetId",
        "characterTracks": "assetId position x y scale zIndex expressionId",
        "cgTracks": "assetId",
        "effectTracks": "kind",
    }
    for key, extra in fields.items():
        tracks = data.get(key)
        result[key] = [pick(t, "startIndex duration " + extra)
                       for t in tracks if isinstance(t, dict)] if isinstance(tracks, list) else []
    return result


def snapshot(conn, work):
    row = conn.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work["id"],)).fetchone()
    try:
        data = json.loads(row[0]) if row else {}
        chapters = [chapter(ch) for ch in data["chapters"] if ch.get("nodes")]
        if not chapters:
            raise ValueError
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
    except (KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(400, "请保存有效剧情，检查节点、选项文字及跳转目标")
    scenes = {}
    for ch in chapters:
        for track in ch["backgroundTracks"] + ch["cgTracks"]:
            key = str(track.get("assetId"))
            if key not in scenes:
                scene = conn.execute("SELECT preview_url FROM scenes WHERE id=? AND (work_id=? OR work_id IS NULL)",
                                     (key, work["id"])).fetchone()
                scenes[key] = image(scene[0], "scenes") if scene else ""
    summary = dict(pick(work, "id title description"), tags=work["tags"],
                   cover=image(work["cover_url"] or "", "covers"), version=uuid4().hex)
    story = dict(chapters=chapters, characters=cast, scenes=scenes)
    conn.execute("INSERT OR REPLACE INTO publications VALUES(?,?,?)",
                 (work["id"], json.dumps(summary), json.dumps(story)))
