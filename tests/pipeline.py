"""Exercise the multi-stage narrative pipeline offline in an isolated database."""
import json
import os
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient


def run(root):
    os.environ["STORYFORGE_DB"] = str(root / "test.db")
    from backend import ai_pipeline, creator, reader

    assets = root / "uploads"
    novels = assets / "novels"
    novels.mkdir(parents=True)
    client = TestClient(creator.app)
    public = TestClient(reader.app)
    roles = set()
    prompts_by_role = {}

    def respond(role, *args, **kwargs):
        roles.add(role)
        prompts_by_role.setdefault(role, []).append(str(args[1]) if len(args) > 1 else "")
        if role == "director":
            # 演出导演尝试篡改台词：代码必须忽略 text，只允许表情/镜头变化。
            return json.dumps({"nodes": [{"id": "s1_a", "expression": "happy", "text": "导演篡改后的句子"}]}, ensure_ascii=False)
        return json.dumps({
            "characters": [{"name": "小林", "voice": "短句"}],
            "locations": [{"name": "码头"}],
            "events": [{"id": "1", "text": "等船"}],
            "scenes": [{"scene_id": "s", "cast": ["小林"], "location": "码头"}],
            "nodes": [
                {"id": "a", "type": "dialogue", "scene_id": "s", "speaker": "小林", "text": "船来了。"},
                {"id": "b", "type": "choice", "text": "怎么办？", "choices": [
                    {"text": "登船", "targetId": "c"}, {"text": "等候", "targetId": "d"}]},
                {"id": "c", "type": "ending", "text": "启程"},
                {"id": "d", "type": "ending", "text": "留在岸上"},
            ],
        }, ensure_ascii=False)

    with patch.dict(os.environ, ARK_API_KEY="", ART_REVIEW="0", IMAGE_PROVIDER="none"), patch.object(creator, "BASE", root), \
            patch.object(creator, "NOVEL_DIR", novels), patch.object(ai_pipeline, "BASE", root), \
            patch.object(ai_pipeline, "call_llm", respond):
        source = (
            "第一章 渡口\n小林在码头等了很久，终于看见一艘小船缓缓驶向岸边。\n"
            "第二章 暗门\n小林后来才发现后山废井藏着铜铃的秘密，那口暗门直到今夜才开启。\n"
        )
        work = client.post("/api/works", data={"title": "渡口", "import_type": "import"},
                           files={"novel_file": ("story.txt", source.encode("utf-8"))}).json()
        path = f"/api/works/{work['id']}"
        # scope=first 只产第一章可玩剧本，但 Book Canon 输入必须包含第二章。
        job = client.post(path + "/ai-generate", json={"scope": "first", "dialogue_preset": "P5"}).json()
        status = client.get("/api/ai/jobs/" + job["job_id"]).json()
        assert status["status"] == "completed", status
        assert status["result"]["dialogue_preset"] == "P5"
        expected_roles = {
            "story", "book_architect", "story_architect", "dialogue_playwright",
            "voice_director", "continuity_auditor", "director", "art", "engineer",
        }
        assert expected_roles.issubset(roles), (roles, expected_roles)
        canon_prompts = "\n".join(prompts_by_role.get("book_architect", []))
        assert "后山废井" in canon_prompts, "Book Canon 在首章试读模式下也必须看到全书后文"

        original = client.get(path + "/story").json()["story"]
        assert len(original["chapters"]) == 1
        assert original["chapters"][0]["nodes"][0]["text"] == "船来了。"
        assert original["chapters"][0]["nodes"][0].get("expression") == "happy"
        assert "narrativeCanon" in original and "chapterContract" in original["chapters"][0]

        proc = subprocess.run(
            ["node", "tests/story_flow.cjs", "--roundtrip"],
            input=json.dumps(original, ensure_ascii=False).encode("utf-8"), capture_output=True, check=True,
        )
        converted = json.loads(proc.stdout.decode("utf-8"))
        assert len(converted["chapters"][0]["storyGraph"]["blocks"]) >= 3
        assert converted["characters"] == original["characters"]
        assert client.put(path + "/story", json={"story": converted}).is_success
        assert client.patch(path, json={"status": "published"}).is_success
        book = public.get(f"/api/reader/works/{work['id']}").json()
        ch = book["chapters"][0]
        assert ch["backgroundTracks"] and ch["characterTracks"]
        assert ch["nodes"][1]["choices"][1]["targetId"] == ch["nodes"][3]["id"]
        assert book["characters"][0]["name"] == "小林"
        assert "worldBible" not in book and "narrativeCanon" not in book
        assert "chapterContract" not in ch and "subtext" not in ch["nodes"][0]

        # 模板目录接口可用
        cat = client.get("/api/dialogue-templates")
        assert cat.is_success and len(cat.json()["presets"]) >= 8
        print("Offline pipeline OK")


if __name__ == "__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        run(Path(temp))
