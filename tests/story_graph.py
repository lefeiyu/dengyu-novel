"""Graph -> block timelines -> preview -> published traversal on disposable storage."""
from contextlib import ExitStack
from pathlib import Path
from shutil import copy, copytree, which
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from tests.browser import start


def exercise(base, pw):
    api = pw.request.new_context()
    work = api.post(base+'/api/works', multipart=dict(title='港口', import_type='import',
        novel_file=dict(name='story.txt', mimeType='text/plain', buffer=b'fixture'))).json()
    key = str(work['id'])
    url = base+'/api/works/'+key
    browser = pw.chromium.launch(executable_path=which('chromium'))
    page = browser.new_page(viewport=dict(width=1700, height=930))
    page.set_default_timeout(5500)
    errors = []
    page.on('pageerror', lambda e: (errors.append(str(e)),print(e)))
    page.on('dialog', lambda d:d.accept())
    loc = page.locator

    def saved(action):
        with page.expect_response(lambda r:r.url==url+'/story' and r.request.method=='PUT') as res:
            action()
        assert res.value.ok, res.value.text()
        assert not errors, errors

    def chapter():
        return api.get(url+'/story').json()['story']['chapters'][0]

    def open_map():
        page.goto(base+'/creator')
        loc('[data-page=故事编辑器]').click()
        loc('[data-story-work]').first.click()
        loc('#storyMap').wait_for()
        assert not loc('#tsStudio.on,#storyPage').count()

    def button(action):
        return loc(f'#storyMap [data-action="{action}"]')

    def change(el,text):
        el.fill(text)
        saved(lambda:el.press('Tab'))

    def card(i):
        return loc('#mapCards article').nth(i)

    def enter(i):
        card(i).dblclick()
        loc('#tsStudio.on').wait_for()

    def back():
        loc('[data-ts=close]').click()
        loc('#storyMap').wait_for()

    open_map()
    names=['开场','岔路','北岸','南岸','灯塔']
    ids=[]
    for i,name in enumerate(names):
        if i:
            saved(button('add').click)
        change(loc('#blockName'),name)
        ids.append(card(i).get_attribute('data-block'))
        enter(i)
        assert name in loc('#tsTitleMeta').inner_text()
        assert loc('#tsGrid .clip').count()==0
        loc('[data-ts=addnode]').click()
        loc('[data-add-kind=text]').click()
        loc('#nodeTextInput').fill(name+'正文')
        saved(loc('#saveNodeBtn').click)
        back()
    saved(button('end').click)
    saved(button('layout').click)
    zoom=loc('#mapZoom').inner_text()
    button('plus').click()
    assert loc('#mapZoom').inner_text()!=zoom
    button('home').click()
    card(2).click()
    saved(button('start').click)
    assert chapter()['nodes'][0]['text']=='北岸正文'
    saved(button('undo').click)
    # Connect by port and by target picker.
    card(0).locator('button').click()
    saved(card(1).click)
    for i,j in [(1,2),(2,4),(3,4)]:
        card(i).click()
        saved(lambda:loc('#blockNext').select_option(ids[j]))
    card(1).click()
    saved(button('branch').click)
    saved(lambda:loc('[data-key=targetId]').last.select_option(ids[3]))
    for i,title in enumerate(['去北岸','去南岸']):
        change(loc('[data-key=text]').nth(i),title)
    loc('fieldset details summary').first.click()
    change(loc('[data-key="conditions.forbiddenFlags"]').first,'closed')
    change(loc('[data-key="effects.setFlags"]').first,'visited')
    saved(button('layout').click)
    initial=chapter()
    nodes=initial['nodes']
    assert nodes[2]['nextId']==nodes[3]['nextId']==nodes[4]['id']
    assert nodes[1]['choices'][0]['effects']['setFlags']==['visited']
    assert nodes[1]['choices'][0]['conditions']['forbiddenFlags']==['closed']
    assert nodes[4]['type']=='end'
    box=card(2).bounding_box()
    page.mouse.move(box['x']+30,box['y']+30)
    page.mouse.down()
    page.mouse.move(box['x']+70,box['y']+100,steps=6)
    saved(page.mouse.up)
    assert chapter()['nodes']==nodes
    saved(button('undo').click)
    assert chapter()['storyGraph']==initial['storyGraph']
    saved(button('redo').click)
    saved(button('disconnect').click)
    assert not chapter()['nodes'][2].get('nextId')
    saved(lambda:loc('#blockNext').select_option(ids[4]))
    saved(button('copy').click)
    assert len(chapter()['nodes'])==6
    saved(button('delete').click)
    assert chapter()['nodes']==nodes
    enter(2)
    loc('.clip.node').hover()
    loc('button[data-node]').first.click()
    loc('#nodeTextInput').fill('北风吹')
    saved(loc('#saveNodeBtn').click)
    back()
    open_map()
    enter(2)
    assert '北风吹' in loc('.ts-dialogue').inner_text()
    back()
    for direction,text in [('去北岸','北风吹'),('去南岸','南岸正文')]:
        button('preview').click()
        loc('#playerText',has_text='开场正文').wait_for()
        loc('#playerControls button').first.click()
        loc('#playerChoices').get_by_text(direction).click()
        loc('#playerText',has_text=text).wait_for()
        loc('#playerControls button').first.click()
        loc('#playerText',has_text='灯塔正文').wait_for()
        page.evaluate('closeStoryPreview()')
    result=api.patch(url,data=dict(status='published'))
    assert result.ok,result.text()
    for direction,text in [('去北岸','北风吹'),('去南岸','南岸正文')]:
        reader=browser.new_page(viewport=dict(width=390,height=844))
        reader.set_default_timeout(6000)
        reader.goto(base+'/book/'+key)
        reader.get_by_text('开始阅读',exact=True).click()
        reader.get_by_text('继续 →',exact=True).click()
        reader.get_by_text(direction,exact=True).click()
        reader.get_by_text(text,exact=True).wait_for()
        reader.get_by_text('继续 →',exact=True).click()
        reader.get_by_text('灯塔正文',exact=True).wait_for()
    assert not errors, errors
    browser.close()
    print('Graph CRUD, fork, condition, merge, undo, reload, both preview and reader paths OK')


if __name__=='__main__':
    with TemporaryDirectory() as tmp, ExitStack() as stack, sync_playwright() as pw:
        root=Path(tmp)
        (root/'backend').mkdir()
        for path in Path('backend').glob('*.py'):
            copy(path,root/'backend')
        copytree('frontend',root/'frontend')
        exercise(start(stack,root,'main','/api/health'),pw)
