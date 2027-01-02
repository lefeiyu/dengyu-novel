"""Real Chromium regression test for the art prompt/variation review modal."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "frontend/creator/index.html").read_text(encoding="utf-8")
styles = "\n".join(f"<style>{s}</style>" for s in __import__("re").findall(r"<style[^>]*>(.*?)</style>", html, flags=__import__("re").S))
m_start = html.index('<div class="modal-backdrop" id="artReviewBackdrop"')
m_end = html.index('<div class="modal-backdrop" id="sceneModalBackdrop"', m_start)
modal_html = html[m_start:m_end]
js_start = html.index("const artReviewSubmitted=new Set();")
js_end = html.index("function highlightAiTemplate()", js_start)
modal_js = html[js_start:js_end]

items = []
for i in range(6):
    items.append({
        "id": f"char:c{i}", "kind": "character", "category": "角色半身母版·T1", "name": f"角色{i + 1}",
        "template_id": "T1", "prompt": f"原始主提示词 {i}", "prompt_cn": f"原始中文骨架 {i}",
        "negative": "watermark", "prompt_lang": "zh", "width": 1664, "height": 2496,
        "source_quote": "原文引句", "facts": {"canon_zh": "黑发少女", "canon_en": "black hair"},
        "spec": {"eyes": "almond eyes"},
        "sections": [{"code": "canon", "label": "C1 核心外貌与身份", "hint": "脸型发型", "zh": "黑发少女", "en": "black hair girl"}],
        "taxonomy": [{"code": "C1", "title": "一、核心人物特征类", "purpose": "主体定义", "items": [{
            "label": "五官细节", "leaves": [
                {"field": "眼型", "key": "eyes", "en": "almond eyes", "cn": "杏眼", "options": {"phoenix eyes": "丹凤眼", "almond eyes": "杏眼"}, "allowed": True},
                {"field": "镜头", "key": "shot", "en": "close-up", "cn": "特写", "options": {}, "allowed": False},
            ],
        }]}],
    })

harness = f"""<!doctype html><html><head><meta charset="utf-8">{styles}</head><body>
{modal_html}
<div id="aiProgressMessage"></div><div id="aiProgressSteps"></div><div id="artReviewReopen"></div>
<script>
let activeAIJob = 'j1', aiPollTimer = null;
window.__toasts = []; window.__apiCalls = []; window.__jobPolls = 0;
function toast(m){{ window.__toasts.push(String(m)); }}
function renderAIProgress(j){{}}
async function generateCoverNow(){{}}
const __items = {json.dumps(items, ensure_ascii=False)};
async function apiFetch(url, opt = {{}}){{
  const body = opt.body ? JSON.parse(opt.body) : null;
  window.__apiCalls.push({{url, body}});
  if (url === '/api/ai/art-prompt-preview') return {{prompt: '浏览器重算后的主提示词-丹凤眼与红衣', prompt_zh: '中文重算提示词', spec: body.spec || {{}}}};
  if (url.endsWith('/art-decision')) return {{ok: true, action: body.action, expression_requests: (body.expression_requests || []).length}};
  window.__jobPolls += 1;
  return {{id: 'j1', stage: 'art_review', status: 'running', progress: 68, art_pending: __items, result: {{candidate_characters: ['林晚', '阿青']}}}};
}}
{modal_js}
</script></body></html>"""

import os
with sync_playwright() as p:
    pw_home = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "ms-playwright"
    candidates = sorted(pw_home.glob("chromium-*/chrome-win/chrome.exe"), reverse=True) + sorted(pw_home.glob("chromium-*/chrome-linux/chrome"), reverse=True)
    browser = p.chromium.launch(executable_path=str(candidates[0]) if candidates else None)
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content(harness, wait_until="load")
    page.evaluate("(items) => openArtReviewModal({mode:'job', jobId:'j1', items, candidateCharacters:['林晚','阿青']})", items)

    assert page.locator('#artReviewBackdrop').evaluate("el => el.classList.contains('show')")
    first_prompt = page.locator('#artReviewList textarea[data-field="prompt"]').first
    assert first_prompt.get_attribute('readonly') is None
    assert page.locator('input[data-leaf-key="eyes"]').first.is_enabled()
    assert page.locator('.art-leaf input[disabled]').first.is_disabled()

    # 滚轮真实向下滚动，再手改下方卡片的主提示词，并真实运行多轮轮询
    list_box = page.locator('#artReviewList').bounding_box()
    page.mouse.move(list_box['x'] + 200, list_box['y'] + list_box['height'] / 2)
    page.mouse.wheel(0, 700)
    page.wait_for_timeout(150)
    scroll_after_wheel = page.locator('#artReviewList').evaluate("el => el.scrollTop")
    assert scroll_after_wheel > 100, f"wheel scroll did not move: {scroll_after_wheel}"

    # 选择第 3 张卡片改提示词
    page.evaluate("jumpArtCard(2)")
    page.wait_for_timeout(350)
    card2_prompt = page.locator('.art-review-card[data-idx="2"] textarea[data-field="prompt"]')
    card2_prompt.fill('我在第3张卡里手写的提示词，绝不能被轮询冲掉')
    page.wait_for_timeout(120)
    scroll_before = page.locator('#artReviewList').evaluate("el => el.scrollTop")
    assert scroll_before > 0

    page.evaluate('pollAIJob()')
    page.wait_for_timeout(2000)  # 超过 1.8s 轮询间隔
    page.evaluate('pollAIJob()')
    page.wait_for_timeout(300)

    assert page.evaluate("__jobPolls") >= 2, "poll requests did run"
    scroll_after = page.locator('#artReviewList').evaluate("el => el.scrollTop")
    assert abs(scroll_after - scroll_before) <= 2, (scroll_before, scroll_after)
    assert card2_prompt.input_value() == '我在第3张卡里手写的提示词，绝不能被轮询冲掉'

    # 第 1 张卡修改分类槽位触发自动重算
    page.evaluate("jumpArtCard(0)")
    page.wait_for_timeout(350)
    sec_input = page.locator('#artCard_0 textarea[data-sec-code="canon"][data-sec-lang="zh"]')
    sec_input.fill('黑发丹凤眼少女')
    sec_input.blur()
    page.wait_for_timeout(500)
    assert page.locator('#artCard_0 textarea[data-field="prompt"]').input_value() == '浏览器重算后的主提示词-丹凤眼与红衣'

    # 人物变体配置：选 3 张 -> 填 2 个故意漏一个放置场景 -> 本地拦截 -> 补齐 -> 提交
    page.locator('#artVarDetails').evaluate('el => el.open = true')
    page.locator('#exprCharInput').fill('林晚')
    page.locator('#exprCountSelect').select_option('3')
    page.locator('[data-vaction="apply-count"]').click()
    assert page.locator('.art-var-row').count() == 3
    assert '3 张变体' in page.locator('#artVarCountBadge').text_content()

    # 提交 edited（其中第2行 placement 清空触发本地拦截）
    page.locator('.art-var-row').nth(1).locator('textarea[data-var-field="placement_hint"]').fill('')
    page.locator('#artReviewSubmit').click()
    page.wait_for_timeout(250)
    assert page.locator('#artReviewBackdrop').evaluate("el => el.classList.contains('show')"), "invalid variation should keep modal open"

    page.locator('.art-var-row').nth(1).locator('textarea[data-var-field="placement_hint"]').fill('林晚在深夜独自难过流泪的场景')
    page.locator('#artReviewSubmit').click()
    page.wait_for_timeout(400)
    assert not page.locator('#artReviewBackdrop').evaluate("el => el.classList.contains('show')"), "valid submit closes modal"

    decision_posts = page.evaluate("__apiCalls.filter(c => c.url.endsWith('/art-decision'))")
    assert len(decision_posts) == 1
    d = decision_posts[0]['body']
    assert d['action'] == 'edited' and len(d['expression_requests']) == 3
    item2 = next(x for x in d['items'] if x['id'] == 'char:c2')
    assert item2['prompt'] == '我在第3张卡里手写的提示词，绝不能被轮询冲掉'
    item0 = next(x for x in d['items'] if x['id'] == 'char:c0')
    assert item0['prompt'] == '浏览器重算后的主提示词-丹凤眼与红衣'
    assert not errors, errors
    browser.close()

print("Real Chromium modal scroll/edit/variation test OK")