"""Run with python -m tests.scene_editor (Chromium and ffmpeg required)."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from shutil import copy, copytree, which
from playwright.sync_api import sync_playwright
from tests.browser import start


def exercise(root, base, pw):
    api = pw.request.new_context()
    created = api.post(base+'/api/works', multipart=dict(title='风铃', import_type='import',
        novel_file=dict(name='story.txt', mimeType='text/plain', buffer=b'fixture')))
    key = str(created.json()['id'])
    work = base+'/api/works/'+key
    public = base+'/api/reader/works/'+key
    nodes = [dict(id='intro', type='narration', text='风铃响了。'),
             dict(id='cross', type='choice', text='接下来？', choices=[
                 dict(text='向北', targetId='north'), dict(text='向南', targetId='south')]),
             dict(id='south', type='end', text='抵达南岸'),
             dict(id='north', type='end', text='抵达北岸')]
    chapters=[dict(id='c',title='渡口',nodes=nodes),
              dict(id='next',title='对岸',nodes=[dict(id='shore',type='end',text='抵达')])]
    assert api.put(work+'/story',data=dict(story=dict(chapters=chapters))).ok

    def chapter():
        return api.get(work+'/story').json()['story']['chapters'][0]

    for name in ('人物.png','佩剑.png'):
        run(['ffmpeg','-v','error','-f','lavfi','-i',
             'color=orange@0.65:size=128x96,format=rgba' if name=='人物.png' else
             'color=cyan@0.75:size=24x96,format=rgba','-threads','1','-frames:v','1',str(root/name)],check=True)
    browser=pw.chromium.launch(executable_path=which("chromium"))
    page=browser.new_page(viewport=dict(width=1500,height=980))
    page.set_default_timeout(6500)
    page.on('dialog',lambda d:d.accept())
    errors=[]
    page.on('pageerror',lambda e: (errors.append(str(e)), print(e)))
    loc=page.locator

    def open_editor():
        page.goto(base+'/creator')
        loc('[data-page=故事编辑器]').click()
        loc('[data-story-work]').first.click()
        loc('#storyMap [data-block]').first.dblclick()
        loc('#tsStudio.on').wait_for()
        assert not loc('#storyPage,#openLibrary,#tsToggleBtn').count()

    def saved(action):
        with page.expect_response(lambda r:r.url==work+'/story' and r.request.method=='PUT') as res:
            action()
        assert res.value.ok, res.value.text()

    def field(key,value):
        el=loc(f'[data-field="{key}"]')
        el.fill(str(value))
        saved(lambda:el.press('Enter'))

    def action(title):
        saved(loc('#nodeFields').get_by_role('button',name=title,exact=True).click)

    def select(selector,value):
        saved(lambda:loc(selector).select_option(value))

    def layout(root='#tsStage'):
        return loc(root+' .image-layer').evaluate_all("""els=>els.map(({style:s})=>
            [parseFloat(s.left),parseFloat(s.top),...Array.from(new DOMMatrix(s.transform.split('matrix')[1] ?
            'matrix'+s.transform.split('matrix')[1] : undefined).toFloat64Array())])""")

    def compare(a,b):
        assert len(a)==len(b)==2 and all(abs(x-y)<.001 for p,q in zip(a,b)
            for x,y in zip(p,q)), (a,b)

    open_editor()
    for name in ('人物.png','佩剑.png'):
        loc('[data-ts=addnode]').click()
        loc('[data-add-kind=image]').click()
        loc('#importAsset').set_input_files(root/name)
        saved(loc('#assetGrid article').filter(has_text=name).locator('button').click)
    field('x',70)
    loc('[data-clip^="image|"]').nth(1).click()
    loc('#nodeSettings summary').first.click()
    hero=loc('#snParent option').filter(has_text='人物.png').get_attribute('value')
    sword=loc('#snObject').input_value()
    assert hero!=sword
    select('#snParent',hero)
    assert layout()[1][:2]==[70,50]
    loc('#snObject').select_option(hero)
    assert not loc('#snParent option').filter(has_text='佩剑.png').count()
    # A real canvas drag must update the child during the gesture.
    actor=loc('#tsStage .image-layer').first.bounding_box()
    x,y=actor['x']+actor['width']*.25,actor['y']+actor['height']/2
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+24,y,steps=4)
    moved=layout()
    assert moved[0][0]>50 and abs(moved[1][0]-moved[0][0]-20)<.01, moved
    saved(page.mouse.up)
    field('x',55)
    assert layout()[1][:2]==[75,50], layout()
    field('angle',90)
    assert layout()[1][:2]==[55,70], layout()
    original=float(loc('[data-field=width]').input_value())
    field('width',original*1.5)
    assert abs(layout()[1][1]-80)<.01,layout()
    hero_pos=layout()[0]
    loc('#snObject').select_option(sword)
    field('x',65)
    assert layout()[0]==hero_pos
    bound=layout()
    action('解除绑定')
    compare(bound,layout())
    loc('#nodeFields details summary').click()
    loc('#nodeFields label').filter(has_text='人物.png').locator('input').check()
    action('创建组合')
    compare(bound,layout())
    assert loc('#nodeFields').get_by_role('button',name='人物.png').count()
    action('隐藏对象')
    assert not loc('#tsStage .image-layer').count()
    action('显示对象')
    action('解除组合')
    compare(bound,layout())
    loc('#snObject').select_option(sword)
    select('#snParent',hero)
    select('#snScope','Scene')
    invalid=api.get(work+'/story').json()['story']
    for item in invalid['sceneNodes']:
        if item['nodeId']==hero:
            item['parentId']=sword
    assert api.put(work+'/story',data=dict(story=invalid)).status==400
    before=chapter()
    open_editor()
    assert chapter()==before
    compare(bound,layout())
    loc('#nodeSettings summary').first.click()
    loc('#snObject').select_option(sword)
    assert loc('#snParent').input_value()==hero and loc('#snScope').input_value()=='Scene'
    page.set_viewport_size(dict(width=390,height=844))
    loc('#snObject').select_option(hero)
    select('#snScope','Global')
    assert loc('#snScope').input_value()=='Global'
    page.set_viewport_size(dict(width=1500,height=980))
    loc('[data-ts=try]').click()
    loc('.player-stage .image-layer').first.wait_for()
    compare(bound,layout('.player-stage'))
    page.evaluate('closeStoryPreview()')
    loc('[data-ts=close]').click()
    loc('#mapChapter').select_option('next')
    loc('[data-block]').first.dblclick()
    assert not loc('#tsStage .image-layer').count()
    loc('#snObject').select_option(hero)
    action('在本幕复用')
    assert loc('#tsStage .image-layer').count()==1
    latest=api.get(work+'/story').json()['story']
    assert latest['chapters'][1]['imageTracks'][0]['sceneNodeId']==hero
    loc('[data-ts=close]').click()
    loc('#mapChapter').select_option('c')
    loc('[data-block]').first.dblclick()
    compare(bound,layout())
    published=api.patch(work,data=dict(status='published'))
    assert published.ok,published.text()
    result=api.get(public).json()
    assert all('name' not in n and 'assetId' not in n for n in result['sceneNodes'])
    for width in (390,1440):
        page=browser.new_page(viewport=dict(width=width,height=900))
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_default_timeout(6500)
        loc=page.locator
        page.goto(base+'/book/'+key)
        page.get_by_text('开始阅读',exact=True).click()
        loc('.stage .image-layer').first.wait_for()
        compare(bound,layout('.stage'))
        page.get_by_text('继续 →',exact=True).click()
        assert not loc('.stage .image-layer').count()
    assert not errors,errors
    browser.close()
    print('Hierarchy, editor, preview and publication OK')
if __name__=='__main__':
    with TemporaryDirectory() as tmp, ExitStack() as stack, sync_playwright() as pw:
        root=Path(tmp)
        (root/'backend').mkdir()
        for path in Path('backend').glob('*.py'):
            copy(path,root/'backend')
        copytree('frontend',root/'frontend')
        exercise(root,start(stack,root,'main','/api/health'),pw)
