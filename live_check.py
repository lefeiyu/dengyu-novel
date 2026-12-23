"""Run the real interactive workflow from a TXT and an author's approved analysis.

The input files stay outside git. Use a separate output directory for every run.
"""

import argparse
import json
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("approved", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    approved = json.loads(args.approved.read_text(encoding="utf8"))
    lines = args.source.read_text(encoding="utf-8-sig").splitlines()
    if lines != approved["source"] or approved["nodes"]:
        raise ValueError("需要同一份原文、只含设定的已审核项目")
    if args.output.resolve().is_relative_to(Path(__file__).parent.resolve()):
        raise ValueError("测试数据请保存在仓库目录外")
    args.output.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=which("chromium"))
        page = browser.new_page()
        page.goto(args.url)
        page.wait_for_selector("#pages button")

        def click(text):
            page.get_by_role("button", name=text, exact=True).first.click()

        def wait():
            page.wait_for_function(
                "!document.querySelector('#view').inert", timeout=1200000
            )
            print(page.inner_text("#status"), flush=True)

        def export(name):
            with page.expect_download() as download:
                click("导出 JSON")
            path = args.output / (name + ".json")
            download.value.save_as(path)
            return json.loads(path.read_text(encoding="utf8"))

        click("原文")
        page.set_input_files("#txt", args.source)
        page.wait_for_function(
            "s=>document.querySelector('textarea').value===s",
            arg=args.source.read_text(encoding="utf-8-sig"),
        )
        if page.get_by_role("button", name="分析小说").is_disabled():
            raise RuntimeError("请先配置真实语言模型")
        click("分析小说")
        wait()
        analysis = export("analysis")
        assert analysis["source"] == lines and not analysis["nodes"]
        print("提取人物", [item["name"] for item in analysis["canon"]["characters"]])
        print("主要地点", [item["name"] for item in analysis["canon"]["locations"]])
        old_form = page.locator("#view input").first.element_handle()
        page.set_input_files("#project", args.approved)
        old_form.wait_for_element_state("hidden")
        click("确认设定并改编")
        wait()
        script = export("dialogue")
        assert script["nodes"]
        assert "".join(n["text"] for n in script["nodes"]) == "".join(
            s for s in lines if s.strip()
        )
        click("AI 设计分支")
        wait()
        if "模型复核" not in page.inner_text("#status"):
            raise RuntimeError("未完成模型复核")
        final = export("script")
        assert any(n["invented"] for n in final["nodes"])
        assert sum(not n["choices"] for n in final["nodes"]) >= 2
        print("结构检查完成。请另行逐句检查输出和剧情逻辑。")
        browser.close()


if __name__ == "__main__":
    run()
