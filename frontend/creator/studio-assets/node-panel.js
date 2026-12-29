// Optional inspector. Selection is editor-only and never changes track layout.
const NodePanel=(()=>{
  const $=id=>document.getElementById(id);
  let selected=null, multi=new Set(), chapterId;
  function reset() { selected=null; multi.clear(); chapterId=null; }
  const graph=()=>SceneNodes.graphs.get(activeChapter());
  const scene=c=>c.nodes.find((t,i)=>timelineBeat(t,i)===timelineUI.selected());
  function pick(t,append=false) {
    const id=graph()?.refs.get(t)?.nodeId;
    if(!id) return;
    if(append && selected) multi.add(selected);
    if(!append) multi.clear();
    selected=id;
    render();
  }
  function choose(id) {
    selected=id;
    const images=graph().links.get(id)?.filter(l=>l.c===activeChapter()&&l.key==='imageTracks')||[];
    const link=images.find(l=>activeTracks([l.t],timelineUI.selected()).length)||images[0];
    Studio.select(link?.t.id??null);
    render();
  }
  function change(command,layout=false) {
    try {
      timelineUI.stopPlay();
      const {draft,result}=SceneNodes.Graph.edit(storyData,g=>{
        const c=g.story.chapters.find(x=>x.id===activeChapterId);
        return command(g,g.get(selected),c,scene(c));
      });
      storyData=draft;
      selected=result?.nodeId??selected;
      multi.clear();
      if(layout) renderStoryEditor();
      else timelineUI.refresh({keepEmpty:true});
      if(selected && graph().nodes.has(selected)) choose(selected);
      persistStory(false).catch(e=>toast('保存失败：'+e.message));
    } catch(e) { toast(e.message); render(); }
  }
  function render() {
    const panel=$('nodeSettings'), root=$('nodeFields'), c=activeChapter(), g=graph();
    if(!panel||!g) return;
    if(chapterId!==c.id) {reset();chapterId=c.id;}
    panel.ontoggle=()=>{if(panel.open) render();};
    if(!panel.open) return;
    const nodes=[...g.nodes.values()].filter(n=>n.scope==='Global'||g.owner(n)===c);
    const n=nodes.find(x=>x.nodeId===selected)||g.refs.get(scene(c))||nodes[0];
    root.replaceChildren();
    if(!n) {root.textContent='请先添加内容';return;}
    selected=n.nodeId;
    const titles={Node:'基础',Group:'组合',Sprite2D:'图片',Character:'人物',Text:'文字',
      Dialogue:'台词',AudioPlayer:'音频',VideoPlayer:'视频',Choice:'选项'};
    const label=x=>x.name+' · '+(titles[x.type]||x.type);
    function field(title,input,parent=root) {
      const row=document.createElement('label');
      row.append(title,input);
      parent.append(row);
      return input;
    }
    function select(title,id,items,value,onchange) {
      const el=document.createElement('select');
      el.id=id;
      for(const [key,name] of items) el.add(new Option(name,key));
      el.value=value;
      el.onchange=()=>onchange(el.value);
      return field(title,el);
    }
    function button(title,fn,parent=root) {
      const el=document.createElement('button');
      el.type='button';el.textContent=title;el.onclick=fn;parent.append(el);
    }
    const options=list=>list.map(x=>[x.nodeId,label(x)]);
    select('对象','snObject',options(nodes),selected,choose);
    const name=field('名称',document.createElement('input'));
    name.id='snName';name.maxLength=80;name.value=n.name;
    name.onchange=()=>change((g,x)=>{x.name=name.value.trim()||x.name;});
    select('作用域','snScope',[['Global','整部作品'],['Chapter','当前章节'],['Scene','指定分镜']],
      n.scope,value=>change((g,x,c,s)=>g.changeScope(x,value,c,s)));
    if(n.scope==='Scene') select('分镜','snScene',c.nodes.map(t=>[t.id,t.title||t.text||t.id]),n.scopeId,
      id=>change((g,x,c)=>g.changeScope(x,'Scene',c,c.nodes.find(t=>t.id===id))));
    const filter=field('查找父级',document.createElement('input'));
    filter.type='search';filter.placeholder='按名称搜索';
    const parents=nodes.filter(p=>g.canBind(n,p));
    const parent=select('父级','snParent',[['','无'],...options(parents)],n.parentId||'',
      id=>change((g,x)=>g.bind(x,id?g.get(id):null)));
    filter.oninput=()=>{
      for(const opt of parent.options) opt.hidden=!!opt.value&&!opt.text.toLowerCase().includes(filter.value.toLowerCase());
    };
    if(n.parentId) button('解除绑定',()=>change((g,x)=>g.bind(x,null)));
    button(n.visible?'隐藏对象':'显示对象',()=>change((g,x)=>{x.visible=!x.visible;}));
    const children=g.children(n.nodeId);
    if(children.length) {
      const list=document.createElement('div');
      list.append('子级 ');
      for(const child of children) button(child.name,()=>choose(child.nodeId),list);
      root.append(list);
    }
    const links=g.links.get(selected)||[];
    const image=links.some(l=>l.key==='imageTracks');
    if(!image && n.type!=='AudioPlayer') {
      const grid=document.createElement('div');grid.className='layer-grid';root.append(grid);
      for(const [key,title] of Object.entries({...(n.type==='Group'?{zIndex:'层级偏移'}:{}),x:'位置 X %',y:'位置 Y %',scaleX:'缩放 X',scaleY:'缩放 Y',angle:'旋转 °',opacity:'透明度 %'})) {
        const input=field(title,document.createElement('input'),grid);
        input.type='number';input.step='any';input.dataset.sn=key;
        input.value=+(n.transform[key]??n[key]).toFixed(4);
        input.onchange=()=>change((g,x)=>{
          const v=input.valueAsNumber;
          if(!Number.isFinite(v)|| (key.startsWith('scale') && v<=0) ||
            (key==='opacity'&&(v<0||v>100))) throw Error('请输入有效数值');
          (key in x.transform?x.transform:x)[key]=v;
        });
      }
      for(const [key,title] of [['flipX','水平翻转'],['flipY','垂直翻转']])
        button(title,()=>change((g,x)=>{x.transform[key]=!x.transform[key];}));
    }
    const more=document.createElement('details');
    more.innerHTML='<summary>多选与组合</summary>';root.append(more);
    for(const other of nodes) {
      if(other===n||other.scope!==n.scope||other.scopeId!==n.scopeId) continue;
      const check=document.createElement('input');check.type='checkbox';
      check.checked=multi.has(other.nodeId);
      check.onchange=()=>check.checked?multi.add(other.nodeId):multi.delete(other.nodeId);
      field(other.name,check,more);
    }
    button('创建组合',()=>change((g,x)=>g.group([...new Set([selected,...multi])].map(id=>g.get(id)))));
    if(n.type==='Group') button('解除组合',()=>change((g,x)=>{const first=g.children(x.nodeId)[0];g.remove(x);return first;}));
    if(links.length && links[0].key!=='nodes')
      button('在本幕复用',()=>change((g,x,c)=>{g.addClip(x,c,timelineUI.selected(),TimelineLanes.place);},true));
    button('复制含子级',()=>change((g,x)=>g.duplicate(x,TimelineLanes.place),true));
    if(n.type!=='Group'&&links[0]?.key!=='nodes') button('删除对象',()=>{
      if(confirm('删除此对象的全部片段？子级将解除绑定并保留，原素材不删除。'))
        change((g,x)=>{g.remove(x);},true);
    });
  }
  function mount(wrap) {
    wrap.addEventListener('click',e=>{
      if(document.body.classList.contains('ts-placing')) return;
      const clip=e.target.closest('[data-clip]');
      if(!clip||e.target.closest('button')) return;
      const [kind,id]=clip.dataset.clip.split('|');
      const found=TimelineLanes.clips(activeChapter()).find(x=>x.kind===kind&&String(x.id)===id);
      if(!found) return;
      const append=e.shiftKey||e.metaKey||e.ctrlKey;
      pick(found.ref,append);
      if(append || ($('nodeSettings').open && kind!=='image')) {
        e.stopPropagation();
        if(!append) timelineUI.select(Number(clip.closest('[data-col]').dataset.col));
        if(kind!=='image') Studio.select(null);
        $('nodeSettings').open=true;
        render();
      }
    },true);
  }
  return {pick,render,mount,reset};
})();
