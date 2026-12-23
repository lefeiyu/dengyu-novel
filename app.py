import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

import evidence
import models
import trace_run
import workflow as flow
from vendor.data_structures import GameState, Player, Story
from vendor.game_state_manager import GameStateManager

ROOT = Path(__file__).parent
app = FastAPI()
SAMPLE = os.getenv("DENGYU_SAMPLE")
workers = ThreadPoolExecutor(max_workers=1)
jobs = {}
jobs_lock = Lock()


@app.get("/sample")
def sample():
    if not SAMPLE:
        raise HTTPException(404)
    return json.loads(Path(SAMPLE).read_text(encoding="utf8"))


@app.get("/example.json")
def legacy():
    return json.loads((ROOT / "example.json").read_text(encoding="utf8"))


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Choice(Record):
    text: str = Field(min_length=1)
    nextId: int
    requires: list[str] = []
    setFlags: list[str] = []
    clearFlags: list[str] = []


class Node(Record):
    characterId: str = ""
    sceneId: str = ""
    reason: str = ""
    origin: str = ""
    edited: bool = False
    id: int = Field(ge=0)
    line: int = Field(ge=1)
    invented: bool
    speaker: str = ""
    text: str = Field(min_length=1)
    face: str = "平静"
    scene: str = "默认"
    choices: list[Choice] = []


class Script(Record):
    nodes: list[Node] = Field(min_length=1, max_length=200)


class Book(Script):
    runId: str = ""
    title: str
    source: list[str]
    canon: dict
    mode: str
    assets: dict[str, str] = {}
    version: int = 1


def compile_tree(book):
    """Expand flag-dependent paths into the upstream reader's numeric tree."""
    index = {n.id: n for n in book.nodes}
    if len(index) != len(book.nodes) or 0 not in index:
        raise ValueError("节点编号必须唯一，入口为 0")
    for n in book.nodes:
        if n.line > len(book.source) or any(c.nextId not in index for c in n.choices):
            raise ValueError(f"节点 {n.id} 的出处或跳转无效")
    tree, reached = [], set()

    def visit(i, flags, path):
        if i in path or len(tree) >= 2000:
            raise ValueError("暂不支持循环或超过 2000 个展开节点")
        reached.add(i)
        n = index[i]
        row = dict(n.model_dump(), id=len(tree), original=i, flags=flags, choices=[])
        tree.append(row)
        for c in n.choices:
            if not all(flags.get(k) for k in c.requires):
                continue
            state = GameStateManager(
                GameState(Story("vn", book.title), Player(), flags.copy())
            )
            for k in c.clearFlags:
                state.clear_flag(k)
            for k in c.setFlags:
                state.set_flag(k)
            target = visit(c.nextId, state.get_flags(), path | {i})
            row["choices"].append(dict(text=c.text, nextId=target))
        if n.choices and not row["choices"]:
            raise ValueError(f"节点 {i} 没有可选路径")
        return row["id"]

    visit(0, {}, set())
    if reached != index.keys():
        raise ValueError(f"无法到达节点 {sorted(index.keys() - reached)}")
    return tree


def review(book):
    names = {x["name"] for x in book.canon["characters"]}
    warnings = evidence.conflicts(book) if book.version == 2 else []
    for n in book.nodes:
        if n.speaker and n.speaker not in names:
            warnings.append(f"#{n.id} 原著未登记人物 {n.speaker}")
        if n.invented:
            for choice in n.choices:
                if len(choice.text) == 24 or choice.text.endswith(
                    ("，", "、", "通过", "与")
                ):
                    warnings.append(f"#{n.id} 选项可能被截断，请核对「{choice.text}」")
        if n.invented and n.speaker:
            for other in sorted(names - {n.speaker}):
                if re.search(
                    r"(?:^|[，。！？“])我(?:叫|是)"
                    + re.escape(other)
                    + r"(?:[，。！？]|$)",
                    n.text,
                ):
                    warnings.append(f"#{n.id} {n.speaker}自称{other}，请核对身份")
            for s in book.source:
                who, _, phrase = s.partition("：")
                for rule in re.findall(r"绝不(?:会)?([^，。！；]+)", phrase):
                    if who == n.speaker and rule in n.text and "不" not in n.text:
                        warnings.append(f"#{n.id} 可能违背承诺「{s}」")
    return warnings


