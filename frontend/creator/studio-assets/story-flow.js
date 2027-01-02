// Editing uses local beat coordinates. Only the boundary adapter below deals
// with the contiguous chapter format consumed by publication and playback.
const StoryFlow=(()=>{
  const id=SceneNodes.uid;
  const media=Object.keys(SceneNodes.kinds).filter(k=>k!=='nodes');
  const length=t=>Math.max(1,Number(t.duration)||1);
  const end=n=>['end','ending'].includes(n.type);
  function block(ch,name) {
    const timeline={id:ch.id,title:ch.title,nodes:[],timelineColumnCount:1,laneCount:1};
    for(const key of media) timeline[key]=[];
    return {id:id(),name,x:0,y:0,next:null,choices:[],ending:false,timeline};
  }
  function layout(flow) {
    // Ignore only DFS back edges for ranking. Never sort or edit the story edges.
    const nodes=new Map(flow.blocks.map(b=>[b.id,{b,rank:0,parents:[],children:[]}]));
    const order=[];
    function visit(node){
      if(!node||node.state)return;
      node.state=1;
      const b=node.b;
      for(const id of [b.next,...b.choices.map(c=>c.targetId)]){
        const child=nodes.get(id);
        if(!child||child.state===1)continue;
        node.children.push(child);
        child.parents.push(node);
        visit(child);
      }
      node.state=2;
      order.push(node);
    }
    visit(nodes.get(flow.startId));
    for(const node of nodes.values())visit(node);
    const layers=[];
    for(const node of order.reverse()){
      (layers[node.rank]??=[]).push(node);
      for(const child of node.children)child.rank=Math.max(child.rank,node.rank+1);
    }
    // Keep siblings in port order and put joins near their incoming lanes.
    const height=({b})=>104+28*(b.choices.length+Number(!!b.next));
    const gap=76;
    const sizes=layers.map(layer=>layer.reduce((sum,n)=>sum+height(n)+gap,-gap));
    const middle=62+Math.max(...sizes)/2;
    layers.forEach((layer,rank)=>{
      for(const node of layer){
        const parents=node.parents;
        node.center=parents.length?parents.reduce((sum,p)=>
          sum+p.b.y+height(p)/2+28*(p.children.indexOf(node)-(p.children.length-1)/2),0)/parents.length:middle;
      }
      layer.sort((a,b)=>a.center-b.center||Number(b.b.id===flow.startId)-Number(a.b.id===flow.startId));
      let y=middle-sizes[rank]/2;
      for(const node of layer){
        node.b.x=64+rank*372;
        node.b.y=Math.round(y);
        y+=height(node)+gap;
      }
    });
  }
  // Split at control-flow boundaries, never recursively copy a branch target.
  function infer(ch,count) {
    const nodes=ch.nodes, targets=new Set();
    for(const n of nodes) {
      if(n.nextId) targets.add(n.nextId);
      for(const e of n.choices||[]) targets.add(e.targetId);
    }
    const groups=[];
    nodes.forEach((n,i)=>{
      const prev=nodes[i-1];
      if(!prev || prev.nextId || end(prev) || prev.type==='choice' || targets.has(n.id) ||
         prev.branchOnly || n.branchOnly || n.type==='scene' && n.timelineCol!==prev.timelineCol) groups.push([]);
      groups.at(-1).push(n);
    });
    if(!groups.length) groups.push([]);
    const owner=new Map();
    const blocks=groups.map((group,i)=>{
      const first=group[0], last=group.at(-1);
      const b=block(ch,first?.title||first?.text?.slice(0,24)||'剧情 '+(i+1));
      const offset=i?first.timelineCol:0;
      for(const n of group) owner.set(n.id,b.id);
      return {...b,offset,length:Math.max(1,(last?.timelineCol??0)-offset+1,
        (groups[i+1]?.[0].timelineCol??count)-offset),ids:group.map(n=>n.id)};
    });
    const positions=new Map(nodes.map((n,i)=>[n.id,i]));
    for(const [i,b] of blocks.entries()) {
      const n=groups[i].at(-1);
      if(!n) continue;
      b.ending=end(n);
      const successor=nodes[linearIndex(nodes,positions.get(n.id))];
      const next=n.nextId||successor?.id;
      if(n.type==='choice') b.choices=(n.choices||[]).map(e=>({...e,id:e.id||id(),targetId:owner.get(e.targetId)||e.targetId}));
      if(!b.ending && (!b.choices.length || n.nextId || b.choices.some(e=>
        e.conditions?.requiresFlags?.length || e.conditions?.forbiddenFlags?.length)))
        b.next=owner.get(next)||next||null;
      if(successor && (n.conditions?.requiresFlags?.length||n.conditions?.forbiddenFlags?.length))
        b.skip=owner.get(successor.id);
    }
    const flow={version:1,startId:blocks[0].id,blocks};
    layout(flow);
    return flow;
  }
  function unpack(ch) {
    if(ch.flow) return;
    ch.nodes.forEach((n,i)=>n.timelineCol=timelineBeat(n,i));
    ch.nodes.sort((a,b)=>a.timelineCol-b.timelineCol);
    let count=Math.max(1,+ch.timelineColumnCount||0,(ch.nodes.at(-1)?.timelineCol??0)+1);
    for(const key of media) for(const t of ch[key]||[]) count=Math.max(count,(+t.startIndex||0)+length(t));
    const saved=ch.storyGraph;
    if(saved && saved.version!==1) throw Error('不支持此版本的剧情导图，未写入作品');
    const flow=saved||infer(ch,count);
    const refs=new Map(ch.nodes.map(n=>[n.id,n]));
    const used=new Set();
    for(const b of flow.blocks) {
      const t=block(ch,b.name).timeline;
      t.timelineColumnCount=b.length;
      t.laneCount=Math.max(1,+b.laneCount||0,+ch.laneCount||0);
      for(const key of b.ids) {
        const n=refs.get(key);
        if(!n || !refs.delete(key)) throw Error('剧情块引用不完整，已停止转换');
        n.timelineCol-=b.offset;
        if(n.type==='choice'||end(n)) n.type=b.textType||(n.speaker?'dialogue':'narration');
        delete n.nextId;
        delete n.choices;
        delete n.flowStop;
        delete n.flowSkipId;
        t.nodes.push(n);
      }
      for(const key of media) for(const item of ch[key]||[]) {
        const start=+item.startIndex||0, stop=start+length(item);
        const l=Math.max(b.offset,start), r=Math.min(b.offset+b.length,stop);
        if(r<=l) continue;
        // Split timing without losing asset, scene-node or audio identity.
        // Playback uses the stable audio identity to avoid restarting at blocks.
        const part={...item,startIndex:l-b.offset};
        if(['bgmTracks','sfxTracks'].includes(key)) {
          if(start<b.offset) part.flowContinuation=true;
          part.flowAudioId=item.flowAudioId||item.id||item.url;
        }
        if(item.duration!=null||r-l!==1) part.duration=r-l;
        if(used.has(item)) part.id=id();
        used.add(item);
        t[key].push(part);
      }
      let tMaxLane=0;
      for(const key of ['nodes',...media]) for(const x of (t[key]||[])) {
        if(Number.isFinite(+x.lane))tMaxLane=Math.max(tMaxLane,+x.lane);
        if(key==='nodes'&&Number.isFinite(+x.videoLane))tMaxLane=Math.max(tMaxLane,+x.videoLane);
      }
      t.laneCount=Math.max(1,+t.laneCount||0,+ch.laneCount||0,tMaxLane+1);
      b.timeline=t;
      delete b.ids;
      delete b.offset;
      delete b.length;
    }
    // 块外遗漏的节点/片段不丢弃也不抛错中止打开：并入最后一个剧情块末尾并扩展其长度。
    const orphanNodes=[...refs.values()].sort((a,b)=> (+a.timelineCol||0) - (+b.timelineCol||0));
    const lastBlock=flow.blocks[flow.blocks.length-1];
    if(lastBlock) {
      const lt=lastBlock.timeline;
      for(const n of orphanNodes) {
        n.timelineCol=lt.nodes.length; n.type=n.type==='choice'||end(n)?'dialogue':n.type;
        delete n.nextId; delete n.choices; delete n.flowStop; delete n.flowSkipId;
        lt.nodes.push(n); refs.delete(n.id);
      }
      lt.timelineColumnCount=Math.max(+lt.timelineColumnCount||0, lt.nodes.length);
      for(const key of media) for(const item of (ch[key]||[])) {
        if(used.has(item)) continue;
        const dur=Math.max(1,+item.duration||1);
        const maxEnd=Math.max(+lt.timelineColumnCount||0, ...lt[key].map(x=>(+x.startIndex||0)+Math.max(1,+x.duration||1)));
        lt[key].push({...item, startIndex:maxEnd, duration:dur});
        lt.timelineColumnCount=Math.max(+lt.timelineColumnCount||0, maxEnd+dur);
      }
    }
    for(const key of ['nodes',...media,'storyGraph']) delete ch[key];
    ch.flow=flow;
  }
  function compile(ch) {
    if(!ch.flow) return ch;
    const {flow,...result}=ch;
    const blocks=flow.blocks, first=new Map(blocks.map(b=>[b.id,b.timeline.nodes[0]?.id]));
    const ordered=[...blocks].sort((a,b)=>Number(b.id===flow.startId)-Number(a.id===flow.startId));
    // 先把直接追加在外层章节上的节点/轨道片段按全局坐标归位到对应剧情块时间线，保证 offsets/ids/块长一致。
    const baseOffsets=new Map(); let baseOffset=0;
    for(const b of ordered) { baseOffsets.set(b.id, baseOffset); baseOffset += Math.max(1, +b.timeline.timelineColumnCount || 0); }
    const blockOfGlobal = pos => {
      let chosen=ordered[ordered.length-1];
      for(const b of ordered) if((baseOffsets.get(b.id)||0) <= pos) chosen=b;
      return chosen;
    };
    const inBlock = (key, obj) => blocks.some(b => (b.timeline[key]||[]).some(x => x===obj || (x.id!=null && x.id===obj.id)));
    for(const n of (ch.nodes||[])) {
      if(!n || inBlock('nodes', n)) continue;
      const target = blockOfGlobal(Number.isFinite(+n.timelineCol) ? +n.timelineCol : baseOffset);
      const off = baseOffsets.get(target.id)||0;
      const nt = target.timeline;
      const copy = {...n, timelineCol: Math.max(0, (Number.isFinite(+n.timelineCol)?+n.timelineCol:off) - off)};
      nt.nodes.push(copy);
      nt.nodes.sort((a,b)=> (+a.timelineCol||0) - (+b.timelineCol||0));
      nt.timelineColumnCount = Math.max(+nt.timelineColumnCount||0, copy.timelineCol + 1);
    }
    for(const key of media) for(const item of (ch[key]||[])) {
      if(!item || inBlock(key, item)) continue;
      const start = Math.max(0, +item.startIndex || 0);
      const target = blockOfGlobal(start);
      const off = baseOffsets.get(target.id)||0;
      const localStart = Math.max(0, start - off);
      const dur = Math.max(1, +item.duration || 1);
      target.timeline[key].push({...item, startIndex: localStart});
      target.timeline.timelineColumnCount = Math.max(+target.timeline.timelineColumnCount||0, localStart + dur);
    }
    const meta=new Map();
    result.nodes=[];
    for(const key of media) result[key]=[];
    let offset=0, lanes=1;
    for(const {timeline:t,...b} of ordered) {
      let size=Math.max(1,+t.timelineColumnCount||0);
      for(const key of media) for(const it of (t[key]||[])) size=Math.max(size,(+it.startIndex||0)+Math.max(1,+it.duration||1));
      const info={...b,offset,length:size,laneCount:t.laneCount,ids:t.nodes.map(n=>n.id)};
      meta.set(b.id,info);
      lanes=Math.max(lanes,+t.laneCount||1,+ch.laneCount||0);
      for(const [i,ref] of t.nodes.entries()) {
        const n={...ref,timelineCol:offset+timelineBeat(ref,i),order:result.nodes.length};
        if(i===t.nodes.length-1) {
          info.textType=n.type;
          n.flowStop=true;
          if(b.skip && first.has(b.skip)) n.flowSkipId=first.get(b.skip);
          if(b.ending) n.type='end';
          else {
            if(b.next) n.nextId=first.get(b.next)||b.next;
            if(b.choices.length) {
              n.type='choice';
              n.choices=b.choices.map(e=>({...e,targetId:first.get(e.targetId)||e.targetId}));
            }
          }
        }
        result.nodes.push(n);
      }
      for(const key of media) for(const item of t[key]||[])
        result[key].push({...item,startIndex:offset+(+item.startIndex||0)});
      offset+=size;
    }
    let maxUsedLane=0;

    for(const n of result.nodes) {
      if(Number.isFinite(+n.lane))maxUsedLane=Math.max(maxUsedLane,+n.lane);
      if(Number.isFinite(+n.videoLane))maxUsedLane=Math.max(maxUsedLane,+n.videoLane);
    }
    for(const key of media) for(const x of result[key]) if(Number.isFinite(+x.lane))maxUsedLane=Math.max(maxUsedLane,+x.lane);
    result.timelineColumnCount=Math.max(offset,+ch.timelineColumnCount||0);
    result.laneCount=Math.max(1,lanes,maxUsedLane+1,+ch.laneCount||0);
    result.storyGraph={version:1,startId:flow.startId,blocks:blocks.map(b=>meta.get(b.id))};
    if(flow.groups?.length)result.storyGraph.groups=structuredClone(flow.groups);
    return result;
  }
  function pack(story) { return {...story,chapters:story.chapters.map(compile)}; }
  function check(flow) {
    const byId=new Map(flow.blocks.map(b=>[b.id,b])), pending=[flow.startId], seen=new Set();
    while(pending.length) {
      const key=pending.pop(), b=byId.get(key);
      if(seen.has(key)) continue;
      seen.add(key);
      if(!b?.timeline.nodes.length) throw Error((b?.name||'目标剧情块')+' 尚未添加剧情文本');
      if(b.next) pending.push(b.next);
      for(const e of b.choices) {
        if(!e.text.trim()||!e.targetId) throw Error('请补全「'+b.name+'」的选项和目标');
        pending.push(e.targetId);
      }
    }
  }
  return {block,layout,unpack,pack,compile,check,media};
})();
