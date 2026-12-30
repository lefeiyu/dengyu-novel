// Chapter navigation and graph commands. All writes use the existing serialized
// draft queue. Only the active block is mounted in the production timeline.
const StoryMap=(()=>{
  const $=id=>document.getElementById(id);
  const chapter=(story=storyData)=>story.chapters.find(c=>c.id===activeChapterId);
  const flow=()=>chapter().flow;
  const find=id=>flow().blocks.find(b=>b.id===id);
  const current=()=>find(selected);
  const timeline=(story=storyData)=>chapter(story)?.flow?.blocks.find(b=>b.id===opened)?.timeline;
  const uid=SceneNodes.uid;
  let root,selected,opened,wire,drag,undo=[],redo=[],saving=0;
  let view={x:0,y:0,z:1};
  const position=new Map();
  function mount() {
    root=document.createElement('section');
    root.id='storyMap';
    root.hidden=true;
    root.innerHTML=`
      <header><button data-action="exit">‹ 作品管理</button><strong id="mapTitle"></strong>
        <select id="mapChapter" aria-label="切换章节"></select>
        <button data-action="chapter">＋ 章节</button><button data-action="rename">改章名</button>
        <span class="map-space"></span><span id="mapStatus" role="status"></span>
        <button data-action="undo" title="撤销 Ctrl / ⌘ Z">撤销</button>
        <button data-action="redo">重做</button><button data-action="preview">▷ 从头试玩</button>
        <button data-action="save">保存</button><button class="primary" data-action="add">＋ 剧情块</button>
      </header>
      <div class="map-body"><div id="mapCanvas">
        <div id="mapWorld"><svg id="mapWires"></svg><div id="mapCards"></div></div>
        <div class="map-tools"><button data-action="layout">自动布局</button>
          <button data-action="minus" aria-label="缩小">−</button><button data-action="home" id="mapZoom"></button>
          <button data-action="plus" aria-label="放大">＋</button></div>
        <div id="mapHint"></div>
      </div><aside id="mapProps"></aside></div>`;
    document.body.append(root);
    $('mapChapter').onchange=e=>switchTo(e.target.value);
    root.onclick=click;
    root.onchange=edit;
    const canvas=$('mapCanvas');
    canvas.onpointerdown=startDrag;
    canvas.onpointermove=move;
    canvas.onpointerup=finish;
    canvas.onpointercancel=cancel;
    canvas.ondblclick=e=>{
      const el=e.target.closest('[data-block]');
      if(el&&!e.target.closest('button')) enter(el.dataset.block);
    };
    canvas.onwheel=e=>{
      e.preventDefault();
      const r=canvas.getBoundingClientRect();
      zoom(Math.exp(-e.deltaY*.001),e.clientX-r.left,e.clientY-r.top);
    };
    document.addEventListener('keydown',e=>{
      if(root.hidden||$('storyPreviewBackdrop').classList.contains('show')||e.target.matches('input,textarea,select')) return;
      if(e.key==='Escape'){wire=null;paint();}
      if(e.ctrlKey||e.metaKey) {
        if(!['z','y'].includes(e.key.toLowerCase())) return;
        e.preventDefault();
        history(e.shiftKey||e.key.toLowerCase()==='y');
      }
    });
  }
  function open() {
    if(!root) mount();
    position.clear();
    selected=null;
    $('mapStatus').textContent='';
    opened=null;
    for(const c of storyData.chapters) StoryFlow.unpack(c);
    document.body.classList.add('editing-story');
    root.hidden=false;
    switchTo(activeChapterId);
  }
  function switchTo(id) {
    if(activeChapterId && selected) position.set(activeChapterId,{view,selected});
    activeChapterId=id;
    const last=position.get(id);
    selected=last?.selected||flow().startId;
    view=last?.view||{x:0,y:0,z:1};
    undo=[];redo=[];wire=null;
    $('mapTitle').textContent=activeStoryWork.title+'  /  剧情导图';
    $('mapChapter').replaceChildren(...storyData.chapters.map(c=>new Option(c.title,c.id)));
    $('mapChapter').value=id;
    paint();
  }
  function enter(id) {
    selected=opened=id;
    wire=null;
    root.hidden=true;
    NodePanel.reset();
    window.__tsOpen();
  }
  function back() {
    opened=null;
    root.hidden=false;
    paint();
  }
  function snapshot(){
    return structuredClone({flow:flow(),selected,nodes:storyData.sceneNodes});
  }
  function write(){
    storyData.manualEdits=true;
    const seq=++saving;
    $('mapStatus').textContent='保存中…';
    return persistStory(false).then(()=>{
      if(seq===saving) $('mapStatus').textContent='已保存';
      return true;
    }).catch(e=>{
      if(seq===saving) $('mapStatus').textContent='未保存';
      toast('保存失败：'+e.message);
      return false;
    });
  }
  function commit(before,keepPanel){
    undo.push(before);
    if(undo.length>40) undo.shift();
    redo=[];
    wire=null;
    paint(keepPanel);
    write();
  }
  function update(fn,keepPanel){
    const before=snapshot();
    fn();
    commit(before,keepPanel);
  }
  function history(forward) {
    const from=forward?redo:undo, to=forward?undo:redo;
    if(!from.length) return;
    to.push(snapshot());
    const saved=from.pop();
    chapter().flow=saved.flow;
    storyData.sceneNodes=saved.nodes;
    selected=saved.selected;
    wire=null;
    paint();write();
  }
  // Timeline edits form a history boundary: undoing a layout must never
  // restore the text or layers from before an intervening timeline save.
  function timelineWrite(){ if(opened){undo=[];redo=[];} }
  function transform() {
    $('mapWorld').style.transform='translate('+view.x+'px,'+view.y+'px) scale('+view.z+')';
    $('mapZoom').textContent=Math.round(view.z*100)+'%';
    $('mapCanvas').style.backgroundPosition=view.x+'px '+view.y+'px';
  }
  function zoom(f,x=$('mapCanvas').clientWidth/2,y=$('mapCanvas').clientHeight/2){
    const z=Math.max(.25,Math.min(2,view.z*f));
    view.x=x-(x-view.x)*z/view.z;
    view.y=y-(y-view.y)*z/view.z;
    view.z=z;transform();
  }
  function edges(b){
    return [...(b.next?[{targetId:b.next,text:b.choices.length?'无可用选项时':'继续'}]:[]),...b.choices];
  }
  function lines(){
    const byId=new Map(flow().blocks.map(b=>[b.id,b]));
    const paths=[];
    for(const b of flow().blocks) edges(b).forEach((e,i)=>{
      const next=byId.get(e.targetId);
      if(!next) return;
      const x=b.x+228,y=b.y+103+i*28,u=next.x,v=next.y+42;
      const d=Math.max(42,(u-x)/2);
      const curve=u>x?`M${x} ${y} C${x+d} ${y} ${u-d} ${v} ${u} ${v}`:
        `M${x} ${y} C${x+92} ${y} ${x+52} ${b.y-25} ${x-30} ${b.y-25} S${u-80} ${v} ${u} ${v}`;
      paths.push(`<path class="${selected===b.id?'hot':''}" d="${curve}" marker-end="url(#mapArrow)"/>`);
    });
    $('mapWires').innerHTML='<defs><marker id="mapArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path fill="#7092ca" d="M0 0 L10 5 L0 10Z"/></marker></defs>'+paths.join('');
  }
  function paint(keepPanel=false) {
    if(!current()) selected=flow().startId;
    $('mapCards').innerHTML=flow().blocks.map(b=>{
      const status=b.id===flow().startId?'起点':'剧情';
      const t=b.timeline;
      return `<article data-block="${safe(b.id)}" style="left:${Number(b.x)}px;top:${Number(b.y)}px"
        class="${selected===b.id?'chosen':''} ${wire?'target':''}">
        <small>${status}${b.ending?' · 结局':''}　${t.timelineColumnCount} 幕</small>
        <strong>${safe(b.name)}</strong><p>${safe(t.nodes[0]?.text||'双击制作时间线')}</p>
        ${edges(b).map(e=>`<div class="map-route">${safe(e.text||'未命名选项')}</div>`).join('')}
        ${b.ending?'':'<button data-action="wire" title="连接到剧情块">＋</button>'}</article>`;
    }).join('');
    $('mapHint').textContent=wire?'点选目标剧情块建立连接 · Esc 取消':'双击剧情块进入时间线 · 拖动空白处平移 · 滚轮缩放';
    for(const [key,stack] of [['undo',undo],['redo',redo]])
      root.querySelector('[data-action='+key+']').disabled=!stack.length;
    transform();lines();if(!keepPanel) inspector();
  }
  function inspector(){
    const b=current();
    const targets=(value)=>'<option value="">未连接</option>'+flow().blocks.map(x=>
      `<option value="${safe(x.id)}" ${value===x.id?'selected':''}>${safe(x.name)}</option>`).join('');
    const fields=[['conditions','requiresFlags','需要'],['conditions','forbiddenFlags','禁止'],
      ['effects','setFlags','设置'],['effects','clearFlags','清除']];
    const panel=$('mapProps');
    panel.innerHTML=`<small>剧情块设置</small>
      <label>名称<input id="blockName" maxlength="100" value="${safe(b.name)}"></label>
      <button class="primary" data-action="enter">进入时间线　→</button>
      <section><button data-action="start" ${flow().startId===b.id?'disabled':''}>${flow().startId===b.id?'当前起点':'设为起点'}</button>
      <button data-action="end">${b.ending?'取消结局':'设为结局'}</button></section>
      ${b.ending?'<p>本章在此结束</p>':`
        <label>${b.choices.length?'无可用选项时前往':'下一剧情块'}<select id="blockNext">${targets(b.next)}</select></label>
        ${b.next?'<button data-action="disconnect">断开连接</button>':''}
        <h4>分支选项</h4>
        ${b.choices.map((e,i)=>`<fieldset data-edge="${i}">
          <label>选项 ${i+1}<input data-key="text" value="${safe(e.text)}"></label>
          <select data-key="targetId" aria-label="分支目标">${targets(e.targetId)}</select>
          <details><summary>条件与状态 · 逗号分隔</summary>
          ${fields.map(([k,f,title])=>`<label>${title}<input data-key="${k}.${f}" value="${safe((e[k]?.[f]||[]).join(', '))}"></label>`).join('')}</details>
          <button data-action="removeEdge">移除选项</button></fieldset>`).join('')}
        <button data-action="branch">＋ 添加选项</button>`}
      <hr><button data-action="copy">复制剧情块</button>
      <button data-action="delete" class="danger">删除剧情块</button>`;
  }
  function edit(e) {
    const el=e.target,b=current();
    if(el.id==='blockName') update(()=>{b.name=el.value=el.value.trim()||b.name;},true);
    if(el.id==='blockNext') update(()=>b.next=el.value||null);
    if(el.dataset.key) {
      const edge=b.choices[el.closest('fieldset').dataset.edge];
      const [key,flag]=el.dataset.key.split('.');
      update(()=>{
        if(flag) (edge[key]??={})[flag]=splitFlagInput(el.value);
        else edge[key]=el.value;
      },true);
    }
  }
  function option(b,targetId='') {
    return {id:uid(),text:'选项 '+(b.choices.length+1),targetId};
  }
  function branch(b,target){
    if(b.next&&!b.choices.length){b.choices.push(option(b,b.next));b.next=null;}
    b.choices.push(option(b,target));
  }
  function connect(id) {
    const source=find(wire);
    update(()=>{
      if(!source.next&&!source.choices.length) source.next=id;
      else branch(source,id);
    });
  }
  function copy(b){
    const clone=structuredClone(b);
    clone.id=uid();clone.name+=' 副本';clone.x+=48;clone.y+=65;
    clone.choices.forEach(e=>e.id=uid());
    const ids=new Map(), objects=new Map(), t=clone.timeline;
    for(const key of ['nodes',...StoryFlow.media]) for(const item of t[key]||[]) {
      const fresh=uid();
      if(key==='nodes') ids.set(item.id,fresh);
      item.id=fresh;
      if(item.sceneNodeId){
        if(!objects.has(item.sceneNodeId)) objects.set(item.sceneNodeId,uid());
        item.sceneNodeId=objects.get(item.sceneNodeId);
      }
    }
    if(storyData.sceneNodes) {
      const copies=storyData.sceneNodes.filter(n=>objects.has(n.nodeId)).map(n=>({
        ...structuredClone(n),nodeId:objects.get(n.nodeId),parentId:objects.get(n.parentId)||n.parentId,
        scopeId:n.scope==='Scene'?(ids.get(n.scopeId)||n.scopeId):n.scopeId}));
      storyData.sceneNodes.push(...copies);
    }
    flow().blocks.push(clone);selected=clone.id;
  }
  async function click(e){
    const action=e.target.closest('[data-action]')?.dataset.action;
    const id=e.target.closest('[data-block]')?.dataset.block;
    const b=current(), f=flow();
    if(action==='wire'){wire=wire===id?null:id;paint();return;}
    if(id){if(wire) connect(id);return;}
    switch(action) {
      case 'exit':
        if($('mapStatus').textContent==='未保存' && !await write()) return;
        await storyWrite.catch(()=>{});
        if($('mapStatus').textContent==='未保存') return;
        root.hidden=true; document.body.classList.remove('editing-story');page('作品管理');break;
      case 'save':await write();break;
      case 'preview':
        try { StoryFlow.check(f);await launchCurrentPreview(); }catch(err){toast(err.message);}break;
      case 'chapter':{
        const title=prompt('新章节名称')?.trim();if(!title)return;
        const c={id:uid(),title,nodes:[]};StoryFlow.unpack(c);
        storyData.chapters.push(c);switchTo(c.id);write();break;
      }
      case 'rename':{
        const title=prompt('章节名称',chapter().title)?.trim();if(!title)return;
        chapter().title=title;for(const x of f.blocks)x.timeline.title=title;
        $('mapChapter').selectedOptions[0].textContent=title;write();break;
      }
      case 'undo':history(false);break;
      case 'redo':history(true);break;
      case 'plus':zoom(1.2);break;
      case 'minus':zoom(1/1.2);break;
      case 'home':view={x:0,y:0,z:1};transform();break;
      case 'enter':enter(selected);break;
      case 'layout':update(()=>{view={x:0,y:0,z:1};StoryFlow.layout(f);});break;
      case 'start':update(()=>f.startId=b.id);break;
      case 'end':
        if(!b.ending&&(b.next||b.choices.length)&&!confirm('设为结局将断开出线，保留所有目标块。可以撤销。'))return;
        update(()=>{b.ending=!b.ending;b.next=null;b.choices=[];});break;
      case 'disconnect':update(()=>b.next=null);break;
      case 'branch':update(()=>branch(b,''));break;
      case 'removeEdge':update(()=>b.choices.splice(+e.target.closest('fieldset').dataset.edge,1));break;
      case 'copy':update(()=>copy(b));break;
      case 'delete':
        if(f.blocks.length===1)return toast('请至少保留一个剧情块');
        if(!confirm('删除此剧情块及其时间线？其他剧情块和原始素材都会保留。'))return;
        update(()=>{
          f.blocks=f.blocks.filter(x=>x!==b);
          for(const x of f.blocks){
            if(x.next===b.id)x.next=null;
            if(x.skip===b.id)delete x.skip;
            for(const edge of x.choices) if(edge.targetId===b.id)edge.targetId='';
          }
          if(f.startId===b.id)f.startId=f.blocks[0].id;
          selected=f.startId;
          SceneNodes.sync(storyData);
        });break;
      case 'add':update(()=>{
        const x=StoryFlow.block(chapter(),'剧情 '+(f.blocks.length+1));
        x.x=b.x+284;x.y=b.y;
        while(f.blocks.some(t=>Math.abs(t.x-x.x)<238&&Math.abs(t.y-x.y)<160)) x.y+=190;
        f.blocks.push(x);selected=x.id;
        const rect=$('mapCanvas').getBoundingClientRect();
        if(x.x*view.z+view.x>rect.width-240)view.x=rect.width-260-x.x*view.z;
        if(x.y*view.z+view.y>rect.height-160)view.y=rect.height-185-x.y*view.z;
      });break;
    }
  }
  function startDrag(e) {
    if(e.button!==0||e.target.closest('button,.map-tools')||wire)return;
    const el=e.target.closest('[data-block]'), b=el&&find(el.dataset.block);
    if(b) {
      selected=b.id;
      for(const card of $('mapCards').children) card.classList.toggle('chosen',card===el);
      inspector();lines();
    }
    const obj=b||view;
    drag={obj,el,x:e.clientX,y:e.clientY,left:obj.x,top:obj.y,pointer:e.pointerId};
  }
  function move(e) {
    if(!drag||e.pointerId!==drag.pointer)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved && Math.hypot(dx,dy)<4)return;
    if(!drag.moved){
      $('mapCanvas').setPointerCapture(e.pointerId);
      if(drag.el)drag.before=snapshot();
      drag.moved=true;
    }
    const scale=drag.el?view.z:1;
    drag.obj.x=drag.left+dx/scale;drag.obj.y=drag.top+dy/scale;
    if(!drag.el)return transform();
    drag.el.style.left=drag.obj.x+'px';drag.el.style.top=drag.obj.y+'px';lines();
  }
  function finish(e){
    if(drag?.pointer!==e.pointerId)return;
    if(drag.before)commit(drag.before);
    drag=null;
  }
  function cancel(){
    if(drag){drag.obj.x=drag.left;drag.obj.y=drag.top;drag=null;paint();}
  }
  return {open,back,timeline,timelineWrite,current,chapter};
})();
