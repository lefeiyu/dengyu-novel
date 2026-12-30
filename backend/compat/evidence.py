"""Conservative evidence from explicit wording. Does not synthesize story text."""

import re
from uuid import uuid4


def augment(book):
    text = "\n".join(book["source"])
    canon = book["canon"]
    people = {p["name"]: p for p in canon["characters"]}
    # Catch recurring names introduced by a kinship or a self-introduction.
    for m in re.finditer(
        r"(?:哥哥|妹妹|姐姐|弟弟|父亲|母亲|我叫|名叫)([\u4e00-\u9fff]{2,3}?)(?=的|[。，、！？])",
        text,
    ):
        name = m[1]
        if (
            not re.search(r"(?:^|[，。！？“])" + name, text, re.M)
            or name.startswith(("的", "是", "在", "了", "不", "正", "还"))
            or text.count(name) < 2
            or name in people
        ):
            continue
        people[name] = dict(
            name=name,
            id="c" + uuid4().hex[:12],
            description="原文补录，待核对：" + m[0],
            appearance="未说明",
        )
    canon["characters"] = list(people.values())
    edges = {}
    for e in canon["social_graph"]:
        a, b = e["from"], e["to"]
        if a != b and a in people and b in people:
            edges.setdefault(tuple(sorted([a, b])), e)
    canon["social_graph"] = list(edges.values())
    for p in people.values():
        p["lines"] = [i for i, s in enumerate(book["source"], 1) if p["name"] in s]
    return book


def decision_points(nodes):
    return [
        i - 1
        for i, n in enumerate(nodes)
        if i
        and not n["speaker"]
        and re.search(r"最终|决定(?:要|先|去|不)|下定决心|选择了|打定主意", n["text"])
    ][:4]


def explicit(parts, idx, people):
    p = parts[idx]
    before = "".join(x["text"] for x in parts[max(0, idx - 2) : idx])
    after = (
        parts[idx + 1]["text"]
        if idx + 1 < len(parts) and parts[idx + 1]["line"] == p["line"]
        else ""
    )
    quote = p["text"]
    if re.search("写着|小字|牌子上|字样", before[-12:]) and not after:
        return "旁白", "平静"
    for name in people:
        if "我叫" + name in quote:
            return name, None
        if after.startswith(name) or re.search(
            re.escape(name) + r"[^。！？“”]{0,6}(?:道|说|喊|问|答)[，：]$", before
        ):
            match = re.search(
                r"愤怒|震惊|急切|惊讶|痛苦|焦急|冷冷|低声", after or before[-10:]
            )
            return name, match[0] if match else None
    return None, None


def ground_scenes(book):
    """Back up generic scene summaries with explicit place/arrival mentions."""
    places = book["canon"]["locations"]
    lines = book["source"]
    grounded = {}
    for loc in places:
        name = loc["name"]
        if (
            name not in grounded
            and str(loc["line"]).isdigit()
            and 1 <= int(loc["line"]) <= len(lines)
        ):
            grounded[name] = loc
    for line, s in enumerate(lines, 1):
        # Require an arrival or an interior description; do not treat destinations as visits.
        for m in re.finditer(
            r"(?:走进了?|来到|跑向|进入|赶到|走到|抵达)([\u4e00-\u9fff]{2,9}?)(?=[。，！；])|(?:^|[。，])([\u4e00-\u9fff]{2,7})(?:里|内)(?:只有|有|空无)",
            s,
        ):
            place = (m[1] or m[2]).split("的")[-1]
            if (
                not re.search(
                    "室|厅|站|场|台|楼|院|馆|店|屋|间|房|园|桥|街|码头|学校|医院|车厢|客栈|广场|公寓|家$",
                    place,
                )
                or len(place) < 2
            ):
                continue
            if place in grounded:
                grounded[place]["line"] = str(min(int(grounded[place]["line"]), line))
            else:
                grounded[place] = dict(
                    line=str(line),
                    id="s" + uuid4().hex[:12],
                    name=place,
                    description=s,
                    evidence=True,
                )
    book["canon"]["locations"] = sorted(grounded.values(), key=lambda x: int(x["line"]))
    return book


