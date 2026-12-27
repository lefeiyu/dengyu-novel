"""Independent scene and expression assets, keyed by stable identifiers."""

import models


def generate(canon, request):
    key = request["id"]
    if request["kind"] == "scene":
        place = next(p for p in canon["locations"] if p["id"] == key)
        prompt = f"原创视觉小说背景，横构图，无文字、无人。{place['name']}，{place['description']}"
        slot = "scene/" + key
    else:
        person = next(c for c in canon["characters"] if c["id"] == key)
        face = request["face"]
        if not person["appearance"].strip() or person["appearance"] == "未说明":
            raise ValueError("先补充固定外貌设定")
        prompt = f"原创视觉小说单人半身立绘，透明背景，无字。角色 {person['name']}，统一造型：{person['appearance']}。仅表情变化：{face}。"
        slot = "actor/" + key + "/" + face
    return dict(slot=slot, image=models.image(prompt))
