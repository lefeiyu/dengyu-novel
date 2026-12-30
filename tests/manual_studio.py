"""Run with python -m tests.manual_studio (Chromium and ffmpeg required)."""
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
    assert api.put(work+'/story', data=dict(story=dict(chapters=[dict(id='c', title='渡口', nodes=nodes)]))).ok

    def chapter():
        return api.get(work+'/story').json()['story']['chapters'][0]

    for filename in ('星.png', '月.webp', '云.jpeg', '山.jpg', '风.webm', '雨.mp4'):
        video = filename.endswith(('webm', 'mp4'))
        source = 'testsrc2=size=160x120:rate=15:duration=1.7' if video else 'color=orange@0.5:size=128x96,format=rgba'
        run(['ffmpeg','-v','error','-f','lavfi','-i',source,'-threads','1',
             *([] if video else ['-frames:v','1']), str(root/filename)], check=True)
    assert api.post(work+'/media',multipart={'file':dict(name='bad.png',mimeType='image/png',buffer=b'bad')}).status==400
    browser=pw.chromium.launch(executable_path=which("chromium"))
    page=browser.new_page(viewport=dict(width=1500,height=980))
    page.set_default_timeout(6500)
    page.on('dialog',lambda d:d.accept())
    errors=[]
    page.on('pageerror',lambda e: (errors.append(str(e)), print(e)))
    loc=page.locator

    def open_editor(block=0):
        page.goto(base+'/creator')
        loc('[data-page=故事编辑器]').click()
        loc('[data-story-work]').first.click()
        loc('#storyMap [data-block]').nth(block).dblclick()
        loc('#tsStudio.on').wait_for()
        assert not loc('#storyPage,#openLibrary,#tsToggleBtn').count()

    def saved(action):
        with page.expect_response(lambda r:r.url==work+'/story' and r.request.method=='PUT') as res:
            action()
        assert res.value.ok, res.value.text()

    def click(selector):
        saved(loc(selector).click)

    def field(key,value):
        el=loc(f'[data-field="{key}"]')
        el.fill(str(value))
        saved(lambda:el.press('Enter'))

    def drag(selector,dx,dy):
        el=loc(selector)
        el.scroll_into_view_if_needed()
        rect=el.bounding_box()
        x,y=rect['x']+rect['width']/2,rect['y']+rect['height']/2
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+dx,y+dy,steps=6)
        saved(page.mouse.up)

    open_editor()
    loc('[data-ts=addnode]').click()
    loc('[data-add-kind=image]').click()
    loc('#importAsset').set_input_files([root/x for x in ('星.png','月.webp','云.jpeg','山.jpg')])
    loc('#assetGrid article').nth(3).wait_for()
    def choose(name):
        card=loc('#assetGrid article').filter(has_text=name)
        if name.endswith(('.webm','.mp4')):
            page.wait_for_function('(v)=>v.videoWidth>0',arg=card.locator('video').element_handle())
        saved(card.locator('button').click)
    choose('星.png')
    alpha=loc('#tsStage .image-layer img').evaluate("""async img=>{
      await img.decode();
      const ctx=document.createElement('canvas').getContext('2d');
      ctx.drawImage(img,0,0);
      return ctx.getImageData(0,0,1,1).data[3];
    }""")
    assert 120 <= alpha <= 135
    drag('#tsStage .image-layer',42,-20)
    drag('[data-grip=se]',22,16)
    drag('[data-grip=rotate]',38,10)
    click('[data-layer-action=underCast]')
    assert loc('#tsStage .under-cast .image-layer').count()==1
    click('[data-layer-action=underCast]')
    field('angle',15)
    field('opacity',70)
    click('[data-layer-action=locked]')
    field('width',33)
    field('height',28)
    for action in ('flipX','flipY','duplicate','down','up','hidden','hidden','remove'):
        click('[data-layer-action='+action+']')
    loc('[data-clip^="image|"]').first.click()
    loc('[data-layer-action=replace]').click()
    choose('月.webp')
    step = loc('.ts-headcell').evaluate_all('(a)=>a[1].offsetLeft-a[0].offsetLeft')
    drag('[data-clip^="image|"]',step,0)
    assert chapter()['imageTracks'][0]['startIndex']==1
    drag('[data-clip^="image|"]',-step,0)
    loc('[data-ts=addnode]').click()
    click('[data-addcol]')
    drag('[data-clip^="image|"] [data-edge=end]',2*step,0)
    drag('[data-clip^="image|"] [data-edge=start]',step,0)
    field('start',1)
    image,=chapter()['imageTracks']
    assert image['duration']==3 and image['flipX'] and image['flipY'] and image['x']>50
    assert image['width']==33 and image['height']==28 and image['name']=='月.webp'
    print('Import, drag, resize, rotate, transform, duplicate, reorder, replace and edges OK')

    def insert(col,text):
        loc(f'[data-insert-col="{col}"]').click()
        loc('#nodeTextInput').fill(text)
        click('#saveNodeBtn')

    insert(0,'中间段')
    assert chapter()['imageTracks'][0]['duration']==4
    loc('[data-clip^="node|"]').nth(1).hover()
    saved(loc('[data-kill^="node|"]').nth(1).click)
    assert chapter()['imageTracks']==[image]
    # Add the lead-in inside the north timeline. Only the north entry changes.
    loc('[data-ts=close]').click()
    loc('[data-block]').nth(2).dblclick()
    loc('[data-ts=addnode]').click()
    loc('[data-add-kind=text]').click()
    loc('#nodeTextInput').fill('北岸的风')
    click('#saveNodeBtn')
    ch=chapter()
    assert ch['nodes'][1]['choices'][0]['targetId']==ch['nodes'][3]['id']
    assert ch['nodes'][4]['id']=='north' and ch['nodes'][1]['choices'][1]['targetId']=='south'
    assert ch['imageTracks'][0]==image
    loc('[data-ts=addnode]').click()
    loc('[data-add-kind=image]').click()
    choose('月.webp')
    field('opacity',70)
    loc('[data-ts=addnode]').click()
    click('[data-addcol]')
    loc('[data-clip="node|north"]').first.hover()
    page.mouse.down()
    loc('[data-lane="0"][data-col="1"]').hover()
    saved(page.mouse.up)
    loc('.ts-headcell[data-col="0"] b').click()
    loc('[data-ts=addnode]').click()
    loc('[data-add-kind=video]').click()
    loc('#importAsset').set_input_files([root/'风.webm',root/'雨.mp4'])
    loc('#assetGrid article').nth(1).wait_for()
    choose('雨.mp4')
    loc('#layerPanel').get_by_text('替换视频').click()
    choose('风.webm')
    loc('[data-clip^="image|"]').first.click()
    field('startTime',0.2)
    field('endTime',1.1)
    before=chapter()
    assert api.post(work+'/ai-generate',data=dict(scope='first')).status==409
    assert chapter()==before
    open_editor(2)
    loc('#tsStage[data-col="0"] video').wait_for()
    assert loc('[data-field=opacity]').input_value()=='70'
    assert chapter()==before
    print('Insertion, deletion, branch isolation, AI protection, video replacement and reopen OK')
    loc('[data-ts=play]').click()
    loc('#tsStage[data-col="1"]').wait_for()
    loc('[data-ts=play]').click()
    loc('.ts-headcell[data-col="0"] b').click()
    loc('[data-ts=try]').click()
    loc('#playerText',has_text='抵达北岸').wait_for()
    page.evaluate('closeStoryPreview()')
    assert api.post(work+'/integrity-check').ok
    assert api.patch(work,data=dict(status='published')).ok
    published=api.get(public).json()
    film=published['chapters'][0]['nodes'][3]['videoUrl']
    assert '_media' not in published and api.get(base+film, headers={'Range':'bytes=0-9'}).status==206
    editor=page
    for width,choice,ending in [(1300,'向北','抵达北岸'),(390,'向北','抵达北岸'),(390,'向南','抵达南岸')]:
        page=browser.new_page(viewport=dict(width=width,height=850))
        page.set_default_timeout(8000)
        page.on("pageerror",lambda e: errors.append(str(e)))
        loc=page.locator
        page.goto(base+'/book/'+key)
        page.get_by_text('开始阅读',exact=True).click()
        loc('.image-layer img').wait_for()
        page.get_by_text('继续 →',exact=True).click()
        page.get_by_text(choice,exact=True).click()
        if choice=='向北':
            video=loc('video.cg-video')
            video.wait_for()
            video.evaluate('v=>{v.pause();v.volume=.3;v.currentTime=.65}')
            loc('.image-layer').wait_for()
            assert video.evaluate('v=>v.paused && v.volume===.3')
            video.evaluate('v=>v.currentTime=1.3')
            loc('.image-layer').wait_for(state='hidden')
            video.evaluate('v=>v.play()')
        page.get_by_text(ending,exact=True).wait_for()
        assert not loc('video').count()
        print(width,choice,ending,'OK')
    assert api.patch(work,data=dict(status='draft')).ok
    assert api.get(base+film).status==404
    page=editor
    loc=page.locator
    entry=chapter()['nodes'][1]['choices'][0]['targetId']
    loc(f'[data-clip="node|{entry}"]').hover()
    saved(loc(f'[data-kill="node|{entry}"]').click)
    assert chapter()['nodes'][1]['choices'][0]['targetId']=='north'
    assert chapter()['imageTracks'][0]['duration']==3
    loc('[data-insert-col]').last.click()
    loc('#nodeSpeakerInput').fill('船夫')
    loc('#nodeTextInput').fill('明天见。')
    click('#saveNodeBtn')
    assert chapter()['nodes'][-1]['text']=='明天见。'
    assert chapter()['nodes'][-2]['type']=='narration' and chapter()['nodes'][-1]['type']=='end'
    print('Branch removal and chapter append OK')
    assert not errors, errors
    browser.close()


if __name__=='__main__':
    with TemporaryDirectory() as tmp, ExitStack() as stack, sync_playwright() as pw:
        root=Path(tmp)
        (root/'backend').mkdir()
        for path in Path('backend').glob('*.py'):
            copy(path,root/'backend')
        copytree('frontend',root/'frontend')
        exercise(root,start(stack,root,'main','/api/health'),pw)
