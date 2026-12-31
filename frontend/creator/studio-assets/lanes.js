// Legacy defaults describe missing coordinates only. Every lane accepts every kind.
const TimelineLanes = (() => {
  const sources = [
    ['node','nodes',0], ['background','backgroundTracks',1],
    ['character','characterTracks',2], ['image','imageTracks',3],
    ['bgm','bgmTracks',3], ['sfx','sfxTracks',3],
    ['cg','cgTracks',0], ['effect','effectTracks',0]
  ];
  function clips(chapter, all=false) {
    const result=[];
    for(const [kind,key,fallback] of sources) {
      if(!all && (kind==='cg'||kind==='effect')) continue;
      (chapter[key]||[]).forEach((ref,i)=>{
        const node=kind==='node';
        const start=node?timelineBeat(ref,i):Math.max(0,+ref.startIndex||0);
        const dur=node?1:Math.max(1,+ref.duration||1);
        function push(clipKind,laneKey) {
          const value=ref[laneKey];
          const explicit=value!=null && value!=='' && Number.isInteger(+value) && +value>=0;
          result.push({kind:clipKind,ref,id:ref.id,explicit,lane:explicit?+value:fallback,start,dur});
        }
        push(kind,'lane');
        // A CG belongs to its story beat at runtime, but is a separate clip in
        // the editor. Its independent lane never moves the dialogue's lane.
        if(node && (ref.videoId || ref.videoUrl)) push('video','videoLane');
      });
    }
    return result;
  }

  // Half-open ranges allow adjacent clips.
  function overlaps(a,b) {
    return a.start<b.start+b.dur && b.start<a.start+a.dur;
  }
  function freeLane(target, occupied) {
    const blocked=new Set();
    for(const other of occupied) {
      if(other!==target && overlaps(target,other)) blocked.add(other.lane);
    }
    let lane=target.lane;
    while(blocked.has(lane)) lane++;
    return lane;
  }
  function assign(c,clip,lane) {
    clip.ref[clip.kind==='video'?'videoLane':'lane']=clip.lane=lane;
    c.laneCount=Math.max(+c.laneCount||0,lane+1);
  }
  function place(c,ref,kind) {
    const all=clips(c,true);
    const target=all.find(x=>x.ref===ref&&(!kind||x.kind===kind));
    if(target) assign(c,target,freeLane(target,all));
  }
  // Pin the drop. Each affected lane pushes only overlapping original
  // occupants one row down, using their entire spans for the next step.
  function drop(c,ref,kind) {
    const all=clips(c,true);
    const target=all.find(x=>x.ref===ref&&(!kind||x.kind===kind));
    if(!target) return;
    const rows=new Map();
    for(const clip of all) {
      if(clip===target || clip.lane<target.lane) continue;
      if(!rows.has(clip.lane)) rows.set(clip.lane,[]);
      rows.get(clip.lane).push(clip);
    }
    let incoming=[target];
    for(let lane=target.lane; incoming.length; lane++) {
      const displaced=(rows.get(lane)||[]).filter(x=>incoming.some(y=>overlaps(x,y)));
      for(const clip of incoming) assign(c,clip,lane);
      incoming=displaced;
    }
  }
  // Reserve original positions before relocating legacy collisions, so a
  // displaced clip cannot cascade into a previously uncontested lane.
  function repair(c) {
    const occupied=[], pending=[];
    const ordered=clips(c,true).sort((a,b)=>b.explicit-a.explicit || a.start-b.start || b.dur-a.dur);
    for(const clip of ordered) {
      if(freeLane(clip,occupied)===clip.lane) occupied.push(clip);
      else pending.push(clip);
    }
    for(const clip of pending) {
      assign(c,clip,freeLane(clip,occupied));
      occupied.push(clip);
    }
  }
  // Remove only whole empty rows, preserving the order of occupied rows.
  function compact(c) {
    const all=clips(c,true);
    const used=[...new Set(all.map(x=>x.lane))].sort((a,b)=>a-b);
    const rows=new Map(used.map((lane,i)=>[lane,i]));
    for(const clip of all) {
      const lane=rows.get(clip.lane);
      if(lane!==clip.lane) assign(c,clip,lane);
    }
    c.laneCount=Math.max(1,used.length);
  }
  return {clips,place,drop,repair,compact};
})();
