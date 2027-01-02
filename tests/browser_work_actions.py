"""Real Chromium full-page test for delete/regenerate/retry buttons in all three UIs."""
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

mock = {"job_status": "failed", "deleted": False}
posts = {"retry": [], "regen": [], "delete": []}
job_counter = {"n": 0}

work_base = {
    "id": 101, "title": "生成失败的小说", "description": "测试作品", "status": "draft",
    "read_count": 0, "favorite_count": 0, "tags": [], "created_at": "2027-01-02T08:00:00+00:00",
    "source_path": "uploads/novels/a.txt", "source_filename": "a.txt", "has_source": True,
}

def make_job(jid=None, status=None):
    st = status or mock["job_status"]
    return {
        "id": jid or "job_old_fail", "work_id": 101, "status": st, "stage": "agent2_script" if st == "failed" else st,
        "progress": 45, "message": "API 余额不足" if st == "failed" else ("任务完成" if st == "completed" else "生成中"),
        "updated_at": "2027-01-02T08:30:00+00:00", "result": {},
        "can_retry": st in ("failed", "cancelled"),
    }

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def handle_api(route):
    req = route.request
    url = req.url.split("http://", 1)[1].split("/", 1)[1].split("?")[0]
    method = req.method
    body = {}
    try:
        body = json.loads(req.post_data or "{}")
    except Exception:
        body = {}

    def reply(data, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data, ensure_ascii=False))

    if url == "api/works" and method == "GET":
        if mock["deleted"]:
            reply([])
        else:
            w = dict(work_base)
            w["latest_ai_job"] = make_job()
            reply([w])
        return
    if url == "api/works/101" and method == "GET":
        if mock["deleted"]:
            reply({"detail": "作品不存在"}, 404); return
        w = dict(work_base); w["latest_ai_job"] = make_job(); reply(w); return
    if url == "api/works/101" and method == "DELETE":
        posts["delete"].append(body)
        mock["deleted"] = True
        route.fulfill(status=204, body=""); return
    if url == "api/works/101/story" and method == "GET":
        reply({"story": None, "updated_at": None}); return
    if url == "api/works/101/ai-latest" and method == "GET":
        reply(make_job()); return
    if url == "api/works/101/ai-retry" and method == "POST":
        posts["retry"].append(body)
        job_counter["n"] += 1
        mock["job_status"] = "running"
        reply({"job_id": f"job_retry_{job_counter['n']}", "status": "queued", "retry_of": body.get("job_id") or "job_old_fail"}, 202)
        return
    if url == "api/works/101/ai-regenerate" and method == "POST":
        posts["regen"].append(body)
        mock["job_status"] = "running"
        reply({"job_id": f"job_regen_{len(posts['regen'])}", "status": "queued"}, 202)
        return
    if url.startswith("api/ai/jobs/") and url.endswith("/cancel") and method == "POST":
        mock["job_status"] = "cancelled"
        reply({"ok": True, "status": "cancelled"}); return
    if url.startswith("api/ai/jobs/") and method == "GET":
        jid = url.split("/")[3]
        j = make_job(jid)
        j["work_id"] = 101
        reply(j); return
    if url.startswith("api/visual-templates"):
        reply({"version": "1", "templates": [], "stage": {}}); return
    if url.startswith("api/dialogue-templates"):
        reply({"presets": []}); return
    reply([])

