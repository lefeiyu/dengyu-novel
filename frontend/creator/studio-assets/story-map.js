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
  const groups=()=>flow().groups||[];
  const group=id=>groups().find(g=>g.id===id);
  const owner=id=>groups().find(g=>g.blockIds.includes(id));
  let activeGroup=null, multi=new Set(), space=false, displayedEdges=[];
  const cardElements=()=>Array.from($('mapCards').children);
  function panel(show){
    $('mapProps').hidden=!show;
    root.classList.toggle('panel-closed',!show);
  }
  function menu(e,items){
    const box=$('mapMenu');
    box.replaceChildren(...items.map(([action,label])=>{
      const button=document.createElement('button');
      button.dataset.action=action;
      button.textContent=label;
      return button;
    }));
    box.hidden=false;
    box.style.left=Math.min(e.clientX,innerWidth-box.offsetWidth-8)+'px';
    box.style.top=Math.min(e.clientY,innerHeight-box.offsetHeight-8)+'px';
  }
  function context(e){
    const el=e.target.closest('[data-block]'),frame=e.target.closest('[data-group]');
    if(e.target.closest('button'))return;
    e.preventDefault();
    cancelLink();
    const editItems=[['clipboard','复制'],['cut','剪切'],['copy','快速复制'],['delete','删除']];
    if(frame){
      selectGroup(frame.dataset.group);
      return menu(e,[['renameGroup','重命名'],['fold',group(activeGroup).collapsed?'展开':'折叠'],['ungroup','解散分组'],...editItems]);
    }
    if(e.target.dataset.link!=null){
      selectLink(e);
      return menu(e,[['unlink','断开连接']]);
    }
    if(multi.size>1&&(!el||multi.has(el.dataset.block)))return menu(e,[['createGroup','创建剧情组'],...editItems]);
    if(!el){if(clipboard)menu(e,[['paste','粘贴']]);return;}
    select(el.dataset.block);
    if($('mapProps').hidden)return menu(e,[['enter','进入时间线'],...editItems]);
    $('mapProps').scrollTop=0;
    $('blockName').focus({preventScroll:true});
    $('blockName').select();
  }
  function markMany(ids){
    select(null);
    multi=new Set(ids);
    for(const card of cardElements())card.classList.toggle('chosen',multi.has(card.dataset.block));
    for(const frame of $('mapGroups').children)frame.classList.toggle('active',group(frame.dataset.group).blockIds.every(id=>multi.has(id)));
    inspector();
  }
  function selectGroup(id){
    select(null);
    activeGroup=id;
    for(const frame of $('mapGroups').children)frame.classList.toggle('active',frame.dataset.group===id);
    inspector();
  }
  function detach(ids){
    for(const g of groups())g.blockIds=g.blockIds.filter(id=>!ids.has(id));
    flow().groups=groups().filter(g=>g.blockIds.length);
    for(const g of groups())if(!g.blockIds.includes(g.anchorId))g.anchorId=g.blockIds[0];
  }
  function createGroup(){
    if(multi.size<2)return;
    if([...multi].some(owner))return toast('请先将已分组的剧情块移出原组');
    update(()=>{
      const blockIds=[...multi];
      const anchorId=blockIds.reduce((a,b)=>find(a).x<=find(b).x?a:b);
      activeGroup=uid();
      (flow().groups??=[]).push({id:activeGroup,name:'剧情组 '+(groups().length+1),blockIds,anchorId,collapsed:false});
      multi.clear();
      selected=null;
    });
  }
  // Expanded bounds follow actual member dimensions. The collapsed card shares
  // the saved world position of one member, so moving a group needs no second layout.
  function groupFrames(moving){
    const cards=new Map(cardElements().map(el=>[el.dataset.block,el]));
    const blocks=new Map(flow().blocks.map(b=>[b.id,b]));
    const proxies=new Map(),boxes=[];
    const layer=$('mapGroups');
    const existing=new Map(Array.from(layer.children,el=>[el.dataset.group,el]));
    const frames=[];
    for(const g of groups()){
      const members=g.blockIds.map(id=>blocks.get(id)).filter(Boolean);
      if(!members.length)continue;
      let x,y,w,h;
      if(g.collapsed){
        const anchor=blocks.get(g.anchorId)||members[0];
        x=anchor.x;y=anchor.y;w=216;h=92;
        for(const b of members)proxies.set(b.id,g.id);
        boxes.push({id:g.id,x,y,w,h});
      }else{
        x=Math.min(...members.map(b=>b.x))-24;
        y=Math.min(...members.map(b=>b.y))-50;
        w=Math.max(...members.map(b=>b.x+cards.get(b.id).offsetWidth))+32-x;
        h=Math.max(...members.map(b=>b.y+cards.get(b.id).offsetHeight))+22-y;
      }
      frames.push({g,members,x,y,w,h});
    }
    // Finish geometry reads before writing styles. Keep controls mounted while
    // dragging or committing a name edit on blur, so the next click still lands.
    for(const {g,members,x,y,w,h} of frames){
      let frame=existing.get(g.id);
      const reuse=moving&&frame;
      if(!frame){
        frame=document.createElement('div');
        frame.dataset.group=g.id;
        frame.className='map-group';
        frame.innerHTML=`<div class="group-title"><button data-action="fold"></button>
          <strong></strong><small></small></div><small></small>`;
        layer.append(frame);
      }
      existing.delete(g.id);
      Object.assign(frame.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px'});
      if(reuse)continue;
      frame.classList.toggle('stack',g.collapsed);
      frame.classList.toggle('active',activeGroup===g.id||g.blockIds.every(id=>multi.has(id)));
      const toggle=frame.querySelector('button');
      toggle.setAttribute('aria-expanded',String(!g.collapsed));
      toggle.setAttribute('aria-label',g.collapsed?'展开剧情组':'折叠剧情组');
      toggle.textContent=g.collapsed?'▸':'▾';
      frame.querySelector('strong').textContent=g.name;
      const count=frame.querySelector('.group-title small'),summary=frame.lastElementChild;
      count.hidden=g.collapsed;
      count.textContent=members.length+' 块';
      summary.hidden=!g.collapsed;
      if(g.collapsed){
        const branches=members.reduce((n,b)=>n+b.choices.filter(c=>blocks.has(c.targetId)).length,0);
        summary.textContent=members.length+' 个剧情块　·　'+branches+' 个分支';
      }
    }
    for(const stale of existing.values())stale.remove();
    return {proxies,boxes};
  }
  function dropMember(b,frames,event){
    const old=owner(b.id);
    const {clientX:x,clientY:y}=event;
    const dest=frames.find(({rect})=>x>=rect.left&&x<=rect.right&&y>=rect.top&&y<=rect.bottom);
    if(old?.id===dest?.id)return;
    detach(new Set([b.id]));
    if(dest)group(dest.id).blockIds.push(b.id);
  }
  function unlink(){
    const link=displayedEdges[selectedEdge];
    if(!link)return;
    const b=find(link.from);
    update(()=>{
      if(link.choiceIndex<0)b.next=null;
      else b.choices[link.choiceIndex].targetId='';
    });
  }
  function mount() {
    root=document.createElement('section');
    root.id='storyMap';
    root.hidden=true;
    root.innerHTML=`
      <header><button data-action="exit">‹ 作品管理</button><strong id="mapTitle"></strong>
        <select id="mapChapter" aria-label="切换章节"></select>
        <button data-action="chapter">＋ 章节</button><button data-action="rename">改章名</button><button data-action="regenWork" title="重新启动剧本生成：沿用上次参数重新生成这部作品">重新启动</button><button data-action="retryAi" id="mapAiRetryBtn" style="display:none">重试续跑</button><button class="danger" data-action="deleteWork" title="删除当前作品">删除作品</button>
        <span class="map-space"></span><span id="mapStatus" role="status"></span>
        <button data-action="undo" title="撤销 Ctrl / ⌘ Z">撤销</button>
        <button data-action="redo">重做</button><button data-action="preview">▷ 从头试玩</button>
        <button data-action="save">保存</button><button class="primary" data-action="add">＋ 剧情块</button>
      </header>
      <div class="map-body"><div id="mapCanvas">
        <div id="mapWorld"><div id="mapGroups"></div><svg id="mapWires"></svg><div id="mapCards"></div></div>
        <div class="map-tools"><button data-action="layout">自动布局</button>
          <button data-action="minus" aria-label="缩小">−</button><button data-action="home" id="mapZoom" aria-label="适应画布" title="适应画布"></button>
          <button data-action="plus" aria-label="放大">＋</button></div>
        <div id="mapHint"></div><div id="mapMarquee" hidden></div>
      </div><aside id="mapProps"><button data-action="closePanel" aria-label="关闭属性面板">×</button><div id="mapFields"></div></aside></div>
      <div id="mapMenu" hidden></div>`;
    document.body.append(root);
    $('mapChapter').onchange=e=>switchTo(e.target.value);
    root.onclick=click;
    root.onchange=edit;
    const canvas=$('mapCanvas');
    canvas.onpointerdown=startDrag;
    canvas.onpointermove=e=>{
      if(!drag)hoverLink(e);
      move(e);
    };
    canvas.addEventListener('pointerleave',()=>hoverLink());
    canvas.onpointerup=finish;
    canvas.onpointercancel=cancel;
    canvas.onlostpointercapture=e=>{if(drag?.pointer===e.pointerId&&drag.moved)cancel();};
    canvas.onpointerleave=e=>{if(drag?.pointer===e.pointerId&&!drag.moved)drag=null;};
    canvas.ondblclick=e=>{
      const el=e.target.closest('[data-block]');
      if(!suppressClick&&!space&&!e.shiftKey&&el&&!e.target.closest('button')) enter(el.dataset.block);
    };
    canvas.oncontextmenu=context;
    root.addEventListener('pointerdown',e=>{if(!e.target.closest('#mapMenu'))$('mapMenu').hidden=true;});
    window.addEventListener('keyup',e=>{held.delete(e.code);if(e.code==='Space')space=false;});
    window.addEventListener('blur',()=>{space=false;gesture=null;held.clear();cancel();});
    // Chromium exposes pinch as pixel-mode Ctrl+wheel. Safari supplies cumulative scale.
    let gesture=null;
    function zoomAt(e,factor){
      if(!Number.isFinite(e.clientX)||!Number.isFinite(e.clientY))return zoom(factor);
      const r=canvas.getBoundingClientRect();
      zoom(factor,e.clientX-r.left,e.clientY-r.top);
    }
    canvas.addEventListener('wheel',e=>{
      e.preventDefault();
      // WebKit may also send wheel events during a native gesture.
      if(gesture!==null||drag)return;
      const mode=e.deltaMode;
      const dx=e.deltaX*(mode===2?canvas.clientWidth:mode===1?16:1);
      const dy=e.deltaY*(mode===2?canvas.clientHeight:mode===1?16:1);
      if(e.ctrlKey||e.metaKey){
        // Trackpad pinch synthesizes Ctrl without a physical keydown.
        const pinch=mode===0&&e.ctrlKey&&!held.has('ControlLeft')&&!held.has('ControlRight');
        if(dy)zoomAt(e,Math.exp(-dy*(pinch ? .012 : .001)));
        return;
      }
      cancelAnimationFrame(fitFrame);
      view.x-=dx;
      view.y-=dy;
      transform();
    },{passive:false});
    canvas.addEventListener('gesturestart',e=>{
      e.preventDefault();
      gesture=drag?null:e.scale||1;
    });
    canvas.addEventListener('gesturechange',e=>{
      e.preventDefault();
      if(gesture===null||!(e.scale>0))return;
      zoomAt(e,(e.scale/gesture)**1.5);
      gesture=e.scale;
    });
    canvas.addEventListener('gestureend',e=>{e.preventDefault();gesture=null;});
    document.addEventListener('keydown',keydown,true);
  }
  function open() {
    if(!root) mount();
    clipboard=emptyDraft=null;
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
    if(typeof window!=='undefined'&&window.refreshStoryEditorAiActions)window.refreshStoryEditorAiActions();
  }
  function switchTo(id) {
    cancelAnimationFrame(fitFrame);
    cancelLink();
    if(activeChapterId && position.has(activeChapterId)) position.set(activeChapterId,{view,selected});
    activeChapterId=id;
    const last=position.get(id);
    selected=last?last.selected:flow().startId;
    view=last?.view||{x:0,y:0,z:1};
    undo=[];redo=[];wire=null;activeGroup=null;multi.clear();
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
    activeGroup=null;multi.clear();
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
    return structuredClone({flow:flow(),selected,activeGroup,multi,nodes:storyData.sceneNodes});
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
    selected=saved.selected;activeGroup=saved.activeGroup;multi=saved.multi;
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
    for(const card of [...cardElements(),...$('mapGroups').children]){
      if(card.hidden)continue;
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
  // Only compare distances when screen-space hit strokes overlap. Probe a
  // path in defs so the browser resolves stroke styles without painting it.
  const probe=document.createElementNS('http://www.w3.org/2000/svg','path');
  probe.setAttribute('stroke','black');
  probe.setAttribute('stroke-linecap','round');
  function nearestLink(e){
    const hits=document.elementsFromPoint(e.clientX,e.clientY)
      .filter(el=>el.matches('#mapWires>g>path[data-link]'));
    if(hits.length<2)return hits[0]?.dataset.link??e.target.dataset.link;
    if(!probe.isConnected)$('mapWires').querySelector('defs').append(probe);
    const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(hits[0].getScreenCTM().inverse());
    let best=hits[0],width=Infinity;
    for(const path of hits){
      probe.setAttribute('d',path.getAttribute('d'));
      let lo=0,hi=16/view.z;
      for(let i=0;i<9;i++){
        const mid=(lo+hi)/2;
        probe.setAttribute('stroke-width',mid);
        if(probe.isPointInStroke(point))hi=mid;
        else lo=mid;
      }
      if(hi<width){width=hi;best=path;}
    }
    return best.dataset.link;
  }
  function selectLink(e){
    const link=nearestLink(e);
    select(null);
    panel(false);
    selectedEdge=link;
    highlight();
  }
  function hoverLink(e){
    const id=e?.target.dataset.link!=null?nearestLink(e):null;
    const wires=$('mapWires');
    const old=wires.querySelector('path.hovered');
    if(old?.dataset.link===id)return;
    old?.classList.remove('hovered');
    if(id!=null)wires.querySelector(':scope > path[data-link="'+id+'"]')?.classList.add('hovered');
  }
  function highlight(){
    for(const path of $('mapWires').querySelectorAll(':scope > path[data-link]')){
      const hot=selectedEdge!==null?path.dataset.link===selectedEdge:path.dataset.source===selected;
      path.classList.toggle('hot',hot);
      path.setAttribute('marker-end',hot?'url(#mapActiveArrow)':'url(#mapArrow)');
    }
  }
  function lines(moving=false){
    cancelAnimationFrame(routeFrame);
    const blocks=flow().blocks,ids=new Set(blocks.map(b=>b.id)),links=[];
    const {proxies,boxes}=groupFrames(moving);
    const cards=blocks.map((b,index)=>{
      const el=$('mapCards').children[index];
      const rows=proxies.has(b.id)?null:el.querySelectorAll('.map-route');
      edges(b).forEach((edge,i)=>{
        if(ids.has(edge.targetId))links.push({from:b.id,to:edge.targetId,edgeId:edge.id,choiceIndex:i-Number(!!b.next),branch:!!b.choices.length,
          label:edge.text,option:i+1,
          row:!rows?undefined:b.choices.length?rows[i].offsetTop+rows[i].offsetHeight/2+el.clientTop:el.offsetHeight/2});
      });
      return {id:b.id,x:b.x,y:b.y,w:el.offsetWidth,h:el.offsetHeight};
    });
    const resolve=id=>proxies.get(id)??id;
    const visible=cards.filter(card=>!proxies.has(card.id)).concat(boxes);
    const external=links.filter(link=>!proxies.has(link.from)||resolve(link.from)!==resolve(link.to));
    const routes=StoryRouting.draw(visible,external,{resolve,history:routeHistory});
    displayedEdges=routes;
    const marker=(id,color)=>`<marker id="${id}" markerUnits="userSpaceOnUse" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="10" markerHeight="10" orient="auto"><path fill="${color}" d="M0 0 L10 5 L0 10Z"/></marker>`;
    $('mapWires').innerHTML='<defs>'+marker('mapArrow','#849bbe')+marker('mapActiveArrow','#2461df')+'</defs>'+
      routes.map(({from,to,d,branch,label,option,a,b},i)=>{
        if(!d)return '';
        const badge=branch&&a.dy?`<g class="route-badge" transform="translate(${a.x},${a.y+a.dy*12})"><circle r="9"/><text y="4">${option}</text></g>`:'';
        return `<g><path data-link="${i}" d="${d}"/></g><path data-link="${i}" data-source="${safe(from)}" data-target="${safe(to)}"
          data-ports="${a.side}-${b.side}" data-branch="${branch}" d="${d}"><title>${safe(label||'继续')}</title></path>${badge}`;
      }).join('');
    highlight();
    if(routes.some(r=>!r.d))$('mapHint').textContent='节点过近，请移开或使用自动布局';
    else hint();
  }
  function paint(keepPanel=false) {
    cancelLink();
    selectedEdge=null;
    $('mapMenu').hidden=true;
    if(selected)activeGroup=null;
    if(activeGroup&&!group(activeGroup))activeGroup=null;
    const hidden=new Set(groups().filter(g=>g.collapsed).flatMap(g=>g.blockIds));
    if(hidden.has(selected))selected=null;
    $('mapCards').innerHTML=flow().blocks.map(b=>{
      const status=b.id===flow().startId?'起点':'剧情';
      const t=b.timeline;
      return `<article ${hidden.has(b.id)?'hidden':''} data-block="${safe(b.id)}" style="left:${Number(b.x)}px;top:${Number(b.y)}px"
        class="${selected===b.id?'focused':''} ${wire===b.id||multi.has(b.id)?'chosen':''}">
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
    $('mapHint').classList.toggle('with-groups',groups().length>0);
    $('mapHint').textContent=wire?'单击另一块连接 · 点空白取消':'单击连线 · 双击时间线 · 拖动平移 · Shift 拖动框选';
  }
  function select(id,source=false){
    cancelLink();
    selectedEdge=null;
    activeGroup=null;multi.clear();
    for(const frame of $('mapGroups').children)frame.classList.remove('active');
    selected=id;
    wire=source?id:null;
    for(const card of cardElements()){
      card.classList.toggle('focused',card.dataset.block===id);
      card.classList.toggle('chosen',card.dataset.block===wire);
    }
    hint();inspector();highlight();
  }
  function inspector(){
    const b=current();
    const panel=$('mapFields'),g=group(activeGroup);
    if(g){
      panel.innerHTML=`<small>剧情组</small>
        <label>名称<input id="groupName" maxlength="100" value="${safe(g.name)}"></label>
        <p>${g.blockIds.length} 个剧情块</p>
        <button data-action="fold">${g.collapsed?'展开':'折叠'}</button>
        <button data-action="ungroup">解散分组</button>`;
      return;
    }
    if(!b){panel.textContent=multi.size?'已选 '+multi.size+' 个剧情块':'';return;}
    const connected=new Set(edges(b).map(edge=>edge.targetId));
    const targets=(value)=>'<option value="">未连接</option>'+flow().blocks.filter(x=>x.id===value||(x.id!==b.id&&!connected.has(x.id))).map(x=>
      `<option value="${safe(x.id)}" ${value===x.id?'selected':''}>${safe(x.name)}</option>`).join('');
    const fields=[['conditions','requiresFlags','需要'],['conditions','forbiddenFlags','禁止'],
      ['effects','setFlags','设置'],['effects','clearFlags','清除']];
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
      <hr><button data-action="copy">快速复制</button>
      <button data-action="delete" class="danger">删除剧情块</button>`;
  }
  function edit(e) {
    const el=e.target,b=current();
    if(el.id==='groupName')update(()=>{const g=group(activeGroup);g.name=el.value=el.value.trim()||g.name;},true);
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
    if(selected!==id||find(source.id)!==source||!canLink(source,id))return;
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
  let clipboard=null,emptyDraft=null;
  function selection(){
    if(activeGroup)return new Set(group(activeGroup).blockIds);
    if(multi.size)return new Set(multi);
    return new Set(current()?[selected]:[]);
  }
  function paste(data){
    const {blocks,groups:copies,objects,startId}=StoryCommands.instantiate(data,chapter());
    update(()=>{
      // Replace only the untouched placeholder made by a previous select-all delete.
      if(emptyDraft&&flow().blocks.length===1&&JSON.stringify(flow().blocks[0])===emptyDraft){
        flow().blocks=[];
        flow().startId=startId;
      }
      flow().blocks.push(...blocks);
      if(copies.length)(flow().groups??=[]).push(...copies);
      if(objects.length)(storyData.sceneNodes??=[]).push(...objects);
      const singleGroup=copies.length===1&&copies[0].blockIds.length===blocks.length;
      selected=blocks.length===1&&!singleGroup?blocks[0].id:null;
      activeGroup=singleGroup?copies[0].id:null;
      multi=selected||activeGroup?new Set():new Set(blocks.map(b=>b.id));
    });
  }
  function remove(ids){
    const f=flow();
    update(()=>{
      const start=find(f.startId);
      detach(ids);
      f.blocks=f.blocks.filter(b=>!ids.has(b.id));
      if(!f.blocks.length){
        const blank=StoryFlow.block(chapter(),'剧情 1');
        blank.x=start.x;blank.y=start.y;
        f.blocks.push(blank);
        emptyDraft=JSON.stringify(blank);
      }
      if(ids.has(f.startId)){
        const candidates=[start.next,...start.choices.map(e=>e.targetId)].map(find);
        f.startId=(candidates.find(b=>b?.timeline.nodes.length)||f.blocks.find(b=>b.timeline.nodes.length)||f.blocks[0]).id;
      }
      for(const b of f.blocks){
        if(ids.has(b.next))b.next=null;
        if(ids.has(b.skip))delete b.skip;
        for(const edge of b.choices)if(ids.has(edge.targetId))edge.targetId='';
      }
      multi.clear();activeGroup=null;selected=null;
      SceneNodes.sync(storyData);
    });
  }
  // Return false when the active selection cannot handle a command.
  function command(action){
    if(!action||(drag&&action!=='cancel'))return false;
    const ids=selection();
    switch(action){
      case 'pan':space=true;break;
      case 'cancel':
        if(!drag&&!pending&&!wire&&!ids.size&&selectedEdge==null&&$('mapMenu').hidden)return false;
        if(drag){cancel();suppressClick=true;}
        select(null);break;
      case 'all':markMany(flow().blocks.map(b=>b.id));break;
      case 'clipboard':case 'copy':case 'cut':case 'delete':{
        if(action==='delete'&&selectedEdge!=null){unlink();break;}
        if(!ids.size)return false;
        const deleting=action==='cut'||action==='delete';
        if(deleting&&ids.size>=5&&!confirm('将移除选中的 '+ids.size+' 个剧情块及其时间线，是否继续？可撤销。'))break;
        if(action!=='delete'){
          const data=StoryCommands.capture(flow(),ids,storyData.sceneNodes);
          if(action==='copy'){paste(data);break;}
          clipboard=data;
          toast((deleting?'已剪切 ':'已复制 ')+ids.size+' 个剧情块');
        }
        if(deleting)remove(ids);
        break;
      }
      case 'paste':if(!clipboard)return false;paste(clipboard);break;
      case 'createGroup':
        if(multi.size<2)return false;
        createGroup();break;
      case 'ungroup':
        if(!activeGroup)return false;
        update(()=>{flow().groups=groups().filter(g=>g.id!==activeGroup);activeGroup=null;});break;
      case 'unlink':if(selectedEdge==null)return false;unlink();break;
      case 'undo':case 'redo':
        if(!(action==='undo'?undo:redo).length)return false;
        history(action==='redo');break;
      case 'save':if(pending)finishLink();else write();break;
      default:return false;
    }
    $('mapMenu').hidden=true;
    return true;
  }
  function keydown(e){
    if(e.key==='Control')held.add(e.code);
    if(root.hidden||$('storyPreviewBackdrop').classList.contains('show'))return;
    if(e.target!==document.body&&!root.contains(e.target))return;
    const dialogs=document.querySelectorAll('dialog[open],[aria-modal=true]:not([hidden]):not([aria-hidden=true])');
    if(Array.from(dialogs).some(el=>el.getClientRects().length))return;
    const action=StoryCommands.shortcut(e);
    if(!action)return;
    if(e.repeat&&!['undo','redo','pan'].includes(action)){
      if(held.has(e.code))e.preventDefault();
      return;
    }
    if(command(action)){
      held.add(e.code);
      e.preventDefault();
      e.stopPropagation();
    }
  }
  const held=new Set();
  async function click(e){
    const action=e.target.closest('[data-action]')?.dataset.action;
    const id=e.target.closest('[data-block]')?.dataset.block;
    if(suppressClick&&e.target.closest('#mapCanvas'))return;
    $('mapMenu').hidden=true;
    const frame=e.target.closest('[data-group]');
    if(frame){selectGroup(frame.dataset.group);panel(true);}
    if(frame&&!action)return;
    if(action==='closePanel'){panel(false);return;}
    if(id&&e.shiftKey&&!action){
      const ids=new Set(multi);
      if(wire)ids.add(wire);
      if(ids.has(id))ids.delete(id);else ids.add(id);
      markMany(ids);
      return;
    }
    // A different click confirms the previous target, even before the timer expires.
    if(pending)finishLink();
    const b=current(), f=flow();
    if(e.target.dataset.link!=null){
      selectLink(e);
      return;
    }
    if(action==='add'||action==='append')multi.clear();
    if(action==='append'){add(find(id),true);return;}
    if(id){
      if(e.detail>1)return;
      panel(true);
      $('mapProps').scrollTop=0;
      if(!wire)return select(id,!find(id).ending);
      if(id===wire)return;
      select(id);
      if(!canLink(b,id))return;
      // Keep the card DOM stable until the second click can become a double-click.
      pending={source:b,id,timer:setTimeout(finishLink,420)};
      return;
    }
    if(!action&&e.target.closest('#mapCanvas')&&!e.target.closest('.map-tools')){select(null);panel(false);}
    if(command(action))return;
    switch(action) {
      case 'renameGroup':{
        const g=group(activeGroup),name=prompt('分组名称',g.name)?.trim();
        if(name)update(()=>g.name=name.slice(0,100));
        break;
      }
      case 'fold':update(()=>{const g=group(activeGroup);g.collapsed=!g.collapsed;});break;
      case 'exit':
        if($('mapStatus').textContent==='未保存' && !await write()) return;
        await storyWrite.catch(()=>{});
        if($('mapStatus').textContent==='未保存') return;
        root.hidden=true; document.body.classList.remove('editing-story');page('作品管理');break;
      case 'preview':
        try { StoryFlow.check(f);await launchCurrentPreview(); }catch(err){toast(err.message);}break;
      case 'chapter':{
        const title=prompt('新章节名称')?.trim();if(!title)return;
        const c={id:uid(),title,nodes:[]};StoryFlow.unpack(c);
        storyData.chapters.push(c);switchTo(c.id);write();break;
      }
      case 'regenWork':if(window.regenerateCurrentStoryWork)await window.regenerateCurrentStoryWork();return;
      case 'retryAi':if(window.retryCurrentStoryWork)await window.retryCurrentStoryWork();return;
      case 'deleteWork':if(window.deleteCurrentStoryWork)await window.deleteCurrentStoryWork();return;
      case 'rename':{
        const title=prompt('章节名称',chapter().title)?.trim();if(!title)return;
        chapter().title=title;for(const x of f.blocks)x.timeline.title=title;
        $('mapChapter').selectedOptions[0].textContent=title;write();break;
      }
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
      case 'add':add(b||find(f.startId),false);break;
    }
  }
  const dragThreshold=4; // CSS pixels, independent of the world zoom.
  function startDrag(e) {
    if(drag||![0,1].includes(e.button))return;
    suppressClick=false;
    if(e.target.closest('button,.map-tools'))return;
    const pan=space||e.button===1;
    hoverLink();
    const card=e.target.closest('[data-block]');
    const frame=e.target.closest('[data-group]');
    if(pending&&card?.dataset.block===pending.id)cancelLink();
    cancelAnimationFrame(fitFrame);
    // Lock the gesture on press. Crossing a card or releasing Shift cannot
    // convert a running pan into a selection or a selection into a move.
    let kind='pan';
    if(pan)e.preventDefault();
    else if(card)kind=multi.size>1&&multi.has(card.dataset.block)?'batch':'card';
    else if(frame)kind='group';
    else if(e.shiftKey)kind='box';
    drag={kind,x:e.clientX,y:e.clientY,pointer:e.pointerId,origin:{...view},
      id:card?.dataset.block??frame?.dataset.group,forcedPan:pan};
  }
  function marquee(e){
    const r=$('mapCanvas').getBoundingClientRect();
    const left=Math.min(drag.x,e.clientX),top=Math.min(drag.y,e.clientY);
    const right=Math.max(drag.x,e.clientX),bottom=Math.max(drag.y,e.clientY);
    const box=$('mapMarquee');
    box.hidden=false;
    Object.assign(box.style,{left:left-r.left+'px',top:top-r.top+'px',width:right-left+'px',height:bottom-top+'px'});
    const ids=new Set(drag.base);
    for(const el of cardElements()){
      if(el.hidden)continue;
      const rect=el.getBoundingClientRect();
      if(rect.left<right&&rect.right>left&&rect.top<bottom&&rect.bottom>top)ids.add(el.dataset.block);
      el.classList.toggle('chosen',ids.has(el.dataset.block));
    }
    multi=ids;
  }
  function move(e) {
    if(!drag||e.pointerId!==drag.pointer)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved&&Math.hypot(dx,dy)<dragThreshold)return;
    if(!drag.moved){
      cancelLink();
      $('mapCanvas').setPointerCapture(e.pointerId);
      drag.moved=true;
      $('mapCanvas').dataset.drag=drag.kind;
      if(drag.kind==='box'){
        drag.base=[...multi];
        if(wire)drag.base.push(wire);
        select(null);
      }else if(drag.kind!=='pan'){
        if(drag.kind==='card')select(drag.id);
        if(drag.kind==='group')selectGroup(drag.id);
        drag.before=snapshot();
        const ids=selection();
        drag.members=cardElements().filter(el=>ids.has(el.dataset.block)).map(el=>{
          const b=find(el.dataset.block);
          return {el,b,x:b.x,y:b.y};
        });
        // Use the pre-drag bounds for drop detection, not the growing live frame.
        if(drag.kind==='card')drag.frames=Array.from($('mapGroups').children,el=>({
          id:el.dataset.group,rect:el.getBoundingClientRect()
        }));
      }
    }
    if(drag.kind==='box')return marquee(e);
    if(drag.kind==='pan'){
      view.x=drag.origin.x+dx;view.y=drag.origin.y+dy;
      return transform();
    }
    for(const {el,b,x,y} of drag.members){
      b.x=x+dx/view.z;b.y=y+dy/view.z;
      el.style.left=b.x+'px';el.style.top=b.y+'px';
    }
    cancelAnimationFrame(routeFrame);
    routeFrame=requestAnimationFrame(()=>lines(true));
  }
  function finish(e){
    if(drag?.pointer!==e.pointerId)return;
    delete $('mapCanvas').dataset.drag;
    suppressClick=drag.moved||drag.forcedPan;
    if(drag.moved&&drag.kind==='box'){
      $('mapMarquee').hidden=true;
      inspector();
    }
    if(drag.before){
      if(drag.kind==='card')dropMember(find(drag.id),drag.frames,e);
      commit(drag.before);
    }
    drag=null;
  }
  function cancel(){
    if(!drag)return;
    delete $('mapCanvas').dataset.drag;
    suppressClick=true;
    if(!drag.moved){drag=null;return;}
    if(drag.kind==='pan'){Object.assign(view,drag.origin);transform();}
    if(drag.kind==='box'){$('mapMarquee').hidden=true;multi=new Set(drag.base);}
    for(const {b,x,y} of drag.members||[]){b.x=x;b.y=y;}
    drag=null;
    paint();
  }
  function closeEditor(){if(root){root.hidden=true;}if(typeof document!=='undefined')document.body.classList.remove('editing-story');}
  return {open,back,timeline,timelineWrite,current,chapter,close:closeEditor};
})();
