"""Offline end-to-end check for art prompt edits + master-based variations + auto placement."""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)


def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as td:
        root = Path(td)
        os.environ["STORYFORGE_DB"] = str(root / "test.db")
        os.environ.update(ARK_API_KEY="", IMAGE_PROVIDER="seedream", ART_REVIEW="1",
                          ART_REVIEW_TIMEOUT="5", IMAGE_ASSET_LIMIT="1", IMAGE_ASSET_LIMIT_CG="0", CG_ASSET_LIMIT="0")
        from backend import ai_pipeline, creator, reader, image_engine, publication

        assets = root / "uploads"
        novels = assets / "novels"
        ai_out = assets / "ai_assets"
        novels.mkdir(parents=True)
        ai_out.mkdir(parents=True)
        client = TestClient(creator.app)
        public = TestClient(reader.app)

        gen_calls = []
        edit_calls = []
        url_to_name = {}
        counter = {"n": 0}

        def save_fake_png():
            counter["n"] += 1
            fn = f"fake_{counter['n']}.png"
            (ai_out / fn).write_bytes(PNG_BYTES)
            return f"/uploads/ai_assets/{fn}"

        def fake_image_generate(prompt, name, kind="scene", transparent=False, negative="", template_id=""):
            url = save_fake_png()
            url_to_name[url] = name
            gen_calls.append({"kind": kind, "name": name, "prompt": prompt, "negative": negative, "url": url})
            return url

        def fake_engine_edit(prompt, reference_image, kind="character", **kw):
            edit_calls.append({"prompt": prompt, "reference_image": reference_image, "kind": kind})
            url = save_fake_png()
            url_to_name[url] = "expression_variant"
            return url

        def fake_wait_decision(db_path, job_id, plan, candidate_characters=None):
            assert candidate_characters and any(c.get("name") == "阿青" for c in candidate_characters)
            assert any(it.get("sections") for it in plan)
            char_item = next(it for it in plan if it.get("kind") == "character" and it.get("name") == "小林")
            # 分类槽位 + 主提示词 + 负向词都修改
            assert char_item.get("sections")
            return {
                "action": "edited",
                "items": [{"id": char_item["id"], "prompt": char_item["prompt"] + "\n【创作者手改】眉尾有红色朱砂标记",
                           "negative": "extra weapons, modern sunglasses", "spec": {"eyes": "phoenix eyes"}}],
                "expression_requests": [
                    {"id": "u_angry", "character_name": "小林", "label": "愤怒正脸",
                     "change_prompt": "表情极度愤怒的正脸，眉头紧锁", "placement_hint": "小林在码头拍桌、极度愤怒的时候"},
                    {"id": "u_side", "character_name": "阿青", "label": "侧面抱臂",
                     "change_prompt": "侧面三分之二角度，双臂交叉抱臂，服装不变", "placement_hint": "阿青在码头回避视线的场景"},
                ],
            }

        def respond(role, system, user, temperature=0.2, **kwargs):
            skey = kwargs.get("stage_key", "")
            if role == "story":
                return json.dumps({
                    "characters": [{"name": "小林", "appearance": "黑发少年"}, {"name": "阿青", "appearance": "白发女子"}],
                    "locations": [{"name": "码头", "description": "江边老码头"}],
                    "events": [], "summary": "码头对质",
                }, ensure_ascii=False)
            if role == "book_architect":
                return json.dumps({"book": {"title": "渡口", "era": "当代", "region": "中国"},
                                   "casting": {"primary_voice_family": "D4"}, "characters": [{"name": "小林"}, {"name": "阿青"}]}, ensure_ascii=False)
            if role == "story_architect":
                if skey == "qa":
                    return json.dumps({"placements": []})  # 触发关键词/场景确定性兜底
                return json.dumps({
                    "chapter_contract": {"chapter": 1, "title": "码头对质", "function": "冲突升级", "must_reveal": ["船到岸"], "allowed_confession": []},
                    "scenes": [{"scene_id": "S1", "location": "码头", "cast": ["小林", "阿青"], "goal": "对质", "obstacle": "隐瞒", "turn": "争吵", "engine": "L1",
                                "beats": [
                                    {"beat_id": "B1", "function": "平静开场", "carrier": "dialogue_intent", "source_type": "adaptation"},
                                    {"beat_id": "B2", "function": "拍桌爆发", "carrier": "action", "conflict": "欺骗被揭穿", "source_type": "adaptation"},
                                    {"beat_id": "B3", "function": "旁人劝阻", "carrier": "dialogue_intent", "source_type": "adaptation"},
                                ]}],
                }, ensure_ascii=False)
            if role == "dialogue_playwright":
                return json.dumps({"nodes": [
                    {"id": "n1", "type": "dialogue", "speaker": "小林", "focus": "小林", "text": "船马上就靠岸了。", "intent": "告知", "tactic": "陈述", "subtext": "先稳住对方", "beat_id": "B1", "source_type": "adaptation", "expression": "neutral"},
                    {"id": "n2", "type": "dialogue", "speaker": "小林", "focus": "小林", "text": "你敢骗我？我现在就拍桌跟你没完！", "action": "拍桌", "intent": "施压", "tactic": "威胁", "subtext": "忍到极限了", "beat_id": "B2", "source_type": "adaptation", "expression": "angry"},
                    {"id": "n3", "type": "dialogue", "speaker": "阿青", "focus": "阿青", "text": "你们先别吵了，船到了。", "intent": "劝和", "tactic": "安抚", "subtext": "不想卷进去", "beat_id": "B3", "source_type": "adaptation", "expression": "worried"},
                ]}, ensure_ascii=False)
            if role == "voice_director":
                return json.dumps({"reviews": []})
            if role == "continuity_auditor":
                return json.dumps({"issues": []})
            if role == "director":
                return json.dumps({"nodes": []})
            if role == "engineer":
                return json.dumps({"issues": [], "summary": "ok"})
            # art 角色（定妆事实提取与变体翻译）
            return json.dumps({"characters": [{"name": "小林", "canon_zh": "黑发少年", "canon_en": "black hair boy"},
                                              {"name": "阿青", "canon_zh": "白发女子", "canon_en": "white hair woman"}],
                               "backgrounds": [], "items": []}, ensure_ascii=False)

        with patch.dict(os.environ, {"IMAGE_PROVIDER": "seedream", "ART_REVIEW": "1", "IMAGE_ASSET_LIMIT": "1", "CG_ASSET_LIMIT": "0"}), \
             patch.object(creator, "BASE", root), patch.object(creator, "NOVEL_DIR", novels), \
             patch.object(ai_pipeline, "BASE", root), patch.object(publication, "BASE", root), \
             patch.object(image_engine, "provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_engine_enabled", return_value=True), \
             patch.object(ai_pipeline, "image_generate", side_effect=fake_image_generate), \
             patch.object(ai_pipeline, "engine_edit_image", side_effect=fake_engine_edit), \
             patch.object(ai_pipeline, "wait_art_decision", side_effect=fake_wait_decision), \
             patch.object(ai_pipeline, "call_llm", side_effect=respond):
            source = "第一章 码头\\n小林和阿青在码头争执起来，小林愤怒地拍了桌子，最后船靠岸了，事情才算平息下来。"
            work = client.post("/api/works", data={"title": "渡口变体测试", "import_type": "import"},
                               files={"novel_file": ("story.txt", source.encode("utf-8"))}).json()
            path = f"/api/works/{work['id']}"

            # 分类预览 HTTP 接口可用
            pv = client.post("/api/ai/art-prompt-preview", json={
                "item": {"kind": "character", "template_id": "T1", "name": "小林", "prompt_lang": "zh",
                         "facts": {"canon_zh": "黑发少年", "canon_en": "black hair boy", "wardrobe_zh": "青衫", "wardrobe_en": "blue shirt"},
                         "spec": {}},
                "category_edits": {"wardrobe": {"zh": "红色劲装", "en": "red outfit"}},
            })
            assert pv.is_success and "红色劲装" in pv.json()["prompt_zh"], pv.text

            job = client.post(path + "/ai-generate", json={"scope": "first", "dialogue_preset": "P4"}).json()
            status = client.get("/api/ai/jobs/" + job["job_id"]).json()
            assert status["status"] == "completed", status
            r = status["result"]
            assert r.get("expressions_generated") == 2, r

            # 母版生成：配额 1 时，因阿青配置了变体，她的母版也被补出；小林的提示词与负向词用了修改后的
            lin_master = [c for c in gen_calls if c["kind"] == "character" and c["name"] == "小林"]
            qing_master = [c for c in gen_calls if c["kind"] == "character" and c["name"] == "阿青"]
            assert lin_master and qing_master, [(c["kind"], c["name"]) for c in gen_calls]
            assert "创作者手改" in lin_master[0]["prompt"] and "extra weapons" in lin_master[0]["negative"]

            # 变体改图全部以“各自角色已生成母版”为参考图，绝不拿别人的图或另一张变体当参考
            assert len(edit_calls) == 2, edit_calls
            used_refs = {e["reference_image"] for e in edit_calls}
            master_urls = {lin_master[0]["url"], qing_master[0]["url"]}
            assert used_refs == master_urls, (used_refs, master_urls)

            story = client.get(path + "/story").json()["story"]
            chars = {c["name"]: c for c in story["characters"]}
            assert chars["小林"]["portrait"] and chars["阿青"]["portrait"]
            assert len(chars["小林"]["expressions"]) == 1 and len(chars["阿青"]["expressions"]) == 1
            nodes = story["chapters"][0]["nodes"]
            angry_node = next(n for n in nodes if "拍桌" in (n.get("text") or ""))
            calm_node = next(n for n in nodes if n.get("speaker") == "小林" and "拍桌" not in (n.get("text") or ""))
            qing_node = next(n for n in nodes if n.get("speaker") == "阿青")
            assert angry_node.get("expressionAssetId") == chars["小林"]["expressions"][0]["id"]
            assert not calm_node.get("expressionAssetId"), "平静台词节点不应被愤怒变体误伤"
            assert qing_node.get("expressionAssetId") == chars["阿青"]["expressions"][0]["id"]

            # 轨道带 expressionId，并通过 story_flow 往返保存
            tracks = story["chapters"][0]["characterTracks"]
            assert any(t.get("expressionId") == angry_node["expressionAssetId"] for t in tracks), tracks
            proc = subprocess.run(["node", "tests/story_flow.cjs", "--roundtrip"],
                                  input=json.dumps(story, ensure_ascii=False).encode("utf-8"), capture_output=True, check=True)
            converted = json.loads(proc.stdout.decode("utf-8"))
            conv_tracks = converted["chapters"][0]["characterTracks"]
            assert any(t.get("expressionId") == angry_node["expressionAssetId"] for t in conv_tracks)
            assert client.put(path + "/story", json={"story": converted}).is_success
            assert client.patch(path, json={"status": "published"}).status_code == 200

            # 玩家端快照实际拿到了被引用的表情图与轨道 expressionId
            book = public.get(f"/api/reader/works/{work['id']}").json()
            pub_chars = {c["name"]: c for c in book["characters"]}
            pub_tracks = book["chapters"][0]["characterTracks"]
            for nm in ("小林", "阿青"):
                cid = str(pub_chars[nm]["id"])
                expr_ids = {e["id"] for e in pub_chars[nm].get("expressions", [])}
                track_expr_ids = {t["expressionId"] for t in pub_tracks if str(t["assetId"]) == cid and t.get("expressionId")}
                assert track_expr_ids and track_expr_ids.issubset(expr_ids), (nm, track_expr_ids, expr_ids)
                assert all(e.get("image", "").startswith("data:image") or e.get("image") for e in pub_chars[nm]["expressions"])
        print("Master-edit variation pipeline E2E OK")


if __name__ == "__main__":
    main()