"""Reproduce work-19 background loss and verify every scene gets its own background image."""
import base64
import json
import os
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)


def run_case(case: str):
    with TemporaryDirectory(ignore_cleanup_errors=True) as td:
        root = Path(td)
        os.environ["STORYFORGE_DB"] = str(root / "test.db")
        from backend import ai_pipeline, creator, reader, image_engine, publication

        novels = root / "uploads" / "novels"
        ai_out = root / "uploads" / "ai_assets"
        novels.mkdir(parents=True)
        ai_out.mkdir(parents=True)
        client = TestClient(creator.app)
        public = TestClient(reader.app)

        gen_calls = []
        counter = {"n": 0}

        def fake_image_generate(prompt, name, kind="scene", transparent=False, negative="", template_id=""):
            counter["n"] += 1
            fn = f"img_{counter['n']}.png"
            (ai_out / fn).write_bytes(PNG_BYTES)
            url = f"/uploads/ai_assets/{fn}"
            gen_calls.append({"kind": kind, "name": name, "prompt": prompt, "url": url})
            return url

        scene_texts = {
            "S1": ("河岸上阳光暖暖地照着草地。", "姐姐坐在旁边看书，我正觉得无聊。"),
            "S2": ("一直往下掉，书架和橱柜从身边掠过。", "我把果酱瓶放回架子上，心里直发慌。"),
            "S3": ("走廊两侧的门一扇接一扇，全都锁着。", "玻璃桌上的金钥匙够不着门把手。"),
        }

        def respond(role, system, user, temperature=0.2, **kwargs):
            skey = kwargs.get("stage_key", "")
            if role == "story" and skey == "extract":
                locs = [{"name": "河岸", "description": "河岸边草地"}, {"name": "兔子洞"}] if case == "merge_drops_locs" else []
                return json.dumps({"characters": [{"name": "爱丽丝"}, {"name": "白兔"}], "locations": locs, "events": [], "summary": "爱丽丝追兔子"}, ensure_ascii=False)
            if role == "story" and skey == "merge":
                # 复现事故：合并模型只返回 characters，把 locations/era/region 全部漏掉
                return json.dumps({"characters": [{"name": "爱丽丝", "appearance": "金发女孩"}, {"name": "白兔"}]}, ensure_ascii=False)
            if role == "book_architect":
                return json.dumps({
                    "book": {"title": "爱丽丝", "region": "英国", "era": "维多利亚"}, "casting": {"primary_voice_family": "D3"},
                    "characters": [{"name": "爱丽丝"}],
                    "seeds": [{"id": "s1", "plant_chapter": 1, "payoff_chapter": 5, "status": "planted", "forbidden_terms": ["黄金钥匙暗号"]}],
                }, ensure_ascii=False)
            if role == "story_architect":
                return json.dumps({
                    "chapter_contract": {"chapter": 1, "title": "兔子洞", "function": "追兔入洞", "allowed_confession": []},
                    "scenes": [
                        {"scene_id": "S1", "location": "河岸草地；篱笆下那个大得惊人的兔子洞口", "cast": ["爱丽丝", "白兔"], "goal": "追兔", "obstacle": "兔子钻进洞", "turn": "掉进洞", "beats": [
                            {"beat_id": "B1", "function": "草地追兔", "carrier": "action", "source_type": "adaptation"}]},
                        {"scene_id": "S2", "location": "兔子洞的竖井；井壁两侧的橱柜与书架", "cast": ["爱丽丝"], "goal": "下落", "obstacle": "深井", "turn": "落地", "beats": [
                            {"beat_id": "B2", "function": "竖井下落", "carrier": "action", "source_type": "adaptation"}]},
                        {"scene_id": "S3", "location": "挂着一排灯的低矮走廊；帘后的十五英寸小门；实心玻璃三脚桌", "cast": ["爱丽丝"], "goal": "找门", "obstacle": "门锁", "turn": "找到花园门", "beats": [
                            {"beat_id": "B3", "function": "走廊试门", "carrier": "action", "source_type": "adaptation"}]},
                    ],
                }, ensure_ascii=False)
            if role == "dialogue_playwright":
                if "【需要最小改写的节点】" in user:
                    # 模拟局部修复模型不听话，返回整章 nodes 或只给 S3 节点——代码必须忽略结构、只保原文去禁词
                    return json.dumps({"nodes": [{"id": "only_s3", "type": "dialogue", "speaker": "爱丽丝", "text": "只剩走廊", "scene_id": "S3"}]}, ensure_ascii=False)
                # 按 user 中 Scene Card 的 scene_id 判断当前场景，故意把 scene_name 写错成“低矮走廊”
                if '"scene_id": "S1"' in user and "河岸草地" in user.split('"scene_id": "S1"', 1)[1][:120]:
                    sid = "S1"
                elif '"scene_id": "S2"' in user and "兔子洞的竖井" in user.split('"scene_id": "S2"', 1)[1][:120]:
                    sid = "S2"
                else:
                    sid = "S3"
                t0, t1 = scene_texts[sid]
                if sid == "S2":
                    t0 = t0 + "听说那个黄金钥匙暗号就能开门。"  # 故意触发 FUTURE_LEAK
                nodes = [
                    {"id": "a", "type": "dialogue", "speaker": "爱丽丝", "text": t0, "scene_id": sid, "scene_name": "低矮走廊",
                     "intent": "说话", "tactic": "陈述", "subtext": "心里有事", "beat_id": "B1", "source_type": "adaptation", "direction": {"background": "低矮走廊"}},
                    {"id": "b", "type": "choice", "text": "怎么办？", "choices": [{"text": "只看", "targetId": "a"}], "scene_id": sid, "scene_name": "低矮走廊", "beat_id": "B1"},  # 故意 1 个选项
                    {"id": "c", "type": "dialogue", "speaker": "爱丽丝", "text": t1, "scene_id": sid, "scene_name": "低矮走廊",
                     "intent": "反应", "tactic": "自语", "subtext": "不安", "beat_id": "B1", "source_type": "adaptation"},
                ]
                return json.dumps({"nodes": nodes}, ensure_ascii=False)
            if role == "voice_director":
                return json.dumps({"reviews": []})
            if role == "continuity_auditor":
                return json.dumps({"issues": []})
            if role == "director":
                return json.dumps({"nodes": []})
            if role == "engineer":
                return json.dumps({"issues": [], "summary": "ok"})
            return json.dumps({"characters": [], "backgrounds": [{"name": "河岸草地", "scene_zh": "阳光草地"}, {"name": "兔子洞的竖井", "scene_zh": "深井"}, {"name": "挂着一排灯的低矮走廊", "scene_zh": "长廊"}], "items": []}, ensure_ascii=False)

        with patch.dict(os.environ, {"IMAGE_PROVIDER": "seedream", "ART_REVIEW": "0", "IMAGE_ASSET_LIMIT": "1", "CG_ASSET_LIMIT": "1"}), \
             patch.object(creator, "BASE", root), patch.object(creator, "NOVEL_DIR", novels), \
             patch.object(ai_pipeline, "BASE", root), patch.object(publication, "BASE", root), \
             patch.object(image_engine, "provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_engine_enabled", return_value=True), \
             patch.object(ai_pipeline, "image_generate", side_effect=fake_image_generate), \
             patch.object(ai_pipeline, "call_llm", side_effect=respond):
            source = "第一章 兔子洞\\n爱丽丝在河岸草地上追着白兔跑，一头扎进了兔子洞，下落很久后到了低矮走廊。"
            work = client.post("/api/works", data={"title": f"背景回归-{case}", "import_type": "import"},
                               files={"novel_file": ("story.txt", source.encode("utf-8"))}).json()
            path = f"/api/works/{work['id']}"
            job = client.post(path + "/ai-generate", json={"scope": "first"}).json()
            status = client.get("/api/ai/jobs/" + job["job_id"]).json()
            assert status["status"] == "completed", status

            # 1) 尽管 IMAGE_ASSET_LIMIT=1，3 个分场地点的背景图仍全部生成
            scene_gens = [g for g in gen_calls if g["kind"] == "scene"]
            assert len(scene_gens) == 3, [(g["kind"], g["name"]) for g in gen_calls]

            story = client.get(path + "/story").json()["story"]
            ch = story["chapters"][0]
            # 2) 三个场景节点都在，未被修复吞掉；scene_name 与所属场景卡一致
            sid_counts = Counter(n.get("scene_id") for n in ch["nodes"])
            assert set(sid_counts.keys()) >= {"S1", "S2", "S3"}, sid_counts
            loc_by_sid = {sp["scene_id"]: sp["location"] for sp in ch["scenePlan"]}
            assert len(loc_by_sid) == 3 and all(len(v) < 20 for v in loc_by_sid.values())
            for n in ch["nodes"]:
                assert n.get("scene_name") == loc_by_sid[n["scene_id"]], (n["scene_id"], n["scene_name"])
            # S1 河岸节点没有被错误标成低矮走廊
            s1_nodes = [n for n in ch["nodes"] if n.get("scene_id") == "S1"]
            assert any("河岸" in n.get("text", "") for n in s1_nodes)
            # 3) 未来禁词已去除，且不是因为删节点实现
            assert not any("黄金钥匙暗号" in n.get("text", "") for n in ch["nodes"])
            # 4) 每节点 sceneId 非空、背景轨道 100% 覆盖、3 个场景用 3 张不同背景
            bg_tracks = ch["backgroundTracks"]
            assert bg_tracks, "backgroundTracks empty"
            cov = set()
            for t in bg_tracks:
                cov.update(range(t["startIndex"], t["startIndex"] + t["duration"]))
            assert cov == set(range(len(ch["nodes"]))), (cov, len(ch["nodes"]))
            scene_assets = {sp["scene_id"]: next((t["assetId"] for t in bg_tracks if t["startIndex"] == min(i for i, n in enumerate(ch["nodes"]) if n.get("scene_id") == sp["scene_id"])), None) for sp in ch["scenePlan"]}
            assert len(set(scene_assets.values())) == 3, scene_assets
            for n in ch["nodes"]:
                assert str(n.get("sceneId") or "") == str(scene_assets[n["scene_id"]]), (n.get("sceneId"), n.get("scene_id"))

            ma = (story.get("mediaAudit") or {})
            assert ma.get("placeholders", 0) == 0, ma

            # 5) 发布到玩家端后 3 张背景都真实存在可下发
            assert client.patch(path, json={"status": "published"}).status_code == 200
            book = public.get(f"/api/reader/works/{work['id']}").json()
            assert len(book.get("scenes") or {}) >= 3, book.get("scenes")
            for aid in set(scene_assets.values()):
                assert book["scenes"].get(str(aid)), (aid, book.get("scenes"))
        print(f"Background per-scene E2E OK ({case})")


if __name__ == "__main__":
    import subprocess
    if len(sys.argv) >= 3 and sys.argv[1] == "--one":
        run_case(sys.argv[2])
    else:
        for c in ("merge_drops_locs", "extracts_also_no_locs"):
            res = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--one", c], capture_output=True, timeout=180)
            if res.returncode != 0:
                sys.stderr.write(res.stdout.decode("utf-8", "replace") + res.stderr.decode("utf-8", "replace"))
                raise SystemExit(res.returncode)
            sys.stdout.write(res.stdout.decode("utf-8", "replace"))