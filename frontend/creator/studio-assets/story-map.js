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
  let fitFrame,pending,suppressClick=false;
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
          <button data-action="minus" aria-label="缩小">−</button><button data-action="home" id="mapZoom" aria-label="适应画布" title="适应画布"></button>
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
    canvas.oncontextmenu=e=>{
      const el=e.target.closest('[data-block]');
      if(!el||e.target.closest('button'))return;
      e.preventDefault();
      select(el.dataset.block);
      $('mapProps').scrollTop=0;
      $('blockName').focus({preventScroll:true});
      $('blockName').select();
    };
    // Chromium exposes pinch as pixel-mode Ctrl+wheel. Safari supplies cumulative scale.
    let gesture=null;
    function zoomAt(e,factor){
      const r=canvas.getBoundingClientRect();
      zoom(factor,e.clientX-r.left,e.clientY-r.top);
    }
    canvas.onwheel=e=>{
      e.preventDefault();
      const pinch=e.ctrlKey&&e.deltaMode===0;
      if(pinch&&gesture!==null)return;
      zoomAt(e,Math.exp(-e.deltaY*(pinch ? .012 : .001)));
    };
    canvas.addEventListener('gesturestart',e=>{
      e.preventDefault();
      gesture=e.scale||1;
    });
    canvas.addEventListener('gesturechange',e=>{
      e.preventDefault();
      if(gesture===null||!(e.scale>0))return;
      zoomAt(e,(e.scale/gesture)**1.5);
      gesture=e.scale;
    });
    canvas.addEventListener('gestureend',e=>{e.preventDefault();gesture=null;});
    document.addEventListener('keydown',e=>{
      if(root.hidden||$('storyPreviewBackdrop').classList.contains('show')||e.target.matches('input,textarea,select')) return;
      if(e.key==='Escape')select(null);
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
    routeHistory.clear();
    wire=null;
    selected=null;
    $('mapStatus').textContent='';
    opened=null;
    for(const c of storyData.chapters) StoryFlow.unpack(c);
    document.body.classList.add('editing-story');
    root.hidden=false;
    switchTo(activeChapterId);
  }
  function switchTo(id) {
    cancelAnimationFrame(fitFrame);
    cancelLink();
    if(activeChapterId && position.has(activeChapterId)) position.set(activeChapterId,{view,selected});
    activeChapterId=id;
    const last=position.get(id);
    selected=last?last.selected:flow().startId;
    view=last?.view||{x:0,y:0,z:1};
    undo=[];redo=[];wire=null;
    $('mapTitle').textContent=activeStoryWork.title+'  /  剧情导图';
    $('mapChapter').replaceChildren(...storyData.chapters.map(c=>new Option(c.title,c.id)));
    $('mapChapter').value=id;
    paint();
    transform();
    position.set(id,{view,selected});
  }
  function enter(id) {
    cancelLink();
    cancelAnimationFrame(fitFrame);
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
    $('mapZoom').textContent='适应画布 · '+Math.round(view.z*100)+'%';
    $('mapCanvas').style.backgroundPosition=view.x+'px '+view.y+'px';
  }
  function zoom(f,x=$('mapCanvas').clientWidth/2,y=$('mapCanvas').clientHeight/2){
    cancelAnimationFrame(fitFrame);
    const z=Math.max(Math.min(.25,view.z),Math.min(2,view.z*f));
    view.x=x-(x-view.x)*z/view.z;
    view.y=y-(y-view.y)*z/view.z;
    view.z=z;transform();
  }
  // Measure unscaled cards including variable-height choice rows and the right port.
  function bounds(){
    const canvas=$('mapCanvas');
    let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
    for(const card of $('mapCards').children){
      left=Math.min(left,card.offsetLeft);
      top=Math.min(top,card.offsetTop);
      right=Math.max(right,card.offsetLeft+card.offsetWidth+14);
      bottom=Math.max(bottom,card.offsetTop+card.offsetHeight);
    }
    const wires=$('mapWires').getBBox();
    if(wires.width){
      left=Math.min(left,wires.x);
      right=Math.max(right,wires.x+wires.width);
      top=Math.min(top,wires.y);
      bottom=Math.max(bottom,wires.y+wires.height);
    }
    const y=$('mapHint').offsetHeight+28;
    const w=Math.max(1,canvas.clientWidth-48);
    const h=Math.max(1,canvas.clientHeight-y-root.querySelector('.map-tools').offsetHeight-28);
    const z=Math.min(1,w/(right-left),h/(bottom-top));
    return {z,x:24+(w-(right+left)*z)/2,y:y+(h-(bottom+top)*z)/2};
  }
  // Only the explicit fit control may derive the viewport from story geometry.
  function fit(){
    const target=bounds();
    cancelAnimationFrame(fitFrame);
    if(matchMedia('(prefers-reduced-motion: reduce)').matches){
      view=target;
      transform();
      return;
    }
    const start={...view},time=performance.now();
    function frame(now){
      const t=Math.min(1,Math.max(0,(now-time)/260));
      for(const key of ['x','y','z'])view[key]=start[key]+(target[key]-start[key])*(1-(1-t)**3);
      transform();
      if(t<1)fitFrame=requestAnimationFrame(frame);
    }
    fitFrame=requestAnimationFrame(frame);
  }
  function edges(b){
    return [...(b.next?[{targetId:b.next,text:b.choices.length?'无可用选项时':'继续'}]:[]),...b.choices];
  }
  let selectedEdge=null,routeFrame;
  const routeHistory=new Map();
  function highlight(){
    for(const path of $('mapWires').querySelectorAll(':scope > path[data-link]')){
      const hot=selectedEdge!==null?path.dataset.link===selectedEdge:path.dataset.source===selected;
      path.classList.toggle('hot',hot);
      path.setAttribute('marker-end',hot?'url(#mapActiveArrow)':'url(#mapArrow)');
    }
  }
  function lines(){
    cancelAnimationFrame(routeFrame);
    const blocks=flow().blocks,ids=new Set(blocks.map(b=>b.id)),links=[];
    const cards=blocks.map((b,index)=>{
      const el=$('mapCards').children[index];
      const rows=el.querySelectorAll('.map-route');
      edges(b).forEach((edge,i)=>{
        if(ids.has(edge.targetId))links.push({from:b.id,to:edge.targetId,edgeId:edge.id,branch:!!b.choices.length,
          label:edge.text,option:i+1,
          row:b.choices.length?rows[i].offsetTop+rows[i].offsetHeight/2+el.clientTop:el.offsetHeight/2});
      });
      return {id:b.id,x:b.x,y:b.y,w:el.offsetWidth,h:el.offsetHeight};
    });
    const routes=StoryRouting.draw(cards,links,{history:routeHistory});
    const marker=(id,color)=>`<marker id="${id}" markerUnits="userSpaceOnUse" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="10" markerHeight="10" orient="auto"><path fill="${color}" d="M0 0 L10 5 L0 10Z"/></marker>`;
    $('mapWires').innerHTML='<defs>'+marker('mapArrow','#849bbe')+marker('mapActiveArrow','#2461df')+'</defs>'+
      routes.map(({from,d,branch,label,option,a,b},i)=>{
        if(!d)return '';
        const badge=branch&&a.dy?`<g class="route-badge" transform="translate(${a.x},${a.y+a.dy*12})"><circle r="9"/><text y="4">${option}</text></g>`:'';
        return `<g><path data-link="${i}" d="${d}"/></g><path data-link="${i}" data-source="${safe(from)}"
          data-ports="${a.side}-${b.side}" data-branch="${branch}" d="${d}"><title>${safe(label||'继续')}</title></path>${badge}`;
      }).join('');
    highlight();
    if(routes.some(r=>!r.d))$('mapHint').textContent='节点过近，请移开或使用自动布局';
    else hint();
  }
  function paint(keepPanel=false) {
    cancelLink();
    selectedEdge=null;
    $('mapCards').innerHTML=flow().blocks.map(b=>{
      const status=b.id===flow().startId?'起点':'剧情';
      const t=b.timeline;
      return `<article data-block="${safe(b.id)}" style="left:${Number(b.x)}px;top:${Number(b.y)}px"
        class="${wire===b.id?'chosen':''}">
        <small>${status}${b.ending?' · 结局':''}　${t.timelineColumnCount} 幕</small>
        <strong>${safe(b.name)}</strong><p>${safe(t.nodes[0]?.text||'双击制作时间线')}</p>
        ${edges(b).map((e,i)=>`<div class="map-route">${b.choices.length?i+1+' · ':''}${safe(e.text||'未命名选项')}</div>`).join('')}
        ${b.ending?'':'<button data-action="append" title="新增后续剧情">＋</button>'}</article>`;
    }).join('');
    hint();
    for(const [key,stack] of [['undo',undo],['redo',redo]])
      root.querySelector('[data-action='+key+']').disabled=!stack.length;
    lines();if(!keepPanel) inspector();
  }
  function hint(){
    $('mapHint').textContent=wire?'单击另一块连接 · 点空白取消':'单击连线 · 右键设置 · 双击进入时间线';
  }
  function select(id,source=false){
    cancelLink();
    selectedEdge=null;
    selected=id;
    wire=source?id:null;
    for(const card of $('mapCards').children)card.classList.toggle('chosen',card.dataset.block===wire);
    hint();inspector();highlight();
  }
  function inspector(){
    const b=current();
    if(!b){$('mapProps').replaceChildren();return;}
    const connected=new Set(edges(b).map(edge=>edge.targetId));
    const targets=(value)=>'<option value="">未连接</option>'+flow().blocks.filter(x=>x.id===value||(x.id!==b.id&&!connected.has(x.id))).map(x=>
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
      },key!=='targetId');
    }
  }
  function option(b,targetId='') {
    return {id:uid(),text:'选项 '+(b.choices.length+1),targetId};
  }
  function branch(b,target){
    if(b.next&&!b.choices.length){b.choices.push(option(b,b.next));b.next=null;}
    b.choices.push(option(b,target));
  }
  function cancelLink(){
    clearTimeout(pending?.timer);
    pending=null;
  }
  function finishLink(){
    const {source,id}=pending;
    cancelLink();
    if(wire!==source.id||!find(id)||!canLink(source,id))return;
    update(()=>connect(source,id));
  }
  function canLink(b,id){
    return !b.ending&&b.id!==id&&!edges(b).some(edge=>edge.targetId===id);
  }
  function connect(b,id){
    if(!b.next&&!b.choices.length)b.next=id;
    else branch(b,id);
  }
  function place(b,anchor){
    b.x=anchor.x+372;
    b.y=anchor.y;
    const height=x=>180+28*edges(x).length;
    for(const other of flow().blocks.filter(x=>Math.abs(x.x-b.x)<260).sort((a,b)=>a.y-b.y)){
      if(b.y<other.y+height(other)&&b.y+height(b)>other.y)b.y=other.y+height(other);
    }
    flow().blocks.push(b);
    selected=b.id;
  }
  function add(anchor,linked){
    update(()=>{
      const block=StoryFlow.block(chapter(),'剧情 '+(flow().blocks.length+1));
      if(linked)connect(anchor,block.id);
      place(block,anchor);
    });
  }
  function copy(b){
    const clone=structuredClone(b);
    clone.id=uid();clone.name+=' 副本';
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
    place(clone,b);
  }
  async function click(e){
    const action=e.target.closest('[data-action]')?.dataset.action;
    const id=e.target.closest('[data-block]')?.dataset.block;
    if(suppressClick&&e.target.closest('#mapCanvas')){suppressClick=false;return;}
    // A different click confirms the previous target, even before the timer expires.
    if(pending)finishLink();
    const b=current(), f=flow();
    if(e.target.dataset.link!=null){
      select(null);
      selectedEdge=e.target.dataset.link;
      highlight();
      return;
    }
    if(action==='append'){add(find(id),true);return;}
    if(id){
      if(e.detail>1)return;
      if(!wire)return select(id,!find(id).ending);
      if(!canLink(b,id))return;
      // Keep the card DOM stable until the second click can become a double-click.
      pending={source:b,id,timer:setTimeout(finishLink,420)};
      return;
    }
    if(!action&&e.target.closest('#mapCanvas')&&!e.target.closest('.map-tools'))select(null);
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
      case 'home':fit();break;
      case 'enter':enter(selected);break;
      case 'layout':update(()=>StoryFlow.layout(f));break;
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
      case 'add':add(b||find(f.startId),false);break;
    }
  }
  function startDrag(e) {
    suppressClick=false;
    if(pending&&e.target.closest('[data-block]')?.dataset.block===pending.id&&!e.target.closest('button'))cancelLink();
    if(e.button!==0||e.target.closest('button,.map-tools,[data-link]'))return;
    cancelAnimationFrame(fitFrame);
    const el=e.target.closest('[data-block]'), b=el&&find(el.dataset.block);
    const obj=b||view;
    drag={obj,el,x:e.clientX,y:e.clientY,left:obj.x,top:obj.y,pointer:e.pointerId};
  }
  function move(e) {
    if(!drag||e.pointerId!==drag.pointer)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved && Math.hypot(dx,dy)<4)return;
    if(!drag.moved){
      cancelLink();
      $('mapCanvas').setPointerCapture(e.pointerId);
      if(drag.el){
        select(drag.obj.id);
        drag.before=snapshot();
      }
      drag.moved=true;
    }
    const scale=drag.el?view.z:1;
    drag.obj.x=drag.left+dx/scale;drag.obj.y=drag.top+dy/scale;
    if(!drag.el)return transform();
    drag.el.style.left=drag.obj.x+'px';drag.el.style.top=drag.obj.y+'px';
    cancelAnimationFrame(routeFrame);
    routeFrame=requestAnimationFrame(lines);
  }
  function finish(e){
    if(drag?.pointer!==e.pointerId)return;
    suppressClick=drag.moved;
    if(drag.before)commit(drag.before);
    drag=null;
  }
  function cancel(){
    if(!drag)return;
    drag.obj.x=drag.left;
    drag.obj.y=drag.top;
    if(!drag.el)transform();
    drag=null;
    paint();
  }
  return {open,back,timeline,timelineWrite,current,chapter};
})();
