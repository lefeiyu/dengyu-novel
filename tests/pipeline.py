"""Exercise the real five-agent orchestration offline, in an isolated database."""
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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

    def respond(role, *args, **kwargs):
        roles.add(role)
        return json.dumps({
            "characters": [{"name": "小林"}],
            "locations": [{"name": "码头"}],
            "events": [{"id": "1", "text": "等船"}],
            "scenes": [{"scene_id": "s", "cast": ["小林"], "location": "码头"}],
            "nodes": [
                {"id": "a", "type": "dialogue", "scene_id": "s", "speaker": "小林", "text": "船来了。"},
                {"id": "b", "type": "choice", "choices": [
                    {"text": "登船", "targetId": "c"}, {"text": "等候", "targetId": "d"}]},
                {"id": "c", "type": "ending", "text": "启程"},
                {"id": "d", "type": "ending", "text": "留在岸上"},
            ],
        })

    with patch.dict(os.environ, ARK_API_KEY="", ART_REVIEW="0", IMAGE_PROVIDER="none"), patch.object(creator, "BASE", root), \
            patch.object(creator, "NOVEL_DIR", novels), patch.object(ai_pipeline, "BASE", root), \
            patch.object(ai_pipeline, "call_llm", respond):
        source = "小林在码头等了很久，终于看见一艘小船缓缓驶向岸边。"
        work = client.post("/api/works", data={"title": "渡口", "import_type": "import"},
                           files={"novel_file": ("story.txt", source.encode())}).json()
        path = f"/api/works/{work['id']}"
        job = client.post(path + "/ai-generate", json={}).json()
        status = client.get("/api/ai/jobs/" + job["job_id"]).json()
        assert status["status"] == "completed", status
        assert roles == {"story", "writer", "director", "art", "engineer", "architect"}
        original = client.get(path + "/story").json()["story"]
        converted = json.loads(subprocess.run(
            ["node", "tests/story_flow.cjs", "--roundtrip"], text=True,
            input=json.dumps(original), capture_output=True, check=True).stdout)
        assert len(converted["chapters"][0]["storyGraph"]["blocks"]) >= 3
        assert converted["characters"] == original["characters"]
        assert client.put(path + "/story", json={"story":converted}).is_success
        assert client.patch(path, json={"status": "published"}).is_success
        book = public.get(f"/api/reader/works/{work['id']}").json()
        ch = book["chapters"][0]
        assert ch["backgroundTracks"] and ch["characterTracks"]
        assert ch["nodes"][1]["choices"][1]["targetId"] == "d"
        assert book["characters"][0]["name"] == "小林"
        assert "worldBible" not in book
        print("Offline pipeline OK")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp))
