import base64
import json
import os
import sqlite3

# 防止导入 backend.creator/database 时的 ensure_schema() 触碰仓库默认数据库。
os.environ.setdefault("STORYFORGE_DB", ":memory:")
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from backend import ai_pipeline, art_expressions as axp, art_review as ar, creator, image_engine, visual_templates as vt


class ArtReviewPromptTests(unittest.TestCase):
    def sample_char_item(self):
        facts = {"canon_zh": "黑发杏眼的少女", "canon_en": "black hair, almond eyes, young woman",
                 "wardrobe_zh": "藏青色立领制服", "wardrobe_en": "navy high-collar uniform",
                 "signature_zh": "银质发簪", "signature_en": "silver hairpin", "age_band": "young adult"}
        spec = {"eyes": "almond eyes"}
        return {
            "id": "char:c1", "kind": "character", "asset_role": "character_master", "template_id": "T1",
            "name": "林晚", "prompt": vt.build_character_prompt("T1", {"name": "林晚"}, facts, lang="zh"),
            "prompt_cn": vt.build_character_prompt("T1", {"name": "林晚"}, facts, lang="zh"),
            "prompt_lang": "zh", "facts": facts, "spec": spec,
            "sections": ar.sections_for("character", facts), "negative": "watermark",
        }

    def test_sections_and_leaf_edits_really_change_prompt(self):
        item = self.sample_char_item()
        edits = {"wardrobe": {"zh": "月白色云纹长袍，宽袖", "en": "moon-white wide-sleeve robe with cloud pattern"}}
        spec = {"eyes": "phoenix eyes", "mark": "泪痣自定义"}
        res = ar.rebuild_item_prompt(item, edits, spec, provider_kind="seedream")
        self.assertIn("月白色云纹长袍", res["prompt_zh"])
        self.assertIn("moon-white wide-sleeve robe", res["prompt_en"])
        self.assertIn("丹凤眼", res["prompt_zh"])
        self.assertIn("phoenix eyes", res["prompt_en"])
        self.assertIn("泪痣自定义", res["prompt_zh"])
        self.assertIn("头顶画到胯部", res["prompt_zh"]); self.assertIn("95%", res["prompt_zh"])

        # 模板锁定字段（如镜头/画风）即便被改也不应混入角色立绘提示词
        res_locked = ar.rebuild_item_prompt(item, None, {"shot": "full body wide shot", "art style": "pixel art"})
        self.assertNotIn("pixel art", res_locked["prompt_zh"])

    def test_apply_decision_and_cloud_negative_gate(self):
        plan = [self.sample_char_item()]
        out = ai_pipeline.apply_art_decision(plan, {
            "action": "edited",
            "items": [{"id": "char:c1", "prompt": "创作者手改后的最终提示词", "negative": "red eyes, extra weapons"}],
        })
        self.assertEqual(out[0]["prompt"], "创作者手改后的最终提示词")
        self.assertTrue(out[0]["edited"])
        self.assertEqual(out[0]["prompt_original"], plan[0]["prompt"])

        # 只改分类/spec 且 prompt 未变时，后端也兜底重算
        out2 = ai_pipeline.apply_art_decision(plan, {
            "action": "edited",
            "items": [{"id": "char:c1", "prompt": plan[0]["prompt"], "spec": {"eyes": "phoenix eyes"},
                       "category_edits": {"wardrobe": {"zh": "黑色劲装", "en": "black outfit"}}}],
        })
        self.assertIn("黑色劲装", out2[0]["prompt"])
        self.assertIn("丹凤眼", out2[0]["prompt"])

        pos_cloud, _ = vt.finalize_prompt("character", out[0]["prompt"], "T1", negative=out[0]["negative"], provider="seedream")
        self.assertIn("red eyes, extra weapons", pos_cloud)
        pos_local, neg_local = vt.finalize_prompt("character", "black hair girl", "T1", negative="extra weapons", provider="local_comfyui")
        self.assertIn("extra weapons", neg_local)

    def test_seedream_edit_passes_base64_reference(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            asset_dir = root / "uploads" / "ai_assets"
            asset_dir.mkdir(parents=True)
            # 1x1 最小合法 PNG
            png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=")
            (asset_dir / "master.png").write_bytes(png)
            captured = {}

            def fake_seedream(prompt, kind, save_dir, transparent, negative_prompt="", image_ref=None):
                captured["image_ref"] = image_ref
                captured["prompt"] = prompt
                out = Path(save_dir) / "out.png"
                out.write_bytes(png)
                return f"/uploads/{save_dir.name}/out.png", True

            with patch.object(image_engine, "BASE", root), patch.object(image_engine, "provider", return_value="seedream"), \
                 patch.object(image_engine, "_generate_seedream", side_effect=fake_seedream):
                url = image_engine.edit_image("angry face edit", "/uploads/ai_assets/master.png")
            self.assertTrue(url.endswith("out.png"))
            self.assertTrue(captured["image_ref"].startswith("data:image/png;base64,"))

    def test_decision_api_validation_and_stage_guard(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            dbfile = Path(td) / "t.db"
            with sqlite3.connect(dbfile) as c:
                c.execute("CREATE TABLE ai_jobs(id TEXT PRIMARY KEY, status TEXT, stage TEXT, art_decision_json TEXT, updated_at TEXT)")
                c.execute("INSERT INTO ai_jobs VALUES('j1','running','art_review','','')")

            @contextmanager
            def fake_db():
                conn = sqlite3.connect(dbfile)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch.object(creator, "db", fake_db):
                # 缺放置场景 -> 400
                with self.assertRaises(HTTPException) as ctx:
                    creator.submit_art_decision("j1", creator.ArtDecision(action="as_is", expression_requests=[
                        {"character_name": "林晚", "change_prompt": "愤怒正脸", "placement_hint": ""}]))
                self.assertEqual(ctx.exception.status_code, 400)

                ok = creator.submit_art_decision("j1", creator.ArtDecision(action="as_is", expression_requests=[
                    {"id": "u1", "character_name": "林晚", "change_prompt": "愤怒正脸", "placement_hint": "主角拍桌愤怒的时候"}]))
                self.assertEqual(ok["expression_requests"], 1)

                # 任务离开 art_review 阶段后 -> 409
                with sqlite3.connect(dbfile) as c:
                    c.execute("UPDATE ai_jobs SET stage='image_assets' WHERE id='j1'")
                with self.assertRaises(HTTPException) as ctx2:
                    creator.submit_art_decision("j1", creator.ArtDecision(action="as_is"))
                self.assertEqual(ctx2.exception.status_code, 409)

class VariationPlacementTests(unittest.TestCase):
    def test_prompt_lock_and_placement_tracks_snapshot(self):
        canon = {"canon_zh": "黑发少女", "canon_en": "black hair girl", "wardrobe_zh": "青色长裙", "wardrobe_en": "teal dress"}
        r_plain = axp.normalize_requests([{"character_name": "林晚", "label": "愤怒", "change_prompt": "极度愤怒，正脸", "placement_hint": "在书房拍桌愤怒的时候"}])[0][0]
        zh_p, en_p, den = axp.build_prompts(r_plain, canon, "T1", "seedream")
        self.assertIn("服装、衣领袖口、材质颜色与全部配饰完全保持参考图不变", zh_p)
        self.assertIn("2:3", zh_p) and self.assertIn("exact same outfit as reference", en_p)
        self.assertLess(den, 0.4)

        r_outfit = dict(r_plain, change_prompt="换成黑色夜行斗篷")
        zh2, en2, den2 = axp.build_prompts(r_outfit, canon, "T1", "local_comfyui")
        self.assertNotIn("参考服装：青色长裙", zh2)
        self.assertNotIn("teal dress", en2)
        self.assertGreater(den2, den)

        chapter = {
            "id": "c", "title": "第一章", "scenePlan": [{"scene_id": "S1", "location": "书房", "cast": ["林晚", "老周"], "goal": "对质"}],
            "nodes": [
                {"id": "n1", "type": "dialogue", "speaker": "林晚", "focus": "林晚", "text": "你竟敢骗我！", "action": "拍桌", "scene_id": "S1", "expression": "angry"},
                {"id": "n2", "type": "dialogue", "speaker": "老周", "focus": "老周", "text": "林晚你冷静点", "action": "", "scene_id": "S1", "expression": "worried"},
                {"id": "n3", "type": "dialogue", "speaker": "林晚", "focus": "林晚", "text": "我没事。", "action": "", "scene_id": "S1", "expression": "neutral"},
            ],
        }
        chapters = [chapter]
        variations = [{"request_id": "v1", "expression_id": "expr_angry1", "character_name": "林晚", "label": "愤怒正脸",
                       "change_prompt": "愤怒正脸", "placement_hint": "林晚在书房拍桌愤怒的时候", "expression_enum": "angry"}]

        def fake_llm(role, system, user, *a, **kw):
            return json.dumps({"placements": [{"request_id": "v1", "targets": [
                {"chapter_index": 0, "node_id": "n1"}, {"chapter_index": 0, "node_id": "n2"}], "reason": "测试"}]})
        reports, notes = axp.apply_auto_placement(fake_llm, lambda raw, **kw: json.loads(raw), chapters, variations)
        self.assertEqual(reports[0]["matched_count"], 1)
        self.assertEqual(chapter["nodes"][0]["expressionAssetId"], "expr_angry1")
        self.assertNotIn("expressionAssetId", chapter["nodes"][1])

        tracks = vt.build_focus_character_tracks(chapter, {"林晚": "c1", "老周": "c2"})
        chapter["characterTracks"] = tracks
        lin_tracks = [t for t in tracks if t["assetId"] == "c1"]
        self.assertTrue(any(t.get("expressionId") == "expr_angry1" and t["startIndex"] == 0 for t in lin_tracks))
        self.assertTrue(all(t.get("expressionId") != "expr_angry1" for t in lin_tracks if t["startIndex"] != 0))

        from backend import publication as pub_mod
        story = {"version": 4, "chapters": [chapter], "characters": [
            {"id": "c1", "name": "林晚", "role": "", "age": "", "bio": "", "portrait": "/uploads/ai_assets/m1.png",
             "expressions": [{"id": "expr_angry1", "name": "愤怒正脸", "image": "/uploads/ai_assets/expr1.png"},
                             {"id": "unused_expr", "name": "未用", "image": "/uploads/ai_assets/unused.png"}]},
        ]}
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            proot = Path(td)
            (proot / "uploads" / "ai_assets").mkdir(parents=True)
            for fn in ("m1.png", "expr1.png", "unused.png"):
                (proot / "uploads" / "ai_assets" / fn).write_bytes(png)
            with patch.object(pub_mod, "BASE", proot):
                with sqlite3.connect(":memory:") as conn:
                    conn.execute("CREATE TABLE work_stories(work_id INTEGER PRIMARY KEY, story_json TEXT, updated_at TEXT)")
                    conn.execute("CREATE TABLE scenes(id INTEGER PRIMARY KEY, work_id INTEGER, preview_url TEXT)")
                    conn.execute("CREATE TABLE publications(id INTEGER PRIMARY KEY, summary TEXT, story TEXT)")
                    conn.execute("INSERT INTO work_stories VALUES(1,?,?)", (json.dumps(story), "now"))
                    pub_mod.snapshot(conn, {"id": 1, "title": "测试", "description": "", "tags": "[]", "cover_url": ""})
                    pub = json.loads(conn.execute("SELECT story FROM publications WHERE id=1").fetchone()[0])
        exprs = pub["characters"][0]["expressions"]
        self.assertEqual([e["id"] for e in exprs], ["expr_angry1"])
        self.assertTrue(pub_tracks := [t for t in pub["chapters"][0]["characterTracks"] if t.get("expressionId") == "expr_angry1"])

    def test_modal_frontend_behavior(self):
        import subprocess
        root = Path(__file__).resolve().parents[1]
        res = subprocess.run(["node", "tests/art_review_modal.cjs"], cwd=str(root), capture_output=True, timeout=60)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace"))

    def test_full_pipeline_master_edit_and_placement_e2e(self):
        import subprocess
        import sys
        script = Path(__file__).resolve().parent / "pipeline_variations.py"
        res = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=180)
        self.assertEqual(res.returncode, 0, (res.stdout + res.stderr).decode("utf-8", "replace")[-3000:])
