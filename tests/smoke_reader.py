"""Browser assertions for tests.browser."""
import base64
from shutil import which
from playwright.sync_api import sync_playwright
from tests.v127 import check_v127
from tests.audio import check_audio

def remember(page, *selectors):
    return [page.locator(selector).element_handle() for selector in selectors]


def check_ranges(editor, api, work, old_id, scene_id):
    def chapter():
        return api.get(work+"/story").json()["story"]["chapters"][0]

    def drag(kind, edge, steps):
        handle = editor.locator(f'[data-clip^="{kind}|"] [data-edge="{edge}"]')
        handle.scroll_into_view_if_needed()
        box = handle.bounding_box()
        x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
        step = editor.locator(".ts-headcell").evaluate_all("(c)=>c[1].offsetLeft-c[0].offsetLeft")
        editor.mouse.move(x, y)
        editor.mouse.down()
        editor.mouse.move(x + steps*step, y, steps=8)
        with editor.expect_response(work+"/story") as saved:
            editor.mouse.up()
        assert saved.value.ok

    original = chapter()
    bg, continuation = original["backgroundTracks"]
    assert continuation["assetId"] == old_id and continuation["duration"] == 1 and continuation["startIndex"] == 4
    assert bg["assetId"] == old_id and bg["duration"] == 3
    assert all("sceneId" not in n for n in original["nodes"])
    editor.locator('[data-clip^="background|"]').first.click()
    editor.locator("#mediaAssetSelect").select_option(str(scene_id))
    editor.locator("#mediaStartSelect").fill("2")
    editor.locator("#mediaEndInput").fill("1")
    editor.locator("#mediaTrackBackdrop .modal-submit").click()
    editor.locator("#mediaModalError").wait_for()
    editor.locator("#mediaEndInput").fill("4")
    assert editor.locator("#mediaDurationInput").input_value() == "3"
    with editor.expect_response(work+"/story") as saved:
        editor.locator("#mediaTrackBackdrop .modal-submit").click()
    assert saved.value.ok
    changed = chapter()
    assert changed["nodes"] == original["nodes"]
    assert changed["backgroundTracks"][1] == continuation
    assert changed["characterTracks"] == original["characterTracks"]
    assert str(changed["backgroundTracks"][0]["assetId"]) == str(scene_id)
    assert changed["backgroundTracks"][0]["startIndex"] == 1
    drag("background", "start", -1)
    drag("background", "end", -1)
    drag("character", "start", 1)
    assert chapter()["characterTracks"][0]["startIndex"] == 1
    drag("character", "start", -1)
    drag("character", "end", -1)
    result = chapter()
    for key, length in [("backgroundTracks", 3), ("characterTracks", 2)]:
        track = result[key][0]
        assert track["startIndex"] == 0 and track["duration"] == length
    assert result["nodes"] == original["nodes"]
    editor.locator('.ts-headcell[data-col="0"] b').click()
    images = remember(editor, "#tsStage .ts-bg img", "#tsStage .ts-char img")
    for col in (1, 2, 3):
        editor.locator(f'.ts-headcell[data-col="{col}"]').click()
        assert [el.evaluate("el=>el.isConnected") for el in images] == [col < 3, col < 2]
    editor.locator('.ts-headcell[data-col="1"] b').click()
    editor.locator('#tsStage .ts-char img').first.click()
    editor.locator('.on-canvas button').last.click()
    assert "阿青" in editor.locator("#studioDialog header").inner_text()
    editor.locator("#studioClose").click()
    editor.locator('[data-overlay=background]').click()
    assert "第 2 幕 至第 3 幕" in editor.locator("#studioDialog").inner_text()
    editor.locator("#studioClose").click()
    editor.locator("#tsMore").click()
    editor.locator('[data-add-kind=report]').click()
    editor.locator('#runIntegrityCheckBtn').click()
    editor.locator('#adaptationReportPanel').wait_for()
    editor.keyboard.press("Escape")
    print("Story graph timeline, contextual image actions, reports, range handles and legacy scenes OK")


