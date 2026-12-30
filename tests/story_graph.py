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

    def wheel(**options):
        assert loc('#mapCanvas').evaluate("""(el,options)=>{
            const r=el.getBoundingClientRect();
            return !el.dispatchEvent(new WheelEvent('wheel',{deltaY:30,...options,
                clientX:r.left+125,clientY:r.top+170,cancelable:true}));
        }""",options)

    assert matrix()==[1,0,0]
    pos=card(0).get_attribute('style')
    wheel()
    assert matrix()==[1,0,-30]
    wheel(deltaX=-12,deltaY=0)
    assert matrix()==[1,12,-30]
    wheel(deltaX=12,deltaY=-30)
    assert matrix()==[1,0,0]
    wheel(deltaMode=1,deltaY=2)
    assert matrix()==[1,0,-32]
    canvas=loc('#mapCanvas').bounding_box()
    page.mouse.move(canvas['x']+125,canvas['y']+170)
    page.mouse.wheel(0,-32)
    page.wait_for_function("new DOMMatrix(getComputedStyle(document.querySelector('#mapWorld')).transform).f===0")
    assert matrix()==[1,0,0]
    assert card(0).get_attribute('style')==pos
    for options,rate in [(dict(metaKey=True),.001),(dict(ctrlKey=True),.012)]:
        z,x,y=matrix()
        wheel(**options)
        scale,left,top=matrix()
        assert isclose(scale/z,exp(-30*rate),rel_tol=.00001)
        assert abs((125-left)/scale-(125-x)/z)<.02
        assert abs((170-top)/scale-(170-y)/z)<.02

    z,x,y=matrix()
    wheel(deltaX=14,deltaY=-22)
    scale,left,top=matrix()
    assert scale==z and abs(left-x+14)<.01 and abs(top-y-22)<.01
    wheel(deltaX=-14,deltaY=22)
    page.keyboard.down('Control')
    wheel(ctrlKey=True,deltaY=-120)
    assert isclose(matrix()[0]/z,exp(.12),rel_tol=.00001)
    wheel(ctrlKey=True,deltaY=120)
    page.keyboard.up('Control')
    assert isclose(matrix()[0],z,rel_tol=.00001)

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
    # Default blank-space drag must pan even if Shift is pressed mid-gesture.
    start=matrix()
    pos=card(0).get_attribute('style')
    x,y=canvas['x']+400,canvas['y']+300
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+2,y+1)
    assert matrix()==start and loc('#mapMarquee').is_hidden()
    page.mouse.move(x+40,y-60)
    page.keyboard.down('Shift')
    page.mouse.move(x-55,y+45)
    assert loc('#mapCanvas').evaluate('el=>getComputedStyle(el).cursor')=='grabbing'
    assert loc('#mapMarquee').is_hidden()
    page.keyboard.up('Shift')
    page.mouse.up()
    scale,tx,ty=matrix()
    assert scale==start[0] and abs(tx-start[1]+55)<.01 and abs(ty-start[2]-45)<.01
    assert card(0).get_attribute('style')==pos
    page.mouse.down()
    page.mouse.move(x,y)
    page.mouse.up()
    assert matrix()==start
    # Space overrides card dragging, without altering its coordinates.
    box=card(0).bounding_box()
    page.mouse.move(box['x']+30,box['y']+30)
    page.keyboard.down('Space')
    page.mouse.down()
    page.mouse.move(box['x']+99,box['y']+63,steps=4)
    page.mouse.up()
    page.keyboard.up('Space')
    assert card(0).get_attribute('style')==pos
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
    # Two parallel routes six screen pixels apart, with the farther hit on top.
    assert loc('#mapWires').evaluate("""svg=>{
        const r=document.querySelector('#mapCanvas').getBoundingClientRect();
        const x=Math.round(r.left+80),y=Math.round(r.top+20);
        const inv=svg.getScreenCTM().inverse();
        const paths=[...svg.querySelectorAll('[data-link="0"],[data-link="1"]')];
        const original=paths.map(p=>p.getAttribute('d'));
        try{
            for(const p of paths){
                const pt=new DOMPoint(x-30,y+6*Number(p.dataset.link)).matrixTransform(inv);
                p.setAttribute('d','M'+pt.x+' '+pt.y+'h'+60*inv.a);
            }
            return [2,4].every((dy,i)=>{
                const top=document.elementFromPoint(x,y+dy);
                top.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:y+dy}));
                return svg.querySelector('path.hovered')?.dataset.link===String(i);
            });
        }finally{paths.forEach((p,i)=>p.setAttribute('d',original[i]));}
    }""")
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
    page.mouse.move(*point)
    assert loc('#mapWires>path.hovered').count()==1
    page.mouse.click(*point)
    assert not loc('article.focused,article.chosen').count()
    assert loc('#mapWires>path.hot').count()==1
    assert paths.nth(1).get_attribute('marker-end')=='url(#mapActiveArrow)'
    saved(lambda:page.keyboard.press('Backspace'))
    choices=initial['storyGraph']['blocks'][1]['choices']
    assert chapter()['storyGraph']['blocks'][1]['choices']==[dict(choices[0],targetId=''),choices[1]]
    saved(button('undo').click)
    assert chapter()['storyGraph']==initial['storyGraph']
    saved(button('redo').click)
    assert paths.count()==4
    saved(button('undo').click)
    card(2).click()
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
    # Both branch arms have their own entrance and exit, with shared neighbors.
    def graph():
        return chapter()['storyGraph']

    def drag_by(el,dx,dy):
        box=el.bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+dx,y+dy,steps=6)
        saved(page.mouse.up)

    def click_menu(i,action):
        card(i).click(button='right')
        saved(loc('#mapMenu [data-action="'+action+'"]').click)

    original=graph()['blocks']
    original_nodes=chapter()['nodes']
    view=matrix()
    width=loc('#mapCanvas').bounding_box()['width']
    button('closePanel').click()
    assert loc('#mapProps').is_hidden() and matrix()==view
    assert loc('#mapCanvas').bounding_box()['width']>width
    drag_by(card(2),18,10)
    assert graph()['blocks'][2]['x']==original[2]['x']+18
    saved(button('undo').click)
    enter(2)
    assert '北风吹' in loc('.ts-dialogue').inner_text()
    back()
    assert matrix()==view and graph()['blocks']==original
    card(2).click()
    assert loc('#mapProps').is_visible() and matrix()==view
    assert not loc('#mapPanelToggle').count()
    loc('#mapCanvas').click(position={'x':5,'y':5})
    assert loc('#mapProps').is_hidden() and matrix()==view
    saved(card(2).locator('[data-action=append]').click)
    assert loc('#mapCards article').count()==6
    click_menu(5,'delete')
    assert loc('#mapCards article').count()==5
    saved(button('undo').click)
    saved(button('undo').click)
    assert graph()['blocks']==original
    # Disconnect via context menu and reconnect by clicking both cards.
    line=loc('#mapWires>path').first
    point=line.evaluate("""p=>{const q=p.getPointAtLength(24).matrixTransform(p.getScreenCTM());
        return [q.x,q.y]}""")
    page.mouse.click(*point,button='right')
    saved(loc('#mapMenu [data-action=unlink]').click)
    assert paths.count()==4
    card(0).click()
    saved(card(1).click)
    assert paths.count()==5 and loc('#mapProps').is_visible()
    assert loc('#blockName').input_value()==original[1]['name']
    button('closePanel').click()
    assert graph()['blocks']==original
    card(2).click(modifiers=['Shift'])
    card(3).click(modifiers=['Shift'])
    assert loc('article.chosen').count()==2
    click_menu(2,'createGroup')
    assert graph()['blocks']==original
    assert loc('#mapProps').is_hidden()
    loc('#mapGroups .group-title').click()
    assert matrix()==view
    change(loc('#groupName'),'双岸')
    group=loc('#mapGroups [data-group]')
    fold=group.locator('button')
    assert group.count()==1 and '双岸' in group.inner_text()
    external=paths.evaluate_all("ps=>ps.map(p=>[p.dataset.source,p.dataset.target])")
    for i in range(3):
        saved(fold.click)
        assert group.locator('small:visible').inner_text().startswith('2 个剧情块')
        assert card(2).is_hidden() and card(3).is_hidden()
        assert paths.evaluate_all("ps=>ps.map(p=>[p.dataset.source,p.dataset.target])")==external
        assert len(set(paths.evaluate_all("ps=>ps.map(p=>p.getAttribute('d'))")))==5
        saved(fold.click)
        assert graph()['blocks']==original and chapter()['nodes']==original_nodes
    saved(fold.click)
    folded=graph()['groups']
    open_map()
    assert graph()['groups']==folded and group.locator('strong').inner_text()=='双岸'
    assert card(2).is_hidden() and paths.count()==5
    old_paths=paths.evaluate_all("ps=>ps.map(p=>p.getAttribute('d'))")
    title_handle=group.locator('.group-title').element_handle()
    drag_by(group.locator('.group-title'),32,40)
    assert title_handle.evaluate('el=>el.isConnected')
    assert paths.evaluate_all("ps=>ps.map(p=>p.getAttribute('d'))")!=old_paths
    for i,b in enumerate(graph()['blocks']):
        assert b['x']==original[i]['x']+(32 if i in (2,3) else 0)
        assert b['y']==original[i]['y']+(40 if i in (2,3) else 0)
    saved(button('undo').click)
    saved(fold.click)
    drag_by(group.locator('.group-title'),16,20)
    saved(button('undo').click)
    assert graph()['blocks']==original
    old_height=group.bounding_box()['height']
    drag_by(card(3),0,24)
    assert group.bounding_box()['height']==old_height+24
    assert len(graph()['groups'][0]['blockIds'])==2
    saved(button('undo').click)
    # Move into the group's original bounds, then out, and undo both moves.
    drag_by(card(0),744,0)
    assert len(graph()['groups'][0]['blockIds'])==3
    drag_by(card(0),-744,0)
    assert len(graph()['groups'][0]['blockIds'])==2
    saved(button('undo').click)
    saved(button('undo').click)
    group.locator('.group-title').click()
    saved(loc('#mapFields [data-action=ungroup]').click)
    assert group.count()==0 and graph()['blocks']==original and chapter()['nodes']==original_nodes
    saved(button('undo').click)
    assert group.count()==1
    saved(button('redo').click)
    assert group.count()==0
    # Marquee around fork and both arms. Only two outgoing edges and one incoming survive.
    left=card(1).bounding_box()['x']-16
    top=card(2).bounding_box()['y']-14
    last=card(3).bounding_box()
    page.mouse.move(left,top)
    page.keyboard.down('Shift')
    page.mouse.down()
    page.mouse.move(left+12,top+12)
    assert loc('#mapMarquee').is_visible()
    assert loc('#mapCanvas').evaluate('el=>getComputedStyle(el).cursor')=='crosshair'
    page.keyboard.up('Shift')
    page.mouse.move(last['x']+last['width']+18,last['y']+last['height']+8,steps=6)
    page.mouse.up()
    assert loc('article.chosen').count()==3
    assert matrix()==view and loc('#mapMarquee').is_hidden()
    drag_by(card(2),22,16)
    moved=graph()['blocks']
    for i,b in enumerate(moved):
        assert b['x']==original[i]['x']+(22 if i in (1,2,3) else 0)
        assert b['y']==original[i]['y']+(16 if i in (1,2,3) else 0)
    assert chapter()['nodes']==original_nodes and loc('article.chosen').count()==3
    saved(button('undo').click)
    assert graph()['blocks']==original
    saved(button('redo').click)
    assert graph()['blocks']==moved
    saved(button('undo').click)
    saved(lambda:page.keyboard.press('Control+d'))
    assert len(graph()['blocks'])==8
    saved(lambda:page.keyboard.press('Delete'))
    assert graph()['blocks']==original
    saved(button('undo').click)
    saved(button('undo').click)
    assert loc('article.chosen').count()==3
    click_menu(1,'createGroup')
    saved(fold.click)
    assert paths.count()==3 and '2 个分支' in group.inner_text()
    assert chapter()['nodes']==original_nodes and graph()['blocks']==original
    print('Panel, selection, group proxy routes, membership, history and reload OK')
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
