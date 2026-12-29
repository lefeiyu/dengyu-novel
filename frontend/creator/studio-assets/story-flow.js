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
    const byId=new Map(flow.blocks.map(b=>[b.id,b]));
    const queue=[[flow.startId,0]], seen=new Set(), rows=new Map();
    let last=0;
    for(const root of flow.blocks) {
      if(!queue.length&&!seen.has(root.id)) queue.push([root.id,last+1]);
      while(queue.length) {
        const [key,depth]=queue.shift(), b=byId.get(key);
        if(!b||seen.has(key)) continue;
        seen.add(key);
        const row=rows.get(depth)||0;
        b.x=60+depth*298;
        b.y=62+row;
        rows.set(depth,row+Math.max(178,138+28*(b.choices.length+Number(!!b.next))));
        last=Math.max(last,depth);
        for(const target of [b.next,...b.choices.map(e=>e.targetId)]) if(target) queue.push([target,depth+1]);
      }
    }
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
      t.laneCount=b.laneCount||ch.laneCount||1;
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
        // A legacy layer may span a fork. Split its time only, keep its asset
        // and scene-node references. Audio events trigger only at their start.
        const part={...item,startIndex:l-b.offset};
        if(start<b.offset && ['bgmTracks','sfxTracks'].includes(key)) part.flowContinuation=true;
        if(item.duration!=null||r-l!==1) part.duration=r-l;
        if(used.has(item)) part.id=id();
        used.add(item);
        t[key].push(part);
      }
      b.timeline=t;
      delete b.ids;
      delete b.offset;
      delete b.length;
    }
    if(refs.size||media.some(k=>(ch[k]||[]).some(t=>!used.has(t)))) throw Error('发现未分配的片段，未写入作品');
    for(const key of ['nodes',...media,'storyGraph']) delete ch[key];
    ch.flow=flow;
  }
  function compile(ch) {
    if(!ch.flow) return ch;
    const {flow,...result}=ch;
    const blocks=flow.blocks, first=new Map(blocks.map(b=>[b.id,b.timeline.nodes[0]?.id]));
    const ordered=[...blocks].sort((a,b)=>Number(b.id===flow.startId)-Number(a.id===flow.startId));
    const meta=new Map();
    result.nodes=[];
    for(const key of media) result[key]=[];
    let offset=0, lanes=1;
    for(const {timeline:t,...b} of ordered) {
      const size=Math.max(1,t.timelineColumnCount||1);
      const info={...b,offset,length:size,laneCount:t.laneCount,ids:t.nodes.map(n=>n.id)};
      meta.set(b.id,info);
      lanes=Math.max(lanes,t.laneCount||1);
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
    result.timelineColumnCount=offset;
    result.laneCount=lanes;
    result.storyGraph={version:1,startId:flow.startId,blocks:blocks.map(b=>meta.get(b.id))};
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