def smoke(creator, reader):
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
        result = api.post(creator+"/api/works", multipart={
            "title":"测试之门", "tags":'["女频","奇幻"]', "import_type":"import",
            "novel_file":{"name":"sample.txt","mimeType":"text/plain","buffer":"测试原稿".encode()}})
        assert result.status == 201, result.text()
        assert result.json()["source_path"]
        assert api.get(reader+"/"+result.json()["source_path"]).status == 404
        for base in (creator, reader):
            for path in ("/studio.js", "/reader.js", "/index.html", "/playback.js", "/web/index.html"):
                assert api.get(base+path).status == 404
        assert api.get(creator+"/api/reader/works").status == 404
        key = str(result.json()["id"])
        work = creator+"/api/works/"+key
        public = reader+"/api/reader/works/"+key
        publish = dict(status="published")
        scene = api.post(creator+"/api/scenes", multipart={"scene_file": {
            "name":"test.png", "mimeType":"image/png", "buffer":base64.b64decode(pixel.split(",")[1])}})
        scene_id = scene.json()["id"]
        old = api.post(creator+"/api/scenes", multipart={"scene_file": {
            "name":"old.png", "mimeType":"image/png", "buffer":base64.b64decode(pixel.split(",")[1])}})
        old_id = old.json()["id"]
        for node in story["chapters"][0]["nodes"][:4]:
            node["sceneId"] = old_id
        try:
            assert api.patch(work, data=publish).status == 400
            assert api.get(public).status == 404
            assert api.put(work+"/story", data=dict(story=story)).ok
            browser = pw.chromium.launch(executable_path=which("chromium"))
            editor = browser.new_page()
            editor.set_default_timeout(5000)
            editor.on("dialog", lambda dialog: dialog.accept())
            errors = []
            editor.on("pageerror", lambda error: errors.append(str(error)))
            editor.goto(creator)
            editor.locator("[data-page=人物设定]").click()
            editor.locator(f"[data-character-work='{key}']").click()
            editor.locator("[data-character-card=a]").click()
            editor.locator("#characterBio").fill("守门人阿青")
            with editor.expect_response(work+"/story") as saved:
                editor.locator("#saveCharacterBtn").click()
            assert saved.value.ok
            editor.locator("[data-page=故事编辑器]").click()
            editor.locator(f"[data-story-work='{key}']").click()
            editor.locator('#storyMap [data-block]').first.dblclick()
            editor.locator('#tsStudio.on').wait_for()
            editor.locator('[data-clip="node|b"]').hover()
            editor.locator('[data-node=b]').click()
            editor.locator("#nodeTextInput").fill("想去哪？")
            with editor.expect_response(work+"/story") as saved:
                editor.locator("#saveNodeBtn").click()
            assert saved.value.ok
            for selector in ("[data-addcol]", "[data-addlane]"):
                editor.locator('[data-ts=addnode]').click()
                with editor.expect_response(work+"/story") as saved:
                    editor.locator(selector).click()
                assert saved.value.ok
            timeline = api.get(work+"/story").json()["story"]["chapters"][0]
            assert timeline["timelineColumnCount"] == 6 and timeline["laneCount"] >= 2
            check_ranges(editor, api, work, old_id, scene_id)
            assert api.post(work+"/integrity-check").ok
            editor.locator('[data-ts="close"]').click()
            editor.locator('[data-action=exit]').click()
            editor.locator("[data-work-preview='"+key+"']").click()
            editor.locator("#playerText",has_text="夜深了").wait_for()
            images = remember(editor, "#playerBackgrounds img", "#playerCharacters img")
            editor.locator("#playerControls button").first.click()
            editor.locator("#playerText",has_text="想去哪？").wait_for()
            assert all(el.evaluate("el=>el.isConnected") for el in images)
            editor.locator("#playerControls button").first.click()
            assert editor.locator("#playerCharacters img").count() == 0
            assert images[0].evaluate("el=>el.isConnected")
            editor.locator("#playerChoices").get_by_text("出门").click()
            assert not editor.locator("#playerBackgrounds img").count()
            editor.locator("#playerText",has_text="远行").wait_for()
            editor.evaluate("closeStoryPreview()")
            with editor.expect_response(work) as response:
                editor.locator("tr").filter(has_text="测试之门").first.get_by_text("发布",exact=True).click()
            assert response.value.ok
            initial = api.get(public).json()
            assert initial["chapters"][0]["timelineColumnCount"] == 6
            story = api.get(work+"/story").json()["story"]
            story["chapters"][0]["nodes"][0]["text"]="秘密草稿"
            assert api.put(work+"/story", data=dict(story=story)).ok
            assert "秘密草稿" not in api.get(public).text()
            assert "source_path" not in api.get(public).text()
            assert api.get(reader+"/api/works").status == 404

            for width, choice, ending in [(1280, "出门", "远行"), (375, "留下", "留守")]:
                page = browser.new_page(viewport=dict(width=width, height=800))
                page.set_default_timeout(4000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(reader)
                def click(text):
                    page.get_by_text(text, exact=True).first.click()
                click("女频")
                genres = page.get_by_role("navigation", name="题材分类")
                assert genres.get_by_text("女频").count() == 0
                genre = genres.get_by_role("button", name="奇幻")
                genre.click()
                assert genre.get_attribute("aria-pressed") == "true"
                page.locator("input").fill("测试之门")
                page.locator(".card").first.click()
                page.get_by_text("守门人阿青").wait_for()
                click("加入书架")
                click("开始阅读")
                page.get_by_text("夜深了").wait_for()
                assert page.locator(".bg").evaluate("img=>img.naturalWidth") == 1
                page.locator(".cast img").wait_for()
                assert page.locator(".cast img").count()==1
                images = remember(page, ".bg", ".cast img")
                click("继续 →")
                assert all(el.evaluate("el=>el.isConnected") for el in images)
                click("继续 →")
                page.locator(".cast img").wait_for(state="detached")
                assert images[0].evaluate("el=>el.isConnected")
                click("手动存档")
                click(choice)
                page.get_by_text(ending).wait_for()
                # Editing the opening block must not trim the other block's continuation.
                if choice=="留下":
                    page.locator(".bg:not(.leaving)").wait_for()
                    assert page.locator(".bg:not(.leaving)").evaluate("img=>img.naturalWidth")==1
                else:
                    page.locator(".bg").wait_for(state="detached")
                page.reload()
                click("书架")
                page.locator(".card").first.click()
                click("继续阅读")
                page.get_by_text(ending).wait_for()
                click("← 详情")
                click("读取存档")
                click(choice)
                page.get_by_text(ending).wait_for()
                click("记录")
                page.locator(".card").first.wait_for()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                check_discovery(page)
                print(width, ending, "OK")
            with editor.expect_response(work) as updated:
                editor.locator("[data-publish]").click()
            assert updated.value.ok
            revised = api.get(public).json()
            assert revised["version"] != initial["version"]
            assert revised["chapters"][0]["nodes"][0]["text"] == "秘密草稿"
            with editor.expect_response(work) as removed:
                editor.locator("[data-unpublish]").click()
            assert removed.value.ok and api.get(public).status == 404
            check_layers(browser, api, work, public, publish, reader, scene_id, pixel)
            check_v127(browser, api, work, public, reader, scene_id, pixel)
            check_audio(browser, api, creator, reader, work, public, scene_id)
            assert not errors, errors
            browser.close()
            assert api.patch(work, data=dict(status="draft")).ok
            assert api.get(public).status == 404
        finally:
            assert api.delete(creator+"/api/scenes/"+str(old_id)).ok
            assert api.delete(creator+"/api/scenes/"+str(scene_id)).ok
            assert api.delete(work).ok


def check_discovery(page):
    """Exercise exact tag matching without writing fixture works to the database."""
    books = [
        (1, "历史迷案", ["男频", "悬疑", "冒险"]),
        (2, "渡口", ["男频", "悬疑", "冒险", "历史"]),
        (3, "故城", ["女频", "历史", "重逢"]),
        (4, "旧梦", ["女频", "架空历史"]),
        (5, "古卷", ["历史"]),
        (6, "航线", ["女频", "星际", "反转", "多结局"]),
        (7, "旧时光", ["女频", "恋爱"]),
    ]
    catalog = [dict(id=i, title=t, tags=tags, description="") for i, t, tags in books]
    page.route("**/api/reader/works", lambda route: route.fulfill(json=catalog))
    page.reload()
    channels = page.get_by_role("group", name="频道")
    genres = page.get_by_role("navigation", name="题材分类")
    titles = page.locator(".caption b")

    def choose(group, label):
        group.get_by_role("button", name=label, exact=True).click()

    choose(genres, "历史")
    assert titles.all_text_contents() == ["渡口", "故城", "古卷"]
    assert page.locator(".caption small").first.inner_text().startswith("历史")
    assert genres.get_by_text("重逢").count() == 0
    choose(channels, "男频")
    assert titles.all_text_contents() == ["渡口"]
    choose(channels, "女频")
    assert titles.all_text_contents() == ["故城"]
    page.locator("input").fill("重逢")
    assert titles.all_text_contents() == ["故城"]
    page.locator("input").fill("")
    choose(genres, "古风")
    assert titles.count() == 0
    assert page.locator(".empty h2").inner_text() == "暂无「古风」作品"
    choose(channels, "男频")
    assert genres.locator('[aria-pressed="true"]').inner_text() == "古风"
    assert titles.count() == 0
    choose(genres, "全部题材")
    assert titles.all_text_contents() == ["历史迷案", "渡口"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    assert genres.get_by_role("button").count() == 9
    choose(channels, "全部分类")
    sheet = page.get_by_role("dialog", name="全部分类")
    assert sheet.locator("section").count() == 9  # eight groups plus a legacy tag
    assert sheet.locator("section:nth-child(-n+9) button").count() == 50
    assert sheet.get_by_text("多结局").count() == 0
    assert sheet.get_by_text("反转").count() == 0
    choose(sheet, "星际")
    assert titles.count() == 0
    choose(channels, "女频")
    assert titles.all_text_contents() == ["航线"]
    assert genres.locator('[aria-pressed="true"]').inner_text() == "星际"
    choose(channels, "全部分类")
    choose(sheet, "恋爱")
    assert titles.all_text_contents() == ["旧时光"]
    choose(channels, "全部分类")
    choose(sheet, "言情")
    assert titles.count() == 0
    choose(channels, "全部分类")
    page.keyboard.press("Escape")
    assert sheet.count() == 0


def check_layers(browser, api, work, public, publish, reader, scene_id, pixel):
    alternate = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
    chapter = dict(
        nodes=[dict(id=str(i), type="dialogue", speaker="甲", text=str(i)) for i in range(5)],
        backgroundTracks=[dict(assetId=scene_id, duration=5)],
        characterTracks=[
            dict(assetId="a", duration=5, position="center"),
            dict(assetId="a", startIndex=1, duration=3, position="left", scale=.8, y=5, zIndex=7),
            dict(assetId="b", startIndex=1, duration=3, position="right"),
            dict(assetId="a", startIndex=2, expressionId="smile"),
            dict(assetId="a", startIndex=4, x=42),
        ],
        cgTracks=[dict(assetId=scene_id, startIndex=3)],
        effectTracks=[dict(kind="mist", startIndex=2)],
    )
    story = dict(chapters=[chapter], characters=[
        dict(id="a", name="甲", portrait=pixel, expressions=[
            dict(id="smile", image=alternate), dict(id="unused", image=pixel)]),
        dict(id="b", name="乙", portrait=pixel)])
    assert api.put(work+"/story", data=dict(story=story)).ok
    assert api.patch(work, data=publish).ok
    book = api.get(public).json()
    assert book["characters"][0]["expressions"] == [dict(id="smile", image=alternate)]
    # Use a distinct image to observe the cut independently of the scene upload.
    book["scenes"]["other"] = alternate
    book["chapters"][0]["backgroundTracks"].append(dict(assetId="other", startIndex=3, duration=2))
    for width in (390, 1440):
        page = browser.new_page(viewport=dict(width=width, height=844))
        page.set_default_timeout(5000)
        page.goto(reader, wait_until="networkidle")
        page.evaluate("b=>play(b,0,0)", book)
        page.locator(".sprite").wait_for()
        bg = page.locator(".bg").element_handle()
        actor = page.locator('[data-actor="a"]').element_handle()
        assert actor.evaluate("a=>a.style.left") == "50%"
        advance = page.locator(".advance")
        advance.click()
        page.locator(".listening .sprite").wait_for()
        assert actor.evaluate("a=>[a.style.left,a.style.bottom,a.style.zIndex]") == ["25%", "5%", "7"]
        assert page.locator(".listening").evaluate("a=>a.style.left") == "75%"
        advance.click()
        page.locator('.effects.mist').wait_for(state="attached")
        page.locator('[data-actor=a] .sprite[src^="data:image/gif"]').wait_for()
        assert actor.evaluate("a=>a.isConnected && a.style.left==='25%' && a.style.transform.includes('0.8')")
        assert bg.evaluate("b=>b.isConnected")
        advance.click()
        page.locator(".cg").wait_for()
        page.locator('.bg[src^="data:image/gif"]').wait_for()
        assert not page.locator(".effects.mist").count()
        advance.click()
        page.locator(".cg").wait_for(state="detached")
        page.locator(".listening").wait_for(state="detached")
        assert actor.evaluate("a=>a.isConnected && a.style.left==='42%'")
        page.locator('.sprite[src^="data:image/png"]').wait_for()
        # Delay CG decoding past the next jump. A stale result must not reappear.
        page.evaluate("""async book => {
          const original = Image.prototype.decode;
          let release;
          const gate = new Promise(resolve => { release = resolve; });
          Image.prototype.decode = function () {
            return this.className === 'cg' ? gate : original.call(this);
          };
          try {
            play(book, 0, 3);
            play(book, 0, 4);
            release();
            await gate;
          } finally {
            Image.prototype.decode = original;
          }
        }""", book)
        assert not page.locator(".cg").count()
        page.close()
        print(width, "layers OK")
