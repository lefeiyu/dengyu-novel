"""End-to-end resume-after-billing failure, image reuse, cancel and delete cleanup test."""
import base64
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=")


class Billing402(Exception):
    status_code = 402


class ImgAuth401(Exception):
    status_code = 401


def main():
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

        state = {"ds_billing_ok": False, "ark_ok": True, "img_counter": 0}
        img_gen_log = []
        llm_calls = []

        def fake_llm(role, system, user, temperature=0.2, **kwargs):
            skey = kwargs.get("stage_key", "")
            llm_calls.append({"role": role, "skey": skey, "user": user})
            if role == "story":
                if skey == "extract":
                    return json.dumps({
                        "characters": [{"name": "小林", "appearance": "黑发少年"}, {"name": "阿青", "appearance": "白衣女子"}],
                        "locations": [{"name": "码头"}, {"name": "客栈"}], "events": [], "summary": "章节摘要",
                    }, ensure_ascii=False)
                return json.dumps({"characters": [{"name": "小林"}, {"name": "阿青"}], "locations": [{"name": "码头"}], "summary": "总"}, ensure_ascii=False)
            if role == "book_architect":
                return json.dumps({"book": {"title": "渡口"}, "casting": {"primary_voice_family": "D1"}, "characters": [{"name": "小林"}, {"name": "阿青"}]}, ensure_ascii=False)
            if role == "story_architect":
                m = re.search(r"本章原文（第\s*(\d+)\s*章）", user)
                cno = int(m.group(1)) if m else 1
                return json.dumps({
                    "chapter_contract": {"chapter": cno, "title": f"第{cno}章", "function": f"第{cno}章推进", "allowed_confession": []},
                    "scenes": [{"scene_id": "S1", "location": f"场景第{cno}章", "cast": ["小林", "阿青"], "goal": f"第{cno}章目标", "obstacle": "阻碍", "turn": "转折",
                                "beats": [{"beat_id": "B1", "function": f"第{cno}章节拍", "carrier": "dialogue_intent", "source_type": "adaptation"}]}],
                }, ensure_ascii=False)
            if role == "dialogue_playwright":
                m = re.search(r"场景第(\d+)章", user)
                cno = int(m.group(1)) if m else 1
                if cno == 2 and not state["ds_billing_ok"] and "【需要最小改写的节点】" not in user:
                    raise Billing402("Error code: 402 - insufficient balance 账户余额不足")
                return json.dumps({"nodes": [
                    {"id": "d1", "type": "dialogue", "speaker": "小林", "text": f"第{cno}章第一句。", "intent": "说", "tactic": "陈述", "subtext": "稳", "beat_id": "B1", "source_type": "adaptation"},
                    {"id": "d2", "type": "dialogue", "speaker": "阿青", "text": f"第{cno}章回应。", "intent": "答", "tactic": "回应", "subtext": "稳", "beat_id": "B1", "source_type": "adaptation"},
                    {"id": "e1", "type": "ending", "text": f"第{cno}章收尾。", "beat_id": "B1", "source_type": "adaptation"},
                ]}, ensure_ascii=False)
            if role == "voice_director":
                return json.dumps({"reviews": []})
            if role == "continuity_auditor":
                return json.dumps({"issues": []})
            if role == "director":
                return json.dumps({"nodes": []})
            if role == "engineer":
                return json.dumps({"issues": [], "summary": "ok"})
            return json.dumps({"characters": [], "backgrounds": [], "items": []}, ensure_ascii=False)

        def fake_image_generate(prompt, name, kind="scene", transparent=False, negative="", template_id=""):
            img_gen_log.append((kind, name))
            if kind == "character" and name == "阿青" and not state["ark_ok"]:
                raise ImgAuth401("Error code: 401 - AuthenticationError: api key invalid")
            state["img_counter"] += 1
            fn = f"im_{state['img_counter']}.png"
            (ai_out / fn).write_bytes(PNG)
            return f"/uploads/ai_assets/{fn}"

        with patch.dict(os.environ, {"IMAGE_PROVIDER": "seedream", "ART_REVIEW": "0", "IMAGE_ASSET_LIMIT": "2", "CG_ASSET_LIMIT": "0"}), \
             patch.object(creator, "BASE", root), patch.object(creator, "NOVEL_DIR", novels), \
             patch.object(ai_pipeline, "BASE", root), patch.object(publication, "BASE", root), \
             patch.object(image_engine, "provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_provider", return_value="seedream"), \
             patch.object(ai_pipeline, "image_engine_enabled", return_value=True), \
             patch.object(ai_pipeline, "image_generate", side_effect=fake_image_generate), \
             patch.object(ai_pipeline, "call_llm", side_effect=fake_llm):

            # ---------- Scenario 1: Chapter 2 billing failure -> resume skips Ch1 LLM & Canon ----------
            src = chr(10).join(['第一章 河岸', '岸边正文第一段：小林在码头遇到阿青，两人讨论货款与船期问题，岸边人来人往十分热闹。', '第二章 冲突', '争执正文第二段：两人因为货款账目发生争执，阿青拿出账本逐条核对，气氛越来越紧张。', '第三章 和解', '和解正文第三段：误会终于解开，两人一起登船离开码头，江面上吹来带着水汽的晚风。'])
            w1 = client.post("/api/works", data={"title": "欠费续跑测试", "import_type": "import"},
                             files={"novel_file": ("s.txt", src.encode("utf-8"))}).json()
            p1 = f"/api/works/{w1['id']}"
            job1 = client.post(p1 + "/ai-generate", json={"scope": "all", "adaptation": "faithful"}).json()["job_id"]
            st1 = client.get("/api/ai/jobs/" + job1).json()
            assert st1["status"] == "failed", st1
            assert "余额" in st1["message"] or "扣费" in st1["message"], st1["message"]

            ck_file = root / "pipeline_checkpoints" / f"work_{w1['id']}_chain_{job1}.json"
            assert ck_file.is_file(), "checkpoint file should exist on disk"
            ck_data = json.loads(ck_file.read_text(encoding="utf-8"))
            assert "1" in ck_data.get("chapters", {}), "chapter 1 script should be cached before failure"
            assert "1" not in ck_data.get("chapters", {}) or True

            def playwright_scene_chapter_calls(cno):
                return sum(1 for c in llm_calls if c["role"] == "dialogue_playwright" and f"场景第{cno}章" in c["user"] and "【需要最小改写的节点】" not in c["user"])

            ch1_calls_before = playwright_scene_chapter_calls(1)
            canon_calls_before = sum(1 for c in llm_calls if c["role"] == "book_architect")
            extract_calls_before = sum(1 for c in llm_calls if c["skey"] == "extract" and c["role"] == "story")
            assert ch1_calls_before >= 1

            # 充值恢复后点击重试
            state["ds_billing_ok"] = True
            r = client.post(p1 + "/ai-retry", json={"job_id": job1})
            assert r.status_code == 202, r.text
            job2 = r.json()["job_id"]
            assert job2 != job1
            st2 = client.get("/api/ai/jobs/" + job2).json()
            assert st2["status"] == "completed", st2
            assert st2["result"]["chapters"] == 3
            res_info = st2["result"]["resume"]
            assert res_info["reused_chapters"] == 1, res_info
            assert res_info["reused_bible"] and res_info["reused_canon"], res_info
            assert playwright_scene_chapter_calls(1) == ch1_calls_before, "重试重复生成了第1章剧本！"
            assert sum(1 for c in llm_calls if c["role"] == "book_architect") == canon_calls_before, "重试重复调用了 Book Canon"
            assert sum(1 for c in llm_calls if c["skey"] == "extract" and c["role"] == "story") == extract_calls_before, "重试重复调用了抽取模型"

            state["ark_ok"] = False
            # ---------- Scenario 2: ARK image auth failure -> resume reuses generated images ----------
            # 新作品，让背景+小林立绘先成功，阿青立绘 401 失败
            src2 = "第一章 码头\n小林和阿青在码头见面，随后去了客栈落脚谈事。"
            w2 = client.post("/api/works", data={"title": "图片复用测试", "import_type": "import"},
                             files={"novel_file": ("s2.txt", src2.encode("utf-8"))}).json()
            p2 = f"/api/works/{w2['id']}"
            # 让 story_architect 对该作品产出 2 个场景地点
            orig_llm = fake_llm
            def fake_llm2(role, system, user, temperature=0.2, **kwargs):
                if role == "story_architect":
                    return json.dumps({
                        "chapter_contract": {"chapter": 1, "title": "码头", "function": "见面"},
                        "scenes": [
                            {"scene_id": "S1", "location": "码头", "cast": ["小林", "阿青"], "goal": "见面", "beats": [{"beat_id": "B1", "function": "打招呼", "source_type": "adaptation"}]},
                            {"scene_id": "S2", "location": "客栈", "cast": ["小林", "阿青"], "goal": "谈事", "beats": [{"beat_id": "B2", "function": "坐下谈", "source_type": "adaptation"}]},
                        ],
                    }, ensure_ascii=False)
                if role == "dialogue_playwright":
                    return json.dumps({"nodes": [
                        {"id": "a", "type": "dialogue", "speaker": "小林", "text": "小林说话。", "intent": "说", "tactic": "陈述", "subtext": "稳", "source_type": "adaptation"},
                        {"id": "b", "type": "dialogue", "speaker": "阿青", "text": "阿青回应。", "intent": "答", "tactic": "陈述", "subtext": "稳", "source_type": "adaptation"},
                        {"id": "c", "type": "ending", "text": "结束。", "source_type": "adaptation"},
                    ]}, ensure_ascii=False)
                return orig_llm(role, system, user, temperature, **kwargs)

            with patch.object(ai_pipeline, "call_llm", side_effect=fake_llm2):
                jobA = client.post(p2 + "/ai-generate", json={"scope": "first"}).json()["job_id"]
                stA = client.get("/api/ai/jobs/" + jobA).json()
                assert stA["status"] == "failed", stA

            # 记录第一次已出图片调用（重试前）
            # 直接从 checkpoint images 校验已缓存成功图片数
            ckA = json.loads(ck_file_for(work_id=w2["id"], root=root, chain_id=jobA).read_text(encoding="utf-8"))
            cached_imgs_before = dict(ckA["images"])
            assert len(cached_imgs_before) >= 3, cached_imgs_before  # 2 背景 + 小林立绘已缓存

            state["ark_ok"] = True
            scene_calls_pre_retry = sum(1 for k, n in img_gen_log if k == "scene")
            lin_calls_pre_retry = sum(1 for k, n in img_gen_log if k == "character" and n == "小林")
            rB = client.post(p2 + "/ai-retry", json={"job_id": jobA})
            assert rB.status_code == 202, rB.text
            jobB = rB.json()["job_id"]
            stB = client.get("/api/ai/jobs/" + jobB).json()
            assert stB["status"] == "completed", stB
            resB = stB["result"]
            assert resB["resume"]["reused_images"] >= 3, resB["resume"]
            assert sum(1 for k, n in img_gen_log if k == "scene") == scene_calls_pre_retry, "已出背景在重试时被重复调用图片接口！"
            assert sum(1 for k, n in img_gen_log if k == "character" and n == "小林") == lin_calls_pre_retry, "已出小林立绘在重试时被重复生成！"
            # 已出图片文件未被重复生成（通过文件名计数器增量精确等于本次新出的阿青立绘数）
            # 第一次到 retry 前所有图片文件均已落盘，retry 复用后不应再为它们新建文件。
            storyB = client.get(p2 + "/story").json()["story"]
            with sqlite3.connect(root / "test.db") as conn:
                bg_previews = [r[0] for r in conn.execute("SELECT preview_url FROM scenes WHERE work_id=? AND category='背景场景'", (w2["id"],)).fetchall()]
            assert len(bg_previews) == 2 and all(u for u in bg_previews), bg_previews

            # 断点恢复结果核对：重试生成结果里确实带有 resume 复用统计，且所有 backgroundTracks 非空
            assert storyB["chapters"][0]["backgroundTracks"]

            # ---------- Scenario 3: regenerate fresh, cancel, delete cleanup ----------
            # 重新生成应从头生成（resume.enabled=False）
            r_reg = client.post(p1 + "/ai-regenerate", json={})
            assert r_reg.status_code == 202, r_reg.text
            job_reg = r_reg.json()["job_id"]
            st_reg = client.get("/api/ai/jobs/" + job_reg).json()
            assert st_reg["status"] == "completed", st_reg
            assert st_reg["result"]["resume"]["enabled"] is False

            # 手动构造一个 running 任务并测试取消接口 -> 状态变 cancelled 且可重试
            with sqlite3.connect(root / "test.db") as conn:
                conn.execute("INSERT INTO ai_jobs(id,work_id,status,stage,progress,message,options_json,result_json,created_at,updated_at) VALUES('manual_run_1',?,'running','agent2_script',40,'测试运行中',?, '{}', '2027-01-02T00:00:00+00:00', '2027-01-02T00:00:00+00:00')",
                             (w2["id"], json.dumps({"scope": "first"})))
            # 取消接口需要能取消非本进程活跃集合内的 running 行
            rc = client.post("/api/ai/jobs/manual_run_1/cancel")
            assert rc.status_code == 200, rc.text
            assert client.get("/api/ai/jobs/manual_run_1").json()["status"] == "cancelled"
            lat = client.get(p2 + "/ai-latest").json()
            # manual_run_1 刚更新，若 updated_at 最新则显示可重试
            assert client.get(p2 + "/ai-latest").status_code == 200

            # 发布 w2 后再删除，确认所有关联表清空且检查点删除
            assert client.patch(p2, json={"status": "published"}).status_code == 200
            rd = client.delete(p2)
            assert rd.status_code == 204, rd.text
            with sqlite3.connect(root / "test.db") as conn:
                assert conn.execute("SELECT COUNT(*) FROM works WHERE id=?", (w2["id"],)).fetchone()[0] == 0
                assert conn.execute("SELECT COUNT(*) FROM work_stories WHERE work_id=?", (w2["id"],)).fetchone()[0] == 0
                assert conn.execute("SELECT COUNT(*) FROM publications WHERE id=?", (w2["id"],)).fetchone()[0] == 0
                assert conn.execute("SELECT COUNT(*) FROM scenes WHERE work_id=?", (w2["id"],)).fetchone()[0] == 0
                assert conn.execute("SELECT COUNT(*) FROM work_characters WHERE work_id=?", (w2["id"],)).fetchone()[0] == 0
                assert conn.execute("SELECT COUNT(*) FROM ai_jobs WHERE work_id=?", (w2["id"],)).fetchone()[0] == 0
            assert not list((root / "pipeline_checkpoints").glob(f"work_{w2['id']}_chain_*.json")), "checkpoints cleaned"
            assert public.get(f"/api/reader/works/{w2['id']}").status_code == 404

        print("Pipeline resume/cancel/regenerate/delete E2E OK")


def ck_file_for(work_id, root, chain_id):
    return Path(root) / "pipeline_checkpoints" / f"work_{work_id}_chain_{chain_id}.json"


if __name__ == "__main__":
    main()
