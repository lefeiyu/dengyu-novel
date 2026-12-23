import json
import unittest
from unittest.mock import patch
import httpx
import app

text = (app.ROOT / "web/example.txt").read_text(encoding="utf8")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.book = app.generate(text, False)

    def test_paths(self):
        tree = app.compile_tree(self.book)
        ends = [r for r in tree if not r["choices"]]
        self.assertEqual([r["flags"] for r in ends], [{"原著": True}, {"信": True}])
        self.assertEqual(self.book.nodes[5].face, "笑")
        self.assertEqual(len(self.book.canon["social_graph"]), 1)

    def test_bad_graph(self):
        edge = self.book.nodes[0].choices[0]
        for target in [0, 100, 2]:
            edge.nextId = target
            with self.assertRaises(ValueError):
                app.compile_tree(self.book)

    def test_no_exit(self):
        self.book.nodes[0].choices[0].requires = ["钥匙"]
        with self.assertRaises(ValueError):
            app.compile_tree(self.book)

    def test_warning(self):
        n = self.book.nodes[-1]
        n.speaker, n.text = "林澈", "我要独自离开。"
        self.assertTrue(app.review(self.book, False))

    def test_short(self):
        self.assertEqual(len(app.compile_tree(app.generate("雨。", False))), 5)
        for bad in ["", "甲"*3001]:
            with self.assertRaises(ValueError):
                app.generate(bad, False)

    @patch.object(app, "KEY", "test-only")
    @patch.object(app.httpx, "post")
    def test_api_contract(self, post):
        def fake(url, headers, json, **kw):
            self.assertTrue(url.endswith("/chat/completions"))
            self.assertEqual(headers["Authorization"], "Bearer test-only")
            user = json["messages"][-1]["content"]
            if user.startswith("将带"):
                raw = app.encode(dict(world="海港", nodes=self.book.model_dump()["nodes"]))
            elif user.startswith("根据原著"):
                raw = '{"warnings":["复核"]}'
            else:
                raw = app.Mock(text.splitlines()).complete(user)
            return httpx.Response(200, request=httpx.Request("POST", url),
                                  json={"choices":[{"message":{"content":raw}}]})
        post.side_effect = fake
        result = app.run(dict(real=True, text=text))
        self.assertEqual(result["warnings"], ["复核"])
        self.assertEqual(post.call_count, 6)
        self.assertEqual(result["book"].canon["world"], "海港")
