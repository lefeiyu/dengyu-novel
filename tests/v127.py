"""Isolated v12.7 fixture, exercised through the real draft and publication endpoints."""


def story(scene_id, portrait):
    slots = ["left", "midleft", "center", "midright", "right"]
    return dict(
        characters=[dict(id=str(i), name=name, portrait=portrait)
                    for i, name in enumerate(["云舒", "沈舟", "阿青", "星河", "阿月"])],
        chapters=[dict(
            id="river", title="第一章 · 灯火渡", timelineColumnCount=10,
            backgroundTracks=[dict(assetId=scene_id, startIndex=2, duration=2, lane=6)],
            characterTracks=[dict(assetId=str(i), slot=slot, startIndex=2, duration=2, lane=4)
                             for i, slot in enumerate(slots)],
            nodes=[
                dict(id="hidden", type="ending", timelineCol=8, text="秘密草稿"),
                dict(id="intro", type="dialogue", speaker="云舒", timelineCol=2, lane=3,
                     text="渡口的灯亮了。你带着那封信吗？", source_quote="原文不可见"),
                dict(id="letter", type="choice", timelineCol=2, lane=0, text="你决定……",
                     choices=[dict(text="收下密信", targetId="gate", effects=dict(setFlags=["letter"])),
                              dict(text="空手赴约", targetId="gate")]),
                dict(id="gate", type="choice", timelineCol=5, sceneId=scene_id,
                     text="船夫伸出手，等你出示信物。",
                     conditions=dict(forbiddenFlags=["visited"]), effects=dict(setFlags=["visited"]),
                     choices=[dict(text="出示密信", targetId="skip", conditions=dict(requiresFlags=["letter"]),
                                   effects=dict(clearFlags=["letter"], setFlags=["pass"])),
                              dict(text="折返", targetId="shore", conditions=dict(forbiddenFlags=["visited"]))]),
                dict(id="shore", type="end", timelineCol=6, text="留在岸边"),
                dict(id="skip", type="end", timelineCol=7, text="不可达内容",
                     conditions=dict(requiresFlags=["letter"])),
                dict(id="boat", type="ending", timelineCol=7, text="渡过长河",
                     conditions=dict(requiresFlags=["pass"])),
            ])])


def check_v127(browser, api, work, public, reader, scene_id, pixel):
    data = story(scene_id, pixel)
    data["chapters"].append(dict(
        title="第二章", timelineColumnCount=5,
        characterTracks=[dict(assetId=str(i), slot="left") for i in range(2)],
        nodes=[
            dict(id="start", type="narration", text="再见渡口", timelineCol=0),
            dict(id="loop", type="choice", timelineCol=1, choices=[
                dict(text="取钥匙", targetId="loop", conditions=dict(forbiddenFlags=["key"]),
                     effects=dict(setFlags=["key"])),
                dict(text="开门", targetId="tail", conditions=dict(requiresFlags=["key"]))]),
            dict(id="tail", type="end", text="未解锁", timelineCol=4,
                 conditions=dict(requiresFlags=["visited"])),
        ]))

    def publish():
        assert api.put(work + "/story", data=dict(story=data)).ok
        return api.patch(work, data=dict(status="published"))

    assert publish().ok
    response = api.get(public)
    book = response.json()
    chapter = book["chapters"][0]
    assert chapter["timelineColumnCount"] == 10 and chapter["backgroundTracks"][0]["lane"] == 6
    assert [n.get("id") for n in chapter["nodes"]] == ["intro", "letter", "gate", "shore", "skip", "boat", None]
    for secret in ("原文不可见", "秘密草稿", "不可达内容", "折返"):
        assert secret not in response.text()
    for key in ("bgmTracks", "sfxTracks"):
        data["chapters"][0][key] = [dict(startIndex=2, url="/uploads/audio/private.mp3")]
        assert publish().status == 400
        assert api.get(public).json() == book
        del data["chapters"][0][key]
    for width in (390, 1440):
        page = browser.new_page(viewport=dict(width=width, height=844), has_touch=width == 390)
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(reader)
        def click(text):
            page.get_by_text(text, exact=True).first.click()
        def open_book():
            page.locator(".card").first.click()
        open_book()
        click("开始阅读")
        page.locator(".bg").wait_for()
        bg = page.locator(".bg").element_handle()
        assert page.locator(".actor").evaluate_all("a=>a.map(x=>x.style.left)") == [
            "20%", "34%", "50%", "66%", "80%"]
        click("继续 →")
        assert bg.evaluate("b=>b.isConnected && !b.classList.contains('leaving')")
        click("收下密信")
        page.locator(".actor").first.wait_for(state="detached")
        assert bg.evaluate("b=>b.isConnected")
        assert page.locator(".choices button").all_text_contents() == ["出示密信"]
        click("手动存档")
        page.reload()
        open_book()
        click("继续阅读")
        click("出示密信")
        page.get_by_text("渡过长河").wait_for()
        flags = page.evaluate("id=>state(id).flags", book["id"])
        assert set(flags) == {"pass", "visited"}
        click("重读本章")
        click("继续 →")
        click("空手赴约")
        assert page.locator(".choices").count() == 0
        click("继续 →")
        page.get_by_text("留在岸边").wait_for()
        click("← 详情")
        click("读取存档")
        click("出示密信")
        page.get_by_text("渡过长河").wait_for()
        click("下一章")
        assert page.locator(".actor:not(.leaving)").evaluate_all("a=>a.map(x=>x.style.left)") == ["20%", "80%"]
        click("继续 →")
        click("取钥匙")
        click("开门")
        page.get_by_text("本章结束").wait_for()
        page.reload()
        open_book()
        click("继续阅读")
        page.get_by_text("本章结束").wait_for()
        assert not errors, errors
        page.close()
        print(width, "v12.7 OK")
