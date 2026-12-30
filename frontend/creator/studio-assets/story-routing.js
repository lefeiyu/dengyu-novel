// Geometry is transient and in unscaled map coordinates. No story objects are mutated.
const StoryRouting=(()=>{
  const radius=10;
  const distance=(a,b)=>Math.abs(a.x-b.x)+Math.abs(a.y-b.y);
  const between=(x,a,b)=>x>Math.min(a,b)&&x<Math.max(a,b);
  function clear(a,b,boxes){
    return !boxes.some(r=>Math.min(a.x,b.x)<r.right&&Math.max(a.x,b.x)>r.left&&
      Math.min(a.y,b.y)<r.bottom&&Math.max(a.y,b.y)>r.top);
  }
  function penalty(a,b,used){
    let cost=0;
    for(const [c,d] of used){
      const vertical=a.x===b.x;
      if(vertical!==(c.x===d.x)){
        const [h,i,v,w]=vertical?[c,d,a,b]:[a,b,c,d];
        if(between(v.x,h.x,i.x)&&between(h.y,v.y,w.y))cost+=85;
      }else{
        const k=vertical?'y':'x',axis=vertical?'x':'y';
        if(Math.abs(a[axis]-c[axis])<9&&
           Math.min(Math.max(a[k],b[k]),Math.max(c[k],d[k]))>
           Math.max(Math.min(a[k],b[k]),Math.min(c[k],d[k])))cost+=240;
      }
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
  function search(start,end,boxes,used){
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
      const score=cost+distance(p,end)+(axis&&p.x===end.x?36:0);
      let lo=0,hi=queue.length;
      while(lo<hi){
        const mid=(lo+hi)>>1;
        if(queue[mid].score>score)lo=mid+1;
        else hi=mid;
      }
      queue.splice(lo,0,{i,j,p,axis,cost,score,key,prev});
    }
    push(xs.indexOf(start.x),ys.indexOf(start.y),0);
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
  function route(a,b,boxes,used,pad){
    const s={x:a.x+pad,y:a.y},t={x:b.x-pad,y:b.y};
    // A short port stub may cross its own padded rectangle only.
    if(!clear(s,s,boxes)||!clear(t,t,boxes))return;
    let best,score=Infinity;
    if(s.x<=t.x){
      // Try separate vertical tracks in the gap before searching the full grid.
      for(const offset of [0,-16,16,-32,32,-48,48]){
        const x=(s.x+t.x)/2+offset;
        if(x<s.x||x>t.x)continue;
        const path=simplify([s,{x,y:s.y},{x,y:t.y},t]);
        let cost=Math.abs(offset)/4;
        for(let i=1;i<path.length;i++){
          if(!clear(path[i-1],path[i],boxes)){cost=Infinity;break;}
          cost+=penalty(path[i-1],path[i],used);
        }
        if(cost<score){score=cost;best=path;}
        if(!score)break;
      }
    }
    if(!best||score>=240)best=search(s,t,boxes,used)||best;
    return best&&simplify([a,...best,b]);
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
  function draw(cards,links){
    const used=[],incoming=new Map();
    const byId=new Map(cards.map(c=>[c.id,c]));
    const obstacles=pad=>cards.map(c=>({left:c.x-pad,right:c.x+c.w+pad,top:c.y-pad,bottom:c.y+c.h+pad}));
    // Narrow corridors can occur in legacy or manually arranged maps.
    const corridors=[24,16,8,4].map(pad=>({pad,boxes:obstacles(pad)}));
    const routes=links.map(link=>{
      const from=byId.get(link.from),to=byId.get(link.to);
      const edge={...link,a:{x:from.x+from.w,y:from.y+link.row}};
      if(!incoming.has(to))incoming.set(to,[]);
      incoming.get(to).push(edge);
      return edge;
    });
    for(const [to,list] of incoming){
      const step=Math.min(20,(to.h-36)/Math.max(1,list.length-1));
      list.sort((a,b)=>a.a.y-b.a.y).forEach((e,i)=>{
        e.b={x:to.x,y:to.y+to.h/2+(i-(list.length-1)/2)*step};
      });
    }
    for(const edge of routes){
      const {a,b}=edge;
      for(const {pad,boxes} of corridors){
        const path=route(a,b,boxes,used,pad);
        if(!path)continue;
        edge.points=path;
        edge.d=rounded(path,pad);
        for(let i=1;i<path.length;i++)used.push([path[i-1],path[i]]);
        break;
      }
    }
    return routes;
  }
  return {draw};
})();
if(typeof module!=='undefined')module.exports=StoryRouting;
