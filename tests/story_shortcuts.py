"""Run Ctrl and Meta bindings against disposable creator drafts."""
from contextlib import ExitStack
from pathlib import Path
from shutil import copy, copytree, which
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
from tests.browser import start


def exercise(base, pw, mod):
    api=pw.request.new_context()
    work=api.post(base+'/api/works', multipart=dict(title=mod, import_type='import',
        novel_file=dict(name='story.txt', mimeType='text/plain', buffer=b'fixture'))).json()
    url=base+'/api/works/'+str(work['id'])+'/story'
    data=dict(chapters=[dict(id='ch',title='章节',nodes=[
        dict(id='a',type='choice',text='出发',choices=[
            dict(id='north',text='北',targetId='b',effects=dict(setFlags=['flag'])),
            dict(id='south',text='南',targetId='c')]),
        dict(id='b',type='end',text='北岸'),dict(id='c',type='end',text='南岸')])])
    assert api.put(url,data=dict(story=data)).ok
    browser=pw.chromium.launch(executable_path=which('chromium'))
    page=browser.new_page(viewport=dict(width=1600,height=930))
    page.set_default_timeout(5000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    loc=page.locator
    page.goto(base+'/creator')
    loc('[data-page=故事编辑器]').click()
    loc('[data-story-work="'+str(work['id'])+'"]').click()
    cards=loc('#mapCards article')
    cards.first.wait_for()
    press=page.keyboard.press

    def key(k):
        press(mod+'+'+k)

    def save(k):
        with page.expect_response(lambda r:r.url==url and r.request.method=='PUT') as res:
            if k in ('Delete','Backspace'):
                press(k)
            else:
                key(k)
        assert res.value.ok,res.value.text()
        assert not errors,errors
        return api.get(url).json()['story']['chapters'][0]

    def select(*indexes):
        press('Escape')
        for i in indexes:
            cards.nth(i).click(modifiers=['Shift'])

    initial=save('s')['storyGraph']
    assert len(initial['blocks'])==3
    cards.first.click()
    key('c')
    one=save('v')
    assert len(one['nodes'])==4 and one['nodes'][-1]['text']=='出发'
    assert all(not e['targetId'] for e in one['storyGraph']['blocks'][-1]['choices'])
    assert save('z')['storyGraph']==initial
    assert save('Shift+z')['storyGraph']==one['storyGraph']
    save('z')
    if mod=='Control':
        assert save('y')['storyGraph']==one['storyGraph']
        save('z')
    select(0,1)
    multi=save('d')
    old,_,_,a,b=multi['storyGraph']['blocks']
    assert a['choices'][0]['targetId']==b['id'] and not a['choices'][1]['targetId']
    assert a['choices'][0]['id']!=old['choices'][0]['id']
    assert a['choices'][0]['effects']==old['choices'][0]['effects']
    assert len({n['id'] for n in multi['nodes']})==5
    assert save('Backspace')['storyGraph']==initial
    assert save('z')['storyGraph']==multi['storyGraph']
    save('z')
    select(0,1)
    grouped=save('g')['storyGraph']
    assert len(grouped['groups'])==1
    doubled=save('d')['storyGraph']
    assert len(doubled['groups'])==2 and doubled['groups'][0]['id']!=doubled['groups'][1]['id']
    assert save('Delete')['storyGraph']==grouped
    save('z')
    save('z')
    assert save('Shift+g')['storyGraph']==initial
    select(0,1)
    cut=save('x')['storyGraph']
    assert len(cut['blocks'])==1 and cut['startId']==cut['blocks'][0]['id']
    assert len(save('v')['nodes'])==3
    save('z')
    assert save('z')['storyGraph']==initial
    press('Escape')
    line=loc('#mapWires>path').first
    xy=line.evaluate("""p=>{const q=p.getPointAtLength(24).matrixTransform(p.getScreenCTM());
        return [q.x,q.y]}""")
    page.mouse.click(*xy)
    assert loc('#mapWires>path.hot').count()==1
    assert len(save('Delete')['nodes'])==3 and loc('#mapWires>path').count()==1
    assert save('z')['storyGraph']==initial
    press('Escape')
    cards.first.click()
    cards.nth(2).click()
    press('Escape')
    assert not loc('article.chosen').count()
    key('a')
    assert loc('article.chosen').count()==3
    save('d')
    key('a')
    big=save('g')['storyGraph']
    assert len(big['groups'][0]['blockIds'])==6
    dialogs=[]
    def reject(dialog):
        dialogs.append(dialog.message)
        dialog.dismiss()
    page.once('dialog',reject)
    press('Delete')
    assert dialogs and cards.count()==6
    assert save('s')['storyGraph']==big
    save('z')
    save('z')
    key('a')
    assert len(save('Delete')['storyGraph']['blocks'])==1
    assert save('z')['storyGraph']==initial

    key('a')
    save('x')
    restored=save('v')['storyGraph']
    assert len(restored['blocks'])==3 and restored['startId']==restored['blocks'][0]['id']
    save('z')
    assert save('z')['storyGraph']==initial
    press('Escape')
    cards.first.click()
    field=loc('#blockName')
    field.focus()
    assert page.evaluate("""()=>{
      for(const tag of ['input','textarea','div']){
        const el=tag==='input'?document.activeElement:document.createElement(tag);
        if(tag==='div')el.contentEditable='true';
        if(tag!=='input')document.querySelector('#mapFields').append(el);
        for(const key of ['a','c','v','x','d','z','s','g','Delete','Backspace']){
          const e=new KeyboardEvent('keydown',{key,ctrlKey:key.length===1,bubbles:true,cancelable:true});
          if(!el.dispatchEvent(e))return false;
        }
        if(tag!=='input')el.remove();
      }
      return document.body.dispatchEvent(new KeyboardEvent('keydown',
        {key:'Delete',isComposing:true,bubbles:true,cancelable:true}));
    }""")
    text=field.input_value()
    press('Control+a')
    press('Control+c')
    press('Backspace')
    assert field.input_value()==''
    press('Control+v')
    assert field.input_value()==text
    assert cards.count()==3 and not errors
    browser.close()
    print(mod,'shortcuts, ID mapping, groups, edges, history and input isolation OK')


if __name__=='__main__':
    with TemporaryDirectory() as tmp, ExitStack() as stack, sync_playwright() as pw:
        root=Path(tmp)
        (root/'backend').mkdir()
        for path in Path('backend').glob('*.py'):
            copy(path,root/'backend')
        copytree('frontend',root/'frontend')
        base=start(stack,root,'main','/api/health')
        for modifier in ('Control','Meta'):
            exercise(base,pw,modifier)