def verify(book):
    if book.version < 2:
        return
    flow.validate(book.model_dump())
    people = {c["id"]: c["name"] for c in book.canon["characters"]}
    places = {c["id"]: c["name"] for c in book.canon["locations"]}
    parts = flow.segments(book.source)
    index = {n.id: n for n in book.nodes}
    if {n.id for n in book.nodes if not n.invented} != set(range(len(parts))):
        raise ValueError("必须保留完整原著主线")
    for n in book.nodes:
        if (
            people.get(n.characterId, "") != n.speaker
            or (n.characterId and n.characterId not in people)
            or places.get(n.sceneId) != n.scene
        ):
            raise ValueError(f"节点 {n.id} 人物或地点引用错误")
        if n.invented:
            if n.origin not in ("AI 新增", "作者新增"):
                raise ValueError("请标记新增剧情的来源")
            continue
        p = parts[n.id]
        if n.line != p["line"]:
            raise ValueError("原文行号不匹配")
        n.edited = n.text != p["text"] or n.edited
        n.origin = "原著"
        if n.id == len(parts) - 1:
            if n.choices:
                raise ValueError("原著结局需保持独立")
        else:
            if (
                not n.choices
                or n.choices[0].nextId != n.id + 1
                or n.choices[0].requires
            ):
                raise ValueError("不能移除原著路线")
    for n in book.nodes:
        if not n.invented and any(not index[c.nextId].invented for c in n.choices[1:]):
            raise ValueError("替代选项须先连接新增节点")


@app.get("/mode")
def mode():
    return dict(
        sample=bool(SAMPLE),
        backend=models.BACKEND,
        model=models.provider(),
        image=models.IMAGE_MODEL if models.IMAGE_KEY else "",
    )


@app.post("/studio/{stage}")
def studio(stage: str, payload: dict):
    if "runId" not in payload and isinstance(payload.get("book"), dict):
        payload["runId"] = payload["book"].get("runId")
    with trace_run.trace(stage, payload, models.provider()) as record:
        started = monotonic()
        result = execute(stage, payload)
        result["elapsed"] = round(monotonic() - started, 2)
        record["output"] = {k: v for k, v in result.items() if k != "tree"}
        result["runId"] = record["runId"]
        if "book" in result:
            b = result["book"]
            if isinstance(b, dict):
                b["runId"] = record["runId"]
            else:
                b.runId = record["runId"]
        return result


def execute(stage, payload):
    try:
        if stage == "connect":
            models.ask(
                "连接检测，仅返回 JSON 对象，status 填 ok。",
                {},
                flow.obj(status=flow.enum(["ok"])),
            )
            return dict(model=models.provider(), backend=models.BACKEND, status="ok")
        if stage == "analyze":
            book = flow.analyze(payload["text"], payload.get("title", ""))
            book["version"] = 2
            return dict(book=book)
        data = payload["book"]
        if stage in ("cast", "scenes", "dialogue", "branches"):
            if (
                stage in ("dialogue", "branches")
                and payload.get("approved") is not True
            ):
                raise ValueError("请先审核设定")
            if stage == "branches":
                original = Book.model_validate(data)
                compile_tree(original)
                verify(original)
            data = getattr(flow, stage)(data)
            if stage != "branches":
                return dict(book=data)
        if stage == "art":
            from assets import generate

            return generate(data["canon"], payload)
        if stage not in ("branches", "check", "audit"):
            raise ValueError("未知步骤")
        book = Book.model_validate(data)
        tree = compile_tree(book)
        verify(book)
        warnings = review(book)
        if stage == "audit":
            warnings += flow.audit(book.model_dump(exclude={"assets"}))
        return dict(book=book, tree=tree, warnings=warnings)
    except ValidationError as e:
        first = e.errors(include_input=False, include_context=False, include_url=False)[
            0
        ]
        raise HTTPException(422, f"项目结构错误 · {first['type']}") from e
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        info = {
            401: "密钥无效或未授权",
            402: "账户余额不足",
            403: "无访问权限",
            404: "检查模型名与 API 地址",
            429: "达到速率或额度限制",
        }.get(code, "服务返回错误，请检查配置")
        raise HTTPException(502, f"模型服务 HTTP {code} · {info}") from e
    except httpx.HTTPError as e:
        raise HTTPException(
            502,
            f"模型服务请求失败 {type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}，请检查模型、额度和地址",
        ) from e
    except Exception as e:
        raise HTTPException(
            422,
            trace_run.clean(
                f"{stage} · {str(e) if isinstance(e, ValueError) else type(e).__name__}"
            )[:300],
        ) from e


@app.post("/jobs/{stage}")
def launch(stage: str, payload: dict):
    with jobs_lock:
        for k, (t, f) in list(jobs.items()):
            if f.done() and monotonic() - t > 900:
                jobs.pop(k)
        if len(jobs) >= 12:
            raise HTTPException(429, "队列已满，请稍后重试")
        token = uuid4().hex
        jobs[token] = (monotonic(), workers.submit(studio, stage, payload))
        return {"job": token}


@app.get("/jobs/{token}")
def poll(token: str):
    with jobs_lock:
        if token not in jobs:
            raise HTTPException(404, "任务已过期")
        _, future = jobs[token]
        if not future.done():
            return {"job": token}
        jobs.pop(token)
    return future.result()


app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
