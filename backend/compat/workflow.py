"""AI proposes annotations and alternate paths. Source segments are immutable."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import evidence
from models import ask, provider
from vendor.pass_relations import RelationsPass
from vendor.pass_structure import StructurePass
from vendor.txt import TxtLoader

STRING = {"type": "string", "minLength": 1}


def obj(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


def enum(items):
    return dict(type="string", enum=list(items))


def rows(count=8, minimum=1, **fields):
    return dict(type="array", items=obj(**fields), minItems=minimum, maxItems=count)


def source(text):
    if not text.strip() or len(text) > 3000:
        raise ValueError("请输入 1–3000 字符的小说片段")
    with TemporaryDirectory() as d:
        p = Path(d) / "story.txt"
        p.write_text(text, encoding="utf8")
        lines = TxtLoader().load(p)["text"].splitlines()
    return lines


def segments(lines):
    out = []
    for i, line in enumerate(lines, 1):
        if not line.strip():
            continue
        for part in re.split(r'(“[^”]*”|「[^」]*」|"[^"]*")', line):
            if part:
                out.append(
                    dict(
                        line=i,
                        text=part,
                        id=len(out),
                        quoted=part.startswith(("“", "「", '"')),
                    )
                )
    if not out or len(out) > 180:
        raise ValueError("原著需有 1–180 个片段")
    return out


def analyze(text, title):
    lines = source(text)
    segments(lines)
    raw = {str(i): s for i, s in enumerate(lines, 1) if s.strip()}
    base = ask(
        "概括世界规则 world 和关键事件 events。每个事件写简短 description 和起始原文行号 line。",
        raw,
        obj(world=STRING, events=rows(7, line=enum(raw), description=STRING)),
    )
    base["events"].sort(key=lambda e: int(e["line"]))
    return dict(
        title=title or lines[0][:24],
        source=lines,
        mode=provider(),
        canon=base,
        assets={},
        nodes=[],
    )


def numbered(book):
    return {str(i): s for i, s in enumerate(book["source"], 1) if s.strip()}


def cast(book):
    raw = numbered(book)
    result = ask(
        "提取所有有姓名的人物，包括写信者、失踪者。合并代称，勿把地名当人名。characters 每人 name、身份动机 description、原文外貌 appearance（未知填未说明）。",
        raw,
        obj(characters=rows(12, name=STRING, description=STRING, appearance=STRING)),
    )
    people = {}
    StructurePass(None, None, 3000)._merge_into(result, people, {}, {}, [])
    if not people:
        raise ValueError("没有提取到人物，请核对文本")
    for person in people.values():
        person["id"] = "c" + uuid4().hex[:12]
    canon = book["canon"]
    canon["characters"] = list(people.values())
    pairs = RelationsPass(None, None, 3000)._find_pairs(
        list(people), [{"text": s} for s in raw.values()]
    )
    canon["social_graph"] = (
        ask(
            "提取明确的人物关系。from 和 to 用姓名，不得相同。description 简述关系。",
            dict(小说=raw, 同段人物=list(pairs)),
            obj(
                social_graph=rows(
                    10,
                    0,
                    **{"from": enum(people), "to": enum(people), "description": STRING},
                )
            ),
        )["social_graph"]
        if len(people) > 1
        else []
    )
    return evidence.attach_evidence(evidence.augment(book))


def scenes(book):
    raw = numbered(book)
    result = ask(
        "按时间顺序列出主角实际进入的各个主要场景，细分不同房间与户外地点，排除仅被提及的地点。line 为进入该场景的行号，name 为具体地点，description 是背景画面。",
        raw,
        obj(locations=rows(10, line=enum(raw), name=STRING, description=STRING)),
    )
    for s in result["locations"]:
        s["id"] = "s" + uuid4().hex[:12]
    book["canon"].update(result)
    return evidence.ground_scenes(book)


def locations(book):
    return sorted(book["canon"]["locations"], key=lambda x: int(x["line"]))


def validate(book):
    canon = book["canon"]
    people = canon["characters"]
    places = locations(book)
    for group in (people, places):
        if (
            not group
            or len(set(x["id"] for x in group)) != len(group)
            or any(not x["name"].strip() or not x["id"] for x in group)
        ):
            raise ValueError("请检查人物和场景的名称与编号")
    names = {p["name"] for p in people}
    if len(names) != len(people):
        raise ValueError("人物重名")
    for edge in canon["social_graph"]:
        if edge["from"] == edge["to"] or not {edge["from"], edge["to"]} <= names:
            raise ValueError("请核对人物关系的双方")
    for entry in places + canon["events"]:
        if str(entry["line"]) not in numbered(book):
            raise ValueError("场景或事件须引用非空原文行")
    return book


def dialogue(book):
    validate(book)
    parts = segments(book["source"])
    book["canon"]["locations"] = [x for x in locations(book) if not x.get("invented")]
    places = locations(book)
    if not places:
        raise ValueError("缺少原著场景")
    people = {c["name"]: c["id"] for c in book["canon"]["characters"]}
    quotes = {str(p["id"]): p["text"] for p in parts if p["quoted"]}
    tags = {}
    for i in range(0, len(quotes), 24):
        batch = dict(list(quotes.items())[i : i + 24])
        schema = obj(
            **{
                k: obj(
                    speaker=enum([*people, "旁白"]),
                    face=enum(
                        [
                            "疑惑",
                            "急切",
                            "惊讶",
                            "愤怒",
                            "警觉",
                            "冷峻",
                            "担忧",
                            "恳求",
                            "坚定",
                            "微笑",
                            "痛苦",
                            "悲伤",
                            "激动",
                            "紧张",
                            "平静",
                        ]
                    ),
                )
                for k in batch
            }
        )
        result = ask(
            "按末尾引文编号逐一判定说话人 speaker 和具体情绪 face。结合前后文、代词、轮流对话与称呼，信件归写信人，标牌和记录归旁白。不要复述原文。",
            dict(原文=numbered(book), 人物=book["canon"]["characters"], 引文=batch),
            schema,
        )
        for k in batch:
            tags[k] = result[k]
    book["canon"]["modelTags"] = {k: dict(v) for k, v in tags.items()}
    nodes = []
    for p in parts:
        loc = next(
            (s for s in reversed(places) if int(s["line"]) <= p["line"]), places[0]
        )
        tag = tags.get(str(p["id"]), {})
        name = tag.get("speaker", "旁白")
        if p["quoted"]:
            who, mood = evidence.contextual(parts, p["id"], people)
            name = who or name
            if mood:
                tag["face"] = mood
        if name != "旁白" and name not in people:
            raise ValueError(f"未登记人物 {name}")
        i = p["id"]
        nodes.append(
            dict(
                id=i,
                line=p["line"],
                text=p["text"],
                speaker="" if name == "旁白" else name,
                characterId=people.get(name, ""),
                scene=loc["name"],
                sceneId=loc["id"],
                face=tag.get("face", "平静"),
                invented=False,
                origin="原著",
                choices=[dict(text="继续", nextId=i + 1)] if i + 1 < len(parts) else [],
            )
        )
    book["nodes"] = nodes
    book["canon"]["decisions"] = evidence.suggestions(nodes)
    return book


def plan(book, nodes):
    decisions = book["canon"].get("decisions", [])
    if not decisions:
        decisions = ask(
            "寻找原著中玩家可以改变的关键决定。after 是行动前一刻的片段号，main 是原著行动，alternative 是互斥的新行动。各处编号不同。",
            dict(原著={n["id"]: n["text"] for n in nodes}),
            obj(
                paths=rows(
                    min(4, len(nodes) - 1),
                    1,
                    after=enum(str(n["id"]) for n in nodes[:-1]),
                    main=STRING,
                    alternative=STRING,
                )
            ),
        )["paths"]
    if not 1 <= len(decisions) <= 4:
        raise ValueError("需要一至四个分歧点")
    used = set()
    for d in decisions:
        i = int(d["after"])
        if not 0 <= i < len(nodes) - 1 or i in used:
            raise ValueError("分歧位置无效或重复")
        used.add(i)
        if (
            not d["main"].strip()
            or not d["alternative"].strip()
            or d["main"].strip() == d["alternative"].strip()
        ):
            raise ValueError("请输入两个不同的行动")
    return decisions


def same_location(a, b):
    a, b = a.strip(), b.strip()
    return a == b or (len(a) > 1 and a.endswith(b)) or (len(b) > 1 and b.endswith(a))


def write_scene(book, decision, context, hero, others):
    """Constrain cast, expression arcs and consequences without supplying any dialogue."""
    action = decision["alternative"]
    partner = next((s for s in others if s in action), None)
    if not partner:
        partner = next(
            (n["speaker"] for n in reversed(context) if n["speaker"] in others), None
        )
    partners = [partner] if partner else others or [hero]
    short = dict(type="string", minLength=2, maxLength=24)
    line = dict(type="string", minLength=3, maxLength=90)
    fields = obj(
        动机=line,
        对话对象=enum(partners),
        主角表情=enum(["疑惑", "担忧", "紧张", "期待", "愤怒", "警觉"]),
        主角台词=line,
        对方表情=enum(["坚定", "迟疑", "平静", "悲伤", "冷峻", "焦急"]),
        对方台词=line,
        新地点=short,
        转场叙述=line,
        主角新表情=enum(["震惊", "坚定", "恳求", "微笑", "痛苦", "急切"]),
        主角回应=line,
        行动甲=short,
        甲结局=line,
        行动乙=short,
        乙结局=line,
    )
    destination = re.match(
        r"^(?:踏进|走进|进入|前往|赶到|跑向|到达)([^。，！？]{2,10})$", action
    )
    if destination:
        fields["properties"]["新地点"] = enum([destination[1]])
    # A small model can lose the speaker when all keys are generic.
    names = {
        "主角台词": hero + "问",
        "对方台词": partners[0] + "回答",
        "主角回应": hero + "回应",
        "行动甲": hero + "的冒险行动A",
        "行动乙": hero + "的保守行动B",
        "甲结局": "A的具体发现和代价",
        "乙结局": "B的具体发现和代价",
    }
    schema = obj(**{names.get(k, k): v for k, v in fields["properties"].items()})
    data = dict(
        前情=[(n["speaker"] or "旁白", n["text"]) for n in context[-9:]],
        角色={
            p["name"]: p["description"]
            for p in book["canon"]["characters"]
            if p["name"] in (hero, partners[0])
        },
        地点=context[-1]["scene"],
        对话双方=[hero, partners[0]],
        下一步=hero + "选择" + action,
        作者要求=decision.get("guide", ""),
    )
    prompt = (
        f"遵循原著风格写互动小说分支。{hero}决定{action}。{hero}问，{partners[0]}回答，两人一起行动。"
        "对话只写原话。转场描写两人移动的过程。新地点必须不同于原地。"
        "A主动冒险，B放弃冒险、采取保守行动。两项行动必须相反。各写一个具体事件作为结局。不得重复前文台词。"
    )
    for attempt in range(2):
        raw = ask(prompt, data, schema)
        result = {k: raw[names.get(k, k)] for k in fields["properties"]}
        pairs = [("行动甲", "行动乙"), ("甲结局", "乙结局"), ("主角台词", "主角回应")]
        if all(
            result[a].strip() != result[b].strip() for a, b in pairs
        ) and not same_location(result["新地点"], context[-1]["scene"]):
            return result
        prompt += " 上一稿有重复，请换一个具体地点，确保两项行动、结局、台词均不同。"
    raise ValueError("模型重复了场景、台词或结局，请修改续写要求后重新生成")


def branches(book):
    nodes = book["nodes"]
    nodes.sort(key=lambda n: n["id"])
    if len(nodes) < 2 or any(n["invented"] for n in nodes):
        raise ValueError("请从至少两段的完整主线开始设计分支")
    canon = book["canon"]
    people = {p["name"]: p["id"] for p in canon["characters"]}
    hero = next(
        (name for name, cid in people.items() if cid == canon.get("viewpoint")),
        next(iter(people)),
    )
    decisions = plan(book, nodes)
    if len(nodes) + 6 * len(decisions) > 200:
        raise ValueError("分支将超过节点上限，请减少分歧点")
    for d in decisions:
        i = int(d["after"])
        anchor = nodes[i]
        context = nodes[max(0, i - 13) : i + 1]
        script = write_scene(
            book, d, context, hero, [name for name in people if name != hero]
        )
        dest = script["新地点"].strip()
        scene = next((s for s in canon["locations"] if s["name"] == dest), None)
        if scene is None:
            scene = dict(
                id="s" + uuid4().hex[:12],
                name=dest,
                description=script["转场叙述"],
                line=str(anchor["line"]),
                invented=True,
            )
            canon["locations"].append(scene)
        start = len(nodes)
        anchor["choices"][0]["text"] = d["main"]
        anchor["choices"].append(dict(text=d["alternative"], nextId=start))

        def add(key, speaker="", mood="平静", move=False, choices=None):
            idx = len(nodes)
            nodes.append(
                dict(
                    id=idx,
                    line=anchor["line"],
                    text=script[key].strip(),
                    scene=scene["name"] if move else anchor["scene"],
                    sceneId=scene["id"] if move else anchor["sceneId"],
                    speaker=speaker,
                    characterId=people.get(speaker, ""),
                    face=mood,
                    reason=script["动机"],
                    invented=True,
                    origin="AI 新增",
                    choices=[dict(text="继续", nextId=idx + 1)]
                    if choices is None
                    else choices,
                )
            )

        add("主角台词", hero, script["主角表情"])
        add("对方台词", script["对话对象"], script["对方表情"])
        add("转场叙述", move=True)
        add(
            "主角回应",
            hero,
            script["主角新表情"],
            True,
            [
                dict(text=script["行动甲"], nextId=start + 4),
                dict(text=script["行动乙"], nextId=start + 5),
            ],
        )
        add("甲结局", move=True, choices=[])
        add("乙结局", move=True, choices=[])
    return book


def audit(book):
    return ask(
        "检查每个新增分支的人物动机、知识边界、时间地点与世界规则。列出具体冲突及节点号，无冲突返回空 warnings。",
        dict(
            人物=book["canon"]["characters"],
            规则=book["canon"]["world"],
            原文=numbered(book),
            剧情=[
                (
                    n["id"],
                    n["text"],
                    n["speaker"],
                    [(c["text"], c["nextId"]) for c in n["choices"]],
                )
                for n in book["nodes"]
                if n["invented"] or len(n["choices"]) > 1 or n.get("edited")
            ],
        ),
        obj(
            warnings=dict(
                type="array", items=dict(type="string", maxLength=90), maxItems=5
            )
        ),
    )["warnings"]
