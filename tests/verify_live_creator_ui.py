"""Verify live server on :8000 serves working story-editor restart buttons without real cost."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    with __import__("urllib.request").request.urlopen("http://127.0.0.1:8000/api/works", timeout=5) as r:
        real_works = json.loads(r.read().decode("utf-8"))
    assert real_works, "no works on live server"
    target_wid = real_works[0]["id"]

    state = {"regen_calls": [], "fake_jobs": {}, "counter": 0}

    def route_api(route):
        req = route.request
        url = req.url
        method = req.method
        if method in ("GET", "HEAD") and "/api/ai/jobs/job_live_" not in url:
            resp = route.fetch()
            route.fulfill(response=resp)
            return
        path = url.split("8000", 1)[1] if ":8000" in url else url
        body = {}
        try:
            body = json.loads(req.post_data or "{}")
        except Exception:
            body = {}
        if method == "POST" and path.endswith("/ai-regenerate"):
            state["regen_calls"].append((path, body))
            state["counter"] += 1
            jid = f"job_live_regen_{state['counter']}"
            state["fake_jobs"][jid] = {"id": jid, "work_id": target_wid, "status": "running", "stage": "agent1", "progress": 12,
                                        "message": "模拟重新生成中（测试未扣费）", "result": {}}
            route.fulfill(status=202, content_type="application/json", body=json.dumps({"job_id": jid, "status": "queued"}))
            return
        if method == "GET" and path.startswith("/api/ai/jobs/job_live_"):
            jid = path.split("/")[3]
            j = state["fake_jobs"].get(jid) or {"id": jid, "work_id": target_wid, "status": "running", "progress": 12, "result": {}}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(j, ensure_ascii=False))
            return
        # Block any other write calls during this UI verification so nothing real is overwritten.
        if method != "GET":
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "story": None}))
            return
        route.continue_()

    with sync_playwright() as p:
        pw_home = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ms-playwright"
        exe = sorted(pw_home.glob("chromium-*/chrome-win/chrome.exe"), reverse=True)[0]
        browser = p.chromium.launch(executable_path=str(exe))
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.route("**/api/**", route_api)

        page.goto("http://127.0.0.1:8000/creator", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

        # 1) 真实加载服务端 story-map.js，故事编辑器顶栏出现「重新启动」
        page.evaluate(f"async () => {{ await enterStoryEditor({target_wid}); }}")
        page.wait_for_timeout(400)
        btn = page.locator('#storyMap [data-action="regenWork"]')
        assert btn.count() >= 1 and btn.first.is_visible(), "story editor 重新启动 button not visible"
        assert "重新启动" in btn.first.text_content(), btn.first.text_content()
        page.evaluate("refreshStoryEditorAiActions()")
        page.wait_for_timeout(200)

        # 点击「重新启动」-> 请求 /ai-regenerate -> 成功打开进度小窗，不弹 Not Found
        btn.first.click()
        page.wait_for_timeout(500)
        assert len(state["regen_calls"]) == 1, state["regen_calls"]
        assert page.locator('#aiProgressBackdrop').evaluate("el => el.classList.contains('show')"), "progress modal not shown"
        assert "Not Found" not in page.locator('#aiProgressResult').text_content()

        # 2) 模拟外部 story-map.js 被缓存成没有按钮的旧版：内联兜底按钮仍注入并可用
        page.evaluate(f"async () => {{ closeAiProgressModal(); await enterStoryEditor({target_wid}); }}")
        page.evaluate("""() => {
          document.querySelectorAll('#storyMap [data-action="regenWork"],#storyMap .story-ai-inline-bar').forEach(el=>el.remove());
          ensureStoryEditorActionButtons();
        }""")
        fb = page.locator('#storyMap .story-ai-inline-bar button').filter(has_text="重新启动")
        assert fb.count() == 1 and fb.is_visible(), "inline fallback 重新启动 button missing"
        fb.click()
        page.wait_for_timeout(400)
        assert len(state["regen_calls"]) == 2, state["regen_calls"]

        assert not errors, errors
        browser.close()
    print("LIVE :8000 story-editor 重新启动 button verification OK")


if __name__ == "__main__":
    main()