def contextual(parts, idx, people):
    who, face = explicit(parts, idx, people)
    q = parts[idx]["text"]
    prev = parts[idx - 1]["text"] if idx else ""
    following = parts[idx + 1]["text"] if idx + 1 < len(parts) else ""
    if who == "旁白":
        return who, face
    if not who and idx and not parts[idx - 1]["quoted"]:
        for name in people:
            if prev.startswith(name) and name not in q and len(prev) < 65:
                who = name
                break
        if re.search(r"拆开|展开信|打开信", prev):
            for x in reversed(parts[max(0, idx - 5) : idx]):
                writer = next(
                    (
                        n
                        for n in people
                        if re.search(re.escape(n) + r"的(?:笔迹|字迹|来信)", x["text"])
                    ),
                    None,
                )
                if writer:
                    who = writer
                    break
        # Resolve a descriptive alias by an imminent self-introduction.
        if not who and re.search("男人|女人|少年|女孩|老人", prev + following):
            for x in parts[idx + 1 : idx + 5]:
                alias = next((n for n in people if "我叫" + n in x["text"]), None)
                if alias:
                    who = alias
                    break
    if face in (None, "低声"):
        cues = (
            following
            if idx + 1 < len(parts) and parts[idx + 1]["line"] == parts[idx]["line"]
            else prev
        )
        if not cues.startswith(("“", "「", '"')):
            for pattern, emotion in [
                ("急切", "急切"),
                ("惊讶", "惊讶"),
                ("痛苦", "痛苦"),
                ("笑了|笑容", "微笑"),
                ("泪水|哭泣", "悲伤"),
                ("皱起眉|皱眉", "不悦"),
                ("沉默|犹豫", "迟疑"),
                ("颤抖", "紧张"),
                ("冷冷", "冷峻"),
            ]:
                if re.search(pattern, cues):
                    face = emotion
                    break
    if face == "低声":
        face = "凝重"
    if not face:
        if following.startswith(("男人冷冷", "女人冷冷")):
            face = "冷峻"
        elif re.search("好吗|好不好|求求|拜托", q):
            face = "恳求"
        elif re.search("千万不要|当心|小心|千万别", q):
            face = "担忧"
        elif re.search("请问|能否|可否", q):
            face = "疑惑"
        elif re.search("一定要|我一定|我保证|我发誓", q):
            face = "坚定"
    return who, face


def suggestions(nodes):
    """Only infer an inverse where the text identifies the action or parties."""
    decisions = []
    for i in decision_points(nodes):
        text = nodes[i + 1]["text"]
        main = re.split(r"决定|最终", text)[-1].strip("。！ ")
        other = ""
        negative = re.fullmatch(r"(?:没能|没有|未曾|不再|不)(.+)", main)
        if negative:
            other = negative[1]
        speakers = list(
            dict.fromkeys(
                x["speaker"] for x in nodes[max(0, i - 12) : i + 1] if x["speaker"]
            )
        )
        trust = re.search(r"(?:听|相信|信任)(.+?)(?:解释|的话|$)", main)
        if trust and trust[1] in speakers and len(speakers) == 2:
            other = "相信" + next(x for x in speakers if x != trust[1])
        if other:
            decisions.append(dict(after=str(i), main=main, alternative=other))
    return decisions


