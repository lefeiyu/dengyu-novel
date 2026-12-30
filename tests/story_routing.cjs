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
  for(const {from,to,points,d} of routes){
    assert.ok(points,from+' -> '+to);
    assert.doesNotMatch(d,/NaN|Infinity|C/);
    if(points.length>2)assert.match(d,/ Q/);
    assert.ok(points[1].x>points[0].x&&points.at(-1).x>points.at(-2).x);
    for(let i=1;i<points.length;i++){
      const a=points[i-1],b=points[i];
      assert.ok(a.x===b.x||a.y===b.y);
      for(const c of cards){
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
