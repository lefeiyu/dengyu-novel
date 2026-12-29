// Editing commands for the existing timeline. Node IDs are graph edges,
// timeline columns are visual coordinates, and files are immutable library entries.
const Studio = (() => {
  const $ = id => document.getElementById(id);
  const url = (work, id) => API('/api/works/' + work + '/media/' + encodeURIComponent(id));
  const dialog = document.createElement('dialog');
  dialog.id = 'studioDialog';
  document.body.append(dialog);
  let pending, selected, currentNode;
  const chapter = () => activeChapter();
  const tracks = () => chapter().imageTracks;
  const current = () => tracks().find(t => t.id === selected);
  const frameFor = t => [...$('tsStage').querySelectorAll('.image-layer')].find(el => el.dataset.key === String(t.id));
  const trackKeys = [...Object.values(visualTracks),'cgTracks','effectTracks','bgmTracks','sfxTracks'];
  const label = n => n ? (n.title || nodeTypeName(n.type)) + ' · ' + (n.text || '').slice(0,24) : '未连接';
  const flagEnd = n => ['end','ending'].includes(n.type);
  function show(title, body) {
    timelineUI.stopPlay();
    dialog.innerHTML = `<header><strong>${title}</strong><button id="studioClose">关闭</button></header>${body}<p id="studioError" role="alert"></p>`;
    $('studioClose').onclick = () => dialog.close();
    dialog.showModal();
  }
  dialog.onclose = () => dialog.querySelectorAll('video').forEach(v => v.pause());
  function save() {
    storyData.manualEdits = true;
    renderStoryEditor();
    return persistStory(false).catch(err => toast('未能保存：' + err.message));
  }

  // Selection belongs to this browser. Never include it in a publication.
  const viewKey=()=> 'sf.studio.view.'+activeStoryWork.id;
  function readView() {
    try { return JSON.parse(localStorage.getItem(viewKey())) || {}; }
    catch { return {}; }
  }
  function restoreChapter() {
    const view=readView();
    const c=storyData.chapters.find(c=>c.id===view.chapter);
    if(c) activeChapterId=c.id;
  }
  function restore(id=activeChapterId) {
    const view=readView();
    selected=view.chapter===id?view.selected:null;
    const nodes=storyData.chapters.find(c=>c.id===id)?.nodes||[];
    const index=nodes.findIndex(n=>n.id===view.scene);
    if(view.chapter===id && index>=0) return timelineBeat(nodes[index],index);
    return view.chapter===id && Number.isInteger(view.col)?view.col:0;
  }
  function remember() {
    try {
      const col=timelineUI.selected();
      const scene=chapter().nodes.find((n,i)=>timelineBeat(n,i)===col)?.id;
      localStorage.setItem(viewKey(),JSON.stringify({chapter:activeChapterId,col,scene,selected}));
    } catch { /* Storage can be disabled; the story is saved independently. */ }
  }
  function order(c) {
    if(!c.nodes?.some(n=>n.timelineCol!=null)) return;
    c.nodes.forEach((n,i)=>n.timelineCol=timelineBeat(n,i));
    c.nodes.sort((a,b)=>a.timelineCol-b.timelineCol);
  }

  function insertAt(col) {
    const list = chapter().nodes;
    const indices = list.flatMap((n,i) => timelineBeat(n,i) === col ? [i] : []);
    if (!indices.length) return toast('空白幕请使用「＋ 添加」放置剧情');
    if (indices.length === 1) return insertAfter(indices[0]);
    show('选择插入位置', indices.map(i => `<button data-after="${i}">在 ${safe(label(list[i]))} 后插入</button>`).join(''));
    dialog.querySelectorAll('[data-after]').forEach(b => b.onclick = () => {
      dialog.close();
      insertAfter(+b.dataset.after);
    });
  }
  function insertAfter(index) {
    const {nodes} = chapter(), source = nodes[index];
    const branch = source.type === 'choice';
    const next = nodes[followingIndex(nodes,index)];
    show('插入分镜', `<p>插在「${safe(label(source))}」之后</p>
      ${branch ? '<label>仅修改这条分支<select id="insertPath"><option value="">请选择选项和目标</option></select></label>'
        : flagEnd(source) ? '<p>追加将把此结局改为旁白，保留文字并继续剧情。</p>'
        : '<p>顺序播放 → '+safe(next ? label(next) : '章节末尾')+'</p>'}
      <label>节点类型<select id="insertType"><option value="narration">旁白</option><option value="dialogue">角色对话</option>
      <option value="choice">互动选项</option><option value="end">结局</option></select></label>
      <p>保存后在当前画面点 ＋ 叠加图片，或从「添加」选择 CG 视频。</p>
      <button class="accent" id="insertContinue">编辑新节点</button>`);
    if (branch) source.choices.forEach((o,i) => {
      const target = nodes.find(n => n.id === o.targetId);
      $('insertPath').add(new Option(o.text+' → '+label(target), i));
    });
    $('insertContinue').onclick = () => {
      if (branch && !$('insertPath').value) return $('studioError').textContent = '请选择要插入的分支';
      const edge = branch ? source.choices[+$('insertPath').value] : null;
      if (edge && !nodes.some(n => n.id === edge.targetId)) return $('studioError').textContent='请先连接该选项的原目标';
      pending = {source,edge};
      dialog.close();
      addStoryNode($('insertType').value);
      const first=document.querySelector('[data-choice-target]');
      if($('insertType').value==='choice' && first) first.value=edge?.targetId||next?.id||'';
    };
  }

  // Splitting a beat keeps its original media on both halves. Otherwise
  // expand only clips spanning the insertion and shift later clips intact.
  function commitInsert(node) {
    const c = chapter(), {source,edge} = pending;
    const index = c.nodes.indexOf(source);
    const count = window.__tsCount(c);
    c.nodes.forEach((n,i) => n.timelineCol = timelineBeat(n,i));
    const col = source.timelineCol + 1;
    const split = c.nodes[index+1]?.timelineCol === col-1;
    const amount = split ? 2 : 1;
    c.nodes.slice(index+1).forEach(n => n.timelineCol += amount);
    for (const key of trackKeys) for (const t of c[key] || []) {
      const start = Number(t.startIndex || 0), length = Number(t.duration || 1);
      if (start >= col) t.startIndex = start + amount;
      else if (!['bgmTracks','sfxTracks'].includes(key) && start + length >= col + (split ? 0 : 1))
        t.duration = length + amount;
    }
    c.timelineColumnCount = count + amount;
    node.timelineCol = col;
    node.lane = source.lane ?? 0;
    if (flagEnd(source)) {
      source.type = 'narration';
      source.source_type='author_edited';
    }
    if (edge || source.nextId) {
      node.nextId = edge ? edge.targetId : source.nextId;
      node.branchOnly = true;
      if (edge) edge.targetId = node.id;
      else source.nextId = node.id;
    }
    c.nodes.splice(index+1,0,node);
    selected = null;
    if ($('tsStudio')?.classList.contains('on')) timelineUI.select(col);
  }

  function removeNode(id) {
    const c = chapter(), index = c.nodes.findIndex(n => n.id===id);
    if (index < 0) return false;
    const target = c.nodes[followingIndex(c.nodes,index)]?.id;
    const links = c.nodes.flatMap(n => [n,...(n.choices||[])]);
    if (!target && links.some(o => o.nextId===id || o.targetId===id)) {
      toast('该节点仍有分支指向，请先更改目标');
      return false;
    }
    for (const link of links) {
      if (link.targetId===id) link.targetId=target;
      if (link.nextId===id) link.nextId=target;
    }
    const count = window.__tsCount(c);
    c.nodes.forEach((n,i) => n.timelineCol = timelineBeat(n,i));
    const col = c.nodes.splice(index,1)[0].timelineCol;
    if (!c.nodes.some(n => n.timelineCol===col)) {
      c.nodes.forEach(n => { if(n.timelineCol>col) n.timelineCol--; });
      for (const key of trackKeys) if(c[key]) c[key]=c[key].filter(t => {
        const start=Number(t.startIndex||0), length=Number(t.duration||1);
        if(start>col) t.startIndex=start-1;
        else if(start+length>col) {
          if(length===1 || key==='bgmTracks' || key==='sfxTracks') return false;
          t.duration=length-1;
        }
        return true;
      });
      c.timelineColumnCount=Math.max(1,count-1);
    }
    storyData.manualEdits=true;
    return true;
  }

  function sceneItems(c,col) {
    const root=$('sceneItems'), stage=$('tsStage');
    root.replaceChildren();
    stage.querySelector('.on-canvas')?.remove();
    const actions=new Map();
    for(const [kind,title] of [['background','背景'],['character','人物'],['image','图片']]){
      const items=activeTracks(c[visualTracks[kind]]||[],col);
      if(!items.length && kind==='image')continue;
      const section=document.createElement('section');
      const head=document.createElement('small');
      head.textContent=title;
      section.append(head);
      for(const t of items){
        const actor=kind==='character'?charactersOfWork().find(a=>String(a.id)===String(t.assetId)):null;
        const scene=kind==='background'?storyScenes.find(a=>String(a.id)===String(t.assetId)):null;
        const name=actor?.name||scene?.name||t.name||title;
        const src=actor?.portrait||resolveSceneUrl(scene)||(kind==='image'?url(activeStoryWork.id,t.assetId):'');
        const row=document.createElement('div');
        row.className='scene-row';
        const edit=document.createElement('button');
        edit.title='编辑'+name;
        edit.textContent=name+(t.hidden?'（已隐藏）':'');
        if(src){
          const thumb=new Image();
          thumb.src=src;
          thumb.alt='';
          edit.prepend(thumb);
        }
        edit.onclick=()=>{timelineUI.stopPlay();openMediaTrackModal(kind,t.id);};
        const plus=document.createElement('button');
        plus.dataset.overlay=kind;
        plus.textContent='＋';
        plus.title='在「'+name+'」上添加图片';
        plus.setAttribute('aria-label',plus.title);
        const target=kind==='character'?[...stage.querySelectorAll('.ts-char')].find(el=>el.dataset.track===String(t.assetId)):
          kind==='background'?stage.querySelector('.ts-bg img'):frameFor(t);
        if(target && kind!=='image')actions.set(target,{edit,t,name});
        plus.onclick=()=>addImage(t,name,target?.classList.contains('ts-char')?{x:parseFloat(target.style.left),y:46}:null);
        row.append(edit,plus);
        section.append(row);
      }
      if(!items.length){
        const add=document.createElement('button');
        add.textContent='＋ 添加'+title;
        add.onclick=()=>{timelineUI.stopPlay();openMediaTrackModal(kind,null,col,0);};
        section.append(add);
      }
      root.append(section);
    }
    stage.onclick=e=>{
      if(e.target.closest('.on-canvas'))return;
      stage.querySelector('.on-canvas')?.remove();
      const action=actions.get(e.target.closest('.ts-char,.ts-bg img'));
      if(!action)return;
      if(selected)select(null);
      NodePanel.pick(action.t);
      timelineUI.stopPlay();
      const rect=stage.getBoundingClientRect(),x=e.clientX-rect.left,y=e.clientY-rect.top;
      const tools=document.createElement('div');
      tools.className='on-canvas';
      const edit=document.createElement('button'), plus=document.createElement('button');
      edit.textContent=action.name;
      edit.title='编辑属性';
      edit.onclick=()=>{tools.remove();action.edit.click();};
      plus.textContent='＋ 加图片';
      plus.onclick=()=>{
        tools.remove();
        addImage(action.t,action.name,{x:x*100/rect.width,y:y*100/rect.height});
      };
      tools.append(edit,plus);
      stage.append(tools);
      tools.style.left=Math.max(4,Math.min(x,rect.width-tools.offsetWidth-5))+'px';
      tools.style.top=Math.max(4,y-tools.offsetHeight-5)+'px';
    };
    const node= c.nodes.find((n,i)=>timelineBeat(n,i)===col);
    $('tsStudio').querySelector('[data-ts=edit]').textContent=node?'编辑剧情':'＋ 添加剧情';
  }

  function addImage(base,name,point) {
    const col=timelineUI.selected();
    const duration=base?Math.max(1,Number(base.startIndex||0)+Number(base.duration||1)-col):1;
    return pickMedia({duration,name,point});
  }
  const video=()=>pickMedia({videoOnly:true});
  async function pickMedia({replace=null,videoOnly=false,duration=1,name,point}={}) {
    if (LOCAL_MODE) return toast('请通过 FastAPI 服务添加素材');
    const work=activeStoryWork.id, col=timelineUI.selected();
    const path='/api/works/'+work+'/media';
    const nodes=chapter().nodes.filter((n,i)=>timelineBeat(n,i)===col);
    if(videoOnly&&!nodes.length)return toast('请先给当前幕添加剧情');
    const heading=videoOnly?'CG 视频':replace?'替换图片':name?'叠加图片 · '+safe(name):'添加图片元素';
    show(heading,`
      <p>第 ${col+1} 幕${!videoOnly&&!replace&&duration>1?' 至第 '+(col+duration)+' 幕 · 添加后可独立调整范围':''}</p>
      <label class="import-file">＋ ${videoOnly?'选择本地视频':'选择本地图片'}<input id="importAsset" type="file" multiple accept="${videoOnly?'.mp4,.webm':'.png,.jpg,.jpeg,.webp'}"></label>
      <p>${videoOnly?'MP4、WebM（200 MB）':'PNG、JPEG、WebP（25 MB）'} · 也可复用本作品已上传的文件</p>
      <label id="videoTargetLabel">视频播放节点<select id="videoTarget"></select></label>
      <div id="assetGrid"></div>`);
    nodes.forEach(n=>$('videoTarget').add(new Option(label(n),n.id)));
    $('videoTargetLabel').hidden=!videoOnly || nodes.length<2;
    const grid=$('assetGrid');
    $('importAsset').disabled=true;
    function card(item,prepend=false) {
      if (item.video!==videoOnly) return;
      const el=document.createElement('article');
      const media=document.createElement(item.video?'video':'img');
      media.src=url(work,item.id);
      if(item.video) { media.controls=true; media.preload='metadata'; }
      const name=document.createElement('small');
      name.textContent=item.name;
      const use=document.createElement('button');
      use.textContent=replace?'替换图片':item.video?'使用此视频':'添加为图层';
      use.onclick=async()=>{
        if(item.video){
          const n=nodes.find(t=>String(t.id)===$('videoTarget').value);
          if(!n) return $('studioError').textContent='请先在该幕添加剧情节点';
          if(!media.videoWidth || !Number.isFinite(media.duration)) return $('studioError').textContent='视频未就绪，请先预览并确认浏览器支持此编码';
          n.videoId=item.id;
          n.source_type='author_edited';
        }else{
          try { await media.decode(); } catch { return $('studioError').textContent='无法解码该图片'; }
          const stage=$('tsStage');
          const ratio=(media.naturalWidth/media.naturalHeight)/(stage.clientWidth/stage.clientHeight);
          const t=replace || {id:makeId('layer'),startIndex:col,duration,x:point?.x??50,y:point?.y??50,
            width:Math.min(50,50*ratio),height:Math.min(50,50/ratio),angle:0,opacity:100,locked:true,
            zIndex:Math.max(0,...tracks().map(a=>a.zIndex))+1,lane:0};
          t.assetId=item.id;
          t.name=item.name;
          if(!replace) { tracks().push(t); TimelineLanes.place(chapter(),t); }
          selected=t.id;
        }
        dialog.close();
        await save();
      };
      el.append(media,name,use);
      prepend?grid.prepend(el):grid.append(el);
    }
    try {
      const list=await apiFetch(path);
      list.forEach(item=>card(item));
    } catch(e) { return $('studioError').textContent=e.message; }
    $('importAsset').disabled=false;
    $('importAsset').onchange=async e=>{
      const input=e.target;
      input.disabled=true;
      $('studioError').textContent='';
      for(const file of input.files){
        const data=new FormData();
        data.append('file',file);
        try{
          const response=await fetch(API(path),{method:'POST',body:data});
          const item=await response.json();
          if(!response.ok) throw Error(item.detail);
          card(item,true);
        }catch(err){ $('studioError').textContent=file.name+' · '+err.message; }
      }
      input.disabled=false;
      input.value='';
    };
  }

  const fields = {
    x:['中心 X %',-200,300], y:['中心 Y %',-200,300],
    width:['宽度 %',0.01,500], height:['高度 %',0.01,500],
    angle:['旋转 °',-360,360], opacity:['透明度 %',0,100],
    zIndex:['层级',-9999,9999],start:['起始幕',1],end:['结束幕',1],duration:['幕数',1],
    startTime:['开始秒',0,86400],endTime:['结束秒',0,86400]
  };
  const clamp=(v,min,max)=>Math.min(max,Math.max(min,v));
  function resize(t,key,v) {
    const other=key==='width'?'height':'width';
    if(t.locked) {
      const factor=clamp(v/t[key],Math.max(.01/t.width,.01/t.height),Math.min(500/t.width,500/t.height));
      t[other]*=factor;
      t[key]*=factor;
    } else t[key]=clamp(v,.01,500);
  }
  function panel() {
    const pane=$('layerPanel'), t=current();
    const nodes=chapter().nodes.filter((n,i)=>timelineBeat(n,i)===timelineUI.selected());
    pane.innerHTML='';
    if(nodes.some(n=>n.videoId)){
      const group=document.createElement('div');
      group.innerHTML='<b>CG 视频</b> <button>替换视频</button>';
      group.querySelector('button').onclick=video;
      nodes.forEach(n=>{
        if(!n.videoId) return;
        const remove=document.createElement('button');
        remove.textContent='移除 · '+label(n).slice(0,12);
        remove.onclick=()=>{ delete n.videoId; save(); };
        group.append(remove);
      });
      pane.append(group);
    }
    if(!t) return;
    const props=document.createElement('section');
    pane.append(props);
    props.innerHTML=`<strong>图层 · ${safe(t.name)}</strong>
      <div class="layer-grid"></div>
      <div class="layer-actions">${Object.entries({
        locked:t.locked?'等比缩放 ✓':'自由缩放',flipX:'水平翻转',flipY:'垂直翻转',
        up:'上移一层',down:'下移一层',underCast:t.underCast?'移到人物前':'移到人物后',fill:'铺满画布',hidden:t.hidden?'显示':'隐藏',
        duplicate:'复制',replace:'替换',remove:'删除',done:'收起'
      }).map(([key,name])=>`<button data-layer-action="${key}" aria-pressed="${!!t[key]}">${name}</button>`).join('')}</div>
      <small>时间相对每幕 CG 视频，留空持续至片尾。数值失焦或按回车保存。</small>`;
    const values={...t,start:t.startIndex+1,end:t.startIndex+t.duration};
    for(const [key,[title,min,max]] of Object.entries(fields)){
      const label=document.createElement('label');
      label.textContent=title;
      const input=document.createElement('input');
      const whole=['start','end','duration','zIndex'].includes(key);
      Object.assign(input,{type:'number',min,max:max??window.__tsCount(chapter()),step:whole?1:'any',
        value:values[key]==null?'':Number(values[key].toFixed(3))});
      input.dataset.field=key;
      input.onkeydown=e=>{if(e.key==='Enter') input.blur();};
      input.onchange=()=>{
        const v=input.valueAsNumber;
        if(key.endsWith('Time') && input.value==='') delete t[key];
        else if(!input.checkValidity() || !Number.isFinite(v)) { toast('请输入范围内的数值'); return panel(); }
        else if(['start','end','duration'].includes(key)){
          const start=key==='start'?v:values.start;
          const end=key==='end'?v:key==='duration'?start+v-1:values.end;
          if(start>end || end>window.__tsCount(chapter())){toast('请检查起止幕和幕数');return panel();}
          t.startIndex=start-1;
          t.duration=end-start+1;
          TimelineLanes.place(chapter(),t);
        }else if(key==='width'||key==='height') resize(t,key,v);
        else if((key==='startTime'&&v>=t.endTime)||(key==='endTime'&&v<=(t.startTime||0))){
          toast('结束时间必须晚于开始时间');return panel();
        }else t[key]=v;
        save();
      };
      label.append(input);
      props.querySelector('.layer-grid').append(label);
    }
    props.querySelectorAll('button').forEach(b=>b.onclick=()=>{
      const action=b.dataset.layerAction;
      if(action==='replace') return pickMedia({replace:t});
      if(action==='done') { selected=null; return timelineUI.refresh(); }
      if(action==='fill'){
        Object.assign(t,{x:50,y:50,width:100,height:100,angle:0,locked:false});
      }else if(action==='duplicate'){
        const clone={...t,id:makeId('layer'),
          x:t.x+3,y:t.y+3,zIndex:Math.max(...tracks().map(x=>x.zIndex))+1};
        delete clone.sceneNodeId;
        tracks().push(clone);
        TimelineLanes.place(chapter(),clone);
        selected=clone.id;
      }else if(action==='remove'){
        if(!confirm('删除此片段？若为最后一个片段，子级将解除绑定并保留。原图仍可复用。')) return;
        tracks().splice(tracks().indexOf(t),1);
        selected=null;
      }else if(action==='up'||action==='down'){
        const ordered=[...tracks()].sort((a,b)=>a.zIndex-b.zIndex);
        const index=ordered.indexOf(t);
        ordered.splice(index,1);
        ordered.splice(Math.max(0,index+(action==='up'?1:-1)),0,t);
        ordered.forEach((x,i)=>x.zIndex=i+1);
      }else t[action]=!t[action];
      save();
    });
  }

  function select(id) {
    selected=id;
    timelineUI.stopPlay();
    const t=current();
    if(t) NodePanel.pick(t);
    if(t && !activeTracks([t],timelineUI.selected()).length) timelineUI.select(t.startIndex);
    else decorate();
    $('layerPanel').parentElement.scrollTop=0;
  }
  function decorate() {
    remember();
    const stage=$('tsStage');
    stage.querySelectorAll('.image-layer').forEach(el=>{
      const on=el.dataset.key===String(selected);
      el.classList.toggle('picked',on);
      el.onpointerdown=beginDrag;
      el.querySelectorAll('i').forEach(i=>i.remove());
      if(on) for(const kind of ['nw','ne','sw','se','rotate']){
        const handle=document.createElement('i');
        handle.dataset.grip=kind;
        el.append(handle);
      }
    });
    panel();
    NodePanel.render();
  }
  function beginDrag(e) {
    if(e.button!==0 || !e.isPrimary) return;
    e.preventDefault();
    timelineUI.stopPlay();
    const el=e.currentTarget, grip=e.target.dataset.grip;
    if(selected!==el.dataset.key) select(el.dataset.key);
    const t=current(), old={...t}, rect=$('tsStage').getBoundingClientRect();
    const g=SceneNodes.graphs.get(chapter()), n=g.refs.get(t);
    const parent=n.parentId?g.world(g.get(n.parentId)):[1,0,0,1,0,0];
    const [a,b,c,d]=SceneNodes.inverse(parent);
    const world=g.world(n);
    const cx=rect.left+(50+world[4])*rect.width/100,cy=rect.top+(50+world[5])*rect.height/100;
    function redraw() {
      g.readImage(n,t);
      for(const other of tracks()){
        const frame=frameFor(other);
        if(frame) positionImage(frame,other,chapter(),currentNode);
      }
    }
    const radians=old.angle*Math.PI/180;
    let changed=false;
    el.setPointerCapture(e.pointerId);
    el.onpointermove=ev=>{
      const sx=ev.clientX-e.clientX, sy=ev.clientY-e.clientY;
      const dx=a*sx+c*sy, dy=b*sx+d*sy;
      changed=true;
      if(!grip){
        t.x=clamp(old.x+100*(a*sx/rect.width+c*sy/rect.height),-200,300);
        t.y=clamp(old.y+100*(b*sx/rect.width+d*sy/rect.height),-200,300);
      }else if(grip==='rotate'){
        const x=ev.clientX-cx,y=ev.clientY-cy;
        t.angle=Math.atan2(b*x+d*y,a*x+c*y)*180/Math.PI+90;
      }else{
        const w=old.width+(grip.includes('w')?-1:1)*200*(dx*Math.cos(radians)+dy*Math.sin(radians))/rect.width;
        const h=old.height+(grip.includes('n')?-1:1)*200*(dy*Math.cos(radians)-dx*Math.sin(radians))/rect.height;
        if(t.locked) resize(t,'width',Math.abs(w/old.width-1)>Math.abs(h/old.height-1)?w:h*old.width/old.height);
        else { resize(t,'width',w); resize(t,'height',h); }
      }
      redraw();
      for(const k of ['x','y','angle','width','height']) $('layerPanel').querySelector('[data-field="'+k+'"]').value=+t[k].toFixed(3);
    };
    el.onpointerup=el.onpointercancel=ev=>{
      el.onpointerup=el.onpointercancel=el.onpointermove=null;
      if(ev.type==='pointercancel') {Object.assign(t,old);redraw();panel();}
      else if(changed) save();
    };
  }
  function preview(c,node,col){
    if(currentNode!==node) clearFilm($('tsStage'));
    currentNode=node;
    drawMedia($('tsStage'),c,col,node,{asset:id=>url(activeStoryWork.id,id),edit:true});
    decorate();
  }
  return {restore,restoreChapter,order,sceneItems,addImage,video,select,preview,insertAfter,insertAt,commitInsert,removeNode,url,focus:id=>selected=id,
    inserting:()=>!!pending,cancelInsert:()=>pending=null};
})();
