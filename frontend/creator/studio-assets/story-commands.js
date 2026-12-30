// Map commands operate on draft snapshots. The system text clipboard stays native.
const StoryCommands=(()=>{
  function shortcut(e){
    if(e.defaultPrevented||e.isComposing||e.keyCode===229||e.altKey||e.ctrlKey&&e.metaKey)return;
    const target=e.target;
    if(target.isContentEditable||target.closest('input,textarea,select,[role=textbox],[role=searchbox],[role=combobox],[role=spinbutton]'))return;
    const key=e.key.toLowerCase();
    if(e.ctrlKey||e.metaKey){
      if(e.shiftKey)return {z:'redo',g:'ungroup'}[key];
      if(key==='y'&&e.ctrlKey)return 'redo';
      return {c:'clipboard',v:'paste',x:'cut',d:'copy',a:'all',s:'save',z:'undo',g:'createGroup'}[key];
    }
    if(!e.shiftKey)return {escape:'cancel',backspace:'delete',delete:'delete',' ':'pan'}[key];
  }

  function clips(blocks,fn){
    for(const b of blocks)for(const key of ['nodes',...StoryFlow.media])
      for(const item of b.timeline[key]||[])fn(item,key);
  }
  function capture(flow,ids,sceneNodes=[]){
    const blocks=flow.blocks.filter(b=>ids.has(b.id));
    const groups=(flow.groups||[]).filter(g=>g.blockIds.every(id=>ids.has(id)));
    const sources=new Map(sceneNodes.map(n=>[n.nodeId,n]));
    const objects=new Set();
    clips(blocks,item=>{
      let n=sources.get(item.sceneNodeId);
      while(n&&!objects.has(n)){
        objects.add(n);
        n=sources.get(n.parentId);
      }
    });
    return structuredClone({blocks,groups,objects:[...objects],startId:flow.startId});
  }

  function instantiate(data,chapter){
    const {blocks,groups,objects}=structuredClone(data);
    const uid=SceneNodes.uid;
    const blockIds=new Map(blocks.map(b=>[b.id,uid()]));
    const sceneIds=new Map(objects.map(n=>[n.nodeId,uid()]));
    const beats=new Map(),linked=new Set();
    clips(blocks,(item,key)=>{
      const id=uid();
      if(key==='nodes')beats.set(item.id,id);
      item.id=id;
      if(item.sceneNodeId){
        linked.add(item.sceneNodeId);
        if(!sceneIds.has(item.sceneNodeId))sceneIds.set(item.sceneNodeId,uid());
        item.sceneNodeId=sceneIds.get(item.sceneNodeId);
      }
    });
    for(const b of blocks){
      b.id=blockIds.get(b.id);
      b.name=(b.name+' 副本').slice(0,100);
      b.timeline.id=chapter.id;
      b.timeline.title=chapter.title;
      b.next=blockIds.get(b.next)??null;
      if(blockIds.has(b.skip))b.skip=blockIds.get(b.skip);
      else delete b.skip;
      for(const choice of b.choices){
        choice.id=uid();
        choice.targetId=blockIds.get(choice.targetId)??'';
      }
      for(const beat of b.timeline.nodes){
        for(const key of ['nextId','flowSkipId']){
          if(beats.has(beat[key]))beat[key]=beats.get(beat[key]);
          else delete beat[key];
        }
        for(const choice of beat.choices||[]){
          choice.id=uid();
          choice.targetId=beats.get(choice.targetId)??'';
        }
      }
    }
    for(const n of objects){
      // A parent outside the copied clips contributes only its transform.
      if(!linked.has(n.nodeId)){n.type='Group';n.assetId=null;}
      n.nodeId=sceneIds.get(n.nodeId);
      n.parentId=sceneIds.get(n.parentId)??null;
      if(n.scope==='Scene'){
        if(beats.has(n.scopeId)){
          n.scopeId=beats.get(n.scopeId);
          n.sceneChapter=chapter.id;
        }else{
          n.scope='Chapter';
          delete n.sceneChapter;
        }
      }
      if(n.scope==='Chapter')n.scopeId=chapter.id;
    }
    for(const g of groups){
      g.id=uid();
      g.blockIds=g.blockIds.map(id=>blockIds.get(id));
      g.anchorId=blockIds.get(g.anchorId)||g.blockIds[0];
    }
    // Shift the entire selection together, retaining its relative layout.
    const height=b=>140+28*(b.choices.length+Number(!!b.next));
    const blocked=[];
    for(const b of blocks)for(const t of chapter.flow.blocks){
      if(Math.abs(t.x-b.x-52)<264)blocked.push([t.y-b.y-height(b),t.y-b.y+height(t)]);
    }
    let dy=52;
    for(const [top,bottom] of blocked.sort((a,b)=>a[0]-b[0])){
      if(top>=dy)break;
      dy=Math.max(dy,bottom);
    }
    for(const b of blocks){b.x+=52;b.y+=dy;}
    return {blocks,groups,objects,startId:blockIds.get(data.startId)??blocks[0].id};
  }
  return {shortcut,capture,instantiate};
})();
