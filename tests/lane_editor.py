"""Run python -m tests.lane_editor with Playwright and Chromium."""
from contextlib import ExitStack
from pathlib import Path
from shutil import copy, copytree, which
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from tests.browser import start


def exercise(base, pw):
    api = pw.request.new_context()
    work = api.post(base+'/api/works', multipart=dict(title='车厢', import_type='import',
        novel_file=dict(name='story.txt', mimeType='text/plain', buffer=b'fixture'))).json()
    url = f"{base}/api/works/{work['id']}/story"
    train = dict(id='train', assetId='train', startIndex=0, duration=3, lane=0)
    person = dict(id='person', assetId='person', startIndex=1, duration=2, lane=1)
    nodes = [dict(id='last', type='narration', text='下车', timelineCol=3, lane=0)]
    fixture = dict(id='c', title='车厢', timelineColumnCount=5, nodes=nodes, laneCount=8,
                   sfxTracks=[dict(id='bell', startIndex=4, lane=0)],
                   backgroundTracks=[train], characterTracks=[person])
    assert api.put(url, data=dict(story=dict(chapters=[fixture]))).ok

    def chapter():
        return api.get(url).json()['story']['chapters'][0]

    browser = pw.chromium.launch(executable_path=which('chromium'))
    page = browser.new_page(viewport=dict(width=1500, height=980))
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    loc = page.locator

    def open_editor():
        page.goto(base+'/creator')
        loc('[data-page=故事编辑器]').click()
        loc('[data-story-work]').first.click()
        loc('#storyMap [data-block]').first.dblclick()
        loc('#tsStudio.on').wait_for()

    def saved(action):
        with page.expect_response(lambda r: r.url == url and r.request.method == 'PUT') as response:
            action()
        assert response.value.ok and not errors, errors
        assert not loc('#tsGrid .ts-cell .clip + .clip').count()
        return chapter()

    open_editor()
    assert loc('.ts-lane:not(.head)').count() == 2
    box = loc('[data-clip="background|train"]').first.bounding_box()
    assert box['width'] >= 150 and box['height'] >= 44
    loc('.ts-headcell[data-col="1"] b').click()
    loc('[data-ts=addnode]').click()
    loc('[data-add-kind=text]').click()
    loc('#nodeTextInput').fill('汽笛响了')
    c = saved(loc('#saveNodeBtn').click)
    assert c['nodes'][0]['lane'] == 2 and c['laneCount'] == 3, c
    assert c['backgroundTracks'] == [train] and c['characterTracks'] == [person]
    edge = loc('[data-clip="background|train"] [data-edge=end]')
    edge.hover()
    box = edge.bounding_box()
    step = loc('.ts-headcell').evaluate_all('(a)=>a[1].offsetLeft-a[0].offsetLeft')
    page.mouse.down()
    page.mouse.move(box['x']+box['width']/2+step, box['y']+box['height']/2, steps=5)
    c = saved(page.mouse.up)
    assert c['backgroundTracks'] == [dict(train, duration=4, lane=3)], c
    assert c['nodes'][1]['lane'] == 0 and c['characterTracks'] == [person]
    loc('[data-clip="node|last"]').hover()
    page.mouse.down()
    loc('[data-lane="1"][data-col="1"]').hover()
    c = saved(page.mouse.up)
    assert next(n for n in c['nodes'] if n['id']=='last')['lane'] == 1, c
    assert c['characterTracks'] == [dict(person, lane=2)]
    assert c['backgroundTracks'] == [dict(train, duration=4, lane=4)]
    assert next(n for n in c['nodes'] if n['id']!='last')['lane'] == 3
    assert c['laneCount'] == 5
    open_editor()
    loc('[data-lane="1"][data-col="1"] [data-clip="node|last"]').wait_for()
    assert chapter() == c and not errors
    loc('[data-lane-add="0"]').click()
    loc('[data-add-kind=text]').click()
    loc('[data-lane="0"][data-col="0"]').click()
    loc('#nodeTextInput').fill('站台')
    c = saved(loc('#saveNodeBtn').click)
    assert c['nodes'][0]['lane'] == 0
    loc('[data-lane-add="0"]').click()
    loc('[data-add-kind=text]').click()
    loc('[data-lane="0"][data-col="0"] .clip').click()
    loc('#nodeTextInput').fill('月台')
    c = saved(loc('#saveNodeBtn').click)
    assert {n['text']:n['lane'] for n in c['nodes'] if n['timelineCol']==0} == {'站台':0,'月台':1}
    # Drop the full train over two separate clips, including one at its start.
    loc('[data-clip="background|train"]').first.hover()
    page.mouse.down()
    loc('[data-lane="1"][data-col="0"]').hover()
    c = saved(page.mouse.up)
    assert c['backgroundTracks'] == [dict(train, duration=4, lane=1)]
    assert c['characterTracks'] == [dict(person, lane=3)]
    assert {n['text']:n['lane'] for n in c['nodes']} == {'站台':0,'月台':2,'下车':2,'汽笛响了':4}
    open_editor()
    loc('[data-lane="1"][data-col="0"] [data-clip="background|train"]').wait_for()
    assert chapter() == c and not errors
    # Empty a middle row. The narration below it must move up exactly once.
    loc('[data-clip="character|person"]').first.hover()
    page.mouse.down()
    loc('[data-lane="1"][data-col="4"]').hover()
    c = saved(page.mouse.up)
    assert c['laneCount'] == 4 and c['characterTracks'][0]['lane'] == 1
    assert next(n for n in c['nodes'] if n['text']=='汽笛响了')['lane'] == 3
    open_editor()
    assert loc('.ts-lane:not(.head)').count() == 4 and chapter() == c
    browser.close()
    print('Insert, extend, drag, reload OK')


if __name__ == '__main__':
    with TemporaryDirectory() as tmp, ExitStack() as stack, sync_playwright() as pw:
        root = Path(tmp)
        (root/'backend').mkdir()
        for path in Path('backend').glob('*.py'):
            copy(path, root/'backend')
        copytree('frontend', root/'frontend')
        exercise(start(stack, root, 'main', '/api/health'), pw)
