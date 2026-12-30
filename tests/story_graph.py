"""Graph -> block timelines -> preview -> published traversal on disposable storage."""
from contextlib import ExitStack
from pathlib import Path
from math import exp, isclose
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
        before_view=matrix()
        with page.expect_response(lambda r:r.url==url+'/story' and r.request.method=='PUT') as res:
            action()
        assert res.value.ok, res.value.text()
        assert matrix()==before_view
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
    # Check pointer-relative zoom without relying on rounded percentage labels.
    def matrix():
        return loc('#mapWorld').evaluate("""el=>{
            const m=new DOMMatrix(getComputedStyle(el).transform);
            return [m.a,m.e,m.f];
        }""")

    def wheel(pinch):
        loc('#mapCanvas').evaluate("""(el,ctrlKey)=>{
            const r=el.getBoundingClientRect();
            el.dispatchEvent(new WheelEvent('wheel',{ctrlKey,deltaY:30,
                clientX:r.left+125,clientY:r.top+170,cancelable:true}));
        }""",pinch)

    assert matrix()==[1,0,0]
    for pinch,rate in [(False,.001),(True,.012)]:
        z,x,y=matrix()
        wheel(pinch)
        scale,left,top=matrix()
        assert isclose(scale/z,exp(-30*rate),rel_tol=.00001)
        assert abs((125-left)/scale-(125-x)/z)<.02
        assert abs((170-top)/scale-(170-y)/z)<.02

    # WebKit reports cumulative gesture scale. Suppress duplicate Ctrl-wheel events.
    z=matrix()[0]
    loc('#mapCanvas').evaluate("""el=>{
        const send=(type,scale)=>el.dispatchEvent(Object.assign(new Event(type,{cancelable:true}),
            {scale,clientX:200,clientY:230}));
        send('gesturestart',1);
        send('gesturechange',1.1);
        el.dispatchEvent(new WheelEvent('wheel',{deltaY:30,ctrlKey:true,cancelable:true}));
        send('gesturechange',1.2);
        send('gestureend',1.2);
    }""")
    assert isclose(matrix()[0]/z,1.2**1.5,rel_tol=.00001)
    def fit():
        page.get_by_role('button',name='适应画布').click()
        page.wait_for_timeout(350)

    # Pan after zooming, then record every transform write across ten additions.
    canvas=loc('#mapCanvas').bounding_box()
    page.mouse.move(canvas['x']+400,canvas['y']+300)
    page.mouse.down()
    page.mouse.move(canvas['x']+469,canvas['y']+333,steps=4)
    page.mouse.up()
    viewport=matrix()
    assert viewport[0]!=1 and viewport[1]!=0 and viewport[2]!=0
    loc('#mapWorld').evaluate('''el=>{
        window.viewChanges=[];
        window.watchView=new MutationObserver(events=>viewChanges.push(...events));
        watchView.observe(el,{attributes:true,attributeFilter:['style']});
    }''')
    for i in range(10):
        saved(card(0).locator('[data-action=append]').click)
        assert matrix()==viewport
    page.wait_for_timeout(350)
    assert page.evaluate('watchView.disconnect(); viewChanges.length')==0
    assert matrix()==viewport
    fit()
    assert matrix()[0]<1
    blocks=chapter()['storyGraph']['blocks']
    assert [edge['targetId'] for edge in blocks[0]['choices']]==[b['id'] for b in blocks[1:]]
    canvas=loc('#mapCanvas').bounding_box()
    boxes=[card(i).bounding_box() for i in range(11)]
    for i,box in enumerate(boxes):
        for axis,size in [('x','width'),('y','height')]:
            assert canvas[axis]<=box[axis]<=canvas[axis]+canvas[size]-box[size]
        for other in boxes[:i]:
            assert any(box[a]+box[s]<=other[a] or other[a]+other[s]<=box[a]
                       for a,s in [('x','width'),('y','height')])
    for _ in range(10):
        saved(button('undo').click)
    assert loc('#mapCards article').count()==1
    button('home').click()
    page.wait_for_timeout(350)
    # Verify the live route while the pointer is still down, before drag commit.
    saved(card(0).locator('[data-action=append]').click)
    line=loc('#mapWires>path')
    assert line.get_attribute('data-ports')=='right-left'
    first,second=card(0).bounding_box(),card(1).bounding_box()
    view_before_drag=matrix()
    page.mouse.move(second['x']+35,second['y']+30)
    page.mouse.down()
    page.mouse.move(first['x']+35,first['y']+270,steps=12)
    loc('#mapWires>path[data-ports="bottom-top"]').wait_for(state='attached')
    assert matrix()==view_before_drag
    saved(page.mouse.up)
    assert line.get_attribute('data-ports')=='bottom-top'
    saved(button('undo').click)
    saved(button('undo').click)
    names=['开场','岔路','北岸','南岸','灯塔']
    ids=[]
    for i,name in enumerate(names):
        if i:
            start=matrix()
            saved(button('add').click)
            assert matrix()==start
            fit()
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
    viewport=matrix()
    saved(button('layout').click)
    assert matrix()==viewport
    fit()
    zoom=loc('#mapZoom').inner_text()
    button('plus').click()
    assert loc('#mapZoom').inner_text()!=zoom
    fit()
    card(2).click()
    saved(button('start').click)
    assert chapter()['nodes'][0]['text']=='北岸正文'
    saved(button('undo').click)
    # A source click must not turn double-click or right-click into a link.
    card(0).click()
    assert loc('article.chosen').count()==1
    enter(1)
    back()
    assert not loc('#mapWires>path').count()
    card(0).click()
    card(2).click(button='right')
    assert loc('#blockName').input_value()=='北岸'
    assert not loc('article.chosen').count()
    card(0).click()
    loc('#mapCanvas').click(position={'x':5,'y':5})
    assert not loc('article.chosen').count()
    for i,j in [(0,1),(1,2),(2,4),(3,4),(1,3)]:
        card(i).click()
        def target():
            card(j).click()
            if i==0:
                loc('#mapCanvas').click(position={'x':5,'y':5})
        saved(target)
        assert not loc('article.chosen').count()
    card(1).click()
    card(1).click()
    card(2).click()
    page.wait_for_timeout(500)
    assert loc('#mapWires>path').count()==5
    card(1).click(button='right')
    for i,title in enumerate(['去北岸','去南岸']):
        change(loc('[data-key=text]').nth(i),title)
    loc('fieldset details summary').first.click()
    change(loc('[data-key="conditions.forbiddenFlags"]').first,'closed')
    change(loc('[data-key="effects.setFlags"]').first,'visited')
    viewport=matrix()
    saved(button('layout').click)
    assert matrix()==viewport
    fit()
    initial=chapter()
    nodes=initial['nodes']
    assert nodes[2]['nextId']==nodes[3]['nextId']==nodes[4]['id']
    assert nodes[1]['choices'][0]['effects']['setFlags']==['visited']
    assert nodes[1]['choices'][0]['conditions']['forbiddenFlags']==['closed']
    assert nodes[4]['type']=='end'
    page.wait_for_timeout(350)
    # Check real DOM row centers and hit-test a curved route after Fit to View.
    paths=loc('#mapWires>path')
    assert paths.count()==5
    assert card(1).evaluate("""card=>{
        const rows=card.querySelectorAll('.map-route');
        const paths=document.querySelectorAll('#mapWires>path');
        return [...rows].every((row,i)=>{
            const path=paths[i+1], r=row.getBoundingClientRect();
            const point=path.getPointAtLength(0).matrixTransform(path.getScreenCTM());
            return Math.abs(point.y-r.y-r.height/2)<1 && path.getAttribute('d').includes('C') && path.dataset.branch==='true';
        });
    }""")
    before=paths.evaluate_all("paths=>paths.map(p=>p.getAttribute('d'))")
    point=paths.nth(1).evaluate("""p=>{
        const pt=p.getPointAtLength(p.getTotalLength()/2).matrixTransform(p.getScreenCTM());
        return [pt.x,pt.y];
    }""")
    page.mouse.click(*point)
    assert loc('#mapWires>path.hot').count()==1
    assert paths.nth(1).get_attribute('marker-end')=='url(#mapActiveArrow)'
    box=card(2).bounding_box()
    page.mouse.move(box['x']+30,box['y']+30)
    viewport=matrix()
    page.mouse.down()
    page.mouse.move(box['x']+70,box['y']+100,steps=6)
    saved(page.mouse.up)
    assert matrix()==viewport
    assert paths.evaluate_all("paths=>paths.map(p=>p.getAttribute('d'))")!=before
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
    assert matrix()==viewport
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
