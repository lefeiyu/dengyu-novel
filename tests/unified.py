"""Single-site UI regression, called from tests.browser with a disposable database."""
from shutil import which
from playwright.sync_api import sync_playwright


def check_site(base, legacy):
    with sync_playwright() as pw:
        api = pw.request.new_context()
        result = api.post(base+"/api/works", multipart={
            "title":"灯火渡", "tags":'["古风","女频"]', "import_type":"import",
            "novel_file":{"name":"sample.txt","mimeType":"text/plain","buffer":"测试原稿".encode()}})
        assert result.status == 201
        work = result.json()
        key = str(work["id"])
        assert api.get(base+"/"+work["source_path"]).status == 404
        path = base+"/api/works/"+key
        public = base+"/api/reader/works/"+key
        assert api.get(public).status == 404
        data = dict(chapters=[dict(id="one",title="渡口",nodes=[
            dict(id="a",type="narration",text="渡口的灯亮了"),
            dict(id="b",type="end",text="船来了")])])
        assert api.put(path+"/story",data=dict(story=data)).ok
        browser = pw.chromium.launch(executable_path=which("chromium"))
        for w in (390,1440):
            page = browser.new_page(viewport=dict(width=w,height=844),is_mobile=w==390,has_touch=w==390)
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog",lambda d:d.accept())
            def click(label):
                page.get_by_text(label,exact=True).first.click()
            page.goto(base)
            page.locator(".empty").wait_for()
            click("创作")
            page.wait_for_url(base+"/creator")
            page.locator("[data-page=作品管理]").click()
            page.locator("[data-publish='"+key+"']").click()
            page.locator("[data-unpublish]").wait_for()
            assert page.get_by_text("查看作品",exact=True).get_attribute("href") == "/book/"+key
            click("← 返回阅读")
            page.wait_for_url(base+"/")
            page.locator(".card").first.click()
            page.wait_for_url(base+"/book/"+key)
            page.reload()
            click("加入书架")
            click("开始阅读")
            page.wait_for_url(base+"/read/"+key)
            click("继续 →")
            page.reload()
            page.get_by_text("船来了").wait_for()
            page.go_back()
            click("继续阅读")
            page.get_by_text("船来了").wait_for()
            click("记录")
            page.wait_for_url(base+"/history")
            page.locator(".card").first.wait_for()
            click("书架")
            page.wait_for_url(base+"/bookshelf")
            page.reload()
            page.locator(".card").first.wait_for()
            click("我的")
            page.wait_for_url(base+"/profile")
            page.locator(".personal-links a").click()
            page.locator("[data-page=作品管理]").click()
            page.locator("[data-unpublish]").click()
            page.locator("[data-publish]",has_text="发布").wait_for()
            page.locator("[data-unpublish]").wait_for(state="detached")
            click("← 返回阅读")
            page.locator(".empty").wait_for()
            assert api.get(public).status == 404
            assert not errors, errors
            page.goto(legacy)
            assert not page.locator(".create-entry").is_visible()
            page.close()
            print(w,"unified OK")
        browser.close()
        assert api.delete(path).ok
