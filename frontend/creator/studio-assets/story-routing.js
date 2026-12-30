// Geometry is transient and in unscaled map coordinates. No story objects are mutated.
const StoryRouting=(()=>{
  const radius=10;
  const distance=(a,b)=>Math.abs(a.x-b.x)+Math.abs(a.y-b.y);
  const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
  function clear(a,b,boxes){
    return !boxes.some(r=>Math.min(a.x,b.x)<r.right&&Math.max(a.x,b.x)>r.left&&
      Math.min(a.y,b.y)<r.bottom&&Math.max(a.y,b.y)>r.top);
  }
  function penalty(a,b,used){
    let cost=0;
    for(const [c,d] of used){
      if(Math.max(a.x,b.x)+8<Math.min(c.x,d.x)||Math.max(c.x,d.x)+8<Math.min(a.x,b.x)||
         Math.max(a.y,b.y)+8<Math.min(c.y,d.y)||Math.max(c.y,d.y)+8<Math.min(a.y,b.y))continue;
      const u=cross(a,b,c),v=cross(a,b,d),w=cross(c,d,a),z=cross(c,d,b);
      if(u*v<0&&w*z<0)cost+=95;
      else if(Math.max(Math.abs(u),Math.abs(v))<8*length(a,b)&&
              Math.max(Math.abs(w),Math.abs(z))<8*length(c,d))cost+=180;
    }
    return cost;
  }
  function simplify(points){
    const path=[];
    for(const p of points){
      const a=path.at(-2),b=path.at(-1);
      if(b&&!distance(b,p))continue;
      if(a&&((a.x===b.x&&b.x===p.x)||(a.y===b.y&&b.y===p.y)))path.pop();
      path.push(p);
    }
    return path;
  }
  // A* on obstacle boundaries for cross-layer jumps, return edges and irregular drags.
  function search(start,end,boxes,used,startAxis,endAxis){
    const sorted=list=>[...new Set(list)].sort((a,b)=>a-b);
    const xs=sorted([start.x,end.x,...boxes.flatMap(r=>[r.left,r.right])]);
    // Leave another track alongside a previously occupied horizontal bypass.
    const lanes=[];
    for(const [a,b] of used){
      if(a.y===b.y&&Math.abs(a.x-b.x)>228)lanes.push(a.y-14,a.y+14);
    }
    const ys=sorted([start.y,end.y,...lanes,...boxes.flatMap(r=>[r.top,r.bottom])]);
    const queue=[],best=new Map();
    function push(i,j,axis,prev){
      const p={x:xs[i],y:ys[j]};
      if(p.x==null||p.y==null||prev&&!clear(prev.p,p,boxes))return;
      const cost=prev?prev.cost+distance(prev.p,p)+(axis===prev.axis?0:36)+penalty(prev.p,p,used):0;
      const key=i+','+j+','+axis;
      if(best.has(key)&&best.get(key)<=cost)return;
      best.set(key,cost);
      const score=cost+distance(p,end)+(axis!==endAxis&&!distance(p,end)?36:0);
      let lo=0,hi=queue.length;
      while(lo<hi){
        const mid=(lo+hi)>>1;
        if(queue[mid].score>score)lo=mid+1;
        else hi=mid;
      }
      queue.splice(lo,0,{i,j,p,axis,cost,score,key,prev});
    }
    push(xs.indexOf(start.x),ys.indexOf(start.y),startAxis);
    while(queue.length){
      const n=queue.pop();
      if(best.get(n.key)!==n.cost)continue;
      if(!distance(n.p,end)){
        const path=[];
        for(let t=n;t;t=t.prev)path.push(t.p);
        return path.reverse();
      }
      for(const step of [-1,1]){
        push(n.i+step,n.j,0,n);
        push(n.i,n.j+step,1,n);
      }
    }
  }
  const sides={right:[1,0],left:[-1,0],bottom:[0,1],top:[0,-1]};
  const xy=p=>p.x+' '+p.y;
  const length=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
  const extend=(p,n)=>({x:p.x+p.dx*n,y:p.y+p.dy*n});
  const projection=(a,b)=>(b.x-a.x)*a.dx+(b.y-a.y)*a.dy;
  function port(card,side,index,count,row){
    const [dx,dy]=sides[side];
    const spread=(size)=>size/2+(index-(count-1)/2)*Math.min(24,(size-36)/Math.max(1,count-1));
    return {side,dx,dy,x:card.x+(dx?(dx+1)*card.w/2:spread(card.w)),
      y:card.y+(dy?(dy+1)*card.h/2:row??spread(card.h))};
  }
  // Control points are monotone on both axes. Each sampled interval is
  // contained in its endpoint rectangle, so the collision test is conservative.
  function direct(a,b,obstacles){
    const u=projection(a,b),v=projection(b,a);
    if(u<=0||v<=0)return;
    if(a.x===b.x||a.y===b.y){
      if(clear(a,b,obstacles))return {kind:'line',points:[a,b],d:'M'+xy(a)+' L'+xy(b)};
      return;
    }
    const c=extend(a,u*.48),d=extend(b,v*.48);
    const points=[a];
    for(let i=1;i<=16;i++){
      const t=i/16,s=1-t;
      const coord=k=>s**3*a[k]+3*s*s*t*c[k]+3*s*t*t*d[k]+t**3*b[k];
      const p={x:coord('x'),y:coord('y')};
      if(!clear(points.at(-1),p,obstacles))return;
      points.push(p);
    }
    return {kind:'curve',points,d:'M'+xy(a)+' C'+xy(c)+' '+xy(d)+' '+xy(b)};
  }
  function choose(pairs,obstacles,corridors,used,previous){
    let best;
    function consider(pair,path){
      if(!path)return;
      const {points,kind}=path;
      let score=pair.bias+(kind==='curve'?12:36*(points.length-2));
      for(let i=1;i<points.length;i++){
        score+=length(points[i-1],points[i])+penalty(points[i-1],points[i],used);
      }
      if(!best||score<best.score)best={...pair,...path,score};
    }
    for(const pair of pairs){
      const {a,b}=pair;
      // A small switching cost keeps the previous ports at near-ties during drags.
      if(previous&&previous!==pair.key)pair.bias+=32;
      consider(pair,direct(a,b,obstacles));
    }
    if(best)return best;
    for(const {pad,boxes} of corridors){
      const candidates=[];
      for(const pair of pairs){
        const {a,b,bias}=pair;
        const s=extend(a,pad),t=extend(b,pad);
        if(!clear(s,s,boxes)||!clear(t,t,boxes))continue;
        const lower=distance(s,t)+pad*2+bias;
        candidates.push({pair,s,t,lower});
      }
      candidates.sort((a,b)=>a.lower-b.lower);
      // Most fan-outs have a free corridor between columns. Try constant-size
      // doglegs first, so pointer moves rarely need a full visibility-grid search.
      for(const {pair,s,t,lower} of candidates){
        if(best&&lower>=best.score)break;
        const x=(s.x+t.x)/2,y=(s.y+t.y)/2;
        for(const bends of [[{x:s.x,y:t.y}],[{x:t.x,y:s.y}],
                            [{x,y:s.y},{x,y:t.y}],[{x:s.x,y},{x:t.x,y}]]){
          const path=[s,...bends,t];
          if(path.some((p,i)=>i&&!clear(path[i-1],p,boxes)))continue;
          const points=simplify([pair.a,...path,pair.b]);
          consider(pair,{points,kind:'detour',d:rounded(points,pad)});
        }
      }
      if(best)return best;
      for(const {pair,s,t,lower} of candidates){
        if(best&&lower>=best.score)break;
        const path=search(s,t,boxes,used,Number(!!pair.a.dy),Number(!!pair.b.dy));
        if(!path)continue;
        const points=simplify([pair.a,...path,pair.b]);
        consider(pair,{points,kind:'detour',d:rounded(points,pad)});
      }
      if(best)return best;
    }
  }
  function rounded(points,pad){
    const xy=p=>p.x+' '+p.y;
    let d='M'+xy(points[0]);
    for(let i=1;i<points.length-1;i++){
      const a=points[i-1],p=points[i],b=points[i+1];
      const r=Math.min(radius,pad/2,distance(a,p)/2,distance(p,b)/2);
      const toward=q=>({x:p.x+Math.sign(q.x-p.x)*r,y:p.y+Math.sign(q.y-p.y)*r});
      d+=' L'+xy(toward(a))+' Q'+xy(p)+' '+xy(toward(b));
    }
    return d+' L'+xy(points.at(-1));
  }
  // The visual endpoint resolver may redirect a block to a collapsed group card.
  function draw(cards,links,{resolve=id=>id,history=new Map()}={}){
    const used=[],incoming=new Map(),outgoing=new Map(),nextHistory=new Map();
    const byId=new Map(cards.map(c=>[c.id,c]));
    const obstacles=pad=>cards.map(c=>({id:c.id,left:c.x-pad,right:c.x+c.w+pad,top:c.y-pad,bottom:c.y+c.h+pad}));
    const corridors=[24,16,8,4].map(pad=>({pad,boxes:obstacles(pad)}));
    const padded=obstacles(16);
    function register(map,card,edge){
      if(!map.has(card))map.set(card,[]);
      map.get(card).push(edge);
    }
    const routes=[];
    for(const link of links){
      const source=byId.get(resolve(link.from)),target=byId.get(resolve(link.to));
      if(!source||!target||source===target&&link.from!==link.to)continue;
      const edge={...link,source,target};
      routes.push(edge);
      register(outgoing,source,edge);
      register(incoming,target,edge);
    }
    for(const [card,list] of incoming){
      for(const axis of ['x','y']){
        const sorted=[...list].sort((a,b)=>a.source[axis]-b.source[axis]);
        sorted.forEach((edge,i)=>edge[axis]=i);
      }
    }
    for(const edge of routes){
      const {source,target}=edge,outputs=outgoing.get(source),inputs=incoming.get(target);
      const branch=edge.branch??outputs.length>1;
      const row=branch&&source.id===edge.from?edge.row:undefined;
      const id=JSON.stringify([edge.from,edge.to,edge.edgeId??outputs.indexOf(edge)]);
      const reciprocal=outgoing.get(target)?.some(other=>other.target===source);
      const pairs=[];
      for(const start of Object.keys(sides)){
        const a=port(source,start,outputs.indexOf(edge),outputs.length,row);
        if(reciprocal&&outputs.length===1&&!branch)a[a.dy?'x':'y']+=12;
        for(const end of Object.keys(sides)){
          const b=port(target,end,edge[sides[end][0]?'y':'x'],inputs.length);
          if(reciprocal&&inputs.length===1)b[b.dy?'x':'y']-=12;
          if(source===target&&start===end)continue;
          // Keep choice rows attached when horizontal space is available.
          const bias=(branch&&a.dy?65:0)+(projection(a,b)<=0?26:0)+(projection(b,a)<=0?26:0);
          pairs.push({a,b,bias,key:start+'-'+end});
        }
      }
      const others=padded.filter(r=>r.id!==source.id&&r.id!==target.id);
      const result=choose(pairs,others,corridors,used,history.get(id));
      if(!result)continue;
      Object.assign(edge,result);
      nextHistory.set(id,result.key);
      for(let i=1;i<edge.points.length;i++)used.push([edge.points[i-1],edge.points[i]]);
    }
    history.clear();
    for(const [id,key] of nextHistory)history.set(id,key);
    return routes;
  }
  return {draw};
})();
if(typeof module!=='undefined')module.exports=StoryRouting;
