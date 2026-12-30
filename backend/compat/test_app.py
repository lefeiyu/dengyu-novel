"""Deterministic tests only. No claim of semantic accuracy."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app
import evidence
import models
import workflow


def episode():
    return dict(
        动机="想知道时间",
        对话对象="季夏",
        主角表情="紧张",
        季夏问="要不要等？",
        对方表情="担忧",
        季夏回答="雨停了吗？",
        新地点="码头",
        转场叙述="雨停后走向码头。",
        主角新表情="坚定",
        季夏回应="再等一刻。",
        季夏的冒险行动A="等一会",
        A的具体发现和代价="等到了朋友。",
        季夏的保守行动B="登船",
        B的具体发现和代价="赶上了船。",
    )


def fixture():
    return dict(
        version=2,
        mode="接口测试",
        source=["季夏走进大厅。", "“几点了？”季夏问。", "她最终决定离开。", "雨停了。"],
        title="钟",
        assets={},
        nodes=[],
        canon=dict(
            characters=[
                dict(name="季夏", id="one", description="旅客", appearance="白衣")
            ],
            social_graph=[],
            world="雨夜",
            events=[],
            locations=[dict(name="大厅", id="room", description="木门", line="1")],
        ),
    )


def tagged():
    with patch.object(
        workflow, "ask", return_value={"1": {"speaker": "季夏", "face": "疑惑"}}
    ):
        return workflow.dialogue(fixture())


class Workflow(unittest.TestCase):
    def test_legacy_paths(self):
        book = app.Book.model_validate_json(
            (app.ROOT / "example.json").read_text(encoding="utf8")
        )
        self.assertEqual(
            [r["flags"] for r in app.compile_tree(book) if not r["choices"]],
            [{"原著": True}, {"信": True}],
        )

    def test_bad_graph(self):
        b = app.Book.model_validate(tagged())
        for target in [0, 100, 2]:
            b.nodes[0].choices[0].nextId = target
            with self.assertRaises(ValueError):
                app.compile_tree(b)
        b.nodes[0].choices[0].nextId = 1
        b.nodes[0].choices[0].requires = ["钥匙"]
        with self.assertRaises(ValueError):
            app.compile_tree(b)

    def test_review_gate(self):
        with self.assertRaises(HTTPException):
            app.studio("dialogue", {"book": fixture()})

    def test_lossless(self):
        b = tagged()
        self.assertEqual("".join(n["text"] for n in b["nodes"]), "".join(b["source"]))
        self.assertEqual(b["nodes"][1]["characterId"], "one")
        b["nodes"][1]["speaker"] = "其他"
        with self.assertRaises(HTTPException):
            app.studio("check", {"book": b})

    def test_branch(self):
        b = tagged()
        path = dict(after="2", main="离开", alternative="停留")
        with patch.object(workflow, "ask", side_effect=[{"paths": [path]}, episode()]):
            workflow.branches(b)
        r = app.studio("check", {"book": b})
        self.assertEqual(
            [n["text"] for n in r["tree"] if not n["choices"]],
            ["雨停了。", "等到了朋友。", "赶上了船。"],
        )
        added = [n for n in b["nodes"] if n["invented"]]
        self.assertEqual(len(added), 6)
        self.assertNotEqual(added[0]["face"], added[3]["face"])
        self.assertNotEqual(added[0]["sceneId"], added[3]["sceneId"])
        self.assertEqual(len(added[3]["choices"]), 2)
        self.assertEqual(sum(bool(x["speaker"]) for x in added), 3)
        b["nodes"][2]["choices"].reverse()
        with self.assertRaises(HTTPException):
            app.studio("check", {"book": b})

    def test_scene_cues(self):
        b = fixture()
        b["source"].append("她跑向广场。")
        self.assertEqual(
            evidence.ground_scenes(b)["canon"]["locations"][-1]["name"], "广场"
        )

    @patch.object(models, "KEY", None)
    @patch.object(models, "GGUF", None)
    def test_no_fallback(self):
        with self.assertRaises(HTTPException):
            app.studio("analyze", dict(text="雨。"))

    @patch.object(models, "IMAGE_KEY", "test")
    @patch.object(models.httpx, "post")
    def test_image_prompt(self, post):
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={"data": [{"b64_json": "iVBORw0KGgo="}]},
        )
        r = app.studio("art", dict(book=fixture(), kind="actor", id="one", face="惊讶"))
        self.assertEqual(r["slot"], "actor/one/惊讶")
        self.assertIn("白衣", post.call_args.kwargs["json"]["prompt"])

    @patch.object(models, "KEY", "test")
    @patch.object(models, "GGUF", None)
    @patch.object(models.httpx, "post")
    def test_compatible(self, post):
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                dict(
                                    world="雨",
                                    events=[dict(line="1", description="雨")],
                                )
                            )
                        }
                    }
                ]
            },
        )
        b = workflow.analyze("雨。", "天")
        self.assertEqual(b["canon"]["world"], "雨")
        self.assertTrue(post.call_args.args[0].endswith("/chat/completions"))

    def test_queue(self):
        import time

        with TestClient(app.app) as c:
            token = c.post("/jobs/check", json={"book": tagged()}).json()["job"]
            for _ in range(50):
                r = c.get("/jobs/" + token).json()
                if "job" not in r:
                    break
                time.sleep(0.02)
            self.assertEqual(r["tree"][0]["id"], 0)


class Authorship(unittest.TestCase):
    def test_letter_and_multiple_quotes(self):
        parts = workflow.segments(
            [
                "这是罗青的笔迹。",
                "她拆开信封。",
                "“路上小心。”",
                "“早。”云岚笑着说道，“又见面了。”",
            ]
        )
        self.assertEqual(evidence.contextual(parts, 2, ["云岚", "罗青"])[0], "罗青")
        self.assertEqual([p["line"] for p in parts if p["quoted"]], [3, 4, 4])
        self.assertEqual(evidence.contextual(parts, 5, ["云岚", "罗青"])[0], "云岚")

    def test_spoken_emotion(self):
        parts = workflow.segments(["“怎么会？”齐云震惊地问。"])
        self.assertEqual(evidence.contextual(parts, 0, ["齐云"]), ("齐云", "震惊"))

    def test_prompt_uses_reviewed_action(self):
        b = tagged()
        b["canon"]["decisions"] = [dict(after="2", main="离开", alternative="推开侧门")]
        response = episode()
        with patch.object(workflow, "ask", return_value=response) as model:
            workflow.branches(b)
        self.assertIn("推开侧门", model.call_args.args[1]["下一步"])
        self.assertEqual(b["nodes"][2]["choices"][1]["text"], "推开侧门")
        self.assertEqual(b["nodes"][-1]["origin"], "AI 新增")

    def test_duplicate_ending(self):
        b = tagged()
        b["canon"]["decisions"] = [dict(after="2", main="离开", alternative="推开侧门")]
        response = episode()
        response["A的具体发现和代价"] = response["B的具体发现和代价"]
        with patch.object(workflow, "ask", return_value=response):
            with self.assertRaises(ValueError):
                workflow.branches(b)

    def test_missing_main_node_rejected(self):
        b = tagged()
        b["nodes"].pop()
        b["nodes"][-1]["choices"] = []
        with self.assertRaises(HTTPException):
            app.studio("check", dict(book=b))

    def test_authored_edit_preserves_source(self):
        b = tagged()
        b["nodes"][1]["text"] = "几点？"
        result = app.studio("check", dict(book=b))["book"]
        self.assertTrue(result.nodes[1].edited)
        self.assertIn("几点了", result.source[1])

    def test_image_slot_stable(self):
        c = fixture()["canon"]
        from assets import generate

        request = {"kind": "actor", "id": "one", "face": "微笑"}
        with patch.object(models, "image", return_value="test"):
            one = generate(c, request)
            c["characters"][0]["name"] = "夏天"
            self.assertEqual(one, generate(c, request))
            self.assertNotEqual(one, generate(c, {**request, "face": "冷峻"}))

    def test_no_image_provider(self):
        with patch.object(models, "IMAGE_KEY", None), self.assertRaises(ValueError):
            models.image("云")

    def test_grounding_is_marked_as_uncertain(self):
        b = fixture()
        b["source"] = [
            "季夏望向山顶。",
            "那是她的姐姐季雨留下的旗子。",
            "季雨去了北方。",
        ]
        b["canon"]["characters"].append(
            dict(id="two", name="季雨", description="", appearance="")
        )
        evidence.grounding_notes(b)
        edge = b["canon"]["social_graph"][0]
        self.assertEqual((edge["from"], edge["to"]), ("季雨", "季夏"))
        self.assertIn("待核对", edge["description"])

    def test_alias_conflict(self):
        data = tagged()
        data["source"].append("姐姐季雨留下了钥匙。")
        data["canon"]["characters"].append({"name": "季雨", "id": "two"})
        book = app.Book.model_validate(data)
        book.nodes.append(
            app.Node(id=5, line=1, invented=True, text="她和姐姐找到了季雨。")
        )
        self.assertTrue(any("季雨" in x for x in app.review(book)))


class Logging(unittest.TestCase):
    def test_secret_never_saved(self):
        secret = "private-example-value-1492"
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {"DENGYU_LOG_DIR": d, "LLM_API_KEY": secret}),
        ):
            with self.assertRaises(HTTPException):
                app.studio(
                    "check",
                    {
                        "book": {
                            "text": secret,
                            "Authorization": "not-for-log",
                            "apiKey": "never-save",
                        }
                    },
                )
            data = next(Path(d).glob("*/*.json")).read_text()
            self.assertNotIn(secret, data)
            self.assertNotIn("not-for-log", data)
            self.assertNotIn("never-save", data)
            self.assertEqual(json.loads(data)["status"], "failed")

    def test_trace_has_input_output_and_timing(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {"DENGYU_LOG_DIR": d}),
        ):
            result = app.studio("check", dict(book=tagged()))
            row = json.loads(next(Path(d, result["runId"]).glob("*.json")).read_text())
            self.assertIn("book", row["input"])
            self.assertEqual(row["output"]["book"]["title"], "钟")
            self.assertIsNone(row["error"])
            self.assertGreater(row["seconds"], 0)
