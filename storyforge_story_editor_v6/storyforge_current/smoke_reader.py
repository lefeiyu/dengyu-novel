"""Run against disposable local servers only. Requires Playwright and Chromium."""
import base64
from playwright.sync_api import sync_playwright

creator = "http://127.0.0.1:8000"
reader = "http://127.0.0.1:8010"
pixel = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
story = dict(characters=[dict(id="a", name="阿青", portrait=pixel, bio="守门人")],
             chapters=[dict(title="第一章", characterTracks=[dict(assetId="a", duration=3)], nodes=[
                 dict(id="a", type="narration", text="夜深了"),
                 dict(id="b", type="dialogue", speaker="阿青", text="去哪？"),
                 dict(id="c", type="choice", choices=[dict(text="出门", targetId="e"),
                                                      dict(text="留下", targetId="d")]),
                 dict(id="d", type="ending", text="留守"),
                 dict(id="e", type="end", text="远行")])])

with sync_playwright() as pw:
    api = pw.request.new_context()
    result = api.post(creator+"/api/works", form=dict(title="测试之门", tags='["女频","奇幻"]'))
    assert result.status == 201, result.text()
    key = str(result.json()["id"])
    work = creator+"/api/works/"+key
    public = reader+"/api/reader/works/"+key
    publish = dict(status="published")
    scene = api.post(creator+"/api/scenes", multipart={"scene_file": {
        "name":"test.png", "mimeType":"image/png", "buffer":base64.b64decode(pixel.split(",")[1])}})
    scene_id = scene.json()["id"]
    story["chapters"][0]["backgroundTracks"] = [dict(assetId=scene_id, duration=4)]
    try:
        assert api.patch(work, data=publish).status == 400
        assert api.get(public).status == 404
        assert api.put(work+"/story", data=dict(story=story)).ok
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium")
        editor = browser.new_page()
        editor.set_default_timeout(5000)
        editor.on("dialog", lambda dialog: dialog.accept())
        editor.goto(creator)
        editor.locator("[data-page=作品管理]").click()
        with editor.expect_response(work) as response:
            editor.locator("tr").filter(has_text="测试之门").first.get_by_text("发布",exact=True).click()
        assert response.value.ok
        story["chapters"][0]["nodes"][0]["text"]="秘密草稿"
        assert api.put(work+"/story", data=dict(story=story)).ok
        assert "秘密草稿" not in api.get(public).text()
        assert "source_path" not in api.get(public).text()
        assert api.get(reader+"/api/works").status == 404

        for width, choice, ending in [(1280, "出门", "远行"), (375, "留下", "留守")]:
            page = browser.new_page(viewport=dict(width=width, height=800))
            page.set_default_timeout(4000)
            page.on("pageerror", lambda e: print(e))
            page.goto(reader)
            def click(text):
                page.get_by_text(text, exact=True).first.click()
            click("女频")
            page.locator("select").select_option("奇幻")
            page.locator("input").fill("测试之门")
            page.locator(".card").first.click()
            click("加入书架")
            click("开始阅读")
            page.get_by_text("夜深了").wait_for()
            assert page.locator(".bg").evaluate("img=>img.naturalWidth") == 1
            assert page.locator(".cast img").count()==1
            click("继续 →")
            click("继续 →")
            click(choice)
            page.get_by_text(ending).wait_for()
            page.reload()
            click("书架")
            page.locator(".card").first.click()
            click("继续阅读")
            page.get_by_text(ending).wait_for()
            click("记录")
            page.locator(".card").first.wait_for()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            print(width, ending, "OK")
        browser.close()
        assert api.patch(work, data=dict(status="draft")).ok
        assert api.get(public).status == 404
    finally:
        assert api.delete(creator+"/api/scenes/"+str(scene_id)).ok
        assert api.delete(work).ok
