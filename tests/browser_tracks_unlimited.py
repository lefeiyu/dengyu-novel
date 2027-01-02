"""Real Chromium verification of reader multi-character and studio multi-track/CG editing."""
import base64
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PNG_B64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="

reader_harness = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<div id="stage" style="position:relative;width:1200px;height:675px"></div>
<script src="/frontend/shared/playback.js"></script>
<script src="/frontend/shared/media.js"></script>
<script src="/frontend/shared/nodes.js"></script>
<script>
function add(parent, tag, text = "", cls = "") { const el = document.createElement(tag); el.className = cls; el.textContent = text; parent.append(el); return el; }
</script>
<script src="/frontend/reader/assets/scene.js"></script>
</body></html>"""


def run_reader_test(page, base):
    page.goto(base + "/frontend/creator/index.html", wait_until="domcontentloaded")
    page.set_content(reader_harness.replace('/frontend/', base + '/frontend/'))
    # set_content with script src absolute http URLs works when page has origin
    page.wait_for_timeout(300)
    res = page.evaluate("""async (png) => {
      const stage = document.getElementById('stage');
      const book = { styleTemplate: { id: 'T1', locked: true }, scenes: { '10': png },
        characters: [ { id: 'a', name: '阿青', portrait: png, expressions: [] }, { id: 'b', name: '小林', portrait: png, expressions: [] } ] };
      const chapter = {
        nodes: [ { id: 'n1', type: 'dialogue', speaker: '阿青', text: '同框', timelineCol: 0, sceneId: '10', expression: 'neutral' } ],
        backgroundTracks: [ { id: 'bg1', assetId: '10', startIndex: 0, duration: 1 } ],
        characterTracks: [
          { id: 'tA', assetId: 'a', startIndex: 0, duration: 1, slot: 'left', position: 'left' },
          { id: 'tB', assetId: 'b', startIndex: 0, duration: 1, slot: 'right', position: 'right' }
        ],
        cgTracks: [],
      };
      const layers = new SceneLayers(stage, book);
      layers.render(chapter, 0);
      await new Promise(r => setTimeout(r, 150));
      const actors = [...stage.querySelectorAll('.cast .actor')].map(el => ({ actor: el.dataset.actor, left: el.style.left, imgs: el.querySelectorAll('img').length }));
      const singleChapter = { ...chapter, characterTracks: [ chapter.characterTracks[0] ] };
      layers.render(singleChapter, 0);
      await new Promise(r => setTimeout(r, 80));
      const singleActors = [...stage.querySelectorAll('.cast .actor')].filter(el => !el.classList.contains('leaving')).length;
      const bgImgs = stage.querySelectorAll('.backdrop img').length;
      return { actors, singleActors, bgImgs };
    }""", PNG_B64)
    assert len(res["actors"]) == 2, res
    assert res["actors"][0]["left"] != res["actors"][1]["left"], res
    assert res["singleActors"] == 1, res
    assert res["bgImgs"] >= 1, res
    print("Reader multi-character + background coexist OK:", res)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run_studio_test(browser, base):
    story = {
        "version": 4, "id": "s1", "sceneId": "scene_root",
        "styleTemplate": {"id": "T1", "version": "1.0", "locked": True},
        "characters": [
            {"id": "ca", "name": "甲", "portrait": PNG_B64, "expressions": []},
            {"id": "cb", "name": "乙", "portrait": PNG_B64, "expressions": []},
        ],
        "chapters": [{
            "id": "ch1", "title": "第一幕", "laneCount": 2, "timelineColumnCount": 4,
            "nodes": [
                {"id": "n0", "type": "dialogue", "speaker": "甲", "text": "第一句", "timelineCol": 0, "sceneId": "10"},
                {"id": "n1", "type": "dialogue", "speaker": "乙", "text": "第二句", "timelineCol": 1, "sceneId": "10"},
                {"id": "n2", "type": "choice", "text": "选", "timelineCol": 2, "sceneId": "10", "choices": [{"text": "好", "targetId": "n3"}]},
                {"id": "n3", "type": "narration", "text": "收尾", "timelineCol": 3, "sceneId": "10"},
            ],
            "backgroundTracks": [{"id": "bg1", "assetId": "10", "startIndex": 0, "duration": 4}],
            "characterTracks": [
                {"id": "ct1", "assetId": "ca", "startIndex": 0, "duration": 3, "slot": "left"},
                {"id": "ct2", "assetId": "cb", "startIndex": 0, "duration": 3, "slot": "right"},
            ],
            "cgTracks": [{"id": "cg1", "assetId": "11", "startIndex": 1, "duration": 1}],
            "bgmTracks": [{"id": "bgm1", "name": "背景乐", "url": "/fake.mp3", "startIndex": 0, "duration": 4, "action": "play"}],
            "sfxTracks": [],
            "scenePlan": [], "plotOutline": {},
        }],
    }
    put_bodies = []

    def api(route):
        req = route.request
        u = req.url.split("?")[0]
        path = u.split(str(port_global))[-1]
        method = req.method
        def reply(d, code=200):
            route.fulfill(status=code, content_type="application/json", body=json.dumps(d, ensure_ascii=False))
        if path == "/api/works" and method == "GET":
            reply([{"id": 5, "title": "轨道测试作", "status": "draft", "tags": [], "description": "", "created_at": "2027-01-02"}]); return
        if path == "/api/works/5" and method == "GET":
            reply({"id": 5, "title": "轨道测试作", "status": "draft"}); return
        if path == "/api/works/5/story" and method == "GET":
            reply({"story": story, "updated_at": None}); return
        if path == "/api/works/5/story" and method == "PUT":
            body = json.loads(req.post_data)
            put_bodies.append(body["story"])
            reply({"ok": True, "updated_at": "2027-01-02T10:00:00+00:00"}); return
        if path == "/api/scenes":
            reply([{"id": 10, "name": "书房背景", "category": "背景场景", "preview_url": PNG_B64, "work_id": 5},
                   {"id": 11, "name": "高潮CG", "category": "关键CG", "preview_url": PNG_B64, "work_id": 5}]); return
        if path.startswith("/api/works/5/media") or path.startswith("/api/audio-assets"):
            reply([]); return
        if method != "GET":
            reply({"ok": True}); return
        reply([])

    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.route("**/api/**", api)
    page.goto(base + "/frontend/creator/index.html", wait_until="domcontentloaded")
    page.wait_for_timeout(1000)

    page.evaluate("async () => { allWorks = await apiFetch('/api/works'); await enterStoryEditor(5); }")
    page.wait_for_timeout(300)
    # 双击剧情块进入通用轨道剪辑台
    page.locator('#mapCards [data-block]').first.dblclick()
    page.wait_for_timeout(400)

    assert page.locator('#tsStudio').evaluate("el => el.classList.contains('on')"), "timeline studio did not open"
    grid_html = page.locator('#tsGrid').inner_html()
    assert 'data-clip="cg|' in grid_html, "CG track must be visible on timeline grid"
    assert grid_html.count('data-clip="character|') >= 2, "two character tracks must be visible"
    assert 'data-clip="background|' in grid_html and 'data-clip="bgm|' in grid_html

    # 连点 3 次新轨道（通过真实 DOM click 冒泡到剪辑台根监听），laneCount 必须从 2 涨到 5
    page.evaluate("""() => {
      for (let i = 0; i < 3; i++) {
        const b = document.createElement('button'); b.setAttribute('data-addlane', '');
        document.getElementById('tsStudio').appendChild(b); b.click(); b.remove();
      }
    }""")
    lane_rows = page.locator('#tsGrid > .ts-lane').count() - 1  # minus header row
    assert lane_rows >= 5, ("expected >=5 lane rows after adding 3 tracks, got", lane_rows)

    # 保存并验证 PUT 到后端的 laneCount 与所有轨道类型都没丢
    page.evaluate("async () => { await persistStory(false); await storyWrite; }")
    assert put_bodies, "PUT story never called"
    saved = put_bodies[-1]
    sch = saved["chapters"][0]
    assert sch.get("laneCount", 0) >= 5, ("saved laneCount must stay >=5", sch.get("laneCount"))
    assert any(t.get("assetId") == "10" for t in sch["backgroundTracks"]), sch["backgroundTracks"]
    assert {t.get("assetId") for t in sch["characterTracks"]} == {"ca", "cb"}, sch["characterTracks"]
    assert any(t.get("assetId") == "11" for t in sch["cgTracks"]) and len(sch["bgmTracks"]) >= 1

    # 再测通过真实弹窗往指定轨道新增一张 CG 插画 -> cgTracks +1 且背景/人物不变
    page.evaluate("openMediaTrackModal('cg', null, 0)")
    page.wait_for_timeout(100)
    assert page.locator('#mediaTrackBadge').text_content() == 'CG 插画轨道'
    # 选 11 号 CG 素材，起止 1-2 幕
    page.locator('#mediaAssetSelect').select_option('11')
    page.locator('#mediaStartSelect').fill('1')
    page.locator('#mediaEndInput').fill('2')
    page.locator('#mediaDurationInput').fill('2')
    page.evaluate("async () => { await saveMediaTrack(false); await storyWrite; }")
    saved2 = put_bodies[-1]["chapters"][0]
    cg_before = len(sch["cgTracks"])
    assert len(saved2["cgTracks"]) >= cg_before + 1, (cg_before, saved2["cgTracks"])
    assert {t.get("assetId") for t in saved2["characterTracks"]} == {"ca", "cb"}
    assert any(t.get("assetId") == "10" for t in saved2["backgroundTracks"])

    assert not errs, errs
    context.close()


pw_home = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ms-playwright"
exe = sorted(pw_home.glob("chromium-*/chrome-win/chrome.exe"), reverse=True)[0]
with sync_playwright() as p:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    port_global = server.server_address[1]
    base = f"http://127.0.0.1:{port_global}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=str(exe))
    page = browser.new_page()
    run_reader_test(page, base)
    page.close()
    run_studio_test(browser, base)
    browser.close()
    server.shutdown()
print("Browser multi-track/CG studio tests OK")