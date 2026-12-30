const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const {draw}=require('../frontend/creator/studio-assets/story-routing.js');
const layout=vm.runInNewContext(fs.readFileSync('frontend/creator/studio-assets/story-flow.js','utf8')+'\nStoryFlow.layout',{SceneNodes:{kinds:{}}});

function fixture(graph){
  const blocks=Object.entries(graph).reverse().map(([id,targets])=>({
    id,next:targets.length===1?targets[0]:null,
    choices:targets.length===1?[]:targets.map((targetId,i)=>({id:id+i,targetId,
      conditions:{requiresFlags:['gate']},effects:{setFlags:['seen']}})),
    timeline:{nodes:[{id:'beat'+id}],imageTracks:[{id:'layer'+id}]}
  }));
  const original=structuredClone(blocks);
  layout({blocks,startId:'A'});
  assert.deepEqual(blocks.map(({x,y,...data})=>data),original);
  const cards=blocks.map(b=>({...b,w:228,h:104+28*graph[b.id].length}));
  const byId=Object.fromEntries(cards.map(b=>[b.id,b]));
  const links=cards.flatMap(b=>graph[b.id].map((to,i)=>({from:b.id,to,row:b.choices.length?90+i*28:b.h/2})));
  const routes=verify(cards,links);
  return {byId,cards,links,routes};
}
function verify(cards,links){
  const routes=draw(cards,links);
  assert.equal(routes.length,links.length);
  for(const {from,to,points,d,kind,a:start,b:end} of routes){
    assert.ok(points,from+' -> '+to);
    assert.doesNotMatch(d,/NaN|Infinity/);
    if(kind==='curve')assert.match(d,/ C/);
    else if(points.length>2)assert.match(d,/ Q/);
    const outward=(p,q)=>(q.x-p.x)*p.dx+(q.y-p.y)*p.dy>0;
    assert.ok(outward(start,points[1])&&outward(end,points.at(-2)));
    for(let i=1;i<points.length;i++){
      const a=points[i-1],b=points[i];
      if(kind!=='curve')assert.ok(a.x===b.x||a.y===b.y);
      for(const c of cards){
        if(kind==='curve'&&(c.id===from||c.id===to)){
          assert.ok(Math.max(a.x,b.x)<=c.x||Math.min(a.x,b.x)>=c.x+c.w||
            Math.max(a.y,b.y)<=c.y||Math.min(a.y,b.y)>=c.y+c.h);
          continue;
        }
        if(i===1&&c.id===from||i===points.length-1&&c.id===to)continue;
        assert.ok(Math.max(a.x,b.x)<=c.x-14||Math.min(a.x,b.x)>=c.x+c.w+14||
          Math.max(a.y,b.y)<=c.y-14||Math.min(a.y,b.y)>=c.y+c.h+14,
          from+' -> '+to+' too close to '+c.id);
      }
    }
  }
  return routes;
}
test('linear story follows dependencies even with reversed creation order',()=>{
  const {byId:{A,B,C}}=fixture({A:['B'],B:['C'],C:[]});
  assert.ok(A.x<B.x&&B.x<C.x);
  assert.equal(A.y,B.y);
});
test('multiple branches follow their own option rows',()=>{
  const {byId:{A,B,C,D},routes}=fixture({A:['B','C','D'],B:[],C:[],D:[]});
  assert.ok(B.x===C.x&&C.x===D.x&&B.y+B.h<C.y&&C.y+C.h<D.y);
  assert.deepEqual(routes.map(r=>r.a.y-A.y),[90,118,146]);
});
test('unequal paths converge after the longest branch on separate ports',()=>{
  const {byId:{B,C,D,E},routes}=fixture({A:['B','C'],B:['E'],C:['D'],D:['E'],E:[]});
  assert.ok(E.x>D.x&&D.x>C.x&&C.x===B.x);
  assert.equal(new Set(routes.filter(r=>r.to==='E').map(r=>r.b.y)).size,2);
});
test('cross-layer bypasses, feedback and manual repositioning avoid obstacles',()=>{
  const {cards,links,byId,routes}=fixture({A:['B','E','C'],B:['D','F'],C:['D'],D:['E'],E:['F'],F:['A']});
  byId.D.y+=220;
  byId.D.x+=28;
  const moved=verify(cards,links);
  assert.notDeepEqual(moved.map(e=>e.d),routes.map(e=>e.d));
});
test('parallel long jumps use distinct bypass tracks',()=>{
  const cards=Array.from({length:5},(_,id)=>({id,x:372*id,y:0,w:228,h:160}));
  const paths=verify(cards,[{from:0,to:3,row:90},{from:1,to:4,row:90}]);
  const lane=({points})=>points.find((p,i)=>i&&Math.abs(p.x-points[i-1].x)>400).y;
  assert.notEqual(lane(paths[0]),lane(paths[1]));
});

