"""Exercise publication and browser playback with locally generated nonmusical WAV noise."""
from io import BytesIO
from random import Random
import wave


def check_audio(browser, api, creator, reader, work, public, scene_id):
    def upload(seed):
        output = BytesIO()
        with wave.open(output, "wb") as audio:
            audio.setparams((1, 1, 8000, 0, "NONE", ""))
            rng = Random(seed)
            audio.writeframes(bytes(rng.randrange(125, 131) for _ in range(32000)))
        response = api.post(creator + "/api/audio-assets", multipart={
            "audio_file": {"name": "private.wav", "mimeType": "audio/wav", "buffer": output.getvalue()}})
        assert response.ok
        return response.json()["url"]

    first, second = upload(1), upload(2)
    nodes = [dict(id=str(i), type="dialogue", timelineCol=col, speaker="云舒", text=text)
             for i, (col, text) in enumerate([(2, "听，风起了。"), (2, "要走哪条路？"),
                                             (4, "桥上"), (6, "渡口"), (7, "天亮了")])]
    nodes[1].update(type="choice", choices=[dict(text="上桥", targetId="2"), dict(text="乘船", targetId="3")])
    nodes[-1]["type"] = "end"
    ch = dict(title="渡口 · 风声", nodes=nodes, timelineColumnCount=8,
              backgroundTracks=[dict(startIndex=2, duration=6, assetId=scene_id)],
              bgmTracks=[dict(startIndex=2, duration=2, url=first, volume=.6, loop=True, fadeMs=150),
                         dict(startIndex=4, duration=3, url=second, volume=.4, loop=False, fadeMs=200),
                         dict(startIndex=7, action="stop", fadeMs=200)],
              sfxTracks=[dict(startIndex=2, url=second, volume=.3), dict(startIndex=4, url=first, volume=0)])
    story = dict(chapters=[ch], characters=[])

    def publish():
        assert api.put(work+"/story", data=dict(story=story)).ok
        return api.patch(work, data=dict(status="published"))

    assert publish().ok
    result = api.get(public)
    assert "_audio" not in result.text() and "/uploads/" not in result.text()
    book = result.json()
    assert book["chapters"][0]["bgmTracks"][0]["duration"] == 2
    url = reader + book["chapters"][0]["bgmTracks"][0]["url"]
    partial = api.get(url, headers={"Range":"bytes=0-3"})
    assert partial.status == 206 and partial.body() == b"RIFF"
    assert api.get(reader + first).status == 404
    assert api.get(url.replace("/audio/", "/audio/x")).status == 404
    for invalid in ("https://example.invalid/a.wav", "/uploads/audio/../novels/x.wav",
                    "/uploads/audio/" + "0"*32 + ".wav"):
        ch["bgmTracks"][0]["url"] = invalid
        assert publish().status == 400 and api.get(public).json() == book
    ch["bgmTracks"][0]["url"] = first

    for width in (390, 1440):
        page = browser.new_page(viewport={"width":width,"height":844}, has_touch=width==390)
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(reader)
        if width == 390:
            page.evaluate("""() => {
                const play = HTMLMediaElement.prototype.play;
                HTMLMediaElement.prototype.play = function() {
                    HTMLMediaElement.prototype.play = play;
                    return Promise.reject(new DOMException('test','NotAllowedError'));
                };
            }""")
        def click(label):
            page.get_by_text(label, exact=True).first.click()
        page.locator(".card").first.click()
        click("开始阅读")
        if width == 390:
            page.locator(".audio-status", has_text="启用播放").wait_for()
            page.locator(".sound").click()
        page.evaluate("window.sound = document.querySelector('.stage').sound")
        page.wait_for_function("sound.music.el.currentTime > .22 && sound.music.el.volume === .6")
        page.evaluate("window.firstVoice = sound.music")
        assert page.evaluate("firstVoice.el.loop && sound.active.size === 2")
        click("声音设置")
        page.locator(".mixer input").first.fill("50")
        assert page.evaluate("firstVoice.el.volume === .3")
        click("全部静音")
        assert page.evaluate("[...sound.active].every(v=>v.el.muted)")
        click("恢复声音")
        click("声音设置")
        click("继续 →")
        assert page.evaluate("sound.music === firstVoice && sound.active.size === 2")
        click("手动存档")
        click("上桥")
        page.wait_for_function("sound.music.track === 1 && sound.music.el.volume === .2 && firstVoice.el.paused")
        assert page.evaluate("!sound.music.el.loop && [...sound.active].some(v=>v.el.volume === 0)")
        page.evaluate("window.secondVoice = sound.music")
        click("继续 →")
        assert page.evaluate("sound.music === secondVoice && sound.music.track === 1 && !firstVoice.el.paused")
        click("← 详情")
        assert page.evaluate("!sound.active.size")
        click("读取存档")
        page.evaluate("window.sound = document.querySelector('.stage').sound")
        page.wait_for_function("sound.music.el.currentTime > .2 && !sound.music.el.paused")
        assert page.evaluate("sound.active.size === 1 && sound.music.track === 0")
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
        assert page.evaluate("sound.active.size === 0")
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true}))")
        page.wait_for_function("sound.music && !sound.music.el.paused")
        page.evaluate("""() => {
            Object.defineProperty(document,'hidden',{configurable:true,value:true});
            document.dispatchEvent(new Event('visibilitychange'));
        }""")
        assert page.evaluate("sound.active.size === 0")
        page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_function("sound.music && !sound.music.el.paused")
        click("乘船")
        page.wait_for_function("!sound.music && !sound.active.size")
        page.reload()
        page.locator(".card").first.click()
        click("继续阅读")
        page.evaluate("window.sound = document.querySelector('.stage').sound")
        page.wait_for_function("!sound.music && !sound.active.size")
        click("继续 →")
        page.wait_for_function("!sound.music && !sound.active.size")
        page.route("**/audio/*", lambda route: route.fulfill(body=b"broken", content_type="audio/wav"))
        click("重读本章")
        page.locator(".audio-status", has_text="无法播放").wait_for()
        click("继续 →")
        page.get_by_text("乘船", exact=True).wait_for()
        assert not errors, errors
        page.close()
        print(width, "audio OK")
    assert publish().ok and api.get(url).status == 404
    new_url = reader + api.get(public).json()["chapters"][0]["bgmTracks"][0]["url"]
    assert api.get(new_url).status == 200
    assert api.patch(work,data=dict(status="draft")).ok and api.get(new_url).status == 404
