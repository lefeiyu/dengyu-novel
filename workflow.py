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
    places = locations(book)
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


def branches(book):
    nodes = book["nodes"]
    nodes.sort(key=lambda n: n["id"])
    if not nodes or any(n["invented"] for n in nodes):
        raise ValueError("请从完整主线开始设计分支")
    options = {str(n["id"]): n["text"] for n in nodes[:-1]}
    if not options:
        raise ValueError("至少需要两个片段才能分支")
    decisions = book["canon"].get("decisions", [])
    task = (
        "你是互动小说编剧。根据决定之前的信息设计真正互斥的两个行动。"
        "main 是紧接着发生的原著具体行动，alternative 是有代价的相反行动。写明涉及的人或地点。"
        "reason 是动机，consequence 是新行动引发的剧情，ending 是新结局。每项不超过50字。"
    )
    fields = dict(
        main=STRING,
        alternative=STRING,
        reason=STRING,
        consequence=STRING,
        ending=STRING,
    )
    if decisions:
        if len(decisions) > 4:
            raise ValueError("每次最多设计四个分歧")
        if any(
            not all(d.get(k, "").strip() for k in ["main", "alternative"])
            for d in decisions
        ):
            raise ValueError("请填入两个具体行动")
        paths = []
        for d in decisions:
            i = int(d["after"])
            if str(i) not in options:
                raise ValueError("无效的分歧位置")
            context = "".join(n["text"] for n in nodes[max(0, i - 14) : i + 1])
            pov = next(
                (
                    p["name"]
                    for p in book["canon"]["characters"]
                    if p["id"] == book["canon"].get("viewpoint")
                ),
                book["canon"]["characters"][0]["name"],
            )
            result = ask(
                "视角锁定"
                + pov
                + "，不得把行动转交给别人。起笔必须是"
                + pov
                + "。根据前情，续写一条平行故事。主角已经选择「"
                + d["alternative"]
                + "」。"
                "请忠实执行这个选择。给出动机 reason，续写一段具体行动和人物对白 consequence，再写一个因果明确的不同结局 ending。"
                "用文学语言直接写场面，各不超过80字，不能概括为剧情、行动或结局。",
                dict(
                    背景规则=book["canon"]["world"],
                    当前位置=nodes[i]["scene"],
                    前情=context,
                    行动者=pov,
                    下一步=pov + "选择" + d["alternative"],
                    作者要求=d.get("guide", ""),
                ),
                obj(reason=STRING, consequence=STRING, ending=STRING),
            )
            paths.append({**result, **d})
    else:
        result = ask(
            task + "找出不同的关键抉择。after 填决定发生之前的片段编号。",
            dict(规则=book["canon"]["world"], 原著={n["id"]: n["text"] for n in nodes}),
            obj(
                paths=rows(
                    min(4, len(options)),
                    min(2, len(options)),
                    after=enum(options),
                    **fields,
                )
            ),
        )
        paths = result["paths"]
    seen = set()
    for path in paths:
        i = int(path["after"])
        if str(i) not in options or i in seen or path["main"] == path["alternative"]:
            raise ValueError("模型分歧点重复或无效，请重试或手动添加")
        if (
            path["consequence"].strip() == path["ending"].strip()
            or path["ending"].strip() in options.values()
        ):
            raise ValueError("模型生成重复结局，请调整行动后重新设计")
        seen.add(i)
        anchor = nodes[i]
        start = len(nodes)
        anchor["choices"][0]["text"] = path["main"]
        anchor["choices"].append(dict(text=path["alternative"], nextId=start))
        for j, key in enumerate(["consequence", "ending"]):
            nodes.append(
                dict(
                    id=start + j,
                    line=anchor["line"],
                    scene=anchor["scene"],
                    sceneId=anchor["sceneId"],
                    speaker="",
                    characterId="",
                    face="平静",
                    text=path[key],
                    reason=path["reason"],
                    invented=True,
                    origin="AI 新增",
                    choices=[] if j else [dict(text="继续", nextId=start + 1)],
                )
            )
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