with sync_playwright() as p:
    pw_home = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ms-playwright"
    candidates = sorted(pw_home.glob("chromium-*/chrome-win/chrome.exe"), reverse=True)
    if not candidates:
        raise SystemExit("SKIP: local chromium binary not found")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    browser = p.chromium.launch(executable_path=str(candidates[0]))
    page = browser.new_page(viewport={"width": 1440, "height": 920})
    page_errors = []
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.route("**/api/**", handle_api)

    page.goto(f"http://127.0.0.1:{port}/frontend/creator/index.html", wait_until="domcontentloaded")
    page.wait_for_timeout(1200)

    # ---------- 1) 作品管理界面 ----------
    page.evaluate("page('作品管理')")
    page.evaluate("loadWorks()")
    page.wait_for_timeout(300)
    assert page.locator('[data-regen="101"]').count() == 1, "works list regen button missing"
    assert page.locator('[data-retry-work="101"]').count() == 1, "works list retry button missing"
    assert page.locator('[data-delete="101"]').count() == 1
    assert "AI 生成失败" in page.locator('#worksTableBody').text_content()

    # 列表点重试 -> 弹出进度小窗并跑新任务
    page.locator('[data-retry-work="101"]').click()
    page.wait_for_timeout(350)
    assert len(posts["retry"]) == 1 and posts["retry"][0].get("job_id") == "job_old_fail"
    assert page.locator('#aiProgressBackdrop').evaluate("el => el.classList.contains('show')"), "progress modal should open on retry"

    # 关闭小窗（任务还在 running，关闭按钮必须可用）-> 再打开，等任务失败后小窗上出现重试按钮
    close_btn = page.locator('#aiProgressClose')
    assert close_btn.is_enabled(), "close modal button must stay enabled while job running"
    close_btn.click()
    assert not page.locator('#aiProgressBackdrop').evaluate("el => el.classList.contains('show')")

    mock["job_status"] = "failed"
    # 作品管理里重新打开该失败任务小窗
    page.evaluate("openAiProgressForJob(101, 'job_fail_again')")
    page.wait_for_timeout(300)
    assert page.locator('#aiRetryBtn').is_visible(), "retry button must be visible on failed job in modal"
    assert page.locator('#aiRegenerateBtn').is_visible() and page.locator('#aiDeleteBtn').is_visible()

    # 小窗上点重新生成（会先弹确认，已自动 accept）
    page.locator('#aiRegenerateBtn').click()
    page.wait_for_timeout(300)
    assert len(posts["regen"]) == 1, "modal regenerate button did not call ai-regenerate"

    # ---------- 2) 故事编辑界面（作品无剧本也能打开看到重试按钮） ----------
    page.evaluate("async () => { closeAiProgressModal(); await enterStoryEditor(101); }")
    page.wait_for_timeout(500)
    mock["job_status"] = "failed"
    page.evaluate("refreshStoryEditorAiActions()")
    page.wait_for_timeout(200)
    assert page.locator('#storyMap').is_visible(), "story map editor should open even when story failed"
    assert page.locator('[data-action="regenWork"]').count() == 1
    assert page.locator('#storyMap [data-action="deleteWork"]').count() == 1
    retry_map_btn = page.locator('#mapAiRetryBtn')
    assert retry_map_btn.is_visible(), "failed work retry button must show inside story editor"
    assert "重试" in retry_map_btn.text_content()

    # 点故事编辑里的重试 -> 续跑接口调用并打开进度小窗
    retry_map_btn.click()
    page.wait_for_timeout(400)
    assert len(posts["retry"]) >= 2, "story editor retry button did not call retry API"
    assert page.locator('#aiProgressBackdrop').evaluate("el => el.classList.contains('show')")

    # 重新进故事编辑点顶栏重新生成
    page.evaluate("async () => { closeAiProgressModal(); await enterStoryEditor(101); }")
    page.wait_for_timeout(300)
    page.locator('#storyMap [data-action="regenWork"]').click()
    page.wait_for_timeout(350)
    assert len(posts["regen"]) >= 2, "story editor regen button did not call regenerate API"

    # 最后测故事编辑里删除作品 -> 关闭编辑器、回作品管理、删除接口被调用
    page.evaluate("async () => { closeAiProgressModal(); await enterStoryEditor(101); }")
    page.wait_for_timeout(300)
    page.locator('#storyMap [data-action="deleteWork"]').click()
    page.wait_for_timeout(400)
    assert len(posts["delete"]) == 1, "delete API not called from story editor"
    assert not page.locator('#storyMap').is_visible(), "story editor should close after deleting current work"

    assert not page_errors, page_errors
    browser.close()
    server.shutdown()

print("Real Chromium 3-UI delete/regenerate/retry buttons test OK")
