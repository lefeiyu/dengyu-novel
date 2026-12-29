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
        const explicit=ref.lane!=null && ref.lane!=='' && Number.isInteger(+ref.lane) && +ref.lane>=0;
        result.push({kind,ref,id:ref.id,explicit,lane:explicit?+ref.lane:fallback,
          start:node?timelineBeat(ref,i):Math.max(0,+ref.startIndex||0),
          dur:node?1:Math.max(1,+ref.duration||1)});
      });
    }
    return result;
  }

  // Half-open ranges allow adjacent clips. Never displace a blocker.
  function freeLane(target, occupied) {
    const blocked=new Set();
    for(const other of occupied) {
      if(other.ref!==target.ref && other.start<target.start+target.dur &&
         target.start<other.start+other.dur) blocked.add(other.lane);
    }
    let lane=target.lane;
    while(blocked.has(lane)) lane++;
    return lane;
  }
  function assign(c,clip,lane) {
    clip.ref.lane=clip.lane=lane;
    c.laneCount=Math.max(+c.laneCount||0,lane+1);
  }
  function place(c,ref) {
    const all=clips(c,true);
    const target=all.find(x=>x.ref===ref);
    assign(c,target,freeLane(target,all));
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
  return {clips,place,repair};
})();