def attach_evidence(book):
    """Keep citable source lines next to summaries even if the model omits an event."""
    lines = book["source"]
    canon = book["canon"]
    canon["ruleLines"] = [
        i
        for i, s in enumerate(lines, 1)
        if re.search(r"每隔|只能|一旦|绝不能|必须|不得|千万不要", s)
    ]
    by_line = {int(e["line"]): e for e in canon["events"]}
    for i, s in enumerate(lines, 1):
        if re.search(r"每隔|最终|突然|我叫|千万不要|决定|却发现|竟然|这时", s):
            by_line.setdefault(i, dict(line=str(i), description=s, evidence=True))
    canon["events"] = [by_line[k] for k in sorted(by_line)]
    people = canon["characters"]
    if people:
        first = min(
            people,
            key=lambda p: next(
                (i for i, s in enumerate(lines) if p["name"] in s), len(lines)
            ),
        )
        canon["viewpoint"] = first["id"]
    return grounding_notes(book)


def grounding_notes(book):
    """Prefer direct introductions and show the line supporting a relation."""
    c = book["canon"]
    people = {p["name"]: p for p in c["characters"]}
    kinship = {}
    for line, s in enumerate(book["source"], 1):
        for name, person in people.items():
            intro = re.search(r"我叫" + re.escape(name) + r"[，,]([^。！？”]+)", s)
            if intro:
                person["description"] = "自述（L" + str(line) + "）" + intro[0]
            match = re.search(
                r"(她|他)(?:的|[^。！？]{1,8}的)(哥哥|妹妹|弟弟|姐姐|父亲|母亲)"
                + re.escape(name),
                s,
            )
            if not match:
                continue
            _, role = match.groups()
            # A proposed antecedent is never treated as a certain identity.
            previous = [t for t in book["source"][: line - 1] if t.strip()][-1:]
            candidates = [
                x for x in people if previous and x in previous[0] and x != name
            ]
            if len(candidates) != 1:
                continue
            other = candidates[0]
            kinship[other, role] = name
            # Avoid assigning a role from a relative clause to the pronoun's referent.
            modifier = re.match(
                r"[她他](.{2,6}?)(?:了|多|[一二三四五六七八九十0-9]|的)", match[0]
            )
            if modifier and modifier[1] + "者" in people[other]["description"]:
                people[other]["description"] = (
                    f"亲属线索待核对（L{line}）：{other}的{role}是{name}。"
                )
            c["social_graph"].append(
                {
                    "from": name,
                    "to": other,
                    "description": f"待核对 · 可能是对方的{role}（L{line}）",
                }
            )
            person["description"] = "原文（L" + str(line) + "）" + s
        for (other, role), relative in kinship.items():
            if other not in s or "你" + role not in s:
                continue
            for who in people:
                if "我叫" + who in s and who != relative:
                    c["social_graph"].append(
                        {
                            "from": who,
                            "to": relative,
                            "description": f"自述关系待核对（L{line}）" + s,
                        }
                    )
    return book


def conflicts(book):
    """Raise review hints, not hard failures, for potentially ambiguous aliases."""
    original = "\n".join(book.source)
    people = book.canon["characters"]
    issues = []
    for n in book.nodes:
        if not n.invented:
            continue
        for person in people:
            name = person["name"]
            for role in re.findall(
                r"(哥哥|姐姐|弟弟|妹妹|父亲|母亲|丈夫|妻子)" + re.escape(name), original
            ):
                if re.search(
                    role
                    + r"(?:一起|一同|终于)?(?:找到了?|遇见了?|救出了?|看见了?|杀死了?)"
                    + re.escape(name),
                    n.text,
                ):
                    issues.append(
                        f"#{n.id} 原文中「{role}」可能就是{name}，请核对行动者与对象。"
                    )
        if re.search(r"不能回家|无法回家|永远离开", n.reason) and re.search(
            r"回到(?:了)?(?:家|原来|现实)|回家了", n.text
        ):
            issues.append(f"#{n.id} 结局可能与分歧注明的返程限制矛盾。")
        for place in book.canon["locations"]:
            if place["name"] == n.scene and re.search(
                r"(?:前往|走进|来到)" + re.escape(n.scene), n.text
            ):
                issues.append(f"#{n.id} 节点已位于{n.scene}，请核对重复抵达。")
    return list(dict.fromkeys(issues))
