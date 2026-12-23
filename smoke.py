"""Browser regression. Set REVIEWED_BOOK for an author-approved v2 project."""

import json
import os
from shutil import which

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=which("chromium"), args=["--no-sandbox"])
    page = b.new_page()
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("BASE_URL", "http://127.0.0.1:8765"))
    page.wait_for_selector("#pages button")

    def click(label):
        page.get_by_role("button", name=label, exact=True).first.click()

    def choose(i):
        page.select_option("#node", str(i))

    def follow():
        for _ in range(200):
            if page.locator("#choices button").count() != 1:
                break
            page.locator("#choices button").first.evaluate("x=>x.click()")

    path = os.getenv("REVIEWED_BOOK")
    if path:
        with open(path, encoding="utf8") as f:
            book = json.load(f)
        page.set_input_files("#project", path)
        page.wait_for_selector("#node")
        click("设定")
        assert len(page.get_by_label("姓名", exact=True).all()) == len(
            book["canon"]["characters"]
        )
        page.get_by_label("固定外貌").first.fill("黑色外套")
        click("应用设定到现有剧本")
        page.wait_for_function("!document.querySelector('#view').inert")
        click("剧本")
        click("从头阅读")
        follow()
        assert page.locator("#choices button").count() == 2
        click("存档")
        page.locator("#choices button").last.click()
        follow()
        assert page.locator("#choices button").count() == 2
        page.locator("#choices button").last.click()
        follow()
        assert "AI 新增" in page.inner_text("#progress")
        print("alternate:", page.inner_text("#text"))
        click("读档")
        page.locator("#choices button").first.click()
        follow()
        page.locator("#choices button").first.click()
        follow()
        assert page.inner_text("#text") == book["source"][-1]
        print("original:", page.inner_text("#text"))
        choose(2)
        page.locator("#lineText").fill("改写测试")
        page.get_by_label("说话人").select_option(index=2)
        page.get_by_label("表情", exact=True).select_option("焦急")
        click("应用并试玩")
        page.wait_for_selector('#text:has-text("改写测试")')
        assert "焦急" in page.inner_text("#progress")
        click("＋ 新剧情")
        page.get_by_label("连接到").last.select_option(str(len(book["nodes"])))
        click("应用并试玩")
        page.wait_for_function("!document.querySelector('#view').inert")
        assert page.locator("#choices button").count() == 2, page.inner_text("#status")
        click("素材")
        png = page.locator("#stage").screenshot()
        page.locator("#view input[type=file]").first.set_input_files(
            dict(name="test.png", mimeType="image/png", buffer=png)
        )
        page.wait_for_selector("#view img")
        with page.expect_download() as f:
            click("导出 JSON")
        page.set_input_files("#project", f.value.path())
        page.wait_for_selector("#node")
    else:
        click("原文")
        click("载入旧版程序测试样例")
        page.wait_for_selector(".choice-btn")
        follow()
        click("存档")
        click("循原著前行")
        follow()
        assert "靠了岸" in page.inner_text("#text")
        click("读档")
        click("留下另一封信")
        follow()
        assert "换我" in page.inner_text("#text")
    assert not errors, errors
    print("browser OK")
    b.close()