const box=(id,x,y)=>({id,x,y,w:228,h:132});
const link={from:'a',to:'b',edgeId:'story-edge'};
for(const [name,x,y,key] of [
  ['down',0,300,'bottom-top'],['up',0,-300,'top-bottom'],
  ['right',400,0,'right-left'],['reverse',-400,0,'left-right']
])test(name+' aligned cards take facing ports and a straight line',()=>{
  const [route]=verify([box('a',0,0),box('b',x,y)],[link]);
  assert.equal(route.key,key);
  assert.equal(route.kind,'line');
});
test('diagonal offset uses a cubic; small drags retain the chosen ports',()=>{
  const history=new Map();
  const route=(x,y)=>draw([box('a',0,0),box('b',x,y)],[link],{history})[0];
  const base=route(400,304);
  assert.equal(base.kind,'curve');
  for(const dx of [1,-2,2,-1])assert.equal(route(400+dx,304).key,base.key);
  assert.equal(route(0,400).key,'bottom-top');
});
test('reciprocal cycle uses separate lanes and preserves edge IDs',()=>{
  const links=[link,{from:'b',to:'a',edgeId:'back'}],copy=structuredClone(links);
  const [forward,back]=verify([box('a',0,0),box('b',400,0)],links);
  assert.notEqual(forward.a.y,back.b.y);
  assert.notEqual(forward.b.y,back.a.y);
  assert.deepEqual(links,copy);
});
test('blocked straight and vertical paths detour with rounded corners',()=>{
  for(const [x,y] of [[400,0],[0,250]]){
    const [edge]=verify([box('a',0,0),box('block',x,y),box('b',2*x,2*y)],[link]);
    assert.equal(edge.kind,'detour');
    assert.match(edge.d,/ Q/);
  }
});
test('visual group projection does not rewrite a branch endpoint',()=>{
  const [edge]=draw([box('group',0,0),box('b',0,400)],[link],{resolve:id=>id==='a'?'group':id});
  assert.equal(edge.from,'a');
  assert.equal(edge.a.side,'bottom');
  assert.equal(edge.edgeId,link.edgeId);
});
test('collapsed groups keep independent cross-boundary edges and omit internal routes',()=>{
  const links=[
    {from:'a',to:'b',edgeId:'inside'},
    {from:'a',to:'c',edgeId:'first',branch:true},
    {from:'b',to:'d',edgeId:'second',branch:true},
    {from:'c',to:'d',edgeId:'inside2'}
  ];
  const original=structuredClone(links);
  const resolve=id=>['a','b'].includes(id)?'G1':'G2';
  for(const [x,y] of [[420,0],[0,340],[-420,0],[0,-340]]){
    const routes=draw([box('G1',0,0),box('G2',x,y)],links,{resolve});
    assert.deepEqual(routes.map(r=>r.edgeId),['first','second']);
    assert.ok(routes.every(r=>r.d));
    assert.notEqual(routes[0].d,routes[1].d);
    assert.deepEqual(links,original);
  }
});
